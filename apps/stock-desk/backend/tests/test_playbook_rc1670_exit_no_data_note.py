"""RC-1670: an EMERGENCY_EXIT line without data says it was written (RC-1710-B).

Ruling: ``work/reviews/2026-12-11-RC1670出清揭露句逐字審-RC1710至RC1716-風控.md``
(RC-1710-B, RC-1711, RC-1713). The sentence itself is re-read from that file in
``tests/test_playbook_n190_wording.py`` (``RULED``, RC-1713 第 1、3 點); the
rewritten ``tests/test_playbook_exit_race.py`` test is RC-1713 測試 a, and PR-A's
EMERGENCY 7a test (``tests/test_playbook_rc1654_status_labels.py``) is 測試 j.

Here:

* 第 2 點: the placeholders;
* 第 5 點 a～f: the call site, read from the source;
* 測試 b～i and k: the reverse wording, the cross-check of one response, both
  no-data paths, the tripwire, F-c, the repeat, the mixed case, the RC-1711
  premise, and the real ``POST /api/playbook/emergency-exit``.

Offline only: ``tmp_path`` stores and :class:`FakePriceService` ladders.
"""

from __future__ import annotations

import ast
import re
import string
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook_cap1_wording import Cap1Reading
from app.data.interface import PriceBar
from app.main import app
from app.playbook import indicators, wording
from app.playbook import service as service_module
from app.playbook.models import EmergencyExitResult
from app.playbook.service import (
    LoadedSeries,
    PlaybookService,
    build_market_snapshot,
    plan_emergency_exit,
)
from app.playbook.store import EmergencyExitState, PlaybookStore
from tests import playbook_helpers as helper
from tests.api_helpers import CLIENT_HEADERS, FakePriceService, recent_bars
from tests.exit_idempotency_helpers import (
    HISTORY,
    SERIES_END,
    TUESDAY,
    WEDNESDAY,
    Book,
    already_pending_message,
    hold,
    hold_both,
    open_book,
    until_for,
)

APP_DIR = Path(service_module.__file__).resolve().parents[1]
SERVICE_SOURCE = Path(service_module.__file__)
ENGINE_SOURCE = SERVICE_SOURCE.with_name("engine.py")

#: RC-1713 第 2 點.
PLACEHOLDERS = {"symbol", "batch_no", "shares", "status_label", "execution_date"}

#: RC-1713 測試 b: none of these in any warning of an exit receipt.
CONTRADICTING = ("不產生指令", "未產生", "沒有指令", "無來源", "（來源")
RAW_STATUS_WORDS = ("none", "unavailable", "insufficient_data")

#: A stored 恢復日 later than any submission here can compute (風控 F-c).
LATE = date(2026, 12, 31)


def _sentence(symbol: str, shares: int, label: str = "資料不足") -> str:
    """RC-1710-B for batch 1 on WEDNESDAY, written out by hand (not via the constant)."""
    return (
        f"{symbol}第 1 批 {shares} 股的出清賣出指令已產生，並已算入本回執的批數與股數合計。"
        f"這檔資料狀態為「{label}」，目前沒有可用的日線資料，指令沒有參考價；"
        "結算依預定執行日 2026-08-12 的開盤資料判定，若該日仍沒有開盤資料，這筆會維持待結算。"
    )


def _has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![A-Za-z_]){word}(?![A-Za-z_])", text) is not None


def _assert_no_contradiction(warnings: Sequence[str]) -> None:
    """測試 b."""
    for warning in warnings:
        for banned in CONTRADICTING:
            assert banned not in warning, (banned, warning)
        for word in RAW_STATUS_WORDS:
            assert not _has_word(warning, word), (word, warning)


class Line(NamedTuple):
    symbol: str
    batch_no: int | None
    shares: int
    priced: bool


