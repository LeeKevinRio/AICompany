"""ADR-0048 (with 修訂一): the REBALANCE line states the closes it actually summed.

The line's ``data_status`` is the most pessimistic status among the summed
snapshots (Decision 1), its ``data_date`` the earliest bar date among them
(Decision 3), and its ``data_reason`` is composed by ``wording.py`` alone from
the per-symbol inputs (Decision 4; wording fixed verbatim by RC-1857 第二部分).
With nothing summed it is ``unavailable`` on ``as_of`` with the empty-input
sentence (Decision 5); an empty book never makes the recomputation fail
(RC-1884). Every failure of that work happens before any store write
(修訂一 M-2, M-3; Z-18, Z-19).

Test names carry the ADR-0048 附錄 item they discharge (Z-1 ... Z-19).
"""

from __future__ import annotations

import ast
import inspect
import itertools
import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.data.gate_wording as gate_wording
import app.data.service as data_service
import app.playbook.service as service_module
import app.services.market as market_module
from app.api.deps import get_playbook_service
from app.data.interface import DataStatus, Market, ProviderResult
from app.main import app
from app.playbook import wording
from app.playbook.models import (
    Directive,
    FastMarketState,
    MarketSnapshot,
    PlaybookEvaluation,
    PortfolioState,
)
from app.playbook.service import (
    REBALANCE_EMPTY_INPUT_STATUS,
    REBALANCE_STATUS_ORDER,
    PlaybookService,
    RebalanceBarAfterAsOfError,
    RebalanceProvenance,
    rebalance_provenance,
)
from app.playbook.store import PlaybookStore
from tests.api_helpers import CLIENT_HEADERS, FakePriceService, recent_bars
from tests.playbook_helpers import params as make_params
from tests.test_playbook_n190_wording import B1_FRAGMENT

#: The quarter end the service-level tests run on (a Thursday).
AS_OF = date(2026, 12, 31)
DAY = date(2026, 12, 30)
EARLIER = date(2026, 12, 29)
HISTORY = 40
_PROVIDER_AS_OF = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)

#: The label a ``fresh`` input would be shown with -- never in a REBALANCE reason (AC1).
FRESH_LABEL = wording.data_status_label("fresh")

#: RC-1857 第一部分 (the frontend's generic sentence): Z-14′ keeps it out of wording.py.
GENERIC_SENTENCE_HEAD = "本列的部位市值依各持倉的收盤價與帳冊持股數推算"

WORDING_SOURCE = Path(wording.__file__)
APP_ROOT = Path(service_module.__file__).resolve().parents[1]

#: Symbols that appear in none of the reasons below, so a substring count is exact.
SYMBOLS = ("1101", "2317", "2330", "2454", "3008", "6505")

STATUSES = tuple(REBALANCE_STATUS_ORDER)


# --- helpers ---------------------------------------------------------------------------------


def _snap(
    symbol: str,
    status: str = "fresh",
    reason: str | None = None,
    day: date = DAY,
) -> MarketSnapshot:
    return MarketSnapshot(
        symbol=symbol,
        data_date=day,
        close=Decimal("100"),
        change_pct=None,
        ma25=None,
        bias25=None,
        data_status=status,
        source="twse",
        data_reason=reason,
        is_within_ttl=True if status == "cached_stale" else None,
    )


def _mixed(*sources: str) -> str:
    """The data layer's own spliced-sources sentence for a series written by ``sources``."""
    bars = []
    for offset, source in enumerate(sources):
        bars += recent_bars([1.0], source=source, end=EARLIER + timedelta(days=offset))
    reason = data_service.mixed_sources_reason(bars)
    assert reason is not None
    return reason


class _Fill(dict[str, str]):
    """``str.format_map`` filler: every placeholder becomes a neutral token."""

    def __missing__(self, key: str) -> str:
        return "X"


def _literal(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "X" for part in node.values
        )
    return None


def _source_reason_literals(path: Path) -> list[str]:
    """Every literal passed as ``reason=`` or bound to a ``*_REASON`` name in ``path``."""
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.keyword) and node.arg == "reason":
            text = _literal(node.value)
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id.endswith("_REASON")
            for target in node.targets
        ):
            text = _literal(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id.endswith("_REASON")
        ):
            text = _literal(node.value)
        else:
            continue
        if text:
            found.append(text)
    return found


def _module_reason_constants(*modules: Any) -> list[str]:
    """Every ``*_REASON`` string constant of ``modules``, placeholders filled."""
    return [
        value.format_map(_Fill())
        for module in modules
        for name, value in sorted(vars(module).items())
        if name.endswith("_REASON") and isinstance(value, str)
    ]


def _data_layer_atoms() -> list[str]:
    """Z-6′ fixture, single sentences: read from the data layer's own definitions.

    A superset of what can reach a summed snapshot: the constants of the ladder
    (``app.data.service``), of the admission/currency gate (``gate_wording``) and
    of ``load_bars`` (``app.services.market``), plus every literal a provider
    adapter states as its ``reason`` (read from the adapters' source, so a new
    sentence joins the fixture by itself). Only a series with bars is summed,
    and ``load_bars`` forwards such a series' reason verbatim.
    """
    constants = _module_reason_constants(data_service, gate_wording, market_module)
    gate = gate_wording.EQUITY_GATE_WORDING
    constants += [
        text.format_map(_Fill())
        for text in (
            *gate.symbol_not_admitted.values(),
            gate.equity_path_index_symbol,
            *gate.unit_mismatch.values(),
            *gate.unit_missing.values(),
            gate.cache_unit_rejected,
        )
    ]
    providers = Path(data_service.__file__).parent / "providers"
    literals = [
        text
        for path in [*sorted(providers.glob("*.py")), Path(data_service.__file__)]
        for text in _source_reason_literals(path)
    ]
    return sorted({*constants, *literals})


