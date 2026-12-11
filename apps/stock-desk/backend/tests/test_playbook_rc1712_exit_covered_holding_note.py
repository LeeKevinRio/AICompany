"""RC-1712 (PR-F): the exit-covered DATA_GAP_HOLDING_NOTE on ``/today``.

Rulings:

* ``work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md`` -- RC-1724
  (a)(b)(c) and RC-1725 第 1～10 點 (tests t1～t9 here; the warnings of
  ``test_f_a_failed_load_keeps_every_row_covering`` in
  ``tests/test_playbook_pending_exit_block.py``);
* ``work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md``
  -- RC-1746 J2～J4 (t10, t11, the guard on the sentence, ``{source_clause}``);
* ``work/reviews/2026-12-11-PR-F出清版HOLDING_NOTE複核-RC1747至RC1749-風控.md`` -- the
  sentence itself (RC-1747), re-read verbatim in ``tests/test_playbook_n190_wording.py``
  (``RULED``, RC-1746 J1, RC-1749).

Offline only: ``tmp_path`` stores and :class:`FakePriceService` series. Every held
symbol here has unusable data -- ``cached_stale`` without TTL (「快取資料」 with the
source clause) or nothing at all (「資料不足」, no clause) -- so the engine writes
DATA_GAP_HOLDING_NOTE for it; THURSDAY is the day of every ``/today``.
"""

from __future__ import annotations

import ast
import re
import string
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook_cap1_wording import Cap1Reading
from app.data.interface import DataStatus, PriceBar
from app.main import app
from app.playbook import engine as engine_module
from app.playbook import service as service_module
from app.playbook import wording
from app.playbook.models import BatchState, Directive, PlaybookEvaluation
from app.playbook.service import (
    NOTHING_LOADED,
    PendingExitView,
    PlaybookService,
    exit_covered_holding_notes,
    settled_series_for,
)
from app.playbook.store import EmergencyExitState, PendingDirective
from tests.api_helpers import CLIENT_HEADERS, FakePriceService, recent_bars
from tests.exit_idempotency_helpers import (
    HISTORY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    Book,
    gapped_bars,
    hold,
    legacy_exit_line,
    log_like_before_n166,
    open_book,
)
from tests.playbook_helpers import confirm_rule_set
from tests.same_day_helpers import buy_line, log_like_before_n172a

SERVICE_SOURCE = Path(service_module.__file__)
APP_DIR = SERVICE_SOURCE.resolve().parents[1]

FRIDAY = date(2026, 8, 14)  # the 預定執行日 of a THURSDAY /today
MONDAY_NEXT = date(2026, 8, 17)  # after THURSDAY: a line not due, never settled here
SOURCE = "twse"
CACHED = ("快取資料", f"（來源 {SOURCE}）")
NOTHING = ("資料不足", "")


# --- builders -------------------------------------------------------------------------------


def _flat(symbol: str, last: date = THURSDAY) -> list[PriceBar]:
    return [
        bar for bar in recent_bars([100.0] * HISTORY, symbol=symbol, end=FRIDAY) if bar.date <= last
    ]


def _gapped(symbol: str) -> list[PriceBar]:
    """No WEDNESDAY bar, THURSDAY there: a WEDNESDAY exit line is stale (判準 Z)."""
    return gapped_bars(symbol, 100.0, missing={WEDNESDAY})


def _exit(symbol: str, batch_no: int, execution: date, shares: int = 300) -> Directive:
    return legacy_exit_line(symbol, shares, execution_date=execution).model_copy(
        update={"batch_no": batch_no}
    )


def _book(
    db_path: Path,
    series: dict[str, list[PriceBar]],
    *,
    status: DataStatus = DataStatus.CACHED_STALE,
    authored: bool = True,
) -> Book:
    """Seeded symbols answer ``status`` from :data:`SOURCE`; the others answer nothing."""
    prices = FakePriceService(status=status, source=SOURCE)
    for symbol, bars in series.items():
        prices.seed(symbol, bars)
    book = open_book(db_path, prices=prices)
    if authored:
        confirm_rule_set(book.store)
    return book


