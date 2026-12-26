"""Tables of the return range ledger, and the backup taken before they exist (ADR-0050 D-3).

Three append-only tables in the main DB. Each has a ``BEFORE UPDATE`` and a
``BEFORE DELETE`` trigger raising ``append-only``, and a ``BEFORE INSERT`` one
that refuses a row whose key already exists: SQLite does not fire DELETE
triggers for the rows an ``INSERT`` with replace semantics removes, so without
it any connection could rewrite a row.

There is no migration. :func:`ensure_schema` creates everything at once or
raises, and only the scheduler job calls it.
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from app.data.cache import BUSY_TIMEOUT_MS
from app.data.sqlite_util import enable_wal
from app.return_range.methods import EWMA_FHS, EXPANDING, ROLLING

APPEND_ONLY_MESSAGE: Final = "append-only"
BACKUP_DIR: Final = "backups"
BACKUP_PREFIX: Final = "stock-desk-before-return-range-"

RUN_TABLE: Final = "return_range_run"
RECORD_TABLE: Final = "return_range_record"
OUTCOME_TABLE: Final = "return_range_outcome"
TABLES: Final = (RUN_TABLE, RECORD_TABLE, OUTCOME_TABLE)

logger = logging.getLogger(__name__)


class SchemaPartialError(RuntimeError):
    """Only some of the ledger's objects exist; nothing is created or repaired."""


class BackupError(RuntimeError):
    """The database could not be backed up, so no table was created."""


def _date(column: str) -> str:
    return f"date({column}) IS NOT NULL AND date({column}) = {column}"


def _hex64(column: str) -> str:
    return f"length({column}) = 64 AND {column} NOT GLOB '*[^0-9a-f]*'"


_RUN = f"""CREATE TABLE {RUN_TABLE} (
    run_id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN (
        'ok', 'no_new_session', 'inputs_not_ready',
        'data_quality_failed', 'insufficient_history', 'error'
    )),
    candidate_as_of TEXT CHECK (candidate_as_of IS NULL OR ({_date("candidate_as_of")})),
    records_written INTEGER NOT NULL CHECK (records_written IN (0, 3)),
    outcomes_written INTEGER NOT NULL CHECK (outcomes_written >= 0),
    missed_sessions INTEGER NOT NULL CHECK (missed_sessions >= 0),
    reason TEXT CHECK (reason IS NULL OR length(trim(reason)) > 0),
    CHECK (started_at <= finished_at),
    CHECK (outcome != 'ok' OR records_written = 3),
    CHECK (outcome IN ('ok', 'inputs_not_ready') OR records_written = 0),
    CHECK (records_written = 0 OR candidate_as_of IS NOT NULL),
    CHECK ((outcome IN ('ok', 'no_new_session')) = (reason IS NULL))
)"""

_RECORD = f"""CREATE TABLE {RECORD_TABLE} (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES {RUN_TABLE} (run_id),
    symbol TEXT NOT NULL CHECK (symbol = 'TAIEX'),
    as_of TEXT NOT NULL CHECK ({_date("as_of")}),
    horizon_sessions INTEGER NOT NULL CHECK (horizon_sessions IN (1, 5)),
    method_version TEXT NOT NULL CHECK (method_version IN (
        '{EXPANDING}', '{ROLLING}', '{EWMA_FHS}'
    )),
    nominal_coverage REAL NOT NULL CHECK (nominal_coverage = 0.8),
    lower_logret REAL NOT NULL,
    upper_logret REAL NOT NULL,
    sigma_daily REAL,
    q_low REAL NOT NULL,
    q_high REAL NOT NULL,
    sample_size INTEGER NOT NULL CHECK (sample_size >= 250),
    return_basis TEXT NOT NULL CHECK (return_basis = 'price_return'),
    as_of_close TEXT NOT NULL CHECK (CAST(as_of_close AS REAL) > 0),
    price_source TEXT NOT NULL CHECK (length(trim(price_source)) > 0),
    input_first_date TEXT NOT NULL CHECK ({_date("input_first_date")}),
    input_last_date TEXT NOT NULL,
    input_count INTEGER NOT NULL CHECK (input_count > 0),
    history_session_diff INTEGER NOT NULL,
    input_sha256 TEXT NOT NULL CHECK ({_hex64("input_sha256")}),
    created_at TEXT NOT NULL,
    late INTEGER NOT NULL CHECK (late IN (0, 1)),
    UNIQUE (symbol, as_of, horizon_sessions, method_version),
    CHECK (lower_logret <= upper_logret),
    CHECK (q_low <= q_high),
    CHECK ((method_version = '{EWMA_FHS}') = (sigma_daily IS NOT NULL)),
    CHECK (sigma_daily IS NULL OR sigma_daily > 0),
    CHECK (input_last_date = as_of),
    CHECK (input_first_date <= input_last_date)
)"""