def _data_layer_reasons() -> list[str]:
    """Z-6′ fixture: the atoms, the spliced-sources sentence, and how the ladder joins them.

    ``_combine_reasons`` is what a cached answer's reason is made of (every
    declined rung's sentence, then the splice disclosure), so single sentences,
    pairs and each sentence with a splice disclosure are all included.
    """
    atoms = _data_layer_atoms()
    mixed = [_mixed("twse", "tpex"), _mixed("tpex", "twse", "finmind")]
    combine = data_service._combine_reasons
    joined: set[str | None] = {combine([atom]) for atom in atoms}
    joined |= {combine([a, b]) for a, b in itertools.permutations(atoms, 2)}
    joined |= {combine([atom, splice]) for atom in atoms for splice in mixed}
    joined |= {combine([data_service.RECENT_ATTEMPT_FAILED_REASON, splice]) for splice in mixed}
    return sorted({*atoms, *mixed, *(text for text in joined if text is not None)})


DATA_LAYER_ATOMS = _data_layer_atoms()
DATA_LAYER_REASONS = _data_layer_reasons()

#: Z-6′ third kind: strings the data layer does not produce, none with the fresh label.
ARBITRARY_REASONS = (
    "",
    "沒有句號的說明",
    "第一句。 第二句。",
    "含「引號」與；分號的說明。",
    "plain ascii reason",
)


def _assert_invariants(snapshots: Sequence[MarketSnapshot], as_of: date) -> str | None:
    """Every property ADR-0048 states about one REBALANCE line, on one input."""
    provenance = rebalance_provenance(snapshots, as_of=as_of)
    reason = wording.rebalance_data_reason(provenance.inputs)
    if not snapshots:
        assert provenance == RebalanceProvenance(REBALANCE_EMPTY_INPUT_STATUS, as_of, ())
        assert reason == wording.REBALANCE_EMPTY_INPUT_REASON
        return reason

    by_symbol = {snapshot.symbol: snapshot for snapshot in snapshots}
    statuses = {snapshot.data_status for snapshot in snapshots}
    dates = {snapshot.data_date for snapshot in snapshots}
    # Z-3: the worst status, always one of the inputs'.
    assert provenance.data_status in statuses
    assert provenance.data_status == max(statuses, key=REBALANCE_STATUS_ORDER.__getitem__)
    # Z-4: the earliest bar date, never after as_of.
    assert provenance.data_date == min(dates) <= as_of
    # Z-5: one input per symbol, in symbol order.
    assert [item.symbol for item in provenance.inputs] == sorted(by_symbol)

    # Z-17: None exactly when all fresh, no reason and one date.
    quiet = (
        all(s.data_status == "fresh" and not s.data_reason for s in by_symbol.values())
        and len(dates) == 1
    )
    assert (reason is None) == quiet
    if reason is None:
        return None

    # Z-6′: never the fresh label, never B-1's fragment.
    assert FRESH_LABEL not in reason
    assert B1_FRAGMENT not in reason
    for symbol, snapshot in by_symbol.items():
        listed = (
            int(snapshot.data_status != "fresh")
            + int(bool(snapshot.data_reason))
            + int(len(dates) > 1)
        )
        # Named in every section that concerns it, and once per section (Z-5, Z-17).
        assert reason.count(symbol) == listed
        if snapshot.data_status != "fresh":
            label = wording.data_status_label(snapshot.data_status)
            assert f"{symbol}「{label}」" in reason
        if snapshot.data_reason:
            assert snapshot.data_reason in reason
        if len(dates) > 1:
            assert f"{symbol} {snapshot.data_date.isoformat()}" in reason
    return reason


# --- Z-2 / Z-3: the order and the worst status ------------------------------------------------


def test_z2_the_order_covers_exactly_three_statuses_worst_last() -> None:
    assert set(REBALANCE_STATUS_ORDER) == {"fresh", "backup", "cached_stale"}
    assert (
        REBALANCE_STATUS_ORDER["fresh"]
        < REBALANCE_STATUS_ORDER["backup"]
        < REBALANCE_STATUS_ORDER["cached_stale"]
    )


@pytest.mark.parametrize(
    "status", ["unavailable", "insufficient_data", "demo", "FRESH", "", "stale"]
)
def test_z2_any_other_status_raises_rather_than_maps(status: str) -> None:
    with pytest.raises(ValueError, match="outside"):
        rebalance_provenance([_snap("2330"), _snap("2454", status)], as_of=AS_OF)


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (("fresh",), "fresh"),
        (("fresh", "fresh", "fresh"), "fresh"),
        (("fresh", "backup"), "backup"),
        (("backup", "backup"), "backup"),
        (("fresh", "cached_stale"), "cached_stale"),
        (("cached_stale",), "cached_stale"),
        (("backup", "cached_stale"), "cached_stale"),
        (("cached_stale", "backup", "fresh"), "cached_stale"),
    ],
)
def test_z3_the_line_takes_the_worst_input_status(statuses: tuple[str, ...], expected: str) -> None:
    snapshots = [_snap(symbol, status) for symbol, status in zip(SYMBOLS, statuses, strict=False)]
    provenance = rebalance_provenance(snapshots, as_of=AS_OF)
    assert provenance.data_status == expected
    assert provenance.data_status in statuses