def _assert_one_receipt(
    *,
    lines: Sequence[Line],
    warnings: Sequence[str],
    message: str,
    total_shares: int,
    execution_date: str,
) -> None:
    """測試 c: the warnings, the lines and the message of one response agree."""
    unpriced = [line for line in lines if not line.priced]
    assert len(warnings) == len(unpriced)
    for line in unpriced:
        head = f"{line.symbol}第 {line.batch_no} 批 {line.shares} 股的出清賣出指令已產生"
        assert len([warning for warning in warnings if warning.startswith(head)]) == 1, head
    assert f"已產生 {len(lines)} 批、共 {total_shares} 股" in message
    for warning in warnings:
        assert f"預定執行日 {execution_date} 的開盤資料" in warning
    if warnings:
        assert f"預定執行日 {execution_date} 開盤" in message


def _result_lines(result: EmergencyExitResult) -> list[Line]:
    return [
        Line(line.symbol, line.batch_no, line.shares, line.reference_price is not None)
        for line in result.directives
    ]


def _assert_result(result: EmergencyExitResult) -> None:
    _assert_one_receipt(
        lines=_result_lines(result),
        warnings=result.warnings,
        message=result.message,
        total_shares=result.total_shares,
        execution_date=result.execution_date.isoformat(),
    )
    _assert_no_contradiction(result.warnings)


def _only_2330_priced() -> FakePriceService:
    prices = FakePriceService()
    prices.seed("2330", recent_bars([100.0] * HISTORY, symbol="2330", end=SERIES_END))
    return prices


@pytest.fixture
def book(tmp_path: Path) -> Book:
    """2330 has bars, 2454 has none -- the ladder answers ``([], unavailable, none)``."""
    return open_book(tmp_path / "playbook.db", prices=_only_2330_priced())


# --- 第 2 點: placeholders ----------------------------------------------------------------


def test_the_placeholders_are_the_five_ruled_ones() -> None:
    fields = {
        name
        for _, name, _, _ in string.Formatter().parse(wording.EMERGENCY_EXIT_NO_DATA_NOTE)
        if name is not None
    }
    assert fields == PLACEHOLDERS
    assert not fields & {"status", "source", "source_clause"}


# --- 第 5 點 a～f: the call site, read from the source ----------------------------------


def _node(name: str) -> ast.FunctionDef | ast.ClassDef:
    tree = ast.parse(SERVICE_SOURCE.read_text(encoding="utf-8"))
    (found,) = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name == name
    ]
    return found


def _segment(name: str) -> str:
    """The source of top-level ``name`` in ``service.py``, docstring and comments included."""
    node = _node(name)
    lines = SERVICE_SOURCE.read_text(encoding="utf-8").splitlines()
    assert node.end_lineno is not None
    return "\n".join(lines[node.lineno - 1 : node.end_lineno])


def _format_calls(tree: ast.AST) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "EMERGENCY_EXIT_NO_DATA_NOTE"
    ]


def _the_branch() -> ast.If:
    """The one ``if`` of :func:`plan_emergency_exit` whose body renders the note."""
    branches = [
        node
        for node in ast.walk(_node("plan_emergency_exit"))
        if isinstance(node, ast.If) and any(_format_calls(child) for child in node.body)
    ]
    (branch,) = branches
    return branch


def test_5a_the_branch_is_decided_on_snapshot_is_none() -> None:
    test = _the_branch().test
    assert isinstance(test, ast.Compare)
    assert isinstance(test.left, ast.Name) and test.left.id == "snapshot"
    assert len(test.ops) == 1 and isinstance(test.ops[0], ast.Is)
    (right,) = test.comparators
    assert isinstance(right, ast.Constant) and right.value is None


