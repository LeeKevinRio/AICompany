"""Tables, append-only rules, backup and restore of the return range ledger (ADR-0050 D-3)."""

from __future__ import annotations

import logging
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import get_args

import pytest

from app.data.cache import PriceBarCache
from app.positions.models import PositionInput
from app.positions.store import PositionStore
from app.return_range import schema, store
from app.return_range.schema import (
    BACKUP_DIR,
    OBJECTS,
    TABLES,
    BackupError,
    SchemaPartialError,
    ensure_schema,
)
from app.return_range.store import ReturnRangeStore, is_late
from app.settings.models import AlertSettings, AppSettings
from app.settings.store import SettingsStore
from tests.return_range_helpers import at

NOW = datetime(2026, 12, 15, 9, 10, tzinfo=UTC)
HEX = "0" * 64

RUN: dict[str, object] = {
    "started_at": "2026-12-15T09:10:00.000000+00:00",
    "finished_at": "2026-12-15T09:10:01.000000+00:00",
    "outcome": "ok",
    "candidate_as_of": "2026-12-15",
    "records_written": 3,
    "outcomes_written": 0,
    "missed_sessions": 0,
    "reason": None,
}
RECORD: dict[str, object] = {
    "run_id": 1,
    "symbol": "TAIEX",
    "as_of": "2026-12-15",
    "horizon_sessions": 5,
    "method_version": "ewma-fhs-1.0",
    "nominal_coverage": 0.8,
    "lower_logret": -0.02,
    "upper_logret": 0.03,
    "sigma_daily": 0.01,
    "q_low": -1.0,
    "q_high": 1.5,
    "sample_size": 500,
    "return_basis": "price_return",
    "as_of_close": "36102.06",
    "price_source": "yfinance",
    "input_first_date": "2017-07-03",
    "input_last_date": "2026-12-15",
    "input_count": 2306,
    "history_session_diff": 0,
    "input_sha256": HEX,
    "created_at": "2026-12-15T09:10:01.000000+00:00",
    "late": 0,
}
OUTCOME: dict[str, object] = {
    "record_id": 1,
    "due_date": "2026-12-22",
    "origin_close": "36102.06",
    "due_close": "36200.00",
    "realised_logret": 0.0027,
    "inside": 1,
    "miss_side": None,
    "interval_score": 0.05,
    "void_reason": None,
    "settled_at": "2026-12-23T09:10:00.000000+00:00",
    "settle_input_sha256": HEX,
}
VOID: dict[str, object] = {
    "due_date": None,
    "origin_close": None,
    "due_close": None,
    "realised_logret": None,
    "inside": None,
    "interval_score": None,
    "void_reason": "data_gap",
}


def _insert(conn: sqlite3.Connection, table: str, row: dict[str, object], verb: str = "") -> None:
    marks = ", ".join("?" * len(row))
    conn.execute(
        f"INSERT {verb} INTO {table} ({', '.join(row)}) VALUES ({marks})", tuple(row.values())
    )


@pytest.fixture
def ledger(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "main.db"
    ensure_schema(path, now=NOW)
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        _insert(conn, "return_range_run", RUN)
        _insert(conn, "return_range_record", RECORD)
        _insert(conn, "return_range_outcome", OUTCOME)
        yield conn


# --- append-only --------------------------------------------------------------


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("sql", ["UPDATE {t} SET {c} = {c}", "DELETE FROM {t}"])
def test_no_row_can_be_changed_or_removed(ledger: sqlite3.Connection, table: str, sql: str) -> None:
    column = {"return_range_record": "id", "return_range_run": "run_id"}.get(table, "record_id")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        ledger.execute(sql.format(t=table, c=column))


@pytest.mark.parametrize(
    ("table", "row"),
    [
        ("return_range_run", {**RUN, "run_id": 1}),
        ("return_range_record", {**RECORD, "id": 1, "as_of": "2026-12-14"}),  # the id only
        ("return_range_record", {**RECORD, "id": 2}),  # the UNIQUE key only
        ("return_range_record", RECORD),
        ("return_range_outcome", OUTCOME),
    ],
)
def test_no_row_can_be_replaced(
    ledger: sqlite3.Connection, table: str, row: dict[str, object]
) -> None:
    before = ledger.execute(f"SELECT * FROM {table}").fetchall()
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        _insert(ledger, table, row, verb="OR REPLACE")
    assert ledger.execute(f"SELECT * FROM {table}").fetchall() == before


# --- constraints --------------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"outcome": "fine"},
        {"candidate_as_of": "2026-12-32"},
        {"candidate_as_of": None},
        {"records_written": 2},
        {"records_written": 0},
        {"outcomes_written": -1},
        {"missed_sessions": -1},
        {"reason": "no_bars"},
        {"outcome": "error", "reason": " ", "records_written": 0},
        {"outcome": "error", "reason": None, "records_written": 0},
        {"outcome": "no_new_session"},
        {"finished_at": "2026-12-15T09:09:59.000000+00:00"},
    ],
)
def test_a_bad_run_row_is_refused(ledger: sqlite3.Connection, change: dict[str, object]) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert(ledger, "return_range_run", {**RUN, **change})


