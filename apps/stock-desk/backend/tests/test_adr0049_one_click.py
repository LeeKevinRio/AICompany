"""The one-click inventory flow around ``run_inventory.py`` (RC-2307, PR-0).

Everything runs in a fake checkout under ``tmp_path``; the real ``data`` folder, home folder
and process list are never touched.
"""

from __future__ import annotations

import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from app.data import cache
from app.playbook.store import PlaybookStore
from scripts.adr0049_inventory import one_click
from scripts.adr0049_inventory.result_text import NOT_COMPLETED_TEXT

TOOL_DIR = Path(one_click.__file__).parent
BAT_PATH = TOOL_DIR / "inventory.bat"
FAILED = (False, NOT_COMPLETED_TEXT)
NOW = datetime(2026, 12, 26, 10, 15, 0).astimezone()
STAMP = "20261226-101500"

ADD_LINE = (
    "INSERT INTO playbook_directives (created_at, rules_version, symbol, batch_no, action, "
    "shares, rule_id, rule_summary, data_date, execution_date, reference_price, limit_low, "
    "limit_high, data_status, source, status, settled) "
    "VALUES ('x', 1, '2330', 1, 'buy', 100, 'R1', 'x', '2026-12-24', '2099-01-01', '100', "
    "'98', '102', 'x', 'x', 'pending', 0)"
)


@pytest.fixture
def backend(tmp_path: Path) -> Path:
    backend_dir = tmp_path / "repo" / "apps" / "stock-desk" / "backend"
    data = backend_dir / "data"
    data.mkdir(parents=True)
    ledger = data / "stock-desk.db"
    PlaybookStore(ledger)
    with closing(sqlite3.connect(ledger)) as conn, conn:
        conn.execute(cache._CREATE_TABLE_SQL)
        conn.execute("INSERT OR REPLACE INTO playbook_state (key, value) VALUES ('cash','100000')")
    (data / "other.db").write_bytes(b"another store")
    (data / ".env").write_text("NOT_A_REAL_SETTING=1", encoding="utf-8")
    return backend_dir


@pytest.fixture
def work_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "temp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


@pytest.fixture
def context(backend: Path, tmp_path: Path, work_root: Path) -> one_click.Context:
    env = {key: value for key, value in os.environ.items() if key != "STOCK_DESK_DB_PATH"}
    return one_click.Context(
        backend_dir=backend,
        backup_root=tmp_path / "home" / "stock-desk-backups",
        env=env,
        is_running=lambda: False,
        now=NOW,
    )


