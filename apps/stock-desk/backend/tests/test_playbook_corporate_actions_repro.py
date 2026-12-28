"""Characterization: what the playbook does today around corporate actions (RC-2489/2490).

**These assertions describe existing behaviour that is still to be dealt with.
They are NOT the expected behaviour.** ``app/playbook/`` reads unadjusted daily
bars and has no handling of cash dividends, stock dividends, splits or capital
reductions. Once a handling is decided, the behaviour assertions of the
``test_current_behaviour_*`` cases may have to change (not under every handling,
and not the control assertions embedded in some of them).

``test_control_*`` cases run the same book on an arithmetic counterfactual price
path (the dividend added back, or prices times an inferred ratio). They do not
say at what prices the market would have traded without the event.

Data: prices and dividend amounts marked "real" come from TWSE responses already
in the repo (see :mod:`tests.playbook_corporate_actions_helpers`); holdings
(cost, shares) are always synthetic. Every case runs through the real service
(``evaluate_today`` / ``settle_pending``) on a ``tmp_path`` database.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app.data.interface import PriceBar
from app.playbook.models import PlaybookEvaluation
from tests.api_helpers import recent_bars
from tests.playbook_corporate_actions_helpers import (
    add_back,
    buys,
    multiplied,
    official_dividend,
    open_book,
    real_bars,
    sells,
)
from tests.same_day_helpers import START_CASH, Desk

# Real cases. "dividend" is previous_close - reference_price of the official table.
TSMC_2018_EX = date(2018, 6, 25)  # 227.50 -> 219.50, dividend 8.00
TSMC_2019_EX = date(2019, 6, 24)  # 248.50 -> 240.50, dividend 8.00
ETF_2019_EX = date(2019, 1, 22)  # 76.50 -> 74.20, dividend 2.30
ETF_2022_EX = date(2022, 1, 21)  # 149.10 -> 145.90, dividend 3.20
ETF_2022_T = date(2022, 1, 20)  # Thursday, a schedule day
# 0050 split: halted after 2025-06-10 (close 188.65), resumed 2025-06-18 (close 47.57).
SPLIT_RESUME = date(2025, 6, 18)
# Last day of the synthetic series.
FRIDAY = date(2026, 8, 14)


def _tsmc_2018(last: date = TSMC_2018_EX) -> list[PriceBar]:
    return real_bars("2330", date(2018, 5, 1), last)


def _tsmc_2018_without_dividend() -> list[PriceBar]:
    amount = official_dividend("2330", TSMC_2018_EX)
    return add_back(_tsmc_2018(), since=TSMC_2018_EX, amount=amount)


def _etf_2022(last: date) -> list[PriceBar]:
    return real_bars("0050", date(2021, 12, 1), last)


def _etf_2022_without_dividend() -> list[PriceBar]:
    amount = official_dividend("0050", ETF_2022_EX)
    return add_back(_etf_2022(ETF_2022_EX), since=ETF_2022_EX, amount=amount)


def _split(last: date = SPLIT_RESUME) -> list[PriceBar]:
    return real_bars("0050", date(2025, 5, 1), last)


def _close_seen(evaluation: PlaybookEvaluation) -> Decimal | None:
    """The close the evaluation had for batch 1 (shows the bars were loaded)."""
    (row,) = [item for item in evaluation.snapshot if item.batch_no == 1]
    return row.close


def _add_other(desk: Desk) -> Desk:
    """A second symbol, 2330, at a synthetic flat 100 on the sessions of the first."""
    template = recent_bars([100.0], symbol="2330")[0]
    (first,) = desk.prices.bars.values()
    desk.prices.seed("2330", [template.model_copy(update={"date": b.date}) for b in first])
    desk.store.ensure_batches(["2330"], batches_per_target=3)
    return desk


def _other_buys(evaluation: PlaybookEvaluation) -> list[int]:
    return [line.shares for line in buys(evaluation) if line.symbol == "2330"]


def _flat_then(symbol: str, history: list[float], *, end: date) -> list[PriceBar]:
    """Synthetic consecutive daily bars ending ``end``."""
    return recent_bars(history, symbol=symbol, end=end)


# --- 1. cash dividend while holding: S1 / S2 / S3 ---------------------------------------


def test_current_behaviour_s1_fires_on_the_ex_dividend_step(tmp_path: Path) -> None:
    """Real prices, synthetic cost 245, 300 shares.

    S1 threshold 245 x 0.90 = 220.50.
    2018-06-22 (before): close 227.50 >= 220.50, no S1.
    2018-06-25 (ex):     close 218.00 <  220.50, S1. 218.00 + 8.00 = 226.00.
    """
    before = open_book(tmp_path / "a.db", _tsmc_2018(), symbol="2330", cost="245")
    earlier = before.service.evaluate_today(today=date(2018, 6, 22))
    assert sells(earlier) == []
    assert _close_seen(earlier) == Decimal("227.50")

    desk = open_book(tmp_path / "b.db", _tsmc_2018(), symbol="2330", cost="245")
    (line,) = sells(desk.service.evaluate_today(today=TSMC_2018_EX))

    assert (line.rule_id, line.batch_no, line.shares) == ("S1", 1, 300)
    assert (line.reference_price, line.limit_low, line.limit_high) == (
        Decimal("218.00"),
        None,
        None,
    )
    assert desk.store.symbol_states(TSMC_2018_EX)["2330"].paused


def test_control_no_s1_on_the_path_without_the_dividend(tmp_path: Path) -> None:
    """Synthetic path: close 218.00 + 8.00 = 226.00 >= 220.50."""
    desk = open_book(tmp_path / "a.db", _tsmc_2018_without_dividend(), symbol="2330", cost="245")

    evaluation = desk.service.evaluate_today(today=TSMC_2018_EX)

    assert sells(evaluation) == []
    assert _close_seen(evaluation) == Decimal("226.00")


def test_current_behaviour_s2_fires_and_blacklists_on_the_ex_dividend_step(
    tmp_path: Path,
) -> None:
    """Real prices, synthetic cost 260: S2 threshold 260 x 0.85 = 221.00.

    close 218.00 < 221.00 (227.50 the session before was not). S1 (234.00) had
    already been met on earlier sessions; a cash dividend of about 3.5 % cannot
    alone carry a price from above the S1 line to below the S2 line.
    """
    desk = open_book(tmp_path / "a.db", _tsmc_2018(), symbol="2330", cost="260")

    (line,) = sells(desk.service.evaluate_today(today=TSMC_2018_EX))

    assert (line.rule_id, line.batch_no, line.shares, line.limit_low) == ("S2", None, 300, None)
    assert desk.store.symbol_states(TSMC_2018_EX)["2330"].blacklisted


def test_control_no_s2_on_the_path_without_the_dividend(tmp_path: Path) -> None:
    """Synthetic path: 226.00 >= 221.00. S1 (234.00) still applies, S2 does not."""
    desk = open_book(tmp_path / "a.db", _tsmc_2018_without_dividend(), symbol="2330", cost="260")

    (line,) = sells(desk.service.evaluate_today(today=TSMC_2018_EX))

    assert line.rule_id == "S1"
    assert not desk.store.symbol_states(TSMC_2018_EX)["2330"].blacklisted


def test_current_behaviour_s3_freeze_counts_the_dividend_step_as_a_loss(tmp_path: Path) -> None:
    """Cost 245: (218.00 - 245) / 245 = -11.02 % < -8 %, portfolio frozen.

    Control (synthetic): (226.00 - 245) / 245 = -7.76 %, not frozen.
    """
    desk = open_book(tmp_path / "a.db", _tsmc_2018(), symbol="2330", cost="245")
    control = open_book(tmp_path / "b.db", _tsmc_2018_without_dividend(), symbol="2330", cost="245")

    assert desk.service.evaluate_today(today=TSMC_2018_EX).mode == "frozen"
    assert desk.store.portfolio_state().freeze_until is not None
    assert control.service.evaluate_today(today=TSMC_2018_EX).mode == "normal"
    assert control.store.portfolio_state().freeze_until is None


def test_current_behaviour_s3_from_a_split_stops_the_other_symbols_buy(tmp_path: Path) -> None:
    """Real 0050 bars to Thursday 2025-06-19, synthetic cost 180; 2330 is synthetic.

    0050 puts the portfolio at (47.10 - 180) / 180 = -73.83 %: frozen, and the R1
    of 2330 (66,666.67 // 100 = 666 shares) is not issued. Control: 0050 prices
    x 4 (inferred ratio), the same 2330 line is there.
    """
    day = date(2025, 6, 19)
    bars = _split(day)
    scaled = multiplied(bars, since=SPLIT_RESUME, factor=Decimal("4"))
    desk = _add_other(open_book(tmp_path / "a.db", bars, symbol="0050", cost="180"))
    control = _add_other(open_book(tmp_path / "b.db", scaled, symbol="0050", cost="180"))

    frozen = desk.service.evaluate_today(today=day)
    normal = control.service.evaluate_today(today=day)

    assert (frozen.mode, _other_buys(frozen)) == ("frozen", [])
    other = desk.store.symbol_states(day).get("2330")
    assert other is None or not (other.blacklisted or other.paused)
    assert (normal.mode, _other_buys(normal)) == ("normal", [666])


def test_current_behaviour_s3_from_a_price_step_stops_the_other_symbols_buy(
    tmp_path: Path,
) -> None:
    """All synthetic: 100 -> 91.50 on Thursday 2026-08-13, cost 100, no stop (S1 90).

    -8.5 % < -8 %: frozen, no 2330 buy. Control: the 8.50 added back, 666 shares.
    """
    day = date(2026, 8, 13)
    bars = _flat_then("0050", [100.0] * 30 + [91.5], end=day)
    level = add_back(bars, since=day, amount=Decimal("8.5"))
    desk = _add_other(open_book(tmp_path / "a.db", bars, symbol="0050", cost="100"))
    control = _add_other(open_book(tmp_path / "b.db", level, symbol="0050", cost="100"))

    frozen = desk.service.evaluate_today(today=day)

    assert (frozen.mode, sells(frozen), _other_buys(frozen)) == ("frozen", [], [])
    assert _other_buys(control.service.evaluate_today(today=day)) == [666]


# --- 2. split ---------------------------------------------------------------------------


def test_current_behaviour_split_triggers_s2_blacklist_and_freeze(tmp_path: Path) -> None:
    """Real 0050 bars, synthetic cost 180 (pre-split terms), 300 shares.

    188.65 -> 47.57 (ratio 3.97; a 1-for-4 split is inferred from the prices and
    the TWSE "**" note, the ratio itself has no official record in the repo).
    S2 threshold 180 x 0.85 = 153.00 > 47.57: whole symbol sold, blacklisted for
    60 trading days: 12 weekday-only weeks after 2025-06-18 = 2025-09-10
    (holidays beyond the loaded bars are not known to the calendar).
    Unrealised (47.57 - 180) / 180 = -73.57 % < -8 %: S3 freezes the portfolio.
    """
    desk = open_book(tmp_path / "a.db", _split(), symbol="0050", cost="180")

    evaluation = desk.service.evaluate_today(today=SPLIT_RESUME)

    (line,) = sells(evaluation)
    assert (line.rule_id, line.batch_no, line.shares) == ("S2", None, 300)
    assert (line.reference_price, line.limit_low) == (Decimal("47.57"), None)
    state = desk.store.symbol_states(SPLIT_RESUME)["0050"]
    assert (state.blacklisted, state.blacklist_until) == (True, date(2025, 9, 10))
    assert evaluation.mode == "frozen"
    assert desk.store.portfolio_state().freeze_until is not None


def test_control_split_path_times_four_has_no_stop(tmp_path: Path) -> None:
    """Synthetic path: 47.57 x 4 (inferred ratio) = 190.28 >= 180 x 0.90."""
    bars = multiplied(_split(), since=SPLIT_RESUME, factor=Decimal("4"))
    desk = open_book(tmp_path / "a.db", bars, symbol="0050", cost="180")

    evaluation = desk.service.evaluate_today(today=SPLIT_RESUME)

    assert sells(evaluation) == []
    assert _close_seen(evaluation) == Decimal("190.28")
    assert evaluation.mode == "normal"


def test_current_behaviour_trailing_exit_fires_on_the_split_step(tmp_path: Path) -> None:
    """Synthetic cost 50, P1 / P2 done, trailing on, peak 188.65.

    S1 45.00 and S2 42.50 are below 47.57, so no stop. 47.57 is below the 25MA
    (still made of pre-split closes) and below 188.65 x 0.88 = 166.01: the P2
    trailing exit sells the rest. peak_close keeps the pre-split figure.
    """
    desk = open_book(
        tmp_path / "a.db",
        _split(),
        symbol="0050",
        cost="50",
        p1_done=True,
        p2_done=True,
        trailing_active=True,
        peak_close=Decimal("188.65"),
    )

    (line,) = sells(desk.service.evaluate_today(today=SPLIT_RESUME))

    assert (line.rule_id, line.shares) == ("P2", 300)
    # The measured trigger, not the P2 rule text (which names both triggers).
    assert "移動停利觸發：收盤 47.57 跌破 25MA 174.62" in line.rule_summary
    batch = desk.store.get_batch("0050", 1)
    assert batch is not None and batch.peak_close == Decimal("188.65")


# --- 3. take profit and trailing --------------------------------------------------------


def test_current_behaviour_p1_does_not_fire_on_the_ex_dividend_day(tmp_path: Path) -> None:
    """Real prices, synthetic cost 207.50: P1 threshold 207.50 x 1.20 = 249.00.

    close 241.00 < 249.00, no P1. 241.00 + 8.00 = 249.00 would meet it.
    """
    bars = real_bars("2330", date(2019, 5, 1), TSMC_2019_EX)
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="207.5")

    evaluation = desk.service.evaluate_today(today=TSMC_2019_EX)

    assert sells(evaluation) == []
    assert _close_seen(evaluation) == Decimal("241.00")


def test_control_p1_fires_on_the_path_without_the_dividend(tmp_path: Path) -> None:
    """Synthetic path: close 249.00 >= 249.00, sell 300 // 3 = 100."""
    bars = add_back(
        real_bars("2330", date(2019, 5, 1), TSMC_2019_EX),
        since=TSMC_2019_EX,
        amount=official_dividend("2330", TSMC_2019_EX),
    )
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="207.5")

    (line,) = sells(desk.service.evaluate_today(today=TSMC_2019_EX))

    assert (line.rule_id, line.shares) == ("P1", 100)


