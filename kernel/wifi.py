"""Add two disabled-by-default, board-scoped ath12k diagnostics to ELLX."""
from pathlib import Path
import sys

QUIRKS = """
#include <linux/of.h>
#include <linux/moduleparam.h>

static bool sl7_skip_rfkill;
module_param(sl7_skip_rfkill, bool, 0444);
MODULE_PARM_DESC(sl7_skip_rfkill, "Skip firmware rfkill setup on Romulus13 X Plus");

static bool sl7_bdf_3378;
module_param(sl7_bdf_3378, bool, 0444);
MODULE_PARM_DESC(sl7_bdf_3378, "Try the community WCN7850 board alias on Romulus13 X Plus");

static bool ath12k_sl7_target(const struct ath12k_base *ab)
{
	return of_machine_is_compatible("microsoft,romulus13-x1p64100") &&
	       ab->id.vendor == 0x17cb && ab->id.device == 0x1107 &&
	       ab->id.subsystem_vendor == 0x17cb &&
	       ab->id.subsystem_device == 0x1107;
}

"""


def adapt(source):
    start = 'static int ath12k_core_rfkill_config(struct ath12k_base *ab)\n{'
    radio = 'if (ath12k_acpi_get_disable_rfkill(ab))'
    board = 'ab->id.subsystem_device,'
    for marker in (start, radio, board):
        if source.count(marker) != 1 or 'sl7_skip_rfkill' in source:
            raise ValueError(f'Unexpected ELLX source near {marker}')
    source = source.replace(start, QUIRKS + start)
    source = source.replace(radio, 'if (sl7_skip_rfkill && ath12k_sl7_target(ab))\n'
                                   '\t\treturn 0;\n\n\t' + radio)
    return source.replace(board, '(sl7_bdf_3378 && ath12k_sl7_target(ab) &&\n'
                                 '\t\t\t\t   ab->qmi.target.chip_id == 2 &&\n'
                                 '\t\t\t\t   ab->qmi.target.board_id == 255) ?\n'
                                 '\t\t\t\t  0x3378 : ab->id.subsystem_device,')


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(adapt(path.read_text()))
