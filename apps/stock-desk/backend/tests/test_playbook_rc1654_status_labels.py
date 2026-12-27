"""RC-1654: the playbook sentences show a status label and an optional source clause.

Ruling: ``work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md``
(RC-1660 T1～T6, RC-1667 T7～T9, RC-1671 L／L2, RC-1656′). Everything literal is
re-read from that file: the nine sentences by their bold heading and the 「…」 line
under it (``_after_bold``, never ``_item`` -- RC-1664: the label's own 「」 nest), the
label tables by their bold heading and the Markdown rows under it.

* the nine runtime values equal T1～T9, and each is the old sentence with only the
  status (and source) part replaced (RC-1656′ 第 1 點, 7f);
* their placeholders (第 2 點);
* the two functions (第 3 點): L ＋ L2, unknown values printed as they are, the
  clause decided on ``None`` and never on the string ``"none"``;
* the renderings of 第 7 點 a～e, on the engine, on ``same_day_warnings`` and on the
  service paths. 7a's T1 is the engine path only: the EMERGENCY path no longer
  renders T1 (RC-1713 測試 j, PR-D); its test below now pins RC-1710-B, and the
  rest of it lives in ``tests/test_playbook_rc1670_exit_no_data_note.py``.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from app.playbook import wording
from app.playbook.engine import evaluate
from app.playbook.models import (
    BatchState,
    FastMarketState,
    IndexSnapshot,
    MarketSnapshot,
    PlaybookEvaluation,
)
from app.playbook.service import M1_MARK_SUBJECT, same_day_warnings
from app.playbook.store import MARK_KIND_M1, EvaluationCommit, EvaluationMark
from tests import playbook_helpers as helper
from tests.exit_idempotency_helpers import TUESDAY as EXIT_TUESDAY
from tests.exit_idempotency_helpers import open_book, seed_held_book
from tests.n190_helpers import MON, QUIET_CLOSE, TUE, build, hold_shares
from tests.same_day_helpers import TUESDAY as DESK_TUESDAY
from tests.same_day_helpers import bars, open_desk
from tests.test_playbook_n190_wording import REPO, _after_bold

RULING = REPO / "work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md"

#: name: bold heading of its 逐字定稿 in the ruling.
SENTENCES: dict[str, str] = {
    "DATA_GAP_NOTE": "RC-1660-T1 DATA_GAP_NOTE 逐字定稿",
    "DATA_GAP_HOLDING_NOTE": "RC-1660-T2 DATA_GAP_HOLDING_NOTE 逐字定稿",
    "INDEX_DATA_GAP_NOTE": "RC-1660-T3 INDEX_DATA_GAP_NOTE 逐字定稿",
    "SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE": (
        "RC-1660-T4 SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE 逐字定稿"
    ),
    "SAME_DAY_EARLIER_SP_EVALUATED_NOTE": "RC-1660-T5 SAME_DAY_EARLIER_SP_EVALUATED_NOTE 逐字定稿",
    "SAME_DAY_EARLIER_M1_EVALUATED_NOTE": "RC-1660-T6 SAME_DAY_EARLIER_M1_EVALUATED_NOTE 逐字定稿",
    "FAST_MARKET_CARRIED_NOTE": "RC-1667-T7 FAST_MARKET_CARRIED_NOTE 逐字定稿",
    "FAST_MARKET_NO_HISTORY_NOTE": "RC-1667-T8 FAST_MARKET_NO_HISTORY_NOTE 逐字定稿",
    "INDEX_GAP_DEFER_NOTE": "RC-1667-T9 INDEX_GAP_DEFER_NOTE 逐字定稿",
}

#: The five that carry ``{source_clause}`` (RC-1656′ 第 2 點).
WITH_SOURCE = frozenset(
    {
        "DATA_GAP_NOTE",
        "DATA_GAP_HOLDING_NOTE",
        "INDEX_DATA_GAP_NOTE",
        "SAME_DAY_EARLIER_SP_EVALUATED_NOTE",
        "SAME_DAY_EARLIER_M1_EVALUATED_NOTE",
    }
)

#: The sentences as they stood before RC-1654 (wording.py at 7e7f3177, the SP one
#: joined across its two literals), for the derivation of RC-1656′ 第 1 點 / 7f.
OLD: dict[str, str] = {
    "DATA_GAP_NOTE": "{symbol} 資料狀態為 {status}（來源 {source}），依鐵律⑤當日不產生指令。",
    "DATA_GAP_HOLDING_NOTE": (
        "【停損今日無法評估】{symbol} 資料狀態為 {status}（來源 {source}），"
        "依鐵律⑤當日不產生指令；本檔目前持有部位，"
        "停損/停利（S/P 系列）今日無法依規則評估。"
    ),
    "INDEX_DATA_GAP_NOTE": (
        "加權指數資料狀態為 {status}（來源 {source}），M1 今日未評估、沿用前一狀態；當日不新開倉。"
    ),
    "SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE": (
        "{symbol} 本次資料狀態為 {status}，本次未重新評估這檔；"
        "指令帳冊中這檔的 {line_count} 筆買賣指令，"
        "是同一預定執行日稍早這檔資料可用時的評估已產生的指令，"
        "未因本次資料狀態而取消或修改，仍會照常以預定執行日開盤價在帳冊判定。"
    ),
    "SAME_DAY_EARLIER_SP_EVALUATED_NOTE": (
        "{symbol} 本次資料狀態為 {status}（來源 {source}"
        "），本次未重新評估這檔；"
        "同一預定執行日稍早已有一次評估用資料日 {data_date} 的可用資"
        "料評估過這檔持有部位的停損/停利（S/P 系列），"
        "指令帳冊中同一預定執行日沒有這檔的停損/停利賣出指令，"
        "稍早的評估結果未因本次資料狀態而取消或修改。"
        "該次評估依據資料日 {data_date} 的收盤價，"
        "不反映之後的價格變動。"
    ),
    "SAME_DAY_EARLIER_M1_EVALUATED_NOTE": (
        "加權指數本次資料狀態為 {status}（來源 {source}），"
        "本次未重新評估 M1；M1 與快市判定維持同一預定執行日稍早一次以資料日"
        " {data_date} 的可用資料評估的結果，"
        "本次評估不產生新的 R 系列進場指令，"
        "同一預定執行日稍早已產生的指令不因此取消或修改。"
    ),
    "FAST_MARKET_CARRIED_NOTE": (
        "加權指數資料狀態為 {status}，快市判定沿用前一次評估結果"
        "（{state}，依據資料日 {measured_on}）；"
        "資料缺漏不會使系統首次進入快市。"
    ),
    "FAST_MARKET_NO_HISTORY_NOTE": (
        "加權指數資料狀態為 {status}，尚無前一次快市判定可沿用，本次以「非快市」處理；"
        "資料缺漏不會使系統首次進入快市。"
    ),
    "INDEX_GAP_DEFER_NOTE": "M1 今日未評估（加權指數資料 {status}），本批順延第 {count} 次。",
}

OLD_WITH_SOURCE = " {status}（來源 {source}）"
NEW_WITH_SOURCE = "「{status_label}」{source_clause}"
OLD_STATUS_ONLY = " {status}"
NEW_STATUS_ONLY = "「{status_label}」"


def _table(marker: str) -> dict[str, str]:
    """The Markdown rows under the one bold line of the ruling holding ``marker``."""
    lines = RULING.read_text(encoding="utf-8").splitlines()
    (heading,) = [index for index, line in enumerate(lines) if marker in line and "**" in line]
    rows: dict[str, str] = {}
    for line in lines[heading + 1 :]:
        if not line.strip():
            if rows:
                break
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells == ["內部值", "標籤"] or set("".join(cells)) <= {"-"}:
            continue
        key, label = cells
        rows[key] = label
    return rows


L_TABLE = _table("RC-1671-L 狀態標籤共同字面表")
L2_TABLE = _table("RC-1671-L2 後端追加列（前端不收）")


# --- RC-1656′ 第 1 點: the runtime values are T1～T9 ------------------------------------


@pytest.mark.parametrize("name", sorted(SENTENCES))
def test_each_sentence_is_the_ruling_verbatim(name: str) -> None:
    assert getattr(wording, name) == _after_bold(RULING, SENTENCES[name])


@pytest.mark.parametrize("name", sorted(SENTENCES))
def test_each_sentence_is_the_old_one_with_only_the_status_part_replaced(name: str) -> None:
    """RC-1656′ 第 1 點 derivation and 7f: one replacement, nothing else differs."""
    old, new = OLD[name], getattr(wording, name)
    old_part, new_part = (
        (OLD_WITH_SOURCE, NEW_WITH_SOURCE)
        if name in WITH_SOURCE
        else (OLD_STATUS_ONLY, NEW_STATUS_ONLY)
    )
    assert old.count(old_part) == 1 and new.count(new_part) == 1
    assert old.replace(old_part, new_part) == new
    # 7f: the whole suffix after the status/source part is the old suffix verbatim.
    assert new.split(new_part, 1)[1] == old.split(old_part, 1)[1]
    assert new.split(new_part, 1)[0] == old.split(old_part, 1)[0]


# --- 第 2 點: placeholders ----------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(SENTENCES))
def test_placeholders_are_the_label_and_the_clause_only(name: str) -> None:
    fields = re.findall(r"{(\w+)}", getattr(wording, name))
    assert "status" not in fields and "source" not in fields
    assert fields.count("status_label") == 1
    assert fields.count("source_clause") == (1 if name in WITH_SOURCE else 0)


# --- 第 3 點: the two functions -----------------------------------------------------------


def test_the_label_tables_were_read() -> None:
    assert set(L_TABLE) == {"fresh", "backup", "cached_stale", "unavailable"}
    assert set(L2_TABLE) == {"insufficient_data"}


@pytest.mark.parametrize("status", sorted({**L_TABLE, **L2_TABLE}))
def test_the_label_function_is_l_plus_l2(status: str) -> None:
    assert wording.data_status_label(status) == {**L_TABLE, **L2_TABLE}[status]


@pytest.mark.parametrize("status", ["foo", "", "none", "UNAVAILABLE"])
def test_an_unknown_status_is_printed_as_it_is(status: str) -> None:
    """RC-1671: tripwire -- not hidden, not guessed. ``"none"`` is not special either."""
    assert wording.data_status_label(status) == status


def test_no_label_carries_quotes_or_a_freshness_claim() -> None:
    for label in {**L_TABLE, **L2_TABLE}.values():
        for banned in ("「", "」", "即時", "最新", "今日", "已更新"):
            assert banned not in label, (label, banned)


def test_the_source_clause_is_empty_only_without_an_input() -> None:
    assert wording.data_source_clause(None) == ""
    assert wording.data_source_clause("twse") == "（來源 twse）"


def test_a_real_source_named_none_is_printed() -> None:
    """RC-1663: decided on ``is None``; a real ``"none"`` stays visible as a tripwire."""
    assert wording.data_source_clause("none") == "（來源 none）"


# --- 第 7 點: renderings ----------------------------------------------------------------


def _has_word(text: str, word: str) -> bool:
    return re.search(rf"(?<![A-Za-z_]){word}(?![A-Za-z_])", text) is not None


def _assert_none_rendering(sentence: str, *, with_source: bool) -> None:
    """7a: 「資料不足」; no none / unavailable / insufficient_data, no 無來源."""
    assert "「資料不足」" in sentence
    for word in ("none", "unavailable", "insufficient_data"):
        assert not _has_word(sentence, word), (word, sentence)
    assert "無來源" not in sentence
    if with_source:
        assert "（來源" not in sentence


def _run(
    *,
    index: IndexSnapshot | None,
    markets: dict[str, MarketSnapshot] | None = None,
    batches: list[BatchState] | None = None,
    previous: FastMarketState | None = None,
) -> PlaybookEvaluation:
    return evaluate(
        data_date=helper.TUESDAY,
        calendar=helper.calendar(),
        params=helper.params(),
        index=index,
        markets=markets or {},
        batches=batches or [],
        symbols={},
        portfolio=helper.portfolio(),
        pending_buys=(),
        previous_fast_market=previous,
    )


def _starting(warnings: list[str], head: str) -> str:
    (found,) = [warning for warning in warnings if warning.startswith(head)]
    return found


def test_7a_t1_and_t2_without_a_snapshot() -> None:
    evaluation = _run(
        index=helper.index(),
        batches=[helper.planned("2330"), helper.batch("2317", cost="100", shares=300)],
    )
    t1 = _starting(evaluation.warnings, "2330 資料狀態為")
    t2 = _starting(evaluation.warnings, "【停損今日無法評估】2317 ")
    assert t1 == "2330 資料狀態為「資料不足」，依鐵律⑤當日不產生指令。"
    _assert_none_rendering(t1, with_source=True)
    _assert_none_rendering(t2, with_source=True)
    assert t2.endswith(OLD["DATA_GAP_HOLDING_NOTE"].split(OLD_WITH_SOURCE, 1)[1])


def test_7a_t3_t8_and_t9_without_an_index() -> None:
    evaluation = _run(
        index=None,
        markets={"2330": helper.market(close="100")},
        batches=[helper.planned("2330")],
    )
    t3 = _starting(evaluation.warnings, "加權指數資料狀態為「資料不足」，M1 ")
    t8 = _starting(evaluation.warnings, "加權指數資料狀態為「資料不足」，尚無")
    assert t3 == "加權指數資料狀態為「資料不足」，M1 今日未評估、沿用前一狀態；當日不新開倉。"
    _assert_none_rendering(t3, with_source=True)
    _assert_none_rendering(t8, with_source=False)
    assert evaluation.fast_market.carried_note == t8
    (deferral,) = evaluation.directives
    assert deferral.rule_id == "M1" and deferral.action == "defer"
    assert "M1 今日未評估（加權指數資料「資料不足」），本批順延第 1 次。" in deferral.rule_summary
    _assert_none_rendering(deferral.rule_summary, with_source=False)


def test_7a_t7_without_an_index() -> None:
    previous = FastMarketState(
        active=False,
        annualized_vol_20d=12.0,
        large_move_days=0,
        reason=None,
        measured_on=date(2026, 8, 10),
    )
    evaluation = _run(index=None, previous=previous)
    t7 = _starting(evaluation.warnings, "加權指數資料狀態為「資料不足」，快市")
    assert t7 == (
        "加權指數資料狀態為「資料不足」，快市判定沿用前一次評估結果"
        "（非快市，依據資料日 2026-08-10）；"
        "資料缺漏不會使系統首次進入快市。"
    )
    _assert_none_rendering(t7, with_source=False)


def test_7a_t9_on_the_r3_skip_line_too() -> None:
    evaluation = _run(
        index=None,
        markets={"2330": helper.market(close="100")},
        batches=[helper.planned("2330", defer_count=2)],
    )
    (skip,) = evaluation.directives
    assert skip.rule_id == "R3" and skip.action == "skip"
    assert "M1 今日未評估（加權指數資料「資料不足」），本批順延第 3 次" in skip.rule_summary
    _assert_none_rendering(skip.rule_summary, with_source=False)


def test_7a_t4_on_the_service_path(tmp_path: Path) -> None:
    """Run 1 logs 2330's R1; run 2 has no 2330 bar: T1 without a source, then T4."""
    desk = open_desk(tmp_path / "playbook.db", symbols=("2330", "2454"))
    desk.prices.seed("2454", bars("2454", 100.0))  # keeps the 依據資料日 on Tuesday
    desk.service.evaluate_today(today=DESK_TUESDAY)
    desk.prices.seed("2330", [])

    second = desk.service.evaluate_today(today=DESK_TUESDAY)

    t1 = "2330 資料狀態為「資料不足」，依鐵律⑤當日不產生指令。"
    position = second.warnings.index(t1)
    t4 = second.warnings[position + 1]
    assert t4.startswith("2330 本次資料狀態為「資料不足」，本次未重新評估這檔；")
    _assert_none_rendering(t4, with_source=False)


