#!/usr/bin/env bash
# Run in a disposable Fedora aarch64 build environment.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=$PWD
[[ $(uname -m) == aarch64 && ! -e work/linux ]]
mkdir -p out work/modules
dnf -y --setopt=max_parallel_downloads=10 install git-core make gcc gcc-c++ bison flex openssl openssl-devel elfutils-libelf-devel \
    bc python3 perl-core rsync kmod cpio dtc rpm-build findutils diffutils patch tar gzip \
    dwarves hostname which zstd systemd-ukify systemd-boot-unsigned
# Exercise the real Fedora ukify CLI and profile checks before fetching Linux.
# The stub is just a small PE payload here. This test image never leaves work/.
stub=/usr/lib/systemd/boot/efi/linuxaa64.efi.stub
printf 'preflight\n' > work/test-initrd
printf '/dts-v1/; / { compatible = "test,preflight"; };\n' | dtc -I dts -O dtb -o work/test.dtb
bash runtime/romulus-uki "$stub" work/test.dtb work/test-initrd work/test.efi 'root=LABEL=TEST ro'
bash build/fetch.sh linux
cd work/linux
{
    echo "ELLX $(git rev-parse HEAD)"
    echo "OV02C10 board and selection changes included in ELLX"
} > "$repo/out/sources.txt"
grep -q ov02c10_get_selection drivers/media/i2c/ov02c10.c
python3 "$repo/kernel/wifi.py" drivers/net/wireless/ath/ath12k/core.c
qcom=arch/arm64/boot/dts/qcom
python3 "$repo/kernel/prepare.py" "$qcom"
make defconfig
# Drop unrelated SoCs before resolving the fragment with Kconfig.
for option in $(sed -n 's/^CONFIG_\(ARCH_[A-Z0-9_]*\)=y$/\1/p' .config); do
    case "$option" in
        ARCH_QCOM|ARCH_HAS_*|ARCH_SUPPORTS_*|ARCH_WANT_*|ARCH_ENABLE_*) continue ;;
    esac
    if grep -q "^config $option$" arch/arm64/Kconfig.platforms; then
        scripts/config --disable "$option"
    fi
done
scripts/kconfig/merge_config.sh -m .config "$repo/kernel/sl7.config"
# Pick up renamed downstream SPI HID symbols too.
while read -r symbol; do
    scripts/config --enable "$symbol"
done < <(grep -rhE '^config (SPI_HID|HID_SPI|HID_OVER_SPI|HID_GOODIX_SPI)' drivers/hid --include='Kconfig*' | awk '{print $2}')
scripts/config --set-str LOCALVERSION "-sl7-$(git rev-parse --short=10 HEAD)-${GITHUB_RUN_NUMBER:-local}.${GITHUB_RUN_ATTEMPT:-1}"
make olddefconfig
cp .config "$repo/out/kernel.config"
for feature in ARCH_QCOM EFI_STUB BLK_DEV_NVME I2C_HID_OF HID_MULTITOUCH \
    HIDRAW INPUT_UINPUT OVERLAY_FS SQUASHFS_ZSTD EXT4_FS USB_STORAGE \
    SPI_HID SURFACE_AGGREGATOR_REGISTRY SURFACE_HID VIDEO_OV02C10 VIDEO_QCOM_CAMSS \
    DRM_MSM ATH12K QCOM_Q6V5_PAS SECURITY_NETWORK SECURITY_SELINUX \
    CLK_X1E80100_GCC QCOM_GPI_DMA SQUASHFS_XATTR RD_ZSTD \
    DRM_MSM_DPU DRM_MSM_DP DRM_PANEL_EDP DRM_FBDEV_EMULATION FRAMEBUFFER_CONSOLE \
    QCOM_PMIC_GLINK REGULATOR_QCOM_RPMH SPMI_MSM_PMIC_ARB \
    MODULE_SIG MODULE_SIG_ALL MODULE_SIG_FORCE SECURITY_LOCKDOWN_LSM; do
    grep -Eq "^CONFIG_${feature}=[ym]$" .config || { echo "Missing $feature"; exit 1; }
done
dtb=x1p64100-microsoft-romulus13.dtb
make -j"$(nproc)" DTC_FLAGS=-@ "qcom/$dtb"
python3 "$repo/kernel/check.py" "$qcom/$dtb"
dtc -q -q -I dtb -O dts "$qcom/$dtb" > "$repo/out/board.dts"
grep -Ei 'spi.hid|hid.over.spi|touchpad|aggregator|ov02c10|firmware-name' "$repo/out/board.dts" || true
for node in 'microsoft,surface-sam' 'qcom,geni-spi-qspi' 'hid-over-spi' 'ovti,ov02c10' 'qcom,wcn7850-bt'; do
    grep -Fq "$node" "$repo/out/board.dts" || exit 1
done
krel=$(make -s kernelrelease)
[[ $krel =~ ^[a-zA-Z0-9.+_-]+$ ]]
# Validate the exact same RPM macros before compiling the kernel and modules.
rpm_args=(
    --define "_topdir $repo/work/rpm" --define "_rpmdir $repo/out"
    --define "stage $repo/work/modules" --define "krel $krel"
    --define "pkgver ${krel//-/.}" "$repo/kernel/sl7.spec"
)
echo "Checking kernel RPM metadata for $krel"
rpmspec --parse "${rpm_args[@]}" > /dev/null
time make -s -j"${JOBS:-$(nproc)}" Image modules
[[ $(make -s kernelrelease) == "$krel" ]] || { echo "Kernel release changed during build"; exit 1; }
time make -s -j"${JOBS:-$(nproc)}" INSTALL_MOD_PATH="$repo/work/modules/usr" INSTALL_MOD_STRIP=1 modules_install
dir="$repo/work/modules/usr/lib/modules/$krel"
test -s "$dir/kernel/drivers/hid/spi-hid/spi-hid.ko"
test -n "$(modinfo -F signer "$dir/kernel/drivers/hid/spi-hid/spi-hid.ko")"
unlink "$dir/build" || true
install -m644 arch/arm64/boot/Image "$dir/vmlinuz"
install -m644 "$qcom/$dtb" .config "$dir/"
echo "$krel" > "$repo/out/release"
cd "$repo"
rpmbuild -bb "${rpm_args[@]}"
