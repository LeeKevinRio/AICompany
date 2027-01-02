"""The recently judged lines of ``/today`` (ADR-0051): pure functions, no I/O.

A settlement's outcome used to be visible only in the one response that ran it.
This module turns the judged rows :meth:`PlaybookStore.read_judged_directives`
reads back from the log into the standing block every ``/today`` carries.

It describes the book at the moment of reading and decides nothing: no share
count is derived, no line is re-judged, nothing is written back.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal, NamedTuple, get_args
from zoneinfo import ZoneInfo

from app.playbook import wording
from app.playbook.models import (
    BatchStatus,
    RecentSettlementKind,
    RecentSettlementRow,
    RecentSettlementsBlock,
)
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


def _row(line: JudgedLine) -> RecentSettlementRow:
    """``line`` as listed; its notes are the kind's, then no date, then no price (RC-2493)."""
    kind = classify(line)
    notes = [wording.RECENT_SETTLEMENT_KIND_NOTES[kind]]
    if line.settled_on is None:
        notes.append(wording.RECENT_SETTLEMENT_NO_DATE_NOTE)
    if line.open_price is None:
        notes.append(wording.RECENT_SETTLEMENT_NO_PRICE_NOTE)
    return RecentSettlementRow(
        directive_id=line.directive_id,
        symbol=line.symbol,
        batch_no=line.batch_no,
        action=line.action,
        rule_id=line.rule_id,
        shares=line.shares,
        execution_date=line.execution_date.isoformat(),
        status=line.status,
        open_price=None if line.open_price is None else str(line.open_price),
        settled_on=None if line.settled_on is None else line.settled_on.isoformat(),
        kind=kind,
        text=wording.recent_settlement_line(
            symbol=line.symbol,
            batch_no=line.batch_no,
            action=line.action,
            rule_id=line.rule_id,
            shares=line.shares,
            execution_date=line.execution_date,
            status=line.status,
            open_price=line.open_price,
            settled_on=line.settled_on,
        ),
        notes=notes,
    )


def build_recent_settlements(
    judged: Iterable[JudgedDirectiveRow], *, window: RecentWindow, rule_set_confirmed: bool
) -> RecentSettlementsBlock:
    """The block for ``judged``; raises on a row :func:`parse_judged` refuses (B14)."""
    dated: list[tuple[datetime, JudgedLine]] = []
    undated: list[JudgedLine] = []
    for raw in judged:
        line = parse_judged(raw)
        if line.settled_at is None:
            undated.append(line)
        elif line.settled_at.date() >= window.start:
            dated.append((line.settled_at, line))
    dated.sort(key=lambda item: (item[0], item[1].directive_id), reverse=True)
    undated.sort(key=lambda line: line.directive_id, reverse=True)
    return _block(
        "listed" if dated or undated else "empty",
        rows=[_row(line) for _, line in dated],
        undated_rows=[_row(line) for line in undated],
        window=window,
        rule_set_confirmed=rule_set_confirmed,
    )


def unavailable_recent_settlements(
    *, window: RecentWindow, rule_set_confirmed: bool
) -> RecentSettlementsBlock:
    """The block when the log could not be read: it says so, never that there is nothing."""
    return _block(
        "unavailable",
        rows=[],
        undated_rows=[],
        window=window,
        rule_set_confirmed=rule_set_confirmed,
    )


def _block(
    state: Literal["listed", "empty", "unavailable"],
    *,
    rows: Sequence[RecentSettlementRow],
    undated_rows: Sequence[RecentSettlementRow],
    window: RecentWindow,
    rule_set_confirmed: bool,
) -> RecentSettlementsBlock:
    """The block with its notes in the order of RC-2493."""
    start, end = window.start.isoformat(), window.end.isoformat()
    notes: list[str] = []
    if state == "unavailable":
        notes.append(wording.RECENT_SETTLEMENTS_UNAVAILABLE_NOTE)
    if not rule_set_confirmed:
        notes.append(wording.RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE)
    if state != "unavailable":
        notes.append(
            wording.RECENT_SETTLEMENTS_PERIOD_NOTE.format(window_start=start, window_end=end)
        )
    if state == "empty":
        notes.append(wording.RECENT_SETTLEMENTS_EMPTY_NOTE)
    elif undated_rows and not rows:
        notes.append(wording.RECENT_SETTLEMENTS_ONLY_UNDATED_NOTE)
    notes.extend(wording.RECENT_SETTLEMENTS_STANDING_NOTES)
    if any(row.kind == "buy_recorded" for row in (*rows, *undated_rows)):
        notes.append(wording.RECENT_SETTLEMENTS_RECORDED_BUY_NOTE)
    return RecentSettlementsBlock(
        state=state,
        rule_set_confirmed=rule_set_confirmed,
        window_start=start,
        window_end=end,
        window_degraded=window.degraded,
        heading=wording.RECENT_SETTLEMENTS_HEADING,
        notes=notes,
        rows=list(rows),
        undated_note=wording.RECENT_SETTLEMENTS_UNDATED_NOTE if undated_rows else None,
        undated_rows=list(undated_rows),
    )
