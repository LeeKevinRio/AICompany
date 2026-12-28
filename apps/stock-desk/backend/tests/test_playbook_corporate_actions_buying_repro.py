"""Characterization: buying after a split, a halted execution date, entry dates (D78).

**These assertions describe existing behaviour that is still to be dealt with.
They are NOT the expected behaviour.**

``test_control_*`` cases are arithmetic counterfactuals (the book's share count
or the post-split prices scaled by hand); they do not say what the market would
have done without the event.

Holdings and cash are always synthetic. "0050 split" cases use the real TWSE
open and close (close 188.65 on 2025-06-10, next bar 2025-06-18); the ratio 4
used by the controls is inferred from those prices.

The "buys more" cases with no stop at all need the split holding not to trip S1 (cost x 0.90),
S2 (average cost x 0.85) or S3 (portfolio below -8 %) at the post-split price:
with a close of 47.10 the pre-split cost has to be below about 51. With a higher
cost the stop blocks the symbol only for a while (see the "after expiry" cases).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.data.interface import PriceBar
from app.playbook import wording
from app.playbook.models import Directive, PlaybookEvaluation
from tests.api_helpers import recent_bars
from tests.playbook_corporate_actions_helpers import (
    buys,
    multiplied,
    open_book,
    real_bars,
    sells,
)
from tests.s2_fill_helpers import calls
from tests.same_day_helpers import START_CASH, Desk, hold

SPLIT_RESUME = date(2025, 6, 18)
#: First schedule day (Thursday) after the halt; its lines execute on 06-20.
BUY_DAY = date(2025, 6, 19)


def _split(last: date) -> list[PriceBar]:
    return real_bars("0050", date(2025, 5, 1), last)


def _split_times_four(last: date) -> list[PriceBar]:
    return multiplied(_split(last), since=SPLIT_RESUME, factor=Decimal("4"))


def _funded(desk: Desk, cash: str) -> Desk:
    desk.store.set_capital(cash=Decimal(cash), total_deploy=START_CASH, source="initial")
    return desk


def _only_buy(evaluation: PlaybookEvaluation) -> Directive:
    (line,) = buys(evaluation)
    return line


# --- 1. the 30 % cash floor after a split ----------------------------------------------


def test_current_behaviour_cash_floor_allows_the_full_batch_after_a_split(
    tmp_path: Path,
) -> None:
    """Book: 4,000 shares at cost 50, cash 400,000, total_deploy 1,000,000.

    Batch size 1,000,000 / 5 / 3 = 66,666.67; // 47.10 = 1,415.
    Assets the engine sees: 400,000 + 4,000 x 47.10 = 588,400; floor 30 % =
    176,520; budget 223,480 >= 1,415 x 47.10, so no shrink: 1,415 shares.
    """
    desk = _funded(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="50", shares=4000),
        "400000",
    )

    evaluation = desk.service.evaluate_today(today=BUY_DAY)

    assert sells(evaluation) == []
    assert evaluation.mode == "normal"
    line = _only_buy(evaluation)
    assert (line.batch_no, line.shares) == (2, 1415)
    assert wording.SHRINK_NOTE.format(planned=1415, actual=1144) not in line.rule_summary


def test_control_cash_floor_shrinks_the_batch_with_the_share_count_scaled(
    tmp_path: Path,
) -> None:
    """Same prices, book shares x 4 = 16,000 (only the share count is changed).

    Assets 400,000 + 16,000 x 47.10 = 1,153,600; floor 346,080; budget 53,920;
    // 47.10 = 1,144 shares.
    """
    desk = _funded(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="50", shares=16000),
        "400000",
    )

    line = _only_buy(desk.service.evaluate_today(today=BUY_DAY))

    assert line.shares == 1144
    assert wording.SHRINK_NOTE.format(planned=1415, actual=1144) in line.rule_summary


def test_control_cash_floor_shrinks_the_batch_on_prices_times_four(tmp_path: Path) -> None:
    """Prices x 4 from 06-18 (close 188.40), book unchanged at 4,000 shares.

    Batch 66,666.67 // 188.40 = 353; budget 53,920 // 188.40 = 286 shares
    (286 x 4 = 1,144). P1 also fires on batch 1 on this path (cost 50).
    """
    desk = _funded(
        open_book(
            tmp_path / "a.db", _split_times_four(BUY_DAY), symbol="0050", cost="50", shares=4000
        ),
        "400000",
    )

    assert _only_buy(desk.service.evaluate_today(today=BUY_DAY)).shares == 286


def test_current_behaviour_buys_although_scaled_holding_is_already_past_the_floor(
    tmp_path: Path,
) -> None:
    """Cash 320,000.

    Book: budget 320,000 - 30 % x 508,400 = 167,480: buys 1,415.
    Shares x 4: 320,000 - 30 % x 1,073,600 = -2,080: no buy line at all.
    """
    book = _funded(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="50", shares=4000),
        "320000",
    )
    scaled = _funded(
        open_book(tmp_path / "b.db", _split(BUY_DAY), symbol="0050", cost="50", shares=16000),
        "320000",
    )

    assert _only_buy(book.service.evaluate_today(today=BUY_DAY)).shares == 1415
    evaluation = scaled.service.evaluate_today(today=BUY_DAY)
    assert buys(evaluation) == []
    assert wording.SHRINK_TO_ZERO_NOTE.format(symbol="0050", batch_no=2) in evaluation.warnings


# --- 2. the third batch ----------------------------------------------------------------


def _two_batches_held(desk: Desk, symbol: str, *, shares: int, cost: str) -> Desk:
    hold(desk.store, symbol, 2, shares=shares, cost=cost)
    return desk


def test_current_behaviour_third_batch_subtracts_pre_split_share_counts(tmp_path: Path) -> None:
    """Batches 1 and 2: 1,333 shares each at 50 (66,666.67 // 50).

    Third batch = 200,000 // 47.10 - (1,333 + 1,333) = 4,246 - 2,666 = 1,580.
    """
    desk = _two_batches_held(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="50", shares=1333),
        "0050",
        shares=1333,
        cost="50",
    )

    evaluation = desk.service.evaluate_today(today=BUY_DAY)

    assert sells(evaluation) == []
    line = _only_buy(evaluation)
    assert (line.batch_no, line.shares) == (3, 1580)


@pytest.mark.parametrize(
    ("bars", "held"),
    [
        pytest.param(_split, 5332, id="share-count-times-four"),
        pytest.param(_split_times_four, 1333, id="prices-times-four"),
    ],
)
def test_control_third_batch_is_one_share_when_units_agree(
    tmp_path: Path, bars: Callable[[date], list[PriceBar]], held: int
) -> None:
    """4,246 - 10,664 < 0, or 200,000 // 188.40 = 1,061 - 2,666 < 0.

    The engine floors the last batch at 1 share: max(1, negative) = 1.
    """
    series = bars(BUY_DAY)
    desk = _two_batches_held(
        open_book(tmp_path / "a.db", series, symbol="0050", cost="50", shares=held),
        "0050",
        shares=held,
        cost="50",
    )

    line = _only_buy(desk.service.evaluate_today(today=BUY_DAY))

    assert (line.batch_no, line.shares) == (3, 1)


def test_current_behaviour_no_third_batch_when_the_split_trips_s2(tmp_path: Path) -> None:
    """On the split day itself, cost 180: S2 (153.00 > 47.10) comes first.

    The symbol gets the S2 line, is blacklisted, and has no buy line.
    """
    desk = _two_batches_held(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="180", shares=353),
        "0050",
        shares=353,
        cost="180",
    )

    evaluation = desk.service.evaluate_today(today=BUY_DAY)

    assert [line.rule_id for line in sells(evaluation)] == ["S2"]
    assert buys(evaluation) == []


def _small_ratio_book(db_path: Path, held: int) -> Desk:
    """Synthetic: 30 closes of 100, then 95 on Thursday 2026-08-13."""
    bars = recent_bars([100.0] * 30 + [95.0], symbol="2330", end=date(2026, 8, 13))
    return _two_batches_held(
        open_book(db_path, bars, symbol="2330", cost="100", shares=held),
        "2330",
        shares=held,
        cost="100",
    )


def test_current_behaviour_third_batch_after_a_small_ratio_event(tmp_path: Path) -> None:
    """Synthetic stock dividend (100 -> 95), no low cost needed: S1 is 90, S3 sees -5 %.

    Batches 1 and 2 hold 666 each. 200,000 // 95 = 2,105; 2,105 - 1,332 = 773.
    """
    desk = _small_ratio_book(tmp_path / "a.db", 666)

    line = _only_buy(desk.service.evaluate_today(today=date(2026, 8, 13)))

    assert (line.batch_no, line.shares) == (3, 773)


def test_control_third_batch_after_a_small_ratio_event_with_shares_scaled(
    tmp_path: Path,
) -> None:
    """666 x 100 / 95 = 701 each; 2,105 - 1,402 = 703."""
    desk = _small_ratio_book(tmp_path / "a.db", 701)

    assert _only_buy(desk.service.evaluate_today(today=date(2026, 8, 13))).shares == 703


# --- 3. execution date without a bar (halt) --------------------------------------------

HALT_T = date(2025, 6, 10)  # Tuesday, the last bar before the halt
NO_BAR_DAY = date(2025, 6, 11)


@pytest.mark.parametrize(
    ("cost", "rule_id"),
    [
        pytest.param(None, "R1", id="buy"),
        pytest.param("150", "P1", id="take-profit-sell"),  # 188.65 >= 180.00
        pytest.param("220", "S1", id="stop-sell"),  # 188.65 < 198.00, >= 187.00
    ],
)
def test_current_behaviour_line_due_in_the_halt_stays_unsettled(
    tmp_path: Path, cost: str | None, rule_id: str
) -> None:
    """Decided on 06-10 (real close 188.65); 06-11 has no bar and never gets one.

    Still unsettled after trading resumed, and again once 06-11 has left the
    180-day window the service loads. Nothing is booked.
    """
    desk = open_book(tmp_path / "a.db", _split(date(2025, 6, 30)), symbol="0050", cost=cost)
    issued = desk.service.evaluate_today(today=HALT_T).directives
    (line,) = [item for item in issued if item.rule_id == rule_id and item.batch_no == 1]
    assert line.execution_date == NO_BAR_DAY
    before = (desk.store.list_batches(), desk.store.portfolio_state().cash)

    for today in (date(2025, 6, 30), date(2026, 1, 5)):
        result = desk.service.settle_pending(today=today)

        assert result.settled == []
        assert rule_id in [item.directive.rule_id for item in result.unsettled]
        assert all(item.directive.execution_date == NO_BAR_DAY for item in result.unsettled)

    assert (desk.store.list_batches(), desk.store.portfolio_state().cash) == before


def test_current_behaviour_same_batch_is_issued_again_after_the_halt(tmp_path: Path) -> None:
    """The old buy stays pending while a new one for batch 1 is issued and filled.

    06-19 (close 47.10): 66,666.67 // 47.10 = 1,415 shares, executed on 06-20.
    """
    desk = open_book(tmp_path / "a.db", _split(date(2025, 6, 20)), symbol="0050")
    old = _only_buy(desk.service.evaluate_today(today=HALT_T))

    new = _only_buy(desk.service.evaluate_today(today=BUY_DAY))
    result = desk.service.settle_pending(today=date(2025, 6, 20))

    assert (old.batch_no, old.execution_date) == (1, NO_BAR_DAY)
    assert (new.batch_no, new.shares, new.execution_date) == (1, 1415, date(2025, 6, 20))
    assert result.executed == 1
    assert [item.directive.execution_date for item in result.unsettled] == [NO_BAR_DAY]


# --- 4. the book's entry date ----------------------------------------------------------


def test_current_behaviour_settlement_writes_the_execution_date_as_entry_date(
    tmp_path: Path,
) -> None:
    """R1 decided 06-19, filled at the 06-20 open: entry_date is 06-20.

    Planned batches have none.
    """
    desk = open_book(tmp_path / "a.db", _split(date(2025, 6, 20)), symbol="0050")
    desk.service.evaluate_today(today=BUY_DAY)

    desk.service.settle_pending(today=date(2025, 6, 20))

    assert [(b.batch_no, b.status, b.entry_date) for b in desk.store.list_batches()] == [
        (1, "open", date(2025, 6, 20)),
        (2, "planned", None),
        (3, "planned", None),
    ]


def test_current_behaviour_book_accepts_a_held_batch_without_an_entry_date(
    tmp_path: Path,
) -> None:
    """Neither the store nor the evaluation requires it on an open batch.

    Inside ``app/`` only the buy settlement opens a batch; ``save_batch`` and
    ``ensure_batches`` have no caller there, so rows written by anything outside
    ``app/`` are not covered by that path.
    """
    desk = open_book(tmp_path / "a.db", _split(HALT_T), symbol="0050", cost="220", entry_date=None)

    evaluation = desk.service.evaluate_today(today=HALT_T)

    batch = desk.store.get_batch("0050", 1)
    assert batch is not None and (batch.status, batch.entry_date) == ("open", None)
    assert [line.rule_id for line in sells(evaluation)] == ["S1"]
    assert calls("save_batch") == []
    assert calls("ensure_batches") == []


# --- 2b. the third batch after the blacklist / freeze has expired ----------------------


def _then_flat(bars: list[PriceBar], price: str, *, until: date) -> list[PriceBar]:
    """``bars`` followed by synthetic weekday bars at ``price`` up to ``until``."""
    last = bars[-1]
    value = Decimal(price)
    flat = {"open": value, "high": value, "low": value, "close": value}
    days = (last.date + timedelta(days=n) for n in range(1, (until - last.date).days + 1))
    return [*bars, *(last.model_copy(update={**flat, "date": d}) for d in days if d.weekday() < 5)]


#: First Thursday after the blacklist of 2025-06-18 (until 2025-09-10) has run out.
AFTER_BLACKLIST = date(2025, 9, 11)


@pytest.mark.parametrize(
    ("held", "third"),
    [
        # 200,000 // 47.50 = 4,210; 4,210 - (370 + 370) = 3,470.
        pytest.param(370, 3470, id="current-pre-split-counts"),
        # control: 4,210 - (1,480 + 1,480) = 1,250.
        pytest.param(1480, 1250, id="control-counts-times-four"),
    ],
)
def test_current_behaviour_third_batch_after_blacklist_expiry_counts_sold_batches(
    tmp_path: Path, held: int, third: int
) -> None:
    """S2 on the split, settled, blacklist expired, then batch 3 is issued.

    Batches 1 and 2 (370 each = 66,666.67 // 180) are closed by the S2
    settlement, yet their ``shares`` are still subtracted (every batch that is
    not ``planned`` counts). Real bars to 06-19, synthetic flat 47.50 after it.
    """
    bars = _then_flat(_split(date(2025, 6, 19)), "47.50", until=AFTER_BLACKLIST)
    desk = _two_batches_held(
        open_book(tmp_path / "a.db", bars, symbol="0050", cost="180", shares=held),
        "0050",
        shares=held,
        cost="180",
    )
    assert [x.rule_id for x in sells(desk.service.evaluate_today(today=SPLIT_RESUME))] == ["S2"]
    desk.service.settle_pending(today=date(2025, 6, 19))
    assert [b.status for b in desk.store.list_batches()] == ["closed", "closed", "planned"]
    blocked = desk.service.evaluate_today(today=date(2025, 9, 9))  # Tuesday, still listed
    assert buys(blocked) == []

    line = _only_buy(desk.service.evaluate_today(today=AFTER_BLACKLIST))

    assert (line.batch_no, line.shares) == (3, third)


@pytest.mark.parametrize(
    ("held", "third"),
    [
        # 200,000 // 93 = 2,150; 2,150 - 1,332 = 818.
        pytest.param(666, 818, id="current-pre-event-counts"),
        # control: 666 x 100 / 91.5 = 727 each; 2,150 - 1,454 = 696.
        pytest.param(727, 696, id="control-counts-scaled"),
    ],
)
def test_current_behaviour_third_batch_after_an_s3_freeze_expires(
    tmp_path: Path, held: int, third: int
) -> None:
    """Synthetic: 100 -> 91.50 on Thursday 2026-08-13, cost 100, no S1 (90).

    (91.50 - 100) / 100 = -8.5 %: S3 only, frozen until 2026-08-27. S3 would
    arm again while the book loss stays below -8 %, so the series recovers to 93
    (-7 %) from 08-14 on; batch 3 is issued on Tuesday 2026-09-01.
    """
    step = recent_bars([100.0] * 30 + [91.5], symbol="2330", end=date(2026, 8, 13))
    bars = _then_flat(step, "93", until=date(2026, 9, 1))
    desk = _two_batches_held(
        open_book(tmp_path / "a.db", bars, symbol="2330", cost="100", shares=666),
        "2330",
        shares=666,
        cost="100",
    )
    frozen = desk.service.evaluate_today(today=date(2026, 8, 13))
    assert (frozen.mode, sells(frozen), buys(frozen)) == ("frozen", [], [])
    # The control differs only in the share counts used after the freeze.
    for batch_no in (1, 2):
        hold(desk.store, "2330", batch_no, shares=held, cost="100")

    evaluation = desk.service.evaluate_today(today=date(2026, 9, 1))

    assert evaluation.mode == "normal"
    line = _only_buy(evaluation)
    assert (line.batch_no, line.shares) == (3, third)


# --- 3b. another symbol's buy when the split holding is under-valued -------------------

OTHER = "2330"


def _add_other(desk: Desk) -> Desk:
    """A second symbol at a synthetic flat 100 on the same sessions, three planned batches."""
    template = recent_bars([100.0], symbol=OTHER)[0]
    dates = [bar.date for bar in desk.prices.bars["0050"]]
    desk.prices.seed(OTHER, [template.model_copy(update={"date": d}) for d in dates])
    desk.store.ensure_batches([OTHER], batches_per_target=3)
    return desk


def _no_more_entries(desk: Desk, *batch_nos: int) -> None:
    """Mark 0050's remaining batches skipped so only the other symbol can buy."""
    for batch_no in batch_nos:
        batch = desk.store.get_batch("0050", batch_no)
        assert batch is not None
        desk.store.save_batch(batch.model_copy(update={"status": "skipped"}))


@pytest.mark.parametrize(
    ("held", "shares"),
    [
        # 200,000 - 30 % x (200,000 + 4,000 x 47.10) leaves 83,480: full 666.
        pytest.param(4000, 666, id="current-pre-split-count"),
        # control: 200,000 - 30 % x (200,000 + 16,000 x 47.10) < 0: nothing.
        pytest.param(16000, 0, id="control-count-times-four"),
    ],
)
def test_current_behaviour_other_symbol_buy_uses_the_under_valued_holding(
    tmp_path: Path, held: int, shares: int
) -> None:
    """No stop, no freeze (cost 50). Other symbol: 66,666.67 // 100 = 666 shares."""
    desk = _funded(
        open_book(tmp_path / "a.db", _split(BUY_DAY), symbol="0050", cost="50", shares=held),
        "200000",
    )
    _no_more_entries(_add_other(desk), 2, 3)

    evaluation = desk.service.evaluate_today(today=BUY_DAY)

    assert [(x.symbol, x.shares) for x in buys(evaluation)] == ([(OTHER, shares)] if shares else [])


#: First Thursday after the S3 freeze of 2025-06-18 (until 2025-07-02).
AFTER_FREEZE = date(2025, 7, 3)


def test_current_behaviour_other_symbol_buy_after_the_split_holding_was_booked_as_sold(
    tmp_path: Path,
) -> None:
    """S2 sells the 740 booked shares; a 1-for-4 (inferred) holder keeps 2,220 more.

    Cash 80,000 + 740 x 47.50 = 115,150, and the book shows no 0050 left.
    Budget 70 % x 115,150 = 80,605: the other symbol gets the full 666 shares.
    """
    bars = _then_flat(_split(date(2025, 6, 19)), "47.50", until=AFTER_FREEZE)
    desk = _funded(
        open_book(tmp_path / "a.db", bars, symbol="0050", cost="180", shares=370), "80000"
    )
    hold(desk.store, "0050", 2, shares=370, cost="180")
    _add_other(desk)
    desk.service.evaluate_today(today=SPLIT_RESUME)
    desk.service.settle_pending(today=date(2025, 6, 19))
    assert desk.store.portfolio_state().cash == Decimal("115150")

    line = _only_buy(desk.service.evaluate_today(today=AFTER_FREEZE))

    assert (line.symbol, line.shares) == (OTHER, 666)


def test_control_other_symbol_buy_with_the_unsold_shares_in_the_book(tmp_path: Path) -> None:
    """Same cash 115,150 with the 2,220 unsold shares (cost 45) counted.

    Assets 115,150 + 2,220 x 47.50 = 220,600; 115,150 - 30 % = 48,970: 489 shares.
    """
    bars = _then_flat(_split(date(2025, 6, 19)), "47.50", until=AFTER_FREEZE)
    desk = _funded(
        open_book(tmp_path / "a.db", bars, symbol="0050", cost="45", shares=2220), "115150"
    )
    _no_more_entries(_add_other(desk), 2, 3)

    line = _only_buy(desk.service.evaluate_today(today=AFTER_FREEZE))

    assert (line.symbol, line.shares) == (OTHER, 489)
