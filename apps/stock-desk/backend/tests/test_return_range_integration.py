"""The return range job on the real cache, index service and freshness rules.

Only the provider and the clock are replaced (ADR-0050 supplement 3).
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.data.cache import PriceBarCache
from app.data.interface import DataStatus, MarketDataProvider, PriceBar, ProviderResult
from app.return_range.job import HISTORY_START, record_return_ranges
from app.return_range.store import ReturnRangeStore, RunResult
from app.services.index import IndexSeriesService, IndexServiceResolver, load_market_benchmark
from tests.market_service_helpers import index_service
from tests.return_range_helpers import LAST, at, bar, official_bars, weekdays_after

D1, D2 = weekdays_after(LAST, 2)
POINTS = ((17, 10), (20, 10), (22, 20))


class _Source(MarketDataProvider):
    """The index source: every close it holds in the range, stamped when it is asked."""

    source_id = "yfinance"

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self.closes = {b.date: str(b.close) for b in official_bars()}
        self.failing = False
        self.asked: list[tuple[date, date]] = []

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        self.asked.append((start, end))
        now = self._clock()
        bars: list[PriceBar] = []
        if not self.failing:
            bars = [
                bar(day, close, as_of=now)
                for day, close in sorted(self.closes.items())
                if start <= day <= end
            ]
        return ProviderResult(
            bars=bars,
            status=DataStatus.FRESH if bars else DataStatus.UNAVAILABLE,
            as_of=now,
            source=self.source_id,
            staleness_minutes=0 if bars else None,
        )


@dataclass
class _Desk:
    """One machine: a database, a source, and the time."""

    db_path: Path
    now: datetime = field(default_factory=lambda: at(LAST, 17, 10))

    def __post_init__(self) -> None:
        self.source = _Source(lambda: self.now)
        self.cache = PriceBarCache(self.db_path)
        service = index_service(
            primary=self.source, cache=self.cache, clock=lambda: self.now, cache_first=True
        )
        self.resolver: IndexServiceResolver = {"TW": IndexSeriesService(service)}

    def run(self, now: datetime) -> RunResult:
        self.now = now
        return record_return_ranges(
            ReturnRangeStore(self.db_path, clock=lambda: self.now),
            load_index=load_market_benchmark,
            resolver=self.resolver,
            has_session=lambda day: self.cache.market_has_session("TW", day),
        )

    def open_a_page(self, now: datetime, *, start: date) -> None:
        """Another page reads the same index through the same service."""
        self.now = now
        load_market_benchmark(self.resolver, market="TW", start=start, end=now.date())


@pytest.fixture
def desk(tmp_path: Path) -> _Desk:
    return _Desk(tmp_path / "stock-desk.db")


def _said(result: RunResult) -> tuple[str, str | None, date | None, int]:
    return result.outcome, result.reason, result.candidate_as_of, result.records_written


def test_a_morning_fetch_does_not_cost_the_day(desk: _Desk) -> None:
    desk.source.closes[D1] = "36150.00"  # the price at ten
    assert _said(desk.run(at(D1, 10))) == ("ok", None, LAST, 3)
    desk.source.closes[D1] = "36200.00"
    assert _said(desk.run(at(D1, 17, 10))) == ("ok", None, D1, 3)
    candidate = desk.cache.get("^TWII", "TW", D1, D1, now=desk.now)
    assert candidate is not None and str(candidate.bars[0].close) == "36200.00"


def test_a_fetch_by_another_page_before_the_cutoff_costs_the_day(desk: _Desk) -> None:
    """The known limit of supplement 3 point 1: pinned, not wanted."""
    desk.run(at(LAST, 17, 10))
    desk.source.closes[D1] = "36200.00"
    # Another TW series already has today, so the service asks the index source too.
    desk.cache.put([bar(D1).model_copy(update={"symbol": "2330"})], source="twse")
    desk.open_a_page(at(D1, 14), start=date(2026, 1, 1))
    asked = len(desk.source.asked)
    assert asked == 2
    for point in POINTS:
        assert _said(desk.run(at(D1, *point))) == (
            "inputs_not_ready",
            "session_not_final",
            LAST,
            0,
        )
    assert len(desk.source.asked) == asked


@pytest.mark.parametrize("page_first", [False, True])
def test_a_first_start_before_the_cutoff_still_records_the_day(
    desk: _Desk, page_first: bool
) -> None:
    desk.source.closes[D1] = "36200.00"
    if page_first:  # a page asks for less history than the job needs
        desk.open_a_page(at(D1, 14), start=date(2026, 1, 1))
    asked = len(desk.source.asked)
    assert _said(desk.run(at(D1, 14))) == ("inputs_not_ready", "before_publish_cutoff", None, 0)
    assert len(desk.source.asked) == asked
    assert _said(desk.run(at(D1, 17, 10))) == ("ok", None, D1, 3)
    assert desk.source.asked[-1] == (HISTORY_START, D1)


def test_a_source_that_fails_all_evening_is_named(
    desk: _Desk, caplog: pytest.LogCaptureFixture
) -> None:
    desk.run(at(LAST, 17, 10))
    desk.source.failing = True
    asked = len(desk.source.asked)
    with caplog.at_level(logging.INFO, logger="app.return_range.job"):
        for point in POINTS:
            assert _said(desk.run(at(D1, *point))) == ("inputs_not_ready", "source_failed", LAST, 0)
        assert len(desk.source.asked) == asked + len(POINTS)
        # Inside the cooldown after the last failure: not asked again, still a failure.
        assert _said(desk.run(at(D1, 22, 40))) == ("inputs_not_ready", "source_failed", LAST, 0)
        assert len(desk.source.asked) == asked + len(POINTS)
    lines = [r.levelno for r in caplog.records if r.name == "app.return_range.job"]
    assert lines == [logging.WARNING] * 4


def test_a_closed_day_is_not_a_failed_source(desk: _Desk) -> None:
    desk.run(at(LAST, 17, 10))
    asked = len(desk.source.asked)
    now = at(D1, 17, 10)
    assert _said(desk.run(now)) == ("no_new_session", None, LAST, 0)
    # Inside the cooldown after an answer with nothing newer.
    assert _said(desk.run(now + timedelta(minutes=30))) == ("no_new_session", None, LAST, 0)
    assert len(desk.source.asked) == asked + 1


@pytest.mark.parametrize(
    ("source", "due", "missed"),
    [("demo_synthetic", ["2026-12-22"] * 3, 5), ("twse", [], 6)],
)
def test_only_a_live_series_is_evidence_of_a_saturday_session(
    desk: _Desk, source: str, due: list[str], missed: int
) -> None:
    desk.run(at(LAST, 17, 10))
    days = weekdays_after(LAST, 6)
    desk.source.closes.update(dict.fromkeys(days, "36200.00"))
    saturday = date(2026, 12, 19)
    stock = bar(saturday, source=source).model_copy(update={"symbol": "2330"})
    desk.cache.put([stock], source=source)

    result = desk.run(at(days[-1], 17, 10))
    assert _said(result) == ("ok", None, days[-1], 3)
    assert (result.outcomes_written, result.missed_sessions) == (len(due), missed)
    with closing(sqlite3.connect(desk.db_path)) as conn:
        rows = conn.execute("SELECT due_date FROM return_range_outcome").fetchall()
    assert [day for (day,) in rows] == due