def _holding(symbol: str, labels: tuple[str, str]) -> str:
    status_label, source_clause = labels
    return wording.DATA_GAP_HOLDING_NOTE.format(
        symbol=symbol, status_label=status_label, source_clause=source_clause
    )


def _covered(symbol: str, labels: tuple[str, str]) -> str:
    status_label, source_clause = labels
    return wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE.format(
        symbol=symbol, status_label=status_label, source_clause=source_clause
    )


def _today(book: Book) -> dict[str, Any]:
    """``GET /api/playbook/today`` on ``book``, pinned to THURSDAY."""

    class _Clocked(PlaybookService):
        def evaluate_today(self, *, today: date | None = None) -> PlaybookEvaluation:
            return super().evaluate_today(today=today or THURSDAY)

    service = _Clocked(
        store=book.store,
        market_resolver={"TW": book.prices},
        index_resolver={"TW": book.index, "US": book.index},
    )
    app.dependency_overrides[get_playbook_service] = lambda: service
    app.dependency_overrides[get_cap1_reading] = lambda: Cap1Reading(
        weight=Decimal("0.10"), from_default=False
    )
    try:
        with TestClient(app, headers=CLIENT_HEADERS) as client:
            response = client.get("/api/playbook/today")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def _without_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    """The control: ``evaluate_today`` as it was before RC-1712, nothing else changed."""
    monkeypatch.setattr(
        service_module,
        "exit_covered_holding_notes",
        lambda warnings, **_kwargs: list(warnings),
    )


Setup = Callable[[Book], None]


