"""The import scanner resolves every module name it is handed, the bare root included.

Also: no ``app/`` module reaches ``scripts/`` (ADR-0030 K-11; supplement 6 S-13b point 1).
"""

from __future__ import annotations

import ast
import re

from tests.import_graph import APP_ROOT, module_path, reachable_app_modules

SCRIPTS_ROOT = APP_ROOT.parent / "scripts"


def test_the_bare_app_root_resolves_to_its_package_file() -> None:
    assert module_path("app") == APP_ROOT / "__init__.py"
    assert module_path("app.sectors") == APP_ROOT / "sectors" / "__init__.py"
    assert module_path("app.sectors.gate") == APP_ROOT / "sectors" / "gate.py"
    assert module_path("apple") is None
    assert module_path("app.no_such_module") is None


def test_walking_from_the_root_does_not_raise() -> None:
    assert "app" in reachable_app_modules(("app",))


# --- app/ does not reach scripts/ -----------------------------------------------------------


def _script_names() -> set[str]:
    """``scripts`` and every module stem a bare name or file path could load.

    Modules inside a sub-package of ``scripts`` (a folder with ``__init__.py``,
    e.g. ``scripts/replay_eval``) are reached through the package: the
    sub-package names themselves are guarded (:func:`_subpackage_names`), and
    the ``scripts.`` / ``scripts/`` prefix checks catch the dotted and path
    forms. Their generic stems (``compare``, ``report``, ...) are left out so an
    unrelated string such as a CLI command name is not mistaken for one.
    """
    stems = {
        p.stem
        for p in SCRIPTS_ROOT.rglob("*.py")
        if p.parent == SCRIPTS_ROOT or not (p.parent / "__init__.py").is_file()
    }
    return {"scripts", *stems, *_subpackage_names()} - {"__init__"}


def _subpackage_names() -> set[str]:
    """Folders directly under ``scripts`` that are packages (today ``{"replay_eval"}``)."""
    return {d.name for d in SCRIPTS_ROOT.iterdir() if (d / "__init__.py").is_file()}


def script_imports(source: str, names: set[str], packages: set[str] | None = None) -> set[str]:
    """The modules of ``names`` a source imports, statically or through a name string.

    ``packages`` are the ``scripts`` sub-package names: an import whose first
    segment is one, or a string any of whose ``/``- or ``.``-separated segments
    is one, counts as a hit.
    """
    pkgs = _subpackage_names() if packages is None else packages
    heads = names | pkgs
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names if a.name.split(".")[0] in heads)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            if node.module.split(".")[0] in heads:
                found.add(node.module)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # importlib / runpy routes name the module or its file in a string.
            stem = node.value.split("/")[-1].removesuffix(".py").split(".")[0]
            segments = set(re.split(r"[/.]", node.value))
            if (
                stem in names - {"scripts"}
                or node.value.startswith(("scripts.", "scripts/"))
                or segments & pkgs
            ):
                found.add(node.value)
    return found


def test_no_app_module_imports_the_scripts() -> None:
    names = _script_names()
    assert "pipeline_acceptance_real" in names
    sources = {p: p.read_text(encoding="utf-8") for p in APP_ROOT.rglob("*.py")}
    assert {p: hits for p, s in sources.items() if (hits := script_imports(s, names))} == {}


def test_the_script_import_scan_has_teeth() -> None:
    names = {"scripts", "pipeline_acceptance_real"}
    assert script_imports("import pipeline_acceptance_real\n", names)
    assert script_imports("from scripts.pipeline_acceptance_real import x\n", names)
    assert script_imports("import scripts\n", names)
    assert script_imports("runpy.run_path('scripts/pipeline_acceptance_real.py')\n", names)
    assert script_imports("importlib.import_module('pipeline_acceptance_real')\n", names)
    assert not script_imports("from app.forecast import report\n", names)
    assert script_imports("from scripts.replay_eval import compare\n", names)
    assert script_imports("import scripts.replay_eval.run\n", names)
    assert script_imports("importlib.import_module('scripts.replay_eval.compare')\n", names)
    assert script_imports("runpy.run_path('scripts/replay_eval/run.py')\n", names)


def test_package_internal_stems_are_not_bare_names() -> None:
    names = _script_names()
    assert "drawdown_rule_diff" in names and "run_preflight" in names
    assert "replay_eval" in names and _subpackage_names() == {"replay_eval"}
    assert not {"compare", "report", "__init__"} & names


def test_the_subpackage_name_is_guarded() -> None:
    names = _script_names()
    pkgs = {"replay_eval"}
    assert script_imports("runpy.run_path('../scripts/replay_eval/run.py')\n", names, pkgs)
    assert script_imports("import replay_eval.run\n", names, pkgs)
    assert script_imports("from replay_eval import compare\n", names, pkgs)
    assert script_imports("p = Path(__file__).parents[1] / 'replay_eval' / 'run.py'\n", names, pkgs)
    assert script_imports("importlib.import_module('replay_eval.compare')\n", names, pkgs)
    assert not script_imports("x = 'replay_evaluation'\n", names, pkgs)


def test_scripts_package_init_holds_only_a_docstring() -> None:
    tree = ast.parse((SCRIPTS_ROOT / "__init__.py").read_text(encoding="utf-8"))
    assert len(tree.body) == 1
    (only,) = tree.body
    assert isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant)
    assert isinstance(only.value.value, str)