def snapshot(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


# --- the whole flow ----------------------------------------------------------------------


@pytest.fixture
def wal_only_line(backend: Path) -> Iterator[None]:
    """A buy line that exists only in the WAL, as after a product that did not checkpoint."""
    with closing(sqlite3.connect(backend / "data" / "stock-desk.db")) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        with conn:
            conn.execute(ADD_LINE)
        yield


@pytest.mark.usefixtures("wal_only_line")
def test_completed_run_counts_the_wal_keeps_the_backup_and_deletes_the_copy(
    context: one_click.Context, backend: Path, work_root: Path
) -> None:
    data = backend / "data"
    before = snapshot(data)
    assert before["stock-desk.db-wal"]

    completed, text = one_click.run_flow(context)

    assert completed
    assert "共 1 張" in text
    assert "\n結果：" in text
    assert text.endswith(f"\n\n備份位置：您的使用者資料夾裡的 stock-desk-backups\\{STAMP}")
    assert str(context.backup_root) not in text
    backup = context.backup_root / STAMP
    assert snapshot(backup) == {name: raw for name, raw in before.items() if name != ".env"}
    assert {"stock-desk.db", "stock-desk.db-wal", "stock-desk.db-shm"} <= set(snapshot(backup))
    assert snapshot(data) == before
    assert list(work_root.iterdir()) == []


def test_an_older_backup_is_never_overwritten(context: one_click.Context) -> None:
    old = context.backup_root / STAMP
    old.mkdir(parents=True)
    (old / "stock-desk.db").write_bytes(b"older backup")

    completed, text = one_click.run_flow(context)

    assert completed
    assert text.endswith(f"{STAMP}-2")
    assert snapshot(old) == {"stock-desk.db": b"older backup"}


# --- a failed step stops the flow ---------------------------------------------------------

STEPS = (
    "ensure_not_running",
    "find_ledger",
    "back_up",
    "copy_ledger",
    "take_result",
    "delete_copy",
)


@pytest.mark.parametrize("failing", STEPS)
def test_a_failed_step_runs_nothing_after_it_and_changes_no_original(
    failing: str,
    context: one_click.Context,
    backend: Path,
    work_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = snapshot(backend / "data")
    called: list[str] = []

    def spy(name: str) -> None:
        real = getattr(one_click, name)

        def run(*args: Any) -> Any:
            called.append(name)
            if name == failing:
                raise OSError("C:\\Users\\someone\\secret")
            return real(*args)

        monkeypatch.setattr(one_click, name, run)

    for step in STEPS:
        spy(step)

    assert one_click.run_flow(context) == FAILED

    expected = list(STEPS[: STEPS.index(failing) + 1])
    # The working copy is removed even when making it or reading it failed.
    if failing in ("copy_ledger", "take_result"):
        expected.append("delete_copy")
    assert called == expected
    assert snapshot(backend / "data") == before
    if failing != "delete_copy":
        assert list(work_root.iterdir()) == []


def stops_before_backup(context: one_click.Context) -> None:
    assert one_click.run_flow(context) == FAILED
    assert not context.backup_root.exists()


def test_product_running_stops(context: one_click.Context) -> None:
    stops_before_backup(replace(context, is_running=lambda: True))


def test_a_check_that_cannot_tell_stops(context: one_click.Context) -> None:
    def cannot_tell() -> bool:
        raise FileNotFoundError("powershell")

    stops_before_backup(replace(context, is_running=cannot_tell))


def test_missing_ledger_stops(context: one_click.Context, backend: Path) -> None:
    (backend / "data" / "stock-desk.db").unlink()
    stops_before_backup(context)


@pytest.mark.parametrize("value", ["elsewhere.db", "./data/demo.db", ":memory:"])
def test_environment_naming_another_place_stops(value: str, context: one_click.Context) -> None:
    stops_before_backup(replace(context, env={**context.env, "STOCK_DESK_DB_PATH": value}))


@pytest.mark.parametrize("value", ["", "./data/stock-desk.db"])
def test_environment_naming_the_default_ledger_goes_on(
    value: str, context: one_click.Context
) -> None:
    completed, _ = one_click.run_flow(
        replace(context, env={**context.env, "STOCK_DESK_DB_PATH": value})
    )
    assert completed


def test_a_rollback_journal_stops(context: one_click.Context, backend: Path) -> None:
    (backend / "data" / "stock-desk.db-journal").write_bytes(b"x")
    stops_before_backup(context)


def test_backup_inside_the_repository_stops(context: one_click.Context, tmp_path: Path) -> None:
    inside = tmp_path / "repo" / "backups"
    stops_before_backup(replace(context, backup_root=inside))


@pytest.mark.parametrize("changed", ["backup", "source"])
def test_a_backup_that_does_not_match_stops_before_the_copy(
    changed: str,
    context: one_click.Context,
    backend: Path,
    work_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = shutil.copytree

    def copy_then_change(source: Path, target: Path, **options: Any) -> Any:
        done = real(source, target, **options)
        folder = target if changed == "backup" else source
        (folder / "other.db").write_bytes(b"changed")
        return done

    monkeypatch.setattr(shutil, "copytree", copy_then_change)
    assert one_click.run_flow(context) == FAILED
    assert list(work_root.iterdir()) == []


@pytest.mark.parametrize(
    ("returncode", "stdout"),
    [(1, NOT_COMPLETED_TEXT), (3, NOT_COMPLETED_TEXT), (1, ""), (0, ""), (0, "1,234")],
)
def test_a_tool_that_did_not_complete_shows_the_sentence_once_and_no_numbers(
    returncode: int,
    stdout: str,
    context: one_click.Context,
    work_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def tool(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess([], returncode, stdout.encode("utf-8"), b"")

    monkeypatch.setattr(subprocess, "run", tool)
    assert one_click.run_flow(context) == FAILED
    assert list(work_root.iterdir()) == []
    assert (context.backup_root / STAMP / "stock-desk.db").is_file()


def test_an_unreadable_ledger_keeps_the_backup(
    context: one_click.Context, backend: Path, work_root: Path
) -> None:
    (backend / "data" / "stock-desk.db").write_bytes(b"not a database")
    assert one_click.run_flow(context) == FAILED
    assert (context.backup_root / STAMP / "stock-desk.db").read_bytes() == b"not a database"
    assert list(work_root.iterdir()) == []


# --- the running-product check ------------------------------------------------------------


def test_a_listening_port_is_seen() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert one_click.port_in_use(port)
    assert not one_click.port_in_use(port)


@pytest.mark.parametrize(
    ("ports", "processes", "running"),
    [((), 0, False), ((8000,), 0, True), ((3000,), 0, True), ((), 1, True)],
)
def test_ports_and_processes_both_count(
    ports: tuple[int, ...], processes: int, running: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(one_click, "port_in_use", lambda port: port in ports)
    monkeypatch.setattr(one_click, "product_processes", lambda: processes)
    assert one_click.product_is_running() is running


# --- the two entry files ------------------------------------------------------------------


@pytest.fixture
def installed(tmp_path: Path) -> Path:
    """A copy of the tool in a checkout that has no ledger; returns the entry script."""
    scripts = tmp_path / "other" / "apps" / "stock-desk" / "backend" / "scripts"
    shutil.copytree(TOOL_DIR, scripts / "adr0049_inventory")
    shutil.copyfile(TOOL_DIR.parent / "__init__.py", scripts / "__init__.py")
    return scripts / "adr0049_inventory" / "one_click_start.py"


def start(entry: Path) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-I", "-B", str(entry)], capture_output=True, timeout=120
    )


def test_entry_prints_the_sentence_when_the_flow_fails(installed: Path) -> None:
    done = start(installed)
    assert done.returncode == 10
    assert done.stdout.decode("utf-8").splitlines() == [NOT_COMPLETED_TEXT]
    assert done.stderr == b""


def test_entry_prints_the_sentence_when_the_flow_cannot_be_loaded(installed: Path) -> None:
    installed.with_name("one_click.py").write_text("raise RuntimeError\n", encoding="utf-8")
    done = start(installed)
    assert done.returncode == 10
    assert done.stdout.decode("utf-8").splitlines() == [NOT_COMPLETED_TEXT]


def test_entry_leaves_it_to_the_batch_file_without_the_sentence(installed: Path) -> None:
    installed.with_name("result_text.py").unlink()
    done = start(installed)
    assert (done.returncode, done.stdout) == (1, b"")


def test_batch_file_is_ascii_with_crlf_and_only_starts_the_entry() -> None:
    raw = BAT_PATH.read_bytes()
    assert raw.isascii()
    assert raw.count(b"\r\n") == raw.count(b"\n")
    lines = [
        line.strip()
        for line in raw.decode("ascii").splitlines()
        if line.strip() and not line.startswith("REM ")
    ]
    commands = " ".join(lines).casefold()
    for forbidden in ("git", "uv ", "dev-up", "npm", "curl", "powershell", ".env ", "call "):
        assert forbidden not in commands
    assert '"%PY%" -I -B "%~dp0one_click_start.py" 2>nul' in lines
    assert lines[-2:] == ["pause", "exit /b %RC%"]
    assert [line for line in lines if line.startswith("echo [")] == [
        "echo [ERROR] Cannot run the inventory - do not update or open stock-desk, "
        "send a screenshot to Claude"
    ]
