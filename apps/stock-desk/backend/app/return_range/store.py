"""Reads and writes of the return range ledger (ADR-0050 D-3, D-4). The only INSERTs.

The clock is given to the constructor and nowhere else: ``created_at``,
``late`` and ``settled_at`` come from it, so no caller can date a row.
Nothing here creates a table; see :mod:`app.return_range.schema`.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Final, Literal
from zoneinfo import ZoneInfo

from app.data.cache import BUSY_TIMEOUT_MS, resolve_db_path
from app.data.freshness import TW_POLICY, next_weekday
from app.return_range.methods import CANDIDATE, HORIZON_SESSIONS, NOMINAL_COVERAGE, Interval

#: Fixed (ADR-0050 D-1 point 4): the type has one value, so no code path can upgrade it.
ValidationStatus = Literal["unconfirmed"]
VALIDATION_STATUS: Final[ValidationStatus] = "unconfirmed"

RunOutcome = Literal[
    "ok",
    "no_new_session",
    "inputs_not_ready",
    "data_quality_failed",
    "insufficient_history",
    "error",
]
MissSide = Literal["below", "above"]
VoidReason = Literal["data_gap", "origin_missing", "bad_bar"]

SYMBOL: Final = "TAIEX"
RETURN_BASIS: Final = "price_return"
TAIPEI: Final = ZoneInfo(TW_POLICY.timezone)
#: A record written at or after this time on the next weekday is ``late``.
LATE_FROM: Final = time(9, 0)
METHODS_PER_SESSION: Final = 3


def system_clock() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class RunResult:
    """What one run did: codes, dates and counts only, so it is safe to log."""

    outcome: RunOutcome
    candidate_as_of: date | None = None
    records_written: int = 0
    outcomes_written: int = 0
    missed_sessions: int = 0
    reason: str | None = None


@dataclass(frozen=True)
class InputFacts:
    """Where one origin's ranges came from; shared by its three records."""

    as_of: date
    as_of_close: str
    price_source: str
    first_date: date
    last_date: date
    count: int
    history_session_diff: int
    sha256: str


@dataclass(frozen=True)
class StoredRecord:
    """One record as read back."""

    record_id: int
    as_of: date
    horizon_sessions: int
    method_version: str
    lower_logret: float
    upper_logret: float
    price_source: str
    late: bool
    validation_status: ValidationStatus = field(default=VALIDATION_STATUS, init=False)


@dataclass(frozen=True)
class Outcome:
    """The settlement of one record; every value is ``None`` when it is void."""

    record_id: int
    input_sha256: str
    void_reason: VoidReason | None = None
    due_date: date | None = None
    origin_close: str | None = None
    due_close: str | None = None
    realised_logret: float | None = None
    inside: bool | None = None
    miss_side: MissSide | None = None  # audit only (ADR-0050 supplement point 4)
    interval_score: float | None = None


_RECORD_COLUMNS: Final = (
    "r.id, r.as_of, r.horizon_sessions, r.method_version, "
    "r.lower_logret, r.upper_logret, r.price_source, r.late"
)


def _stored(row: Sequence[object]) -> StoredRecord:
    record_id, as_of, horizon, method, lower, upper, source, late = row
    return StoredRecord(
        record_id=int(str(record_id)),
        as_of=date.fromisoformat(str(as_of)),
        horizon_sessions=int(str(horizon)),
        method_version=str(method),
        lower_logret=float(str(lower)),
        upper_logret=float(str(upper)),
        price_source=str(source),
        late=bool(late),
    )


