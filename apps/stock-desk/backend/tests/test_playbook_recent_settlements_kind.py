"""ADR-0051 Decision 8a, 3: the 15 branches, their order, and what a bad value costs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, get_args

import pytest

from app.playbook.models import RecentSettlementKind, RuleId
from app.playbook.recent_settlements import classify, parse_judged
from app.playbook.store import EMERGENCY_RULE_ID, JudgedDirectiveRow
from tests.recent_settlement_helpers import BRANCHES, judged, s2, sell


def _kind(row: JudgedDirectiveRow) -> str:
    return classify(parse_judged(row))


@pytest.mark.parametrize(("branch", "row", "kind"), BRANCHES)
def test_every_branch(branch: int, row: JudgedDirectiveRow, kind: str) -> None:
    assert _kind(row) == kind, branch


def test_the_branches_cover_every_kind() -> None:
    assert [branch for branch, _, _ in BRANCHES] == list(range(1, 16))
    assert {kind for _, _, kind in BRANCHES} == set(get_args(RecentSettlementKind))
    assert len(get_args(RecentSettlementKind)) == 14


@pytest.mark.parametrize(
    ("row", "kind"),
    [
        # 1 before 2-8: the rule is looked at first.
        (judged(rule_id="R9", status="missed", batch_status=None), "unclassified"),
        # 2: no batch number is the same case as no such batch.
        (judged(status="missed", batch_no=None, batch_status=None), "buy_missed_no_batch"),
        # 3 before 7.
        (judged(status="missed", executed_buys=2), "buy_missed"),
        # 4 before 7, 5 before 7, 6 before 7.
        (judged(batch_no=None, batch_status=None, executed_buys=2), "buy_no_batch_number"),
        (judged(batch_status=None, executed_buys=2), "buy_batch_not_found"),
        (judged(batch_status="planned", executed_buys=2), "buy_not_opened"),
        (judged(batch_status="skipped", executed_buys=2), "buy_not_opened"),
        # A batch bought and sold out since is still the one this buy opened.
        (judged(batch_status="closed"), "buy_recorded"),
        # 15: an S2 with a batch number, and S1／P lines without a batch.
        (sell("S2", batch_status="open"), "unclassified"),
        (s2(status="missed"), "unclassified"),
        (sell("S1", status="missed"), "unclassified"),
        (sell("S1", batch_status=None), "unclassified"),
        (sell("P1", batch_no=None, batch_status=None), "unclassified"),
        (sell("P2", status="missed", batch_status=None), "unclassified"),
        (sell("X9"), "unclassified"),
    ],
)
def test_the_order_and_the_side_cases(row: JudgedDirectiveRow, kind: str) -> None:
    assert _kind(row) == kind


#: Rules with a kind of their own; the rest never reach the list as an order, but
#: EMERGENCY, which the query leaves out.
_CLASSIFIED: dict[str, str] = {
    "R1": "buy_recorded",
    "S1": "stop_sell_executed",
    "S2": "s2_no_move_record",
    "P1": "profit_sell_executed",
    "P2": "profit_sell_executed",
    "P3": "profit_sell_executed",
}
_NO_ORDER = {"R2", "R3", "R4", "S3", "M1", "IRON1", "REBALANCE"}


@pytest.mark.parametrize("rule_id", get_args(RuleId))
def test_every_rule_id_is_accounted_for(rule_id: str) -> None:
    if rule_id == "R1":
        assert _kind(judged()) == _CLASSIFIED[rule_id]
    elif rule_id == "S2":
        assert _kind(s2()) == _CLASSIFIED[rule_id]
    elif rule_id in _CLASSIFIED:
        assert _kind(sell(rule_id)) == _CLASSIFIED[rule_id]
    else:
        assert rule_id in _NO_ORDER | {EMERGENCY_RULE_ID}
        assert _kind(judged(rule_id=rule_id)) == _kind(sell(rule_id)) == "unclassified"


@pytest.mark.parametrize("value", [None, "", "abc", "NaN", "sNaN", "Infinity", "-Infinity", 1.5])
def test_an_unreadable_price_costs_the_price_only(value: object) -> None:
    line = parse_judged(judged(settled_open_price=value))
    assert line.open_price is None
    assert classify(line) == "buy_recorded"


@pytest.mark.parametrize(
    "value", [None, "", "abc", "2026-13-01T00:00:00", 5, "9999-12-31T23:59:59+00:00"]
)
def test_an_unreadable_moment_costs_the_date_only(value: object) -> None:
    line = parse_judged(judged(settled_at=value))
    assert line.settled_at is None and line.settled_on is None
    assert line.open_price == Decimal("612")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-22T15:59:59+00:00", "2026-12-22"),
        ("2026-12-22T16:00:00+00:00", "2026-12-23"),
        ("2026-12-22T16:00:00", "2026-12-23"),  # no zone is UTC
        ("2026-12-22T23:30:00+08:00", "2026-12-22"),
    ],
)
def test_the_settled_date_is_taipei(value: str, expected: str) -> None:
    settled_on = parse_judged(judged(settled_at=value)).settled_on
    assert settled_on is not None and settled_on.isoformat() == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"symbol": ""},
        {"symbol": None},
        {"batch_no": "two"},
        {"action": "defer"},
        {"rule_id": None},
        {"shares": "many"},
        {"execution_date": "soon"},
        {"execution_date": None},
        {"status": "pending"},
        {"batch_status": "halted"},
    ],
)
def test_any_other_unreadable_value_raises(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        parse_judged(judged(**changes))
