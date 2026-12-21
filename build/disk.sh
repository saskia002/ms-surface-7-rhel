#!/usr/bin/env bash
# File-only GPT assembly. No loop devices, host block devices or firmware calls.
set -euo pipefail
cd "$(dirname "$0")/.."
dnf -y install gdisk dosfstools e2fsprogs mtools xz file python3 sbsigntools
mkdir -p work/live/LiveOS
mv out/squashfs.img work/live/LiveOS/
for binary in BOOTAA64.EFI grubaa64.efi mmaa64.efi ROMULUS.EFI; do
    file "out/$binary" | grep -Ei 'aarch64|arm64'
done
for binary in BOOTAA64.EFI grubaa64.efi mmaa64.efi; do
    sbverify --list "out/$binary" | grep -i 'signature 1'
done
truncate -s 768M work/esp.fat
mkfs.fat -F32 -n SL7EFI work/esp.fat
# Allocate the UKI contiguously before copying anything else so that the
# Windows personalizer can locate its reserved initrd archive without mounting.
mcopy -i work/esp.fat out/ROMULUS.EFI ::ROMULUS.EFI
mmd -i work/esp.fat ::EFI ::EFI/BOOT ::EFI/fedora
mcopy -i work/esp.fat out/BOOTAA64.EFI out/grubaa64.efi out/mmaa64.efi ::EFI/BOOT/
mcopy -i work/esp.fat build/live.cfg ::EFI/BOOT/grub.cfg
mcopy -i work/esp.fat build/live.cfg ::EFI/fedora/grub.cfg
mdir -i work/esp.fat ::EFI/BOOT
fsck.fat -n work/esp.fat
size=$(( $(stat -c %s work/live/LiveOS/squashfs.img) / 1048576 + 384 ))
img=work/romulus.img
[[ ! -e $img && ! -L $img ]]
truncate -s "$((size + 770))M" "$img"
sgdisk -n 1:2048:+768M -t 1:ef00 -c 1:SL7EFI \
    -n "2:1574912:+${size}M" -t 2:8300 -c 2:SL7LIVE "$img"
dd if=work/esp.fat of="$img" bs=1M seek=1 conv=notrunc status=none
mkfs.ext4 -q -F -b 4096 -m0 -L SL7LIVE -d work/live \
    -E offset=806354944,nodiscard "$img" "$((size * 256))"
sgdisk -v "$img"
python3 tests/image.py "$img"
# Most data is already compressed by SquashFS and dracut.
time xz -1 -T0 -c "$img" > out/romulus-f45.img.xz
xz -t out/romulus-f45.img.xz
cd out
sha256sum romulus-f45.img.xz aarch64/*.rpm > SHA256SUMS
cat SHA256SUMS