def test_current_behaviour_trailing_25ma_exit_fires_on_the_ex_dividend_day(
    tmp_path: Path,
) -> None:
    """Real 0050 2019-01-22, synthetic cost 60, P1 / P2 done, trailing on.

    close 74.05 < 25MA about 74.78: P2 trailing exit of the rest. With the 2.30
    added back the close is 76.35, above the 25MA of about 74.88.
    """
    bars = real_bars("0050", date(2018, 12, 1), ETF_2019_EX)
    flags = {"p1_done": True, "p2_done": True, "trailing_active": True}
    desk = open_book(tmp_path / "a.db", bars, symbol="0050", cost="60", **flags)
    control = open_book(
        tmp_path / "b.db",
        add_back(bars, since=ETF_2019_EX, amount=official_dividend("0050", ETF_2019_EX)),
        symbol="0050",
        cost="60",
        **flags,
    )

    (line,) = sells(desk.service.evaluate_today(today=ETF_2019_EX))

    assert (line.rule_id, line.shares) == ("P2", 300)
    assert "移動停利觸發：收盤 74.05 跌破 25MA 74.78" in line.rule_summary
    unchanged = control.service.evaluate_today(today=ETF_2019_EX)
    assert sells(unchanged) == []
    assert _close_seen(unchanged) == Decimal("76.35")


