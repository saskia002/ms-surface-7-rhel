# Fedora Workstation for Surface Laptop 7 (ARM64)

Experimental Fedora 45 Workstation remix for **model 2036, X1P-64-100, 13.8-inch Romulus13, ITCH MSHW0468**. The target is a 10-core machine with Adreno X1-85 and a 2304 × 1536 display. Do not use this tree for the Elite, 15-inch, Intel, Surface Pro or GTCH panel variants.

**The new boot chain and Qualcomm changes still require a physical Surface boot test.** This is a development image with Fedora's signed shim and GRUB, a custom unified kernel image (UKI) that requires owner enrollment for Secure Boot, and an offline installer. Keep Windows and recovery media. Test the live environment first. [Hardware matrix and source notes](docs/hardware.md) · [Manual workflow](https://github.com/saskia002/ms-surface-7-rhel/actions)

## License

Unless a file states otherwise, this project's original code, scripts, configuration and documentation are licensed under the [GNU General Public License, version 2 only](LICENSE) (`GPL-2.0-only`).

Third-party components retain their own licenses. This includes Linux and its syscall exception, upstream Device Tree sources, iptsd and Fedora packages. The project license grants no permission to redistribute proprietary firmware. Keep personalized images private.

## 1. Prepare private firmware in Windows

Use PowerShell from the repository root on the original laptop. The exporter checks the SKU and reads the DriverStore without changing drivers. It selects a single INF version per package by driver date and version. Administrative access should not normally be necessary.

```powershell
.\windows\Export-Firmware.ps1 -InventoryOnly
.\windows\Export-Firmware.ps1
py -3 tests\firmware.py private
```

If `private\romulus.cpio` and `private\manifest.csv` already exist, run the verification command. Move both aside before re-exporting after a driver upgrade or to pick up optional Iris video-decoder firmware (`qcvss8380.mbn`), if present in the Windows GPU package. Use Python 3.10+ and the standard library. The exported files stay under `private/`. Keep this directory, the personalized image and all local diagnostic logs off GitHub. Do not use `git add -f` on ignored files.

## 2. Build the public base

### GitHub Actions

Once the workflow is on the default branch, open **Actions → Fedora 45 Romulus13 → Run workflow** on main. Leave the checkbox clear for a build-only test. To download a successful build, select **Save image and RPMs in a new unpublished draft release** before starting. Open Releases as a repository maintainer and download the draft assets. A test-only run discards its output.

The workflow accepts manual runs on this public repository only, uses the standard `ubuntu-24.04-arm` runner, serializes runs and stops after 300 minutes. It uses no Actions cache or artifact uploads. The optional draft splits archives into 2000 MiB parts only when the GitHub per-file limit requires it. It does not publish a release. Review firmware redistribution rights and corresponding kernel source obligations before distributing builds. See [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) and [release limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github).

### Local build

Use a native ARM64 Linux machine with Docker, Internet access and ample scratch space (allow 30 GiB). Use a disposable builder. The rootfs stage requires SYS_ADMIN for temporary mounts in a private namespace. The build expects a fresh checkout without an existing `out/`. It mounts only the public source directories and the new output directory. It does not pass host block devices to Docker.

```bash
bash build.sh
```

The three containers build the kernel and iptsd RPMs, compose Fedora with DNF and dracut, then assemble and verify a GPT disk image. The output includes `out/romulus-f45.img.xz`, `SHA256SUMS`, package lists, resolved kernel configuration, board DTS and source revisions. Fedora repositories and the container tag move over time. The kernel and iptsd commits are pinned.

## 3. Personalize the image

Download `romulus-f45.img.xz` and `SHA256SUMS` into `out/`. Only images of 2 GiB or more are split for GitHub Releases. In that case download every numbered part (`.part-00`, `.part-01`, etc.) instead of the single archive. Do not unpack or join them manually. Older gzip releases are also supported. Do not mix builds. Leave space for the compressed download plus up to 8 GiB for the raw image. From the repository root run

```powershell
py -3 windows\prepare_image.py
```

The program streams the archive or its parts into a new regular file, verifies the compressed checksum, checks both GPT copies and locates a preallocated 48 MiB initramfs region inside `ROMULUS.EFI` on the FAT partition. It inserts the verified firmware archive there, reads it back and writes **`private/romulus-f45.img`**. Old releases with a standalone firmware slot can still be personalized but retain their old boot limitations. No USB device is opened. A failed run can leave a `.partial` file. Inspect and move that file before retrying. Checksums detect damaged downloads. Obtain the manifest from a trusted build.

## 4. Live boot

