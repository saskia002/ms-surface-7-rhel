"""Check the flattened tree, including actual MPIDRs and interrupt routing."""
import subprocess
import sys
from pathlib import Path


def validate(get, children):
    def require(ok, detail):
        if not ok:
            raise ValueError(detail)

    require(get("/", "compatible").split()[0] == "microsoft,romulus13-x1p64100", "Wrong board")
    enabled = lambda path: get(path, "status") in ("", "ok", "okay")
    cpus = ["/cpus/" + n for n in children("/cpus") if n.startswith("cpu@")]
    ids = {int(get(p, "reg", "x").split()[-1], 16) for p in cpus if enabled(p)}
    require(ids == {base + i * 256 for base, count in [(0, 4), (65536, 3), (131072, 3)]
                    for i in range(count)}, f"Unexpected MPIDRs {sorted(map(hex, ids))}")
    bus = get("/__symbols__", "i2c8")
    gpio = get("/__symbols__", "tlmm")
    require(bus and gpio and enabled(bus), "Missing I2C8 or TLMM")
    ts = bus + "/touchscreen@34"
    require(enabled(ts) and "hid-over-i2c" in get(ts, "compatible").split(), "Missing ITCH")
    for key, value in [("reg", "34"), ("hid-descr-addr", "0"), ("interrupts", "26 8"),
                       ("interrupt-parent", get(gpio, "phandle", "x"))]:
        require(value and get(ts, key, "x") == value, key)
    require(get(bus, "clock-frequency", "u") == "400000", "I2C8 speed")


if __name__ == "__main__":
    tree = Path(sys.argv[1])

    def get(path, key, kind="s"):
        return subprocess.check_output(["fdtget", "-t", kind, "-d", "", tree, path, key],
                                       text=True).strip()

    validate(get, lambda path: subprocess.check_output(["fdtget", "-l", tree, path],
                                                        text=True).split())
