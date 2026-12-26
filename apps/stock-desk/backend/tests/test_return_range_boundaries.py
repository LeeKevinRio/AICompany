"""Isolation of ``app.return_range`` (ADR-0050 D-2 and supplement), as an ``ast`` scan.

Who it may reach, who may reach it, and that only ``store.py`` writes rows.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from tests.import_graph import APP_ROOT, imported_modules, offenders, reachable_app_modules

PACKAGE = "app.return_range"
FORBIDDEN = (
    "app.forecast",
    "app.outlook",
    "app.dirdef",
    "app.services",
    "app.api",
    "app.advice",
    "app.playbook",
    "app.alerts",
    "app.positions",
    "app.portfolio",
)
MUST_NOT_REACH_IT = ("app.forecast", "app.outlook", "app.dirdef")
#: ADR-0050 supplement point 1: no API route in this version, so the job's registrar only.
ALLOWED_IMPORTERS = {"app.scheduler"}
#: Any statement that adds a row to a ledger table.
WRITES = re.compile(r"\b(INSERT|REPLACE)\b[^;]*\bINTO\s+return_range_\w+", re.IGNORECASE)
REWRITES = re.compile(r"\bOR\s+REPLACE\b|\bREPLACE\s+INTO\b|\bON\s+CONFLICT\b", re.IGNORECASE)
OTHER_LEDGERS = re.compile(r"\b(forecast|plan|outlook)_\w+", re.IGNORECASE)
METHODS_IMPORTS = {"__future__", "collections", "dataclasses", "math", "numpy", "typing"}


def _module(path: Path) -> str:
    parts = list(path.relative_to(APP_ROOT.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _modules_of(package: str) -> tuple[str, ...]:
    root = APP_ROOT.joinpath(*package.split(".")[1:])
    return tuple(_module(path) for path in sorted(root.rglob("*.py")))


def _top_level_imports(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add("." if node.level else (node.module or "").split(".")[0])
    return found


def _sql_literals(source: str) -> list[str]:
    """Every string in ``source`` except docstrings; an f-string's holes become ``?``."""
    tree = ast.parse(source)
    skipped: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            if ast.get_docstring(node) is not None and isinstance(node.body[0], ast.Expr):
                skipped.add(id(node.body[0].value))
        elif isinstance(node, ast.JoinedStr):
            skipped.update(id(part) for part in node.values)
    found: list[str] = []
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(node.value)
        elif isinstance(node, ast.JoinedStr):
            parts = [str(p.value) if isinstance(p, ast.Constant) else "?" for p in node.values]
            found.append("".join(parts))
    return found


def _holders(pattern: re.Pattern[str], root: Path) -> set[str]:
    return {
        path.relative_to(APP_ROOT).as_posix()
        for path in root.rglob("*.py")
        if any(pattern.search(text) for text in _sql_literals(path.read_text(encoding="utf-8")))
    }


def test_the_scan_covers_the_package() -> None:
    names = ("methods", "schema", "store", "job")
    assert set(_modules_of(PACKAGE)) == {PACKAGE, *(f"{PACKAGE}.{name}" for name in names)}
    for package in MUST_NOT_REACH_IT:
        assert len(_modules_of(package)) > 1


@pytest.mark.parametrize("forbidden", FORBIDDEN)
def test_the_package_does_not_reach(forbidden: str) -> None:
    assert (APP_ROOT / forbidden.split(".")[1]).is_dir()
    assert offenders(reachable_app_modules(_modules_of(PACKAGE)), forbidden) == []


@pytest.mark.parametrize("package", MUST_NOT_REACH_IT)
def test_the_package_is_not_reached_from(package: str) -> None:
    assert offenders(reachable_app_modules(_modules_of(package)), PACKAGE) == []


def test_only_the_scheduler_imports_the_package() -> None:
    importers = {
        _module(path)
        for path in APP_ROOT.rglob("*.py")
        if offenders(imported_modules(path, _module(path)), PACKAGE)
    }
    outside = {m for m in importers if m != PACKAGE and not m.startswith(f"{PACKAGE}.")}
    assert outside == ALLOWED_IMPORTERS


def test_only_the_store_inserts_into_the_ledger() -> None:
    assert _holders(WRITES, APP_ROOT) == {"return_range/store.py"}


def test_the_package_never_rewrites_a_row_or_names_another_ledger() -> None:
    package = APP_ROOT / "return_range"
    assert _holders(REWRITES, package) == set()
    assert _holders(OTHER_LEDGERS, package) == set()


@pytest.mark.parametrize(
    ("pattern", "source"),
    [
        (WRITES, 'SQL = "INSERT INTO return_range_run (outcome) VALUES (?)"\n'),
        (WRITES, 'SQL = f"insert or ignore into return_range_run ({columns})"\n'),
        (REWRITES, 'SQL = "INSERT OR REPLACE INTO x VALUES (1)"\n'),
        (REWRITES, 'SQL = "INSERT INTO x VALUES (1) ON CONFLICT DO NOTHING"\n'),
        (OTHER_LEDGERS, 'SQL = "SELECT 1 FROM return_range_run JOIN forecast_record"\n'),
    ],
)
def test_the_sql_scans_have_teeth(pattern: re.Pattern[str], source: str) -> None:
    assert any(pattern.search(text) for text in _sql_literals(source))


def test_the_methods_import_only_numpy_and_the_standard_library() -> None:
    source = (APP_ROOT / "return_range" / "methods.py").read_text(encoding="utf-8")
    assert _top_level_imports(source) <= METHODS_IMPORTS


def test_the_package_init_is_only_a_docstring() -> None:
    source = (APP_ROOT / "return_range" / "__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert ast.get_docstring(tree)
    assert len(tree.body) == 1


@pytest.mark.parametrize(
    "source",
    ["import app.forecast.store\n", "from app import outlook\n", "from ..advice import book\n"],
)
def test_the_import_scan_has_teeth(source: str, tmp_path: Path) -> None:
    probe = tmp_path / "probe.py"
    probe.write_text(source, encoding="utf-8")
    imported = imported_modules(probe, f"{PACKAGE}.probe")
    assert [m for f in FORBIDDEN for m in offenders(imported, f)] != []


def test_the_reachability_scan_has_teeth() -> None:
    assert offenders(reachable_app_modules(("app.scheduler",)), "app.services") != []
