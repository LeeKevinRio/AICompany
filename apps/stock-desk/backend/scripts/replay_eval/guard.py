"""Runtime guards: no secrets, no databases, no 3/5-day direction rules.

The replay must never read ``.env*`` files or SQLite databases, and must never
touch the TAIEX 3/5-day direction rule files (RC-130). ``install_guard``
patches ``open`` / ``io.open`` / ``sqlite3.connect`` so any such attempt raises
:class:`GuardViolation` instead of silently succeeding. It must be installed
before ``app`` is imported (``run.py`` does this first thing).

``forbidden_modules_loaded`` is the second half of the RC-130 check: after a
run, no ``app.forecast`` / ``app.outlook`` module may be present in
``sys.modules``.

Boundary (qa L4): this is a best-effort guard that matches file *names* only.
References bound before installation (``from io import open``), ``os.open``
and ``sqlite3.dbapi2.connect`` are not intercepted. The enforcing check for
RC-130 is the ``sys.modules`` scan, which ``run.py`` turns into a gate.
"""

from __future__ import annotations

import builtins
import io
import os
import sqlite3
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

#: File names the tool must never open (RC-130: the 3/5-day direction rules).
FORBIDDEN_RULE_FILES = frozenset({"h3.yaml", "h5.yaml"})
#: Module prefixes that must not be loaded at the end of a run (RC-130).
FORBIDDEN_MODULE_PREFIXES = ("app.forecast", "app.outlook")


class GuardViolation(RuntimeError):
    """An attempt to open a file the replay must not touch."""


def check_path(file: object) -> None:
    """Raise :class:`GuardViolation` when ``file`` names a forbidden file."""
    if not isinstance(file, str | bytes | os.PathLike):  # e.g. an open file descriptor
        return
    name = os.path.basename(os.fsdecode(os.fspath(file)))
    if name.startswith(".env") or name.endswith(".db") or name in FORBIDDEN_RULE_FILES:
        raise GuardViolation(f"blocked open of {file!r}")


def install_guard() -> Callable[[], None]:
    """Patch the open functions; return a callable that restores the originals."""
    original_open = builtins.open
    original_io_open = io.open
    original_connect = sqlite3.connect

    def guarded_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        check_path(file)
        return original_open(file, *args, **kwargs)

    def guarded_io_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        check_path(file)
        return original_io_open(file, *args, **kwargs)

    def guarded_connect(database: Any, *args: Any, **kwargs: Any) -> Any:
        check_path(database)
        raise GuardViolation(f"blocked sqlite3.connect({database!r})")

    builtins.open = guarded_open
    io.open = guarded_io_open
    sqlite3.connect = guarded_connect

    def uninstall() -> None:
        builtins.open = original_open
        io.open = original_io_open
        sqlite3.connect = original_connect

    return uninstall


@contextmanager
def guarded() -> Iterator[None]:
    """Context manager form of :func:`install_guard` (used by the tests)."""
    uninstall = install_guard()
    try:
        yield
    finally:
        uninstall()


def forbidden_modules_loaded() -> list[str]:
    """Names in ``sys.modules`` that RC-130 forbids (empty when clean)."""
    return sorted(m for m in sys.modules if m.startswith(FORBIDDEN_MODULE_PREFIXES))
