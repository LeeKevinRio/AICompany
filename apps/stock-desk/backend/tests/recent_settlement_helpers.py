"""Shared builders for the ADR-0051 tests: one judged row, raw or in the log."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from app.playbook.store import JudgedDirectiveRow

#: A buy judged executed and booked; 2026-12-22 17:30 UTC is 12-23 in Taipei.
RECORDED_BUY = JudgedDirectiveRow(
    directive_id=1,
    symbol="2330",
    batch_no=2,
    action="buy",
    rule_id="R1",
    shares=1000,
    execution_date="2026-12-22",
    status="executed",
    settled_at="2026-12-22T17:30:00+00:00",
    settled_open_price="612",
    batch_status="open",
    executed_buys=1,
    move_count=0,
    shares_moved=None,
)


def judged(**changes: Any) -> JudgedDirectiveRow:
    return RECORDED_BUY._replace(**changes)


def sell(rule_id: str, **changes: Any) -> JudgedDirectiveRow:
    return judged(action="sell", rule_id=rule_id, executed_buys=0, **changes)


def s2(**changes: Any) -> JudgedDirectiveRow:
    """The shape a settled S2 has: no batch number, so no batch either."""
    return sell("S2", **{"batch_no": None, "batch_status": None, **changes})


#: One row per branch of ADR-0051 Decision 8a, in its order: (branch, row, kind).
BRANCHES: tuple[tuple[int, JudgedDirectiveRow, str], ...] = (
    (1, judged(rule_id="S1"), "unclassified"),
    (2, judged(status="missed", batch_status=None), "buy_missed_no_batch"),
    (3, judged(status="missed", batch_status="planned"), "buy_missed"),
    (4, judged(batch_no=None, batch_status=None), "buy_no_batch_number"),
    (5, judged(batch_status=None), "buy_batch_not_found"),
    (6, judged(batch_status="planned"), "buy_not_opened"),
    (7, judged(executed_buys=2), "buy_multiple_fills"),
    (8, judged(), "buy_recorded"),
    (9, s2(), "s2_no_move_record"),
    (10, s2(move_count=1, shares_moved=0), "s2_nothing_moved"),
    (11, s2(move_count=3, shares_moved=600), "s2_moved"),
    (12, sell("S1"), "stop_sell_executed"),
    (13, sell("P1"), "profit_sell_executed"),
    (14, sell("P1", status="missed"), "profit_sell_missed"),
    (15, sell("S1", batch_no=None, batch_status=None), "unclassified"),
)


def log_row(db_path: Path, **changes: Any) -> int:
    """Insert one log row as is, bad values included, and return its id."""
    values: dict[str, Any] = {
        "created_at": "2026-08-11T10:00:00+00:00",
        "rules_version": 1,
        "symbol": "2330",
        "batch_no": 1,
        "action": "buy",
        "shares": 1000,
        "rule_id": "R1",
        "rule_summary": "x",
        "data_date": "2026-08-11",
        "execution_date": "2026-08-12",
        "data_status": "fresh",
        "source": "fake",
        "status": "executed",
        "settled": 1,
        "settled_at": "2026-08-12T10:00:00+00:00",
        "settled_open_price": "100",
        **changes,
    }
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute(
            f"INSERT INTO playbook_directives ({names}) VALUES ({marks})", tuple(values.values())
        )
    assert cursor.lastrowid is not None
    return cursor.lastrowid