def test_z3_every_status_combination_yields_an_input_status() -> None:
    for count in (1, 2, 3, 4):
        for combo in itertools.product(STATUSES, repeat=count):
            snapshots = [
                _snap(symbol, status) for symbol, status in zip(SYMBOLS, combo, strict=False)
            ]
            status = rebalance_provenance(snapshots, as_of=AS_OF).data_status
            assert status in combo
            assert REBALANCE_STATUS_ORDER[status] == max(REBALANCE_STATUS_ORDER[s] for s in combo)


# --- Z-4 / Z-19 (function level): the earliest bar date, never after as_of --------------------


def test_z4_the_line_takes_the_earliest_bar_date() -> None:
    snapshots = [_snap("2330", day=DAY), _snap("2454", day=EARLIER), _snap("1101", day=AS_OF)]
    provenance = rebalance_provenance(snapshots, as_of=AS_OF)
    assert provenance.data_date == EARLIER
    assert provenance.data_date <= AS_OF


def test_z4_a_bar_on_as_of_itself_is_allowed() -> None:
    assert rebalance_provenance([_snap("2330", day=AS_OF)], as_of=AS_OF).data_date == AS_OF


@pytest.mark.parametrize(
    "days",
    [
        (AS_OF + timedelta(days=1),),
        (DAY, AS_OF + timedelta(days=1)),
        (AS_OF + timedelta(days=1), AS_OF + timedelta(days=3)),
    ],
    ids=["single", "partial", "all"],
)
def test_z19_a_bar_after_as_of_raises(days: tuple[date, ...]) -> None:
    snapshots = [_snap(symbol, day=day) for symbol, day in zip(SYMBOLS, days, strict=False)]
    late = [(snap.symbol, snap.data_date) for snap in snapshots if snap.data_date > AS_OF]
    with pytest.raises(RebalanceBarAfterAsOfError, match="after as_of") as caught:
        rebalance_provenance(snapshots, as_of=AS_OF)
    _assert_m3(caught.value, late)


def _assert_m3(error: RebalanceBarAfterAsOfError, late: Sequence[tuple[str, date]]) -> None:
    """Z-19 補充 (RC-1881): the M-3 stop is its own type and names as_of and every late bar."""
    assert type(error) is RebalanceBarAfterAsOfError
    assert isinstance(error, ValueError)
    assert error.as_of == AS_OF
    assert error.late == tuple(sorted(late))
    message = str(error)
    assert AS_OF.isoformat() in message
    for symbol, day in late:
        assert f"{symbol} {day.isoformat()}" in message


@pytest.mark.parametrize("unknown_first", [True, False], ids=["unknown-first", "unknown-after"])
def test_z19_e1_an_unknown_status_outranks_a_late_bar(unknown_first: bool) -> None:
    """Z-19 補充二 (修訂一補充之二 E-1): Z-2's check comes before M-3, whatever the order.

    One input carries both an unknown status and a bar after ``as_of``; the
    error is a plain ``ValueError`` and never the M-3 stop.
    """
    unknown = _snap("2330", "unavailable")
    late = _snap("2454", day=AS_OF + timedelta(days=1))
    snapshots = [unknown, late] if unknown_first else [late, unknown]

    with pytest.raises(ValueError, match="outside") as caught:
        rebalance_provenance(snapshots, as_of=AS_OF)

    assert type(caught.value) is ValueError
    assert not isinstance(caught.value, RebalanceBarAfterAsOfError)


def test_z1_one_symbol_in_several_batches_counts_once() -> None:
    reason = _mixed("twse", "tpex")
    once = rebalance_provenance([_snap("2330", "backup", reason)], as_of=AS_OF)
    thrice = rebalance_provenance([_snap("2330", "backup", reason)] * 3, as_of=AS_OF)
    assert thrice == once
    assert len(thrice.inputs) == 1


def test_z1_two_different_snapshots_of_one_symbol_raise() -> None:
    with pytest.raises(ValueError, match="two different snapshots"):
        rebalance_provenance([_snap("2330", "fresh"), _snap("2330", "backup")], as_of=AS_OF)


def test_z1_a_repeated_symbol_never_reaches_the_sentence() -> None:
    item = wording.RebalanceInput("2330", "backup", None, DAY)
    with pytest.raises(ValueError, match="duplicate symbol"):
        wording.rebalance_data_reason([item, item])


# --- Z-5: the sentence, verbatim (RC-1857 第二部分, examples 1-3 and the empty input) ---------


def test_z5_example_1_one_backup_the_rest_fresh_one_date() -> None:
    snapshots = [_snap("2330"), _snap("2454", "backup"), _snap("1101")]
    assert _assert_invariants(snapshots, AS_OF) == "收盤價資料狀態：2454「備援源」。"


def test_z5_example_2_a_shared_splice_one_cache_dates_differ() -> None:
    splice = _mixed("twse", "tpex")
    snapshots = [
        _snap("2454", "cached_stale", day=date(2026, 12, 9)),
        _snap("2330", reason=splice, day=date(2026, 12, 10)),
        _snap("1101", reason=splice, day=date(2026, 12, 10)),
    ]
    assert _assert_invariants(snapshots, date(2026, 12, 11)) == (
        "收盤價資料狀態：2454「快取資料」。"
        "1101、2330的資料說明：這段日線資料由多個來源拼接（twse、tpex），每筆保留原本的來源；"
        "不同來源的價格處理方式可能不同，接合處的數值可能出現落差。"
        "各檔收盤價日期：1101 2026-12-10、2330 2026-12-10、2454 2026-12-09；"
        "本列依據資料日為其中最早的一天。"
    )


