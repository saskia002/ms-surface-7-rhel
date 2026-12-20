Name: kernel-romulus
Version: %{pkgver}
Release: 1%{?dist}
Summary: Surface Laptop 7 X Plus kernel, modules and ITCH device tree
License: GPL-2.0-only
ExclusiveArch: aarch64
# The full kernel release can contain multiple dashes. Keep it in paths
# and scriptlets only, never in an RPM versioned dependency.
Provides: kernel = %{version}-%{release}
Provides: installonlypkg(kernel)
Requires(post): kmod
AutoReqProv: no
%global debug_package %{nil}
%global __os_install_post %{nil}

%description
ELLX ARM64 kernel with the ten-core Microsoft Romulus13 device tree.

%install
mkdir -p %{buildroot}/usr/lib/modules
cp -a %{stage}/usr/lib/modules/%{krel} %{buildroot}/usr/lib/modules/

%post
depmod -a %{krel}

%posttrans
if [ -f /etc/romulus-installed ] && [ -x /usr/local/sbin/romulus-boot ]; then
    /usr/local/sbin/romulus-boot %{krel} || exit 1
fi

%files
/usr/lib/modules/%{krel}
