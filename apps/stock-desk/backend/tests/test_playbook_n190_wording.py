"""N-190 字面: every sentence is the risk ruling verbatim, re-read from the file (N190-C6).

Sources (ADR-0040 標頭「來源簡稱」):

* [風控-1104] ``work/reviews/2026-11-04-N190重裁-風控.md`` -- N190-I and its two
  item formats;
* [風控-1105] ``work/reviews/2026-11-05-N177修復與N190字面裁示-風控.md`` -- B-2, B-4 as
  first ruled (the file itself is unchanged);
* [風控-1211] ``work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md``
  -- RC-1660-T5 / T6, B-4 and B-2 with their status and source parts rewritten
  (RC-1656′ 第 1 點), which supersede the 1105 wording;
* [風控-1211b] ``work/reviews/2026-12-11-RC1670出清揭露句逐字審-RC1710至RC1716-風控.md``
  -- RC-1710-B, the EMERGENCY_EXIT no-data sentence (RC-1713 第 1、3 點). Not one
  of RC-1656′'s nine; listed on its own.
* [風控-1211c] ``work/reviews/2026-12-11-RC1672結算句逐字審-RC1700至RC1706-風控.md``
  -- RC-1700-S1 ``SETTLEMENT_NO_OPEN_PRICE`` and RC-1700-C ``SETTLEMENT_SOURCE_CLAUSE``,
  the sentence N190-I is appended to (RC-1704 第 1 點).
* [風控-1211d]
  ``work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md``
  -- RC-1730-A ``SETTLEMENT_SUMMARY`` and RC-1730-B ``SETTLEMENT_SUMMARY_NONE_JUDGED``,
  the settlement summary (PR-E, RC-1734 I1). Its 第二節 (PR-F) has no ruled heading.
* [風控-1211f] ``work/reviews/2026-12-11-PR-F出清版HOLDING_NOTE複核-RC1747至RC1749-風控.md``
  -- RC-1747 ``DATA_GAP_HOLDING_EXIT_COVERED_NOTE`` (RC-1712, PR-F). Re-read from this
  file's heading only, never from the draft or the earlier ruling (RC-1746 J1, RC-1749).

B-1's three sentences are not implemented (ADR-0040 Decision 10, QB-13).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.playbook import wording

REPO = Path(__file__).resolve().parents[4]
RULING_1104 = REPO / "work/reviews/2026-11-04-N190重裁-風控.md"
RULING_1211 = REPO / "work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md"
RULING_1211B = REPO / "work/reviews/2026-12-11-RC1670出清揭露句逐字審-RC1710至RC1716-風控.md"
RULING_1211C = REPO / "work/reviews/2026-12-11-RC1672結算句逐字審-RC1700至RC1706-風控.md"
RULING_1211D = (
    REPO
    / "work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md"
)
RULING_1211F = REPO / "work/reviews/2026-12-11-PR-F出清版HOLDING_NOTE複核-RC1747至RC1749-風控.md"
WORDING_SOURCE = Path(wording.__file__)


def _after_bold(path: Path, marker: str) -> str:
    """The first 「…」 paragraph after the one bold line of ``path`` holding ``marker``."""
    lines = path.read_text(encoding="utf-8").splitlines()
    (heading,) = [index for index, line in enumerate(lines) if marker in line and "**" in line]
    body = next(line for line in lines[heading + 1 :] if line.startswith("「"))
    assert body.endswith("」")
    return body[1:-1]


def _item(path: Path, marker: str) -> str:
    """The first 「…」 on the one line of ``path`` that contains ``marker``."""
    (line,) = [line for line in path.read_text(encoding="utf-8").splitlines() if marker in line]
    found = re.search(r"「([^」]*)」", line)
    assert found is not None
    return found.group(1)


RULED: dict[str, tuple[Path, str, bool]] = {
    # name: (file, marker, whether the marker names a bold heading)
    "SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE": (
        RULING_1104,
        "`SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE`（N190-I，逐字定稿）",
        True,
    ),
    "SETTLEMENT_EARLIER_SELL_BATCH_ITEM": (RULING_1104, "- 逐批列：「", False),
    "SETTLEMENT_EARLIER_SELL_SYMBOL_ITEM": (RULING_1104, "- S2 列：「", False),
    "SAME_DAY_EARLIER_SP_EVALUATED_NOTE": (
        RULING_1211,
        "RC-1660-T5 SAME_DAY_EARLIER_SP_EVALUATED_NOTE 逐字定稿",
        True,
    ),
    "SAME_DAY_EARLIER_M1_EVALUATED_NOTE": (
        RULING_1211,
        "RC-1660-T6 SAME_DAY_EARLIER_M1_EVALUATED_NOTE 逐字定稿",
        True,
    ),
    # RC-1710-B nests 「」, so only the bold heading may find it (RC-1664, never _item).
    "EMERGENCY_EXIT_NO_DATA_NOTE": (
        RULING_1211B,
        "RC-1710-B EMERGENCY_EXIT 缺資料揭露句逐字定稿",
        True,
    ),
    "SETTLEMENT_NO_OPEN_PRICE": (
        RULING_1211C,
        "RC-1700-S1 SETTLEMENT_NO_OPEN_PRICE 逐字定稿",
        True,
    ),
    "SETTLEMENT_SOURCE_CLAUSE": (
        RULING_1211C,
        "RC-1700-C SETTLEMENT_SOURCE_CLAUSE 逐字定稿",
        True,
    ),
    "SETTLEMENT_SUMMARY": (
        RULING_1211D,
        "RC-1730-A SETTLEMENT_SUMMARY 逐字定稿",
        True,
    ),
    "SETTLEMENT_SUMMARY_NONE_JUDGED": (
        RULING_1211D,
        "RC-1730-B 結算摘要句判定0筆變體 逐字定稿",
        True,
    ),
    # RC-1747 nests 「」 too, so the bold heading only (RC-1749).
    "DATA_GAP_HOLDING_EXIT_COVERED_NOTE": (
        RULING_1211F,
        "RC-1747 DATA_GAP_HOLDING_EXIT_COVERED_NOTE 逐字定稿",
        True,
    ),
}


def _ruled(name: str) -> str:
    path, marker, bold = RULED[name]
    return _after_bold(path, marker) if bold else _item(path, marker)


@pytest.mark.parametrize("name", sorted(RULED))
def test_every_n190_sentence_is_the_ruling_verbatim(name: str) -> None:
    assert getattr(wording, name) == _ruled(name)


#: 風控 2026-11-04 第二節之 2 自查: N190-I contains none of these, and no exemption.
N190_I_FORBIDDEN = (
    "需",
    "應",
    "建議",
    "務必",
    "盡快",
    "否則",
    "安全",
    "已取消",
    "已撤單",
    "你已買進",
    "對應",
)


@pytest.mark.parametrize(
    "name",
    [
        "SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE",
        "SETTLEMENT_EARLIER_SELL_BATCH_ITEM",
        "SETTLEMENT_EARLIER_SELL_SYMBOL_ITEM",
    ],
)
def test_n190_i_carries_no_forbidden_word(name: str) -> None:
    sentence = getattr(wording, name)
    for banned in N190_I_FORBIDDEN:
        assert banned not in sentence, (name, banned)


def test_n190_i_states_both_possibilities_and_that_nothing_is_ordered() -> None:
    sentence = wording.SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE
    assert "本系統不下單" in sentence
    assert "若已賣出且成交" in sentence and "若尚未賣出" in sentence
    assert re.findall(r"{(\w+)}", sentence) == ["later_items"]


def test_the_item_formats_take_the_lines_own_values() -> None:
    assert re.findall(r"{(\w+)}", wording.SETTLEMENT_EARLIER_SELL_BATCH_ITEM) == [
        "symbol",
        "batch_no",
        "rule_id",
        "shares",
        "execution_date",
    ]
    assert re.findall(r"{(\w+)}", wording.SETTLEMENT_EARLIER_SELL_SYMBOL_ITEM) == [
        "symbol",
        "rule_id",
        "shares",
        "execution_date",
    ]


#: 風控 2026-11-05 B-1 自查 (the list B-2 and B-4 are held to as well).
B_FORBIDDEN = ("需", "應", "建議", "務必", "盡快", "否則", "安全", "對應")


@pytest.mark.parametrize(
    "name", ["SAME_DAY_EARLIER_SP_EVALUATED_NOTE", "SAME_DAY_EARLIER_M1_EVALUATED_NOTE"]
)
def test_b2_and_b4_carry_no_forbidden_word(name: str) -> None:
    sentence = getattr(wording, name)
    for banned in B_FORBIDDEN:
        assert banned not in sentence, (name, banned)


#: RC-1713 第 3 點: what RC-1710-B may not say on top of :data:`B_FORBIDDEN`.
RC1710_B_FORBIDDEN = (
    "不產生指令",
    "未產生",
    "無來源",
    "（來源",
    "即時",
    "最新",
    "今日",
    "已更新",
)


def test_rc1710_b_carries_no_forbidden_word() -> None:
    sentence = wording.EMERGENCY_EXIT_NO_DATA_NOTE
    for banned in (*B_FORBIDDEN, *RC1710_B_FORBIDDEN):
        assert banned not in sentence, banned


#: RC-1746 J3: what RC-1747 may not say on top of :data:`B_FORBIDDEN`; RC-1726 第 8 點
#: adds the freshness words.
RC1747_FORBIDDEN = (
    "不產生指令",
    "未產生",
    "沒有指令",
    "保護",
    "已賣出",
    "將於",
    "即時",
    "最新",
    "已更新",
)


def test_rc1747_keeps_the_protective_disclosure_and_no_forbidden_word() -> None:
    """RC-1746 J3 / RC-1725 第 7 點 / RC-1726 第 1、8 點."""
    sentence = wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE
    assert sentence.startswith("【停損今日無法評估】")
    assert "停損/停利（S/P 系列）今日無法依規則評估" in sentence
    assert "本次未評估這檔" in sentence  # RC-1741／RC-1749
    for banned in (*B_FORBIDDEN, *RC1747_FORBIDDEN):
        assert banned not in sentence, banned
    # 「今日」 only where DATA_GAP_HOLDING_NOTE has it: the label and the S/P clause.
    assert sentence.count("今日") == 2
    assert sentence.endswith(
        wording.DATA_GAP_HOLDING_NOTE[-len("停損/停利（S/P 系列）今日無法依規則評估。") :]
    )


def test_b2_and_b4_take_structured_values_only() -> None:
    """RC-1656′ 第 2 點: the label and the clause, never the raw status or source."""
    assert sorted(set(re.findall(r"{(\w+)}", wording.SAME_DAY_EARLIER_SP_EVALUATED_NOTE))) == [
        "data_date",
        "source_clause",
        "status_label",
        "symbol",
    ]
    assert sorted(set(re.findall(r"{(\w+)}", wording.SAME_DAY_EARLIER_M1_EVALUATED_NOTE))) == [
        "data_date",
        "source_clause",
        "status_label",
    ]


#: B-1's own fragment (風控 2026-11-05 B-1; ADR-0040 QB-13).
B1_FRAGMENT = "資料層判定這份快取仍在有效期間內"


def test_b1_is_not_implemented() -> None:
    """QB-13 / QB-14: no B-1 sentence anywhere in ``wording.py`` (Decision 10, 11)."""
    assert WORDING_SOURCE.read_text(encoding="utf-8").count(B1_FRAGMENT) == 0
    assert all(
        B1_FRAGMENT not in value for value in vars(wording).values() if isinstance(value, str)
    )