@pytest.mark.parametrize(
    "change",
    [
        {"symbol": "0050"},
        {"as_of": "2026-02-30", "input_last_date": "2026-02-30"},
        {"horizon_sessions": 20},
        {"method_version": "ewma-fhs-1.1"},
        {"nominal_coverage": 0.5},
        {"lower_logret": 0.04},
        {"q_low": 2.0},
        {"sigma_daily": None},
        {"sigma_daily": 0.0},
        {"method_version": "expanding-quantile-1.0"},  # with a sigma
        {"sample_size": 249},
        {"return_basis": "total_return"},
        {"as_of_close": "0"},
        {"price_source": " "},
        {"input_first_date": "2026-12-17"},
        {"input_first_date": "yesterday"},
        {"input_last_date": "2026-12-15"},
        {"input_count": 0},
        {"input_sha256": "Z" * 64},
        {"input_sha256": "0" * 63},
        {"late": 2},
    ],
)
def test_a_bad_record_row_is_refused(ledger: sqlite3.Connection, change: dict[str, object]) -> None:
    good = {**RECORD, "as_of": "2026-12-16", "input_last_date": "2026-12-16"}
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert(ledger, "return_range_record", {**good, **change})
    _insert(ledger, "return_range_record", good)  # only the change was wrong


@pytest.mark.parametrize("column", ["price_source", "lower_logret", "upper_logret", "created_at"])
def test_a_required_record_value_cannot_be_null(ledger: sqlite3.Connection, column: str) -> None:
    row = {**RECORD, "as_of": "2026-12-16", "input_last_date": "2026-12-16", column: None}
    with pytest.raises(sqlite3.IntegrityError, match="NOT NULL"):
        _insert(ledger, "return_range_record", row)


def test_a_record_needs_an_existing_run(ledger: sqlite3.Connection) -> None:
    row = {**RECORD, "as_of": "2026-12-16", "input_last_date": "2026-12-16", "run_id": 9}
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        _insert(ledger, "return_range_record", row)


@pytest.mark.parametrize(
    "change",
    [
        {"due_date": "soon"},
        {"due_date": None},
        {"origin_close": None},
        {"due_close": None},
        {"realised_logret": None},
        {"inside": None},
        {"inside": 2},
        {"interval_score": None},
        {"interval_score": -0.1},
        {"miss_side": "below"},  # while inside
        {"inside": 0},  # without a side
        {"inside": 0, "miss_side": "left"},
        {"void_reason": "data_gap"},  # with values
        {**VOID, "void_reason": "holiday"},
        *({**VOID, column: OUTCOME[column]} for column in VOID if column != "void_reason"),
        {**VOID, "miss_side": "above"},
        {"settle_input_sha256": "x" * 64},
    ],
)
def test_a_bad_outcome_row_is_refused(
    ledger: sqlite3.Connection, change: dict[str, object]
) -> None:
    _insert(
        ledger,
        "return_range_record",
        {**RECORD, "as_of": "2026-12-16", "input_last_date": "2026-12-16"},
    )
    good = {**OUTCOME, "record_id": 2}
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        _insert(ledger, "return_range_outcome", {**good, **change})
    _insert(ledger, "return_range_outcome", good)


def test_a_void_outcome_and_both_miss_sides_are_accepted(ledger: sqlite3.Connection) -> None:
    changes: list[dict[str, object]] = [
        VOID,
        {"inside": 0, "miss_side": "below"},
        {"inside": 0, "miss_side": "above"},
    ]
    for index, change in enumerate(changes, start=2):
        day = f"2026-12-{14 + index}"
        _insert(ledger, "return_range_record", {**RECORD, "as_of": day, "input_last_date": day})
        _insert(ledger, "return_range_outcome", {**OUTCOME, "record_id": index, **change})


