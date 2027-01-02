"""Re-reads the frozen PR-B wording from the two rulings that hold it (RC-2495)."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
#: RC-2491 appendix: every string but the two RC-2616／RC-2617 froze later.
RULING_1228D = REPO / "work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md"
RULING_0102 = REPO / "work/reviews/2027-01-02-休市日核可後的說明與後續-RC2613起-風控.md"
_APPENDIX_HEADING = "# PR-B 字面附件（最終版，逐字凍結，含標點）"


def appendix(marker: str) -> str:
    """The one quoted paragraph right under the appendix's only line starting with ``marker``."""
    lines = RULING_1228D.read_text(encoding="utf-8").splitlines()
    (start,) = [index for index, line in enumerate(lines) if line == _APPENDIX_HEADING]
    body = lines[start:]
    (found,) = [index for index, line in enumerate(body) if line.startswith(marker)]
    quoted = body[found + 1]
    assert quoted.startswith("> ") and not body[found + 2].startswith(">")
    return quoted[2:]


def later_ruling(marker: str) -> str:
    """The one-line fenced text under the only line of the 2027-01-02 ruling with ``marker``."""
    lines = RULING_0102.read_text(encoding="utf-8").splitlines()
    (found,) = [index for index, line in enumerate(lines) if line.startswith(marker)]
    assert lines[found + 1] == lines[found + 3] == "```"
    return lines[found + 2]


#: The standing notes, in the order the page shows them (RC-2493).
STANDING_1 = "**常駐 1**"
STANDING = ("**常駐 2**", "**常駐 3**", "**常駐 4**", "**常駐 5**", "**常駐 6**")
