"""Verify the untrusted newc input without extracting any files."""
import csv
import hashlib
import sys
from pathlib import Path

PREFIX = "usr/lib/firmware/updates/qcom/x1e80100/microsoft"
FILES = set("qcadsp8380.mbn qccdsp8380.mbn qcdxkmsuc8380.mbn adsp_dtbs.elf cdsp_dtbs.elf "
            "adspr.jsn adsps.jsn adspua.jsn battmgr.jsn cdspr.jsn".split())
OPTIONAL = {"qcvss8380.mbn"}


def verify(directory):
    with (directory / "manifest.csv").open(encoding="utf-8-sig") as file:
        hashes = {row["Name"]: row["SHA256"].lower() for row in csv.DictReader(file)}
    if not FILES <= set(hashes) <= FILES | OPTIONAL:
        raise ValueError("Unexpected firmware manifest")
    data = (directory / "romulus.cpio").read_bytes()
    pos = 0
    dirs = set()
    while True:
        if data[pos:pos + 6] != b"070701":
            raise ValueError("Invalid newc header")
        fields = [int(data[i:i + 8], 16) for i in range(pos + 6, pos + 110, 8)]
        mode, size, length = fields[1], fields[6], fields[11]
        pos += 110
        name = data[pos:pos + length - 1].decode("ascii")
        if data[pos + length - 1] != 0:
            raise ValueError("Missing terminator")
        pos = (pos + length + 3) & ~3
        if name == "TRAILER!!!":
            if size or hashes or any(data[pos:]) or len(data) % 512:
                raise ValueError("Invalid trailer or missing firmware")
            return
        if mode == 0o40755 and not size and name and (PREFIX + "/").startswith(name + "/"):
            dirs.add(name)
        elif mode == 0o100644 and size and PREFIX in dirs and name.startswith(PREFIX + "/"):
            digest = hashlib.sha256(data[pos:pos + size]).hexdigest()
            if hashes.pop(name[len(PREFIX) + 1:], None) != digest:
                raise ValueError("Unexpected, duplicate or corrupted file")
        else:
            raise ValueError("Unsafe member")
        pos = (pos + size + 3) & ~3


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
    print("All required firmware files verified")
