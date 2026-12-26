"""The one-click inventory flow that ``stock-desk-inventory.bat`` starts (RC-2307, PR-0).

The order is fixed and every step raises on failure, so nothing after a failed step runs:

1. the product must not be running (nothing is closed for the user);
2. the ledger must be at its default place;
3. the whole ``data`` folder is backed up outside the repository and verified;
4. a renamed working copy is made from that backup;
5. ``run_inventory.py <copy> --result`` is run on it;
6. the working copy is deleted (the backup is kept);
7. only then is the result shown, so a failure in any step shows no numbers.

The one thing that still happens after a failure is removing the working copy made by this run.
The original ``data`` folder is only ever read and copied. Every Chinese sentence shown is a
constant of ``result_text``. Standard library only: no app import, no git, no network (the port
check connects to this computer only), nothing installed, no environment file read or copied.

This folder has no ``__init__.py`` on purpose: ``tests/test_import_graph.py`` allows only
``replay_eval`` as a sub-package of ``scripts``, and the imports below work without one.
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
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from scripts.adr0049_inventory.result_text import (
    BACKUP_DONE_LINE,
    COPY_NOT_DELETED_LINE,
    NOT_COMPLETED_CODE_TEXT,
    WORKING_LINE,
)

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

RESULT_PREFIX: Final = "結果："

#: Lookup codes shown with the "did not complete" sentence; README.md explains them. A code
#: says which step stopped and nothing else.
CODE_PRODUCT_RUNNING: Final = "E01"
CODE_CANNOT_CHECK_RUNNING: Final = "E02"
CODE_LEDGER_NOT_FOUND: Final = "E03"
CODE_LEDGER_ELSEWHERE: Final = "E04"
CODE_UNEXPECTED_JOURNAL: Final = "E05"
CODE_BACKUP_INSIDE_REPOSITORY: Final = "E06"
CODE_BACKUP_FAILED: Final = "E07"
CODE_BACKUP_DIFFERS: Final = "E08"
CODE_COPY_FAILED: Final = "E09"
CODE_TOOL_DID_NOT_COMPLETE: Final = "E10"
CODE_COPY_NOT_DELETED: Final = "E11"
CODE_OTHER: Final = "E99"


class StepFailed(Exception):
    """A step did not complete; only its lookup code is ever shown."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@contextmanager
def coded(code: str) -> Iterator[None]:
    """Give ``code`` to any error of the enclosed step that has none of its own."""
    try:
        yield
    except StepFailed:
        raise
    except Exception as exc:
        raise StepFailed(code) from exc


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
    #: Shows one line to the user at once.
    say: Callable[[str], None]


def say_line(text: str) -> None:
    print(text, flush=True)


def default_context() -> Context:
    return Context(
        backend_dir=BACKEND_DIR,
        backup_root=Path.home() / BACKUP_ROOT_NAME,
        env=dict(os.environ),
        is_running=product_is_running,
        now=datetime.now().astimezone(),
        say=say_line,
    )


def ensure_not_running(context: Context) -> None:
    if context.is_running():
        raise StepFailed(CODE_PRODUCT_RUNNING)


# --- step 2: the ledger is where the product keeps it by default ---------------------------


def find_ledger(context: Context) -> Path:
    ledger = context.backend_dir / "data" / LEDGER_NAME
    if not ledger.is_file():
        raise StepFailed(CODE_LEDGER_NOT_FOUND)
    configured = context.env.get(DB_PATH_ENV_VAR)
    # A relative value is resolved from the backend directory, where dev-up starts the app.
    if configured and (context.backend_dir / configured).resolve() != ledger.resolve():
        raise StepFailed(CODE_LEDGER_ELSEWHERE)
    # The product uses WAL; a rollback journal would not travel with the renamed copy.
    if ledger.with_name(f"{LEDGER_NAME}-journal").exists():
        raise StepFailed(CODE_UNEXPECTED_JOURNAL)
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
    raise StepFailed(CODE_BACKUP_FAILED)


def back_up(context: Context, ledger: Path) -> Path:
    """Copy the data folder into a new folder outside the repository, and verify it."""
    repo_root = context.backend_dir.resolve().parents[2]
    if context.backup_root.resolve().is_relative_to(repo_root):
        raise StepFailed(CODE_BACKUP_INSIDE_REPOSITORY)
    source = ledger.parent
    before = manifest(source)
    folder = _new_folder(context.backup_root, context.now.strftime("%Y%m%d-%H%M%S"))
    shutil.copytree(
        source, folder, ignore=shutil.ignore_patterns(SKIPPED_PATTERN), dirs_exist_ok=True
    )
    # The second reading of the source catches anything that wrote during the copy.
    if manifest(folder) != before or manifest(source) != before:
        raise StepFailed(CODE_BACKUP_DIFFERS)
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
            raise StepFailed(CODE_COPY_FAILED)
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
        raise StepFailed(CODE_TOOL_DID_NOT_COMPLETE)
    lines = done.stdout.decode("utf-8").strip().splitlines()
    if not lines or not lines[-1].startswith(RESULT_PREFIX):
        raise StepFailed(CODE_TOOL_DID_NOT_COMPLETE)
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
    """The inventory's text; raises ``StepFailed`` (with a lookup code) at the first failure."""
    with coded(CODE_CANNOT_CHECK_RUNNING):
        ensure_not_running(context)
    with coded(CODE_LEDGER_NOT_FOUND):
        ledger = find_ledger(context)
    with coded(CODE_BACKUP_FAILED):
        backup = back_up(context, ledger)
    context.say(BACKUP_DONE_LINE.format(folder=backup.name))
    with coded(CODE_COPY_FAILED):
        work_dir = Path(tempfile.mkdtemp(prefix=WORK_DIR_PREFIX))
    failed = True
    try:
        with coded(CODE_COPY_FAILED):
            copy = copy_ledger(backup, work_dir)
        with coded(CODE_TOOL_DID_NOT_COMPLETE):
            text = take_result(context, copy)
        failed = False
    finally:
        try:
            delete_copy(work_dir)
        except Exception as exc:
            context.say(COPY_NOT_DELETED_LINE)
            if not failed:  # otherwise the earlier step's code says more
                raise StepFailed(CODE_COPY_NOT_DELETED) from exc
    return text


def run_flow(context: Context) -> bool:
    """Run the steps, show everything through ``context.say``; whether they all completed."""
    context.say(WORKING_LINE)
    try:
        text = run_steps(context)
    except StepFailed as exc:
        context.say(NOT_COMPLETED_CODE_TEXT.format(code=exc.code))
        return False
    except BaseException:  # also Ctrl+C: never show a detail, a path or a traceback
        context.say(NOT_COMPLETED_CODE_TEXT.format(code=CODE_OTHER))
        return False
    context.say(text)
    return True
