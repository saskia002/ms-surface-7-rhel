#!/usr/bin/env bash
# Stage 2 runs in a fresh container. Only the RPMs and public build metadata cross stages.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -m) == aarch64 && ! -e work/root ]]
dnf -y install squashfs-tools util-linux findutils systemd rpm
root=$PWD/work/root
k=$(cat out/release)
[[ $k =~ ^[a-zA-Z0-9._+-]+$ && $k == *-sl7-* ]]
mkdir -p "$root"
time dnf -y --installroot="$root" --releasever=45 --use-host-config --setopt=max_parallel_downloads=10 \
    --setopt=install_weak_deps=False --setopt=keepcache=False \
    --exclude=kernel-core --exclude=kernel-modules\* --exclude=kernel-debug\* \
    install "$PWD"/out/aarch64/*.rpm @core @gnome-desktop @workstation-product \
    fedora-release-workstation fedora-repos fedora-gpg-keys dnf5 sudo /usr/bin/passwd shadow-utils \
    grub2-tools grub2-tools-extra grub2-efi-aa64 shim-aa64 mokutil \
    systemd-ukify systemd-boot-unsigned dracut dracut-live cpio \
    systemd-udev kmod util-linux squashfs-tools e2fsprogs dosfstools zstd xz \
    selinux-policy-targeted policycoreutils selinux-policy policycoreutils-python-utils \
    linux-firmware atheros-firmware qcom-firmware alsa-ucm alsa-utils \
    NetworkManager-wifi NetworkManager-bluetooth bluez wpa_supplicant wireless-regdb \
    gdm gnome-shell gnome-session-wayland-session gnome-control-center gnome-initial-setup \
    firefox nautilus ptyxis gnome-software gnome-text-editor google-noto-sans-fonts \
    pipewire pipewire-alsa pipewire-pulseaudio wireplumber pipewire-plugin-libcamera \
    libcamera libcamera-tools v4l-utils libinput-utils pciutils usbutils \
    mesa-dri-drivers mesa-vulkan-drivers vulkan-tools glx-utils qrtr \
    upower tuned-ppd iio-sensor-proxy
install -Dm644 runtime/romulus-live.service "$root/usr/lib/systemd/system/romulus-live.service"
install -d "$root/usr/local/sbin" "$root/usr/lib/dracut/modules.d/92romulus" "$root/etc/dracut.conf.d"
install -m755 runtime/romulus-{install,check,live,boot,uki} "$root/usr/local/sbin/"
install -m755 runtime/92romulus/*.sh "$root/usr/lib/dracut/modules.d/92romulus/"
echo 'add_dracutmodules+=" romulus "' > "$root/etc/dracut.conf.d/92romulus.conf"
systemctl --root="$root" enable romulus-live.service gdm.service NetworkManager.service bluetooth.service
systemctl --root="$root" set-default graphical.target
mkdir -p "$root"/{proc,sys,dev,run,boot}
install -m644 build/live.cfg "$root/boot/live.cfg"
# Keep the distribution-signed binaries intact and available for deployment.
install -d "$root/usr/share/romulus/efi"
for binary in shimaa64.efi grubaa64.efi mmaa64.efi; do
    install -m644 "$root/boot/efi/EFI/fedora/$binary" "$root/usr/share/romulus/efi/$binary"
done
unshare --mount --propagation private bash -eu -s "$root" "$k" <<'INIT'
for fs in dev sys proc; do mount --rbind "/$fs" "$1/$fs"; done
chroot "$1" depmod -a "$2"
chroot "$1" dracut --no-hostonly --force --add 'dmsquash-live romulus' --zstd /boot/live.img "$2"
chroot "$1" lsinitrd -m /boot/live.img > out/initrd.txt
grep -Eq '^[[:space:]]*dmsquash-live[[:space:]]*$' out/initrd.txt
grep -Eq '^[[:space:]]*romulus[[:space:]]*$' out/initrd.txt
chroot "$1" lsinitrd /boot/live.img > out/initrd-files.txt
for firmware in gen70500_sqe.fw gen70500_gmu.bin; do
    grep -Fq "firmware/qcom/$firmware" out/initrd-files.txt
done
for driver in msm qcom_q6v5_pas; do
    grep -Eq "/${driver}[.]ko([.](xz|zst|gz))?([[:space:]]|$)" out/initrd-files.txt
done
chroot "$1" grub2-script-check /boot/live.cfg
# Append a fixed-size, empty newc archive inside the UKI. Windows personalization
# replaces this archive before the owner enrolls the UKI hash in MokManager.
chroot "$1" bash -ec '
    cpio -o -H newc </dev/null > /boot/firmware.cpio
    truncate -s 48M /boot/firmware.cpio
    truncate -s %4 /boot/live.img
    cat /boot/firmware.cpio >> /boot/live.img
    rm /boot/firmware.cpio
'
chroot "$1" /usr/local/sbin/romulus-uki "/usr/lib/modules/$2/vmlinuz" \
    "/usr/lib/modules/$2/x1p64100-microsoft-romulus13.dtb" /boot/live.img /boot/ROMULUS.EFI \
    'root=live:LABEL=SL7LIVE rd.live.image rd.live.overlay.overlayfs=1 rd.romulus.live=1 ro'
INIT
mv "$root/boot/ROMULUS.EFI" out/
rm "$root/boot/live.img"
cp "$root/usr/share/romulus/efi/shimaa64.efi" out/BOOTAA64.EFI
cp "$root/usr/share/romulus/efi/"{grubaa64.efi,mmaa64.efi} out/
rpm --root "$root" -qa | sort > out/packages.txt
: > "$root/etc/machine-id"
# Label the offline filesystem before creating the immutable live base.
chroot "$root" setfiles -F /etc/selinux/targeted/contexts/files/file_contexts /
mksquashfs "$root" out/squashfs.img -noappend -comp zstd -Xcompression-level 8 -no-progress -no-recovery
unsquashfs -s out/squashfs.img
