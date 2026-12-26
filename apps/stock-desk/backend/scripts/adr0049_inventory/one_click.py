"""The one-click inventory flow that ``inventory.bat`` starts (RC-2307, PR-0).

The order is fixed and every step raises on failure, so nothing after a failed step runs:

1. the product must not be running;
2. the ledger must be at its default place;
3. the whole ``data`` folder is backed up outside the repository and verified;
4. a renamed working copy is made from that backup;
5. ``run_inventory.py <copy> --result`` is run on it;
6. the working copy is deleted (the backup is kept);
7. only then is the result shown, so a failure in any step shows no numbers.

Any failure shows ``result_text.NOT_COMPLETED_TEXT`` and nothing else. The original files are
only ever read. Standard library only: no app import, no git, no network (the port check
connects to this computer only), nothing installed, no environment file read or copied.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from scripts.adr0049_inventory.result_text import NOT_COMPLETED_TEXT

BACKEND_DIR: Final = Path(__file__).resolve().parents[2]
RUNNER_PATH: Final = Path(__file__).resolve().with_name("run_inventory.py")

LEDGER_NAME: Final = "stock-desk.db"
COPY_NAME: Final = "inventory-copy.db"
DB_PATH_ENV_VAR: Final = "STOCK_DESK_DB_PATH"
BACKUP_ROOT_NAME: Final = "stock-desk-backups"
WORK_DIR_PREFIX: Final = "stock-desk-inventory-"
#: Never read, so never part of a backup.
SKIPPED_PATTERN: Final = ".env*"

#: Backend and frontend, as started by ``dev-up.bat``.
PRODUCT_PORTS: Final = (8000, 3000)
#: The scheduler listens on no port, so it is found by its command line, like dev-up does.
PROCESS_QUERY: Final = (
    "$ErrorActionPreference='Stop'; "
    "@(Get-CimInstance Win32_Process | Where-Object { "
    "($_.Name -like 'python*' -or $_.Name -like 'uv*') -and "
    "($_.CommandLine -like '*app.scheduler*' -or $_.CommandLine -like '*app.main:app*') "
    "}).Count"
)

#: Shown to the CEO after a completed inventory. The folder only, never the full path.
BACKUP_LINE: Final = "備份位置：您的使用者資料夾裡的 stock-desk-backups\\{folder}"
RESULT_PREFIX: Final = "結果："


class StepFailed(Exception):
    """A step did not complete; no detail is ever shown."""


# --- step 1: the product is not running ---------------------------------------------------


def port_in_use(port: int) -> bool:
    """Whether something on this computer accepts connections on ``port``."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.settimeout(3)
                if sock.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            if family == socket.AF_INET:
                raise
    return False


def product_processes() -> int:
    """How many backend or scheduler processes run (Windows). Raises when it cannot tell."""
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", PROCESS_QUERY],
        capture_output=True,
        check=True,
        timeout=60,
    )
    return int(done.stdout.strip())


def product_is_running() -> bool:
    return any(port_in_use(port) for port in PRODUCT_PORTS) or product_processes() > 0


# --- the flow's surroundings --------------------------------------------------------------


@dataclass(frozen=True)
class Context:
    """Everything the flow takes from the computer, so tests can replace it."""

    backend_dir: Path
    backup_root: Path
    env: Mapping[str, str]
    is_running: Callable[[], bool]
    now: datetime


def default_context() -> Context:
    return Context(
        backend_dir=BACKEND_DIR,
        backup_root=Path.home() / BACKUP_ROOT_NAME,
        env=dict(os.environ),
        is_running=product_is_running,
        now=datetime.now().astimezone(),
    )


def ensure_not_running(context: Context) -> None:
    if context.is_running():
        raise StepFailed("product_running")


# --- step 2: the ledger is where the product keeps it by default ---------------------------


