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

TOOL_DIR = Path(one_click.__file__).parent
BAT_PATH = TOOL_DIR.parent / "stock-desk-inventory.bat"

# Typed out again from the risk officer's final texts 1 and 5 (RC-2320 file) on purpose.
NOT_COMPLETED = "結果：請先停在這裡，不要更新，不要打開產品，也不要再執行一次，把這一行告訴我們。原因：盤點工具沒有正常完成。"  # noqa: E501
NOT_COMPLETED_CODE = "結果：請先停在這裡，不要更新，不要打開產品，也不要再執行一次，把這一行告訴我們。原因：盤點工具沒有正常完成（查詢碼 {}）。"  # noqa: E501
WORKING = "正在備份和盤點，請不要關掉這個視窗。"
BACKUP_DONE = "備份完成，放在「{}」。裡面有您的持股與現金，請留著，不要傳給任何人。"
NOT_DELETED = "盤點用的複本沒有刪除成功。裡面有您的持股與現金，請告訴我們，不要傳給任何人。"
CLOSE = "看完之後可以關掉這個視窗。"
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
        say=lambda text: None,
    )


def run(context: one_click.Context) -> tuple[bool, list[str]]:
    shown: list[str] = []
    completed = one_click.run_flow(replace(context, say=shown.append))
    return completed, shown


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

    completed, shown = run(context)

    assert completed
    assert shown[:2] == [WORKING, BACKUP_DONE.format(STAMP)]
    assert len(shown) == 3
    assert "共 1 張" in shown[2]
    assert shown[2].splitlines()[-1].startswith("結果：可以照步驟繼續。")
    assert str(context.backup_root) not in "".join(shown)
    backup = context.backup_root / STAMP
    assert snapshot(backup) == {name: raw for name, raw in before.items() if name != ".env"}
    assert {"stock-desk.db", "stock-desk.db-wal", "stock-desk.db-shm"} <= set(snapshot(backup))
    assert snapshot(data) == before
    assert list(work_root.iterdir()) == []


def test_an_older_backup_is_never_overwritten(context: one_click.Context) -> None:
    old = context.backup_root / STAMP
    old.mkdir(parents=True)
    (old / "stock-desk.db").write_bytes(b"older backup")

    completed, shown = run(context)

    assert completed
    assert shown[1] == BACKUP_DONE.format(f"{STAMP}-2")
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


