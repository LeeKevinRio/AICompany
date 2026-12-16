"""Replay tool guards and boundaries: T10, T12, constraints C1 and C2.

* T10: opening ``.env*`` or ``*.db`` (or connecting SQLite) raises while the
  guard is installed.
* T12: the 3/5-day direction rule files cannot be opened, the tool's import
  graph never reaches ``app.forecast`` / ``app.outlook``, and a fresh process
  that imports and runs the replay has none of them in ``sys.modules``.
* C1: nothing under ``app/`` imports ``scripts``.
* C2: only ``replay_*``, ``checks`` and ``paths`` import ``app``; ``stats``,
  ``compare`` and ``report`` reach no ``app`` module, even through siblings.
"""

from __future__ import annotations

import ast
import builtins
import io
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.replay_eval import guard
from tests.import_graph import reachable_app_modules

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "scripts" / "replay_eval"
APP_IMPORTERS = {"replay_advice", "checks", "paths"}
ANALYSIS = ("stats", "compare", "report")


def _imports(path: Path) -> set[str]:
    return _imports_of(path.read_text(encoding="utf-8"), path.name)


def _imports_of(source: str, name: str = "<source>") -> set[str]:
    """Absolute imports of ``source``; a relative import fails the test (qa note 3).

    The package uses absolute imports only, so the C1 / C2 / T12 scans never have
    to resolve ``from . import x`` -- and cannot be bypassed by one.
    """
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                pytest.fail(f"{name}: relative import (level {node.level}) is not allowed")
            if node.module:
                found.add(node.module)
                found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def _module_files() -> dict[str, Path]:
    return {p.stem: p for p in PACKAGE.glob("*.py") if p.stem != "__init__"}


def _all_package_files() -> list[Path]:
    """Every source and template file of the package, ``__init__.py`` included."""
    return sorted(PACKAGE.glob("*.py")) + sorted((PACKAGE / "templates").glob("*.txt"))


def test_t10_guard_blocks_env_and_databases(tmp_path: Path) -> None:
    ok = tmp_path / "fine.txt"
    ok.write_text("x", encoding="utf-8")
    original = builtins.open
    with guard.guarded():
        assert ok.read_text(encoding="utf-8") == "x"
        for name in (".env", ".env.local", "x.db"):
            with pytest.raises(guard.GuardViolation):
                open(tmp_path / name)  # noqa: SIM115
            with pytest.raises(guard.GuardViolation):
                (tmp_path / name).read_text(encoding="utf-8")
            with pytest.raises(guard.GuardViolation):
                io.open(str(tmp_path / name))  # noqa: SIM115, UP020
        with pytest.raises(guard.GuardViolation):
            sqlite3.connect(tmp_path / "x.db")
        with pytest.raises(guard.GuardViolation):
            sqlite3.connect(":memory:")  # the replay never needs a database
    assert builtins.open is original


def test_t12_direction_rule_files_cannot_be_opened(tmp_path: Path) -> None:
    for name in ("h3.yaml", "h5.yaml"):
        with guard.guarded(), pytest.raises(guard.GuardViolation):
            (tmp_path / name).read_text(encoding="utf-8")


def test_t12_import_graph_never_reaches_direction_rules() -> None:
    roots: set[str] = set()
    for path in _module_files().values():
        roots |= {m for m in _imports(path) if m == "app" or m.startswith("app.")}
    assert roots, "the replay must import the product somewhere"
    reached = reachable_app_modules(tuple(sorted(roots)))
    bad = sorted(m for m in reached | roots if m.startswith(guard.FORBIDDEN_MODULE_PREFIXES))
    assert bad == []


def test_t12_fresh_process_loads_no_direction_modules() -> None:
    code = (
        "from scripts.replay_eval import guard\n"
        "u = guard.install_guard()\n"
        "from scripts.replay_eval import run, checks, compare, report, paths\n"
        "from scripts.replay_eval import replay_advice as ra\n"
        "from tests import replay_eval_helpers as h\n"
        "import tempfile, pathlib\n"
        "d = pathlib.Path(tempfile.mkdtemp())\n"
        "st, tx = h.load(h.write_raw_dir(d, h.make_synthetic()))\n"
        "r = h.replayer().run(st, tx, h.SPECS, only=set(list(st['date'])[-2:]))\n"
        "assert len(r.cards['A']) == 2\n"
        "print(guard.forbidden_modules_loaded())\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=300
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "[]"


def test_c1_app_never_imports_the_tool() -> None:
    offenders = [
        str(p.relative_to(BACKEND))
        for p in (BACKEND / "app").rglob("*.py")
        if any(m == "scripts" or m.startswith("scripts.") for m in _imports(p))
    ]
    assert offenders == []


def test_c2_only_replay_checks_paths_import_app() -> None:
    importers = {
        stem
        for stem, path in _module_files().items()
        if any(m == "app" or m.startswith("app.") for m in _imports(path))
    }
    assert importers <= APP_IMPORTERS
    assert importers >= {"replay_advice", "checks", "paths"}


@pytest.mark.parametrize("stem", ANALYSIS)
def test_c2_analysis_layer_reaches_no_app_module(stem: str) -> None:
    files = _module_files()
    seen: set[str] = set()
    todo = [stem]
    while todo:
        cur = todo.pop()
        if cur in seen:
            continue
        seen.add(cur)
        mods = _imports(files[cur])
        assert not any(m == "app" or m.startswith("app.") for m in mods), cur
        for m in mods:
            if m.startswith("scripts.replay_eval."):
                sibling = m.split(".")[2]
                if sibling in files:
                    todo.append(sibling)
    assert seen.isdisjoint(APP_IMPORTERS)


def test_c3_lookback_not_restated() -> None:
    for path in _module_files().values():
        assert re.search(r"(?<![\d.])540(?![\d.])", path.read_text(encoding="utf-8")) is None, (
            path.name
        )


def test_c6_no_work_paths_in_code() -> None:
    for path in _all_package_files():
        text = path.read_text(encoding="utf-8")
        assert "work/research" not in text and "work/reviews" not in text, path.name


def test_forbidden_modules_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "app.outlook._fake_for_test", sys)
    assert "app.outlook._fake_for_test" in guard.forbidden_modules_loaded()


def test_import_scan_teeth() -> None:
    assert _imports_of("import app.advice\nfrom app.signals import window\n") >= {
        "app.advice",
        "app.signals",
        "app.signals.window",
    }
    for rel in ("from . import paths\n", "from .paths import raw_bar\n", "from ..x import y\n"):
        with pytest.raises(pytest.fail.Exception):
            _imports_of(rel)
    assert "__init__.py" in {p.name for p in _all_package_files()}
