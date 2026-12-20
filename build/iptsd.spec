Name: iptsd-romulus
Version: 3.1.0
Release: 1.git%{revision}%{?dist}
Summary: Touchpad daemon with Surface click and wake support
License: GPL-2.0-or-later
Conflicts: iptsd
%global debug_package %{nil}

%description
Alex Lentz's iptsd fork for the Sensel touchpad on Surface Laptop 7.

%install
mkdir -p %{buildroot}
cp -a %{stage}/. %{buildroot}/
find %{buildroot} \( -type f -o -type l \) -printf '/%%P\n' > %{_builddir}/iptsd.list

%files -f %{_builddir}/iptsd.list
