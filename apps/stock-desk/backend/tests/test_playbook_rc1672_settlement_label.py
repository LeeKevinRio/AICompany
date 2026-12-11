"""RC-1672: the settlement's 尚無開盤價 sentence shows a status label (RC-1700～RC-1706).

Ruling: ``work/reviews/2026-12-11-RC1672結算句逐字審-RC1700至RC1706-風控.md``. RC-1704
lists what has to be checkable by machine; this file follows its numbering:

* 第 1～3 點 -- S1 and C are re-read from the ruling (bold heading and the 「…」 line
  under it, ``_after_bold``, never ``_item``: RC-1664), their placeholders, and the
  derivation from the old sentence;
* 第 4～6 點 -- ``SETTLEMENT_NO_OPEN_PRICE.format(`` exists once in ``app/``, inside
  :func:`wording.settlement_no_open_price` (RC-1656″ 第 3-1 點), and both service
  call sites go through it with ``loaded.get(<symbol>, NOTHING_LOADED)``;
* a～h -- renderings on the function, on the real ``_settle_pending`` and on
  ``/today``'s N190-I anchor; N1／N1b after S1.

i (rewritten tests) and j (golden) are listed in the PR description.
"""

from __future__ import annotations

import ast
import re
import string
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.data.interface import DataStatus, PriceBar
from app.playbook import service as service_module
from app.playbook import wording
from app.playbook.models import Directive, PlaybookEvaluation, SettlementResult
from app.playbook.service import (
    NOTHING_LOADED,
    LoadedSeries,
    PlaybookService,
    with_earlier_sell_notes,
)
from tests.exit_idempotency_helpers import (
    FRIDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    Book,
    gapped_bars,
    hold,
    open_book,
)
from tests.n190_helpers import pending_sell, seed_pending
from tests.playbook_helpers import confirm_rule_set
from tests.test_playbook_n190_wording import REPO, RULED, _after_bold

RULING = REPO / "work/reviews/2026-12-11-RC1672結算句逐字審-RC1700至RC1706-風控.md"
S1_HEADING = "RC-1700-S1 SETTLEMENT_NO_OPEN_PRICE 逐字定稿"
C_HEADING = "RC-1700-C SETTLEMENT_SOURCE_CLAUSE 逐字定稿"

#: ``SETTLEMENT_NO_OPEN_PRICE`` before RC-1672 (wording.py at 8fc7c97f, both literals
#: joined), for the derivation of RC-1704 第 3 點 and the prefix / suffix of e.
OLD = (
    "{symbol} 預定執行日 {execution_date} 尚無日線開盤價（資料狀態 {status}／來源 {source}），"
    "本筆未結算，維持待結算狀態。"
)
OLD_PART = " {status}／來源 {source}"
NEW_PART = "「{status_label}」{source_clause}"

APP_ROOT = Path(wording.__file__).resolve().parents[1]
SERVICE_SOURCE = Path(service_module.__file__)
WORDING_SOURCE = Path(wording.__file__)
ENGINE_SOURCE = WORDING_SOURCE.with_name("engine.py")

CONSEQUENCE = "），本筆未結算，維持待結算狀態。"


def _bar(day: date = TUESDAY) -> PriceBar:
    return PriceBar(
        symbol="2330",
        market="TW",
        date=day,
        open=Decimal("100"),
        high=Decimal("100"),
        low=Decimal("100"),
        close=Decimal("100"),
        volume=1000,
        currency="TWD",
        as_of=datetime(2026, 8, 11, 8, tzinfo=UTC),
        source="twse",
    )


def _render(series: LoadedSeries, symbol: str = "2330", day: date = WEDNESDAY) -> str:
    return wording.settlement_no_open_price(symbol=symbol, execution_date=day, series=series)


def _has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![A-Za-z_]){word}(?![A-Za-z_])", text) is not None


