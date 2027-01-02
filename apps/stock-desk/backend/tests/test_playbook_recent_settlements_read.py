"""ADR-0051 Decision 3, 4: what :meth:`PlaybookStore.read_judged_directives` reads."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.playbook.engine import settle_directive
from app.playbook.models import Directive
from app.playbook.store import PlaybookStore
from tests.recent_settlement_helpers import log_row
from tests.same_day_helpers import buy_line, hold, log_like_before_n172a


@pytest.fixture
def db(tmp_path: Path) -> Path:
    return tmp_path / "desk.db"


@pytest.fixture
def store(db: Path) -> PlaybookStore:
    store = PlaybookStore(db)
    store.ensure_batches(["2330"], batches_per_target=3)
    return store


def _settle(store: PlaybookStore, line: Directive, open_price: str) -> None:
    log_like_before_n172a(store, [line])
    (item,) = store.pending_directives()
    price = Decimal(open_price)
    outcome = settle_directive(item.directive, open_price=price)
    assert store.claim_directive(item.directive_id, status=outcome.status, open_price=price)
    store.settle(outcome, fill_price=price, directive_id=item.directive_id)


def test_a_settled_buy_and_a_missed_one(store: PlaybookStore) -> None:
    _settle(store, buy_line(batch_no=1, shares=500), "100.5")
    _settle(store, buy_line(batch_no=2, shares=400), "120")
    missed, filled = store.read_judged_directives()
    assert filled[:8] == (1, "2330", 1, "buy", "R1", 500, "2026-08-12", "executed")
    assert filled[9:] == ("100.5", "open", 1, 0, None)
    assert missed[:8] == (2, "2330", 2, "buy", "R1", 400, "2026-08-12", "missed")
    assert missed[9:] == ("120", "planned", 0, 0, None)
    assert isinstance(filled.settled_at, str)


def test_an_s2_over_many_batches_is_one_row_with_its_moves(store: PlaybookStore) -> None:
    hold(store, "2330", 1, shares=200)
    hold(store, "2330", 2, shares=300)
    line = buy_line(batch_no=None, shares=900).model_copy(
        update={"action": "sell", "rule_id": "S2", "limit_low": None, "limit_high": None}
    )
    _settle(store, line, "80")
    (row,) = store.read_judged_directives()
    # Ordered shares stay the ordered ones; the moved total sits beside them.
    assert (row.shares, row.batch_status, row.move_count, row.shares_moved) == (900, None, 2, 500)


def test_an_s2_that_moved_nothing_has_one_zero_row(store: PlaybookStore) -> None:
    line = buy_line(batch_no=None).model_copy(
        update={"action": "sell", "rule_id": "S2", "limit_low": None, "limit_high": None}
    )
    _settle(store, line, "80")
    (row,) = store.read_judged_directives()
    assert (row.move_count, row.shares_moved) == (1, 0)


def test_what_is_listed_and_what_is_not(store: PlaybookStore, db: Path) -> None:
    listed = [
        log_row(db),
        log_row(db, status="missed", batch_no=9),
        log_row(db, action="sell", rule_id="S1"),
        log_row(db, action="sell", rule_id="P3", status="missed"),
        log_row(db, action="sell", rule_id="X9"),
        log_row(db, exit_stamped_on="2026-08-11"),
        log_row(db, settled_at=None, settled_open_price=None),
        log_row(db, settled_at="2001-01-01T00:00:00+00:00"),
    ]
    log_row(db, action="sell", rule_id="EMERGENCY")
    log_row(db, action="defer", rule_id="R2", status="pending")
    log_row(db, action="skip", rule_id="R3", status="pending")
    log_row(db, action="none", rule_id="REBALANCE", status="pending")
    log_row(db, settled=0, status="pending", settled_at=None)
    rows = store.read_judged_directives()
    assert [row.directive_id for row in rows] == listed[::-1]
    by_id = {row.directive_id: row for row in rows}
    assert by_id[listed[1]].batch_status is None
    assert by_id[listed[0]].batch_status == "planned"
    # Every executed buy of batch 1, whatever its date.
    assert by_id[listed[0]].executed_buys == 4
    assert by_id[listed[6]].settled_at is None
