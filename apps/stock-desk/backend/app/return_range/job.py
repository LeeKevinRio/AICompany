"""One run of the return range ledger: settle what is due, then record one origin.

ADR-0050 D-4 to D-6. The origin is always the newest final daily bar. There is
no date, origin or clock parameter, so a missed day cannot be written later.
The index loader comes from the caller; this package does not reach
``app.services``. Log lines carry codes, dates and counts, never a range.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections.abc import Callable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Protocol

from app.data.freshness import TW_POLICY
from app.data.interface import DataStatus, Market, PriceBar
from app.data.session_calendar import is_final
from app.return_range.methods import HORIZON_SESSIONS, interval_score, intervals_at, log_returns
from app.return_range.schema import ensure_schema
from app.return_range.store import (
    METHODS_PER_SESSION,
    TAIPEI,
    InputFacts,
    MissSide,
    Outcome,
    ReturnRangeStore,
    RunOutcome,
    RunResult,
    StoredRecord,
    VoidReason,
)

MARKET: Final[Market] = "TW"
#: The research's first close; an earlier or later start is another method.
HISTORY_START: Final = date(2017, 7, 3)
#: D-6 point 1: the official series holds 2,306 sessions up to this date.
HISTORY_CHECK_END: Final = date(2026, 12, 15)
HISTORY_CHECK_SESSIONS: Final = 2306
HISTORY_CHECK_TOLERANCE: Final = 23
MAX_GAP_DAYS: Final = 20
MAX_ABS_LOGRET: Final = 0.11
DEMO_SOURCE: Final = "demo_synthetic"
#: The earliest a record that cannot be settled may be void, and how far the bars must reach.
VOID_AFTER: Final = timedelta(days=30)

logger = logging.getLogger(__name__)


class IndexBars(Protocol):
    @property
    def bars(self) -> Sequence[PriceBar]: ...
    @property
    def status(self) -> DataStatus: ...
    @property
    def is_within_ttl(self) -> bool | None: ...
    @property
    def reason(self) -> str | None: ...


class IndexLoader[R](Protocol):
    def __call__(self, resolver: R, /, *, market: Market, start: date, end: date) -> IndexBars: ...


@dataclass(frozen=True)
class _Series:
    """The final bars, and the dates whose bar exists but is not final."""

    final: Sequence[PriceBar]
    unfinished: AbstractSet[date]


def _source_failed(loaded: IndexBars) -> bool:
    """Whether the bars are an older cache served because the source gave no answer.

    A cache served because the source was just asked and had nothing newer has
    no reason. Only the presence of one matters; its wording is never read.
    """
    return (
        loaded.status is DataStatus.CACHED_STALE
        and not loaded.is_within_ttl
        and loaded.reason is not None
    )


def _digest(bars: Sequence[PriceBar]) -> str:
    text = "".join(f"{bar.date.isoformat()},{bar.close}\n" for bar in bars)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _history_diff(bars: Sequence[PriceBar]) -> int:
    held = sum(1 for bar in bars if HISTORY_START <= bar.date <= HISTORY_CHECK_END)
    return held - HISTORY_CHECK_SESSIONS


def _unusable_close(bar: PriceBar) -> bool:
    return not bar.close.is_finite() or bar.close <= 0


def _gap_too_long(before: PriceBar, after: PriceBar) -> bool:
    return not timedelta(0) < after.date - before.date <= timedelta(days=MAX_GAP_DAYS)


def _move_too_large(before: PriceBar, after: PriceBar) -> bool:
    return abs(math.log(float(after.close) / float(before.close))) > MAX_ABS_LOGRET


def quality_problem(bars: Sequence[PriceBar], final: Sequence[PriceBar]) -> str | None:
    """The first D-6 rule the input breaks, as a fixed code, or ``None``."""
    if any(bar.source == DEMO_SOURCE for bar in bars):
        return "demo_data"
    if any(_unusable_close(bar) for bar in final):
        return "nonpositive_close"
    for before, after in zip(final, final[1:], strict=False):
        if _gap_too_long(before, after):
            return "date_gap"
        if _move_too_large(before, after):
            return "large_return"
    if abs(_history_diff(final)) > HISTORY_CHECK_TOLERANCE:
        return "history_incomplete"
    return None


def _window_problem(
    series: _Series,
    window: Sequence[PriceBar],
    until: date,
    has_session: Callable[[date], bool],
) -> VoidReason | None:
    """Why the bars from the origin to ``until``, both included, cannot be trusted.

    A bad bar is named before a gap. Bars outside the window never matter here.
    A date with no final bar, weekend or not, is a gap only when ``has_session``
    says the market traded; an ordinary weekend is not (ADR-0050 supplement 4).
    """
    if any(_unusable_close(bar) for bar in window):
        return "bad_bar"
    pairs = list(zip(window, window[1:], strict=False))
    if any(_move_too_large(before, after) for before, after in pairs):
        return "bad_bar"
    origin = window[0].date
    held = {bar.date for bar in series.final}
    missing = [
        day
        for offset in range(1, (until - origin).days + 1)
        if (day := origin + timedelta(days=offset)) not in held
    ]
    if any(day in series.unfinished for day in missing):
        return "bad_bar"
    if any(_gap_too_long(*pair) for pair in pairs) or any(has_session(day) for day in missing):
        return "data_gap"
    return None


def settle(
    record: StoredRecord,
    series: _Series,
    *,
    has_session: Callable[[date], bool],
    today: date,
) -> Outcome | None:
    """The outcome of ``record``, or ``None`` while it is not due or not settleable yet.

    Void needs bars that cover the origin and reach day 30, not only the date: a
    machine that was off, or a source that failed today, must not void a record.
    """
    final = series.final
    deadline = record.as_of + VOID_AFTER
    expired = (
        bool(final)
        and today >= deadline
        and final[0].date <= record.as_of
        and final[-1].date >= deadline
    )
    p = next((i for i, bar in enumerate(final) if bar.date == record.as_of), None)
    if p is None:
        if not expired:
            return None
        # A bar that is there but not final is a bad bar, not a missing one.
        reason: VoidReason = "bad_bar" if record.as_of in series.unfinished else "origin_missing"
        return Outcome(record.record_id, _digest(()), void_reason=reason)

    due_index = p + record.horizon_sessions
    # One more final bar than the due one: the due close was fetched again after its day.
    ripe = due_index + 1 < len(final)
    until = final[min(due_index, len(final) - 1)].date
    if not ripe and not expired:
        return None
    window = [bar for bar in final[p:] if bar.date <= until]
    problem = _window_problem(series, window, until, has_session)
    if problem is not None or not ripe:
        if not expired:
            return None
        return Outcome(record.record_id, _digest(window), void_reason=problem or "data_gap")

    origin, due = final[p], final[due_index]
    realised = math.log(float(due.close) / float(origin.close))
    side: MissSide | None = None
    if realised < record.lower_logret:
        side = "below"
    elif realised > record.upper_logret:
        side = "above"
    return Outcome(
        record_id=record.record_id,
        input_sha256=_digest(final[p : due_index + 1]),
        due_date=due.date,
        origin_close=str(origin.close),
        due_close=str(due.close),
        realised_logret=realised,
        inside=side is None,
        miss_side=side,
        interval_score=interval_score(record.lower_logret, record.upper_logret, realised),
    )


def _log(result: RunResult) -> None:
    """One line per run; a run that recorded nothing for a reason never reads as normal."""
    level = logging.INFO if result.outcome in ("ok", "no_new_session") else logging.WARNING
    logger.log(
        logging.ERROR if result.outcome == "error" else level,
        "return range run: outcome=%s as_of=%s records=%d outcomes=%d missed_sessions=%d reason=%s",
        result.outcome,
        result.candidate_as_of,
        result.records_written,
        result.outcomes_written,
        result.missed_sessions,
        result.reason,
    )


class _Run[R]:
    """The state of one run, kept so a failure can still report what was settled."""

    def __init__(
        self,
        store: ReturnRangeStore,
        load_index: IndexLoader[R],
        resolver: R,
        has_session: Callable[[date], bool],
    ) -> None:
        self._store = store
        self._load_index = load_index
        self._resolver = resolver
        self._has_session = has_session
        self.started_at = store.now()
        self.settled = 0
        self.candidate: date | None = None

    def _finish(self, outcome: RunOutcome, reason: str | None = None) -> RunResult:
        result = RunResult(
            outcome,
            candidate_as_of=self.candidate,
            outcomes_written=self.settled,
            reason=reason,
        )
        self._store.write_run(result, started_at=self.started_at)
        return result

    def fail(self) -> RunResult:
        return self._finish("error", "exception")

    def execute(self) -> RunResult:
        local: datetime = self.started_at.astimezone(TAIPEI)
        today = local.date()
        if today.weekday() < 5 and TW_POLICY.session_close <= local.time() < (
            TW_POLICY.publish_cutoff
        ):
            # A bar fetched now would be cached as today's and not fetched again tonight.
            return self._finish("inputs_not_ready", "before_publish_cutoff")
        loaded = self._load_index(self._resolver, market=MARKET, start=HISTORY_START, end=today)
        bars = loaded.bars
        if not bars:
            return self._finish("inputs_not_ready", "no_bars")
        final = [bar for bar in bars if is_final(MARKET, bar.date, bar.as_of)]
        series = _Series(final, frozenset(b.date for b in bars) - frozenset(b.date for b in final))
        self.candidate = final[-1].date if final else None

        problem = quality_problem(bars, final)
        if problem == "demo_data":
            return self._finish("data_quality_failed", problem)

        # Settling reads only its own window, so a bad bar elsewhere does not stop it.
        self.settled = self._store.write_outcomes(
            [
                outcome
                for record in self._store.unsettled()
                if (outcome := settle(record, series, has_session=self._has_session, today=today))
                is not None
            ]
        )

        if problem is not None:
            return self._finish("data_quality_failed", problem)

        as_of = final[-1].date
        last = self._store.last_as_of()
        if last is not None and as_of < last:
            return self._finish("data_quality_failed", "as_of_regressed")
        # Today traded (or may have), its close should be out, and it is not here.
        waiting = (
            local.time() >= TW_POLICY.publish_cutoff
            and as_of != today
            and (today in series.unfinished or self._has_session(today))
        )
        not_ready: str | None = None
        if _source_failed(loaded):
            not_ready = "source_failed"
        elif waiting:
            not_ready = "session_not_final"
        if as_of == last:
            if not_ready is not None:
                return self._finish("inputs_not_ready", not_ready)
            return self._finish("no_new_session")
        return self._record(series, last, not_ready=not_ready)

    def _missed_sessions(self, series: _Series, last: date | None) -> int:
        """Days strictly between the last origin and this one with any sign of trading.

        Weekend days are asked about too (ADR-0050 supplement 4).
        """
        if last is None:
            return 0
        as_of = series.final[-1].date
        barred = {bar.date for bar in series.final} | series.unfinished
        between = (last + timedelta(days=n) for n in range(1, (as_of - last).days))
        return sum(1 for day in between if day in barred or self._has_session(day))

    def _record(self, series: _Series, last: date | None, *, not_ready: str | None) -> RunResult:
        final = series.final
        logret = log_returns([float(bar.close) for bar in final])
        intervals = intervals_at(logret, len(final) - 1, HORIZON_SESSIONS)
        if intervals is None:
            return self._finish("insufficient_history", "too_few_samples")
        origin = final[-1]
        result = RunResult(
            "ok" if not_ready is None else "inputs_not_ready",
            candidate_as_of=origin.date,
            records_written=METHODS_PER_SESSION,
            outcomes_written=self.settled,
            missed_sessions=self._missed_sessions(series, last),
            reason=not_ready,
        )
        facts = InputFacts(
            as_of=origin.date,
            as_of_close=str(origin.close),
            # Every source in the input: a cached series can be spliced from several.
            price_source="+".join(sorted({bar.source for bar in final})),
            first_date=final[0].date,
            last_date=origin.date,
            count=len(final),
            history_session_diff=_history_diff(final),
            sha256=_digest(final),
        )
        self._store.write_records(result, intervals, facts, started_at=self.started_at)
        return result


def record_return_ranges[R](
    store: ReturnRangeStore,
    *,
    load_index: IndexLoader[R],
    resolver: R,
    has_session: Callable[[date], bool],
) -> RunResult:
    """Run once. Any exception is recorded as an ``error`` run and re-raised."""
    # Outside the try: until the tables exist there is nowhere to record a failure.
    ensure_schema(store.db_path, now=store.now())
    run = _Run(store, load_index, resolver, has_session)
    try:
        result = run.execute()
    except Exception:
        try:
            _log(run.fail())
        except Exception:
            logger.exception("return range: the failed run could not be recorded")
        raise
    _log(result)
    return result