def _real_and_control(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    series: dict[str, list[PriceBar]],
    setup: Setup,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The same book twice: ``/today`` as shipped, then with the replacement switched off."""
    real_book = _book(tmp_path / "real.db", series)
    setup(real_book)
    real = _today(real_book)
    control_book = _book(tmp_path / "control.db", series)
    setup(control_book)
    with monkeypatch.context() as patch:
        _without_replacement(patch)
        control = _today(control_book)
    return real, control


def _replaced(warnings: list[str], original: str, replacement: str) -> list[str]:
    assert warnings.count(original) == 1
    out = list(warnings)
    out[out.index(original)] = replacement
    return out


def _block_texts(body: dict[str, Any]) -> list[str]:
    block = body["pending_exit_block"]
    assert block is not None
    out = [block["title"], block["lead_template"]]
    for section in block["sections"]:
        if section["label"] is not None:
            out.append(section["label"])
        out.append(section["lead"])
        for row in section["rows"]:
            out.extend([row["text"], *row["notes"]])
    return [*out, *block["closing_notes"]]


def _rows(body: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    block = body["pending_exit_block"]
    if block is None:
        return []
    return [
        row for section in block["sections"] if section["kind"] == kind for row in section["rows"]
    ]


def _a(symbol: str, labels: tuple[str, str], count: int) -> str:
    return wording.SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE.format(
        symbol=symbol, status_label=labels[0], line_count=count
    )


def _b(symbol: str, count: int) -> str:
    return wording.SAME_DAY_EARLIER_DECISIONS_DATA_GAP_NOTE.format(
        symbol=symbol, decision_count=count
    )


def _earlier_lines(book: Book, symbol: str) -> None:
    """An earlier run of FRIDAY's 預定執行日 logged an R1 buy and an R2 deferral of
    ``symbol``'s planned batch 3 -- A and B, with no (甲) mark."""
    buy = buy_line(symbol=symbol, batch_no=3, data_date=THURSDAY, execution_date=FRIDAY)
    defer = buy.model_copy(update={"rule_id": "R2", "action": "defer"})
    log_like_before_n172a(book.store, [buy, defer])


# --- t1 / t9 / t10: every held batch covered ------------------------------------------------


def _all_covered(book: Book) -> None:
    hold(book.store, "2330", 1, shares=300)
    hold(book.store, "2330", 2, shares=300)
    log_like_before_n166(book.store, [_exit("2330", 1, MONDAY_NEXT), _exit("2330", 2, MONDAY_NEXT)])
    _earlier_lines(book, "2330")


def test_t1_every_batch_covered_replaces_the_sentence_where_it_stands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real, control = _real_and_control(tmp_path, monkeypatch, {"2330": _flat("2330")}, _all_covered)
    original = _holding("2330", CACHED)
    new = _covered("2330", CACHED)

    assert original in control["warnings"] and new not in control["warnings"]
    # In place, once; every other sentence where it was.
    assert real["warnings"] == _replaced(control["warnings"], original, new)
    assert original not in real["warnings"]
    # A and B still follow, in that order, right after the sentence in their anchor's place.
    at = real["warnings"].index(new)
    assert real["warnings"][at : at + 3] == [new, _a("2330", CACHED, 1), _b("2330", 1)]
    # Both batches are the block's covering rows.
    assert [(row["symbol"], row["batch_no"]) for row in _rows(real, "covering")] == [
        ("2330", 1),
        ("2330", 2),
    ]


def test_t9_the_completeness_flag_stays_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RC-1725 t9: the engine is untouched, so ``every_symbol_evaluated`` is still off."""
    seen: list[PlaybookEvaluation] = []
    real_evaluate = engine_module.evaluate

    def spied(*args: Any, **kwargs: Any) -> PlaybookEvaluation:
        evaluation = real_evaluate(*args, **kwargs)
        seen.append(evaluation)
        return evaluation

    monkeypatch.setattr(service_module, "evaluate", spied)
    real, control = _real_and_control(tmp_path, monkeypatch, {"2330": _flat("2330")}, _all_covered)

    assert _covered("2330", CACHED) in real["warnings"]
    assert [evaluation.rules_fully_evaluated for evaluation in seen] == [False, False]
    assert real["rules_fully_evaluated"] is False
    assert control["rules_fully_evaluated"] is False
    # The engine itself still wrote the original sentence; only the service swapped it.
    assert _holding("2330", CACHED) in seen[0].warnings


def test_t10_next_to_a_the_order_is_new_sentence_then_a_then_b(tmp_path: Path) -> None:
    """RC-1746 J2 t10 / RC-1749: orders and no (甲) mark -- the sentence and A side by side."""
    book = _book(tmp_path / "playbook.db", {"2330": _flat("2330")})
    _all_covered(book)

    warnings: list[str] = _today(book)["warnings"]

    new = _covered("2330", CACHED)
    a = _a("2330", CACHED, 1)
    b = _b("2330", 1)
    assert warnings.index(new) + 1 == warnings.index(a)
    assert warnings.index(a) + 1 == warnings.index(b)
    assert _holding("2330", CACHED) not in warnings
    assert "本次未評估這檔" in new and "本次未重新評估這檔" in a
    # No mark: B-4 is not there, so this is A's own case, not (甲)'s.
    assert not [warning for warning in warnings if "稍早已有一次評估" in warning]


# --- t2 / t3: anything short of every batch keeps the original ------------------------------


def test_t2_a_stale_line_alone_keeps_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def setup(book: Book) -> None:
        hold(book.store, "2330", 1, shares=300)
        log_like_before_n166(book.store, [_exit("2330", 1, WEDNESDAY)])

    real, control = _real_and_control(tmp_path, monkeypatch, {"2330": _gapped("2330")}, setup)

    assert [row["batch_no"] for row in _rows(real, "stale")] == [1]
    assert _rows(real, "covering") == []
    assert _holding("2330", CACHED) in real["warnings"]
    assert _covered("2330", CACHED) not in real["warnings"]
    assert real["warnings"] == control["warnings"]


@pytest.mark.parametrize("second", ["no_line", "stale_line"])
def test_t3_one_of_two_batches_covered_keeps_the_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second: str
) -> None:
    def setup(book: Book) -> None:
        hold(book.store, "2330", 1, shares=300)
        hold(book.store, "2330", 2, shares=300)
        lines = [_exit("2330", 1, MONDAY_NEXT)]
        if second == "stale_line":
            lines.append(_exit("2330", 2, WEDNESDAY))
        log_like_before_n166(book.store, lines)

    real, control = _real_and_control(tmp_path, monkeypatch, {"2330": _gapped("2330")}, setup)

    assert [(row["symbol"], row["batch_no"]) for row in _rows(real, "covering")] == [("2330", 1)]
    assert _holding("2330", CACHED) in real["warnings"]
    assert _covered("2330", CACHED) not in real["warnings"]
    assert real["warnings"] == control["warnings"]


# --- t4: (甲) went first ----------------------------------------------------------------------


@pytest.mark.parametrize("logged_sp_sell", [False, True], ids=["b4", "dropped"])
def test_t4_after_jia_nothing_is_replaced_or_added(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, logged_sp_sell: bool
) -> None:
    """RC-1724 (c) / RC-1725 t4: B-4 stays, and a dropped sentence gets nothing back."""

    def run(db_path: Path, *, control: bool) -> dict[str, Any]:
        book = _book(db_path, {"2330": _flat("2330")}, status=DataStatus.FRESH)
        hold(book.store, "2330", 1, shares=300)
        log_like_before_n166(book.store, [_exit("2330", 1, MONDAY_NEXT)])
        first = _today(book)  # usable: S/P evaluated, the (甲) mark is written
        assert _holding("2330", CACHED) not in first["warnings"]
        if logged_sp_sell:
            sell = buy_line(
                symbol="2330", batch_no=1, data_date=THURSDAY, execution_date=FRIDAY
            ).model_copy(update={"rule_id": "S1", "action": "sell"})
            log_like_before_n172a(book.store, [sell])
        book.prices.status = DataStatus.CACHED_STALE  # same bars, no TTL: unusable now
        if not control:
            return _today(book)
        with monkeypatch.context() as patch:
            _without_replacement(patch)
            return _today(book)

    real = run(tmp_path / "real.db", control=False)
    control = run(tmp_path / "control.db", control=True)

    assert [(row["symbol"], row["batch_no"]) for row in _rows(real, "covering")] == [("2330", 1)]
    b4 = [warning for warning in real["warnings"] if "稍早已有一次評估" in warning]
    assert len(b4) == (0 if logged_sp_sell else 1)
    assert _holding("2330", CACHED) not in real["warnings"]
    assert _covered("2330", CACHED) not in real["warnings"]
    assert real["warnings"] == control["warnings"]
    assert len(real["warnings"]) == len(control["warnings"])


# --- t5: warnings never read the block ------------------------------------------------------


def test_t5_warnings_are_the_same_with_the_block_stubbed_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_book = _book(tmp_path / "real.db", {"2330": _flat("2330")})
    _all_covered(real_book)
    real = real_book.service.evaluate_today(today=THURSDAY)
    stub_book = _book(tmp_path / "stub.db", {"2330": _flat("2330")})
    _all_covered(stub_book)
    monkeypatch.setattr(
        service_module,
        "_pending_exit_lines",
        lambda *args, **kwargs: PendingExitView(directives=[], block=None),
    )
    stub = stub_book.service.evaluate_today(today=THURSDAY)

    new = _covered("2330", CACHED)
    assert real.pending_exit_block is not None and stub.pending_exit_block is None
    assert new in real.warnings and new in stub.warnings
    assert real.warnings == stub.warnings
    texts = _block_texts(real.model_dump(mode="json"))
    assert new not in texts
    for text in texts:
        assert text not in real.warnings


# --- t6 / t11: one response, the condition against the block it shows ------------------------


def _mixed(book: Book) -> None:
    # 2330: both batches covered. 2603: covered, past due (data stops at TUESDAY).
    # 2454: one of two covered. 2317: stale only. 3008: no exit line at all.
    for symbol, batch_no in (
        ("2330", 1),
        ("2330", 2),
        ("2603", 1),
        ("2454", 1),
        ("2454", 2),
        ("2317", 1),
        ("3008", 1),
    ):
        hold(book.store, symbol, batch_no, shares=300)
    log_like_before_n166(
        book.store,
        [
            _exit("2330", 1, MONDAY_NEXT),
            _exit("2330", 2, MONDAY_NEXT),
            _exit("2603", 1, WEDNESDAY),
            _exit("2454", 1, MONDAY_NEXT),
            _exit("2317", 1, WEDNESDAY),
        ],
    )


_MIXED_SERIES = {
    "2330": _flat("2330"),
    "2603": _flat("2603", last=TUESDAY),
    "2317": _gapped("2317"),
    "3008": _flat("3008"),
}


def test_t6_replaced_exactly_when_every_held_batch_is_a_covering_row(tmp_path: Path) -> None:
    book = _book(tmp_path / "playbook.db", _MIXED_SERIES)
    _mixed(book)

    body = _today(book)

    covering = {(row["symbol"], row["batch_no"]) for row in _rows(body, "covering")}
    held: dict[str, set[tuple[str, int]]] = {}
    for batch in book.store.list_batches():
        if batch.status == "open" and batch.remaining_shares > 0:
            held.setdefault(batch.symbol, set()).add((batch.symbol, batch.batch_no))
    replaced = {}
    for symbol, keys in held.items():
        labels = NOTHING if symbol == "2454" else CACHED
        new, original = _covered(symbol, labels), _holding(symbol, labels)
        assert (new in body["warnings"]) != (original in body["warnings"]), symbol
        replaced[symbol] = new in body["warnings"]
        assert replaced[symbol] == (keys <= covering), symbol
    assert replaced == {
        "2330": True,
        "2603": True,
        "2454": False,
        "2317": False,
        "3008": False,
    }
    # t11 on the same response: no A-12 for any symbol whose sentence was replaced.
    for kind in ("covering", "stale"):
        for row in _rows(body, kind):
            if replaced[row["symbol"]]:
                assert wording.PENDING_EXIT_STALE_UNCOVERED_NOTE not in row["notes"]


def test_t11_a_covered_batch_with_a_stale_line_too_has_no_a12(tmp_path: Path) -> None:
    """RC-1746 J2 t11: the sentence and A-12 of the same symbol never share a response."""
    book = _book(tmp_path / "playbook.db", {"2330": _gapped("2330")})
    hold(book.store, "2330", 1, shares=300)
    log_like_before_n166(book.store, [_exit("2330", 1, WEDNESDAY), _exit("2330", 1, MONDAY_NEXT)])

    body = _today(book)

    assert _covered("2330", CACHED) in body["warnings"]
    (stale,) = _rows(body, "stale")
    assert stale["notes"] == [wording.PENDING_EXIT_STALE_ALSO_COVERED_NOTE]
    for text in _block_texts(body):
        assert text != wording.PENDING_EXIT_STALE_UNCOVERED_NOTE


# --- t7: a symbol that holds nothing ---------------------------------------------------------


def test_t7_data_gap_note_of_a_symbol_that_holds_nothing_is_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def setup(book: Book) -> None:
        hold(book.store, "2330", 1, shares=300)
        book.store.ensure_batches(["2454"], batches_per_target=3)  # planned only
        log_like_before_n166(
            book.store, [_exit("2330", 1, MONDAY_NEXT), _exit("2454", 1, MONDAY_NEXT)]
        )

    real, control = _real_and_control(tmp_path, monkeypatch, {"2330": _flat("2330")}, setup)

    plain = wording.DATA_GAP_NOTE.format(symbol="2454", status_label="資料不足", source_clause="")
    assert plain in real["warnings"]
    assert real["warnings"].index(plain) == control["warnings"].index(plain)
    assert _covered("2454", NOTHING) not in real["warnings"]
    assert real["warnings"] == _replaced(
        control["warnings"], _holding("2330", CACHED), _covered("2330", CACHED)
    )


# --- t8: a covering row already past its 預定執行日 ---------------------------------------------


def test_t8_a_past_due_covering_row_still_gets_the_sentence(tmp_path: Path) -> None:
    book = _book(tmp_path / "playbook.db", {"2330": _flat("2330", last=TUESDAY)})
    hold(book.store, "2330", 1, shares=300)
    log_like_before_n166(book.store, [_exit("2330", 1, WEDNESDAY)])

    body = _today(book)

    (row,) = _rows(body, "covering")
    assert row["notes"] == [wording.PENDING_EXIT_PAST_DUE_NOTE.format(past_due_dates="2026-08-12")]
    new = _covered("2330", CACHED)
    assert new in body["warnings"] and _holding("2330", CACHED) not in body["warnings"]
    # What the sentence states holds on this page: the line is still unsettled, the
    # rule set produced no line of 2330, and nothing in it speaks of a future date.
    assert body["settlement"] is not None
    assert [line["directive"]["symbol"] for line in body["settlement"]["unsettled"]] == ["2330"]
    assert not [line for line in body["directives"] if line["symbol"] == "2330"]
    assert body["rules_fully_evaluated"] is False
    assert not re.search(r"\d{4}-\d{2}-\d{2}", new)


# --- RC-1746 J4: both states of {source_clause} ------------------------------------------------


@pytest.mark.parametrize(
    ("series", "labels"),
    [({"2330": _flat("2330")}, CACHED), ({}, NOTHING)],
    ids=["with_source", "no_snapshot"],
)
def test_j4_source_clause_both_states_render_clean(
    tmp_path: Path, series: dict[str, list[PriceBar]], labels: tuple[str, str]
) -> None:
    book = _book(tmp_path / "playbook.db", series)
    hold(book.store, "2330", 1, shares=300)
    log_like_before_n166(book.store, [_exit("2330", 1, MONDAY_NEXT)])

    warnings: list[str] = _today(book)["warnings"]

    (rendered,) = [
        warning for warning in warnings if warning.startswith("【停損今日無法評估】2330 ")
    ]
    assert rendered == _covered("2330", labels)
    assert f"資料狀態為「{labels[0]}」{labels[1]}，規則集" in rendered
    assert not re.search(r"[，；。、：]{2}", rendered)
    assert "（）" not in rendered and "「」" not in rendered and "（來源 ）" not in rendered
    assert rendered.count("（") == rendered.count("）")
    assert rendered.count("「") == rendered.count("」")
    assert "{" not in rendered and "}" not in rendered


# --- RC-1725 第 5 點: the unauthored path -------------------------------------------------------


def test_the_unauthored_path_is_untouched(tmp_path: Path) -> None:
    book = _book(tmp_path / "playbook.db", {"2330": _flat("2330")}, authored=False)
    hold(book.store, "2330", 1, shares=300)
    log_like_before_n166(book.store, [_exit("2330", 1, MONDAY_NEXT)])

    warnings: list[str] = _today(book)["warnings"]

    assert not [warning for warning in warnings if "規則集依鐵律⑤本次未評估這檔" in warning]


# --- the pure function on its own ---------------------------------------------------------------


def _batch(symbol: str, batch_no: int, *, status: str = "open", remaining: int = 300) -> BatchState:
    return BatchState(
        symbol=symbol,
        batch_no=batch_no,
        status=status,  # type: ignore[arg-type]
        shares=300,
        remaining_shares=remaining,
        cost=Decimal("100"),
    )


def _pending(directive_id: int, symbol: str, batch_no: int, execution: date) -> PendingDirective:
    return PendingDirective(directive_id=directive_id, directive=_exit(symbol, batch_no, execution))


def _state(batches: list[BatchState], lines: list[PendingDirective]) -> EmergencyExitState:
    return EmergencyExitState(open_batches=batches, covering=lines, emergency_until=None)


_NONE_HOLDING = _holding("2330", NOTHING)
_NONE_COVERED = _covered("2330", NOTHING)


def _nothing_for(_symbol: str) -> list[PriceBar]:
    return []


def _call(warnings: list[str], state: EmergencyExitState, book: list[BatchState]) -> list[str]:
    return exit_covered_holding_notes(
        warnings, exits=state, series_for=_nothing_for, markets={}, batches=book
    )


def test_pure_replaces_in_place_and_leaves_the_input_alone() -> None:
    held = [_batch("2330", 1), _batch("2330", 2)]
    state = _state(held, [_pending(1, "2330", 1, MONDAY_NEXT), _pending(2, "2330", 2, MONDAY_NEXT)])
    warnings = ["x", _NONE_HOLDING, "y"]

    out = _call(warnings, state, held)

    assert out == ["x", _NONE_COVERED, "y"]
    assert warnings == ["x", _NONE_HOLDING, "y"]


@pytest.mark.parametrize(
    "warnings",
    [["x", "y"], ["x", _NONE_HOLDING, _NONE_HOLDING]],
    ids=["no_anchor", "anchor_twice"],
)
def test_pure_without_exactly_one_anchor_changes_and_adds_nothing(warnings: list[str]) -> None:
    held = [_batch("2330", 1)]
    state = _state(held, [_pending(1, "2330", 1, MONDAY_NEXT)])

    assert _call(warnings, state, held) == warnings


def test_pure_no_emergency_sell_changes_nothing() -> None:
    held = [_batch("2330", 1)]
    assert _call([_NONE_HOLDING], _state(held, []), held) == [_NONE_HOLDING]


def test_pure_a_held_batch_the_in_flight_read_did_not_see_keeps_the_original() -> None:
    """RC-1725 第 3 點: the book has a held batch the classification has no entry for."""
    seen = [_batch("2330", 1)]
    state = _state(seen, [_pending(1, "2330", 1, MONDAY_NEXT)])
    book = [*seen, _batch("2330", 2)]

    assert _call([_NONE_HOLDING], state, book) == [_NONE_HOLDING]


def test_pure_only_held_batches_count() -> None:
    """A closed batch or one with no shares left is not 帳冊仍記為持有, so it needs no line."""
    book = [
        _batch("2330", 1),
        _batch("2330", 2, status="closed", remaining=0),
        _batch("2330", 3, remaining=0),
    ]
    state = _state([book[0]], [_pending(1, "2330", 1, MONDAY_NEXT)])

    assert _call([_NONE_HOLDING], state, book) == [_NONE_COVERED]


def test_pure_series_for_decides_live_against_stale() -> None:
    held = [_batch("2330", 1)]
    state = _state(held, [_pending(1, "2330", 1, WEDNESDAY)])
    gapped = _gapped("2330")

    out = exit_covered_holding_notes(
        [_NONE_HOLDING], exits=state, series_for=lambda _symbol: gapped, markets={}, batches=held
    )

    assert out == [_NONE_HOLDING]


def test_settled_series_for_is_the_settlements_series_or_nothing_loaded() -> None:
    loaded = {"2330": service_module.LoadedSeries(_flat("2330"), "fresh", SOURCE, None)}
    series_for = settled_series_for(loaded)
    assert series_for("2330") == loaded["2330"].bars
    assert series_for("2454") == NOTHING_LOADED.bars == []


# --- RC-1725 第 1～6 點, read from the source ----------------------------------------------------


def _function(name: str) -> ast.FunctionDef:
    tree = ast.parse(SERVICE_SOURCE.read_text(encoding="utf-8"))
    (found,) = [
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    return found


def _calls(node: ast.AST, name: str) -> list[ast.Call]:
    return [
        call
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and (
            (isinstance(call.func, ast.Name) and call.func.id == name)
            or (isinstance(call.func, ast.Attribute) and call.func.attr == name)
        )
    ]


def _names(node: ast.AST) -> set[str]:
    return {
        child.attr if isinstance(child, ast.Attribute) else child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Attribute | ast.Name)
    }


def test_1_2_3_the_call_site_follows_same_day_warnings_on_the_one_in_flight_read() -> None:
    today = _function("evaluate_today")
    (reconcile,) = _calls(today, "same_day_warnings")
    (call,) = _calls(today, "exit_covered_holding_notes")
    assert call.lineno > reconcile.end_lineno  # type: ignore[operator]
    assert [ast.unparse(argument) for argument in call.args] == ["warnings"]
    assert {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords} == {
        "exits": "in_flight.exits.state",
        "series_for": "settled_series_for(run.loaded)",
        "markets": "markets",
        "batches": "book",
    }
    # The block classifies on the same read and the same series.
    (block,) = _calls(today, "_pending_exit_lines")
    assert ast.unparse(block.args[0]) == "in_flight.exits"
    assert {keyword.arg: ast.unparse(keyword.value) for keyword in block.keywords}["loaded"] == (
        "run.loaded"
    )
    assert len(_calls(today, "read_in_flight")) == 1
    (engine,) = _calls(today, "evaluate")
    assert {keyword.arg: ast.unparse(keyword.value) for keyword in engine.keywords}["batches"] == (
        "book"
    )
    (classify,) = _calls(_function("_pending_exit_lines"), "classify_exit_batches")
    assert ast.unparse(classify.args[1]) == "settled_series_for(loaded)"


def test_2_4_5_the_function_reads_structured_data_and_never_appends() -> None:
    function = _function("exit_covered_holding_notes")
    assert len(_calls(function, "classify_exit_batches")) == 1
    names = _names(function)
    for forbidden in (
        "_pending_exit_lines",
        "PendingExitView",
        "_replace",
        "_insert_after",
        "read_in_flight",
        "_store",
        "DATA_GAP_NOTE",
        "SAME_DAY_EARLIER_SP_EVALUATED_NOTE",
        "UNAUTHORED_HOLDING_NOTE",
        "format",
    ):
        assert forbidden not in names, forbidden
    # The output list only ever has one item assigned in place: nothing is added to it.
    for call in ast.walk(function):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute):
            if call.func.attr in ("append", "extend", "insert"):
                assert ast.unparse(call.func.value) != "out", ast.unparse(call)
    assigned = [
        ast.unparse(target)
        for node in ast.walk(function)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if ast.unparse(target).startswith("out[")
    ]
    assert assigned == ["out[out.index(anchor)]"]
    rendered = [ast.unparse(call.args[0]) for call in _calls(function, "_gap_sentence")]
    assert rendered == [
        "wording.DATA_GAP_HOLDING_NOTE",
        "wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE",
    ]


def test_4_one_render_for_the_anchor_and_no_third_format() -> None:
    (anchor,) = _calls(_function("same_day_warnings"), "_gap_sentence")
    assert ast.unparse(anchor.args[0]) == "gap"
    for name in ("DATA_GAP_HOLDING_NOTE", "DATA_GAP_HOLDING_EXIT_COVERED_NOTE"):
        assert (
            sum(
                path.read_text(encoding="utf-8").count(f"{name}.format(")
                for path in APP_DIR.rglob("*.py")
            )
            == 0
        ), name
    (render,) = _calls(_function("_gap_sentence"), "format")
    assert ast.unparse(render.func) == "template.format"
    assert "_unauthored_evaluation" not in {
        node.name
        for node in ast.walk(ast.parse(SERVICE_SOURCE.read_text(encoding="utf-8")))
        if isinstance(node, ast.FunctionDef) and _calls(node, "exit_covered_holding_notes")
    }


def test_placeholders_are_data_gap_holding_notes() -> None:
    """RC-1725 第 7 點 / RC-1726 第 5 點: the same set, from the same label functions."""

    def fields(template: str) -> set[str]:
        return {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}

    assert (
        fields(wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE)
        == fields(wording.DATA_GAP_HOLDING_NOTE)
        == {"symbol", "status_label", "source_clause"}
    )
    labels = _function("_gap_labels")
    assert {"data_status_label", "data_source_clause"} <= _names(labels)