def _assert_no_source(sentence: str) -> None:
    """a: 「資料不足」, no clause, none of the internal words."""
    assert "（資料狀態「資料不足」），本筆未結算，維持待結算狀態。" in sentence
    assert "／來源" not in sentence
    for word in ("none", "unavailable", "insufficient_data"):
        assert not _has_word(sentence, word), (word, sentence)


def _assert_frame(sentence: str, symbol: str = "2330", day: date = WEDNESDAY) -> None:
    """e: the old sentence's prefix and suffix, verbatim."""
    old_prefix = OLD.split(" {status}", 1)[0].format(symbol=symbol, execution_date=day.isoformat())
    old_suffix = OLD.split("{source}", 1)[1]
    assert old_prefix == f"{symbol} 預定執行日 {day.isoformat()} 尚無日線開盤價（資料狀態"
    assert old_suffix == CONSEQUENCE
    assert sentence.startswith(old_prefix + "「")
    assert sentence.endswith(old_suffix)


# --- RC-1704 第 1～3 點: the literals ------------------------------------------------------


def test_1_s1_and_c_are_the_ruling_verbatim() -> None:
    assert wording.SETTLEMENT_NO_OPEN_PRICE == _after_bold(RULING, S1_HEADING)
    assert wording.SETTLEMENT_SOURCE_CLAUSE == _after_bold(RULING, C_HEADING)


def test_1_both_are_registered_in_ruled_against_this_ruling() -> None:
    assert RULED["SETTLEMENT_NO_OPEN_PRICE"] == (RULING, S1_HEADING, True)
    assert RULED["SETTLEMENT_SOURCE_CLAUSE"] == (RULING, C_HEADING, True)


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}


def test_2_placeholders() -> None:
    assert _fields(wording.SETTLEMENT_NO_OPEN_PRICE) == {
        "symbol",
        "execution_date",
        "status_label",
        "source_clause",
    }
    assert _fields(wording.SETTLEMENT_SOURCE_CLAUSE) == {"source"}


def test_3_s1_is_the_old_sentence_with_only_the_status_and_source_part_replaced() -> None:
    new = wording.SETTLEMENT_NO_OPEN_PRICE
    assert OLD.count(OLD_PART) == 1 and new.count(NEW_PART) == 1
    assert OLD.replace(OLD_PART, NEW_PART) == new
    assert new.split(NEW_PART, 1)[0] == OLD.split(OLD_PART, 1)[0]
    assert new.split(NEW_PART, 1)[1] == OLD.split(OLD_PART, 1)[1]


# --- RC-1704 第 4～6 點 and RC-1656″ 第 3-1 / 3-2 點: the structure ----------------------------


def _app_sources() -> list[Path]:
    return sorted(APP_ROOT.rglob("*.py"))


def test_4_the_template_is_formatted_once_in_app_inside_the_s1_function() -> None:
    needle = "SETTLEMENT_NO_OPEN_PRICE.format("
    counts = {
        path: path.read_text(encoding="utf-8").count(needle)
        for path in _app_sources()
        if needle in path.read_text(encoding="utf-8")
    }
    assert counts == {WORDING_SOURCE: 1}
    assert SERVICE_SOURCE.read_text(encoding="utf-8").count(needle) == 0

    tree = ast.parse(WORDING_SOURCE.read_text(encoding="utf-8"))
    (function,) = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "settlement_no_open_price"
    ]
    inside = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute)
        and node.attr == "format"
        and isinstance(node.value, ast.Name)
        and node.value.id == "SETTLEMENT_NO_OPEN_PRICE"
    ]
    assert len(inside) == 1