def test_z5_example_3_mixed_reasons_one_date() -> None:
    splice = _mixed("twse", "tpex")
    snapshots = [
        _snap("6505", reason=splice),
        _snap("2330", "backup"),
        _snap("2317", "cached_stale", data_service.RECENT_ATTEMPT_FAILED_REASON),
        _snap("2454", reason=splice),
    ]
    assert _assert_invariants(snapshots, AS_OF) == (
        "收盤價資料狀態：2317「快取資料」、2330「備援源」。"
        "2317的資料說明：最近一次向來源取得資料未成功，暫以本機快取回覆。"
        "2454、6505的資料說明：這段日線資料由多個來源拼接（twse、tpex），每筆保留原本的來源；"
        "不同來源的價格處理方式可能不同，接合處的數值可能出現落差。"
    )


def test_z5_z7_the_empty_input_sentence_verbatim() -> None:
    assert wording.REBALANCE_EMPTY_INPUT_REASON == (
        "本列計算時沒有計入任何持倉，沒有使用任何收盤價，因此沒有收盤價資料可揭露；"
        "關於持倉收盤價推算的說明不適用於本列。"
    )
    assert wording.rebalance_data_reason([]) == wording.REBALANCE_EMPTY_INPUT_REASON


def test_z5_the_templates_verbatim() -> None:
    assert wording.REBALANCE_STATUS_SECTION == "收盤價資料狀態：{status_items}。"
    assert wording.REBALANCE_STATUS_ITEM == "{symbol}「{status_label}」"
    assert wording.REBALANCE_REASON_SECTION == "{symbols}的資料說明：{reason}"
    assert wording.REBALANCE_DATES_SECTION == (
        "各檔收盤價日期：{date_items}；本列依據資料日為其中最早的一天。"
    )
    assert wording.REBALANCE_DATE_ITEM == "{symbol} {date}"
    assert wording.REBALANCE_LIST_SEPARATOR == "、"


def test_z5_a_full_stop_is_added_only_when_missing() -> None:
    snapshots = [_snap("2330", reason="沒有句號的說明"), _snap("2454", reason="已有句號。")]
    assert _assert_invariants(snapshots, AS_OF) == (
        "2330的資料說明：沒有句號的說明。2454的資料說明：已有句號。"
    )


def test_z5_groups_are_keyed_on_the_complete_original_string() -> None:
    first = data_service.RECENT_ATTEMPT_FAILED_REASON
    longer = data_service._combine_reasons([first, _mixed("twse", "tpex")])
    assert longer is not None and longer.startswith(first.rstrip("。"))
    reason = _assert_invariants([_snap("2454", reason=longer), _snap("2330", reason=first)], AS_OF)
    assert reason == f"2330的資料說明：{first}2454的資料說明：{longer}"


def test_z5_the_order_does_not_depend_on_the_input_order() -> None:
    splice = _mixed("twse", "tpex")
    snapshots = [
        _snap("6505", "backup", splice, EARLIER),
        _snap("1101", "cached_stale", None, DAY),
        _snap("2330", "fresh", splice, DAY),
        _snap("2454", "fresh", "另一句說明。", DAY),
    ]
    answers = {
        wording.rebalance_data_reason(rebalance_provenance(list(order), as_of=AS_OF).inputs)
        for order in itertools.permutations(snapshots)
    }
    assert len(answers) == 1


# --- Z-6′ / Z-17: the input space --------------------------------------------------------------


def test_z6_the_fixture_reads_the_data_layer_definitions() -> None:
    assert data_service.RECENT_ATTEMPT_FAILED_REASON in DATA_LAYER_ATOMS
    assert data_service.MERGE_READBACK_FAILED_REASON in DATA_LAYER_ATOMS
    assert gate_wording.CACHE_UNIT_REJECTED_REASON in DATA_LAYER_ATOMS
    assert (
        gate_wording.UNIT_MISSING_REASON_TW.format(provider="X") in DATA_LAYER_ATOMS
    )  # W-c', the one gate sentence a cached answer with bars can carry
    assert _mixed("twse", "tpex") in DATA_LAYER_REASONS
    # The adapters' own literals are part of it (read from their source).
    providers = Path(data_service.__file__).parent / "providers"
    adapter_literals = {
        text for path in providers.glob("*.py") for text in _source_reason_literals(path)
    }
    assert adapter_literals
    assert adapter_literals <= set(DATA_LAYER_ATOMS)


def test_z6_no_fixture_reason_carries_the_fresh_label() -> None:
    """Z-6′: if this fails, Z-5 (verbatim quoting) and Z-6′ conflict -- stop and ask 風控."""
    offending = [reason for reason in DATA_LAYER_REASONS if FRESH_LABEL in reason]
    assert offending == []


def test_z6_no_fixture_reason_carries_the_b1_fragment() -> None:
    """RC-1887: as above, for ADR-0040 QB-13's B-1 fragment."""
    offending = [reason for reason in DATA_LAYER_REASONS if B1_FRAGMENT in reason]
    assert offending == []


def test_z6_the_arbitrary_reasons_are_neutral() -> None:
    for reason in ARBITRARY_REASONS:
        assert FRESH_LABEL not in reason
        assert B1_FRAGMENT not in reason
        assert not any(symbol in reason for symbol in SYMBOLS)


def test_z6_the_symbols_appear_in_no_fixture_reason() -> None:
    """Precondition of the exact symbol counts in :func:`_assert_invariants`."""
    for reason in DATA_LAYER_REASONS:
        assert not any(symbol in reason for symbol in SYMBOLS), reason


