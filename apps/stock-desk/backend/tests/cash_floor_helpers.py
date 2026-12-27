"""Builders shared by the ADR-0049 tests: the cash floor with buys still in flight.

Everything runs on a real :class:`PlaybookStore` over a file database, with the
figures of the ADR's 回歸測試 section: f = 0.30, TOTAL_DEPLOY 1,000,000, 666 股 a
batch, 參考價 100 -- so one buy holds back 666 x 102 = 67,932.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.playbook.models import CashFloorState, PlaybookEvaluation
from app.playbook.store import EvaluationCommit, PlaybookStore
from tests.same_day_helpers import TUESDAY, WEDNESDAY, Desk

#: 666 x 102.
ONE_RESERVE = Decimal("67932")

PAUSED = "這次評估不會再開新買單。額度計算方面的原因如下："


@dataclass
class Commits:
    """Every ``commit_evaluation`` of one desk: what went in and what came out."""

    evaluations: list[PlaybookEvaluation] = field(default_factory=list)
    results: list[EvaluationCommit] = field(default_factory=list)

    @property
    def state(self) -> CashFloorState:
        """鐵律①'s figures of the last commit."""
        state = self.results[-1].cash_floor
        assert state is not None
        return state


def record_commits(
    desk: Desk,
    monkeypatch: pytest.MonkeyPatch,
    *,
    before: Callable[[], object] | None = None,
) -> Commits:
    """Record each commit; ``before`` runs between the evaluation and its commit."""
    commits = Commits()
    real = desk.store.commit_evaluation

    def recording(evaluation: PlaybookEvaluation, **kwargs: Any) -> EvaluationCommit:
        if before is not None:
            before()
        result = real(evaluation, **kwargs)
        commits.evaluations.append(evaluation)
        commits.results.append(result)
        return result

    monkeypatch.setattr(desk.store, "commit_evaluation", recording)
    return commits


def insert_buy(
    db_path: Path,
    *,
    symbol: str = "2330",
    batch_no: int | None = 1,
    shares: int = 666,
    data_date: date = TUESDAY,
    execution_date: date = WEDNESDAY,
    reference: str | None = "100",
    low: str | None = "98",
    high: str | None = "102",
    status: str = "pending",
    settled: int = 0,
    rules_version: int = 1,
    created_at: str = "2026-08-11T06:00:00+00:00",
) -> int:
    """One raw log row, written with SQL: the shape an earlier release left behind."""
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO playbook_directives (created_at, rules_version, symbol, batch_no, action, "
            "shares, rule_id, rule_summary, data_date, execution_date, reference_price, limit_low, "
            "limit_high, data_status, source, status, settled) "
            "VALUES (?, ?, ?, ?, 'buy', ?, 'R1', 'R1', ?, ?, ?, ?, ?, 'fresh', 'fake', ?, ?)",
            (
                created_at,
                rules_version,
                symbol,
                batch_no,
                shares,
                data_date.isoformat(),
                execution_date.isoformat(),
                reference,
                low,
                high,
                status,
                settled,
            ),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid


def buys(db_path: Path) -> list[tuple[str, int | None, int]]:
    """``(symbol, batch_no, shares)`` of every logged buy, oldest first."""
    with closing(sqlite3.connect(db_path)) as conn:
        return conn.execute(
            "SELECT symbol, batch_no, shares FROM playbook_directives "
            "WHERE action = 'buy' ORDER BY id"
        ).fetchall()


def classes(store: PlaybookStore, as_of: date) -> dict[int, str]:
    """Row id -> class of the reservation set P."""
    return {
        item.directive_id: item.reserve_class
        for item in store.read_cash_floor_inputs(as_of).pending_buys
    }


def floor_sentences(warnings: list[str]) -> list[str]:
    """The warnings from 鐵律①'s lead sentence on, which must be there once."""
    assert warnings.count(PAUSED) == 1
    return warnings[warnings.index(PAUSED) :]