def test_5b_the_label_comes_from_the_label_function_and_no_clause_is_built() -> None:
    branch = _the_branch()
    (call,) = _format_calls(branch)
    arguments = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
    assert arguments == {
        "symbol": "batch.symbol",
        "batch_no": "batch.batch_no",
        "shares": "batch.remaining_shares",
        "status_label": "wording.data_status_label(series.status)",
        "execution_date": "execution_date.isoformat()",
    }
    names = {
        node.attr if isinstance(node, ast.Attribute) else node.id
        for node in ast.walk(branch)
        if isinstance(node, ast.Attribute | ast.Name)
    }
    assert "data_source_clause" not in names
    assert "_DATA_STATUS_LABELS" not in names
    assert not [
        node for node in ast.walk(branch) if isinstance(node, ast.Constant) and node.value == "none"
    ]


def test_5c_the_note_is_formatted_exactly_once_in_app_and_there() -> None:
    total = sum(
        path.read_text(encoding="utf-8").count("EMERGENCY_EXIT_NO_DATA_NOTE.format(")
        for path in APP_DIR.rglob("*.py")
    )
    assert total == 1
    assert len(_format_calls(_node("plan_emergency_exit"))) == 1


@pytest.mark.parametrize("name", ["plan_emergency_exit", "ExitPlan"])
def test_5d_no_data_gap_note_is_named_in_the_exit_plan(name: str) -> None:
    segment = _segment(name)
    assert re.findall(r"wording\.DATA_GAP_NOTE\b", segment) == []
    assert re.findall(r"\bDATA_GAP_NOTE\b", segment) == []


def test_5e_the_service_formats_data_gap_note_only_for_the_same_day_anchor() -> None:
    source = SERVICE_SOURCE.read_text(encoding="utf-8")
    assert source.count("wording.DATA_GAP_NOTE") == 1
    assert _segment("same_day_warnings").count("wording.DATA_GAP_NOTE") == 1


@pytest.mark.parametrize("path", [ENGINE_SOURCE, SERVICE_SOURCE], ids=lambda path: path.name)
def test_5f_no_status_or_source_is_spelled_from_none(path: Path) -> None:
    assert path.read_text(encoding="utf-8").count('"none" if') == 0


# --- 測試 b、c: one service response ----------------------------------------------------


def test_c_one_response_agrees_with_itself(book: Book) -> None:
    hold_both(book.store)

    result = book.service.emergency_exit(today=TUESDAY)

    assert [(line.symbol, line.reference_price is None) for line in result.directives] == [
        ("2330", False),
        ("2454", True),
    ]
    assert result.warnings == [_sentence("2454", 200)]
    _assert_result(result)


# --- 測試 d、e: both no-data paths and the tripwire ------------------------------------


def _plan(loaded: dict[str, LoadedSeries]) -> list[str]:
    state = EmergencyExitState(
        open_batches=[helper.batch("2454", shares=200)], covering=[], emergency_until=None
    )
    plan = plan_emergency_exit(
        state,
        loaded=loaded,
        params=helper.params(),
        as_of=TUESDAY,
        execution_date=WEDNESDAY,
        computed_until=until_for(TUESDAY),
    )
    (line,) = plan.directives
    assert line.reference_price is None and line.data_date == TUESDAY
    return plan.warnings


@pytest.mark.parametrize(
    "loaded",
    [{}, {"2454": LoadedSeries([], "unavailable", "none")}],
    ids=["nothing-loaded", "loaded-unavailable"],
)
def test_d_both_paths_without_a_source_say_insufficient_data(
    loaded: dict[str, LoadedSeries],
) -> None:
    warnings = _plan(loaded)
    assert warnings == [_sentence("2454", 200)]
    assert all("「資料不足」" in warning for warning in warnings)
    _assert_no_contradiction(warnings)


def test_d_the_symbol_that_only_appears_under_the_lock(
    book: Book, monkeypatch: pytest.MonkeyPatch
) -> None:
    """NOTHING_LOADED on the service path: the unlocked read saw no batch at all."""
    hold_both(book.store)
    monkeypatch.setattr(book.store, "list_batches", lambda: [])

    result = book.service.emergency_exit(today=TUESDAY)

    assert book.prices.calls == []
    assert result.warnings == [_sentence("2330", 300), _sentence("2454", 200)]
    _assert_result(result)


