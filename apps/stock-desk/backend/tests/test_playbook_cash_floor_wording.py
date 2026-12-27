"""ADR-0049 T-26: the stage-one sentences, word for word, and how they are filled in.

``APPROVED`` is a second copy of 風控 RC-2006 (Q-1 甲, Q-2 甲) with RC-2302 and
RC-2303 on top. It changes only when 風控 rules on a new text, never to follow the
code. The number formats are RC-2007 第 4 點, the lists 第 6 點.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import get_args

import pytest

from app.playbook import wording
from app.playbook.engine import allocate_cash_floor
from app.playbook.models import (
    BuyAllocation,
    CashFloorInputs,
    CashFloorReason,
    CashFloorState,
    PendingBuy,
)
from tests.playbook_helpers import TUESDAY, batch, params, portfolio
from tests.same_day_helpers import buy_line

APPROVED: dict[str, str] = {
    "SHRINK_NOTE": (
        "鐵律①現金 {cash_floor_ratio}%：計入尚未入帳買單的預留 {reserved_amount} 元後，"
        "本批股數由 {planned} 股縮減為 {actual} 股。"
    ),
    "SHRINK_TO_ZERO_NOTE": (
        "鐵律①現金 {cash_floor_ratio}%：計入尚未入帳買單的預留後，本次可用額度依代號順序分配，"
        "輪到 {symbol} 第 {batch_no} 批時已不足買進 1 股，本批不開買單。"
    ),
    "BUYS_PAUSED_NOTE": "這次評估不會再開新買單。額度計算方面的原因如下：",
    "BUY_REFERENCE_PRICE_MISSING_NOTE": (
        "{symbol} 第 {batch_no} 批：依據資料日 {data_date} 沒有參考價，"
        "無法估算這張買單最多會用掉多少現金，本批不開買單。"
    ),
    "BUY_WORST_PRICE_UNKNOWN_NOTE": (
        "{symbol} 第 {batch_no} 批：無法估算這張買單最多會用掉多少現金，本批不開買單。"
    ),
    "TOTAL_ASSETS_ESTIMATED_NOTE": (
        "{symbol_list} 在依據資料日 {data_date} 沒有收盤價，"
        "總資產改用買進後的最高收盤價估算（沒有時用買進成本），"
        "本次的現金比例以這個估算值計算。"
        "當天實際收盤如果高於估算用的價格，實際現金比例會比本次計算的低。"
    ),
    "TOTAL_ASSETS_ESTIMATED_SHORT_NOTE": (
        "{symbol_list} 在依據資料日 {data_date} 沒有收盤價，"
        "總資產改用買進後的最高收盤價估算（沒有時用買進成本），估算值可能和實際市值不同。"
    ),
    # RC-2448; it is listed by the W-series sentences too.
    "SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH": (
        "{symbol}（沒有批次編號）買進 {shares} 股（規則 {rule_id}，預定執行日 {execution_date}；"
        "這筆是例外：因為沒有批次編號，帳冊即使判定成交，也不會記為持有批次，不會扣除帳冊現金，"
        "停損停利與全部出清都不涵蓋它；"
        "是否成交請以你的券商回報為準，並請告訴我們，查明之前不要加碼）"
    ),
    "UNBOUNDED_ITEM": "{symbol} 第 {batch_no} 批（預定 {execution_date} 執行）",
    "UNBOUNDED_ITEM_NO_BATCH": "{symbol}（沒有批次編號，預定 {execution_date} 執行）",
}

APPROVED_REASONS: tuple[tuple[CashFloorReason, str], ...] = (
    (
        "cash_negative",
        "帳上現金為 {cash} 元，是負數。請對照券商帳戶的實際餘額，確認兩者是否一致。",
    ),
    (
        "total_assets_not_positive",
        "帳上現金加上持股市值合計為 {total_assets} 元，不是正數，無法計算現金比例。",
    ),
    (
        "holding_unvalued",
        "持股 {unvalued_list} 沒有當天收盤價、買進後的最高收盤價，也沒有買進成本，"
        "無法估算總資產，所以算不出現金比例。",
    ),
    (
        "reserve_unbounded",
        "有 {unbounded_count} 張已發出、尚未入帳的買單沒有完整的限價帶（{unbounded_list}），"
        "系統無法估算它們最多會用掉多少現金。"
        "這些買單仍在預留中的期間，每次評估都不會開新買單。",
    ),
    (
        "rules_changed",
        "這次計算過程中規則設定有變動，買進股數是依變動前的設定算出，所以不採用；"
        "下一次評估會依目前生效的設定重新計算。",
    ),
    (
        "insufficient_after_reserve",
        "計入尚未入帳買單的預留 {reserved_amount} 元後，帳上現金為 {cash_after_reserve} 元，"
        "約占總資產 {total_assets} 元的 {ratio_after_reserve}%，"
        "沒有高於鐵律①的 {cash_floor_ratio}%，沒有可用來買進的額度。",
    ),
)

#: RC-1914 第 2 點: nothing may say or imply that the floor cannot be broken.
BANNED = ("照常把關", "不會低於三成", "保證", "一定")


def test_t26_the_constants_are_the_approved_text_word_for_word() -> None:
    assert {name: getattr(wording, name) for name in APPROVED} == APPROVED


def test_t26_the_reasons_are_the_approved_text_in_the_approved_order() -> None:
    assert tuple(wording.BUYS_PAUSED_REASONS.items()) == APPROVED_REASONS
    assert get_args(CashFloorReason) == tuple(reason for reason, _ in APPROVED_REASONS)


def test_t26_no_sentence_promises_the_floor() -> None:
    texts = [*APPROVED.values(), *(text for _, text in APPROVED_REASONS)]
    assert not [(text, word) for text in texts for word in BANNED if word in text]


def _state(**changes: object) -> CashFloorState:
    base = CashFloorState(
        cash=Decimal("50000.9"),
        reserved_total=Decimal("67932.1"),
        holdings_value=Decimal("0"),
        total_assets=Decimal("50000.9"),
        budget=Decimal("-1"),
        ratio_after_reserve=Decimal("-0.35861"),
        reasons=(),
        estimated_symbols=(),
        unvalued_symbols=(),
        rules_version=1,
        reserved=(),
        allocations=(),
    )
    return base.model_copy(update=changes)


def _notes(state: CashFloorState, ratio: str = "0.30") -> list[str]:
    return wording.cash_floor_notes(
        state, params=params(cash_floor_ratio=Decimal(ratio)), data_date=TUESDAY
    )


def test_the_reservation_rounds_up_and_everything_else_down() -> None:
    (_, sentence) = _notes(_state(reasons=("insufficient_after_reserve",)))
    # -17,931.2 -> -17,932; 50,000.9 -> 50,000; -35.861 -> -35.9.
    assert sentence == (
        "計入尚未入帳買單的預留 67,933 元後，帳上現金為 -17,932 元，約占總資產 50,000 元的 -35.9%，"
        "沒有高於鐵律①的 30%，沒有可用來買進的額度。"
    )


@pytest.mark.parametrize(
    ("ratio", "shown"),
    [("0.29999", "29.9%"), ("0.3", "30.0%"), ("0", "0.0%"), ("-0.0001", "-0.1%")],
)
def test_the_ratio_is_cut_to_one_decimal_downwards(ratio: str, shown: str) -> None:
    state = _state(reasons=("insufficient_after_reserve",), ratio_after_reserve=Decimal(ratio))
    assert f"元的 {shown}，" in _notes(state)[1]


@pytest.mark.parametrize(("ratio", "shown"), [("0.25", "25"), ("0.4", "40"), ("0.125", "12.5")])
def test_the_floor_shown_is_the_rule_versions_own(ratio: str, shown: str) -> None:
    line = BuyAllocation(symbol="2330", batch_no=2, planned=1666, shares=3, outcome="reduced")
    allocations = (line, line.model_copy(update={"shares": 0, "outcome": "exhausted"}))
    assert _notes(_state(allocations=allocations), ratio) == [
        f"2330：鐵律①現金 {shown}%：計入尚未入帳買單的預留 67,933 元後，"
        "本批股數由 1666 股縮減為 3 股。",
        f"鐵律①現金 {shown}%：計入尚未入帳買單的預留後，本次可用額度依代號順序分配，"
        "輪到 2330 第 2 批時已不足買進 1 股，本批不開買單。",
    ]


def test_every_reason_is_stated_and_no_shrink_with_them() -> None:
    outcomes = (BuyAllocation(symbol="2330", batch_no=1, planned=1, shares=0, outcome="paused"),)
    notes = _notes(
        _state(reasons=("cash_negative", "rules_changed"), cash=Decimal(-1), allocations=outcomes)
    )
    assert notes[0] == APPROVED["BUYS_PAUSED_NOTE"]
    assert len(notes) == 3


def test_every_symbol_and_every_unbounded_buy_is_listed() -> None:
    pending = tuple(
        PendingBuy(
            directive_id=number,
            directive=buy_line(symbol=str(1100 + number), batch_no=number).model_copy(
                update={"limit_high": None}
            ),
            reserve_class="A",
        )
        for number in range(1, 13)
    )
    held = tuple(
        batch(symbol, number, cost=None) for symbol in ("2454", "2303") for number in (1, 2)
    )
    result = allocate_cash_floor(
        inputs=CashFloorInputs(batches=held, portfolio=portfolio(), pending_buys=pending),
        buys=(),
        closes={},
        params=params(),
    )
    _, unvalued, unbounded = _notes(result.state)
    assert unvalued.startswith("持股 2303、2454 沒有當天收盤價")
    assert unbounded.startswith("有 12 張")
    assert unbounded.count("（預定 2026-08-12 執行）") == 12
    assert unbounded.count("執行）、") == 11


def test_the_estimate_sentences_name_the_data_date() -> None:
    state = _state(estimated_symbols=("1101", "2330"))
    assert _notes(state) == [
        APPROVED["TOTAL_ASSETS_ESTIMATED_NOTE"].format(
            symbol_list="1101、2330", data_date=date(2026, 8, 11).isoformat()
        )
    ]
    assert _notes(_state(estimated_symbols=("1101",), unvalued_symbols=("2330",))) == []
