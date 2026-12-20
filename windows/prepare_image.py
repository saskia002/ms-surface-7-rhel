"""Verify, decompress and personalize an image on disk. Never accepts an output device."""
import hashlib
import lzma
from pathlib import Path
import re
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from firmware import verify
from image import check, slot

NAME = "romulus-f45.img.xz"
LEGACY = "romulus-f45.img.gz"
LIMIT = 8 * 1024**3


def decompress(folder, output):
    records = [line.split("  ") for line in (folder / "SHA256SUMS").read_text().splitlines()
               if line.endswith(("  " + NAME, "  " + LEGACY))]
    if len(records) != 1 or len(records[0]) != 2 or not re.fullmatch(r"[a-f0-9]{64}", records[0][0]):
        raise ValueError("Expected one image checksum")
    expected, name = records[0]
    parts = sorted(folder.glob(name + ".part-*"))
    if not parts:
        parts = [folder / name]
    elif (folder / name).exists() or parts != [folder / f"{name}.part-{n:02}" for n in range(len(parts))]:
        raise ValueError("Missing or unexpected part")
    digest = hashlib.sha256()
    xz = name == NAME
    unzip = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=128 * 1024**2) if xz else zlib.decompressobj(31)
    for path in parts:
        if not path.is_file():
            raise ValueError("Expected regular files")
        with path.open("rb") as src:
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
                if unzip.eof:
                    raise ValueError("Trailing image data")
                while True:
                    block = unzip.decompress(chunk, 4 * 1024 * 1024)
                    if output.tell() + len(block) > LIMIT or unzip.unused_data:
                        raise ValueError("Invalid image stream")
                    output.write(block)
                    # XZ buffers pending input internally. zlib returns it to the caller.
                    if unzip.eof or (unzip.needs_input if xz else not unzip.unconsumed_tail):
                        break
                    chunk = b"" if xz else unzip.unconsumed_tail
    if not unzip.eof or digest.hexdigest() != expected:
        raise ValueError("Incomplete download or SHA256 mismatch")


def main():
    owner = ROOT / "private"
    verify(owner)
    path = owner / "romulus-f45.img.partial"
    final = owner / "romulus-f45.img"
    if final.exists() or path.exists():
        raise FileExistsError("Move the previous private image first")
    with path.open("xb") as target:
        decompress(ROOT / "out", target)
    check(path)
    with path.open("r+b") as target:
        def read(offset, length):
            target.seek(offset)
            return target.read(length)
        offset, capacity = slot(read, 1048576)
        archive = (owner / "romulus.cpio").read_bytes()
        if len(archive) > capacity:
            raise ValueError("Firmware exceeds reserved capacity")
        target.seek(offset)
        target.write(archive)
        target.write(bytes(capacity - len(archive)))
        if read(offset, len(archive)) != archive:
            raise IOError("Firmware verification failed")
    check(path)
    path.rename(final)
    print(f"Private image ready: {final}. Do not upload it.")


if __name__ == "__main__":
    main()
