"""Shared builders for the ADR-0051 tests: one judged row, raw or in the log."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any, get_args

import pytest

from app.playbook import service as service_module
from app.playbook import store as store_module
from app.playbook.models import (
    RecentSettlementKind,
    RecentSettlementRow,
    RecentSettlementsBlock,
)
from app.playbook.store import JudgedDirectiveRow
from tests.prb_ruling import appendix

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


def shown(block: RecentSettlementsBlock) -> list[str]:
    """Every string of ``block`` the page renders, in its order."""
    texts = [block.heading, *block.notes]
    for row in block.rows:
        texts += [row.text, *row.notes]
    if block.undated_note is not None:
        texts.append(block.undated_note)
    for row in block.undated_rows:
        texts += [row.text, *row.notes]
    return texts


#: RC-2495's scan, case-sensitive: the field name ``missed`` is not 「MISSED」.
_FORBIDDEN = (
    *("None", "null", "EMERGENCY", "RC-", "—", "交易日數", "個交易日", "成交日", "成交價"),
    *("已修正", "已解決", "放心", "保證", "一定會", "沒有風險", "不影響"),
    *("已減少股數", "已扣現金", "部位快照", "全部賣完", "所有結果", "都列在"),
    *get_args(RecentSettlementKind),
    *RecentSettlementRow.model_fields,
    *RecentSettlementsBlock.model_fields,
    # Names only the settlement response and the row read carry (D74: ``missed``).
    *("missed", "executed", "result_text", "settled_at", "batch_status"),
)


def forbidden_in(texts: Iterable[str]) -> list[tuple[str, str]]:
    """Every (word, text) breach; 「恢復加碼」 passes only as the whole standing note 2."""
    texts = list(texts)
    found = [(word, text) for text in texts for word in _FORBIDDEN if word in text]
    allowed = appendix("**常駐 2**")
    return found + [("恢復加碼", text) for text in texts if "恢復加碼" in text and text != allowed]


def freeze_clock(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    """Pin "now" in the service (the block's clock) and the store (``settled_at``)."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
            return moment if tz is None else moment.astimezone(tz)

    monkeypatch.setattr(service_module, "datetime", Frozen)
    monkeypatch.setattr(store_module, "datetime", Frozen)
