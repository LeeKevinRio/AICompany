"""ADR-0051 Decision 3, 4: what :meth:`PlaybookStore.read_judged_directives` reads."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.playbook.engine import settle_directive
from app.playbook.models import Directive, RecentSettlementsBlock
from app.playbook.recent_settlements import RecentWindow, build_recent_settlements
from app.playbook.store import PlaybookStore
from tests.prb_ruling import appendix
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


def _built(store: PlaybookStore) -> RecentSettlementsBlock:
    return build_recent_settlements(
        store.read_judged_directives(),
        window=RecentWindow(start=date(2026, 8, 1), end=date(2026, 12, 30), degraded=False),
        rule_set_confirmed=True,
    )


def _sell(rule_id: str, *, batch_no: int | None = 1, shares: int = 900) -> Directive:
    return buy_line(batch_no=batch_no, shares=shares).model_copy(
        update={"action": "sell", "rule_id": rule_id, "limit_low": None, "limit_high": None}
    )


@pytest.mark.parametrize(
    ("rule_id", "band", "status", "kind", "labels"),
    [
        ("S1", None, "executed", "stop_sell_executed", ("S1 單批停損", "帳冊判定成交")),
        ("P1", None, "executed", "profit_sell_executed", ("P1 停利", "帳冊判定成交")),
        (
            "P1",
            (Decimal("50"), Decimal("60")),
            "missed",
            "profit_sell_missed",
            ("P1 停利", "帳冊判定未成交（MISSED）"),
        ),
    ],
)
def test_a_sell_field_by_field_with_its_ordered_shares(
    store: PlaybookStore,
    rule_id: str,
    band: tuple[Decimal, Decimal] | None,
    status: str,
    kind: str,
    labels: tuple[str, str],
) -> None:
    """TB-3: 900 ordered against a batch holding 200."""
    hold(store, "2330", 1, shares=200)
    line = _sell(rule_id)
    if band is not None:
        line = line.model_copy(update={"limit_low": band[0], "limit_high": band[1]})
    _settle(store, line, "80")
    (row,) = _built(store).rows
    settled_on = row.settled_on
    assert settled_on is not None
    assert row.model_dump(exclude={"notes", "settled_on"}) == {
        "directive_id": 1,
        "symbol": "2330",
        "batch_no": 1,
        "action": "sell",
        "rule_id": rule_id,
        "shares": 900,
        "execution_date": "2026-08-12",
        "status": status,
        "open_price": "80",
        "kind": kind,
        "text": (
            f"2330｜第 1 批｜賣出｜{labels[0]}｜指令股數 900 股｜預定執行日 2026-08-12｜"
            f"{labels[1]}｜判定用的開盤價 80.00｜帳冊判定日期（台北）{settled_on}"
        ),
    }
    assert len(row.notes) == 1


def test_a_twin_buy_outside_the_period_still_counts(store: PlaybookStore, db: Path) -> None:
    """TB-12: two executed buys of one batch, one of them judged long before."""
    hold(store, "2330", 1)
    log_row(db, settled_at="2001-01-01T00:00:00+00:00")
    log_row(db)
    (row,) = _built(store).rows
    assert (row.directive_id, row.kind) == (2, "buy_multiple_fills")
    assert row.notes == [appendix("**B6　`buy_multiple_fills`**")]


@pytest.mark.parametrize(
    ("held", "kind", "marker"),
    [
        ((), "s2_nothing_moved", "S2b"),
        ((200, 300), "s2_moved", "S2a"),
    ],
)
def test_an_s2_is_one_line_however_many_batches_moved(
    store: PlaybookStore, held: tuple[int, ...], kind: str, marker: str
) -> None:
    """TB-12, TB-13: one zero record, and several records; 900 ordered, less moved."""
    for batch_no, shares in enumerate(held, start=1):
        hold(store, "2330", batch_no, shares=shares)
    _settle(store, _sell("S2", batch_no=None), "80")
    (row,) = _built(store).rows
    assert (row.kind, row.shares) == (kind, 900)
    assert row.notes == [appendix(f"**{marker}　`{kind}`**")]


def test_an_s2_with_no_move_record_is_one_line(store: PlaybookStore, db: Path) -> None:
    """TB-12: a claim that never reached the book."""
    log_row(db, action="sell", rule_id="S2", batch_no=None)
    (row,) = _built(store).rows
    assert row.notes == [appendix("**S2c　`s2_no_move_record`**")]


@pytest.mark.parametrize(
    ("rule_id", "kind", "marker"),
    [("S1", "stop_sell_executed", "S1"), ("P1", "profit_sell_executed", "P1")],
)
@pytest.mark.parametrize("book", ["moved", "no_holding", "claimed_only"])
def test_a_batch_sell_reads_the_same_whatever_the_book_did(
    store: PlaybookStore, book: str, rule_id: str, kind: str, marker: str
) -> None:
    """TB-13: the line says the book may have reduced, and nothing stronger."""
    if book != "no_holding":
        hold(store, "2330", 1, shares=900)
    if book == "claimed_only":
        log_like_before_n172a(store, [_sell(rule_id)])
        (item,) = store.pending_directives()
        assert store.claim_directive(item.directive_id, status="executed", open_price=Decimal("80"))
    else:
        _settle(store, _sell(rule_id), "80")
    (row,) = _built(store).rows
    assert row.kind == kind
    assert row.notes == [appendix(f"**{marker}　`{kind}`**")]
    assert "帳冊可能已依這筆減少股數" in row.notes[0]