# --- 4. execution date is the ex-dividend date ------------------------------------------


def test_current_behaviour_buy_is_missed_when_executed_on_the_ex_date(tmp_path: Path) -> None:
    """Real 0050: R1 decided 2022-01-20 (close 149.10), executed 2022-01-21.

    Shares: 1,000,000 / 5 / 3 = 66,666.67; // 149.10 = 447.
    Band 149.10 x 0.98 = 146.118 .. 149.10 x 1.02 = 152.082.
    Open 143.90 (-3.49 % from 149.10) is below the band: MISSED, nothing booked.
    The official ex-dividend reference price that day was 145.90.
    """
    desk = open_book(tmp_path / "a.db", _etf_2022(ETF_2022_EX), symbol="0050")
    (line,) = buys(desk.service.evaluate_today(today=ETF_2022_T))
    assert (line.rule_id, line.shares, line.execution_date) == ("R1", 447, ETF_2022_EX)
    assert (line.limit_low, line.limit_high) == (Decimal("146.118"), Decimal("152.082"))

    result = desk.service.settle_pending(today=ETF_2022_EX)

    assert (result.executed, result.missed) == (0, 1)
    assert result.settled[0].open_price == Decimal("143.90")
    batch = desk.store.get_batch("0050", 1)
    assert batch is not None
    assert (batch.status, batch.shares, batch.missed_count) == ("planned", 0, 1)
    assert desk.store.portfolio_state().cash == START_CASH