def test_4_no_other_module_reads_the_template() -> None:
    """Neither ``wording.SETTLEMENT_NO_OPEN_PRICE`` nor an imported name outside ``wording``."""
    readers: list[str] = []
    for path in _app_sources():
        if path == WORDING_SOURCE:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                (isinstance(node, ast.Attribute) and node.attr == "SETTLEMENT_NO_OPEN_PRICE")
                or (isinstance(node, ast.Name) and node.id == "SETTLEMENT_NO_OPEN_PRICE")
                or (
                    isinstance(node, ast.ImportFrom)
                    and any(alias.name == "SETTLEMENT_NO_OPEN_PRICE" for alias in node.names)
                )
            ):
                readers.append(str(path.relative_to(APP_ROOT)))
    assert readers == []


def _calls_in(function: ast.FunctionDef) -> list[ast.Call]:
    return [node for node in ast.walk(function) if isinstance(node, ast.Call)]


def _called_name(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _function(path: Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    (found,) = [
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    return found


def test_5_both_service_sites_call_the_function_with_the_loaded_series() -> None:
    """RC-1704 第 5 點: ``_settle_pending`` and N190-I, each with ``loaded.get(<symbol>,
    NOTHING_LOADED)`` -- ``_settle_pending`` through its ``series`` local, bound to
    exactly that expression right before the opening price is looked up."""
    settle = _function(SERVICE_SOURCE, "_settle_pending")
    notes = _function(SERVICE_SOURCE, "with_earlier_sell_notes")
    for function, symbol_owner in ((settle, "directive"), (notes, "earlier")):
        (call,) = [c for c in _calls_in(function) if _called_name(c) == "settlement_no_open_price"]
        keywords = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
        assert keywords["symbol"] == f"{symbol_owner}.symbol"
        assert keywords["execution_date"] == f"{symbol_owner}.execution_date"
        expected = f"loaded.get({symbol_owner}.symbol, NOTHING_LOADED)"
        if function is settle:
            assert keywords["series"] == "series"
            bound = [
                ast.unparse(node.value)
                for node in ast.walk(settle)
                if isinstance(node, ast.Assign)
                and [ast.unparse(target) for target in node.targets] == ["series"]
            ]
            assert bound == [expected]
        else:
            assert keywords["series"] == expected


def test_5_n190_i_is_handed_the_settlements_own_loaded() -> None:
    """``evaluate_today`` passes ``run.loaded`` -- no second load (RC-1704 第 5 點)."""
    evaluate = _function(SERVICE_SOURCE, "evaluate_today")
    (call,) = [c for c in _calls_in(evaluate) if _called_name(c) == "with_earlier_sell_notes"]
    keywords = {keyword.arg: ast.unparse(keyword.value) for keyword in call.keywords}
    assert keywords["loaded"] == "run.loaded"


def test_6_no_none_comparison_in_engine_service_or_the_s1_function() -> None:
    for path in (ENGINE_SOURCE, SERVICE_SOURCE):
        assert path.read_text(encoding="utf-8").count('"none" if') == 0, path
    function = _function(WORDING_SOURCE, "settlement_no_open_price")
    constants = [
        node.value
        for node in ast.walk(function)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert all(value.strip().lower() != "none" for value in constants)
    assert "'none'" not in ast.unparse(function) and '"none"' not in ast.unparse(function)


def test_3_1_the_function_uses_the_label_function_and_not_t1_to_t6s_clause() -> None:
    """RC-1656″ 第 3-1 / 3-2 點: the label from ``data_status_label``; the clause on
    ``series.bars`` alone; never ``data_source_clause``, never ``series.status``
    outside the label call."""
    function = _function(WORDING_SOURCE, "settlement_no_open_price")
    names = [_called_name(call) for call in _calls_in(function)]
    assert names.count("data_status_label") == 1
    assert "data_source_clause" not in names
    (label_call,) = [c for c in _calls_in(function) if _called_name(c) == "data_status_label"]
    assert [ast.unparse(arg) for arg in label_call.args] == ["series.status"]
    status_reads = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute) and ast.unparse(node) == "series.status"
    ]
    assert len(status_reads) == 1
    (choice,) = [node for node in ast.walk(function) if isinstance(node, ast.IfExp)]
    assert ast.unparse(choice.test) == "series.bars"


def test_3_1_only_one_s1_function_was_added() -> None:
    """RC-1656″ 第 3-1 點: one function; nothing else in ``wording`` formats C."""
    text = WORDING_SOURCE.read_text(encoding="utf-8")
    assert text.count("SETTLEMENT_SOURCE_CLAUSE.format(") == 1
    for path in _app_sources():
        if path != WORDING_SOURCE:
            assert "SETTLEMENT_SOURCE_CLAUSE" not in path.read_text(encoding="utf-8"), path


# --- a～e: renderings -----------------------------------------------------------------------


_NOTHING: dict[str, LoadedSeries] = {}

NO_SOURCE_SERIES = {
    "not-loaded": _NOTHING.get("2330", NOTHING_LOADED),
    "empty-unavailable-none": LoadedSeries([], "unavailable", "none"),
}


@pytest.mark.parametrize("case", sorted(NO_SOURCE_SERIES))
def test_a_without_bars_there_is_no_source(case: str) -> None:
    sentence = _render(NO_SOURCE_SERIES[case])
    assert sentence == (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「資料不足」），"
        "本筆未結算，維持待結算狀態。"
    )
    _assert_no_source(sentence)
    _assert_frame(sentence)


def test_b_bars_but_not_that_day() -> None:
    stale = _render(LoadedSeries([_bar()], "cached_stale", "twse", None, False))
    assert "（資料狀態「快取資料」／來源 twse），" in stale
    assert "cached_stale" not in stale
    assert stale == (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「快取資料」／來源 twse），"
        "本筆未結算，維持待結算狀態。"
    )
    fresh = _render(LoadedSeries([_bar()], "fresh", "twse"))
    assert "「主要源」／來源 twse" in fresh
    backup = _render(LoadedSeries([_bar()], "backup", "finmind"))
    assert "「備援源」／來源 finmind" in backup
    for sentence in (stale, fresh, backup):
        _assert_frame(sentence)


def test_c_a_real_source_named_none_is_printed() -> None:
    """Tripwire: the clause is decided on ``bars``, never on the string ``"none"``."""
    sentence = _render(LoadedSeries([_bar()], "fresh", "none"))
    assert "／來源 none" in sentence
    _assert_frame(sentence)


def test_d_an_unknown_status_is_printed_in_the_quotes() -> None:
    sentence = _render(LoadedSeries([_bar()], "foo", "twse"))
    assert "「foo」／來源 twse" in sentence
    _assert_frame(sentence)


# --- f: the real _settle_pending ----------------------------------------------------------


def _book(tmp_path: Path, *, close: float = 100.0) -> Book:
    """2330 held (cost 100); its series never traded on WEDNESDAY."""
    book = open_book(tmp_path / "playbook.db")
    book.prices.seed("2330", gapped_bars("2330", close, missing={WEDNESDAY}))
    hold(book.store, "2330", 1, shares=300)
    return book


def _stuck_sell() -> Directive:
    return pending_sell("2330", 1, data_date=TUESDAY, execution_date=WEDNESDAY)


def _drop_on_first_load(
    service: PlaybookService, monkeypatch: pytest.MonkeyPatch, symbol: str
) -> None:
    """The settlement's load comes back without ``symbol`` -- the ``NOTHING_LOADED``
    path; later loads (``/today``'s evaluation series) are left as they are."""
    real = service._load_symbol_bars
    calls: list[int] = []

    def load(symbols: list[str], *, today: date) -> dict[str, LoadedSeries]:
        loaded = real(symbols, today=today)
        calls.append(1)
        if len(calls) == 1:
            loaded.pop(symbol, None)
        return loaded

    monkeypatch.setattr(service, "_load_symbol_bars", load)


def _stale(book: Book) -> None:
    book.prices.status = DataStatus.CACHED_STALE
    book.prices.source = "twse"
    book.prices.is_within_ttl = True


def test_f_a_symbol_the_settlement_did_not_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = _book(tmp_path)
    seed_pending(book.store, _stuck_sell())
    _drop_on_first_load(book.service, monkeypatch, "2330")

    result = book.service.settle_pending(today=THURSDAY)

    (line,) = result.unsettled
    assert line.reason == (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「資料不足」），"
        "本筆未結算，維持待結算狀態。"
    )
    _assert_no_source(line.reason)
    assert result.warnings[0] == line.reason


def test_f_a_symbol_the_ladder_has_nothing_for(tmp_path: Path) -> None:
    """The fake ladder's own empty answer: ``[]``, ``unavailable``, ``none``."""
    book = _book(tmp_path)
    book.prices.seed("2330", [])
    seed_pending(book.store, _stuck_sell())

    result = book.service.settle_pending(today=THURSDAY)

    (line,) = result.unsettled
    _assert_no_source(line.reason)
    _assert_frame(line.reason)


def test_f_a_cached_stale_series_without_that_day(tmp_path: Path) -> None:
    book = _book(tmp_path)
    _stale(book)
    seed_pending(book.store, _stuck_sell())

    result = book.service.settle_pending(today=THURSDAY)

    (line,) = result.unsettled
    assert line.reason == (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「快取資料」／來源 twse），"
        "本筆未結算，維持待結算狀態。"
    )
    assert "cached_stale" not in line.reason
    assert result.warnings[0] == line.reason


# --- g: the N190-I anchor on /today ---------------------------------------------------------


def _note_for(later: list[Directive]) -> str:
    items = [
        wording.SETTLEMENT_EARLIER_SELL_BATCH_ITEM.format(
            symbol=line.symbol,
            batch_no=line.batch_no,
            rule_id=line.rule_id,
            shares=line.shares,
            execution_date=line.execution_date.isoformat(),
        )
        for line in later
    ]
    return wording.SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE.format(later_items="、".join(items))


def _assert_in_place(settlement: SettlementResult) -> None:
    """N190-C7: each reason is its own mirror, in order; nothing inserted after them."""
    count = len(settlement.unsettled)
    assert settlement.warnings[:count] == [line.reason for line in settlement.unsettled]
    assert len(settlement.warnings) == count + 1
    assert settlement.settled == []
    assert settlement.warnings[count] == wording.SETTLEMENT_SUMMARY_NONE_JUDGED.format(
        pending=count
    )


def _today_with_a_later_sell(book: Book) -> tuple[PlaybookEvaluation, Directive]:
    """THURSDAY's ``/today``: the stuck WEDNESDAY S1 is unsettled, close 88 issues a
    later S1 for the same batch (FRIDAY), so N190-I applies."""
    confirm_rule_set(book.store)
    stuck = _stuck_sell()
    seed_pending(book.store, stuck)
    evaluation = book.service.evaluate_today(today=THURSDAY)
    assert evaluation.settlement is not None
    later = [
        line
        for line in evaluation.directives
        if line.symbol == "2330" and line.batch_no == 1 and line.action == "sell"
    ]
    assert [(line.rule_id, line.execution_date) for line in later] == [("S1", FRIDAY)]
    return evaluation, stuck


G_SCENARIOS = {
    "not-loaded": (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「資料不足」），"
        "本筆未結算，維持待結算狀態。"
    ),
    "cached_stale": (
        "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「快取資料」／來源 twse），"
        "本筆未結算，維持待結算狀態。"
    ),
}


@pytest.mark.parametrize("scenario", sorted(G_SCENARIOS))
def test_g_today_appends_n190_i_to_the_exact_s1_rendering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    book = _book(tmp_path, close=88.0)
    if scenario == "not-loaded":
        _drop_on_first_load(book.service, monkeypatch, "2330")
    else:
        _stale(book)

    evaluation, stuck = _today_with_a_later_sell(book)

    settlement = evaluation.settlement
    assert settlement is not None
    (position,) = [i for i, line in enumerate(settlement.unsettled) if line.directive == stuck]
    later = [
        line for line in evaluation.directives if line.symbol == "2330" and line.action == "sell"
    ]
    expected = G_SCENARIOS[scenario] + _note_for(later)
    assert settlement.unsettled[position].reason == expected
    assert settlement.warnings[position] == expected
    _assert_in_place(settlement)


G_DIRECT = {
    "fresh": "（資料狀態「主要源」／來源 twse），",
    "foo": "（資料狀態「foo」／來源 twse），",
}


@pytest.mark.parametrize("case", sorted(G_DIRECT))
def test_g_n190_i_on_what_settle_pending_actually_produced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """b's ``fresh`` and d's ``foo``. ``ProviderResult`` refuses a status outside
    ``DataStatus``, so ``foo`` is put on the series the ladder returned, after it."""
    part = G_DIRECT[case]
    book = _book(tmp_path)
    book.prices.source = "twse"
    if case == "foo":
        real = book.service._load_symbol_bars

        def load(symbols: list[str], *, today: date) -> dict[str, LoadedSeries]:
            return {
                symbol: series._replace(status="foo")
                for symbol, series in real(symbols, today=today).items()
            }

        monkeypatch.setattr(book.service, "_load_symbol_bars", load)
    stuck = _stuck_sell()
    seed_pending(book.store, stuck)
    run = book.service._settle_pending(THURSDAY)
    later = pending_sell("2330", 1, data_date=THURSDAY, execution_date=FRIDAY, shares=77)

    noted = with_earlier_sell_notes(run.result, logged=[later], loaded=run.loaded)

    s1 = f"2330 預定執行日 2026-08-12 尚無日線開盤價{part}本筆未結算，維持待結算狀態。"
    (line,) = noted.unsettled
    assert run.result.unsettled[0].reason == s1
    assert line.reason == s1 + _note_for([later])
    assert noted.warnings[0] == line.reason
    _assert_in_place(noted)


# --- h: N1／N1b after S1 ---------------------------------------------------------------------


def _exit_book(tmp_path: Path) -> Book:
    book = _book(tmp_path)
    book.store.set_cash(Decimal("0"))
    return book


S1_EXIT = (
    "2330 預定執行日 2026-08-12 尚無日線開盤價（資料狀態「主要源」／來源 fake），"
    "本筆未結算，維持待結算狀態。"
)


def test_h_n1b_follows_s1(tmp_path: Path) -> None:
    book = _exit_book(tmp_path)
    book.service.emergency_exit(today=TUESDAY)  # E = WEDNESDAY, never traded

    thursday = book.service.settle_pending(today=THURSDAY)

    assert [line.reason for line in thursday.unsettled] == [
        S1_EXIT + wording.SETTLEMENT_EXIT_STALE_REOPEN_NOTE
    ]
    assert thursday.warnings[0] == thursday.unsettled[0].reason


def test_h_n1_follows_s1(tmp_path: Path) -> None:
    book = _exit_book(tmp_path)
    book.service.emergency_exit(today=TUESDAY)
    book.service.emergency_exit(today=THURSDAY)  # 判準 Z: a later line for FRIDAY

    thursday = book.service.settle_pending(today=THURSDAY)

    later = wording.SETTLEMENT_EXIT_STALE_LATER.format(later_dates=FRIDAY.isoformat())
    assert [line.reason for line in thursday.unsettled] == [
        S1_EXIT + wording.SETTLEMENT_EXIT_STALE_NOTE.format(batch_clause=later)
    ]


def test_the_fixture_series_has_bars_but_not_wednesday() -> None:
    """The books above: bars came back (so S1 carries a source), WEDNESDAY is missing."""
    bars = gapped_bars("2330", 100.0, missing={WEDNESDAY})
    assert bars and all(bar.date != WEDNESDAY for bar in bars)
