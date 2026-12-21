import tempfile
import gzip
import lzma
import hashlib
import io
import struct
import zlib
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from kernel import check, prepare, wifi
from firmware import verify
from image import check as check_image, uki_slot, slot, CAPACITY
from windows.prepare_image import decompress, NAME, LEGACY


class RomulusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.board = self.d / "x1e80100-microsoft-romulus13.dts"
        self.board.write_text('/dts-v1/;\n#include "x1e80100-microsoft-romulus.dtsi"\n'
                              '/ { model = "Elite"; compatible = "microsoft,romulus13", "qcom,x1e80100"; };\n')
        self.wiring = self.d / "x1e80100-microsoft-romulus.dtsi"
        self.wiring.write_text('#include "hamoa.dtsi"\n&spi19 { status = "okay"; };\n'
                               '&remoteproc_adsp { firmware-name = "qcom/x1e80100/microsoft/Romulus/qcadsp8380.mbn"; };\n')
        (self.d / "Makefile").write_text("")

    def test_prepare(self):
        old = self.board.read_bytes()
        prepare.prepare(self.d)
        prepare.prepare(self.d)
        body = (self.d / (prepare.TARGET + ".dts")).read_text()
        self.assertIn('include "x1p64100.dtsi"', body)
        self.assertEqual(body.count("touchscreen@34"), 1)
        self.assertIn('interrupts = <38 IRQ_TYPE_LEVEL_LOW>', body)
        shared = (self.d / "sl7-wiring.dtsi").read_text()
        self.assertIn("&spi19", shared)
        self.assertIn("microsoft/qcadsp8380.mbn", shared)
        self.assertNotIn("hamoa.dtsi", shared)
        self.assertEqual(self.board.read_bytes(), old)
        self.assertEqual((self.d / "Makefile").read_text().count(prepare.TARGET), 1)
        fallback = (self.d / "x1p64100.dtsi").read_text()
        self.assertEqual(fallback.count("/delete-node/ core3;"), 2)
        for label in ["cpu7", "cpu11", "cpu_pd7", "cpu_pd11"]:
            self.assertIn("/delete-node/ &" + label + ";", fallback)

    def test_prefer_native_topology(self):
        native = self.d / "x1p64100.dtsi"
        native.write_text("native")
        prepare.prepare(self.d)
        self.assertEqual(native.read_text(), "native")

    def test_normalize_firmware_in_board_override(self):
        with self.board.open("a") as out:
            out.write('&iris { firmware-name = "qcom/x1e80100/microsoft/Romulus/qcvss8380.mbn"; };\n')
        prepare.prepare(self.d)
        tree = (self.d / (prepare.TARGET + ".dts")).read_text()
        self.assertIn("qcom/x1e80100/microsoft/qcvss8380.mbn", tree)
        self.assertNotIn("microsoft/Romulus/", tree)

    def test_reject_wrong_panel(self):
        with self.wiring.open("a") as out:
            out.write("&spi10 { touchscreen@0 {}; };")
        with self.assertRaises(ValueError):
            prepare.prepare(self.d)

    def test_reject_unknown_layout(self):
        self.wiring.write_text("")
        with self.assertRaises(ValueError):
            prepare.prepare(self.d)

    def test_cpu_and_itch_validation(self):
        names = ["cpu@" + x for x in "0 100 200 300 10000 10100 10200 20000 20100 20200".split()]
        props = {"compatible": "microsoft,romulus13-x1p64100", "i2c8": "/i2c", "tlmm": "/gpio",
                 "status": "okay", "phandle": "a", "interrupt-parent": "a",
                 "reg": "34", "hid-descr-addr": "0", "interrupts": "26 8", "clock-frequency": "400000"}

        def get(path, key, kind="s"):
            if key == "reg" and path.startswith("/cpus/"):
                return "0 " + path.split("@")[1]
            if key == "compatible" and path != "/":
                return "hid-over-i2c"
            return props[key]

        check.validate(get, lambda path: names)
        for extra in [["cpu@10300"], ["cpu@20300"], ["cpu@10300", "cpu@20300"]]:
            with self.assertRaises(ValueError):
                check.validate(get, lambda path: names + extra)
        for prop in ["interrupts", "hid-descr-addr", "clock-frequency", "interrupt-parent", "reg"]:
            saved = props[prop]
            props[prop] = "bad"
            with self.assertRaises(ValueError):
                check.validate(get, lambda path: names)
            props[prop] = saved

    def test_wifi_scoping(self):
        source = ("static int ath12k_core_rfkill_config(struct ath12k_base *ab)\n{\n"
                  "if (ath12k_acpi_get_disable_rfkill(ab))\nreturn 0;\n}\nab->id.subsystem_device,")
        output = wifi.adapt(source)
        self.assertIn('of_machine_is_compatible("microsoft,romulus13-x1p64100")', output)
        self.assertIn("sl7_bdf_3378 && ath12k_sl7_target(ab)", output)
        self.assertIn("sl7_skip_rfkill && ath12k_sl7_target(ab)", output)
        with self.assertRaises(ValueError):
            wifi.adapt(output)

    def test_bad_image(self):
        path = self.d / "image"
        path.write_bytes(bytes(4096))
        with self.assertRaises(ValueError):
            check_image(path)

    def test_image_downloads(self):
        data = b"example payload" * 500000
        for name, compress in [(NAME, lzma.compress), (LEGACY, gzip.compress)]:
            with self.subTest(name=name):
                compressed = compress(data)
                sums = self.d / "SHA256SUMS"
                sums.write_text(hashlib.sha256(compressed).hexdigest() + "  " + name)
                archive = self.d / name
                archive.write_bytes(compressed)
                output = io.BytesIO()
                decompress(self.d, output)
                self.assertEqual(output.getvalue(), data)
                middle = len(compressed) // 2
                first = self.d / (name + ".part-00")
                second = self.d / (name + ".part-01")
                second.write_bytes(compressed[middle:])
                with self.assertRaises(ValueError):
                    decompress(self.d, io.BytesIO())
                archive.unlink()
                with self.assertRaises(ValueError):
                    decompress(self.d, io.BytesIO())
                first.write_bytes(compressed[:middle])
                output = io.BytesIO()
                decompress(self.d, output)
                self.assertEqual(output.getvalue(), data)
                for tail in (compressed[middle:-1], compressed[middle:] + b"x"):
                    second.write_bytes(tail)
                    with self.assertRaises(ValueError):
                        decompress(self.d, io.BytesIO())
                second.write_bytes(compressed[middle:])
                sums.write_text("0" * 64 + "  " + name)
                with self.assertRaises(ValueError):
                    decompress(self.d, io.BytesIO())

    def test_gpt_and_fat(self):
        # A sparse synthetic disk containing just the fields read by the verifier.
        path = self.d / "test.img"
        size = 800 * 1024**2
        table = bytearray(16384)
        struct.pack_into("<QQ", table, 32, 2048, 1574911)
        struct.pack_into("<QQ", table, 160, 1574912, size // 512 - 2049)
        with path.open("wb") as disk:
            def put(offset, data):
                disk.seek(offset)
                disk.write(data)
            for loc, pos in [(512, 2), (size - 512, size // 512 - 33)]:
                header = bytearray(512)
                header[:8] = b"EFI PART"
                struct.pack_into("<I", header, 12, 92)
                struct.pack_into("<QIII", header, 72, pos, 128, 128, zlib.crc32(table))
                struct.pack_into("<I", header, 16, zlib.crc32(header[:92]))
                put(loc, header)
                put(pos * 512, table)
            base = 1048576
            put(base + 11, struct.pack("<HBHB", 512, 8, 32, 2))
            put(base + 36, struct.pack("<I", 1536))
            put(base + 44, struct.pack("<I", 2))
            put(base + 71, b"SL7EFI     ")
            fat = base + 32 * 512
            put(fat + 12, struct.pack("<12288I", *range(4, 12291), 0x0fffffff))
            root = fat + 3072 * 512
            put(root, b"SL7FW   CPI")
            put(root + 26, struct.pack("<HI", 3, 48 * 1024**2))
            put(root + 4096, b"070701")
            sb = 1574912 * 512 + 1024
            put(sb + 56, b"\x53\xef")
            put(sb + 120, b"SL7LIVE")
        check_image(path)
        with path.open("r+b") as disk:
            disk.seek(fat + 12)
            disk.write(bytes(4))
        with self.assertRaises(ValueError):
            check_image(path)

    def test_uki_firmware_reservation(self):
        # A synthetic PE32+ UKI with all four profiles and a single initrd.
        # The large initrd is represented by its section metadata.
        header = bytearray(1024)
        header[:2] = b"MZ"
        struct.pack_into("<I", header, 60, 64)
        header[64:68] = b"PE\0\0"
        names = [b".linux", b".dtb", b".sbat", b".cmdline",
                 b".profile", b".profile", b".profile", b".profile", b".initrd"]
        struct.pack_into("<HH", header, 68, 0xAA64, len(names))
        struct.pack_into("<H", header, 84, 240)
        struct.pack_into("<H", header, 88, 0x20B)
        table = 88 + 240
        image_size = 4096 + CAPACITY + 1024
        for i, name in enumerate(names):
            entry = table + 40 * i
            header[entry:entry + len(name)] = name
            size, start = (CAPACITY + 1024, 4096) if name == b".initrd" else (256, 1024 + i * 256)
            struct.pack_into("<IIII", header, entry + 8, size, 0, size, start)
        read = lambda offset, length: bytes(header[offset:offset + length])
        self.assertEqual(uki_slot(read, 0, image_size), (5120, CAPACITY))
        # ukify 262 can insert a main profile automatically: a separate
        # joined default profile would shift every GRUB profile number by one.
        extra = table + len(names) * 40
        header[extra:extra + 40] = header[table + 4 * 40:table + 5 * 40]
        struct.pack_into("<H", header, 70, len(names) + 1)
        with self.assertRaisesRegex(ValueError, "found 5 and 1"):
            uki_slot(read, 0, image_size)
        struct.pack_into("<H", header, 70, len(names))
        # Do not accept signed templates, a wrong architecture, duplicate
        # initrds or a section that would extend past the FAT file.
        for index, value in [(68, b"\x64\x86"), (88 + 144, b"\x01"),
                             (table + 4 * 40, b".initrd\0"), (table + 8 * 40 + 16, b"\xff\xff\xff\xff")]:
            saved = header[index:index + len(value)]
            header[index:index + len(value)] = value
            with self.assertRaises(ValueError):
                uki_slot(read, 0, image_size)
            header[index:index + len(value)] = saved
        # Exercise the actual FAT lookup used by the Windows personalizer.
        path = self.d / "uki.fat"
        cluster = 4096
        fat = 32 * 512
        data = fat + 3072 * 512
        start = data + cluster
        count = (image_size + cluster - 1) // cluster
        with path.open("w+b") as disk:
            disk.truncate(start + count * cluster)
            def put(offset, payload):
                disk.seek(offset)
                disk.write(payload)
            def read(offset, length):
                disk.seek(offset)
                return disk.read(length)
            put(11, struct.pack("<HBHB", 512, 8, 32, 2))
            put(36, struct.pack("<I", 1536))
            put(44, struct.pack("<I", 2))
            put(fat + 12, struct.pack(f"<{count}I", *range(4, 3 + count), 0x0FFFFFFF))
            put(data, b"ROMULUS EFI")
            put(data + 26, struct.pack("<HI", 3, image_size))
            put(start, header)
            offset, size = slot(read, 0)
            self.assertEqual((offset, size), (start + 5120, CAPACITY))
            put(offset, b"070701")
            self.assertEqual(read(offset, 6), b"070701")
            put(fat + 12, struct.pack("<I", 99))
            with self.assertRaises(ValueError):
                slot(read, 0)

    def test_grub_uses_uki_profiles(self):
        config = (ROOT / "build/live.cfg").read_text()
        self.assertNotIn("devicetree ", config)
        self.assertNotIn("initrd ", config)
        self.assertEqual(config.count("chainloader /ROMULUS.EFI"), 4)
        for profile in (1, 2, 3):
            self.assertIn(f"chainloader /ROMULUS.EFI @{profile}", config)
        self.assertIn("chainloader /EFI/BOOT/mmaa64.efi", config)
        builder = (ROOT / "runtime/romulus-uki").read_text()
        self.assertIn("--profile=$'ID=main\\nTITLE=Fedora Workstation'", builder)
        self.assertNotIn('profile 0 ', builder)
        self.assertEqual(builder.count('--join-profile='), 3)
        for parameter in ("clk_ignore_unused", "pd_ignore_unused", "plymouth.enable=0",
                          "rd.driver.blacklist=msm", "module_blacklist=msm,qcom_q6v5_pas",
                          "systemd.unit=multi-user.target"):
            self.assertIn(parameter, builder)

    def test_kernel_rpm_release(self):
        # This release caused RPM's "double separator" error on the first ARM run.
        release = "7.3.0-rc3-sl7-557ed1f34d-1.1+"
        spec = (ROOT / "kernel/sl7.spec").read_text()
        expanded = spec.replace("%{krel}", release).replace("%{pkgver}", release.replace("-", "."))
        for line in expanded.splitlines():
            if line.startswith(("Version:", "Release:", "Provides:", "Requires:")):
                self.assertNotIn(release, line)
        self.assertIn("Version: 7.3.0.rc3.sl7.557ed1f34d.1.1+", expanded)
        self.assertIn("/usr/lib/modules/" + release, expanded)
        self.assertIn("depmod -a " + release, expanded)
        self.assertIn("romulus-boot " + release, expanded)

    def test_cost_controls(self):
        workflow = (ROOT / ".github/workflows/romulus.yml").read_text()
        self.assertIn("github.event.repository.private == false", workflow)
        self.assertIn("runs-on: ubuntu-24.04-arm", workflow)
        for word in ["upload-artifact", "actions/cache", "push:", "schedule:", "pull_request:"]:
            self.assertNotIn(word, workflow)

    @unittest.skipUnless((ROOT / "private/romulus.cpio").is_file(), "Local firmware only")
    def test_export_and_tamper(self):
        private = ROOT / "private"
        verify(private)
        (self.d / "manifest.csv").write_bytes((private / "manifest.csv").read_bytes())
        copy = bytearray((private / "romulus.cpio").read_bytes())
        copy[len(copy) // 2] ^= 1
        (self.d / "romulus.cpio").write_bytes(copy)
        with self.assertRaises(ValueError):
            verify(self.d)


if __name__ == "__main__":
    unittest.main()