def test_control_buy_fills_on_the_path_without_the_dividend(tmp_path: Path) -> None:
    """Synthetic path: open 143.90 + 3.20 = 147.10, inside the band."""
    desk = open_book(tmp_path / "a.db", _etf_2022_without_dividend(), symbol="0050")
    desk.service.evaluate_today(today=ETF_2022_T)

    result = desk.service.settle_pending(today=ETF_2022_EX)

    assert (result.executed, result.missed) == (1, 0)


def test_current_behaviour_p1_sell_is_missed_when_executed_on_the_ex_date(
    tmp_path: Path,
) -> None:
    """Synthetic cost 120: T close 149.10 >= 144.00, P1 sells 100 with a band.

    Band 146.118 .. 152.082; open 143.90 is below it: MISSED, shares and cash
    unchanged, P1 not marked done. Control (synthetic): open 147.10 fills.
    """
    desk = open_book(tmp_path / "a.db", _etf_2022(ETF_2022_EX), symbol="0050", cost="120")
    control = open_book(tmp_path / "b.db", _etf_2022_without_dividend(), symbol="0050", cost="120")
    for book in (desk, control):
        (line,) = sells(book.service.evaluate_today(today=ETF_2022_T))
        assert (line.rule_id, line.shares) == ("P1", 100)

    desk.service.settle_pending(today=ETF_2022_EX)
    control.service.settle_pending(today=ETF_2022_EX)

    missed, filled = desk.store.get_batch("0050", 1), control.store.get_batch("0050", 1)
    assert missed is not None and filled is not None
    assert (missed.remaining_shares, missed.p1_done, missed.missed_count) == (300, False, 1)
    assert (filled.remaining_shares, filled.p1_done) == (200, True)
    assert desk.store.portfolio_state().cash == START_CASH