@pytest.mark.parametrize(
    ("failing", "code"),
    list(zip(STEPS, ["E02", "E03", "E07", "E09", "E10", "E11"], strict=True)),
)
def test_a_failed_step_runs_nothing_after_it_and_changes_no_original(
    failing: str,
    code: str,
    context: one_click.Context,
    backend: Path,
    work_root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = snapshot(backend / "data")
    called: list[str] = []

    def spy(name: str) -> None:
        real = getattr(one_click, name)

        def spied(*args: Any) -> Any:
            called.append(name)
            if name == failing:
                raise OSError("C:\\Users\\someone\\secret")
            return real(*args)

        monkeypatch.setattr(one_click, name, spied)

    for step in STEPS:
        spy(step)

    completed, shown = run(context)

    assert not completed
    backed_up = STEPS.index(failing) > STEPS.index("back_up")
    assert shown == [
        WORKING,
        *([BACKUP_DONE.format(STAMP)] if backed_up else []),
        *([NOT_DELETED] if failing == "delete_copy" else []),
        NOT_COMPLETED_CODE.format(code),
    ]
    expected = list(STEPS[: STEPS.index(failing) + 1])
    # The working copy is removed even when making it or reading it failed.
    if failing in ("copy_ledger", "take_result"):
        expected.append("delete_copy")
    assert called == expected
    assert snapshot(backend / "data") == before
    if failing != "delete_copy":
        assert list(work_root.iterdir()) == []


def stops_before_backup(context: one_click.Context, code: str) -> None:
    assert run(context) == (False, [WORKING, NOT_COMPLETED_CODE.format(code)])
    assert not context.backup_root.exists()


def test_product_running_stops(context: one_click.Context) -> None:
    stops_before_backup(replace(context, is_running=lambda: True), "E01")


def test_a_check_that_cannot_tell_stops(context: one_click.Context) -> None:
    def cannot_tell() -> bool:
        raise FileNotFoundError("powershell")

    stops_before_backup(replace(context, is_running=cannot_tell), "E02")


def test_missing_ledger_stops(context: one_click.Context, backend: Path) -> None:
    (backend / "data" / "stock-desk.db").unlink()
    stops_before_backup(context, "E03")


@pytest.mark.parametrize("value", ["elsewhere.db", "./data/demo.db", ":memory:"])
def test_environment_naming_another_place_stops(value: str, context: one_click.Context) -> None:
    stops_before_backup(replace(context, env={**context.env, "STOCK_DESK_DB_PATH": value}), "E04")


@pytest.mark.parametrize("value", ["", "./data/stock-desk.db"])
def test_environment_naming_the_default_ledger_goes_on(
    value: str, context: one_click.Context
) -> None:
    completed, _ = run(replace(context, env={**context.env, "STOCK_DESK_DB_PATH": value}))
    assert completed


def test_a_rollback_journal_stops(context: one_click.Context, backend: Path) -> None:
    (backend / "data" / "stock-desk.db-journal").write_bytes(b"x")
    stops_before_backup(context, "E05")


def test_backup_inside_the_repository_stops(context: one_click.Context, tmp_path: Path) -> None:
    inside = tmp_path / "repo" / "backups"
    stops_before_backup(replace(context, backup_root=inside), "E06")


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
    assert run(context) == (False, [WORKING, NOT_COMPLETED_CODE.format("E08")])
    assert list(work_root.iterdir()) == []


@pytest.mark.parametrize(
    ("returncode", "stdout"),
    [(1, NOT_COMPLETED), (3, NOT_COMPLETED), (1, ""), (0, ""), (0, "1,234")],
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
    assert run(context) == (
        False,
        [WORKING, BACKUP_DONE.format(STAMP), NOT_COMPLETED_CODE.format("E10")],
    )
    assert list(work_root.iterdir()) == []
    assert (context.backup_root / STAMP / "stock-desk.db").is_file()


def test_an_unreadable_ledger_keeps_the_backup(
    context: one_click.Context, backend: Path, work_root: Path
) -> None:
    (backend / "data" / "stock-desk.db").write_bytes(b"not a database")
    assert run(context)[1][-1] == NOT_COMPLETED_CODE.format("E10")
    assert (context.backup_root / STAMP / "stock-desk.db").read_bytes() == b"not a database"
    assert list(work_root.iterdir()) == []


def test_a_copy_that_cannot_be_deleted_keeps_the_earlier_code(
    context: one_click.Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*args: Any) -> None:
        raise OSError("locked")

    monkeypatch.setattr(one_click, "take_result", fails)
    monkeypatch.setattr(one_click, "delete_copy", fails)
    completed, shown = run(context)
    assert not completed
    assert shown[-2:] == [NOT_DELETED, NOT_COMPLETED_CODE.format("E10")]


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
    lines = done.stdout.decode("utf-8").splitlines()
    # Which check stops depends on the computer running the test (E01, E02 or E03).
    assert lines[0] == WORKING
    assert lines[1] in {NOT_COMPLETED_CODE.format(code) for code in ("E01", "E02", "E03")}
    assert lines[2:] == [CLOSE]
    assert done.stderr == b""


def test_entry_prints_the_sentence_when_the_flow_cannot_be_loaded(installed: Path) -> None:
    installed.with_name("one_click.py").write_text("raise RuntimeError\n", encoding="utf-8")
    done = start(installed)
    assert done.returncode == 10
    assert done.stdout.decode("utf-8").splitlines() == [NOT_COMPLETED, CLOSE]


def test_entry_leaves_it_to_the_batch_file_without_the_sentence(installed: Path) -> None:
    installed.with_name("result_text.py").unlink()
    done = start(installed)
    assert (done.returncode, done.stdout) == (1, b"")


def test_batch_file_is_ascii_with_crlf_and_only_starts_the_entry() -> None:
    raw = BAT_PATH.read_bytes()
    assert raw.isascii()
    assert raw.count(b"\r\n") == raw.count(b"\n")
    # The CEO looks for this file by name: no internal code in it or in its folder.
    shown_path = f"{BAT_PATH.parent.name}/{BAT_PATH.name}".casefold()
    assert not any(part in shown_path for part in ("adr", "rc-"))
    assert not any(character.isdigit() for character in shown_path)
    lines = [
        line.strip()
        for line in raw.decode("ascii").splitlines()
        if line.strip() and not line.startswith("REM ")
    ]
    commands = " ".join(lines).casefold()
    for forbidden in (
        "git", "uv ", "dev-up", "npm", "curl", "powershell", ".env ", "call ",
        "title", "runas", "schtasks", "taskkill",
    ):  # fmt: skip
        assert forbidden not in commands
    assert '"%PY%" -I -B one_click_start.py 2>nul' in lines
    assert lines[-2:] == ["pause >nul", "exit /b %RC%"]
    assert [line for line in lines if line.startswith("echo ") and line != "echo off"] == [
        "echo [STOP] Inventory did not start. Do not update or open the product. "
        "Please send a screenshot of this window to Claude."
    ]