def find_ledger(context: Context) -> Path:
    ledger = context.backend_dir / "data" / LEDGER_NAME
    if not ledger.is_file():
        raise StepFailed("ledger_not_found")
    configured = context.env.get(DB_PATH_ENV_VAR)
    # A relative value is resolved from the backend directory, where dev-up starts the app.
    if configured and (context.backend_dir / configured).resolve() != ledger.resolve():
        raise StepFailed("ledger_elsewhere")
    # The product uses WAL; a rollback journal would not travel with the renamed copy.
    if ledger.with_name(f"{LEDGER_NAME}-journal").exists():
        raise StepFailed("unexpected_journal")
    return ledger


# --- step 3: back up the whole data folder -------------------------------------------------


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def manifest(folder: Path) -> dict[str, str]:
    """Relative name -> digest of every file in ``folder`` that belongs in a backup."""
    found = {}
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder)
        if any(part.casefold().startswith(".env") for part in relative.parts):
            continue
        if path.is_file():
            found[relative.as_posix()] = _digest(path)
    return found


def _new_folder(root: Path, stamp: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for number in range(1, 100):
        folder = root / (stamp if number == 1 else f"{stamp}-{number}")
        try:
            folder.mkdir()
        except FileExistsError:
            continue
        return folder
    raise StepFailed("no_free_backup_folder")


def back_up(context: Context, ledger: Path) -> Path:
    """Copy the data folder into a new folder outside the repository, and verify it."""
    repo_root = context.backend_dir.resolve().parents[2]
    if context.backup_root.resolve().is_relative_to(repo_root):
        raise StepFailed("backup_inside_repository")
    source = ledger.parent
    before = manifest(source)
    folder = _new_folder(context.backup_root, context.now.strftime("%Y%m%d-%H%M%S"))
    shutil.copytree(
        source, folder, ignore=shutil.ignore_patterns(SKIPPED_PATTERN), dirs_exist_ok=True
    )
    # The second reading of the source catches anything that wrote during the copy.
    if manifest(folder) != before or manifest(source) != before:
        raise StepFailed("backup_differs")
    return folder


# --- steps 4 to 6: the working copy --------------------------------------------------------


def copy_ledger(backup: Path, work_dir: Path) -> Path:
    """The ledger (and its WAL, if any) from the backup, renamed so the tool accepts it.

    ``-shm`` is only an index SQLite rebuilds, so it is not needed here.
    """
    for suffix in ("", "-wal"):
        source = backup / f"{LEDGER_NAME}{suffix}"
        if suffix and not source.exists():
            continue
        target = work_dir / f"{COPY_NAME}{suffix}"
        shutil.copyfile(source, target)
        if _digest(target) != _digest(source):
            raise StepFailed("copy_differs")
    return work_dir / COPY_NAME


def take_result(context: Context, copy: Path) -> str:
    """The inventory tool's Chinese text; anything but a completed run is a failure."""
    done = subprocess.run(
        [sys.executable, "-I", "-B", str(RUNNER_PATH), str(copy), "--result"],
        capture_output=True,
        cwd=copy.parent,
        env=dict(context.env),
        timeout=600,
    )
    if done.returncode != 0:
        raise StepFailed("tool_did_not_complete")
    lines = done.stdout.decode("utf-8").strip().splitlines()
    if not lines or not lines[-1].startswith(RESULT_PREFIX):
        raise StepFailed("tool_output_unexpected")
    return "\n".join(lines)


def delete_copy(work_dir: Path) -> None:
    """Remove the working copy; a virus scanner may hold a file open for a moment."""
    for _ in range(4):
        try:
            shutil.rmtree(work_dir)
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(work_dir)


# --- the flow -----------------------------------------------------------------------------


def run_steps(context: Context) -> str:
    ensure_not_running(context)
    ledger = find_ledger(context)
    backup = back_up(context, ledger)
    work_dir = Path(tempfile.mkdtemp(prefix=WORK_DIR_PREFIX))
    try:
        text = take_result(context, copy_ledger(backup, work_dir))
    finally:
        delete_copy(work_dir)
    return f"{text}\n\n{BACKUP_LINE.format(folder=backup.name)}"


def run_flow(context: Context) -> tuple[bool, str]:
    """Whether the inventory completed, and the only text to show."""
    try:
        return True, run_steps(context)
    except BaseException:  # also Ctrl+C: never show a detail, a path or a traceback
        return False, NOT_COMPLETED_TEXT
