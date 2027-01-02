"""ADR-0051 Decision 2, 7, 8, RC-2493, RC-2495: the assembled block."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

import pytest

from app.playbook import wording as w
from app.playbook.models import RecentSettlementsBlock
from app.playbook.recent_settlements import (
    RecentWindow,
    build_recent_settlements,
    unavailable_recent_settlements,
)
from app.playbook.store import JudgedDirectiveRow
from tests.recent_settlement_helpers import BRANCHES, forbidden_in, judged, s2, shown

WINDOW = RecentWindow(start=date(2026, 12, 1), end=date(2026, 12, 30), degraded=False)
PERIOD = (
    "列出帳冊判定日（台北）2026-12-01 起到 2026-12-30 的紀錄；"
    "沒有可用判定日期的排在最後，不受期間限制。"
)
STANDING = list(w.RECENT_SETTLEMENTS_STANDING_NOTES)
L4 = w.RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE
B1 = w.RECENT_SETTLEMENTS_RECORDED_BUY_NOTE
MISSED = judged(status="missed", batch_status="planned")


def _block(rows: Iterable[JudgedDirectiveRow], *, confirmed: bool = True) -> RecentSettlementsBlock:
    return build_recent_settlements(rows, window=WINDOW, rule_set_confirmed=confirmed)


@pytest.mark.parametrize("confirmed", [True, False])
@pytest.mark.parametrize(
    ("rows", "state", "second"),
    [
        ([MISSED], "listed", []),
        ([], "empty", [w.RECENT_SETTLEMENTS_EMPTY_NOTE]),
        (
            [MISSED._replace(settled_at=None)],
            "listed",
            [w.RECENT_SETTLEMENTS_ONLY_UNDATED_NOTE],
        ),
    ],
)
def test_the_notes_order(
    rows: list[JudgedDirectiveRow], state: str, second: list[str], confirmed: bool
) -> None:
    block = _block(rows, confirmed=confirmed)
    assert block.state == state and block.rule_set_confirmed is confirmed
    assert block.notes == [*([] if confirmed else [L4]), PERIOD, *second, *STANDING]


@pytest.mark.parametrize("confirmed", [True, False])
def test_unavailable_keeps_the_dates_and_claims_no_period(confirmed: bool) -> None:
    block = unavailable_recent_settlements(window=WINDOW, rule_set_confirmed=confirmed)
    assert block.model_dump() == {
        "state": "unavailable",
        "rule_set_confirmed": confirmed,
        "window_start": "2026-12-01",
        "window_end": "2026-12-30",
        "window_degraded": False,
        "heading": "近期帳冊判定紀錄",
        "notes": [
            w.RECENT_SETTLEMENTS_UNAVAILABLE_NOTE,
            *([] if confirmed else [L4]),
            *STANDING,
        ],
        "rows": [],
        "undated_note": None,
        "undated_rows": [],
    }


@pytest.mark.parametrize(
    "rows",
    [
        [judged(), judged(directive_id=2)],
        [judged(settled_at=None)],
        [judged(), judged(directive_id=2, settled_at=None)],
    ],
)
def test_the_recorded_buy_note_closes_the_notes_once(rows: list[JudgedDirectiveRow]) -> None:
    notes = _block(rows).notes
    assert notes[-1] == B1 and notes.count(B1) == 1


def test_grouping_order_and_bounds() -> None:
    block = _block(
        [
            judged(directive_id=1, settled_at="2026-12-10T01:00:00+00:00"),
            judged(directive_id=2, settled_at="2026-12-20T01:00:00+00:00"),
            judged(directive_id=3, settled_at="2026-12-20T09:00:00+08:00"),
            judged(directive_id=4, settled_at=None),
            judged(directive_id=5, settled_at="2026-11-30T15:59:59+00:00"),  # 11-30 in Taipei
            judged(directive_id=6, settled_at="2026-11-30T16:00:00+00:00"),  # 12-01 in Taipei
            judged(directive_id=7, settled_at="soon"),
            judged(directive_id=8, settled_at="2027-01-02T01:00:00+00:00"),  # no upper bound
        ]
    )
    assert [row.directive_id for row in block.rows] == [8, 3, 2, 1, 6]
    assert [row.directive_id for row in block.undated_rows] == [7, 4]
    assert block.undated_note == "這些列沒有可用的判定日期，不受期間限制。"


def test_a_row_out_of_the_period_alone_is_empty() -> None:
    assert _block([judged(settled_at="2026-11-01T00:00:00+00:00")]).state == "empty"


def test_one_row_in_full() -> None:
    (row,) = _block([judged()]).rows
    assert row.model_dump() == {
        "directive_id": 1,
        "symbol": "2330",
        "batch_no": 2,
        "action": "buy",
        "rule_id": "R1",
        "shares": 1000,
        "execution_date": "2026-12-22",
        "status": "executed",
        "open_price": "612",
        "settled_on": "2026-12-23",
        "kind": "buy_recorded",
        "text": (
            "2330｜第 2 批｜買進｜R1 排程日進場｜指令股數 1,000 股｜預定執行日 2026-12-22｜"
            "帳冊判定成交｜判定用的開盤價 612.00｜帳冊判定日期（台北）2026-12-23"
        ),
        "notes": ["讀取時帳冊已把這一批記為買進。如果沒有買到這一批，就不要照著賣。"],
    }


def test_a_row_without_date_and_price_says_both_in_order() -> None:
    (row,) = _block([s2(settled_at=None, settled_open_price="NaN")]).undated_rows
    assert row.open_price is None and row.settled_on is None
    assert row.notes == [
        w.RECENT_SETTLEMENT_KIND_NOTES["s2_no_move_record"],
        w.RECENT_SETTLEMENT_NO_DATE_NOTE,
        w.RECENT_SETTLEMENT_NO_PRICE_NOTE,
    ]


def test_an_s2_keeps_its_ordered_shares() -> None:
    (row,) = _block([s2(shares=900, move_count=2, shares_moved=500)]).rows
    assert row.shares == 900 and "｜整檔｜" in row.text and "指令股數 900 股" in row.text
    assert not any("500" in text for text in (row.text, *row.notes))


@pytest.mark.parametrize("changes", [{"batch_status": "halted"}, {"execution_date": "soon"}])
def test_one_broken_row_is_never_left_out(changes: dict[str, str]) -> None:
    """Even out of the period: the caller turns this into ``unavailable`` (B14)."""
    broken = judged(directive_id=2, settled_at="2001-01-01T00:00:00+00:00", **changes)
    with pytest.raises(ValueError):
        _block([judged(), broken])


def test_no_forbidden_wording_in_any_state() -> None:
    everything = [
        row._replace(directive_id=10 * branch + bad, **changes)
        for branch, row, _ in BRANCHES
        for bad, changes in enumerate(
            ({}, {"settled_at": None}, {"settled_open_price": None}), start=1
        )
    ]
    blocks = [
        _block(everything),
        _block(everything, confirmed=False),
        _block([]),
        _block([MISSED._replace(settled_at=None)]),
        unavailable_recent_settlements(window=WINDOW, rule_set_confirmed=False),
    ]
    assert len(blocks[0].rows) == 30 and len(blocks[0].undated_rows) == 15
    for block in blocks:
        assert forbidden_in(shown(block)) == []