def test_the_ledger_has_no_forbidden_column(ledger: sqlite3.Connection) -> None:
    columns = {
        str(row[1]) for table in TABLES for row in ledger.execute(f"PRAGMA table_info({table})")
    }
    for word in ("prob", "win", "target", "median", "mid", "expected", "label", "direction"):
        assert not [column for column in columns if word in column]


# --- store --------------------------------------------------------------------


def test_the_validation_status_has_one_value() -> None:
    assert get_args(store.ValidationStatus) == ("unconfirmed",)
    assert store.VALIDATION_STATUS == "unconfirmed"


def test_a_naive_clock_is_refused(tmp_path: Path) -> None:
    naive = ReturnRangeStore(tmp_path / "x.db", clock=lambda: datetime(2026, 12, 15))
    with pytest.raises(ValueError, match="timezone-aware"):
        naive.now()
    with pytest.raises(ValueError, match="timezone-aware"):
        ensure_schema(tmp_path / "x.db", now=datetime(2026, 12, 15))


def test_the_default_path_is_the_main_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STOCK_DESK_DB_PATH", str(tmp_path / "elsewhere.db"))
    assert ReturnRangeStore().db_path == tmp_path / "elsewhere.db"


@pytest.mark.parametrize(
    ("as_of", "boundary"),
    [
        (date(2026, 12, 15), date(2026, 12, 16)),
        (date(2026, 12, 18), date(2026, 12, 21)),  # Friday -> Monday
    ],
)
def test_late_starts_at_nine_on_the_next_weekday(as_of: date, boundary: date) -> None:
    nine = at(boundary, 9)
    assert is_late(as_of, nine)
    assert not is_late(as_of, nine - timedelta(microseconds=1))


# --- creation, backup, restore --------------------------------------------------


def _names(path: Path) -> set[str]:
    with closing(sqlite3.connect(path)) as conn:
        return {str(name) for (name,) in conn.execute("SELECT name FROM sqlite_master")}


def _position(symbol: str) -> PositionInput:
    return PositionInput(
        symbol=symbol,
        market="TW",
        quantity=Decimal(1000),
        avg_cost=Decimal(500),
        currency="TWD",
        opened_at=date(2024, 1, 2),
        instrument_type="stock",
    )


def _main_db(path: Path) -> None:
    PriceBarCache(path)
    PositionStore(db_path=path).create(_position("2330"))
    SettingsStore(db_path=path).save(
        AppSettings(alerts=AlertSettings(evaluation_interval_minutes=7))
    )


def _dump(path: Path) -> dict[str, tuple[str, list[tuple[object, ...]]]]:
    """Schema text and rows of every table that is not the ledger's."""
    with closing(sqlite3.connect(path)) as conn:
        found = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'return_range%' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {n: (sql, conn.execute(f"SELECT * FROM {n}").fetchall()) for n, sql in found}


def test_the_tables_are_created_once_after_a_backup(tmp_path: Path) -> None:
    path = tmp_path / "stock-desk.db"
    _main_db(path)
    before = _dump(path)

    backup = ensure_schema(path, now=NOW)

    assert backup == tmp_path / BACKUP_DIR / "stock-desk-before-return-range-20261215T091000Z.db"
    assert set(OBJECTS) <= _names(path)
    assert not set(OBJECTS) & _names(backup)
    assert _dump(path) == before == _dump(backup)
    assert [p.name for p in backup.parent.iterdir()] == [backup.name]  # no .tmp, -wal, -shm

    assert ensure_schema(path, now=NOW + timedelta(days=1)) is None
    assert len(list(backup.parent.iterdir())) == 1