def test_current_behaviour_p2_sell_is_missed_when_executed_on_the_ex_date(
    tmp_path: Path,
) -> None:
    """Real 0050 2022, synthetic cost 100 with P1 done: 149.10 >= 135.00, P2 sells 100.

    Open 143.90 is below 146.118: MISSED. Control (synthetic): 147.10 fills.
    """
    cash_book = _etf_2022(ETF_2022_EX)
    desk = open_book(tmp_path / "a.db", cash_book, symbol="0050", cost="100", p1_done=True)
    control = open_book(
        tmp_path / "b.db", _etf_2022_without_dividend(), symbol="0050", cost="100", p1_done=True
    )
    for book in (desk, control):
        (line,) = sells(book.service.evaluate_today(today=ETF_2022_T))
        assert (line.rule_id, line.shares) == ("P2", 100)

    desk.service.settle_pending(today=ETF_2022_EX)
    control.service.settle_pending(today=ETF_2022_EX)

    missed, filled = desk.store.get_batch("0050", 1), control.store.get_batch("0050", 1)
    assert missed is not None and filled is not None
    assert (missed.remaining_shares, missed.p2_done, missed.missed_count) == (300, False, 1)
    assert (filled.remaining_shares, filled.p2_done) == (200, True)


def test_current_behaviour_p3_sell_is_missed_when_executed_on_the_ex_date(
    tmp_path: Path,
) -> None:
    """All synthetic: T = Thursday close 120 after flat 100, cost 110, 300 shares.

    25MA 100.80, BIAS25 19.05 % > 15 %: P3 sells 100, band 117.60 .. 122.40.
    The next day opens 116 (taken as a dividend of 4): MISSED. Control: 120 fills.
    """
    thursday = date(2026, 8, 13)
    bars = _flat_then("2330", [100.0] * 30 + [120.0, 116.0], end=FRIDAY)
    level = add_back(bars, since=FRIDAY, amount=Decimal("4"))
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="110")
    control = open_book(tmp_path / "b.db", level, symbol="2330", cost="110")
    for book in (desk, control):
        (line,) = sells(book.service.evaluate_today(today=thursday))
        assert (line.rule_id, line.shares) == ("P3", 100)

    desk.service.settle_pending(today=FRIDAY)
    control.service.settle_pending(today=FRIDAY)

    missed, filled = desk.store.get_batch("2330", 1), control.store.get_batch("2330", 1)
    assert missed is not None and filled is not None
    assert (missed.remaining_shares, missed.p3_last_date) == (300, None)
    assert (filled.remaining_shares, filled.p3_last_date) == (200, thursday)