def test_e_an_unknown_status_is_printed_in_the_quotes() -> None:
    """Tripwire (RC-1671): an unlabelled status is shown as it is, never guessed."""
    assert _plan({"2454": LoadedSeries([], "foo", "none")}) == [_sentence("2454", 200, label="foo")]


# --- 測試 f、g、h ---------------------------------------------------------------------


def test_f_a_kept_freeze_keeps_the_counts_and_the_note(book: Book) -> None:
    book.store.freeze_emergency(until=LATE)
    hold_both(book.store)

    result = book.service.emergency_exit(today=TUESDAY)

    kept = wording.EMERGENCY_EXIT_FREEZE_KEPT_CLAUSE.format(until=LATE.isoformat())
    assert result.message.endswith(kept)
    assert f"自 {TUESDAY.isoformat()} 起暫停" not in result.message
    assert "已產生 2 批、共 500 股" in result.message
    assert result.warnings == [_sentence("2454", 200)]
    _assert_result(result)


def test_g_a_repeat_while_the_data_is_still_missing_adds_no_note(book: Book) -> None:
    """Locks the current behaviour (dev-lead RC-1670 查證第 1 點): no new line, no note."""
    hold(book.store, "2454", 1, shares=200)
    first = book.service.emergency_exit(today=TUESDAY)
    assert first.warnings == [_sentence("2454", 200)]

    repeat = book.service.emergency_exit(today=TUESDAY)

    assert repeat.directives == []
    assert repeat.warnings == []
    assert repeat.message == already_pending_message(
        batches=1,
        shares=200,
        execution_dates=WEDNESDAY.isoformat(),
        executed_at=TUESDAY,
        until=until_for(TUESDAY),
    )


def test_h_only_the_new_line_gets_the_note_next_to_s2(book: Book) -> None:
    hold(book.store, "2330", 1, shares=300)
    book.service.emergency_exit(today=TUESDAY)  # covers 2330 (priced)
    hold(book.store, "2454", 1, shares=200)

    result = book.service.emergency_exit(today=TUESDAY)

    assert [line.symbol for line in result.directives] == ["2454"]
    assert [line.symbol for line in result.pending_directives] == ["2330"]
    assert result.message.endswith(
        wording.EMERGENCY_EXIT_PENDING_NOTE.format(
            pending_batches=1, pending_shares=300, pending_execution_dates=WEDNESDAY.isoformat()
        )
    )
    assert result.warnings == [_sentence("2454", 200)]
    assert not [warning for warning in result.warnings if warning.startswith("2330")]
    _assert_result(result)


# --- 測試 i: the RC-1711 premise --------------------------------------------------------


def _bars(closes: Sequence[str], days: Sequence[int]) -> list[PriceBar]:
    template = recent_bars([100.0], symbol="2454", end=TUESDAY)[0]
    return [
        template.model_copy(
            update={
                "date": TUESDAY - timedelta(days=day),
                "open": Decimal(close),
                "high": Decimal(close),
                "low": Decimal(close),
                "close": Decimal(close),
            }
        )
        for close, day in zip(closes, days, strict=True)
    ]


@pytest.mark.parametrize(
    "bars",
    [
        _bars(["100"], [0]),
        _bars(["100", "101", "102"], [0, 2, 1]),  # out of order
        _bars(["100", "101"], [1, 1]),  # one date twice
        _bars(["0"], [0]),
        _bars(["-5", "100"], [1, 0]),
    ],
    ids=["one", "unsorted", "duplicate-date", "zero-close", "negative-close"],
)
def test_i_a_non_empty_series_always_has_a_snapshot(bars: list[PriceBar]) -> None:
    """RC-1711 第 2 點: ``snapshot is None`` means no bar at all, so the label is
    never 主要源／備援源 next to 「目前沒有可用的日線資料」 (dev-lead 題 1: 不存在)."""
    assert len(indicators.sorted_closes(bars)) == len(bars)
    assert build_market_snapshot("2454", bars, status="fresh", source="twse") is not None


