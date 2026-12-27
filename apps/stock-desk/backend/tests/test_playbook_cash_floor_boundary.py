"""ADR-0049 T-24 and the structural constraints: one definition, one way to write a buy.

Read from the source, because what they rule out -- a second reservation query, a
buy logged without being sized -- would not fail any behaviour test on the day it
is added.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import app as app_package
from app.playbook import store as store_module

APP = Path(app_package.__file__).resolve().parent
TREES = {
    path.relative_to(APP).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
    for path in sorted(APP.rglob("*.py"))
}
STORE, ENGINE, SERVICE = "playbook/store.py", "playbook/engine.py", "playbook/service.py"


def _functions(tree: ast.AST) -> Iterator[ast.FunctionDef]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            yield node


def _docstrings(tree: ast.AST) -> set[int]:
    owners = (ast.Module, ast.ClassDef, ast.FunctionDef)
    return {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, owners) and node.body and isinstance(node.body[0], ast.Expr)
    }


def _strings(tree: ast.AST) -> Iterator[str]:
    """Every string of the code itself, f-string parts joined, docstrings left out."""
    skipped = _docstrings(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            skipped.update(id(part) for part in node.values)
            yield "".join(
                str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values
            )
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skipped
        ):
            yield node.value


def _callers(name: str) -> set[tuple[str, str]]:
    """``(file, function)`` of every call of ``name``, the innermost function named."""
    found: set[tuple[str, str]] = set()
    for file, tree in TREES.items():
        for function in _functions(tree):
            nested = {
                id(node)
                for inner in _functions(function)
                if inner is not function
                for node in ast.walk(inner)
            }
            for node in ast.walk(function):
                if not isinstance(node, ast.Call) or id(node) in nested:
                    continue
                target = node.func
                called = (
                    target.attr
                    if isinstance(target, ast.Attribute)
                    else (target.id if isinstance(target, ast.Name) else None)
                )
                if called == name:
                    found.add((file, function.name))
    return found


def _function(file: str, name: str) -> ast.FunctionDef:
    (function,) = [item for item in _functions(TREES[file]) if item.name == name]
    return function


def _definitions(name: str) -> list[str]:
    return [file for file, tree in TREES.items() for item in _functions(tree) if item.name == name]


def _imports(file: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(TREES[file]):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.update({node.module, *(f"{node.module}.{item.name}" for item in node.names)})
        elif isinstance(node, ast.Import):
            names.update(item.name for item in node.names)
    return names


# --- T-24 / C49-21: the only way a buy reaches the log -------------------------------------


def test_t24_one_insert_into_the_log() -> None:
    writers = [
        (file, function.name)
        for file, tree in TREES.items()
        for function in _functions(tree)
        for text in _strings(function)
        if re.search(r"INTO\s+playbook_directives", text)
    ]
    assert writers == [(STORE, "_insert_directives")]


def test_t24_the_callers_of_the_insert_are_the_known_three() -> None:
    assert _callers("_insert_directives") == {
        (STORE, "commit_evaluation"),
        (STORE, "record_directives"),
        (STORE, "commit_emergency_exit"),
    }


def test_t24_the_evaluation_writes_only_what_the_plan_returned() -> None:
    function = _function(STORE, "commit_evaluation")
    assigned = {
        target.id: ast.unparse(node.value)
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert assigned["written"] == "_sized_lines(fresh, buys, allocation.directives)"
    assert assigned["allocation"].startswith("plan(")
    (insert,) = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "_insert_directives"
    ]
    assert ast.unparse(insert.args[1]) == "written"


def _actions(function: ast.FunctionDef) -> set[str]:
    return {
        ast.unparse(keyword.value)
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "Directive"
        for keyword in node.keywords
        if keyword.arg == "action"
    }


def test_t24_the_other_two_writers_cannot_carry_a_buy() -> None:
    assert _callers("record_directives") == {(SERVICE, "rebalance")}
    assert _actions(_function(SERVICE, "rebalance")) == {"'none'"}
    assert _callers("commit_emergency_exit") == {(SERVICE, "emergency_exit")}
    assert _actions(_function(SERVICE, "plan_emergency_exit")) == {"'sell'"}
    # No other line is ever built outside the engine and the row reader.
    assert _callers("Directive") == {
        (ENGINE, "_make_directive"),
        (SERVICE, "plan_emergency_exit"),
        (SERVICE, "rebalance"),
        (STORE, "_row_to_pending"),
    }


# --- C49-1, C49-3, C49-18: one definition each ---------------------------------------------


def test_every_piece_of_the_calculation_is_defined_once() -> None:
    assert {
        name: _definitions(name)
        for name in (
            "_read_cash_floor_inputs",
            "_reserve_class",
            "_params_in_force",
            "allocate_cash_floor",
            "worst_fill_price",
            "holding_price",
            "cash_floor_notes",
        )
    } == {
        "_read_cash_floor_inputs": [STORE],
        "_reserve_class": [STORE],
        "_params_in_force": [STORE],
        "allocate_cash_floor": [ENGINE],
        "worst_fill_price": [ENGINE],
        "holding_price": [ENGINE],
        "cash_floor_notes": ["playbook/wording.py"],
    }
    assert _callers("_read_cash_floor_inputs") == {
        (STORE, "read_cash_floor_inputs"),
        (STORE, "commit_evaluation"),
    }
    assert _callers("_params_in_force") == {
        (STORE, "active_params"),
        (STORE, "commit_evaluation"),
    }


def test_the_reservation_factor_is_one_constant() -> None:
    literals = [
        file
        for file, tree in TREES.items()
        if file.startswith("playbook/")
        for text in _strings(tree)
        if text == "1.02"
    ]
    assert literals == [ENGINE]
    source = ast.unparse(_function(ENGINE, "worst_fill_price"))
    assert "slippage" not in source


def test_the_candidate_query_is_the_adrs_and_nothing_more() -> None:
    """C49-2: no age, id, version, rule or 預定執行日 condition, and no batch status."""
    queries = [
        (file, text)
        for file, tree in TREES.items()
        for text in _strings(tree)
        if "playbook_directives" in text and "status = 'executed'" in text
    ]
    assert len(queries) == 1 and queries[0][0] == STORE
    where = store_module._RESERVE_CANDIDATE_SQL.partition(" WHERE ")[2]
    assert where == "action = 'buy' AND (settled = 0 OR status = 'executed') ORDER BY id ASC"


def test_g1s_condition_is_untouched() -> None:
    assert store_module.BATCH_LEFT_PLANNED_SQL == (
        "EXISTS (SELECT 1 FROM playbook_batches AS b "
        "WHERE b.symbol = playbook_directives.symbol "
        "AND b.batch_no = playbook_directives.batch_no AND b.status <> 'planned')"
    )


# --- C49-4, C49-9: what the plan and the layers may reach ----------------------------------


def test_the_engine_and_the_store_stay_apart() -> None:
    assert not {name for name in _imports(ENGINE) if name.startswith("app.playbook.store")}
    assert not {
        name
        for name in _imports(STORE)
        if name.startswith(("app.playbook.engine", "app.playbook.wording"))
    }
    assert "app.playbook.wording" not in _imports(STORE)


def test_the_plan_of_the_service_is_the_allocator_on_loaded_values_only() -> None:
    function = _function(SERVICE, "evaluate_today")
    (plan,) = [
        keyword.value
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg == "plan"
    ]
    assert ast.unparse(plan) == (
        "lambda inputs, buys: allocate_cash_floor("
        "inputs=inputs, buys=buys, closes=closes, params=params)"
    )
