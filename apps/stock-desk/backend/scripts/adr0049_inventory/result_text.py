"""The Chinese inventory result the CEO reads (ADR-0049 D9; RC-2307 and its final text 5).

Pure functions: the items ``run_inventory.take_inventory`` returns go in, the text comes out.
Standard library only, no app import. Every sentence is the risk officer's final text (the
RC-2300 file, and RC-2320 onwards for the later ones), word for word; only the numbers are
filled in, so any other change needs a new risk review.
``tests/test_adr0049_inventory_result.py`` and ``tests/test_adr0049_one_click.py`` hold a second
copy of the text to compare with.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Final

HEADING: Final = "盤點結果（{inventory_date}，只讀取您帳冊的複本，沒有修改帳冊）"
TOTAL_LINE: Final = (
    "- 還沒記入帳冊的買單共 {total_count} 張，按可能成交的最高價格估算，"
    "共佔用 {reserved_total} 元。"
)
#: Follows ``TOTAL_LINE`` on the same line when some lines have no upper bound.
UNBOUNDED_SENTENCE: Final = (
    "其中 {unbounded_count} 張算不出最多會用掉多少現金，沒有計入上面的金額。"
)
CLASS_LINES: Final = (
    "  - 預定執行日還沒到：{a_count} 張，{a_amount} 元。",
    "  - 預定執行日已到，還沒有開盤價可以判定：{b_count} 張，{b_amount} 元。",
    "  - 同一批已經不在待買進狀態，系統不會再判定：{c_count} 張，{c_amount} 元。",
    "  - 系統判定成交、還沒扣帳：{d_count} 張，{d_amount} 元。",
)
#: Follows the four class lines, always.
ROUNDING_LINE: Final = "  - 上面各項金額都分別進位到整數，相加後最多可能比合計多 3 元。"
PRICE_GAPS_LINE: Final = (
    "- 價格資料不完整的買單：只缺限價帶下限 {low_missing} 張，只缺上限 {high_missing} 張，"
    "上下限都缺 {both_missing} 張；限價帶完整、但沒有參考價 {ref_missing} 張。"
)
BUDGET_LINE: Final = (
    "- 依電腦裡存下來的收盤價估算，更新後第一次計算時，可用來開新買單的額度約 {b0} 元。"
    "這是估算，實際以更新後當天的計算為準。"
)
BUDGET_UNKNOWN_LINE: Final = "- 目前的資料算不出更新後可用來開新買單的額度。"

RESULT_CONTINUE: Final = (
    "結果：可以照步驟繼續。第一次計算仍可能縮減股數，或因為當天的資料不足而停止開新買單。"
)
RESULT_CONTINUE_PAUSED: Final = (
    "結果：可以照步驟繼續。更新後預計會先停止開新買單，直到額度恢復；"
    "卡住的買單要等第二段上線才能處理，這段期間可能一直停著。"
)
RESULT_STOP: Final = (
    "結果：請先停在這裡，不要更新，也不要打開產品，把這一行和上面的張數告訴我們，"
    "金額可以不用傳。原因：{reason_list}。"
)

REASON_TOTALS_MISMATCH: Final = "買單張數或金額加總不符"
REASON_UNBOUNDED: Final = "有買單缺少限價帶"
REASON_CASH_NEGATIVE: Final = "帳上現金是負數"
REASON_FILLED_NOT_BOOKED: Final = "有買單判定成交但還沒扣帳"
REASON_NO_BATCH_NO: Final = "有買單沒有批次編號"
REASON_NO_BUDGET: Final = "目前的資料算不出額度"

#: The result sentence when the inventory, or any step around it, did not complete. It has its
#: own wording because there are no numbers on the screen to report.
NOT_COMPLETED_TEXT: Final = (
    "結果：請先停在這裡，不要更新，不要打開產品，也不要再執行一次，把這一行告訴我們。"
    "原因：盤點工具沒有正常完成。"
)
#: The same with a lookup code (fixed letters and digits only), used by the one-click flow.
NOT_COMPLETED_CODE_TEXT: Final = (
    "結果：請先停在這裡，不要更新，不要打開產品，也不要再執行一次，把這一行告訴我們。"
    "原因：盤點工具沒有正常完成（查詢碼 {code}）。"
)

#: The other sentences the one-click flow may show.
WORKING_LINE: Final = "正在備份和盤點，請不要關掉這個視窗。"
BACKUP_DONE_LINE: Final = (
    "備份完成，放在「{folder}」。裡面有您的持股與現金，請留著，不要傳給任何人。"
)
COPY_NOT_DELETED_LINE: Final = (
    "盤點用的複本沒有刪除成功。裡面有您的持股與現金，請告訴我們，不要傳給任何人。"
)
CLOSE_LINE: Final = "看完之後可以關掉這個視窗。"

#: Placeholder -> output item. A missing or unreadable one means "did not complete".
_COUNTS: Final = {
    "total_count": "total_count",
    "unbounded_count": "total_unbounded_count",
    "a_count": "class_A_count",
    "b_count": "class_B_count",
    "c_count": "class_C_count",
    "d_count": "class_D_count",
    "low_missing": "band_only_limit_low_missing",
    "high_missing": "band_only_limit_high_missing",
    "both_missing": "band_both_missing",
    "ref_missing": "band_complete_reference_missing",
    "batch_no_null": "batch_no_null_count",
}
_AMOUNTS: Final = {
    "reserved_total": "total_reserve_bounded_lines",
    "a_amount": "class_A_reserve_bounded_lines",
    "b_amount": "class_B_reserve_bounded_lines",
    "c_amount": "class_C_reserve_bounded_lines",
    "d_amount": "class_D_reserve_bounded_lines",
}


def result_text(items: Sequence[tuple[str, str]], *, inventory_date: date) -> str:
    """The whole text for one inventory, or :data:`NOT_COMPLETED_TEXT` alone.

    ``inventory_date`` is the reader's local date. It is display only: the classes inside
    ``items`` were decided with the UTC date, like the app does.
    """
    values = dict(items)
    try:
        counts = {name: int(values[key]) for name, key in _COUNTS.items()}
        # Already whole dollars, rounded by the tool; only the separators are added here.
        amounts = {name: f"{int(values[key]):,}" for name, key in _AMOUNTS.items()}
        budget = None if values["ESTIMATE_B0"] == "NA" else int(values["ESTIMATE_B0"])
        totals_ok = {"1": True, "0": False}[values["consistency_ok"]]
        pause_reasons = values["ESTIMATE_pause_reasons"].split(",")
    except (KeyError, ValueError):
        return NOT_COMPLETED_TEXT

    checks = (
        (not totals_ok, REASON_TOTALS_MISMATCH),
        (counts["unbounded_count"] > 0, REASON_UNBOUNDED),
        ("cash_negative" in pause_reasons, REASON_CASH_NEGATIVE),
        (counts["d_count"] > 0, REASON_FILLED_NOT_BOOKED),
        (counts["batch_no_null"] > 0, REASON_NO_BATCH_NO),
        (budget is None, REASON_NO_BUDGET),
    )
    reasons = [reason for holds, reason in checks if holds]
    if reasons:
        result = RESULT_STOP.format(reason_list="、".join(reasons))
    elif budget is not None and budget > 0:
        result = RESULT_CONTINUE
    else:
        result = RESULT_CONTINUE_PAUSED

    unbounded = UNBOUNDED_SENTENCE if counts["unbounded_count"] > 0 else ""
    template = "\n".join(
        [
            HEADING,
            "",
            TOTAL_LINE + unbounded,
            *CLASS_LINES,
            ROUNDING_LINE,
            PRICE_GAPS_LINE,
            BUDGET_UNKNOWN_LINE if budget is None else BUDGET_LINE,
        ]
    )
    body = template.format(
        inventory_date=inventory_date.isoformat(),
        b0="" if budget is None else f"{budget:,}",
        **counts,
        **amounts,
    )
    return f"{body}\n\n{result}"