def test_i_only_an_empty_series_has_no_snapshot() -> None:
    assert build_market_snapshot("2454", [], status="unavailable", source="none") is None


# --- 測試 k: the real endpoint --------------------------------------------------------


class _OnTuesday(PlaybookService):
    """The endpoint passes no ``today``; pin it so the 預定執行日 is a literal."""

    def emergency_exit(self, *, today: date | None = None) -> EmergencyExitResult:
        return super().emergency_exit(today=today or TUESDAY)


@dataclass
class Endpoint:
    client: TestClient
    store: PlaybookStore
    prices: FakePriceService


@pytest.fixture
def endpoint(tmp_path: Path) -> Iterator[Endpoint]:
    store = PlaybookStore(db_path=tmp_path / "playbook.db")
    prices = _only_2330_priced()
    index = FakePriceService()
    index.seed("^TWII", recent_bars([20000.0] * HISTORY, symbol="^TWII", end=SERIES_END))
    service = _OnTuesday(
        store=store, market_resolver={"TW": prices}, index_resolver={"TW": index, "US": index}
    )
    app.dependency_overrides[get_playbook_service] = lambda: service
    app.dependency_overrides[get_cap1_reading] = lambda: Cap1Reading(
        weight=Decimal("0.10"), from_default=False
    )
    try:
        with TestClient(app, headers=CLIENT_HEADERS) as client:
            yield Endpoint(client=client, store=store, prices=prices)
    finally:
        app.dependency_overrides.clear()


def _post(endpoint: Endpoint) -> dict[str, Any]:
    response = endpoint.client.post("/api/playbook/emergency-exit")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _body_lines(body: dict[str, Any]) -> list[Line]:
    return [
        Line(
            item["directive"]["symbol"],
            item["directive"]["batch_no"],
            item["directive"]["shares"],
            item["directive"]["reference_price"] is not None,
        )
        for item in body["directives"]
    ]


def _assert_body(body: dict[str, Any]) -> None:
    _assert_one_receipt(
        lines=_body_lines(body),
        warnings=body["warnings"],
        message=body["message"],
        total_shares=body["total_shares"],
        execution_date=body["execution_date"],
    )
    _assert_no_contradiction(body["warnings"])


def test_k_the_endpoint_answers_with_the_ruled_sentence(endpoint: Endpoint) -> None:
    """測試 a and b over ``POST /api/playbook/emergency-exit`` (loaded, no bars)."""
    hold_both(endpoint.store)

    body = _post(endpoint)

    assert body["execution_date"] == "2026-08-12"
    assert [(line.symbol, line.priced) for line in _body_lines(body)] == [
        ("2330", True),
        ("2454", False),
    ]
    assert body["warnings"] == [
        "2454第 1 批 200 股的出清賣出指令已產生，並已算入本回執的批數與股數合計。"
        "這檔資料狀態為「資料不足」，目前沒有可用的日線資料，指令沒有參考價；"
        "結算依預定執行日 2026-08-12 的開盤資料判定，若該日仍沒有開盤資料，這筆會維持待結算。"
    ]
    _assert_body(body)


def test_k_the_endpoint_on_the_nothing_loaded_path(
    endpoint: Endpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """測試 a, b and d over the endpoint: no symbol was preloaded at all."""
    hold_both(endpoint.store)
    monkeypatch.setattr(endpoint.store, "list_batches", lambda: [])

    body = _post(endpoint)

    assert endpoint.prices.calls == []
    assert body["warnings"] == [_sentence("2330", 300), _sentence("2454", 200)]
    _assert_body(body)