1. Back up your files and ensure you have your Windows recovery key. Only after deciding to erase a spare USB drive, open [Rufus](https://rufus.ie/) for Windows ARM64. Under **Device**, verify the USB drive model and capacity. Click **SELECT** and choose **`private/romulus-f45.img`** with your firmware. Click **START** and choose **DD Image mode** if prompted. This overwrites the selected drive. Decline any Windows prompt to format the Linux partition.
2. Use a separate USB keyboard and mouse for first boot and have a USB Ethernet adapter available. The built-in keyboard may not operate in GRUB or MokManager. The default entry starts after ten seconds. Use the Surface one-time USB boot option when available. See [Microsoft USB boot guidance](https://support.microsoft.com/en-us/surface/boot-surface-from-a-usb-device-1207913c-b179-9c07-7936-2a54e8c1f5ad).
3. For Secure Boot, keep it enabled in Surface UEFI and choose the Microsoft and third-party CA option so Fedora's signed shim is trusted. From GRUB choose **Secure Boot | Enroll this image in MokManager**, choose **Enroll hash from disk**, select this USB's `ROMULUS.EFI` in the root of its FAT partition, review and confirm the enrollment, then reboot. Each changed personalized UKI has a new hash. Enroll only media you built or verified. Do not disable shim validation. If firmware or GRUB rejects the loader itself, record the exact message.
4. GRUB chainloads the UKI, which contains the ARM64 Image, Plus DTB, live initramfs, private firmware archive and fixed boot profiles. The default keeps early logs visible and preserves Qualcomm clocks and power domains during bring-up. If the panel goes blank, select **Basic graphics** (disable MSM modesetting and keep the firmware framebuffer). **Verbose boot** starts without GNOME and shows dracut and kernel messages, with an automatic live text login. **Qualcomm recovery** also disables DSP remoteproc and MSM to isolate suspected probe or display failures; audio, charging/battery reporting and some USB-C functions may be unavailable in this mode. Use it briefly for diagnosis, with power connected.
5. In a terminal run `sudo /usr/local/sbin/romulus-check` and `sudo journalctl -k -b` for privileged logs. Verify Secure Boot via `mokutil --sb-state` and kernel lockdown via `cat /sys/kernel/security/lockdown`. Check for ten online CPUs, keyboard and pointer input, working display, storage and battery state. Review output for identifying data before sharing it. Stop if storage is unstable, cooling fails or the battery cannot be monitored.

The second partition contains `LiveOS/squashfs.img` with a temporary writable overlay. Live login has passwordless sudo and sleep is masked. The enrolled hash covers the UKI including the DTB, kernel command line and personalized firmware. Kernel modules are signed by the per-build kernel key. The live root filesystem and installed ext4 root are separate from the UKI and are not authenticated with dm-verity.

## 5. Optional offline deployment to a dedicated drive

This release uses a terminal installer. **It requires an already prepared, empty, dedicated GPT disk.** The current Windows disk and its existing EFI partition are unsuitable. The installer cannot shrink Windows, partition, format, encrypt or configure dual boot. It expects exactly two partitions on the target disk, an empty FAT32 EFI System Partition (suggested 1 GiB) and empty ext4 with more than 20 GiB available. Use a separate external SSD. The live USB remains the source.

Identify the target with `lsblk -o NAME,MODEL,SIZE,TYPE,FSTYPE,PARTTYPE,UUID,MOUNTPOINTS`. Substitute verified UUIDs below. Do not run these commands against a disk containing data.

```bash
sudo mkdir -p /mnt/romulus /mnt/romulus-esp
sudo mount /dev/disk/by-uuid/ROOT_UUID /mnt/romulus
sudo mount /dev/disk/by-uuid/ESP_UUID /mnt/romulus-esp
sudo /usr/local/sbin/romulus-install myusername
```

Read the target summary and confirm only if both devices are correct. Supply a new password at the prompt. Deployment unpacks the immutable base, copies private firmware, creates a wheel user, writes fstab, rebuilds the initramfs and installs the signed removable-media shim at `EFI/BOOT/BOOTAA64.EFI`, signed GRUB and MokManager, plus the installed UKI in `EFI/romulus/` on the empty ESP. It creates no NVRAM entry. For Secure Boot, use the installed GRUB enrollment menu and enroll the versioned UKI hash on that ESP before booting it. On failure inspect the partially populated target before retrying. On success unmount both targets, shut down, disconnect the live drive and select the new disk. Allow time for SELinux relabelling and a possible reboot.

## Updates and rollback

Use `sudo dnf upgrade` for Fedora packages. To update the board kernel, build a newer revision and install its matching RPM explicitly using `sudo dnf install ./kernel-romulus-*.aarch64.rpm` with only the desired RPM in the directory. Verify the checksum against the draft first. Use the same approach for iptsd. No public RPM repository or automatic kernel security updates are provided.

The kernel RPM installs a versioned Image, DTB and modules. Its post-transaction hook invokes `romulus-boot` on installed systems. The hook generates a fresh UKI including board firmware, verifies the GRUB configuration, then replaces the menus on the ESP. Keep the ESP mounted and allow space for multiple UKIs (a 1 GiB ESP is recommended). Verify `/boot/romulus.cfg` and retain a known-good older package before rebooting. Enroll the new UKI hash before booting under Secure Boot. Select an earlier enrolled entry to roll back. Stock Fedora kernels do not inherit these changes. Never remove the running or last known-good kernel.

## Validation

```bash
python3 -m unittest discover -s tests -v
python3 tests/firmware.py private
```

The local firmware test skips itself on public CI. The build additionally checks required Kconfig options, the compiled tree, SPI module, initramfs modules, EFI architecture, filesystem metadata, FAT chain, GPT CRCs and compressed image. A passed build still requires a cold boot and hardware tests.
