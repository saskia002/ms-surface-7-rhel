"""Inspect both GPT headers and filesystems in a regular image, without mounting it."""
import struct
import sys
import zlib
from pathlib import Path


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
    """Locate the reserved newc file, requiring a contiguous, bounded FAT32 chain."""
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
        if entries[i:i + 11] != b"SL7FW   CPI":
            continue
        hi = struct.unpack_from("<H", entries, i + 20)[0]
        lo, size = struct.unpack_from("<HI", entries, i + 26)
        first = (hi << 16) | lo
        if first != 3 or size != 48 * 1024 * 1024:
            raise ValueError("Unexpected firmware reservation")
        count = size // cluster
        links = read(fat + first * 4, count * 4)
        for n, (link,) in enumerate(struct.iter_unpack("<I", links)):
            if (n + 1 < count and link != first + n + 1) or (n + 1 == count and link < 0x0FFFFFF8):
                raise ValueError("Fragmented firmware reservation")
        return data + cluster, size
    raise ValueError("Missing firmware slot")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