_OUTCOME = f"""CREATE TABLE {OUTCOME_TABLE} (
    record_id INTEGER PRIMARY KEY REFERENCES {RECORD_TABLE} (id),
    due_date TEXT CHECK (due_date IS NULL OR ({_date("due_date")})),
    origin_close TEXT,
    due_close TEXT,
    realised_logret REAL,
    inside INTEGER CHECK (inside IS NULL OR inside IN (0, 1)),
    miss_side TEXT CHECK (miss_side IS NULL OR miss_side IN ('below', 'above')),
    interval_score REAL CHECK (interval_score IS NULL OR interval_score >= 0),
    void_reason TEXT CHECK (
        void_reason IS NULL OR void_reason IN ('data_gap', 'origin_missing', 'bad_bar')
    ),
    settled_at TEXT NOT NULL,
    settle_input_sha256 TEXT NOT NULL CHECK ({_hex64("settle_input_sha256")}),
    CHECK (CASE WHEN void_reason IS NULL
        THEN due_date IS NOT NULL AND origin_close IS NOT NULL AND due_close IS NOT NULL
            AND realised_logret IS NOT NULL AND inside IS NOT NULL
            AND interval_score IS NOT NULL
            AND (inside = 0) = (miss_side IS NOT NULL)
        ELSE due_date IS NULL AND origin_close IS NULL AND due_close IS NULL
            AND realised_logret IS NULL AND inside IS NULL
            AND interval_score IS NULL AND miss_side IS NULL
    END)
)"""

#: The keys an insert can collide on, per table.
_KEYS: Final[dict[str, str]] = {
    RUN_TABLE: "run_id = NEW.run_id",
    RECORD_TABLE: (
        "id = NEW.id OR (symbol = NEW.symbol AND as_of = NEW.as_of "
        "AND horizon_sessions = NEW.horizon_sessions AND method_version = NEW.method_version)"
    ),
    OUTCOME_TABLE: "record_id = NEW.record_id",
}


def _triggers(table: str) -> dict[str, str]:
    body = f"BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_MESSAGE}'); END"
    return {
        f"{table}_no_update": f"CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table} {body}",
        f"{table}_no_delete": f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} {body}",
        f"{table}_no_replace": (
            f"CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table} "
            f"WHEN EXISTS (SELECT 1 FROM {table} WHERE {_KEYS[table]}) {body}"
        ),
    }


#: Every object of the ledger, name -> ``CREATE`` statement, in creation order.
OBJECTS: Final[dict[str, str]] = {
    RUN_TABLE: _RUN,
    RECORD_TABLE: _RECORD,
    OUTCOME_TABLE: _OUTCOME,
    **{name: sql for table in TABLES for name, sql in _triggers(table).items()},
}


def _exists(conn: sqlite3.Connection) -> bool:
    """Whether the whole ledger exists; raises when only part of it does."""
    marks = ", ".join("?" * len(OBJECTS))
    found = {
        str(name)
        for (name,) in conn.execute(
            f"SELECT name FROM sqlite_master WHERE name IN ({marks})", tuple(OBJECTS)
        )
    }
    if not found:
        return False
    missing = sorted(set(OBJECTS) - found)
    if missing:
        raise SchemaPartialError(f"return range ledger is incomplete; missing: {missing}")
    return True


def _integrity(conn: sqlite3.Connection) -> str:
    rows = conn.execute("PRAGMA integrity_check").fetchall()
    return "ok" if rows == [("ok",)] else "failed"


def _remove_partial(partial: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        partial.with_name(partial.name + suffix).unlink(missing_ok=True)


def _backup(source: sqlite3.Connection, folder: Path, now: datetime) -> Path:
    """An integrity-checked copy of ``source`` in ``folder``, or :class:`BackupError`.

    The backup API reads through the connection, so content still in the WAL is
    included. The ``.db`` name appears only after the check passed.
    """
    target = folder / f"{BACKUP_PREFIX}{now.astimezone(UTC):%Y%m%dT%H%M%SZ}.db"
    partial = target.with_name(target.name + ".tmp")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(target.name)
        _remove_partial(partial)  # left by a process that was killed
        with closing(sqlite3.connect(partial)) as copy:
            source.backup(copy)
            if _integrity(copy) != "ok":
                raise sqlite3.DatabaseError("integrity_check failed on the backup")
        partial.rename(target)
    except (OSError, sqlite3.Error) as error:
        try:
            _remove_partial(partial)
        except OSError:
            logger.warning("return range: could not remove a partial backup file")
        raise BackupError("backup before creating the return range tables failed") from error
    return target


def ensure_schema(db_path: Path, *, now: datetime) -> Path | None:
    """Create the ledger after a verified backup; the backup's path, or ``None`` when present.

    A failed backup raises and creates nothing. The objects are created in one
    ``BEGIN IMMEDIATE`` transaction, all or none.
    """
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path, isolation_level=None)) as conn:
        conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        if _exists(conn):
            return None
        backup = _backup(conn, db_path.parent / BACKUP_DIR, now)
        logger.info("return range: database backed up to %s", backup.name)
        enable_wal(conn)
        conn.execute("BEGIN IMMEDIATE")
        try:
            # Checked again under the write lock: another process may have won.
            if not _exists(conn):
                for sql in OBJECTS.values():
                    conn.execute(sql)
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
    logger.info("return range: tables created")
    return backup
