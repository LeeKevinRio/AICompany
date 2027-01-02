"""RC-2495: every frozen PR-B string equals the ruling, constant by constant."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, get_args

import pytest

from app.playbook import wording
from app.playbook.engine import settle_directive
from app.playbook.models import RecentSettlementKind
from tests.prb_ruling import STANDING, STANDING_1, appendix, later_ruling
from tests.recent_settlement_helpers import forbidden_in
from tests.same_day_helpers import hold
from tests.seam_helpers import clocked_desk

KIND_MARKERS: dict[RecentSettlementKind, str] = {
    "buy_recorded": "B1",
    "buy_missed": "B2",
    "buy_no_batch_number": "B3",
    "buy_batch_not_found": "B4",
    "buy_not_opened": "B5",
    "buy_multiple_fills": "B6",
    "buy_missed_no_batch": "B7",
    "stop_sell_executed": "S1",
    "s2_moved": "S2a",
    "s2_nothing_moved": "S2b",
    "s2_no_move_record": "S2c",
    "profit_sell_executed": "P1",
    "profit_sell_missed": "P2",
    "unclassified": "X3",
}


@pytest.mark.parametrize(
    ("name", "marker"),
    [
        ("RECENT_SETTLEMENTS_HEADING", "## 1. 標題"),
        ("RECENT_SETTLEMENTS_PERIOD_NOTE", STANDING_1),
        ("RECENT_SETTLEMENTS_EMPTY_NOTE", "**L2"),
        ("RECENT_SETTLEMENTS_ONLY_UNDATED_NOTE", "**專用句"),
        ("RECENT_SETTLEMENTS_UNAVAILABLE_NOTE", "**L3"),
        ("RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE", "**L4"),
        ("RECENT_SETTLEMENTS_UNDATED_NOTE", "**`undated_note`**"),
        ("RECENT_SETTLEMENTS_RECORDED_BUY_NOTE", "**B1 區塊層**"),
        ("RECENT_SETTLEMENT_NO_DATE_NOTE", "**X1"),
        ("RECENT_SETTLEMENT_NO_PRICE_NOTE", "**X2"),
        ("RECENT_SETTLEMENT_LINE", "## 5. 每筆列的欄位行"),
        ("SETTLEMENT_SUMMARY", "**R1　"),
        ("SETTLEMENT_SUMMARY_NONE_JUDGED", "**R2　"),
        ("SETTLEMENT_NOTHING_PENDING", "**R3　"),
        ("SETTLEMENT_UNAUTHORED_NOTE", "**`SETTLEMENT_UNAUTHORED_NOTE`**"),
    ],
)
def test_each_constant_is_the_appendix_verbatim(name: str, marker: str) -> None:
    assert getattr(wording, name) == appendix(marker)


def test_the_standing_notes_are_the_rulings_in_order() -> None:
    """RC-2493 序 5～10; the last is RC-2617's replacement, not the appendix's old text."""
    assert wording.RECENT_SETTLEMENTS_STANDING_NOTES == (
        *(appendix(marker) for marker in STANDING),
        later_ruling("**常駐 7 新字面"),
    )
    assert wording.RECENT_SETTLEMENTS_STANDING_NOTES[-1] == (
        "買進仍照頁面上方的暫停加碼做法；我們另外通知過你更嚴的限制時，"
        "以更嚴的為準，第一次買進也一樣。"
    )


def test_every_kind_has_its_own_sentence() -> None:
    notes = wording.RECENT_SETTLEMENT_KIND_NOTES
    assert set(notes) == set(get_args(RecentSettlementKind)) == set(KIND_MARKERS)
    for kind, code in KIND_MARKERS.items():
        assert notes[kind] == appendix(f"**{code}　`{kind}`**"), kind
    assert len(set(notes.values())) == len(notes)


def _line(**changes: Any) -> str:
    fields: dict[str, Any] = {
        "symbol": "2330",
        "batch_no": 2,
        "action": "buy",
        "rule_id": "R1",
        "shares": 1000,
        "execution_date": date(2026, 12, 22),
        "status": "executed",
        "open_price": Decimal("612"),
        "settled_on": date(2026, 12, 23),
        **changes,
    }
    return wording.recent_settlement_line(**fields)


def test_the_field_line_is_the_appendix_example() -> None:
    assert _line() == appendix("範例：")


@pytest.mark.parametrize(
    ("changes", "part"),
    [
        ({"rule_id": "S2", "action": "sell", "batch_no": None}, "｜整檔｜賣出｜S2 整檔停損｜"),
        ({"rule_id": "S2", "action": "sell"}, "｜第 2 批｜賣出｜S2 整檔停損｜"),
        ({"batch_no": None}, "｜沒有批次編號｜買進｜"),
        ({"rule_id": "S1"}, "｜S1 單批停損｜"),
        ({"rule_id": "P1"}, "｜P1 停利｜"),
        ({"rule_id": "P2"}, "｜P2 停利（含移動停利）｜"),
        ({"rule_id": "P3"}, "｜P3 過熱減碼｜"),
        ({"rule_id": "X9"}, "｜規則名稱無法辨識｜"),
        ({"status": "missed"}, "｜帳冊判定未成交（MISSED）｜"),
        ({"open_price": None}, "｜判定用的開盤價 沒有可用的紀錄｜"),
        ({"settled_on": None}, "｜帳冊判定日期（台北）沒有可用的紀錄"),
    ],
)
def test_the_field_line_labels(changes: dict[str, Any], part: str) -> None:
    line = _line(**changes)
    assert part in line
    assert "—" not in line and "None" not in line


@pytest.mark.parametrize(
    ("status", "is_exit_sell", "frozen"),
    [
        ("executed", False, appendix("**R4 甲")),
        ("missed", False, appendix("**R4 乙")),
        ("executed", True, appendix("**R4 丙")),
        ("missed", True, later_ruling("**R4 丁")),
    ],
)
def test_the_result_texts(
    status: Literal["executed", "missed"], is_exit_sell: bool, frozen: str
) -> None:
    rendered = wording.settled_result_text(
        status=status, is_exit_sell=is_exit_sell, open_price=Decimal("612")
    )
    assert rendered == frozen.format(open_price="612.00")


def test_the_engine_never_judges_an_exit_sell_missed(tmp_path: Path) -> None:
    """RC-2616 測試 1, on the lines the exit itself writes: no band, so any open executes."""
    desk = clocked_desk(tmp_path / "desk.db")
    hold(desk.store, "2330", 2)
    lines = desk.service.emergency_exit().directives
    assert [line.rule_id for line in lines] == ["EMERGENCY"]
    for open_price in ("0.01", "50", "100", "99999"):
        for line in lines:
            assert settle_directive(line, open_price=Decimal(open_price)).status == "executed"


@pytest.mark.parametrize(
    "name", ["SETTLEMENT_SUMMARY", "SETTLEMENT_SUMMARY_NONE_JUDGED", "SETTLEMENT_NOTHING_PENDING"]
)
def test_the_three_sentences_name_the_block(name: str) -> None:
    assert f"請看排程台頁面的「{wording.RECENT_SETTLEMENTS_HEADING}」" in getattr(wording, name)


@pytest.mark.parametrize(
    ("changes", "batch", "action", "rule", "status", "price", "settled"),
    [
        ({"rule_id": "S2", "action": "sell", "batch_no": None}, "整檔", "賣出", "S2 整檔停損",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "S2", "action": "sell"}, "第 2 批", "賣出", "S2 整檔停損",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"batch_no": None}, "沒有批次編號", "買進", "R1 排程日進場",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "S1", "action": "sell"}, "第 2 批", "賣出", "S1 單批停損",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "P1", "action": "sell"}, "第 2 批", "賣出", "P1 停利",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "P2", "action": "sell"}, "第 2 批", "賣出", "P2 停利（含移動停利）",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "P3", "action": "sell"}, "第 2 批", "賣出", "P3 過熱減碼",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"rule_id": "X9"}, "第 2 批", "買進", "規則名稱無法辨識",
         "帳冊判定成交", "612.00", "2026-12-23"),
        ({"status": "missed"}, "第 2 批", "買進", "R1 排程日進場",
         "帳冊判定未成交（MISSED）", "612.00", "2026-12-23"),
        ({"open_price": None}, "第 2 批", "買進", "R1 排程日進場",
         "帳冊判定成交", "沒有可用的紀錄", "2026-12-23"),
        ({"settled_on": None}, "第 2 批", "買進", "R1 排程日進場",
         "帳冊判定成交", "612.00", "沒有可用的紀錄"),
    ],
)  # fmt: skip
def test_each_label_in_the_whole_field_line(
    changes: dict[str, Any],
    batch: str,
    action: str,
    rule: str,
    status: str,
    price: str,
    settled: str,
) -> None:
    """RC-2495: the labels of appendix section 5, compared as whole lines."""
    assert _line(**changes) == (
        f"2330｜{batch}｜{action}｜{rule}｜指令股數 1,000 股｜預定執行日 2026-12-22｜"
        f"{status}｜判定用的開盤價 {price}｜帳冊判定日期（台北）{settled}"
    )


@pytest.mark.parametrize(
    "name", ["SETTLEMENT_SUMMARY", "SETTLEMENT_SUMMARY_NONE_JUDGED", "SETTLEMENT_NOTHING_PENDING"]
)
def test_the_settlement_sentences_as_rendered_carry_no_forbidden_wording(name: str) -> None:
    rendered = getattr(wording, name).format(executed=1, missed=2, pending=3)
    assert forbidden_in([rendered]) == []


def test_the_scan_is_case_sensitive_and_passes_only_the_whole_second_note() -> None:
    """D74: the field name ``missed``／「MISSED」, and 「恢復加碼」."""
    assert forbidden_in(["帳冊判定未成交（MISSED）"]) == []
    assert forbidden_in(["missed"]) == [("missed", "missed")]
    allowed = appendix("**常駐 2**")
    assert forbidden_in([allowed]) == []
    assert forbidden_in([allowed + "。"]) == [("恢復加碼", allowed + "。")]
