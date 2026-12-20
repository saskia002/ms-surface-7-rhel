#!/usr/bin/env bash
# File-only GPT assembly. No loop devices, host block devices or firmware calls.
set -euo pipefail
cd "$(dirname "$0")/.."
dnf -y install gdisk dosfstools e2fsprogs mtools gzip file python3 cpio
mkdir -p work/live/LiveOS
mv out/squashfs.img work/live/LiveOS/
file out/BOOTAA64.EFI | grep -Ei 'aarch64|arm64'
truncate -s 768M work/esp.fat
mkfs.fat -F32 -n SL7EFI work/esp.fat
# Allocate the first contiguous file before copying anything else.
cpio -o -H newc </dev/null > work/romulus.cpio
truncate -s 48M work/romulus.cpio
mcopy -i work/esp.fat work/romulus.cpio ::SL7FW.CPI
mmd -i work/esp.fat ::EFI ::EFI/BOOT
mcopy -i work/esp.fat out/BOOTAA64.EFI ::EFI/BOOT/
mcopy -i work/esp.fat out/Image out/initrd.img out/x1p64100-microsoft-romulus13.dtb ::/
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
gzip -1c "$img" > out/romulus-f45.img.gz
gzip -t out/romulus-f45.img.gz
cd out
sha256sum romulus-f45.img.gz aarch64/*.rpm > SHA256SUMS
cat SHA256SUMS