def test_7a_the_emergency_path_renders_rc1710_b_not_t1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``service.py`` EMERGENCY, rewritten by PR-D (RC-1713 測試 j): ``snapshot is None``
    -> RC-1710-B with the label and no clause; T1 and its consequence are gone."""
    db_path = tmp_path / "playbook.db"
    seed_held_book(db_path)
    book = open_book(db_path)
    monkeypatch.setattr(book.store, "list_batches", lambda: [])

    result = book.service.emergency_exit(today=EXIT_TUESDAY)

    assert result.warnings == [
        f"{symbol}第 1 批 {shares} 股的出清賣出指令已產生，並已算入本回執的批數與股數合計。"
        "這檔資料狀態為「資料不足」，目前沒有可用的日線資料，指令沒有參考價；"
        "結算依預定執行日 2026-08-12 的開盤資料判定，若該日仍沒有開盤資料，這筆會維持待結算。"
        for symbol, shares in (("2330", 300), ("2454", 200))
    ]
    for warning in result.warnings:
        _assert_none_rendering(warning, with_source=True)
        assert "不產生指令" not in warning
    # The directive itself still records the data layer's values as they are (RC-1668).
    assert {(line.data_status, line.source) for line in result.directives} == {
        ("unavailable", "none")
    }


def _stale_market(symbol: str) -> MarketSnapshot:
    return helper.market(symbol, close="100", status="cached_stale", source="twse").model_copy(
        update={"is_within_ttl": False}
    )


def test_7b_a_real_but_unusable_snapshot_keeps_its_source() -> None:
    index = helper.index(status="cached_stale", source="twse").model_copy(
        update={"is_within_ttl": False}
    )
    evaluation = _run(
        index=index,
        markets={"2330": _stale_market("2330"), "2317": _stale_market("2317")},
        batches=[helper.planned("2330"), helper.batch("2317", cost="100", shares=300)],
    )
    t1 = _starting(evaluation.warnings, "2330 資料狀態為")
    t2 = _starting(evaluation.warnings, "【停損今日無法評估】2317 ")
    t3 = _starting(evaluation.warnings, "加權指數資料狀態為「快取資料」（來源 twse）")
    assert t1 == "2330 資料狀態為「快取資料」（來源 twse），依鐵律⑤當日不產生指令。"
    assert t2.startswith("【停損今日無法評估】2317 資料狀態為「快取資料」（來源 twse），")
    assert t3 == (
        "加權指數資料狀態為「快取資料」（來源 twse），M1 今日未評估、沿用前一狀態；當日不新開倉。"
    )
    for sentence in evaluation.warnings:
        assert not _has_word(sentence, "cached_stale"), sentence


def test_7c_a_present_index_without_a_monthly_line() -> None:
    """``engine.py`` ``insufficient_data``: L2's label, the index's real source."""
    evaluation = _run(index=helper.index(monthly_line=None, source="yfinance"))
    assert (
        "加權指數資料狀態為「資料不足」（來源 yfinance），"
        "M1 今日未評估、沿用前一狀態；當日不新開倉。" in evaluation.warnings
    )
    for sentence in evaluation.warnings:
        assert not _has_word(sentence, "insufficient_data"), sentence


def test_7d_t5_and_t6_on_the_real_service_path(tmp_path: Path) -> None:
    """RC-1666: 15:05 reads live, 15:30 the cache inside the cooldown (QB-7 P-1)."""
    rig = build(tmp_path, {"2330": QUIET_CLOSE})
    hold_shares(rig, "2330", 1)
    rig.warm(["2330"], MON)
    rig.today(TUE, 15, 5, published=MON)

    second = rig.today(TUE, 15, 30, published=MON)

    t5 = _starting(second.warnings, "2330 本次資料狀態為")
    t6 = _starting(second.warnings, "加權指數本次資料狀態為")
    assert t5.startswith("2330 本次資料狀態為「快取資料」（來源 twse），本次未重新評估這檔；")
    assert t6.startswith("加權指數本次資料狀態為「快取資料」（來源 yfinance），本次未重新評估 M1；")
    for sentence in second.warnings:
        assert not _has_word(sentence, "cached_stale"), sentence


def test_7d_no_t6_without_an_index_but_t3_without_a_source() -> None:
    """RC-1666 guard: an M1 mark for the day, but no index -- T3's clause-less form
    stays and T6 is not rendered (dropping the ``None`` guard turns this red)."""
    evaluation = _run(index=None)
    mark = EvaluationMark(
        kind=MARK_KIND_M1,
        subject=M1_MARK_SUBJECT,
        execution_date=evaluation.execution_date,
        data_date=helper.TUESDAY,
    )
    warnings = same_day_warnings(
        evaluation,
        EvaluationCommit(written=[], logged=[], earlier_marks=frozenset({mark})),
        markets={},
        batches=[],
        portfolio=helper.portfolio(),
        index=None,
    )
    assert "加權指數資料狀態為「資料不足」，M1 今日未評估、沿用前一狀態；當日不新開倉。" in warnings
    assert not any(warning.startswith("加權指數本次資料狀態為") for warning in warnings)


def test_7e_an_unknown_status_is_printed_in_the_quotes() -> None:
    market = helper.market("2330", close="100", status="foo", source="twse")
    evaluation = _run(
        index=helper.index(), markets={"2330": market}, batches=[helper.planned("2330")]
    )
    assert "2330 資料狀態為「foo」（來源 twse），依鐵律⑤當日不產生指令。" in evaluation.warnings