def test_current_behaviour_s1_sell_has_no_band_and_is_judged_filled_on_the_ex_date(
    tmp_path: Path,
) -> None:
    """Synthetic cost 170: T close 149.10 < 153.00, S1; open 143.90 fills.

    Cash rises by 143.90 x 300 = 43,170.
    """
    desk = open_book(tmp_path / "a.db", _etf_2022(ETF_2022_EX), symbol="0050", cost="170")
    (line,) = sells(desk.service.evaluate_today(today=ETF_2022_T))
    assert (line.rule_id, line.limit_low) == ("S1", None)

    desk.service.settle_pending(today=ETF_2022_EX)

    assert desk.store.portfolio_state().cash == START_CASH + Decimal("43170")


# --- 5. capital reduction (price steps up once) -- all synthetic ------------------------


def test_current_behaviour_capital_reduction_step_triggers_p3_without_a_gain(
    tmp_path: Path,
) -> None:
    """Synthetic: 30 closes of 100, then 125 (e.g. 10 shares become 8). Cost 100.

    25MA = (24 x 100 + 125) / 25 = 101; BIAS25 = (125 - 101) / 101 = 23.76 % >
    15 %: P3 sells 300 // 3 = 100 although the holding's value did not change.
    The close also meets P1 (125 >= 120); in this synthetic case P3 comes before
    P1. A smaller step with BIAS25 <= 15 % would not raise P3.
    """
    bars = _flat_then("2330", [100.0] * 30 + [125.0], end=FRIDAY)
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="100")

    (line,) = sells(desk.service.evaluate_today(today=FRIDAY))

    assert (line.rule_id, line.shares) == ("P3", 100)


