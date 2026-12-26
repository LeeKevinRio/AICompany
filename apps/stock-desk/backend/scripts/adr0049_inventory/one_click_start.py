"""The smallest possible Python entry of ``stock-desk-inventory.bat``: Python prints the Chinese.

Exit codes: 0 the result was shown; 10 the "did not complete" sentence was shown; anything
else means nothing reliable was printed, and the batch file prints its own ASCII line.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_NOTHING_SHOWN = 1
EXIT_NOT_COMPLETED = 10


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    try:
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8")
        from scripts.adr0049_inventory.result_text import CLOSE_LINE, NOT_COMPLETED_TEXT
    except BaseException:
        return EXIT_NOTHING_SHOWN
    try:
        from scripts.adr0049_inventory import one_click

        completed = one_click.run_flow(one_click.default_context())
    except BaseException:
        completed = False
        print(NOT_COMPLETED_TEXT, flush=True)
    print(CLOSE_LINE, flush=True)
    return EXIT_OK if completed else EXIT_NOT_COMPLETED


if __name__ == "__main__":
    raise SystemExit(main())
