"""Inspect both GPT headers and filesystems in a regular image, without mounting it."""
import struct
import sys
import zlib
from pathlib import Path

CAPACITY = 48 * 1024 * 1024


def uki_slot(read, base, size):
    """Find the reserved archive at the end of the unsigned ARM64 UKI initrd."""
    if read(base, 2) != b"MZ" or size < 512:
        raise ValueError("Invalid UKI DOS header")
    pe = struct.unpack("<I", read(base + 60, 4))[0]
    if not 64 <= pe <= size - 24 or read(base + pe, 4) != b"PE\0\0":
        raise ValueError("Invalid UKI PE header")
    machine, count = struct.unpack("<HH", read(base + pe + 4, 4))
    opt_size = struct.unpack("<H", read(base + pe + 20, 2))[0]
    opt = base + pe + 24
    table = opt + opt_size
    if machine != 0xAA64 or not 1 <= count <= 96 or opt_size < 152 or table + count * 40 > base + size:
        raise ValueError("Invalid ARM64 PE section table")
    if read(opt, 2) != b"\x0b\x02" or read(opt + 144, 8) != bytes(8):
        raise ValueError("Expected an unsigned PE32+ UKI before local enrollment")
    sections = {}
    for i in range(count):
        entry = read(table + i * 40, 40)
        name = entry[:8].rstrip(b"\0")
        virtual, _, raw, offset = struct.unpack_from("<IIII", entry, 8)
        if raw and (offset < table + count * 40 - base or offset + raw > size):
            raise ValueError("PE section outside UKI")
        sections.setdefault(name, []).append((virtual, raw, offset))
    for required in (b".linux", b".dtb", b".sbat", b".cmdline", b".initrd"):
        if required not in sections:
            raise ValueError(f"Missing UKI section {required!r}")
    initrds = len(sections[b".initrd"])
    profiles = len(sections.get(b".profile", []))
    if initrds != 1 or profiles != 4:
        raise ValueError(f"Expected four UKI profiles and one initrd, found {profiles} and {initrds}")
    virtual, raw, offset = sections[b".initrd"][0]
    if not CAPACITY < virtual <= raw or offset % 4 or virtual % 4:
        raise ValueError("Invalid UKI firmware reservation")
    return base + offset + virtual - CAPACITY, CAPACITY


def check(path):
    if not path.is_file():
        raise ValueError("Expected a regular file")
    size = path.stat().st_size
    with path.open("rb") as stream:
        def read(offset, length):
            stream.seek(offset)
            data = stream.read(length)
            if len(data) != length:
                raise ValueError("Truncated image")
            return data

        def header(offset):
            data = bytearray(read(offset, 512))
            if data[:8] != b"EFI PART":
                raise ValueError("Missing GPT")
            length, crc = struct.unpack_from("<II", data, 12)
            data[16:20] = bytes(4)
            if length != 92 or zlib.crc32(data[:length]) != crc:
                raise ValueError("Corrupt GPT header")
            start, count, width, checksum = struct.unpack_from("<QIII", data, 72)
            if count != 128 or width != 128:
                raise ValueError("Unexpected partition table geometry")
            entries = read(start * 512, count * width)
            if zlib.crc32(entries) != checksum:
                raise ValueError("Corrupt GPT table")
            return entries

        table = header(512)
        if table != header(size - 512):
            raise ValueError("GPT copies differ")
        first, end = struct.unpack_from("<QQ", table, 32)
        second, last = struct.unpack_from("<QQ", table, 160)
        if (first, end, second) != (2048, 1574911, 1574912) or last >= size // 512 - 33:
            raise ValueError("Unexpected partition layout")
        if read(first * 512 + 71, 11).strip() != b"SL7EFI":
            raise ValueError("Missing FAT boot volume")
        offset, capacity = slot(read, first * 512)
        if read(offset, 6) != b"070701" or offset + capacity > second * 512:
            raise ValueError("Invalid firmware slot")
        sb = second * 512 + 1024
        if read(sb + 56, 2) != b"\x53\xef" or read(sb + 120, 7) != b"SL7LIVE":
            raise ValueError("Missing live filesystem")


def slot(read, base):
    """Locate the reserved newc archive in a contiguous FAT32 file."""
    bpb = read(base, 512)
    sector, spc, reserved, fats = struct.unpack_from("<HBHB", bpb, 11)
    fat_size = struct.unpack_from("<I", bpb, 36)[0]
    root = struct.unpack_from("<I", bpb, 44)[0]
    if sector != 512 or spc not in (1, 2, 4, 8, 16, 32, 64) or root != 2 or fats != 2:
        raise ValueError("Unexpected FAT32 geometry")
    cluster = spc * sector
    fat = base + reserved * sector
    data = fat + fats * fat_size * sector
    entries = read(data, cluster)
    for i in range(0, cluster, 32):
        name = entries[i:i + 11]
        if name not in (b"SL7FW   CPI", b"ROMULUS EFI"):
            continue
        hi = struct.unpack_from("<H", entries, i + 20)[0]
        lo, size = struct.unpack_from("<HI", entries, i + 26)
        first = (hi << 16) | lo
        if first != 3 or not CAPACITY <= size < 768 * 1024 * 1024 - cluster:
            raise ValueError("Unexpected firmware reservation")
        if name == b"SL7FW   CPI" and size != CAPACITY:
            raise ValueError("Unexpected legacy firmware reservation")
        count = (size + cluster - 1) // cluster
        links = read(fat + first * 4, count * 4)
        for n, (link,) in enumerate(struct.iter_unpack("<I", links)):
            if (n + 1 < count and link != first + n + 1) or (n + 1 == count and link < 0x0FFFFFF8):
                raise ValueError("Fragmented firmware reservation")
        start = data + cluster
        if name == b"ROMULUS EFI":
            return uki_slot(read, start, size)
        return start, CAPACITY
    raise ValueError("Missing firmware slot")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
