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
dnf -y --installroot="$root" --releasever=45 --use-host-config \
    --setopt=install_weak_deps=False --setopt=keepcache=False \
    --exclude=kernel-core --exclude=kernel-modules\* --exclude=kernel-debug\* \
    install "$PWD"/out/aarch64/*.rpm @core @gnome-desktop @workstation-product \
    fedora-release-workstation fedora-repos fedora-gpg-keys dnf5 sudo /usr/bin/passwd shadow-utils \
    grub2-tools grub2-tools-extra grub2-efi-aa64-modules dracut dracut-live \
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
install -m755 runtime/romulus-{install,check,live,boot} "$root/usr/local/sbin/"
install -m755 runtime/92romulus/*.sh "$root/usr/lib/dracut/modules.d/92romulus/"
echo 'add_dracutmodules+=" romulus "' > "$root/etc/dracut.conf.d/92romulus.conf"
systemctl --root="$root" enable romulus-live.service gdm.service NetworkManager.service bluetooth.service
systemctl --root="$root" set-default graphical.target
mkdir -p "$root"/{proc,sys,dev,run,boot}
install -m644 build/live.cfg "$root/boot/live.cfg"
unshare --mount --propagation private bash -eu -s "$root" "$k" <<'INIT'
for fs in dev sys proc; do mount --rbind "/$fs" "$1/$fs"; done
chroot "$1" depmod -a "$2"
chroot "$1" dracut --no-hostonly --force --add 'dmsquash-live romulus' --zstd /boot/live.img "$2"
chroot "$1" lsinitrd -m /boot/live.img > out/initrd.txt
grep -Eq '^[[:space:]]*dmsquash-live[[:space:]]*$' out/initrd.txt
grep -Eq '^[[:space:]]*romulus[[:space:]]*$' out/initrd.txt
chroot "$1" grub2-script-check /boot/live.cfg
chroot "$1" grub2-mkstandalone -O arm64-efi --locales="" --fonts="" -o /boot/BOOTAA64.EFI "boot/grub/grub.cfg=/boot/live.cfg"
INIT
mv "$root/boot/live.img" out/initrd.img
mv "$root/boot/BOOTAA64.EFI" out/
cp "$root/usr/lib/modules/$k/vmlinuz" out/Image
cp "$root/usr/lib/modules/$k/x1p64100-microsoft-romulus13.dtb" out/
rpm --root "$root" -qa | sort > out/packages.txt
: > "$root/etc/machine-id"
# Label the offline filesystem before creating the immutable live base.
chroot "$root" setfiles -F /etc/selinux/targeted/contexts/files/file_contexts /
mksquashfs "$root" out/squashfs.img -noappend -comp zstd -Xcompression-level 8 -no-progress -no-recovery
unsquashfs -s out/squashfs.img
