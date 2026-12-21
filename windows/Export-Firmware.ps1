# Export only the board files used by the Romulus kernel. No elevation required.
[CmdletBinding()]
param([string]$Store = "$env:windir\System32\DriverStore\FileRepository",
      [switch]$InventoryOnly)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$sku = (Get-ItemProperty 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS').SystemSKU
if ($sku -ne 'Surface_Laptop_7th_Edition_2036') { throw "Unexpected SKU $sku" }
$keys = Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Enum\ACPI'
$keys.PSChildName | Where-Object { $_ -match 'MSHW0468|MSHW0238|OVTI|MSHW0084' }
$groups = [ordered]@{
    surfacepro_ext_adsp8380 = 'qcadsp8380.mbn','adsp_dtbs.elf','adspr.jsn','adsps.jsn','adspua.jsn','battmgr.jsn'
    qcnspmcdm_ext_cdsp8380 = 'qccdsp8380.mbn','cdsp_dtbs.elf','cdspr.jsn'
    qcdx8380 = @('qcdxkmsuc8380.mbn')
}
$selected = foreach ($group in $groups.Keys) {
    $choices = foreach ($dir in Get-ChildItem -LiteralPath $Store -Directory -Filter "$group.inf_arm64_*") {
        $inf = Join-Path $dir.FullName "$group.inf"
        $line = Select-String -LiteralPath $inf -Pattern '^\s*DriverVer\s*=\s*(\d+/\d+/\d+)\s*,\s*([\d.]+)' | Select-Object -First 1
        if (!$line) { continue }
        $parts = $line.Matches[0].Groups
        [pscustomobject]@{
            Path = $dir.FullName
            Date = [datetime]::Parse($parts[1].Value,[cultureinfo]::InvariantCulture)
            Version = [version]$parts[2].Value
        }
    }
    $driver = $choices | Sort-Object Date,Version,Path -Descending | Select-Object -First 1
    if (!$driver) { throw "Missing driver $group" }
    $names = @($groups[$group])
    # The Iris video decoder uses this firmware on newer kernels. Older Windows
    # GPU packages may not contain it, so do not prevent display/DSP export.
    if ($group -eq 'qcdx8380' -and (Test-Path -LiteralPath (Join-Path $driver.Path 'qcvss8380.mbn') -PathType Leaf)) {
        $names += 'qcvss8380.mbn'
    }
    foreach ($name in $names) {
        $file = Get-Item -LiteralPath (Join-Path $driver.Path $name)
        if (!$file.Length -or $file.Length -gt 64MB) { throw "Invalid size for $name" }
        [pscustomobject]@{Name=$name; Driver=$group; Version=$driver.Version.ToString()
            Path=$file.FullName; SHA256=(Get-FileHash -LiteralPath $file.FullName).Hash}
    }
}
$selected | Format-Table Name,Driver,Version
if ($InventoryOnly) { return }
$out = Join-Path (Split-Path $PSScriptRoot) 'private'
[void][IO.Directory]::CreateDirectory($out)
$archive = Join-Path $out 'romulus.cpio'
if (Test-Path -LiteralPath $archive) { throw 'Archive already exists. Move it before exporting again.' }
# Linux initramfs newc format, zero timestamps, regular files and directories only.
function Write-Entry([string]$Name,[int]$Mode,[byte[]]$Data,[int]$Inode) {
    $header = '070701'
    foreach ($field in @($Inode,$Mode,0,0,1,0,$Data.Length,0,0,0,0,($Name.Length+1),0)) {
        $header += $field.ToString('x8')
    }
    $writer.Write([Text.Encoding]::ASCII.GetBytes($header + $Name + [char]0))
    while ($writer.BaseStream.Position % 4) { $writer.Write([byte]0) }
    $writer.Write($Data)
    while ($writer.BaseStream.Position % 4) { $writer.Write([byte]0) }
}
$writer = [IO.BinaryWriter]::new([IO.File]::Open($archive,[IO.FileMode]::CreateNew))
try {
    $prefix = ''
    $ino = 1
    foreach ($part in 'usr','lib','firmware','updates','qcom','x1e80100','microsoft') {
        Write-Entry ($prefix+$part) 0x41ed @() $ino
        $prefix += "$part/"
        $ino++
    }
    foreach ($item in $selected) {
        Write-Entry ($prefix+$item.Name) 0x81a4 ([IO.File]::ReadAllBytes($item.Path)) $ino
        $ino++
    }
    Write-Entry 'TRAILER!!!' 0 @() 0
    while ($writer.BaseStream.Position % 512) { $writer.Write([byte]0) }
} finally { $writer.Dispose() }
$selected | Select-Object Name,Driver,Version,SHA256 | Export-Csv (Join-Path $out 'manifest.csv') -NoTypeInformation -Encoding UTF8
Get-FileHash -LiteralPath $archive