def test_the_backup_holds_what_is_still_in_the_wal(tmp_path: Path) -> None:
    path = tmp_path / "stock-desk.db"
    _main_db(path)
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint = 0")
        writer.execute("CREATE TABLE marker (value TEXT)")
        writer.execute("INSERT INTO marker VALUES ('only in the wal')")
        writer.commit()
        assert b"only in the wal" not in path.read_bytes()
        backup = ensure_schema(path, now=NOW)
    assert backup is not None
    with closing(sqlite3.connect(backup)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("SELECT value FROM marker").fetchall() == [("only in the wal",)]


def test_a_database_that_does_not_exist_yet_is_created(tmp_path: Path) -> None:
    path = tmp_path / "data" / "new.db"
    assert ensure_schema(path, now=NOW) is not None
    assert set(OBJECTS) <= _names(path)
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("wal",)


@pytest.mark.parametrize("fault", ["folder", "integrity", "existing"])
def test_no_table_is_created_when_the_backup_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    path = tmp_path / "stock-desk.db"
    _main_db(path)
    before = _dump(path)
    folder = tmp_path / BACKUP_DIR
    if fault == "folder":
        folder.write_text("a file is in the way", encoding="utf-8")
    elif fault == "integrity":
        monkeypatch.setattr(schema, "_integrity", lambda conn: "failed")
    else:
        folder.mkdir()
        (folder / "stock-desk-before-return-range-20261215T091000Z.db").write_bytes(b"older")

    with pytest.raises(BackupError):
        ensure_schema(path, now=NOW)

    assert not set(OBJECTS) & _names(path)
    assert _dump(path) == before
    if folder.is_dir():
        assert [p.name for p in folder.iterdir() if ".tmp" in p.name] == []


def test_the_integrity_check_really_reads_the_database(tmp_path: Path) -> None:
    path = tmp_path / "broken.db"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("CREATE INDEX i ON t (v)")
        conn.executemany("INSERT INTO t VALUES (?)", [(f"value {n}",) for n in range(500)])
        # The index root now points at the table's page: a structural fault.
        conn.execute("PRAGMA writable_schema = ON")
        conn.execute(
            "UPDATE sqlite_master SET rootpage = "
            "(SELECT rootpage FROM sqlite_master WHERE name = 't') WHERE name = 'i'"
        )
    with closing(sqlite3.connect(path)) as conn:
        try:
            verdict = schema._integrity(conn)
        except sqlite3.DatabaseError:
            verdict = "failed"
    assert verdict == "failed"


@pytest.mark.parametrize("missing", ["return_range_outcome", "return_range_record_no_update"])
def test_a_partial_ledger_is_refused_not_repaired(tmp_path: Path, missing: str) -> None:
    path = tmp_path / "stock-desk.db"
    ensure_schema(path, now=NOW)
    kind = "TRIGGER" if missing.endswith("_no_update") else "TABLE"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(f"DROP {kind} {missing}")
    before = _names(path)
    with pytest.raises(SchemaPartialError, match=missing):
        ensure_schema(path, now=NOW + timedelta(days=1))
    assert _names(path) == before


def test_a_failure_while_creating_leaves_no_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "stock-desk.db"
    _main_db(path)
    last = list(OBJECTS)[-1]
    monkeypatch.setitem(OBJECTS, last, "CREATE NONSENSE")
    with pytest.raises(sqlite3.OperationalError):
        ensure_schema(path, now=NOW)
    assert not set(OBJECTS) & _names(path)


def test_a_restore_by_the_readme_steps_brings_back_the_holdings(tmp_path: Path) -> None:
    data = tmp_path / "data"
    path = data / "stock-desk.db"
    _main_db(path)
    at_backup = _dump(path)
    backup = ensure_schema(path, now=NOW)
    assert backup is not None
    with closing(sqlite3.connect(path, isolation_level=None)) as conn:
        _insert(conn, "return_range_run", RUN)
    PositionStore(db_path=path).create(_position("2454"))
    SettingsStore(db_path=path).save(
        AppSettings(alerts=AlertSettings(evaluation_interval_minutes=9))
    )
    assert _dump(path) != at_backup

    # README: move the damaged database with its -wal / -shm away, copy the backup in.
    aside = tmp_path / "aside"
    aside.mkdir()
    for suffix in ("", "-wal", "-shm"):
        part = data / f"stock-desk.db{suffix}"
        if part.exists():
            shutil.move(part, aside / part.name)
    shutil.copy2(backup, path)

    assert _dump(path) == at_backup
    assert [p.symbol for p in PositionStore(db_path=path).list_all()] == ["2330"]
    assert SettingsStore(db_path=path).load().alerts.evaluation_interval_minutes == 7
    # The next start works on it: the ledger is created again, after a new backup.
    assert ensure_schema(path, now=NOW + timedelta(hours=1)) is not None


def test_the_backup_log_names_no_holding(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    path = tmp_path / "stock-desk.db"
    _main_db(path)
    with caplog.at_level(logging.DEBUG):
        ensure_schema(path, now=NOW)
    assert caplog.records
    assert "2330" not in caplog.text
