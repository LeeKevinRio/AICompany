"""Characterization: exit-day buys, holidays, skipped and sold-out batches (D94).

**These assertions describe existing behaviour that is still to be dealt with.
They are NOT the expected behaviour** (RC-2528, 2530, 2532, 2533).

``test_control_*`` cases are the comparison arms: the same book with one input
changed by hand. Every holding and every cash figure is synthetic. Price series
are synthetic (flat unless said otherwise) except where "real 0050" is written.
Holidays are synthetic too: weekdays for which no bar is seeded.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.data.interface import PriceBar
from app.playbook.models import PlaybookEvaluation
from tests.api_helpers import recent_bars
from tests.playbook_corporate_actions_helpers import buys, open_book, real_bars, sells
from tests.same_day_helpers import Desk, hold

SYMBOL = "2330"
THURSDAY = date(2026, 8, 13)
FRIDAY = date(2026, 8, 14)


def _bars(closes: list[float], *, end: date) -> list[PriceBar]:
    """Synthetic consecutive daily bars ending ``end``."""
    return recent_bars(closes, symbol=SYMBOL, end=end)


def _weekdays(
    first: date, last: date, *, closed: Sequence[date] = (), prices: dict[date, str] | None = None
) -> list[PriceBar]:
    """Synthetic weekday bars; ``prices`` sets the price from each of its dates on."""
    template = recent_bars([100.0], symbol=SYMBOL)[0]
    price = Decimal("100")
    bars = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        price = Decimal((prices or {}).get(day, price))
        if day.weekday() >= 5 or day in closed:
            continue
        fields = {"open": price, "high": price, "low": price, "close": price, "date": day}
        bars.append(template.model_copy(update=fields))
    return bars


def _lines(evaluation: PlaybookEvaluation) -> list[tuple[str, str, object, int]]:
    return [(x.action, x.rule_id, x.batch_no, x.shares) for x in evaluation.directives]


def _book(desk: Desk) -> list[tuple[str, int, int]]:
    """``(status, shares, remaining_shares)`` per batch."""
    return [(b.status, b.shares, b.remaining_shares) for b in desk.store.list_batches()]


# --- 1. a take-profit exit and a buy of the same symbol in one evaluation (RC-2528) -----


@pytest.mark.parametrize(
    ("last_close", "cost", "flags", "sold", "bought", "held_after"),
    [
        # 98 < 25MA (24 x 100 + 98) / 25 = 99.92: the rest of batch 1 goes.
        # Batch 2 = 66,666.67 // 98 = 680.
        pytest.param(
            98.0,
            "80",
            {"p1_done": True, "p2_done": True, "trailing_active": True},
            ("P2", 300),
            680,
            ("closed", 300, 0),
            id="trailing-25ma",
        ),
        # 100 >= 80 x 1.20 = 96: sell 100. Batch 2 = 666.
        pytest.param(100.0, "80", {}, ("P1", 100), 666, ("open", 300, 200), id="p1"),
        # 100 >= 70 x 1.35 = 94.50 with P1 done: sell 100.
        pytest.param(100.0, "70", {"p1_done": True}, ("P2", 100), 666, ("open", 300, 200), id="p2"),
    ],
)
def test_current_behaviour_take_profit_day_also_buys_the_next_batch(
    tmp_path: Path,
    last_close: float,
    cost: str,
    flags: dict[str, bool],
    sold: tuple[str, int],
    bought: int,
    held_after: tuple[str, int, int],
) -> None:
    """One symbol, batch 1 (300 shares) in profit, batch 2 planned, a Thursday.

    Both lines are issued; next day at the same price both are judged filled.
    """
    bars = _bars([100.0] * 30 + [last_close, last_close], end=FRIDAY)
    desk = open_book(tmp_path / "a.db", bars, symbol=SYMBOL, cost=cost, **flags)

    evaluation = desk.service.evaluate_today(today=THURSDAY)

    assert _lines(evaluation) == [("sell", sold[0], 1, sold[1]), ("buy", "R1", 2, bought)]

    result = desk.service.settle_pending(today=FRIDAY)

    assert (result.executed, result.missed) == (2, 0)
    assert _book(desk) == [held_after, ("open", bought, bought), ("planned", 0, 0)]


def test_control_only_the_buy_when_no_exit_condition_is_met(tmp_path: Path) -> None:
    """Same flat 100, cost 90: below 90 x 1.20 = 108, so batch 2 alone is bought."""
    desk = open_book(tmp_path / "a.db", _bars([100.0] * 31, end=THURSDAY), symbol=SYMBOL, cost="90")

    assert _lines(desk.service.evaluate_today(today=THURSDAY)) == [("buy", "R1", 2, 666)]


def test_control_trailing_batch_that_has_not_broken_the_line(tmp_path: Path) -> None:
    """Trailing on, flat 100: close equals the 25MA and the peak; only batch 2 is bought."""
    desk = open_book(
        tmp_path / "a.db",
        _bars([100.0] * 31, end=THURSDAY),
        symbol=SYMBOL,
        cost="80",
        p1_done=True,
        p2_done=True,
        trailing_active=True,
    )

    assert _lines(desk.service.evaluate_today(today=THURSDAY)) == [("buy", "R1", 2, 666)]


def test_current_behaviour_trailing_peak_exit_day_also_buys_the_next_batch(
    tmp_path: Path,
) -> None:
    """The other trailing trigger: 92 < peak 110 x 0.88 = 96.80, above the 25MA.

    25MA (24 x 90 + 92) / 25 = 90.08; change +2.22 %, so R2 does not defer.
    Batch 2 = 66,666.67 // 92 = 724. Next day both are judged filled.
    ``peak_close`` 110 is written into the book; no seeded bar ever closed at 110.
    """
    bars = _bars([90.0] * 30 + [92.0, 92.0], end=FRIDAY)
    desk = open_book(
        tmp_path / "a.db",
        bars,
        symbol=SYMBOL,
        cost="80",
        p1_done=True,
        p2_done=True,
        trailing_active=True,
        peak_close=Decimal("110"),
    )

    evaluation = desk.service.evaluate_today(today=THURSDAY)

    assert _lines(evaluation) == [("sell", "P2", 1, 300), ("buy", "R1", 2, 724)]
    # The measured trigger, not the P2 rule text (which names both triggers).
    assert (
        "移動停利觸發：收盤 92.00 < 波段最高收盤 110.00 ×0.88"
        in evaluation.directives[0].rule_summary
    )
    result = desk.service.settle_pending(today=FRIDAY)
    assert (result.executed, result.missed) == (2, 0)


def test_control_no_trailing_exit_with_a_lower_written_peak(tmp_path: Path) -> None:
    """Same bars, peak_close written as 100: 92 >= 100 x 0.88 = 88, above the 25MA.

    Nothing is sold; batch 2 (724) alone is bought.
    """
    desk = open_book(
        tmp_path / "a.db",
        _bars([90.0] * 30 + [92.0], end=THURSDAY),
        symbol=SYMBOL,
        cost="80",
        p1_done=True,
        p2_done=True,
        trailing_active=True,
        peak_close=Decimal("100"),
    )

    assert _lines(desk.service.evaluate_today(today=THURSDAY)) == [("buy", "R1", 2, 724)]


def test_current_behaviour_overheat_day_defers_the_buy_instead(tmp_path: Path) -> None:
    """Not reproduced for P3: its BIAS25 line (15 %) is above R2's chase line (10 %).

    Close 120 after flat 100: 25MA 100.80, BIAS25 19.05 %. P3 sells 100 and
    batch 2 gets an R2 deferral, not a buy.
    """
    desk = open_book(
        tmp_path / "a.db", _bars([100.0] * 30 + [120.0], end=THURSDAY), symbol=SYMBOL, cost="110"
    )

    evaluation = desk.service.evaluate_today(today=THURSDAY)

    assert _lines(evaluation) == [("sell", "P3", 1, 100), ("defer", "R2", 2, 0)]


# --- 2. blacklist and freeze periods that contain closed weekdays (RC-2532) -------------

#: Synthetic nine-weekday break inside the 60-day blacklist.
LONG_BREAK = tuple(date(2026, 9, 28) + timedelta(days=n) for n in (0, 1, 2, 3, 4, 7, 8, 9, 10))
#: 2026-08-13 plus 60 weekdays: twelve weeks.
BLACKLIST_UNTIL = date(2026, 11, 5)


def _blacklist_over(db_path: Path, closed: tuple[date, ...], sessions: int) -> None:
    """S2 on Thursday 2026-08-13 (84 < 85.00, cost 100), flat 84 afterwards.

    ``sessions`` counts the bars this test seeds inside (08-13, 11-05]; it only
    describes the scenario. The end date, the listing and the lines are the
    service's own output.
    """
    bars = _weekdays(date(2026, 6, 1), date(2026, 11, 10), closed=closed, prices={THURSDAY: "84"})
    desk = open_book(db_path, bars, symbol=SYMBOL, cost="100", shares=666)
    assert [x.rule_id for x in sells(desk.service.evaluate_today(today=THURSDAY))] == ["S2"]
    desk.service.settle_pending(today=FRIDAY)

    state = desk.store.symbol_states(THURSDAY)[SYMBOL]
    assert state.blacklist_until == BLACKLIST_UNTIL
    assert sum(THURSDAY < bar.date <= BLACKLIST_UNTIL for bar in bars) == sessions
    assert buys(desk.service.evaluate_today(today=BLACKLIST_UNTIL)) == []
    assert desk.store.symbol_states(BLACKLIST_UNTIL)[SYMBOL].blacklisted
    after = desk.store.symbol_states(date(2026, 11, 6)).get(SYMBOL)
    assert after is None or not after.blacklisted

    evaluation = desk.service.evaluate_today(today=date(2026, 11, 10))

    assert _lines(evaluation) == [("buy", "R1", 2, 793)]


def test_current_behaviour_blacklist_end_counts_unknown_holidays_as_sessions(
    tmp_path: Path,
) -> None:
    """The end date is fixed at the trigger, when later holidays are not known.

    60 weekdays on = 11-05; with the nine-weekday break only 60 - 9 = 51
    sessions lie inside. Still listed on 11-05, free on 11-06; batch 2 is bought
    on Tuesday 11-10: 66,666.67 // 84 = 793.
    """
    _blacklist_over(tmp_path / "a.db", LONG_BREAK, 51)


def test_control_blacklist_end_without_closed_weekdays(tmp_path: Path) -> None:
    """Same end date 11-05, with all 60 sessions inside it."""
    _blacklist_over(tmp_path / "a.db", (), 60)


FREEZE_UNTIL = date(2026, 8, 27)  # 2026-08-13 plus 10 weekdays


def _freeze_over(db_path: Path, closed: tuple[date, ...], sessions: int) -> None:
    """S3 only on 2026-08-13 (91.50, cost 100: -8.5 %), 93 from 08-14 on.

    The price goes back to 93 (-7 %) so that S3 does not arm again when the
    freeze ends; with the loss still below -8 % it would, and "can buy again
    after the end date" would not be observable. ``sessions`` counts the seeded
    bars inside (08-13, 08-27] and only describes the scenario.
    """
    bars = _weekdays(
        date(2026, 6, 1),
        date(2026, 9, 1),
        closed=closed,
        prices={THURSDAY: "91.5", FRIDAY: "93"},
    )
    desk = open_book(db_path, bars, symbol=SYMBOL, cost="100", shares=666)

    first = desk.service.evaluate_today(today=THURSDAY)

    assert (first.mode, _lines(first)) == ("frozen", [])
    assert desk.store.portfolio_state().freeze_until == FREEZE_UNTIL
    assert sum(THURSDAY < bar.date <= FREEZE_UNTIL for bar in bars) == sessions
    assert desk.service.evaluate_today(today=FREEZE_UNTIL).mode == "frozen"
    assert desk.service.evaluate_today(today=date(2026, 8, 28)).mode == "normal"
    assert _lines(desk.service.evaluate_today(today=date(2026, 9, 1))) == [("buy", "R1", 2, 716)]


def test_current_behaviour_freeze_end_counts_unknown_holidays_as_sessions(
    tmp_path: Path,
) -> None:
    """Frozen until 08-27 (10 weekdays); with five closed weekdays, 5 sessions.

    Frozen on 08-27, normal on 08-28; batch 2 is bought on Tuesday 09-01:
    66,666.67 // 93 = 716.
    """
    closed = tuple(date(2026, 8, 17) + timedelta(days=n) for n in range(5))
    _freeze_over(tmp_path / "a.db", closed, 5)


def test_control_freeze_end_without_closed_weekdays(tmp_path: Path) -> None:
    """Same end date 08-27, with all 10 sessions inside it."""
    _freeze_over(tmp_path / "a.db", (), 10)


# --- 3. a skipped batch and the size of the last one (RC-2533) --------------------------


def test_current_behaviour_last_batch_includes_the_skipped_batchs_shares(tmp_path: Path) -> None:
    """Flat 100. Batch 1 holds 666; batch 2 has used up three deferrals.

    "Planned with defer_count 3" is written directly: in the normal flow the
    third deferral turns the batch into skipped in that same evaluation. The
    last-batch sum reads only the skipped batch's share count (0).

    Thursday: R3 skips batch 2 (its shares stay 0). Next Tuesday: batch 3 =
    200,000 // 100 - (666 + 0) = 1,334.
    """
    bars = _bars([100.0] * 36, end=date(2026, 8, 18))
    desk = open_book(tmp_path / "a.db", bars, symbol=SYMBOL, cost="90", shares=666)
    second = desk.store.get_batch(SYMBOL, 2)
    assert second is not None
    desk.store.save_batch(second.model_copy(update={"defer_count": 3}))

    assert _lines(desk.service.evaluate_today(today=THURSDAY)) == [("skip", "R3", 2, 0)]
    assert _book(desk)[1] == ("skipped", 0, 0)

    evaluation = desk.service.evaluate_today(today=date(2026, 8, 18))

    assert _lines(evaluation) == [("buy", "R1", 3, 1334)]


def test_control_last_batch_when_nothing_was_skipped(tmp_path: Path) -> None:
    """Batches 1 and 2 hold 666 each: 2,000 - 1,332 = 668."""
    desk = open_book(
        tmp_path / "a.db", _bars([100.0] * 31, end=THURSDAY), symbol=SYMBOL, cost="90", shares=666
    )
    hold(desk.store, SYMBOL, 2, shares=666, cost="90")

    assert _lines(desk.service.evaluate_today(today=THURSDAY)) == [("buy", "R1", 3, 668)]


# --- 4. execution date on New Year's Day (RC-2532, N-176) -------------------------------
#
# tests/test_playbook_settlement_g1.py::
# test_a_back_filled_bar_does_not_buy_an_already_filled_batch_again covers a buy
# whose bar is missing and later back-filled. Here the day is a holiday, so the
# bar never arrives, and sells are covered too.

NEW_YEARS_EVE = date(2026, 12, 31)  # Thursday
NEW_YEARS_DAY = date(2027, 1, 1)  # Friday, no bar
MONDAY = date(2027, 1, 4)


def _new_year(last: date) -> list[PriceBar]:
    return _weekdays(date(2026, 10, 1), last, closed=(NEW_YEARS_DAY,))


@pytest.mark.parametrize(
    ("cost", "line"),
    [
        pytest.param(None, ("buy", "R1", 1, 666), id="buy"),
        pytest.param("115", ("sell", "S1", 1, 300), id="stop-sell"),  # 100 < 103.50
        pytest.param("80", ("sell", "P1", 1, 100), id="take-profit-sell"),  # 100 >= 96
    ],
)
def test_current_behaviour_line_dated_new_years_day_stays_unsettled(
    tmp_path: Path, cost: str | None, line: tuple[str, str, int, int]
) -> None:
    """Decided on 12-31: execution date is 01-01, a weekday nobody knows is closed."""
    desk = open_book(tmp_path / "a.db", _new_year(MONDAY), symbol=SYMBOL, cost=cost)
    issued = desk.service.evaluate_today(today=NEW_YEARS_EVE)
    assert line in _lines(issued)
    assert {x.execution_date for x in issued.directives} == {NEW_YEARS_DAY}
    before = (_book(desk), desk.store.portfolio_state().cash)

    result = desk.service.settle_pending(today=MONDAY)

    assert result.settled == []
    assert line[1] in [x.directive.rule_id for x in result.unsettled]
    assert (_book(desk), desk.store.portfolio_state().cash) == before


def test_current_behaviour_buy_is_issued_again_after_new_years_day(tmp_path: Path) -> None:
    """Monday 01-04 is not a schedule day; Tuesday 01-05 issues batch 1 again.

    It fills on 01-06; the 01-01 line stays unsettled.
    """
    desk = open_book(tmp_path / "a.db", _new_year(date(2027, 1, 6)), symbol=SYMBOL)
    desk.service.evaluate_today(today=NEW_YEARS_EVE)

    assert _lines(desk.service.evaluate_today(today=MONDAY)) == []
    again = desk.service.evaluate_today(today=date(2027, 1, 5))
    assert _lines(again) == [("buy", "R1", 1, 666)]
    result = desk.service.settle_pending(today=date(2027, 1, 6))

    assert result.executed == 1
    assert [x.directive.execution_date for x in result.unsettled] == [NEW_YEARS_DAY]
    assert _book(desk)[0] == ("open", 666, 666)


@pytest.mark.parametrize(
    ("cost", "rule_id", "shares", "after", "stale"),
    [
        pytest.param("115", "S1", 300, ("closed", 300, 0), ["S1"], id="stop-sell"),
        # In profit and not frozen, 12-31 also bought batch 2: that line is stuck too.
        pytest.param("80", "P1", 100, ("open", 300, 200), ["P1", "R1"], id="take-profit-sell"),
    ],
)
def test_current_behaviour_sell_is_issued_again_after_new_years_day(
    tmp_path: Path,
    cost: str,
    rule_id: str,
    shares: int,
    after: tuple[str, int, int],
    stale: list[str],
) -> None:
    """Monday 01-04 issues the sell again (01-05); it fills, the old one stays."""
    desk = open_book(tmp_path / "a.db", _new_year(date(2027, 1, 5)), symbol=SYMBOL, cost=cost)
    desk.service.evaluate_today(today=NEW_YEARS_EVE)

    again = desk.service.evaluate_today(today=MONDAY)
    assert [(x.rule_id, x.shares) for x in sells(again)] == [(rule_id, shares)]
    result = desk.service.settle_pending(today=date(2027, 1, 5))

    assert result.executed == 1
    assert [x.directive.rule_id for x in result.unsettled] == stale
    assert {x.directive.execution_date for x in result.unsettled} == {NEW_YEARS_DAY}
    assert _book(desk)[0] == after


def test_current_behaviour_p2_sell_dated_new_years_day_stays_unsettled(
    tmp_path: Path,
) -> None:
    """Cost 70, P1 done: 100 >= 94.50, P2 sells 100 on 12-31, dated 01-01.

    Batch 2 is bought by the same evaluation; both lines stay unsettled. P2 is
    issued again on 01-04 and fills on 01-05.
    """
    desk = open_book(
        tmp_path / "a.db", _new_year(date(2027, 1, 5)), symbol=SYMBOL, cost="70", p1_done=True
    )
    issued = desk.service.evaluate_today(today=NEW_YEARS_EVE)
    assert _lines(issued) == [("sell", "P2", 1, 100), ("buy", "R1", 2, 666)]

    again = desk.service.evaluate_today(today=MONDAY)
    assert [(x.rule_id, x.shares) for x in sells(again)] == [("P2", 100)]
    result = desk.service.settle_pending(today=date(2027, 1, 5))

    assert result.executed == 1
    assert [x.directive.rule_id for x in result.unsettled] == ["P2", "R1"]
    assert {x.directive.execution_date for x in result.unsettled} == {NEW_YEARS_DAY}
    assert _book(desk)[0] == ("open", 300, 200)


# --- 5. a sold-out batch bought before a split (RC-2530) --------------------------------


def _third_after_sold_out(db_path: Path, first_shares: int) -> list[tuple[str, str, object, int]]:
    """Batch 1 closed with ``first_shares``; batch 2 bought through the service.

    Batch 1 is written straight into the book as closed (the sale itself is not
    run). Batch 2 is decided on 06-19 at 47.10 (1,415 shares) and filled 06-20.
    Returns the lines of Tuesday 06-24 (close 47.49).
    """
    bars = real_bars("0050", date(2025, 5, 1), date(2025, 6, 24))
    desk = open_book(db_path, bars, symbol="0050", cost="180", shares=first_shares)
    first = desk.store.get_batch("0050", 1)
    assert first is not None
    desk.store.save_batch(first.model_copy(update={"status": "closed", "remaining_shares": 0}))
    assert _lines(desk.service.evaluate_today(today=date(2025, 6, 19))) == [("buy", "R1", 2, 1415)]
    desk.service.settle_pending(today=date(2025, 6, 20))
    assert [b.remaining_shares for b in desk.store.list_batches()] == [0, 1415, 0]
    return _lines(desk.service.evaluate_today(today=date(2025, 6, 24)))


def test_current_behaviour_third_batch_still_subtracts_a_sold_out_pre_split_batch(
    tmp_path: Path,
) -> None:
    """Real 0050 bars. Batch 1 (370 = 66,666.67 // 180) was sold out before the split.

    The book's remaining shares are all post-split, yet batch 3 still subtracts
    batch 1's pre-split count: 200,000 // 47.49 = 4,211; - (370 + 1,415) = 2,426.
    """
    assert _third_after_sold_out(tmp_path / "a.db", 370) == [("buy", "R1", 3, 2426)]


def test_control_third_batch_with_the_sold_out_count_times_four(tmp_path: Path) -> None:
    """4,211 - (1,480 + 1,415) = 1,316. The ratio 4 is inferred from the prices."""
    assert _third_after_sold_out(tmp_path / "a.db", 1480) == [("buy", "R1", 3, 1316)]


# --- 6. S1 and a buy of one symbol without any second holding ---------------------------


def test_current_behaviour_s1_on_one_of_two_batches_also_buys_the_third(tmp_path: Path) -> None:
    """Batch 1 at 100, batch 2 at 92 (666 each), close 89 on a Thursday.

    The book is written directly, not reached through earlier evaluations.
    S1 on batch 1 only (89 < 90.00, batch 2's line is 82.80); average cost
    96.00, no S2 (81.60). Portfolio (118,548 - 127,872) / 127,872 = -7.29 %,
    not frozen. Batch 3 = 200,000 // 89 - 1,332 = 915. Next day (open 89) both
    are judged filled.
    """
    bars = _bars([100.0] * 30 + [95.0, 89.0, 89.0], end=FRIDAY)
    desk = open_book(tmp_path / "a.db", bars, symbol=SYMBOL, cost="100", shares=666)
    hold(desk.store, SYMBOL, 2, shares=666, cost="92")

    evaluation = desk.service.evaluate_today(today=THURSDAY)

    assert evaluation.mode == "normal"
    assert _lines(evaluation) == [("sell", "S1", 1, 666), ("buy", "R1", 3, 915)]

    result = desk.service.settle_pending(today=FRIDAY)

    assert (result.executed, result.missed) == (2, 0)
    assert _book(desk) == [("closed", 666, 0), ("open", 666, 666), ("open", 915, 915)]
    assert desk.store.symbol_states(FRIDAY)[SYMBOL].paused


# --- 7. the last batch when the price moved since the first two (TA D93 3.2) ------------


def _last_batch_at(db_path: Path, price: float, third: int, invested: str) -> None:
    """Nothing skipped: batches 1 and 2 hold 666 bought at 100; quota 200,000.

    The move to ``price`` is five or more sessions old, so R2 does not defer.
    """
    bars = _bars([100.0] * 25 + [price] * 7, end=FRIDAY)
    desk = open_book(db_path, bars, symbol=SYMBOL, cost="100", shares=666)
    hold(desk.store, SYMBOL, 2, shares=666, cost="100")

    evaluation = desk.service.evaluate_today(today=THURSDAY)

    assert sells(evaluation) == []
    assert _lines(evaluation) == [("buy", "R1", 3, third)]

    result = desk.service.settle_pending(today=FRIDAY)

    assert (result.executed, result.missed) == (1, 0)
    held = desk.store.list_batches()
    assert [b.shares for b in held] == [666, 666, third]
    assert sum(b.shares * (b.cost or Decimal("0")) for b in held) == Decimal(invested)


def test_current_behaviour_last_batch_at_a_lower_price_goes_over_the_quota(
    tmp_path: Path,
) -> None:
    """200,000 // 93 = 2,150; - 1,332 = 818 > one batch 66,666.67 // 93 = 716.

    The share count held is subtracted, not the money spent:
    133,200 + 818 x 93 = 209,274, above the quota.
    """
    _last_batch_at(tmp_path / "a.db", 93.0, 818, "209274")


def test_control_last_batch_at_an_unchanged_price(tmp_path: Path) -> None:
    """2,000 - 1,332 = 668 (one batch 666 plus the remainder): 200,000."""
    _last_batch_at(tmp_path / "a.db", 100.0, 668, "200000")


def test_control_last_batch_at_a_higher_price(tmp_path: Path) -> None:
    """200,000 // 110 = 1,818; - 1,332 = 486 < one batch 606: 186,660."""
    _last_batch_at(tmp_path / "a.db", 110.0, 486, "186660")


# --- 8. the freeze after a full exit, with closed weekdays (TA D93 2.1) -----------------

EXIT_UNTIL = date(2026, 9, 10)  # 2026-08-13 plus 20 weekdays


def _exit_freeze_over(db_path: Path, closed: tuple[date, ...], sessions: int) -> None:
    """Full exit on Thursday 2026-08-13, flat 100, one batch of 666 held.

    ``sessions`` counts the seeded bars inside (08-13, 09-10] and only describes
    the scenario.
    """
    bars = _weekdays(date(2026, 6, 1), date(2026, 9, 15), closed=closed)
    desk = open_book(db_path, bars, symbol=SYMBOL, cost="100", shares=666)

    desk.service.emergency_exit(today=THURSDAY)
    result = desk.service.settle_pending(today=FRIDAY)

    assert result.executed == 1
    assert _book(desk)[0] == ("closed", 666, 0)
    assert desk.store.portfolio_state().emergency_until == EXIT_UNTIL
    assert sum(THURSDAY < bar.date <= EXIT_UNTIL for bar in bars) == sessions
    last = desk.service.evaluate_today(today=EXIT_UNTIL)
    assert (last.mode, buys(last)) == ("emergency_frozen", [])
    day_after = desk.service.evaluate_today(today=date(2026, 9, 11))
    assert (day_after.mode, buys(day_after)) == ("normal", [])  # Friday: no entries
    assert _lines(desk.service.evaluate_today(today=date(2026, 9, 15))) == [("buy", "R1", 2, 666)]


def test_current_behaviour_exit_freeze_end_counts_unknown_holidays_as_sessions(
    tmp_path: Path,
) -> None:
    """The resume date is 20 weekdays on = 09-10; with five closed weekdays only
    15 sessions lie inside. Still frozen on 09-10, normal on 09-11; batch 2
    (666) is bought on Tuesday 09-15.
    """
    closed = tuple(date(2026, 8, 24) + timedelta(days=n) for n in range(5))
    _exit_freeze_over(tmp_path / "a.db", closed, 15)


def test_control_exit_freeze_end_without_closed_weekdays(tmp_path: Path) -> None:
    """Same resume date 09-10, with all 20 sessions inside it."""
    _exit_freeze_over(tmp_path / "a.db", (), 20)
