# Romulus13 hardware and patch ledger

Target reviewed on 2026-12-20. Windows inventory confirmed SKU 2036, ACPI MSHW0084, MSHW0238, MSHW0468, OVTI 02C1 / MSHW0470 and PCI 17cb:1107 subsystem 17cb:1107. A Windows identifier establishes presence only.

**Working** requires a recorded test on this Fedora build and physical machine. **Experimental** means an integration exists and needs hardware validation. **Untested** means no specific evidence of usable behavior here. **Unavailable** means this build does not provide the requested function. No Linux hardware row has reached Working.

| Component | State | Integration and acceptance test |
|---|---|---|
| Windows firmware export | Working | Ten files exported on model 2036 and individually verified against SHA-256. |
| ARM64 UEFI, CPU topology | Experimental | Fedora signed shim/GRUB, owner-enrolled UKI with regular EL1 tree. Verify Secure Boot and ten unique cores in sysfs. |
| Display and brightness | Experimental | Firmware framebuffer and MSM with early display clocks, panel drivers and GPU firmware. Check resolution, brightness range, panel power and return from blanking. |
| Adreno X1-85, OpenGL, Vulkan | Experimental | Mesa Freedreno and Turnip, GPU ZAP firmware. Confirm hardware renderer with glxinfo and vulkaninfo. |
| NVMe | Experimental | Qualcomm PCIe, PHY and NVMe. Verify read stability without mounting Windows read-write. |
| USB-A and USB-C data | Experimental | GENI, DWC3, xHCI and storage. Check both orientations and hotplug. |
| USB-C DisplayPort | Untested | Verify external monitor, audio and reconnect separately. |
| Surface Connect data and dock | Untested | No dock-specific changes. Test charging independently of data. |
| Keyboard | Experimental | UART2 Surface SAM, registry and Surface HID. Verify key rollover and wake. |
| Fn keys, backlight, volume | Untested | Confirm key events with libinput and inspect LED class devices. |
| Touchpad, gestures, click | Experimental | SPI19 QSPI, GPI DMA, SPI HID, iptsd and libinput. Check drag, edge tracking and multi-finger gestures. |
| Haptic feedback | Untested | A click event does not establish motor control. No custom actuator driver. |
| ITCH multitouch | Experimental | I2C8, HID descriptor zero, address 0x34, active-low GPIO38. Verify simultaneous contacts and coordinate alignment. |
| RGB camera | Experimental | OV02C10, CSI PHY4, CAMSS, libcamera and PipeWire. Check cam -l, image quality and privacy indicator before use. |
| IR camera and face login | Unavailable | No confirmed IR pipeline or biometric integration. |
| Wi-Fi | Experimental | WCN7850 ath12k, Fedora firmware. Check board lookup, rfkill, association and resume. |
| Bluetooth | Experimental | UART14 QCA and BlueZ. Check address stability, pairing and audio. |
| Speakers, microphone, volume | Experimental | SoundWire, WSA8845, WCD9385, ADSP, ALSA UCM and PipeWire. Verify routing and protection before speaker playback. Use low volume. |
| Battery gauge, AC charging | Experimental | PMIC GLINK, ADSP and battmgr. Compare percentage and charger status on connect and unplug. |
| Power profiles, cooling | Untested | Check TuneD, thermal zones, fan and throttling before load tests. |
| Lid and suspend/resume | Untested | Live sleep masked. Test on a dedicated installation after saving work. Check input, graphics, Wi-Fi and wake drain across multiple cycles. |
| RTC and sensors | Untested | Compare RTC across cold boots. Check IIO and HID sensor enumeration. |

## Source decisions

