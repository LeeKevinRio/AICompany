"""ADR-0051 Decision 7: the listed period, always on a fixed clock."""

from __future__ import annotations

import random
from datetime import UTC, date, datetime, timedelta

import pytest

from app.playbook.recent_settlements import (
    RECENT_CALENDAR_DAYS,
    RECENT_TRADING_DAYS,
    build_recent_settlements,
    recent_window,
)
from tests.recent_settlement_helpers import judged

NOW = datetime(2026, 12, 30, 4, 0, tzinfo=UTC)
TODAY = date(2026, 12, 30)
FLOOR = TODAY - timedelta(days=60)


def _weekdays(end: date, span: int = 120) -> list[date]:
    days = [end - timedelta(days=back) for back in range(span)]
    return [day for day in days if day.weekday() < 5]


def test_the_two_bounds() -> None:
    assert (RECENT_TRADING_DAYS, RECENT_CALENDAR_DAYS) == (20, 60)


def test_the_start_is_the_twentieth_bar_day_before_today() -> None:
    days = _weekdays(TODAY)  # today has a bar too, and is not counted
    window = recent_window(days, now=NOW)
    assert window == (days[20], TODAY, False)
    assert recent_window([*days, *days], now=NOW) == window  # one day, many series


def test_a_closed_weekday_after_the_last_bar_is_not_counted() -> None:
    """A long holiday up to today moves the start back, never forward."""
    last_bar = TODAY - timedelta(days=9)
    days = _weekdays(last_bar)
    assert recent_window(days, now=NOW).start == days[19] < _weekdays(TODAY)[20]


def test_too_few_bar_days_fall_back_to_sixty_days() -> None:
    assert recent_window([], now=NOW) == (FLOOR, TODAY, True)
    assert recent_window(_weekdays(TODAY)[1:20], now=NOW) == (FLOOR, TODAY, True)
    assert not recent_window(_weekdays(TODAY)[1:21], now=NOW).degraded


def test_sparse_bars_never_reach_past_sixty_days() -> None:
    weekly = [TODAY - timedelta(days=7 * back) for back in range(1, 30)]
    assert recent_window(weekly, now=NOW) == (FLOOR, TODAY, True)


def test_both_bounds_on_one_day_is_the_bar_days_decision() -> None:
    days = [TODAY - timedelta(days=back) for back in range(1, 20)] + [FLOOR]
    assert recent_window(days, now=NOW) == (FLOOR, TODAY, False)


def test_today_is_the_taipei_date() -> None:
    before = datetime(2026, 12, 29, 15, 59, tzinfo=UTC)
    after = datetime(2026, 12, 29, 16, 0, tzinfo=UTC)
    assert recent_window([], now=before).end == date(2026, 12, 29)
    assert recent_window([], now=after).end == TODAY


def test_missing_bars_never_shorten_the_period() -> None:
    rng = random.Random(51)
    full = _weekdays(TODAY)
    complete = recent_window(full, now=NOW).start
    for _ in range(300):
        kept = [day for day in full if rng.random() > rng.choice((0.05, 0.3, 0.8))]
        assert FLOOR <= recent_window(kept, now=NOW).start <= complete


def _listed(judged_on: date, *, bars: list[date], now: datetime = NOW) -> bool:
    row = judged(
        settled_at=f"{judged_on.isoformat()}T02:00:00+00:00",
        execution_date=judged_on.isoformat(),
    )
    block = build_recent_settlements(
        [row], window=recent_window(bars, now=now), rule_set_confirmed=True
    )
    return block.state == "listed"


def test_the_twentieth_trading_day_lists_and_the_twenty_first_does_not() -> None:
    """TB-4 (a): ``sessions[0]`` is the day of judgment."""
    sessions = sorted(_weekdays(TODAY))[-40:]
    for later, expected in ((20, True), (21, False)):
        today = sessions[later]
        now = datetime(today.year, today.month, today.day, 4, 0, tzinfo=UTC)
        assert _listed(sessions[0], bars=sessions[: later + 1], now=now) is expected


def test_a_long_holiday_does_not_drop_a_row_early() -> None:
    """TB-4 (b): nine closed days up to today; the 20th bar day is still listed."""
    bars = _weekdays(TODAY - timedelta(days=9))
    assert _listed(bars[19], bars=bars)


@pytest.mark.parametrize(
    "missing",
    [slice(0, 1), slice(5, 9), slice(1, 2)],
    ids=["latest_day", "several_in_the_middle", "one_in_the_middle"],
)
def test_each_kind_of_gap_keeps_the_start(missing: slice) -> None:
    """TB-4 (c); the failed index load is tested through ``/today``."""
    full = _weekdays(TODAY)[1:]
    kept = list(full)
    del kept[missing]
    assert recent_window(kept, now=NOW).start <= recent_window(full, now=NOW).start


def test_a_line_judged_long_after_its_date_is_listed() -> None:
    """TB-4 (g)."""
    row = judged(execution_date="2026-06-01", settled_at="2026-12-29T02:00:00+00:00")
    block = build_recent_settlements(
        [row], window=recent_window(_weekdays(TODAY), now=NOW), rule_set_confirmed=True
    )
    assert [item.execution_date for item in block.rows] == ["2026-06-01"]