def _iso(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def is_late(as_of: date, created_at: datetime) -> bool:
    """Whether ``created_at`` is at or past 09:00 Taipei on the weekday after ``as_of``."""
    return created_at >= datetime.combine(next_weekday(as_of), LATE_FROM, tzinfo=TAIPEI)


class ReturnRangeStore:
    """The ledger on one SQLite file (the main DB unless a path is given)."""

    def __init__(
        self, db_path: str | Path | None = None, *, clock: Callable[[], datetime] = system_clock
    ) -> None:
        self._db_path = Path(db_path) if db_path is not None else resolve_db_path()
        self._clock = clock

    @property
    def db_path(self) -> Path:
        return self._db_path

    def now(self) -> datetime:
        moment = self._clock()
        if moment.utcoffset() is None:
            raise ValueError("the store clock must return a timezone-aware datetime")
        return moment.astimezone(UTC)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, isolation_level=None)
        conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA query_only = ON")
            yield conn

    # --- writes --------------------------------------------------------------

    def _insert_run(self, conn: sqlite3.Connection, result: RunResult, started_at: datetime) -> int:
        cursor = conn.execute(
            """
            INSERT INTO return_range_run
                (started_at, finished_at, outcome, candidate_as_of, records_written,
                 outcomes_written, missed_sessions, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _stamp(started_at),
                # A clock set back during the run must not lose the run row.
                _stamp(max(started_at, self.now())),
                result.outcome,
                _iso(result.candidate_as_of),
                result.records_written,
                result.outcomes_written,
                result.missed_sessions,
                result.reason,
            ),
        )
        return int(cursor.lastrowid or 0)

    def write_run(self, result: RunResult, *, started_at: datetime) -> None:
        """One run row for a run that wrote no record."""
        if result.records_written != 0:
            raise ValueError("a run with records is written by write_records")
        with self._transaction() as conn:
            self._insert_run(conn, result, started_at)

    def write_records(
        self,
        result: RunResult,
        intervals: Sequence[Interval],
        facts: InputFacts,
        *,
        started_at: datetime,
    ) -> None:
        """The run row and one origin's three records, in one transaction."""
        if len(intervals) != METHODS_PER_SESSION or result.records_written != len(intervals):
            raise ValueError("an origin is recorded with all three methods or not at all")
        with self._transaction() as conn:
            last = self._last_as_of(conn)
            if last is not None and facts.as_of <= last:
                raise ValueError("an origin must be later than the last recorded one")
            run_id = self._insert_run(conn, result, started_at)
            created_at = self.now()
            for interval in intervals:
                self._insert_record(conn, run_id, interval, facts, created_at)

    def _insert_record(
        self,
        conn: sqlite3.Connection,
        run_id: int,
        interval: Interval,
        facts: InputFacts,
        created_at: datetime,
    ) -> None:
        conn.execute(
            """
            INSERT INTO return_range_record
                (run_id, symbol, as_of, horizon_sessions, method_version, nominal_coverage,
                 lower_logret, upper_logret, sigma_daily, q_low, q_high, sample_size,
                 return_basis, as_of_close, price_source, input_first_date, input_last_date,
                 input_count, history_session_diff, input_sha256, created_at, late)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                SYMBOL,
                facts.as_of.isoformat(),
                HORIZON_SESSIONS,
                interval.method_version,
                NOMINAL_COVERAGE,
                interval.lower_logret,
                interval.upper_logret,
                interval.sigma_daily,
                interval.q_low,
                interval.q_high,
                interval.sample_size,
                RETURN_BASIS,
                facts.as_of_close,
                facts.price_source,
                facts.first_date.isoformat(),
                facts.last_date.isoformat(),
                facts.count,
                facts.history_session_diff,
                facts.sha256,
                _stamp(created_at),
                int(is_late(facts.as_of, created_at)),
            ),
        )

    def write_outcomes(self, outcomes: Sequence[Outcome]) -> int:
        """Settle records, all in one transaction; a record can be settled only once."""
        if not outcomes:
            return 0
        with self._transaction() as conn:
            settled_at = _stamp(self.now())
            conn.executemany(
                """
                INSERT INTO return_range_outcome
                    (record_id, due_date, origin_close, due_close, realised_logret, inside,
                     miss_side, interval_score, void_reason, settled_at, settle_input_sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        o.record_id,
                        _iso(o.due_date),
                        o.origin_close,
                        o.due_close,
                        o.realised_logret,
                        None if o.inside is None else int(o.inside),
                        o.miss_side,
                        o.interval_score,
                        o.void_reason,
                        settled_at,
                        o.input_sha256,
                    )
                    for o in outcomes
                ],
            )
        return len(outcomes)

    # --- reads ---------------------------------------------------------------

    @staticmethod
    def _last_as_of(conn: sqlite3.Connection) -> date | None:
        (value,) = conn.execute("SELECT MAX(as_of) FROM return_range_record").fetchone()
        return None if value is None else date.fromisoformat(str(value))

    def last_as_of(self) -> date | None:
        """The last recorded origin, or ``None`` on an empty ledger."""
        with self._read() as conn:
            return self._last_as_of(conn)

    def unsettled(self) -> list[StoredRecord]:
        """Every record without an outcome, oldest first."""
        with self._read() as conn:
            rows = conn.execute(
                f"""
                SELECT {_RECORD_COLUMNS} FROM return_range_record AS r
                LEFT JOIN return_range_outcome AS o ON o.record_id = r.id
                WHERE o.record_id IS NULL ORDER BY r.as_of, r.id
                """
            ).fetchall()
        return [_stored(row) for row in rows]

    def latest_candidate(self) -> StoredRecord | None:
        """The newest on-time record of the one candidate method (internal query)."""
        with self._read() as conn:
            row = conn.execute(
                f"""
                SELECT {_RECORD_COLUMNS} FROM return_range_record AS r
                WHERE r.method_version = ? AND r.late = 0 ORDER BY r.as_of DESC LIMIT 1
                """,
                (CANDIDATE,),
            ).fetchone()
        return None if row is None else _stored(row)