def test_z6_wording_holds_no_b1_fragment_and_no_generic_sentence() -> None:
    """Z-6′ (QB-13 count stays 0) and Z-14′ (the generic sentence lives in the frontend only)."""
    text = WORDING_SOURCE.read_text(encoding="utf-8")
    assert text.count(B1_FRAGMENT) == 0
    assert GENERIC_SENTENCE_HEAD not in text


def test_z6_z17_every_fixture_reason_under_every_status() -> None:
    """Each data-layer reason, alone and shared, on one date and on two."""
    for reason in DATA_LAYER_REASONS:
        for status in STATUSES:
            _assert_invariants([_snap("2330", status, reason)], AS_OF)
            _assert_invariants(
                [_snap("2330", status, reason), _snap("2454", "fresh", reason, EARLIER)], AS_OF
            )


def test_z6_z17_the_exhaustive_table() -> None:
    """1-3 symbols x status x reason (None / two data-layer sentences) x two dates.

    Every case is also run with its first symbol repeated, as a second batch of
    the same holding: the answer may not change.
    """
    reasons = (None, data_service.RECENT_ATTEMPT_FAILED_REASON, _mixed("twse", "tpex"))
    options = list(itertools.product(STATUSES, reasons, (DAY, EARLIER)))
    for count in (1, 2, 3):
        for combo in itertools.product(options, repeat=count):
            snapshots = [
                _snap(symbol, status, reason, day)
                for symbol, (status, reason, day) in zip(SYMBOLS, combo, strict=False)
            ]
            once = _assert_invariants(snapshots, AS_OF)
            assert _assert_invariants([*snapshots, snapshots[0]], AS_OF) == once


@pytest.mark.parametrize("seed", range(200))
def test_z6_z17_random_books(seed: int) -> None:
    """Property run: 0-6 symbols, 1-3 batches each, any reason kind, shuffled."""
    rng = random.Random(seed)
    pool: list[str | None] = [None, *ARBITRARY_REASONS, *DATA_LAYER_REASONS]
    symbols = rng.sample(SYMBOLS, rng.randint(0, len(SYMBOLS)))
    shared = rng.choice(DATA_LAYER_REASONS)
    snapshots: list[MarketSnapshot] = []
    for symbol in symbols:
        reason = shared if rng.random() < 0.3 else rng.choice(pool)
        snapshot = _snap(
            symbol,
            rng.choice(STATUSES),
            reason,
            AS_OF - timedelta(days=rng.choice((0, 1, 1, 1, 4))),
        )
        snapshots += [snapshot] * rng.randint(1, 3)
    rng.shuffle(snapshots)
    answer = _assert_invariants(snapshots, AS_OF)
    rng.shuffle(snapshots)
    assert _assert_invariants(snapshots, AS_OF) == answer


def test_z7_the_empty_input() -> None:
    _assert_invariants([], AS_OF)
    assert rebalance_provenance([], as_of=AS_OF) == RebalanceProvenance("unavailable", AS_OF, ())


def _line_reason(snapshots: Sequence[MarketSnapshot]) -> str | None:
    """The REBALANCE line's ``data_reason`` for ``snapshots``, through both functions."""
    return wording.rebalance_data_reason(rebalance_provenance(snapshots, as_of=AS_OF).inputs)


@pytest.mark.parametrize(
    ("status", "others"),
    [
        ("fresh", ()),
        ("fresh", (("2454", "fresh", None, DAY),)),
        ("fresh", (("2454", "fresh", None, EARLIER),)),
        ("backup", (("2454", "fresh", None, DAY),)),
        ("cached_stale", (("2454", "backup", "另一句說明。", EARLIER),)),
        ("fresh", (("2454", "fresh", "另一句說明。", DAY), ("1101", "cached_stale", None, DAY))),
    ],
    ids=["alone", "all-fresh", "two-dates", "backup", "with-a-reason", "three-symbols"],
)
def test_z17_an_empty_reason_reads_exactly_as_none(
    status: str, others: tuple[tuple[str, str, str | None, date], ...]
) -> None:
    """Z-17 補充 (修訂一補充 M-4 補充): ``""`` and ``None`` give the same ``data_reason``."""
    rest = [_snap(*other) for other in others]
    with_none = _line_reason([_snap("2330", status, None), *rest])
    with_empty = _line_reason([_snap("2330", status, ""), *rest])
    assert with_empty == with_none
    # The empty string is never quoted as a section of its own.
    assert with_empty is None or "2330的資料說明" not in with_empty


@pytest.mark.parametrize("blank", [" ", "  ", "\t", "　", " 　 "])
def test_z17_a_whitespace_only_reason_is_quoted_verbatim(blank: str) -> None:
    """Z-17 補充 (M-4 補充): whitespace is not ``None``; it is copied into section B as is."""
    alone = _line_reason([_snap("2330", reason=blank)])
    assert alone is not None
    assert alone == f"2330的資料說明：{blank}。"

    beside = _line_reason([_snap("2454", "backup"), _snap("2330", reason=blank)])
    assert beside is not None
    assert beside == f"收盤價資料狀態：2454「備援源」。2330的資料說明：{blank}。"


# --- Z-1 / Z-16 / Z-18: where the work is done ------------------------------------------------


