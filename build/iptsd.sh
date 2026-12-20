#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest=$PWD/work/iptsd-stage
dnf -y install gcc-c++ git-core cmake ninja-build meson pkgconf-pkg-config \
    rpm-build 'pkgconfig(systemd)' 'pkgconfig(udev)' 'cmake(CLI11)' 'cmake(Microsoft.GSL)' \
    'pkgconfig(fmt)' 'pkgconfig(spdlog)' 'pkgconfig(eigen3)' 'pkgconfig(inih)'
bash build/fetch.sh iptsd
echo "iptsd $(git -C work/iptsd rev-parse HEAD)" >> out/sources.txt
meson setup work/iptsd/build work/iptsd --prefix=/usr --sysconfdir=/etc \
    --buildtype=release -Ddebug_tools=calibrate -Dservice_manager=systemd
meson compile -C work/iptsd/build -j 2
DESTDIR="$dest" meson install -C work/iptsd/build
test -x "$dest/usr/bin/iptsd"
test -f "$dest/usr/lib/systemd/system/iptsd@.service"
find "$dest" -name '*.rules' | grep -q .
rpmbuild -bb --define "_topdir $PWD/work/rpm" --define "_rpmdir $PWD/out" \
    --define "stage $dest" --define "revision $(git -C work/iptsd rev-parse --short HEAD)" build/iptsd.spec
