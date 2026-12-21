"""Specialize the downstream board wiring without changing either Elite target."""
import re
import sys
from pathlib import Path

TARGET = "x1p64100-microsoft-romulus13"
HERE = Path(__file__).parent
SOC = re.compile(r'^\s*#include\s+"(?:hamoa|x1e80100|x1p64100)\.dtsi"\s*$', re.M)
BOARD = re.compile(r'^\s*#include\s+"((?:x1e80100|x1)-microsoft-romulus\.dtsi)"\s*$', re.M)


def prepare(directory):
    if not (directory / "x1p64100.dtsi").is_file():
        (directory / "x1p64100.dtsi").write_text((HERE / "x1p64100.dtsi").read_text())
    elite = (directory / "x1e80100-microsoft-romulus13.dts").read_text()
    match = BOARD.search(elite)
    if not match:
        raise ValueError("Unknown board include layout")
    wiring = (directory / match[1]).read_text()
    # Match the Windows export and keep the case-sensitive firmware lookup uniform.
    wiring = wiring.replace("qcom/x1e80100/microsoft/Romulus/", "qcom/x1e80100/microsoft/")
    elite = elite.replace("qcom/x1e80100/microsoft/Romulus/", "qcom/x1e80100/microsoft/")
    if len(SOC.findall(wiring + "\n" + elite)) != 1:
        raise ValueError("Unexpected topology includes")
    # Keep downstream 13-inch overrides, including the SPI controller.
    body = BOARD.sub('#include "sl7-wiring.dtsi"', SOC.sub('', elite))
    body = body.replace('/dts-v1/;', '/dts-v1/;\n#include "x1p64100.dtsi"')
    body, count = re.subn(r'compatible\s*=\s*"microsoft,romulus13"[^;]*;',
                          'compatible = "microsoft,romulus13-x1p64100", "microsoft,romulus13",\n'
                          '                 "qcom,x1p64100", "qcom,x1e80100";', body, count=1)
    if not count or '/dts-v1/;' not in body:
        raise ValueError("Unexpected Romulus board identity")
    body = re.sub(r'model\s*=\s*".*?";',
                  'model = "Microsoft Surface Laptop 7 (2036, X Plus)";', body, count=1)
    if re.search(r'touchscreen@34\s*\{', wiring + body) is None:
        body += '\n' + (HERE / 'itch.dtsi').read_text()
    if re.search(r'&spi10\s*\{[^}]*touchscreen@', wiring + body, re.S):
        raise ValueError("Conflicting GTCH touchscreen. Review the downstream SPI10 node.")
    (directory / "sl7-wiring.dtsi").write_text(SOC.sub('', wiring))
    (directory / (TARGET + ".dts")).write_text(body)
    makefile = directory / "Makefile"
    if TARGET + ".dtb" not in makefile.read_text():
        with makefile.open("a") as out:
            out.write(f"\ndtb-$(CONFIG_ARCH_QCOM) += {TARGET}.dtb\n")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