def test_current_behaviour_capital_reduction_delays_s1(tmp_path: Path) -> None:
    """Synthetic: a reduction is assumed to have moved 100 -> 125 before the
    series starts; the price then falls from 125 to 110.

    Book cost stays 100: threshold 90, close 110, no S1. In post-reduction
    terms the cost is 125, threshold 112.50 (S2 line 106.25), which the second
    book (control) shows: S1.
    """
    bars = _flat_then("2330", [125.0] * 30 + [110.0], end=FRIDAY)
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="100")
    control = open_book(tmp_path / "b.db", bars, symbol="2330", cost="125")

    evaluation = desk.service.evaluate_today(today=FRIDAY)
    assert sells(evaluation) == []
    assert _close_seen(evaluation) == Decimal("110")
    assert [line.rule_id for line in sells(control.service.evaluate_today(today=FRIDAY))] == ["S1"]


def test_current_behaviour_capital_reduction_sell_orders_more_than_is_held(
    tmp_path: Path,
) -> None:
    """All synthetic: 10 shares became 8 before the series; the price then falls to 85.

    The book keeps 300 shares at 100 (a holder has 240). S1 (85 < 90; 85 is not
    below the S2 line 85) orders 300, and settlement books 300 x 85 = 25,500.
    """
    bars = _flat_then("2330", [125.0] * 30 + [85.0, 85.0], end=FRIDAY)
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="100")

    (line,) = sells(desk.service.evaluate_today(today=FRIDAY - timedelta(days=1)))
    desk.service.settle_pending(today=FRIDAY)

    assert (line.rule_id, line.shares) == ("S1", 300)
    assert desk.store.portfolio_state().cash == START_CASH + Decimal("25500")


# --- 6. share count in the book after stock dividend / split ----------------------------


def test_current_behaviour_stock_dividend_leaves_book_shares_and_cost(tmp_path: Path) -> None:
    """Synthetic: 1.25 new shares per 10, price 112.50 -> 100. Cost 112.50, 800.

    A holder would have 900 shares at an adjusted cost of 100. The book keeps
    800 at 112.50, so S1 (100 < 101.25; S2 line 95.63) fires, for 800 shares
    only; after settlement the batch is closed with no trace of the other 100.
    """
    bars = _flat_then("2330", [112.5] * 30 + [100.0, 100.0], end=FRIDAY)
    ex_date = FRIDAY - timedelta(days=1)
    desk = open_book(tmp_path / "a.db", bars, symbol="2330", cost="112.5", shares=800)

    evaluation = desk.service.evaluate_today(today=ex_date)

    (row,) = [item for item in evaluation.snapshot if item.batch_no == 1]
    assert (row.remaining_shares, row.cost) == (800, Decimal("112.5"))
    (line,) = sells(evaluation)
    assert (line.rule_id, line.shares) == ("S1", 800)

    desk.service.settle_pending(today=FRIDAY)

    batch = desk.store.get_batch("2330", 1)
    assert batch is not None
    assert (batch.status, batch.shares, batch.remaining_shares) == ("closed", 800, 0)


def test_current_behaviour_split_sells_and_books_the_pre_split_share_count(
    tmp_path: Path,
) -> None:
    """Real 0050 split, synthetic holding of 300 shares at 180.

    The book still says 300 (at the inferred ratio of 1-for-4: 1,200 held). The S2 line
    orders 300, settlement on 2025-06-19 (open 47.50) adds 300 x 47.50 = 14,250
    to cash and closes the batch.
    """
    desk = open_book(tmp_path / "a.db", _split(date(2025, 6, 19)), symbol="0050", cost="180")
    evaluation = desk.service.evaluate_today(today=SPLIT_RESUME)
    (row,) = [item for item in evaluation.snapshot if item.batch_no == 1]
    assert (row.remaining_shares, row.cost) == (300, Decimal("180"))

    desk.service.settle_pending(today=date(2025, 6, 19))

    batch = desk.store.get_batch("0050", 1)
    assert batch is not None
    assert (batch.status, batch.shares, batch.remaining_shares) == ("closed", 300, 0)
    assert desk.store.portfolio_state().cash == START_CASH + Decimal("14250")
