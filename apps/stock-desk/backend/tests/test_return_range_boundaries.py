"""Isolation of ``app.return_range`` (ADR-0050 D-2, proposed), as an ``ast`` scan.

Covers the calculation module; the table, store and job rules are added with
the modules they constrain.
"""

from __future__ import annotations

import ast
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
#: The only modules ADR-0050 D-2 lets import the package (neither does yet).
ALLOWED_IMPORTERS = {"app.scheduler", "app.api.return_range"}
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


def test_the_scan_covers_the_package() -> None:
    assert {PACKAGE, f"{PACKAGE}.methods"} <= set(_modules_of(PACKAGE))
    for package in MUST_NOT_REACH_IT:
        assert len(_modules_of(package)) > 1


@pytest.mark.parametrize("forbidden", FORBIDDEN)
def test_the_package_does_not_reach(forbidden: str) -> None:
    assert (APP_ROOT / forbidden.split(".")[1]).is_dir()
    assert offenders(reachable_app_modules(_modules_of(PACKAGE)), forbidden) == []


@pytest.mark.parametrize("package", MUST_NOT_REACH_IT)
def test_the_package_is_not_reached_from(package: str) -> None:
    assert offenders(reachable_app_modules(_modules_of(package)), PACKAGE) == []


def test_only_the_allowed_modules_import_the_package() -> None:
    importers = {
        _module(path)
        for path in APP_ROOT.rglob("*.py")
        if offenders(imported_modules(path, _module(path)), PACKAGE)
    }
    outside = {m for m in importers if m != PACKAGE and not m.startswith(f"{PACKAGE}.")}
    assert outside <= ALLOWED_IMPORTERS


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
