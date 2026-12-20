"""Verify, decompress and personalize an image on disk. Never accepts an output device."""
import hashlib
from pathlib import Path
import re
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from firmware import verify
from image import check, slot

NAME = "romulus-f45.img.gz"
LIMIT = 8 * 1024**3


def decompress(folder, output):
    line = next(line for line in (folder / "SHA256SUMS").read_text().splitlines()
                if line.endswith("  " + NAME))
    if not re.fullmatch(r"[a-f0-9]{64}  " + re.escape(NAME), line):
        raise ValueError("Invalid checksum record")
    parts = sorted(folder.glob(NAME + ".part-??"))
    if not parts:
        parts = [folder / NAME]
    elif parts != [folder / f"{NAME}.part-{n:02}" for n in range(len(parts))]:
        raise ValueError("Missing or unexpected part")
    digest = hashlib.sha256()
    unzip = zlib.decompressobj(31)
    for path in parts:
        if not path.is_file():
            raise ValueError("Expected regular files")
        with path.open("rb") as src:
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
                while chunk:
                    block = unzip.decompress(chunk, 4 * 1024 * 1024)
                    if output.tell() + len(block) > LIMIT or unzip.unused_data:
                        raise ValueError("Invalid image stream")
                    output.write(block)
                    chunk = unzip.unconsumed_tail
    if not unzip.eof or digest.hexdigest() != line[:64]:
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
