"""The recently judged lines of ``/today`` (ADR-0051): pure functions, no I/O.

A settlement's outcome used to be visible only in the one response that ran it.
This module turns the judged rows :meth:`PlaybookStore.read_judged_directives`
reads back from the log into the standing block every ``/today`` carries.

It describes the book at the moment of reading and decides nothing: no share
count is derived, no line is re-judged, nothing is written back.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal, NamedTuple, get_args
from zoneinfo import ZoneInfo

from app.playbook.models import BatchStatus, RecentSettlementKind
from app.playbook.store import S2_FILL_ENTRY, JudgedDirectiveRow, S2FillEntry

TAIPEI = ZoneInfo("Asia/Taipei")

#: ADR-0051 Decision 7: the window reaches back to the 20th day with a daily bar
#: before today, and never further than 60 calendar days.
RECENT_TRADING_DAYS = 20
RECENT_CALENDAR_DAYS = 60


class RecentWindow(NamedTuple):
    """The listed period, Asia/Taipei dates; ``end`` is today and filters nothing."""

    start: date
    end: date
    #: ``start`` came from the calendar-day floor.
    degraded: bool


class JudgedLine(NamedTuple):
    """One :class:`JudgedDirectiveRow`, parsed. Only the price and the moment may be absent."""

    directive_id: int
    symbol: str
    batch_no: int | None
    action: Literal["buy", "sell"]
    rule_id: str
    shares: int
    execution_date: date
    status: Literal["executed", "missed"]
    settled_at: datetime | None
    open_price: Decimal | None
    #: ``None``: no such batch.
    batch_status: BatchStatus | None
    executed_buys: int
    move_count: int
    shares_moved: int | None

    @property
    def settled_on(self) -> date | None:
        return None if self.settled_at is None else self.settled_at.date()


def recent_window(bar_days: Iterable[date], *, now: datetime) -> RecentWindow:
    """The period listed at ``now``, from the days that have a daily bar (Decision 7).

    Counted on observed bar days, never with ``TradingCalendar.shift``: outside its
    observed range that counts a closed weekday as a session and would shorten the
    period. A missing bar can only move the start earlier.
    """
    today = now.astimezone(TAIPEI).date()
    floor = today - timedelta(days=RECENT_CALENDAR_DAYS)
    past = sorted({day for day in bar_days if day < today}, reverse=True)
    if len(past) >= RECENT_TRADING_DAYS and past[RECENT_TRADING_DAYS - 1] >= floor:
        return RecentWindow(start=past[RECENT_TRADING_DAYS - 1], end=today, degraded=False)
    return RecentWindow(start=floor, end=today, degraded=True)


def _int(value: object, field: str) -> int:
    if not isinstance(value, int):
        raise ValueError(f"judged line: {field} is not an integer: {value!r}")
    return value


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"judged line: {field} is not a text: {value!r}")
    return value


def _settled_at(value: object) -> datetime | None:
    """The moment in Asia/Taipei, UTC assumed when unzoned; ``None`` when unreadable."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        return moment.astimezone(TAIPEI)
    except (ValueError, OverflowError):
        return None


def _open_price(value: object) -> Decimal | None:
    if not isinstance(value, str):
        return None
    try:
        price = Decimal(value)
    except InvalidOperation:
        return None
    return price if price.is_finite() else None


def _batch_status(value: object) -> BatchStatus | None:
    if value is None:
        return None
    for status in get_args(BatchStatus):
        if value == status:
            known: BatchStatus = status
            return known
    raise ValueError(f"judged line: unknown batch status {value!r}")


def parse_judged(row: JudgedDirectiveRow) -> JudgedLine:
    """``row`` with its types, or :class:`ValueError` (Decision 3 壞值).

    An unreadable ``settled_at`` or opening price costs this row that value only. Any
    other unreadable value raises, which makes the whole block ``unavailable``: a row
    may not be left out without saying so (B14).
    """
    if row.action not in ("buy", "sell"):
        raise ValueError(f"judged line: unknown action {row.action!r}")
    if row.status not in ("executed", "missed"):
        raise ValueError(f"judged line: not a judged status {row.status!r}")
    return JudgedLine(
        directive_id=_int(row.directive_id, "id"),
        symbol=_text(row.symbol, "symbol"),
        batch_no=None if row.batch_no is None else _int(row.batch_no, "batch_no"),
        action=row.action,
        rule_id=_text(row.rule_id, "rule_id"),
        shares=_int(row.shares, "shares"),
        execution_date=date.fromisoformat(_text(row.execution_date, "execution_date")),
        status=row.status,
        settled_at=_settled_at(row.settled_at),
        open_price=_open_price(row.settled_open_price),
        batch_status=_batch_status(row.batch_status),
        executed_buys=_int(row.executed_buys, "executed_buys"),
        move_count=_int(row.move_count, "move_count"),
        shares_moved=None if row.shares_moved is None else _int(row.shares_moved, "shares_moved"),
    )


def classify(line: JudgedLine) -> RecentSettlementKind:
    """Decision 8a: the first condition that holds, in the ADR's order.

    The order is part of the rule: a ``planned`` batch with two executed buys is
    ``buy_not_opened``, not ``buy_multiple_fills``. A per-batch sell carries no fact
    that says whether the book moved, so its kind never claims it did (B13).
    """
    if line.action == "buy":
        return _classify_buy(line)
    # is_s2_fill's own definition, on the raw columns.
    if (
        S2FillEntry(status=line.status, action=line.action, rule_id=line.rule_id) == S2_FILL_ENTRY
        and line.batch_no is None
    ):
        if line.move_count == 0:
            return "s2_no_move_record"
        return "s2_nothing_moved" if line.shares_moved == 0 else "s2_moved"
    if line.batch_status is not None:
        if line.rule_id == "S1" and line.status == "executed":
            return "stop_sell_executed"
        if line.rule_id in ("P1", "P2", "P3"):
            return "profit_sell_executed" if line.status == "executed" else "profit_sell_missed"
    return "unclassified"


def _classify_buy(line: JudgedLine) -> RecentSettlementKind:
    if line.rule_id != "R1":
        return "unclassified"
    if line.status == "missed":
        # No batch number reads back no batch status either.
        return "buy_missed_no_batch" if line.batch_status is None else "buy_missed"
    if line.batch_no is None:
        return "buy_no_batch_number"
    if line.batch_status is None:
        return "buy_batch_not_found"
    if line.batch_status in ("planned", "skipped"):
        return "buy_not_opened"
    return "buy_multiple_fills" if line.executed_buys >= 2 else "buy_recorded"
