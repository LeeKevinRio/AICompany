"""Golden test: ``app.return_range.methods`` reproduces the research numbers.

Every one of the 1,987 research origins is recomputed, none sampled. On a
difference above the tolerance, stop and report: never widen the tolerance or
edit the CSV files (see ``tests/fixtures/return_range/README.md``).
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

import pytest

from app.return_range.methods import (
    EWMA_FHS,
    EXPANDING,
    HORIZON_SESSIONS,
    ROLLING,
    horizon_targets,
    intervals_at,
    log_returns,
)

FIXTURES = Path(__file__).parent / "fixtures" / "return_range"
CLOSES = "taiex_close_20170703_20261215.csv"
GOLDEN = "golden_h5_80_taiex.csv"
SHA256 = {
    CLOSES: "3b6d8a835dbd8264e8561b8e303b4af9994c0cdcb04e41b13f0ae3ea260b0481",
    GOLDEN: "cff0b6fc66212798540af9cec4ea6e369736b24664d1531a1ebc03a238b81106",
}
#: The CSV has three decimals; the last 0.000001 only absorbs float error.
TOLERANCE_PCT = 0.000501
SUFFIX = {EXPANDING: "C", ROLLING: "A", EWMA_FHS: "B"}


def _rows(name: str) -> list[dict[str, str]]:
    with (FIXTURES / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.mark.parametrize("name", [CLOSES, GOLDEN])
def test_the_fixture_is_the_pinned_file(name: str) -> None:
    # A Windows checkout may convert line endings; the content is what is pinned.
    content = (FIXTURES / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == SHA256[name]


def test_the_fixture_shapes() -> None:
    closes, golden = _rows(CLOSES), _rows(GOLDEN)
    dates = [row["date"] for row in closes]
    assert len(closes) == 2306
    assert (dates[0], dates[-1]) == ("2017-07-03", "2026-12-15")
    assert dates == sorted(set(dates))
    assert len(golden) == 1987
    assert {row["symbol"] for row in golden} == {"TAIEX"}


def test_every_research_origin_is_reproduced() -> None:
    closes, golden = _rows(CLOSES), _rows(GOLDEN)
    dates = [row["date"] for row in closes]
    logret = log_returns([float(row["close"]) for row in closes])
    targets = horizon_targets(logret, HORIZON_SESSIONS)

    expected = {row["date"]: row for row in golden}
    computed: list[str] = []
    mismatches: list[str] = []
    for t in range(len(logret) - HORIZON_SESSIONS):
        intervals = intervals_at(logret, t, HORIZON_SESSIONS)
        if intervals is None:
            continue
        day = dates[t]
        computed.append(day)
        row = expected.get(day)
        if row is None:
            continue  # reported by the origin list comparison below
        y = float(targets[t])
        if dates[t + HORIZON_SESSIONS] != row["due"]:
            mismatches.append(f"{day} due")
        pairs = [("y", y)]
        for interval in intervals:
            m = SUFFIX[interval.method_version]
            pairs += [(f"lo_{m}", interval.lower_logret), (f"hi_{m}", interval.upper_logret)]
            hit = interval.lower_logret <= y <= interval.upper_logret
            if str(hit) != row[f"hit_{m}"]:
                mismatches.append(f"{day} hit_{m}")
        for column, value in pairs:
            difference = abs(100 * value - float(row[column]))
            if not difference <= TOLERANCE_PCT:  # a NaN must fail too
                mismatches.append(f"{day} {column} off by {difference}")
        assert [SUFFIX[i.method_version] for i in intervals] == ["C", "A", "B"]

    assert computed == [row["date"] for row in golden]
    assert mismatches == []