- [Fedora Workstation](https://fedoraproject.org/workstation/download/) supplies the ARM64 userspace. This project composes Fedora 45 packages for a dedicated board. Fedora's generic ARM64 support does not certify this laptop.
- [Linux releases](https://www.kernel.org/) and [the December ten-core submission](https://lists.openwall.net/linux-kernel/2026/12/07/839) were reviewed. The December mainline development series was 7.4. The newer release number alone does not establish complete QSPI support. [ELLX 7.3.0-rc3](https://github.com/ProgrammerIn-wonderland/ELLX-Kernel/tree/557ed1f34df3fe9abe544955d672da28898b1311) is the pinned development baseline. Review fixes and rebase before relying on it for daily use.
- [Jizhou Tong's topology report](https://lists.openwall.net/linux-kernel/2026/12/07/839) identifies absent MPIDRs 0x10300 and 0x20300. kernel/prepare.py isolates shared board wiring, inserts the Plus SoC and retains the Romulus13 fallback for SAM. kernel/x1p64100.dtsi removes the absent CPU, power-domain and CPU-map nodes on the older ELLX base. A native Plus include takes precedence. The regular tree targets EL1. No EL2 loader is provided.
- [ITCH v2](https://lkml.iu.edu/2609.3/14494.html) supplies the wiring used in kernel/itch.dtsi. The generic I2C HID driver handles the panel. Do not add a GTCH SPI10 overlay.
- [QSPI RFC](https://lists.openwall.net/linux-kernel/2026/11/05/3628) explains the controller dependency. The pinned ELLX tree already contains SPI19, GENI QSPI, SPI HID and a SAM registry group for the keyboard and fan. [Alex Lentz's iptsd](https://github.com/alex-lentz/iptsd/tree/3663e96e758145801c3cb1ce7c72f362d0d4a5f5) supplies click parsing, automatic udev activation and wake handling. For calibration use `sudo iptsd-foreach -t touchpad -- echo {}` and run `sudo iptsd-calibrate /dev/hidrawN` only on the identified device. Rebooting through Windows may be needed after a failed resume.
- [OV02C10 patches 0004 and 0005](https://github.com/bryce-hoehn/linux-surface-laptop-7/tree/main/patches/outgoing/ov02c10) correspond to the camera graph and selection metadata already in ELLX. The build checks both instead of reapplying them. No third-party tuning profile has been validated. [Community reports](https://github.com/bryce-hoehn/linux-surface-laptop-7) describe a camera indicator also used as a panic LED. Do not assume it reliably signals capture.
- [Firmware inventory](https://github.com/bryce-hoehn/linux-surface-laptop-7/blob/main/romulus-firmware-extract.sh) informed the local export. ELLX requests DSP files under microsoft/Romulus and the GPU file under microsoft. The build normalizes both paths to microsoft. The initramfs uses /usr/lib/firmware/updates/qcom/x1e80100/microsoft. The kernel PD mapper is enabled to avoid a second userspace mapper. Windows WLAN calibration candidates and Bluetooth NVM variants are intentionally not guessed or redistributed.
- [Board alias](https://github.com/bryce-hoehn/linux-surface-laptop-7/blob/main/fix-board-2-wifi.sh) and [rfkill workaround](https://github.com/bryce-hoehn/linux-surface-laptop-7/blob/main/patches/0001-wifi-rfkill-hack.patch) informed kernel/wifi.py. This implementation keeps the Fedora board file intact. It adds two default-off parameters restricted to this DT compatible and PCI subsystem. Inspect the boot log first. Only if the exact board record is missing and a matching board is independently confirmed, the experimental `ath12k.sl7_bdf_3378=1` parameter selects subsystem 3378 for QMI chip 2 board 255. This is not a measurement of antenna calibration. Do not enable it without confirming radio compatibility. The independent `ath12k.sl7_skip_rfkill=1` skips firmware rfkill setup for a diagnosed false hardware block. Respect real radio restrictions. Remove the parameters to revert.
- [Debian Romulus13](https://github.com/ilnmors/surface-laptop7-debian) and [Ubuntu bring-up notes](https://aussicht.horizontblau.de/2026/11/01/surface-laptop-7-linux/?lang=en) describe other userspaces and panel variants. Their binaries, keys, firmware and suspend overrides are excluded.
- GRUB's earlier boot function forwarded only its first argument. The new [multi-profile UKI](https://www.freedesktop.org/software/systemd/man/systemd-stub.html) embeds the board DTB, initramfs, kernel and complete command lines. Fedora's signed shim and GRUB load it, with the owner enrolling its personalized hash via MokManager under Secure Boot. This avoids GRUB's restricted external DTB command. See the [Debian device tree loading notes](https://wiki.debian.org/DebianKernel/DeviceTreeLoading).
- [Snapdragon bring-up reports](https://github.com/dwhinham/archiso-aarch64-sp11/issues/1) describe a blank panel after initramfs and suggest retaining Qualcomm clocks and power domains. All profiles use `clk_ignore_unused pd_ignore_unused` as temporary bring-up workarounds, with potential increased power consumption. Basic graphics and text-only diagnostics prevent the MSM module from loading at all, retaining the firmware framebuffer if the EFI display information is usable. Qualcomm recovery also prevents loading PAS remoteproc to isolate DSP-related hangs.
- [Surface Laptop 7 firmware notes](https://github.com/Johnson-Anthony/surface-laptop-7-x1e-linux/blob/main/docs/firmware.md) identify early Adreno A705 firmware and optional Iris firmware. The build checks that both gen70500 public GPU files are in the initramfs. The existing private archive remains supported, and the exporter optionally includes the Windows Iris blob when available.

## Record a result

Record the build commit, kernel release, firmware driver versions, cold/warm boot, expected action and observed result. Include the relevant filtered log with identifiers removed. Track installer and installed-system results separately. An enumerated device alone does not establish functionality.
