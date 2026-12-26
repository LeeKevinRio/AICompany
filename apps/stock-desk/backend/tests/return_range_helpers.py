"""Builders for the return range ledger tests: official closes, a fake loader, a set clock."""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from app.data.interface import DataStatus, Market, PriceBar
from app.return_range.job import record_return_ranges
from app.return_range.store import TAIPEI, ReturnRangeStore, RunResult

CLOSES = Path(__file__).parent / "fixtures" / "return_range" / "taiex_close_20170703_20261215.csv"
#: The last official close in the fixture, a Tuesday.
LAST = date(2026, 12, 15)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=TAIPEI)


def bar(
    day: date,
    close: str = "36000.00",
    *,
    source: str = "yfinance",
    as_of: datetime | None = None,
) -> PriceBar:
    """A daily bar, final unless ``as_of`` says otherwise."""
    price = Decimal(close)
    return PriceBar(
        symbol="^TWII",
        market="TW",
        date=day,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=0,
        currency="TWD",
        as_of=as_of if as_of is not None else at(day, 16),
        source=source,
    )


@lru_cache(maxsize=1)
def official_bars() -> tuple[PriceBar, ...]:
    with CLOSES.open(encoding="utf-8", newline="") as handle:
        return tuple(
            bar(date.fromisoformat(row["date"]), row["close"]) for row in csv.DictReader(handle)
        )


def weekdays_after(day: date, count: int) -> list[date]:
    days: list[date] = []
    while len(days) < count:
        day += timedelta(days=1)
        if day.weekday() < 5:
            days.append(day)
    return days


@dataclass(frozen=True)
class Loaded:
    """What the loader returned; by default a source that has just answered."""

    bars: Sequence[PriceBar]
    status: DataStatus = DataStatus.BACKUP
    is_within_ttl: bool | None = None
    reason: str | None = None


@dataclass
class World:
    """One ledger on one file, with everything outside it under the test's control."""

    db_path: Path
    now: datetime = field(default_factory=lambda: at(LAST, 17, 10))
    bars: list[PriceBar] = field(default_factory=lambda: list(official_bars()))
    #: Days another TW series traded, beyond the index bars themselves.
    sessions: set[date] = field(default_factory=set)
    calls: list[tuple[str, Market, date, date]] = field(default_factory=list)
    #: The state of the load; its own ``bars`` are ignored.
    load_state: Loaded = field(default_factory=lambda: Loaded(()))

    @property
    def store(self) -> ReturnRangeStore:
        return ReturnRangeStore(self.db_path, clock=lambda: self.now)

    def load(self, resolver: str, /, *, market: Market, start: date, end: date) -> Loaded:
        self.calls.append((resolver, market, start, end))
        return replace(self.load_state, bars=[b for b in self.bars if start <= b.date <= end])

    def has_session(self, day: date) -> bool:
        # Like the bar cache: an index bar, final or not, is evidence too.
        return day in self.sessions or any(b.date == day for b in self.bars)

    def run(self, now: datetime | None = None) -> RunResult:
        if now is not None:
            self.now = now
        return record_return_ranges(
            self.store, load_index=self.load, resolver="resolver", has_session=self.has_session
        )

    def extend(self, *closes: str) -> list[date]:
        """Add one final bar per close on the following weekdays."""
        days = weekdays_after(self.bars[-1].date, len(closes))
        self.bars += [bar(day, close) for day, close in zip(days, closes, strict=True)]
        return days

    def rows(self, sql: str, *values: object) -> list[tuple[object, ...]]:
        with closing(sqlite3.connect(self.db_path)) as conn:
            return conn.execute(sql, values).fetchall()

    def count(self, table: str) -> int:
        ((number,),) = self.rows(f"SELECT COUNT(*) FROM {table}")
        return int(str(number))


def utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")