def _calls(name: str) -> list[tuple[Path, ast.AST]]:
    found: list[tuple[Path, ast.AST]] = []
    for path in sorted(APP_ROOT.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if called == name:
                found.append((path, node))
    return found


@pytest.mark.parametrize("name", ["rebalance_provenance", "rebalance_data_reason"])
def test_z1_z16_one_call_site_inside_rebalance(name: str) -> None:
    calls = _calls(name)
    assert [path.name for path, _ in calls] == ["service.py"]
    source = inspect.getsource(PlaybookService.rebalance)
    assert source.count(f"{name}(") == 1


def test_z1_not_in_the_engine_or_the_store() -> None:
    for module in ("engine.py", "store.py"):
        text = (APP_ROOT / "playbook" / module).read_text(encoding="utf-8")
        assert "rebalance_provenance" not in text
        assert "rebalance_data_reason" not in text


def test_z18_the_work_precedes_set_total_deploy_and_nothing_is_added_after() -> None:
    lines = inspect.getsource(PlaybookService.rebalance).splitlines()

    def at(fragment: str) -> int:
        (index,) = [number for number, line in enumerate(lines) if fragment in line]
        return index

    deploy = at("self._store.set_total_deploy(")
    record = at("self._store.record_directives(")
    assert at("rebalance_provenance(") < deploy
    assert at("wording.rebalance_data_reason(") < deploy
    assert at("Directive(") < deploy
    assert deploy < record
    between = "\n".join(lines[deploy:record])
    assert "provenance" not in between
    assert "data_reason" not in between


# --- integration: rebalance, the store and the API -------------------------------------------


class PerSymbolPrices:
    """A ``PriceService`` whose answer is set per symbol and returned as set.

    No range filter on purpose: a bar dated after ``end`` reaches the service,
    which is how Z-19 is exercised (the real adapters filter, see the report).
    """

    def __init__(self) -> None:
        self.answers: dict[str, ProviderResult] = {}

    def answer(
        self,
        symbol: str,
        *,
        close: float,
        last: date,
        status: DataStatus = DataStatus.FRESH,
        reason: str | None = None,
    ) -> None:
        self.answers[symbol] = ProviderResult(
            bars=recent_bars([close] * HISTORY, symbol=symbol, end=last, source="twse"),
            status=status,
            as_of=_PROVIDER_AS_OF,
            source="twse",
            staleness_minutes=0,
            is_within_ttl=True if status is DataStatus.CACHED_STALE else None,
            reason=reason,
        )

    def get_daily_bars(self, symbol: str, market: Market, start: date, end: date) -> ProviderResult:
        return self.answers[symbol]

    def get_cached_bars(
        self, symbol: str, market: Market, start: date, end: date
    ) -> ProviderResult:
        raise AssertionError("rebalance reads through the ladder, never cache-only")


@dataclass
class Desk:
    service: PlaybookService
    store: PlaybookStore
    prices: PerSymbolPrices


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    store = PlaybookStore(db_path=tmp_path / "playbook.db")
    prices = PerSymbolPrices()
    index = FakePriceService()
    service = PlaybookService(
        store=store, market_resolver={"TW": prices}, index_resolver={"TW": index, "US": index}
    )
    return Desk(service=service, store=store, prices=prices)


def _hold(desk: Desk, symbol: str, *, shares: int, batch_nos: Sequence[int] = (1,)) -> None:
    desk.store.ensure_batches([symbol], batches_per_target=3)
    for batch_no in batch_nos:
        batch = desk.store.get_batch(symbol, batch_no)
        assert batch is not None
        desk.store.save_batch(
            batch.model_copy(
                update={
                    "status": "open",
                    "entry_date": date(2026, 7, 1),
                    "cost": Decimal("60"),
                    "shares": shares,
                    "remaining_shares": shares,
                    "peak_close": Decimal("100"),
                }
            )
        )


def _state(store: PlaybookStore) -> tuple[Decimal, str | None, datetime | None]:
    """TOTAL_DEPLOY's three state keys: value, source, timestamp."""
    portfolio: PortfolioState = store.portfolio_state()
    return portfolio.total_deploy, portfolio.total_deploy_source, portfolio.total_deploy_set_at


def _overshooting_book(desk: Desk, *, last_2454: date = EARLIER) -> None:
    """Two holdings worth 200,000 against 10,000 cash: TOTAL_DEPLOY 147,000, overshoot."""
    splice = _mixed("twse", "tpex")
    _hold(desk, "2330", shares=1000, batch_nos=(1, 2))
    _hold(desk, "2454", shares=1000)
    desk.prices.answer("2330", close=50.0, last=DAY, reason=splice)
    desk.prices.answer("2454", close=100.0, last=last_2454, status=DataStatus.CACHED_STALE)
    desk.store.set_capital(cash=Decimal("10000"), total_deploy=Decimal("500000"), source="initial")


def _rebalance_rows(store: PlaybookStore) -> list[dict[str, Any]]:
    return [row for row in store.directive_log() if row["rule_id"] == "REBALANCE"]


def test_z4_z17_rebalance_writes_the_worst_status_earliest_date_and_the_reason(desk: Desk) -> None:
    _overshooting_book(desk)

    result = desk.service.rebalance(today=AS_OF)

    assert result.status == "ok"
    (line,) = result.directives
    expected_reason = (
        "收盤價資料狀態：2454「快取資料」。"
        f"2330的資料說明：{_mixed('twse', 'tpex')}"
        "各檔收盤價日期：2330 2026-12-30、2454 2026-12-29；本列依據資料日為其中最早的一天。"
    )
    assert (line.data_status, line.data_reason) == ("cached_stale", expected_reason)
    assert line.data_date == EARLIER <= AS_OF
    assert line.execution_date == AS_OF
    # Z-11: the source literal is unchanged.
    assert line.source == "playbook_rebalance"
    (row,) = _rebalance_rows(desk.store)
    assert (row["data_status"], row["data_reason"], row["data_date"], row["execution_date"]) == (
        "cached_stale",
        expected_reason,
        EARLIER.isoformat(),
        AS_OF.isoformat(),
    )
    assert row["source"] == "playbook_rebalance"


def test_z17_an_all_fresh_book_on_one_date_writes_no_reason(desk: Desk) -> None:
    _hold(desk, "2330", shares=1000)
    desk.prices.answer("2330", close=100.0, last=DAY)
    desk.store.set_capital(cash=Decimal("10000"), total_deploy=Decimal("500000"), source="initial")

    (line,) = desk.service.rebalance(today=AS_OF).directives

    assert (line.data_status, line.data_reason, line.data_date) == ("fresh", None, DAY)
    (row,) = _rebalance_rows(desk.store)
    assert (row["data_status"], row["data_reason"], row["data_date"]) == (
        "fresh",
        None,
        DAY.isoformat(),
    )


def test_z7_rc1884_an_empty_book_without_overshoot_still_recomputes(desk: Desk) -> None:
    """RC-1884: no open batch is an ordinary quarter end -- ok, TOTAL_DEPLOY written, no row."""
    desk.store.set_capital(cash=Decimal("100000"), total_deploy=Decimal("500000"), source="initial")
    before = len(desk.store.directive_log())

    result = desk.service.rebalance(today=AS_OF)

    assert result.status == "ok"
    assert result.directives == []
    assert result.deployed_value == Decimal("0")
    assert result.new_total_deploy == Decimal("70000.00")
    value, source, stamped = _state(desk.store)
    assert (value, source) == (Decimal("70000.00"), service_module.REBALANCE_SOURCE)
    assert stamped is not None
    assert len(desk.store.directive_log()) == before


def test_z7_a_closed_batch_is_not_an_input(desk: Desk) -> None:
    """Only open batches with shares are summed: a sold-out holding leaves the input empty."""
    _hold(desk, "2330", shares=1000)
    batch = desk.store.get_batch("2330", 1)
    assert batch is not None
    desk.store.save_batch(batch.model_copy(update={"status": "closed", "remaining_shares": 0}))
    # Loaded (every listed symbol is), but never summed.
    desk.prices.answer("2330", close=100.0, last=DAY, status=DataStatus.BACKUP)
    desk.store.set_capital(cash=Decimal("-1000"), total_deploy=Decimal("500000"), source="initial")

    (line,) = desk.service.rebalance(today=AS_OF).directives

    assert (line.data_status, line.data_reason) == (
        "unavailable",
        wording.REBALANCE_EMPTY_INPUT_REASON,
    )


def test_z7_an_empty_book_with_negative_cash_writes_the_unavailable_line(desk: Desk) -> None:
    """Decision 5, constructed through the store (S-4: see the report on reachability)."""
    desk.store.set_capital(cash=Decimal("-1000"), total_deploy=Decimal("500000"), source="initial")

    result = desk.service.rebalance(today=AS_OF)

    (line,) = result.directives
    assert (line.data_status, line.data_date, line.execution_date) == ("unavailable", AS_OF, AS_OF)
    assert line.data_reason == wording.REBALANCE_EMPTY_INPUT_REASON
    assert line.source == "playbook_rebalance"
    (row,) = _rebalance_rows(desk.store)
    assert (row["data_status"], row["data_reason"], row["data_date"]) == (
        "unavailable",
        wording.REBALANCE_EMPTY_INPUT_REASON,
        AS_OF.isoformat(),
    )


def _boom(*_: object, **__: object) -> Any:
    raise RuntimeError("injected")


def _remove_the_overshoot(desk: Desk) -> None:
    """On :func:`_overshooting_book`: 1,000,000 cash puts TOTAL_DEPLOY above the 200,000 held."""
    desk.store.set_capital(
        cash=Decimal("1000000"), total_deploy=Decimal("500000"), source="initial"
    )


def test_z18_the_no_overshoot_book_really_does_not_overshoot(desk: Desk) -> None:
    """Control for the ``*-no-overshoot`` cases below: unpatched, it recomputes and adds no row."""
    _overshooting_book(desk)
    _remove_the_overshoot(desk)
    before_log = desk.store.directive_log()

    result = desk.service.rebalance(today=AS_OF)

    assert result.status == "ok"
    assert result.directives == []
    assert result.overshoot is None
    assert result.deployed_value is not None and result.new_total_deploy is not None
    assert Decimal("0") < result.deployed_value < result.new_total_deploy
    assert _state(desk.store)[:2] == (result.new_total_deploy, service_module.REBALANCE_SOURCE)
    assert desk.store.directive_log() == before_log


@pytest.mark.parametrize(
    ("target", "overshoot"),
    [
        ((service_module, "rebalance_provenance"), True),
        ((wording, "rebalance_data_reason"), True),
        ((service_module, "rebalance_provenance"), False),
        # Z-18 補充 (修訂一補充 M-2 補充): the composer is called without overshoot too.
        ((wording, "rebalance_data_reason"), False),
    ],
    ids=[
        "provenance-overshoot",
        "composer-overshoot",
        "provenance-no-overshoot",
        "composer-no-overshoot",
    ],
)
def test_z18_an_error_in_the_work_writes_nothing(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, target: tuple[Any, str], overshoot: bool
) -> None:
    _overshooting_book(desk)
    if not overshoot:
        _remove_the_overshoot(desk)
    before_state = _state(desk.store)
    before_log = desk.store.directive_log()
    monkeypatch.setattr(*target, _boom)

    with pytest.raises(RuntimeError, match="injected"):
        desk.service.rebalance(today=AS_OF)

    assert _state(desk.store) == before_state
    assert desk.store.directive_log() == before_log


@pytest.mark.parametrize(
    "late",
    [("2454",), ("2330",), ("2330", "2454")],
    ids=["single", "partial", "all"],
)
def test_z19_a_bar_after_as_of_stops_the_rebalance_before_any_write(
    desk: Desk, late: tuple[str, ...]
) -> None:
    _overshooting_book(desk)
    for symbol in late:
        desk.prices.answer(symbol, close=100.0, last=AS_OF + timedelta(days=1))
    before_state = _state(desk.store)
    before_log = desk.store.directive_log()

    with pytest.raises(RebalanceBarAfterAsOfError, match="after as_of") as caught:
        desk.service.rebalance(today=AS_OF)

    _assert_m3(caught.value, [(symbol, AS_OF + timedelta(days=1)) for symbol in late])

    assert _state(desk.store) == before_state
    assert desk.store.directive_log() == before_log


def test_z10_an_earlier_rebalance_row_is_left_as_it_was(desk: Desk) -> None:
    """Decision 7: the old row (fresh, no reason, data_date = as_of) is never rewritten."""
    params = make_params()
    legacy = Directive(
        symbol="—",
        batch_no=None,
        action="none",
        shares=0,
        rule_id="REBALANCE",
        rule_summary="舊列",
        data_date=date(2026, 9, 30),
        execution_date=date(2026, 9, 30),
        reference_price=None,
        limit_low=None,
        limit_high=None,
        limit_note=wording.REBALANCE_NO_ORDER_NOTE,
        data_status="fresh",
        source="playbook_rebalance",
    )
    desk.store.record_directives(
        PlaybookEvaluation(
            data_date=legacy.data_date,
            execution_date=legacy.execution_date,
            mode="normal",
            mode_reason="舊列",
            is_schedule_day=False,
            fast_market=FastMarketState(
                active=False, annualized_vol_20d=None, large_move_days=0, reason=None
            ),
            rules_version=params.version,
            params=params,
            directives=[legacy],
            effects=[],
            warnings=[],
            snapshot=[],
        )
    )
    (old,) = _rebalance_rows(desk.store)
    _overshooting_book(desk)

    desk.service.rebalance(today=AS_OF)

    first, new = _rebalance_rows(desk.store)
    assert first == old
    assert (first["data_status"], first["data_reason"]) == ("fresh", None)
    assert new["data_status"] == "cached_stale"


# --- Z-8: the API answer and the directive log agree ------------------------------------------


@pytest.fixture
def api_desk(tmp_path: Path) -> Iterator[tuple[TestClient, Desk]]:
    store = PlaybookStore(db_path=tmp_path / "playbook.db")
    prices = PerSymbolPrices()
    index = FakePriceService()
    service = PlaybookService(
        store=store, market_resolver={"TW": prices}, index_resolver={"TW": index, "US": index}
    )
    app.dependency_overrides[get_playbook_service] = lambda: service
    try:
        with TestClient(app, headers=CLIENT_HEADERS, raise_server_exceptions=False) as client:
            yield client, Desk(service=service, store=store, prices=prices)
    finally:
        app.dependency_overrides.clear()


def test_z8_z17_the_api_answer_matches_the_directive_log(
    api_desk: tuple[TestClient, Desk],
) -> None:
    client, desk = api_desk
    # The endpoint runs on today's UTC date; the bars end before it.
    today = datetime.now(UTC).date()
    _hold(desk, "2330", shares=1000)
    _hold(desk, "2454", shares=1000)
    desk.prices.answer("2330", close=50.0, last=today - timedelta(days=1), status=DataStatus.BACKUP)
    desk.prices.answer("2454", close=100.0, last=today - timedelta(days=2))
    desk.store.set_capital(cash=Decimal("10000"), total_deploy=Decimal("500000"), source="initial")

    response = client.post("/api/playbook/rebalance")

    assert response.status_code == 200
    (entry,) = response.json()["directives"]
    line = entry["directive"]
    (row,) = _rebalance_rows(desk.store)
    earliest = (today - timedelta(days=2)).isoformat()
    expected_reason = (
        "收盤價資料狀態：2330「備援源」。"
        f"各檔收盤價日期：2330 {(today - timedelta(days=1)).isoformat()}、2454 {earliest}；"
        "本列依據資料日為其中最早的一天。"
    )
    for record in (line, row):
        assert record["data_status"] == "backup"
        assert record["data_reason"] == expected_reason
        assert record["data_date"] == earliest
        assert record["execution_date"] == today.isoformat()
        assert record["source"] == "playbook_rebalance"
    assert FRESH_LABEL not in response.text


def test_z18_rc1883_the_api_answers_a_failed_rebalance_with_a_plain_500(
    api_desk: tuple[TestClient, Desk],
) -> None:
    """RC-1883 第 1 點: what the endpoint answers when the provenance check raises."""
    client, desk = api_desk
    today = datetime.now(UTC).date()
    _hold(desk, "2330", shares=1000)
    desk.prices.answer("2330", close=100.0, last=today + timedelta(days=1))
    desk.store.set_capital(cash=Decimal("10000"), total_deploy=Decimal("500000"), source="initial")
    before_state = _state(desk.store)

    response = client.post("/api/playbook/rebalance")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "Internal Server Error"
    assert _state(desk.store) == before_state
    assert desk.store.directive_log() == []
