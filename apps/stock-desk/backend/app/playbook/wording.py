"""Every user-facing sentence the playbook can emit, in one file.

Kept together so the full list can be handed to risk-compliance as one artefact
(each string here appears verbatim in the hand-off report) and so no rule can
invent a sentence at the point of use.

House style for this module, following 風控 required R1/R5/R13/R17:

* **最小事實陳述** -- a line states the measured number, the threshold it met and
  the rule id. It does not argue, reassure or urge.
* **Every line carries its provenance** -- 依據資料日 / 預定執行日 / 參考價 are
  part of the directive line format, never collapsed away.
* **Refusals are neutral** -- 冷卻期 wording states the mechanism and the date,
  with no moral pressure (R13), and never says the change is denied (R14).
* **No threshold is written as a literal** -- every number in :data:`RULE_TEXT`
  is a placeholder bound to a named :class:`~app.playbook.models.RuleParams`
  field and rendered by :func:`rule_text`, so a dated rule change moves the
  sentence with it (覆審 2026-08-12: RULE_TEXT 門檻數字全參數化).

The sentences in this module are the ones risk-compliance signed off verbatim on
2026-08-12 (`work/reviews/快市排程-風控前置意見.md`, 覆審裁決). Chinese
punctuation follows the house convention (full-width); nothing else in an
approved sentence may be re-worded, shortened or moved behind a tooltip.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from typing import TYPE_CHECKING, Literal, NamedTuple

from app.playbook.models import (
    Action,
    BatchStatus,
    BuyAllocation,
    CashFloorReason,
    CashFloorState,
    Directive,
    Mode,
    RecentSettlementKind,
    ReservedBuy,
    RuleParams,
    RuleSetAuthorship,
)

if TYPE_CHECKING:
    # Type-only: ``service`` imports this module at runtime, never the reverse.
    from app.playbook.service import LoadedSeries

#: 風控 R2 常駐歸屬語, 覆審 VETO-2 A 版逐字. ``{RULE_SET_DATE}`` may only be bound
#: to the effective date of the rule version in force -- never to "today", and
#: never to a date inferred from anything else.
ATTRIBUTION_NOTE = (
    "此指令是你於 {RULE_SET_DATE} 自行設定的規則之機械執行結果，非本系統的判斷或建議。"
)

#: 歸屬語情境 2: the authorship record exists but its 生效日 could not be read.
ATTRIBUTION_NOTE_DATE_MISSING = (
    "此指令是你自行設定的規則之機械執行結果，非本系統的判斷或建議"
    "（規則設定日期缺漏：{RULE_SET_DATE_STATUS}）。"
)

#: The only value ``{RULE_SET_DATE_STATUS}`` may take (覆審: 值域僅此一句).
ATTRIBUTION_DATE_STATUS_UNREADABLE = "規則版本 {version} 的生效日期讀取失敗"

#: 四輪收斂裁決 §6 三句's second sentence, branch (c): the first sentence of
#: :data:`ATTRIBUTION_NO_USER_RULES`, reused rather than retyped so the two can
#: never drift apart. ``ATTRIBUTION_NO_USER_RULES`` is composed from it below.
ATTRIBUTION_NO_USER_RULES_FIRST = "目前使用的是系統預設規則集，尚無你本人的設定或修改紀錄。"

#: 歸屬語情境 1: there is no user submission record at all. The 歸屬語 itself is
#: not shown -- claiming authorship of a system default would be the exact
#: misattribution R2 exists to prevent -- and the module produces no rule-driven
#: directive until the user confirms a rule set.
#:
#: 三輪定稿 (題 8) narrowed sentence two and added sentence three: the block only
#: covers the rule-driven series (進場／停損／停利), and the escape hatch is named
#: in the same breath so no reader can take the block for a disabled exit. The
#: third sentence may not be shortened into a pointer, and de-duplicating this
#: string in a view may not truncate it.
ATTRIBUTION_NO_USER_RULES = (
    ATTRIBUTION_NO_USER_RULES_FIRST + "本模組僅依你設定的規則集產生進場、停損、停利指令，"
    "在你確認規則集之前不會產生這類指令。"
    "你隨時可送出全部出清（EMERGENCY_EXIT），不受此限制。"
)

#: EMERGENCY_EXIT 專用歸屬語 (三輪定稿 題 7). The exit is attributed to the action
#: the user just submitted, not to a rule set, so it is rendered regardless of
#: authorship and :func:`attribution_note` is never consulted for it. Rendered
#: only when the exit actually produced lines: with no batch to sell there is no
#: 指令 for the sentence to be about.
EXIT_ATTRIBUTION = (
    "此指令是你在本次操作中提交的「全部出清」要求之機械執行結果，"
    "非本系統的判斷或建議；EMERGENCY_EXIT 不依賴規則集，"
    "無論規則集是否已確認皆可送出。"
)

#: N-166 風控 S4 (2026-10-31): the ALREADY_PENDING branch's attribution. Every
#: line that branch describes came from an earlier submission, so
#: :data:`EXIT_ATTRIBUTION`'s 「本次操作中提交」 would misdate it.
EXIT_ATTRIBUTION_PRIOR = (
    "此指令是你在先前操作中提交的「全部出清」要求之機械執行結果，"
    "非本系統的判斷或建議；EMERGENCY_EXIT 不依賴規則集，"
    "無論規則集是否已確認皆可送出。"
)

#: N-166 風控 S5: the RESULT branch's attribution when earlier, still unsettled
#: EMERGENCY lines exist next to the ones this submission produced.
EXIT_ATTRIBUTION_MIXED = (
    "本次新產生與先前已有的賣出指令，都是你分別在本次與先前操作中提交的「全部出清」"
    "要求之機械執行結果，非本系統的判斷或建議；EMERGENCY_EXIT 不依賴規則集，"
    "無論規則集是否已確認皆可送出。"
)

#: 三輪定稿 (題 9): 情境 1 with shares still held. The block stops the S/P series
#: from being evaluated, and a held position whose stop loss went unevaluated may
#: not be left to be inferred from the absence of a line (same duty as S-2).
#: ``{symbols}`` lists every un-liquidated symbol in full -- truncating it would
#: hide exactly the holding this sentence exists to disclose.
UNAUTHORED_HOLDING_NOTE = (
    "【S/P 系列停損停利今日未依規則評估】規則集尚無你本人的設定或修改紀錄，"
    "本模組今日不產生規則驅動指令；你目前持有 {symbols} 尚未出清，"
    "其停損/停利（S/P 系列）今日未依規則評估。"
)

#: §6 頁面免責句 (四輪收斂裁決 題 11), three sentences in this fixed order. They
#: are page-level, not per-line: the ledger's own lines carry their provenance
#: already, and this block states what the *page* was computed from before the
#: reader reaches the first line. Rendered above the ledger, never collapsed.
#:
#: ① binds the whole page to the 依據資料日 it was computed on.
PAGE_SUMMARY_DATA_DATE = "本頁面指令依 {data_date} 收盤資料計算。"

#: ② branch (a): the rule version in force and the effective date it carries.
#: ``{rules_effective_date}`` may only be bound to the ``effective_date`` of the
#: :class:`RuleParams` row actually in force -- never to today, never to a date
#: derived from anything else (裁決: 只取 in-force effective_date 禁推斷頂替).
PAGE_SUMMARY_RULES = "採用規則版本 {rules_version}（生效日 {rules_effective_date}）。"

#: ② branch (b): the version is known but its 生效日 is not readable, and the
#: same branch is taken whenever authorship itself cannot be determined
#: (fail-closed). Reuses the one approved 值域 sentence rather than restating it.
PAGE_SUMMARY_RULES_UNREADABLE = ATTRIBUTION_DATE_STATUS_UNREADABLE + "。"

#: ③ 主詞限縮 to the lines actually in today's ledger, so an empty ledger makes
#: the sentence vacuous rather than false, and 「自行設定」 matches the wording
#: used by :data:`ATTRIBUTION_NOTE`.
PAGE_SUMMARY_ATTRIBUTION = (
    "今日指令帳冊中的每筆指令是你自行設定的規則之機械執行結果，"
    "非本系統的判斷或建議；實際成交結果以你的券商回報為準。"
)

#: RC-2284 B-1′ (風控 2026-12-26, 定稿逐字): what the first stage of the fix still
#: leaves open (RC-1907, ADR-0049). Page-level, shown in every mode and on an empty ledger, in a
#: response field of its own -- never part of :func:`page_summary` nor of the
#: EMERGENCY_EXIT confirmation (RC-2287). Leaves with the fix, on 風控's ruling
#: only (RC-2289 撤下條件), and no word of it may be changed here.
CASH_FLOOR_GAP_LEAD = (
    "注意：系統計算買進股數時，已改為先扣掉已發出、還沒記入帳冊的買單，"
    "但修正還沒有全部完成：同一批買單仍可能再次出現，頁面不會提醒。"
    "請照你 2026-12-15 的決定：以自己的下單紀錄為準，暫停加碼，做法如下。"
    "（修正全部上線並通知你解除之前，都適用。）"
)

#: RC-2285 B-2, the four numbered steps shown under :data:`CASH_FLOOR_GAP_LEAD`,
#: one paragraph each. The 「1. 」 numbering is part of the approved text.
CASH_FLOOR_GAP_STEPS: tuple[str, ...] = (
    ("1. 同一檔、同一批已經下過單，之後不論再出現幾次、出現在哪個區塊，都不再買那一批。"),
    (
        "2. 每個排程日只照當天第一次看到的買單下單，並記下股票代號、第幾批和預定執行日。"
        "重新整理後才多出來的買單不買。"
    ),
    (
        "3. 照買單下單後，到那一筆預定執行日之後的第一個排程日之前，所有股票都不加碼。"
        "到了那一天，以下三項都符合才恢復：結算結果的區塊有顯示；區塊裡沒有任何一筆是這一檔、"
        "又寫著「本筆未結算，維持待結算狀態」；這一筆的結算結果和你券商的實際成交一致。"
        "有一項不符合或看不出來，就繼續不加碼。"
    ),
    (
        "4. 同一筆連續超過三個排程日還不能恢復，或券商已經成交、頁面卻沒有算作成交，請告訴我們；"
        "查明之前不加碼。"
    ),
)

#: RC-2285 B-2, the two paragraphs that close the block, after the steps; the last
#: one is B-2′ (RC-2306).
CASH_FLOOR_GAP_FOOTNOTES: tuple[str, ...] = (
    ("減碼、停損、停利的賣出照常。其他另外通知你的暫停加碼限制仍然有效。"),
    (
        "即使已經先扣掉還沒記入帳冊的買單，股價變動、你另外下的單、超出限價帶的成交、"
        "你另外調整的帳上現金，或持股缺收盤價而改用估算價，"
        "也可能讓實際現金比例低於 {cash_floor_ratio}%。"
    ),
)

#: 四輪收斂裁決 題 12: what an empty ledger means when every rule really was
#: evaluated. It is only ever sent when the completeness flag
#: (:attr:`PlaybookEvaluation.rules_fully_evaluated`) is true, so 「未命中」 and
#: 「未評估」 can be told apart instead of both reading as 「無。」.
NO_RULE_HIT_NOTE = "今日規則已全數評估，無任何規則命中，未產生指令。"

#: action -> the word the user's own rule set uses.
ACTION_LABELS: dict[Action, str] = {
    "buy": "買進",
    "sell": "賣出",
    "defer": "順延",
    "skip": "跳過",
    "none": "無動作",
}

#: 三輪定稿 (題 10) picked 「待確認規則集」 over 「未啟用」: the worst misreading of
#: 「未啟用」 is that the escape hatch is off too, and the exit is always open.
MODE_LABELS: dict[Mode, str] = {
    "normal": "正常",
    "defense": "防守",
    "frozen": "全凍結",
    "emergency_frozen": "緊急出清後凍結",
    "unconfirmed": "待確認規則集",
}

#: rule id -> the one-line restatement shown next to every directive (R1: the
#: rule id, its text and the date may not be collapsed away).
#:
#: Every ``{placeholder}`` is a threshold of the *active* parameter version; see
#: :func:`_rule_text_values` for the binding and :func:`rule_text` to render.
RULE_TEXT: dict[str, str] = {
    "R1": "R1 排程日進場：排程日買進該檔下一批。",
    "R2": (
        "R2 不追價煞車：當日漲幅 >{r2_change_pct_limit}% 或 BIAS25 >+{r2_bias_limit}% 時順延該批。"
    ),
    "R3": "R3 順延上限：同一批順延累計 {r3_max_defers} 次後跳過該批。",
    "R4": "R4 凍結期間不執行進場：凍結或排程暫停期間不產生 R 系列進場。",
    "S1": (
        "S1 單批停損：收盤 < 該批成本 ×{s1_ratio}（防守模式 ×{s1_defense_ratio}）"
        "賣出該批，該檔排程暫停至收盤站回 25MA。"
    ),
    "S2": (
        "S2 整檔停損：收盤 < 該檔均成本 ×{s2_ratio} 出清整檔，"
        "並列入黑名單 {blacklist_days} 交易日。"
        "黑名單期間僅停止新增買進（R 系列），若有未出清批次殘留，"
        "S/P 系列停損停利仍照常評估。"
    ),
    "S3": (
        "S3 組合熔斷：新倉未實現 < {s3_unrealized_pct}% 時全組合凍結 "
        "{s3_freeze_trading_days} 交易日，期間僅產生賣出類指令。"
    ),
    "P1": "P1 停利：收盤 ≥ 該批成本 ×{p1_ratio} 賣出該批 1/3。",
    "P2": (
        "P2 停利：收盤 ≥ 該批成本 ×{p2_ratio} 再賣 1/3，"
        "其餘轉移動停利（跌破 25MA 或波段最高收盤 ×{p2_trailing_peak_ratio} 出清）。"
    ),
    "P3": (
        "P3 過熱：BIAS25 >+{p3_bias_limit}%（高波動清單 >+{p3_bias_limit_high_vol}%）"
        "強制減 1/3，每 {p3_cooldown_trading_days} 交易日限一次。"
    ),
    "M1": (
        "M1 大盤總開關：指數收盤低於月線連續 {m1_consecutive_days} 日進入防守模式，站回月線解除。"
    ),
    "IRON1": (
        "鐵律①現金 {cash_floor_ratio}%：計算可買股數時，已發出、"
        "尚未入帳的買單和本次新開的買單，都按可能成交的最高價格計入；"
        "計入後帳上現金占總資產的比例會低於 {cash_floor_ratio}% 時，"
        "縮減或不開該批買單。這是決策當下的估算："
        "總資產依最近取得的收盤價計算（缺價時為估算值），之後的股價變動、你另外下的單、"
        "超出限價帶的成交，以及你另外調整的帳上現金，"
        "都可能讓實際現金比例低於 {cash_floor_ratio}%。"
    ),
    "EMERGENCY": (
        "EMERGENCY_EXIT：使用者提交全部出清，系統產生全部持倉的賣出指令，"
        "並自提交日起暫停 R 系列（新倉進場）{freeze_days} 交易日；"
        "S/P 系列停損停利仍照常評估。"
    ),
    "REBALANCE": (
        "季末 REBALANCE：由使用者在季末提交，以提交當日總資產重算 "
        "TOTAL_DEPLOY=總資產 ×{deploy_ratio}%，重算後立即生效；"
        "期中已實現獲利不滾入批量。"
    ),
}

#: The band every non-stop-loss line carries (CEO 裁決七).
LIMIT_BAND_NOTE = (
    "限價帶 {low}–{high}（T 收盤 {reference} ±{pct}%）；開盤價超出即標記 MISSED，不追價。"
)

#: Stop-loss lines have no band at all -- stated, not left blank. 風控 E-1: the
#: sentence may not promise a fill, so the condition under which a market order
#: does not fill is part of the same sentence rather than a footnote.
STOP_LOSS_NO_BAND_NOTE = (
    "停損指令不設滑價帶，T+1 開盤以市價單送出；市價單在跌停或無量時可能無法成交。"
)

#: EMERGENCY_EXIT lines are not stop-loss lines and no longer borrow that
#: sentence (覆審: service.py 不得再掛停損句).
EMERGENCY_EXIT_NO_BAND_NOTE = (
    "EMERGENCY_EXIT 指令不設滑價帶，T+1 開盤以市價單送出；市價單在跌停或無量時可能無法成交。"
)

#: 風控 R17: every reference price says which trading day it came from and what
#: it does not include. Appended to the rendered directive line.
REFERENCE_PRICE_NOTE = "（依據交易日收盤價，不反映今日盤中變動）"

#: R17 空價分支: with no reference price there is no trading day to disclose, so
#: the line says the price is absent instead of qualifying one that is not there.
REFERENCE_PRICE_UNAVAILABLE_NOTE = "（無可用參考價）"

#: RC-1671 L and L2 (風控 2026-12-11, RC-1660～RC-1672): the label a data status
#: is shown with inside the playbook sentences. L is shared with the frontend
#: ledger; L2 (``insufficient_data``, an engine literal and not a DataStatus) is
#: the backend's alone. The 「」 around the label belong to the templates.
_DATA_STATUS_LABELS: dict[str, str] = {
    "fresh": "主要源",
    "backup": "備援源",
    "cached_stale": "快取資料",
    "unavailable": "資料不足",
    "insufficient_data": "資料不足",
}


def data_status_label(status: str) -> str:
    """The RC-1671 label of ``status``; any other value is returned as it is (tripwire)."""
    return _DATA_STATUS_LABELS.get(status, status)


def data_source_clause(source: str | None) -> str:
    """``{source_clause}`` (RC-1660): 「（來源 {source}）」, or empty when there is no input.

    ``None`` means the snapshot or index itself is absent (RC-1663: decided by the
    caller on ``is None``, never by comparing the source to a string), so a real
    snapshot that carries ``"none"`` still prints it.
    """
    if source is None:
        return ""
    return f"（來源 {source}）"


def settlement_no_open_price(symbol: str, execution_date: date, series: LoadedSeries) -> str:
    """RC-1700-S1 for a line without its 預定執行日 opening price (RC-1656″ 第 3-1 點).

    The one place :data:`SETTLEMENT_NO_OPEN_PRICE` is formatted, so the settlement
    and the N190-I anchor that re-renders it cannot drift apart (RC-1704 第 4 點).
    The label is :func:`data_status_label`'s; the source clause exists exactly when
    ``series.bars`` is non-empty -- the source string itself is never inspected.
    """
    source_clause = SETTLEMENT_SOURCE_CLAUSE.format(source=series.source) if series.bars else ""
    return SETTLEMENT_NO_OPEN_PRICE.format(
        symbol=symbol,
        execution_date=execution_date.isoformat(),
        status_label=data_status_label(series.status),
        source_clause=source_clause,
    )


#: 資料缺漏 (鐵律⑤ / 風控 R6): the symbol produces no line at all that day.
#: ``{status_label}`` / ``{source_clause}`` come from :func:`data_status_label` and
#: :func:`data_source_clause` only (RC-1660-T1).
DATA_GAP_NOTE = "{symbol} 資料狀態為「{status_label}」{source_clause}，依鐵律⑤當日不產生指令。"

#: The data layer's own sentence about the 加權指數 series the M1 / fast-market
#: judgement was made on (served from cache, spliced from more than one source
#: -- ADR-0009 D-7). Quoted verbatim under a label, never paraphrased (風控
#: 2026-09-15 R1-b); the trailing clause names what the series feeds
#: (creative-lead, `work/stock-desk-alerts-asof揭露句-文案.md`; fixed verbatim by
#: risk-compliance-officer 2026-09-15 -- the noun-phrase alternative
#: 「（M1 與快市判定之共同輸入）」 may be swapped in without re-review). Format it
#: with :func:`index_data_reason_note` so the quoted sentence's own full stop
#: does not land before the clause.
INDEX_DATA_REASON_NOTE = "加權指數資料：{reason}（用於 M1 與快市判定）。"


def index_data_reason_note(reason: str) -> str:
    """``INDEX_DATA_REASON_NOTE`` with the quoted sentence's full stop moved after the clause."""
    return INDEX_DATA_REASON_NOTE.format(reason=reason.rstrip("。"))


#: S-2: the same gap on a symbol that still holds shares. 「資料缺漏致停損無法
#: 評估須主動顯著揭露不得靜默」, so the missing stop-loss evaluation is named
#: rather than left to be inferred from the absence of a line.
DATA_GAP_HOLDING_NOTE = (
    "【停損今日無法評估】{symbol} 資料狀態為「{status_label}」{source_clause}，"
    "依鐵律⑤當日不產生指令；本檔目前持有部位，"
    "停損/停利（S/P 系列）今日無法依規則評估。"
)

#: RC-1712, ruled verbatim as RC-1747 in
#: ``work/reviews/2026-12-11-PR-F出清版HOLDING_NOTE複核-RC1747至RC1749-風控.md``: takes the
#: place of a symbol's DATA_GAP_HOLDING_NOTE, where it stands, when every batch the
#: book still holds has an unsettled EMERGENCY sell that covers it under 判準 Z
#: (RC-1724 (a)(b)). Same placeholders as DATA_GAP_HOLDING_NOTE, from the same
#: inputs. Never in place of B-4 (RC-1724 (c)).
DATA_GAP_HOLDING_EXIT_COVERED_NOTE = (
    "【停損今日無法評估】{symbol} 資料狀態為「{status_label}」{source_clause}，"
    "規則集依鐵律⑤本次未評估這檔；因此本檔帳冊仍記為持有的各批，"
    "停損/停利（S/P 系列）今日無法依規則評估。"
)

#: 指數缺漏主句. Split from the deferral clause (覆審): the deferral only happens
#: on a schedule day, so it may not be asserted on a day that had no entry due.
INDEX_DATA_GAP_NOTE = (
    "加權指數資料狀態為「{status_label}」{source_clause}，"
    "M1 今日未評估、沿用前一狀態；當日不新開倉。"
)

#: Rendered only when the R series was actually deferred today (index_gap_defer).
INDEX_DATA_GAP_DEFER_NOTE = "今日為排程日，R 系列進場改為順延並計入順延次數（逐批列示）。"

#: M1-1: 指數缺漏當日 R 系列一律順延（真正的順延，不是靜默跳過）。
INDEX_GAP_DEFER_NOTE = "M1 今日未評估（加權指數資料「{status_label}」），本批順延第 {count} 次。"

#: FM-1: 快市判定在指數資料不可用時沿用前態，不得因資料缺漏首次進入。
FAST_MARKET_CARRIED_NOTE = (
    "加權指數資料狀態為「{status_label}」，"
    "快市判定沿用前一次評估結果（{state}，依據資料日 {measured_on}）；"
    "資料缺漏不會使系統首次進入快市。"
)

#: FM-1 的另一半：沒有前次判定可沿用時說清楚本次以「非快市」處理。
FAST_MARKET_NO_HISTORY_NOTE = (
    "加權指數資料狀態為「{status_label}」，尚無前一次快市判定可沿用，本次以「非快市」處理；"
    "資料缺漏不會使系統首次進入快市。"
)
FAST_MARKET_STATE_ACTIVE = "快市"
FAST_MARKET_STATE_INACTIVE = "非快市"

#: E-2: MISSED 重試上限對齊 R3。
MISSED_LIMIT_NOTE = "T+1 未成交（MISSED）累計 {count} 次，達 {limit} 次上限，跳過本批。"

#: R3 skip sentences, lifted out of the engine so every 跳過 line reads the same
#: (覆審 required: engine 就地組字串抽常數送審). Wording unchanged from the
#: strings they replace.
R3_SKIP_AFTER_LIMIT_NOTE = "{detail}，累計達 {limit} 次，跳過本批"
R3_SKIP_DEFERRED_NOTE = "順延已達 {count} 次，跳過本批"
R3_MISSED_SKIP_EFFECT_NOTE = "R3（對齊）：T+1 未成交累計 {count} 次後跳過本批"

#: Modes that suppress the R series; S/P lines are unaffected (CEO 裁決五).
FROZEN_NOTE = "目前為{mode}模式：R 系列進場不執行；S／P 系列停損停利仍照常評估。"

NOT_SCHEDULE_DAY_NOTE = (
    "{data_date} 非排程日（排程日為週二、週四的交易日），不產生 R 系列進場指令。"
)

#: 鐵律① reduced an entry, or left it no share while the run could still buy.
#: ADR-0049 (this block): 風控 RC-2006 (CEO's Q-1 甲, Q-2 甲), with RC-2302 and
#: RC-2303 on top, word for word. Rendered by :func:`cash_floor_notes` only.
SHRINK_NOTE = (
    "鐵律①現金 {cash_floor_ratio}%："
    "計入尚未入帳買單的預留 {reserved_amount} 元後，"
    "本批股數由 {planned} 股縮減為 {actual} 股。"
)
SHRINK_TO_ZERO_NOTE = (
    "鐵律①現金 {cash_floor_ratio}%：計入尚未入帳買單的預留後，"
    "本次可用額度依代號順序分配，"
    "輪到 {symbol} 第 {batch_no} 批時已不足買進 1 股，"
    "本批不開買單。"
)

#: The one lead sentence above the reasons (RC-2303); the second stage reuses it.
BUYS_PAUSED_NOTE = "這次評估不會再開新買單。額度計算方面的原因如下："

#: Reason -> its sentence. All that hold are shown, in :data:`CashFloorReason` order.
BUYS_PAUSED_REASONS: dict[CashFloorReason, str] = {
    "cash_negative": "帳上現金為 {cash} 元，是負數。請對照券商帳戶的實際餘額，確認兩者是否一致。",
    "total_assets_not_positive": (
        "帳上現金加上持股市值合計為 {total_assets} 元，不是正數，無法計算現金比例。"
    ),
    "holding_unvalued": (
        "持股 {unvalued_list} 沒有當天收盤價、買進後的最高收盤價，"
        "也沒有買進成本，無法估算總資產，所以算不出現金比例。"
    ),
    "reserve_unbounded": (
        "有 {unbounded_count} 張已發出、尚未入帳的買單沒有完整的限價帶（{unbounded_list}），"
        "系統無法估算它們最多會用掉多少現金。這些買單仍在預留中的期間，"
        "每次評估都不會開新買單。"
    ),
    "rules_changed": (
        "這次計算過程中規則設定有變動，買進股數是依變動前的設定算出，所以不採用；"
        "下一次評估會依目前生效的設定重新計算。"
    ),
    "insufficient_after_reserve": (
        "計入尚未入帳買單的預留 {reserved_amount} 元後，"
        "帳上現金為 {cash_after_reserve} 元，"
        "約占總資產 {total_assets} 元的 {ratio_after_reserve}%，"
        "沒有高於鐵律①的 {cash_floor_ratio}%，沒有可用來買進的額度。"
    ),
}

#: One item of ``{unbounded_list}`` (RC-2007 第 6 點), and the same without a 批次號.
UNBOUNDED_ITEM = "{symbol} 第 {batch_no} 批（預定 {execution_date} 執行）"
UNBOUNDED_ITEM_NO_BATCH = "{symbol}（沒有批次編號，預定 {execution_date} 執行）"

#: This one batch cannot be sized; shown with or without the reasons above.
BUY_REFERENCE_PRICE_MISSING_NOTE = (
    "{symbol} 第 {batch_no} 批："
    "依據資料日 {data_date} 沒有參考價，無法估算這張買單最多會用掉多少現金，"
    "本批不開買單。"
)
BUY_WORST_PRICE_UNKNOWN_NOTE = (
    "{symbol} 第 {batch_no} 批：無法估算這張買單最多會用掉多少現金，本批不開買單。"
)

#: 總資產 rests on an estimated price: the first when the ratio could be computed,
#: the second when it could not (RC-2302). Neither when a holding has no price at all.
TOTAL_ASSETS_ESTIMATED_NOTE = (
    "{symbol_list} 在依據資料日 {data_date} 沒有收盤價，"
    "總資產改用買進後的最高收盤價估算（沒有時用買進成本），"
    "本次的現金比例以這個估算值計算。當天實際收盤如果高於估算用的價格，"
    "實際現金比例會比本次計算的低。"
)
TOTAL_ASSETS_ESTIMATED_SHORT_NOTE = (
    "{symbol_list} 在依據資料日 {data_date} 沒有收盤價，"
    "總資產改用買進後的最高收盤價估算（沒有時用買進成本），估算值可能和實際市值不同。"
)

#: ADR-0035 Decision 5 / 風控 CEO #87 回審 二-1 (N-174(c), CEO #86 合併門檻):
#: the 預定執行日's log holds R-series buys this evaluation did not produce --
#: a later run that turned 凍結／防守, lost its index or symbol data, or would
#: now defer under R2. The first decision stands (S-α), so the line stays on the
#: page and this says what it is. Triggered from the lines themselves, never
#: from another sentence; right after FROZEN_NOTE when the page has one,
#: otherwise first. ``{entry_items}`` joins :data:`SAME_DAY_EARLIER_ENTRY_ITEM`
#: with 「、」.
SAME_DAY_EARLIER_ENTRY_NOTE = (
    "指令帳冊中有 {entry_count} 筆 R 系列買進指令，"
    "是同一預定執行日稍早一次評估已產生的指令：{entry_items}。"
    "本次評估沒有產生這些買進指令，但已產生的指令不會因此取消或修改，"
    "帳冊會照常以預定執行日開盤價判定，判定成交即記為持有批次並扣除帳冊現金；"
    "本頁其他說明若提到 R 系列進場不執行、當日不新開倉或當日不產生指令，"
    "是指本次評估不再產生新的指令，不包括上述已產生的指令。本系統不下單，"
    "無法得知你是否已依這些指令在券商下單，也無法替你在券商撤單："
    "若你在券商的買進實際成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），帳冊判定成交的批次將與你的實際持股不符。"
)

#: One ``{entry_items}`` entry, the N-168 item format.
SAME_DAY_EARLIER_ENTRY_ITEM = (
    "{symbol}第 {batch_no} 批買進 {shares} 股（規則 {rule_id}，預定執行日 {execution_date}）"
)

#: The same entry for a buy without a 批次號 (風控 RC-2448, 定稿逐字). It carries its own
#: exception: the book never holds nor pays for such a buy, whatever the sentence
#: around the list says of the others.
SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH = (
    "{symbol}（沒有批次編號）買進 {shares} 股（規則 {rule_id}，"
    "預定執行日 {execution_date}；這筆是例外：因為沒有批次編號，"
    "帳冊即使判定成交，也不會記為持有批次，不會扣除帳冊現金，停損停利與全部出清都不涵蓋它；"
    "是否成交請以你的券商回報為準，並請告訴我們，查明之前不要加碼）"
)

#: 風控 CEO #87 回審 二-3 第 4 點, revised 2026-11-01 (解讀點 (c)): a symbol whose
#: data is unusable on this run but which already has 買賣 lines (action in
#: ORDER_ACTIONS) in the 預定執行日's log; {line_count} counts those lines
#: only, and the sentence is not rendered for zero. Right after that symbol's
#: DATA_GAP_NOTE or DATA_GAP_HOLDING_NOTE, so 「當日不產生指令」 is not read as
#: cancelling an S1 the earlier run issued.
SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE = (
    "{symbol} 本次資料狀態為「{status_label}」，本次未重新評估這檔；"
    "指令帳冊中這檔的 {line_count} 筆買賣指令，"
    "是同一預定執行日稍早這檔資料可用時的評估已產生的指令，"
    "未因本次資料狀態而取消或修改，仍會照常以預定執行日開盤價在帳冊判定。"
)

#: 風控 2026-11-01 解讀點 (c), B 句: the same gap next to the symbol's 順延／跳過
#: records ({decision_count} defer or skip lines, rendered for one or more),
#: which are not orders and are never judged at an opening price. After the
#: DATA_GAP sentence and after A when A is there.
SAME_DAY_EARLIER_DECISIONS_DATA_GAP_NOTE = (
    "指令帳冊中 {symbol} 的 {decision_count} 筆順延或跳過紀錄，"
    "是同一預定執行日稍早這檔資料可用時的評估結果；本次未重新評估這檔，"
    "這些紀錄未因此取消或修改。這幾筆不是買賣指令，帳冊不會依開盤價判定成交。"
)

#: W-B6b (風控 2026-11-01 P2(d), N-182; 不限模式): ``/today``'s sentence for the
#: in-flight R-series buys the book will not fill because their batch row has
#: left ``planned`` -- G1's own condition (``store.BATCH_LEFT_PLANNED_SQL``), read
#: after the settlement. Lines G1 refused in this run's settlement are not listed
#: (``SETTLEMENT_BATCH_ALREADY_FILLED_NOTE`` already names them); rendered for one
#: line or more. ``{blocked_count}`` counts lines after K1 de-duplication;
#: ``{entry_items}`` joins :data:`SAME_DAY_EARLIER_ENTRY_ITEM` (the N-168 item
#: format) with 「、」, by 預定執行日, symbol, batch_no. Placed after
#: SAME_DAY_EARLIER_ENTRY_NOTE in the block that follows FROZEN_NOTE, or first.
PENDING_ENTRY_BLOCKED_NOTE = (
    "尚有 {blocked_count} 筆已產生、尚未結算的 R 系列買進指令，"
    "因帳冊中對應的批次已不是待買進狀態，帳冊不會依這幾筆判定成交："
    "{entry_items}。"
    "這幾筆未被取消，之後的結算會繼續列出。"
    "本系統不下單，無法得知你是否已依這幾筆在券商下單，也無法替你在券商撤單："
    "若你在券商的買進實際成交，你在券商的持股可能多於帳冊所記，多出的股數不在帳冊內，"
    "S/P 系列不會評估它們的停損停利，全部出清也不會涵蓋它們，"
    "實際持股以你的券商回報為準；"
    "若未下單或未成交，帳冊不受這幾筆影響。"
)

# --- N-168 (ADR-0034 B-2a + L4; 補充一; 補充二) ---------------------------------
# Every sentence below is 風控's, copied by program from the 「…」 of
# work/reviews/2026-10-31-N168方案裁示-風控.md (W-B1, W-B1p, W-B2, W-B6, W-B7),
# work/reviews/2026-11-01-N168字面裁示P2至P5-風控.md (W-B1b, W-B1d) and
# work/reviews/2026-11-04-N168停止點S3至S6裁示-風控.md (W-B2L and W-B3 as revised,
# W-B2LS, W-B2LSr); tests/test_playbook_entry_before_exit.py re-reads all three.
# Shares are plain integers in every one of them (風控 2026-11-04 第 4 點).

#: W-B7 (ADR-0034 Decision 5; 風控 2026-10-31 第二節之五): RESULT and ALREADY_PENDING
#: branches, after [S10], when a line written now or a covering one is on a labeled
#: batch (W-B2). ``{labeled_count}`` counts those batches; ``{labeled_items}`` joins
#: :data:`EMERGENCY_EXIT_LABELED_ITEM` with 「、」 by symbol, batch_no.
EMERGENCY_EXIT_LABELED_BATCH_NOTE = (
    "上述賣出指令中，有 {labeled_count} 批來自你提交全部出清前已產生、"
    "之後在帳冊判定成交的 R 系列買進指令：{labeled_items}。本系統不下單："
    "若你在券商的這些買進實際成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），你在券商並無對應這幾批的持股，"
    "這幾批的賣出指令不適用於你，請勿就這幾批到券商下賣單；"
    "這幾批的賣出指令在帳冊判定成交後，帳冊即不再將其記為持有，"
    "帳冊現金會因買進與賣出的判定價格不同，與你的實際現金有差額。"
)

#: One ``{labeled_items}`` entry (W-B7, W-B2LS); ``{shares}`` is the batch's
#: ``remaining_shares`` as a plain integer, like every share count of the exit
#: message (風控 2026-11-04 第 4 點, withdrawing ``_format_shares``).
EMERGENCY_EXIT_LABELED_ITEM = "{symbol}第 {batch_no} 批 {shares} 股"

#: W-B1 (ADR-0034 Decision 5): all three branches, after [W-B7], when at least one
#: 待成交買單 read under the exit's lock is W-B1 類 (補充一 S-1; W-B1b's lines left
#: out, 風控 2026-11-01 必改 3). ``{entry_count}`` counts lines after K1 de-duplication;
#: ``{entry_items}`` joins :data:`SAME_DAY_EARLIER_ENTRY_ITEM` with 「、」 by
#: 預定執行日, symbol, batch_no. Triggers no EXIT 歸屬語.
EMERGENCY_EXIT_PENDING_ENTRY_NOTE = (
    "另有 {entry_count} 筆在本次提交前已產生、尚未結算的 R 系列買進指令，"
    "不在本次出清範圍，本次未取消、未修改：{entry_items}。本次 R 系列（新倉進場）暫停，"
    "是指暫停期間不再產生新的進場指令，不包括上述已產生的指令。本系統不下單，"
    "無法得知你是否已依這些指令在券商下單，也無法替你在券商撤單；"
    "帳冊會照常以預定執行日開盤價判定，判定成交即記為持有批次並扣除帳冊現金。"
    "若你在券商的買進實際成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），帳冊判定成交的批次將與你的實際持股不符。"
    "上述批次在帳冊記為持有後，可再次提交全部出清，替它們產生賣出指令。"
)

#: W-B1p: right after W-B1, when one of W-B1's lines has a 預定執行日 before the
#: submission day (S3's rule); ``{entry_past_due_dates}`` are those dates through
#: :func:`date_list`. Never counts a W-B1b line (必改 3).
EMERGENCY_EXIT_PENDING_ENTRY_PAST_DUE_NOTE = (
    "上述買進指令中，預定執行日 {entry_past_due_dates} 已過、仍未結算；"
    "本系統無法得知你在券商是否已買進，請以你的券商回報為準。"
)

#: W-B1d (風控 2026-11-01 P3): right after W-B1p on the exit, right after W-B6 on
#: ``/today``, when two or more K1-distinct lines of that sentence share one
#: ``(symbol, batch_no)``. ``{dup_batches}`` counts those batches; ``{dup_items}``
#: joins :data:`PENDING_ENTRY_SAME_BATCH_ITEM` with 「、」 by symbol, batch_no.
PENDING_ENTRY_SAME_BATCH_NOTE = (
    "上述買進指令中，有 {dup_batches} 批各有不只一筆指令：{dup_items}。"
    "同一批次在帳冊最多只會依其中一筆判定成交並記為持有，"
    "其餘各筆不會再使帳冊的股數與現金變動。本系統不下單，"
    "無法得知你是否已就同一批次在券商下單不只一次，也無法替你在券商撤單："
    "若你在券商就同一批次的買進實際成交不只一次，你在券商的持股可能多於帳冊所記，"
    "多出的股數不在帳冊內，S/P 系列不會評估它們的停損停利，全部出清也不會涵蓋它們，"
    "實際持股以你的券商回報為準；若成交不超過一次，以前述說明為準。"
)

#: One ``{dup_items}`` entry; ``{dup_dates}`` through :func:`date_list`.
PENDING_ENTRY_SAME_BATCH_ITEM = "{symbol}第 {batch_no} 批（預定執行日 {dup_dates}）"

#: W-B1b (風控 2026-11-01 P2(a)～(c)): all three branches, after [W-B1d], for the
#: 待成交買單 read under the exit's lock whose batch has left ``planned`` -- G1's own
#: condition (``store.BATCH_LEFT_PLANNED_SQL``). ``{blocked_count}`` counts lines
#: after K1 de-duplication; ``{entry_items}`` as in W-B1. Triggers no EXIT 歸屬語.
EMERGENCY_EXIT_BLOCKED_ENTRY_NOTE = (
    "另有 {blocked_count} 筆在本次提交前已產生、尚未結算的 R 系列買進指令，"
    "因帳冊中對應的批次已不是待買進狀態，帳冊不會依這幾筆判定成交：{entry_items}。"
    "這幾筆本次未取消、未修改，之後的結算會繼續列出。本系統不下單，"
    "無法得知你是否已依這幾筆在券商下單，也無法替你在券商撤單：若你在券商的買進實際成交，"
    "你在券商的持股可能多於帳冊所記，多出的股數不在帳冊內，不在本次出清範圍，"
    "S/P 系列也不會評估它們的停損停利，實際持股以你的券商回報為準；若未下單或未成交，"
    "帳冊不受這幾筆影響。"
)

#: W-B6 (ADR-0034 Decision 5; 風控 2026-11-01 P4／P5): ``/today`` in the
#: ``emergency_frozen`` mode, first in the block after FROZEN_NOTE (FROZEN →
#: W-B6 → W-B1d → ENTRY → W-B6b), for the stamped 待成交買單 the book may still
#: fill. Its lines are left out of SAME_DAY_EARLIER_ENTRY_NOTE. Counts and
#: items as in W-B1.
PENDING_ENTRY_FROZEN_NOTE = (
    "尚有 {entry_count} 筆在全部出清提交前已產生、尚未結算的 R 系列買進指令："
    "{entry_items}。暫停期間不再產生新的進場指令，但這幾筆已產生的指令未被取消，"
    "帳冊會照常以預定執行日開盤價判定，判定成交即記為持有批次並扣除帳冊現金。"
    "本系統不下單，也無法替你在券商撤單：若你在券商的買進實際成交，"
    "實際持股以你的券商回報為準；若未成交（包括未下單或已自行撤單），"
    "帳冊判定成交的批次將與你的實際持股不符。"
)

#: W-B2 (ADR-0034 Decision 5, 風控 D1): the label of an open batch whose buy was
#: stamped by an exit (``entry_before_exit_on``); kept until the batch closes.
#: Never shortened or cut off to fit -- 風控 reviews any layout that cannot hold it.
ENTRY_BEFORE_EXIT_LABEL = "出清前的買進指令，暫停期間記入帳冊"

#: W-B2L (revised by 風控 2026-11-04 第 6 點, F-11): right after W-B2 on the batch
#: row, and on every S/P/EMERGENCY line of that batch that names it (a
#: ``batch_no``), in a field of its own (never part of ``directive_line``, VETO).
#: An S2 line gets W-B2LS instead. ``{entry_date}`` is the batch's
#: ``entry_date``. Rendered only by :func:`app.playbook.service.entry_before_exit_note`.
ENTRY_BEFORE_EXIT_NOTE = (
    "此批次來自你提交全部出清前已產生的 R 系列買進指令，"
    "於 {entry_date} 以開盤價在帳冊判定成交後記為持有，"
    "不在它記為持有之前你提交的全部出清範圍內。本系統不下單："
    "若你在券商的這筆買進實際成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），你在券商並無對應這批的持股，"
    "請勿就這批到券商下賣單。"
)

#: W-B2LS (風控 2026-11-04 S6 第 5 點): instead of W-B2L on a sell line with no
#: ``batch_no`` (S2, the whole symbol) when an open batch of that symbol carries
#: W-B2. ``{labeled_count}`` counts those batches; ``{labeled_items}`` joins
#: :data:`EMERGENCY_EXIT_LABELED_ITEM` (``remaining_shares``, plain integer) with 「、」
#: by batch_no; ``{entry_dates}`` is their ``entry_date`` through :func:`date_list`.
ENTRY_BEFORE_EXIT_SYMBOL_NOTE = (
    "本列賣出股數包含這檔在帳冊中的 {labeled_count} 批：{labeled_items}。"
    "這幾批來自你提交全部出清前已產生的 R 系列買進指令，"
    "於 {entry_dates} 以開盤價在帳冊判定成交後記為持有，"
    "不在它們記為持有之前你提交的全部出清範圍內。本系統不下單："
    "若你在券商的這些買進實際成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），你在券商並無這幾批的持股，"
    "本列賣出股數會多於你在券商的實際持股，請勿就這幾批的股數到券商下賣單。"
)

#: W-B2LSf (風控 2026-11-04 E-30 裁示第二節之 1, (δ)): instead of W-B2LS when premise P
#: fails on an S2 line (補充四釐清七 E-30 第 3、4 點) and at least one item is left after
#: the ``remaining_shares > 0`` filter. Same field and placeholders as W-B2LS; never
#: followed by W-B2LSr.
ENTRY_BEFORE_EXIT_SYMBOL_UNMATCHED_NOTE = (
    "本列賣出股數是依產生本列時的帳冊計算的；"
    "帳冊中這檔目前記為持有的批次與股數可能已與當時不同，"
    "本系統無法確認本列股數是否包含下列 {labeled_count} 批：{labeled_items}。"
    "這幾批來自你提交全部出清前已產生的 R 系列買進指令，"
    "於 {entry_dates} 以開盤價在帳冊判定成交後記為持有，"
    "不在它們記為持有之前你提交的全部出清範圍內。本系統不下單："
    "若你在券商的這些買進實際成交，實際持股以你的券商回報為準，"
    "本列賣出股數可能少於你在券商的這檔持股；若未成交（包括未下單或已自行撤單），"
    "你在券商並無這幾批的持股，本列賣出股數可能多於你在券商的實際持股，"
    "請勿就超過你在券商實際持股的股數到券商下賣單。"
)

#: W-B2LSr: appended to W-B2LS, in the same field, only when the line's ``shares``
#: exceed those batches' ``remaining_shares`` together.
ENTRY_BEFORE_EXIT_SYMBOL_REST_NOTE = "本列其他批次的股數不受這幾批影響，以本列為準。"

#: W-B3 (ADR-0034 Decision 5; last sentence revised by 風控 2026-11-04 第 2 點, D7):
#: ``settlement.warnings``, right after SETTLEMENT_SUMMARY and before N2, when
#: this run judged a stamped buy executed and so labeled its batch. ``{count}``
#: counts those lines; ``{entry_items}`` as in W-B1.
SETTLEMENT_ENTRY_BEFORE_EXIT_NOTE = (
    "本次結算中，有 {count} 筆是你提交全部出清前已產生的 R 系列買進指令，"
    "帳冊已依預定執行日開盤價判定成交，記為持有批次並扣除帳冊現金：{entry_items}。"
    "這些批次未涵蓋在先前的出清內，S/P 系列停損停利會照常評估它們。本系統不下單，"
    "無法得知你在券商的這些買進是否實際成交：若已成交，實際持股以你的券商回報為準；"
    "若未成交（包括未下單或已自行撤單），這些批次與你的實際持股不符。可再次提交全部出清，"
    "替這些批次產生賣出指令。"
)

#: 鐵律④ (T5). Never a denial: the change is recorded and dated.
RULE_CHANGE_PENDING = (
    "規則修改已記錄為待生效，生效日 {effective_date}（版本 {version}）；當日不套用。"
)

#: CEO 裁決六: a fast market raises refusal strength, and the refusal states the
#: measurement it was raised on.
FAST_MARKET_REFUSAL_SUFFIX = (
    "目前符合快市條件（20 日年化波動率 {vol}%、"
    "近 {lookback} 交易日有 {moves} 日 |漲跌幅| ≥{move_pct}%）；快市期間規則不放寬。"
)

#: The same statement when the volatility itself is missing. 覆審: an absent
#: volatility may not be rendered as 「—%」 -- the sentence says the threshold was
#: not used at all, so no reader can take a dash for a measurement.
FAST_MARKET_NO_VOL_NOTE = (
    "目前符合快市條件（近 {lookback} 交易日有 {moves} 日 |漲跌幅| ≥{move_pct}%；"
    "20 日年化波動率資料暫缺，本次未採用波動率門檻）；快市期間規則不放寬。"
)

FAST_MARKET_REASON = (
    "20 日年化波動率 {vol}%；近 {lookback} 交易日 |漲跌幅| ≥{move_pct}% 共 {moves} 日。"
)

#: EMERGENCY_EXIT 回報 (覆審定稿). 「已受理」, never 「已執行／已出清」: what the
#: module produced is an instruction, and the fill is the broker's to report.
EMERGENCY_EXIT_RESULT = (
    "EMERGENCY_EXIT 已受理：已產生 {batches} 批、共 {shares} 股的賣出指令，"
    "預定執行日 {execution_date} 開盤以市價單送出，"
    "市價單在跌停或無量時可能無法成交，實際成交結果以你的券商回報為準；"
    "R 系列（新倉進場）自 {executed_at} 起暫停 {freeze_days} 交易日（依交易日曆），"
    "預計 {until} 恢復；S/P 系列停損停利仍照常評估。"
)

EMERGENCY_EXIT_EMPTY = (
    "EMERGENCY_EXIT 已受理：目前無持有批次，未產生賣出指令；"
    "R 系列（新倉進場）自 {executed_at} 起暫停 {freeze_days} 交易日（依交易日曆），"
    "預計 {until} 恢復；S/P 系列停損停利仍照常評估。"
)

#: N-166 風控 S1 (ADR-0033 C-8 second branch): no new line was written because
#: every held batch already carries an earlier, still unsettled EMERGENCY sell.
#: Self-contained on purpose -- the post-submit banner shows no directive rows,
#: and a user whose first response was lost has to learn the earlier lines from
#: this sentence alone. Its 「若你尚未…為準」 clause may not be dropped (EX-2).
EMERGENCY_EXIT_ALREADY_PENDING = (
    "EMERGENCY_EXIT 已受理：本次未產生新的賣出指令。"
    "目前全部 {pending_batches} 批、共 {pending_shares} 股的持有批次，"
    "都已有你先前提交全部出清時產生、尚未結算的賣出指令"
    "（預定執行日 {pending_execution_dates} 開盤以市價單送出）；"
    "這些先前的指令仍然有效，本次未取消、未修改，也未重新產生。"
    "本次回應不是另一筆賣出指令，請勿據此到券商重複下單；"
    "若你尚未依先前的指令下單，以上述 {pending_batches} 批、共 {pending_shares} 股為準。"
    "市價單在跌停或無量時可能無法成交，實際成交結果以你的券商回報為準；"
    "R 系列（新倉進場）自 {executed_at} 起暫停 {freeze_days} 交易日（依交易日曆），"
    "預計 {until} 恢復；S/P 系列停損停利仍照常評估。"
)

#: N-166 風控 S2: appended to :data:`EMERGENCY_EXIT_RESULT` when this
#: submission wrote lines for some batches and others were already covered.
EMERGENCY_EXIT_PENDING_NOTE = (
    "另有 {pending_batches} 批、共 {pending_shares} 股已有你先前提交全部出清時產生、"
    "尚未結算的賣出指令（預定執行日 {pending_execution_dates} 開盤以市價單送出），"
    "本次未重新產生；這些先前的指令仍然有效，請勿就這 {pending_batches} 批到券商重複下單；"
    "若你尚未依先前的指令下單，以這 {pending_batches} 批、共 {pending_shares} 股為準。"
)

#: N-166 風控 S3: appended after S1 or S2 whenever any earlier line's 預定執行日
#: is before the submission day and it is still unsettled.
EMERGENCY_EXIT_PENDING_PAST_DUE_NOTE = (
    "先前的指令中，預定執行日 {past_due_dates} 已過、仍未結算；"
    "本系統不下單，也無法得知你在券商是否已賣出，請以你的券商回報為準。"
)

#: N-166 風控 S10 (CEO #87／#89 判準 Z): appended after [S3] in the RESULT and
#: ALREADY_PENDING branches when a held batch has an unsettled EMERGENCY sell
#: that no longer covers it -- its 預定執行日 has no daily bar while a later day
#: does. Those lines are not cancelled, so they are disclosed, with both
#: branches of what the user may already have done (EX-2, R10).
EMERGENCY_EXIT_STALE_PENDING_NOTE = (
    "另有 {stale_batches} 批的先前出清賣出指令至今未能結算：{stale_items}。"
    "這些指令的預定執行日沒有日線開盤價（可能是該日休市，也可能是資料缺漏），"
    "而之後的交易日已有日線資料，因此本系統不再以這些指令涵蓋上述批次。"
    "先前的這些指令並未被取消；若日後補得該日的開盤價，帳冊仍可能依該日開盤價判定，"
    "但同一批次在帳冊的股數不會重複減少，判定的日期與價格可能與你實際賣出的不同。"
    "本系統不下單，無法得知你是否已就這幾批在券商賣出："
    "若你已賣出且成交（不論是否依先前的指令），你在券商已無這幾批的持股，"
    "本則回應前段所述這幾批的賣出指令不適用於你，請勿就這幾批到券商重複下賣單；"
    "若尚未賣出（包括該日休市、未下單或未成交），以本則回應前段所述的賣出指令為準。"
)

#: One ``{stale_items}`` entry of S10, joined by 「、」 in (symbol, batch_no)
#: order. ``{shares}`` is the batch's ``remaining_shares``, never a sum of lines.
EMERGENCY_EXIT_STALE_ITEM = (
    "{symbol}第 {batch_no} 批 {shares} 股（未能結算的指令預定執行日 {stale_dates}）"
)

#: RC-1710-B (風控 2026-12-11, RC-1710～RC-1716; RC-1670): one per new EMERGENCY
#: sell whose symbol had no bar (``snapshot is None``). The sell is written all
#: the same, so the sentence says it was, that it is in the RESULT counts, that
#: it carries no reference price, and when it stays unsettled. No source clause
#: (RC-1711); ``{status_label}`` comes from :func:`data_status_label` only.
EMERGENCY_EXIT_NO_DATA_NOTE = (
    "{symbol}第 {batch_no} 批 {shares} 股的出清賣出指令已產生，並已算入本回執的批數與股數合計。"
    "這檔資料狀態為「{status_label}」，目前沒有可用的日線資料，指令沒有參考價；"
    "結算依預定執行日 {execution_date} 的開盤資料判定，若該日仍沒有開盤資料，這筆會維持待結算。"
)

#: N-166 風控 S6 (CEO #77): the last sentence of any of the three branches when
#: this submission moved a running freeze later. Decided from the value read
#: under the write lock and the one written in the same transaction; nothing
#: about it is stored (ADR-0033 C-9).
EMERGENCY_EXIT_FREEZE_EXTENDED_NOTE = (
    "因本次再次提交全部出清，R 系列（新倉進場）的預計恢復日由 {previous_until} 延後至 {until}，"
    "暫停交易日數改自 {executed_at} 起重新計算。"
)

#: N-166 風控 S7 (F-c): replaces the freeze clause of all three branches -- from
#: :data:`_FREEZE_CLAUSE_HEAD` to the end -- when the stored 恢復日 is later
#: than the one this submission computes, so the 「自 {executed_at} 起暫停
#: {freeze_days} 交易日」 count would be untrue.
EMERGENCY_EXIT_FREEZE_KEPT_CLAUSE = (
    "R 系列（新倉進場）維持暫停，預計 {until} 恢復"
    "（依交易日曆；沿用先前已設定、較晚的恢復日，本次未縮短）；S/P 系列停損停利仍照常評估。"
)

#: Where the freeze clause starts in RESULT, EMPTY and ALREADY_PENDING alike;
#: S7 replaces everything from here to the end of the template.
_FREEZE_CLAUSE_HEAD = "R 系列（新倉進場）自 {executed_at} 起暫停"

#: EMERGENCY_EXIT 確認畫面的事實核取句, in display order (文案閘門 版本 1 底本 +
#: 覆審定稿 for 2 and the new 4). None of them may be pre-ticked, none may carry
#: a countdown, and the 快市 note may not appear anywhere in this flow -- the
#: exit is the one path with no friction on it (EX-2 / 出口零摩擦).
EXIT_CONFIRM_CHECKS: tuple[str, ...] = (
    "此操作將對目前持有的全部標的、全部批次送出出清指令；"
    "不可只出清部分標的或部分批次，亦不可指定單一標的"
    "（如需針對單一標的停損，請改用該標的的 S 系列規則）。",
    "送出後，R 系列（新倉進場）暫停 {freeze_days} 個交易日"
    "（預計恢復日：{FREEZE_UNTIL}，依交易日曆計算）。",
    "凍結期間內，S／P 系列（停損／停利）仍照常評估；凍結期間仍可再次送出全部出清。",
    "本操作產生的是賣出指令，不是成交：T+1 開盤以市價單送出，跌停或無量時可能無法成交。",
)

#: 四輪收斂裁決, revised by 風控 Q8 (2026-10-31, 1b): what stands in for check 2
#: whenever the page has no usable ``exit_confirm`` block to show -- the response
#: carried none, or ``/today`` is pending, failed on first load, or failed on a
#: background refetch (the stale block is never used). The fact of the freeze is
#: still disclosed before submit; the two numbers are named as missing. It
#: promises only the 預計恢復日 and only in the result of an **accepted**
#: submission: a failed submit has no result, and after the N-166 F-c branch (S7)
#: that result carries ``{until}`` but no day count, so the earlier "兩者於送出後
#: 的執行結果中顯示" was untrue in both cases. Every accepted message (RESULT,
#: EMPTY, S1, S7) carries ``{until}``; that is pinned backend-side. It is never
#: rendered on the normal path, and it does not block the submit -- a missing
#: field may not become a locked door (EX-2 出口零摩擦).
#:
#: The playbook itself never emits this string: the degraded branch is a client
#: state (no block arrived), so the sentence is mirrored by the client and lives
#: here as its single approved source.
EXIT_CONFIRM_FREEZE_DEGRADED = (
    "送出後，R 系列（新倉進場）暫停；本次未能取得暫停交易日數與預計恢復日，"
    "預計恢復日會在受理後的執行結果中顯示。"
)

#: 風控 Q11 (2026-10-31, R-6): the notice the client shows inside the Step 2/3
#: dialog after it replaced a check sentence and, in doing so, cleared at least
#: one tick the user had already made. Rendered **only** in that case -- never on
#: open, never when ``/today`` merely failed, never when a changed sentence had
#: not been ticked, never while a submit is in flight -- so that "有變動的項目已
#: 改為未勾選" is always true. It is a statement of fact, not a precondition: it
#: blocks nothing, and ticking again lets the flow continue (EX-2 / EX-5 / H-1).
#:
#: Like :data:`EXIT_CONFIRM_FREEZE_DEGRADED`, the playbook never emits it; the
#: client mirrors it and this constant is its single approved source.
EXIT_CONFIRM_CHECKS_UPDATED = (
    "核取句已依最新取得的資料更新，有變動的項目已改為未勾選，請重新閱讀後再勾選。"
)

#: N-166 風控 S9: check 2 in place of the standard one **only** when the
#: max rule (CEO #77) keeps a stored 恢復日 later than ``as_of`` shifted by the
#: freeze length, so 「暫停 N 個交易日」 would understate the pause.
EXIT_CONFIRM_FREEZE_KEPT_CHECK = (
    "送出後，R 系列（新倉進場）維持暫停（預計恢復日：{FREEZE_UNTIL}，依交易日曆計算；"
    "沿用先前已設定、較晚的恢復日）。"
)

#: NB-6 出清失敗面板 (N-166 合併後版本, 風控 2026-10-31 已知限制與 NB-6 合併後字面
#: 裁示 第 3 項): the label and paragraphs 1 and 2. Paragraph 3 is
#: :data:`EXIT_RESULT_UNCONFIRMED_RETRY` below (revised by CEO #87 回審). The panel
#: is shown by the client for **every** failed submit -- 5xx, other non-2xx,
#: network failure, unparsable body -- and nothing else is appended to it (no
#: backend text, no status code). It must assert neither 「已處理」 nor 「未處理」:
#: a 500 may land before the write (state i) or after the commit (state iii); the
#: 「只暫停了」 state (ii) no longer exists since the command and the freeze share
#: one transaction (ADR-0033 C-1). 「安全」「放心」 may never appear. Wording is
#: copied verbatim from the ruling; the playbook never emits these strings -- the
#: client mirrors them and these constants are the single approved source.
#: Release-coupled with N-166 like paragraph 3.
#:
#: Paragraph 2 (:data:`EXIT_RESULT_UNCONFIRMED_BADGE`) is the 風控 2026-11-04 第 3 點
#: second version: three sentences, one paragraph -- never split, merged or
#: reordered. It names the N-171 block by :data:`PENDING_EXIT_BLOCK_TITLE`
#: verbatim and scopes it to batches the book still holds, so it may only ship
#: in a build that carries that block, with a backend no older than the client
#: (風控 2026-11-03 上線耦合); its earlier versions may not come back. Replaced
#: atomically with the client mirror and both guard tests (ADR-0039 Decision 13).
#: Re-reviewed when group B ships.
EXIT_RESULT_UNCONFIRMED_LABEL = "無法確認全部出清的處理結果"
EXIT_RESULT_UNCONFIRMED_STATES = (
    "這次送出未取得可確認結果的回應。目前可能尚未處理，也可能已受理："
    "R 系列（新倉進場）已暫停，持有批次也都已有賣出指令。"
)
EXIT_RESULT_UNCONFIRMED_BADGE = (
    "頁面上方的狀態列在重新取得資料後，其模式徽章會顯示 R 系列（新倉進場）目前是否已暫停，"
    "但不會顯示賣出指令；若這次送出前 R 系列就已暫停，徽章也無法顯示這次是否已受理。"
    "重新取得資料後，"
    "排程台上的「全部出清產生、尚未結算的賣出指令」區塊會列出所屬批次在帳冊仍記為持有、"
    "尚未結算的出清賣出指令；若這次送出前就已有這類指令，該區塊也無法顯示這次是否已受理。"
    "該區塊沒有出現或未列出某一批，不代表這次未受理：例如沒有持有批次時不會產生賣出指令，"
    "指令結算後、或所屬批次在帳冊已不再記為持有時，也不再列於該區塊。"
)

#: NB-6 出清失敗面板 第 3 段，N-166 合併後版本 as revised by 風控 2026-10-31
#: (CEO #87 回審): once 判準 Z can write a second line for a batch, 「不會再重複
#: 產生」 needs its exception stated, or the sentence implies re-sending is
#: always without effect. The paragraph's two sentences are one unit -- never
#: split, merged, trimmed or reordered -- and 「安全」「放心」 may never appear.
#:
#: Release-coupled (風控 硬性條件): only in a build that carries 判準 Z. The client
#: mirror and its guard test belong to the 出清畫面包 (N-164/N-165/N-170, PRD
#: FR-8b／FR-11); this constant is the approved single source the mirror is
#: checked against.
EXIT_RESULT_UNCONFIRMED_RETRY = (
    "你可以再次送出：已有尚未結算之出清賣出指令的持有批次，不會再重複產生賣出指令，"
    "除非該指令的預定執行日沒有日線開盤價、且之後的交易日已有日線資料，"
    "這時會為該批次另行產生賣出指令；但再次送出可能延後 R 系列（新倉進場）的預計恢復日。"
    "再次送出若取得回應，回應會說明該次的處理結果，包括先前已有、尚未結算的賣出指令。"
)

#: N-171 群組 A: the pending-exit block on ``/today`` (ADR-0039 Decision 1, 4, 5;
#: 補充一 S-1, S-2). Verbatim from 風控 2026-11-03 第二節之 2 (A-1, A-3～A-9,
#: A-11～A-14) and 風控 2026-11-04 (A-2 revised, A-15); A-10 is the existing
#: :data:`EMERGENCY_EXIT_STALE_ITEM`. The service composes the block in the fixed
#: order and the client renders it as given -- it never reorders, filters or
#: writes text of its own:
#:
#: * authored: A-1 → A-2 →［A-7］→ A-3 → covering rows (A-5 ＋［A-6］＋［A-15］)
#:   →［A-8 → A-9 → stale rows (STALE_ITEM ＋ A-11 or A-12 ＋［A-15］)］→ A-14;
#: * unauthored: A-1 → A-2 → A-4 → rows (A-5 ＋［A-6］＋［A-15］) → A-13 → A-14.
#:
#: ``{read_at}`` in A-2 is left in place: the client substitutes
#: ``formatDateTime(as_of)`` of the same response, exactly once (P-8). 「建議」
#: appears only in A-2's attribution negation 「非本系統的判斷或建議」 (allowlisted).

#: A-1, the block's title. NB-6 paragraph 2 names the block by this exact text.
PENDING_EXIT_BLOCK_TITLE = "全部出清產生、尚未結算的賣出指令"
#: A-2 (風控 2026-11-04 revision): always rendered with the block, before every row.
PENDING_EXIT_BLOCK_LEAD = (
    "本區塊依 {read_at} 讀取的紀錄，列出你先前提交「全部出清」時產生、帳冊尚未結算，"
    "且所屬批次在帳冊仍記為持有的賣出指令；這些指令是該要求的機械執行結果，"
    "非本系統的判斷或建議。它們不由規則集產生，不列入指令帳冊，"
    "也不是依本頁面所載收盤資料重新計算的結果；"
    "本頁其他說明若提到指令帳冊中的指令或未產生指令，不包括本區塊的指令。"
    "所屬批次在帳冊已不再記為持有的出清賣出指令，即使尚未結算，也不列入本區塊；"
    "未列入不代表該指令已經結算或被取消，也不代表你在券商已賣出這批。本系統不下單，"
    "無法得知你是否已依出清賣出指令在券商下單或成交，實際持股以你的券商回報為準。"
)
#: A-3: the covering section's lead (authored path, one covering row or more).
PENDING_EXIT_COVERED_LEAD = (
    "下列指令仍涵蓋所列批次。若你已依這些指令在券商賣出且成交，你在券商已無這幾批的持股，"
    "請勿就同一批到券商重複下賣單；若你在券商仍持有這幾批而尚未賣出（包括未下單或未成交），"
    "以下列批次與股數為準。市價單在跌停或無量時可能無法成交，"
    "實際成交結果以你的券商回報為準。"
)
#: A-4: the only lead of the unauthored path, whose rows are not classified.
PENDING_EXIT_UNCLASSIFIED_LEAD = (
    "若你已依下列指令在券商賣出且成交，你在券商已無這幾批的持股，"
    "請勿就同一批到券商重複下賣單；若你在券商仍持有這幾批而尚未賣出（包括未下單或未成交），"
    "以下列批次與股數為準。市價單在跌停或無量時可能無法成交，"
    "實際成交結果以你的券商回報為準。"
)
#: A-5: a covering or unclassified row; ``{shares}`` is the batch's ``remaining_shares``.
PENDING_EXIT_ITEM = (
    "{symbol}第 {batch_no} 批賣出 {shares} 股（預定執行日 {execution_dates} 開盤以市價單送出）"
)
#: A-6: on a covering or unclassified row when :func:`app.playbook.service.exit_row_past_due`.
PENDING_EXIT_PAST_DUE_NOTE = (
    "預定執行日 {past_due_dates} 已過、仍未結算；本系統不下單，"
    "也無法得知你在券商是否已賣出這批，請以你的券商回報為準。"
)
#: A-7: the covering section's label, only when the stale section is there too.
PENDING_EXIT_COVERED_LABEL = "仍涵蓋所列批次的指令"
#: A-8: the stale section's label (authored path only).
PENDING_EXIT_STALE_LABEL = "已不再涵蓋該批次、仍未結算的先前指令"
#: A-9: the stale section's lead.
PENDING_EXIT_STALE_LEAD = (
    "下列先前的出清賣出指令至今未能結算：其預定執行日沒有日線開盤價（可能是該日休市，"
    "也可能是資料缺漏），而之後的交易日已有日線資料，因此本系統不再以這些指令涵蓋所列批次。"
    "這些指令並未被取消；若日後補得該日的開盤價，帳冊仍可能依該日開盤價判定，"
    "但同一批次在帳冊的股數不會重複減少，判定的日期與價格可能與你實際賣出的不同。"
    "本系統不下單，無法得知你是否已就這幾批在券商賣出："
    "若你已賣出且成交（不論是否依先前的指令），你在券商已無這幾批的持股，"
    "本區塊所列這幾批的賣出指令都不適用於你，請勿就這幾批到券商重複下賣單；"
    "若尚未賣出（包括該日休市、未下單或未成交），見各列的說明。"
)
#: A-11: on a stale row whose batch also has a covering line.
PENDING_EXIT_STALE_ALSO_COVERED_NOTE = (
    "這批另有上列仍涵蓋的賣出指令；若你在券商仍持有這批而尚未賣出，以上列該批的賣出指令為準。"
)
#: A-12: on a stale row whose batch has no covering line.
PENDING_EXIT_STALE_UNCOVERED_NOTE = (
    "這批目前沒有仍涵蓋它的出清賣出指令，帳冊仍記為持有；若你在券商仍持有這批而尚未賣出，"
    "可再次提交全部出清，替這批產生新的賣出指令。"
)
#: A-13: closes the unauthored path's rows, before A-14.
PENDING_EXIT_UNAUTHORED_NOTE = (
    "目前尚無你本人的規則集設定或修改紀錄，本頁不執行結算，也不載入日線資料："
    "在你確認規則集之前，帳冊不會依預定執行日開盤價判定上列指令，它們會持續列在本區塊；"
    "本頁也無法判斷其中是否有因預定執行日沒有日線開盤價、已不再涵蓋該批次的指令。"
    "本頁其他說明若提到你目前持有某檔、尚未出清，是指帳冊尚未結算上列指令而仍記為持有，"
    "不是指上列指令未產生，也不代表你在券商的持股狀態。"
)
#: A-14: always the block's last sentence; never decided from the receipt store.
PENDING_EXIT_RECEIPT_OVERLAP_NOTE = (
    "本頁若同時顯示以「EMERGENCY_EXIT 已受理」開頭的說明，其中所述、"
    "尚未結算的賣出指令與本區塊所列的是同一組指令，不是另外一組。"
)
#: A-15 (風控 2026-11-04 第 4 點, required): on any row one of whose lines asks for
#: more shares than the batch still holds (:func:`app.playbook.service.exit_row_shares_reduced`).
PENDING_EXIT_SHARES_REDUCED_NOTE = (
    "這批在出清賣出指令產生之後，帳冊又依其他賣出指令（例如停損、停利）判定賣出一部分，"
    "因此上列股數是帳冊目前仍記為持有的股數，少於這批出清賣出指令產生時所列的股數。"
    "本系統不下單，無法得知你是否已依那些其他賣出指令在券商賣出：若已賣出且成交，"
    "上列股數已扣除那部分；若未下單或未成交，你在券商的這批持股可能多於上列股數，"
    "多出的股數不在帳冊內，S/P 系列不會評估它們的停損停利，再次提交全部出清也不會涵蓋它們，"
    "實際持股以你的券商回報為準。"
)

#: RC-1700-C: :data:`SETTLEMENT_NO_OPEN_PRICE`'s ``{source_clause}`` when the
#: series has bars; empty otherwise. Not :func:`data_source_clause` (RC-1702).
SETTLEMENT_SOURCE_CLAUSE = "／來源 {source}"

#: T+1 結算 (CEO 裁決七). A line is settled against the 預定執行日's opening
#: price; without that price the line stays pending and is named, never guessed.
#: RC-1700-S1 (風控 2026-12-11, RC-1700～RC-1706): the old ``{status}／來源
#: {source}`` part is now the status label and :data:`SETTLEMENT_SOURCE_CLAUSE`.
#: Rendered by :func:`settlement_no_open_price` only (RC-1656″ 第 3-1 點).
SETTLEMENT_NO_OPEN_PRICE = (
    "{symbol} 預定執行日 {execution_date} 尚無日線開盤價"
    "（資料狀態「{status_label}」{source_clause}），"
    "本筆未結算，維持待結算狀態。"
)
#: ADR-0051 B16: the one spelling of the block's name. The three settlement sentences
#: below point at it by this constant, so a rename cannot leave them behind.
RECENT_SETTLEMENTS_HEADING = "近期帳冊判定紀錄"

#: (A) The summary of a settlement that judged at least one line (RC-1716 and
#: N-185, RC-1721): the rule each line is judged by, never a date (RC-1733).
#: ``{executed}`` and ``{missed}`` count ``settled``; ``{pending}`` is
#: ``len(unsettled)`` after the G1 and N1／N1b passes (RC-1734 I3). Rendered by
#: :meth:`app.playbook.service.PlaybookService._settle_pending` only, when
#: ``settled`` is non-empty; otherwise :data:`SETTLEMENT_SUMMARY_NONE_JUDGED`.
#: 風控 2026-12-28 逐字定稿 RC-2491 R1 (ADR-0051 Decision 10), replacing RC-1730-A: this
#: settlement only, EMERGENCY sells included, then where the lasting list is. The
#: broker clause stays in the sentence but no longer closes it (RC-1722 第 7 條).
SETTLEMENT_SUMMARY = (
    "T+1 結算：各筆指令依其預定執行日的開盤價判定。只算本次結算（含全部出清的賣出）"
    "：帳冊判定成交 {executed} 筆、帳冊判定未成交（MISSED）{missed} 筆；"
    "本次結算範圍內另有未結算 {pending} 筆，預定執行日在範圍之外的指令不計入；"
    f"實際成交結果以你的券商回報為準。逐筆判定請看排程台頁面的「{RECENT_SETTLEMENTS_HEADING}」（"
    "該區塊不含全部出清的賣出，筆數不一定相同）。"
)
#: (B) The summary of a settlement that had lines in range but judged none of
#: them (all without an opening price, refused by G1, or claimed by another run;
#: RC-1721): ``settled`` is empty. ``{pending}`` as in (A), and may be 0 when
#: another run claimed every line (RC-1732 第 4 點). Shares its opening clause
#: with :data:`SETTLEMENT_NOTHING_PENDING` but never stands for it: tell the two
#: apart by equality, never by prefix (RC-1734 I6). 風控 2026-12-28 逐字定稿
#: RC-2491 R2 (ADR-0051 Decision 10), replacing RC-1730-B: earlier outcomes are not
#: in it, and it says where they are.
SETTLEMENT_SUMMARY_NONE_JUDGED = (
    "T+1 結算：本次結算沒有判定任何指令；本次結算範圍內維持待結算的指令有 {pending} 筆，"
    "預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。"
    "這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；"
    f"請看排程台頁面的「{RECENT_SETTLEMENTS_HEADING}」（全部出清的賣出不在那裡）"
    "。"
)
#: The only warning of a settlement with no line in range: rendered by
#: :meth:`app.playbook.service.PlaybookService._settle_pending` only when
#: ``pending_directives(on_or_before=as_of)`` is empty, so there was nothing in
#: range to judge and every line outside it (預定執行日 after ``as_of``) is still
#: pending. A run with lines in range that judged none of them ends with
#: :data:`SETTLEMENT_SUMMARY_NONE_JUDGED` instead; the two share their opening
#: clause and are told apart by equality, never by prefix (RC-1734 I6, RC-1784).
#: Static, one element of ``settlement.warnings``, no placeholder. 風控 2026-12-28
#: 逐字定稿 RC-2491 R3 (ADR-0051 Decision 10), replacing the 2026-11-04 text; golden
#: ADR51-D2～D4.
SETTLEMENT_NOTHING_PENDING = (
    "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，"
    "維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，"
    f"不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「{RECENT_SETTLEMENTS_HEADING}」"
    "（全部出清的賣出不在那裡）。"
)

#: N171-C17′ (ADR-0039 補充一 S-3; 風控 2026-11-04 第 2 點; text 逐字定稿 RC-2491): the one
#: warning of ``POST /api/playbook/settle`` while no user rule set exists. Only
#: :meth:`app.playbook.service.PlaybookService.settle_on_request` returns it, and
#: alone -- never with :data:`SETTLEMENT_NOTHING_PENDING`,
#: :data:`SETTLEMENT_SUMMARY` or :data:`SETTLEMENT_SUMMARY_NONE_JUDGED` (RC-1785:
#: it returns before ``_settle_pending``). ``/today`` never carries it: its unauthored path
#: keeps ``settlement=None``. Re-reviewed with A-13 if N-175 ever settles while
#: unauthored, or authorship gains a true→false path (補充一 S-6).
SETTLEMENT_UNAUTHORED_NOTE = (
    "T+1 結算：目前尚無你本人的規則集設定或修改紀錄，本次未執行結算，"
    "也未載入日線資料；本回應的帳冊判定成交筆數與帳冊判定未成交（MISSED）"
    "筆數為 0、已結算與未結算清單皆為空，是因為未執行結算，不代表目前沒有待結算指令。"
    "若你先前提交全部出清時已產生賣出指令，在你確認規則集之前，帳冊不會依預定執行日開盤價"
    "判定它們，它們維持待結算狀態。本系統不下單，無法得知你是否已在券商下單或成交，"
    "實際持股以你的券商回報為準。"
)

# --- N-190 (ADR-0040 Decision 7, 9) -----------------------------------------------
# Copied by program from the 「…」 of work/reviews/2026-11-04-N190重裁-風控.md (N190-I
# and its two item formats) and work/reviews/2026-11-05-N177修復與N190字面裁示-風控.md
# (B-2, B-4); tests/test_playbook_n190_wording.py re-reads both files. B-1's three
# sentences are not here (ADR-0040 Decision 10).

#: N190-I (風控 2026-11-04 第二節之 2): appended to the
#: :data:`SETTLEMENT_NO_OPEN_PRICE` reason of an unsettled S/P sell
#: (``store.SETTLED_SINCE_RULE_IDS``) when this response's ``directives`` hold a
#: later sell of the same batch -- of the same symbol when either line is S2.
#: ``/today`` only; ``POST /settle`` has no ``directives``. ``{later_items}``
#: joins the two item formats below with 「、」 by 預定執行日, batch_no.
SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE = (
    "這筆賣出指令尚未結算，帳冊未依它減少股數；"
    "本頁指令中另有 {later_items}，"
    "所列股數未扣除這筆。本系統不下單，"
    "無法得知你是否已依這筆在券商賣出："
    "若已賣出且成交，你在券商的持股可能少於上述較晚指令所列的股數，"
    "請勿就超過你在券商實際持股的股數到券商下賣單；"
    "若尚未賣出（包括該日休市、"
    "未下單或未成交），實際持股以你的券商回報為準。"
    "若日後補得這筆預定執行日的開盤價，"
    "帳冊仍可能依這筆判定成交，"
    "判定的日期與價格可能與你實際賣出的不同。"
)

#: N190-I ``{later_items}``: a per-batch line. ``{shares}`` is the line's own count.
SETTLEMENT_EARLIER_SELL_BATCH_ITEM = (
    "{symbol}第 {batch_no} 批規則 {rule_id} 賣出 {shares} 股（預定執行日 {execution_date}）"
)

#: N190-I ``{later_items}``: an S2 line (the whole symbol, no batch).
SETTLEMENT_EARLIER_SELL_SYMBOL_ITEM = (
    "{symbol}規則 {rule_id} 整檔賣出 {shares} 股（預定執行日 {execution_date}）"
)

#: B-4 (風控 2026-11-05; ADR-0040 Decision 9 第 4、5 點): takes the place of a held
#: symbol's DATA_GAP_HOLDING_NOTE when this run's snapshot is ``cached_stale``,
#: not within TTL and not demo, an SP mark of the same 預定執行日 and 依據資料日
#: was written before this run, and the 預定執行日's log has no S/P sell of the
#: symbol. Followed by A, then B, when they are rendered.
SAME_DAY_EARLIER_SP_EVALUATED_NOTE = (
    "{symbol} 本次資料狀態為「{status_label}」{source_clause}"
    "，本次未重新評估這檔；"
    "同一預定執行日稍早已有一次評估用資料日 {data_date} 的可用資"
    "料評估過這檔持有部位的停損/停利（S/P 系列），"
    "指令帳冊中同一預定執行日沒有這檔的停損/停利賣出指令，"
    "稍早的評估結果未因本次資料狀態而取消或修改。"
    "該次評估依據資料日 {data_date} 的收盤價，"
    "不反映之後的價格變動。"
)

#: B-2 (風控 2026-11-05; ADR-0040 Decision 9 第 6 點): takes the place of the status
#: branch of INDEX_DATA_GAP_NOTE -- never the ``insufficient_data`` one -- on the
#: same conditions with an M1 mark of the index's own 依據資料日.
SAME_DAY_EARLIER_M1_EVALUATED_NOTE = (
    "加權指數本次資料狀態為「{status_label}」{source_clause}，"
    "本次未重新評估 M1；M1 與快市判定維持同一預定執行日稍早一次以資料日"
    " {data_date} 的可用資料評估的結果，"
    "本次評估不產生新的 R 系列進場指令，"
    "同一預定執行日稍早已產生的指令不因此取消或修改。"
)

#: N-166 風控 N1 (CEO #87): appended to :data:`SETTLEMENT_NO_OPEN_PRICE` for an
#: unsettled EMERGENCY sell that meets 判準 Z while its batch is closed or has a
#: later EMERGENCY sell -- the line otherwise reads 「賣出 N 股、待結算」 day
#: after day. ``{batch_clause}`` takes one of the two values below only.
SETTLEMENT_EXIT_STALE_NOTE = (
    "這筆是先前全部出清產生的賣出指令，之後的交易日已有日線資料，本筆仍無法依該日開盤價結算；"
    "帳冊中這一批{batch_clause}，同一批次在帳冊的股數不會因這些賣出指令重複減少。"
    "本系統不下單，無法得知你是否已就這批在券商賣出："
    "若已賣出且成交，你在券商已無這批的持股，請勿再依本筆到券商下賣單；"
    "若尚未賣出，實際持股以你的券商回報為準。"
)
SETTLEMENT_EXIT_STALE_CLOSED = "已無持股"
SETTLEMENT_EXIT_STALE_LATER = "另有預定執行日 {later_dates} 的出清賣出指令"

#: N-166 風控 N1b (suggested, approved): the same line while its batch is still
#: held and no later EMERGENCY sell exists -- re-submitting the exit is what
#: opens the door again (EX-3). 「可」 only (D7).
SETTLEMENT_EXIT_STALE_REOPEN_NOTE = (
    "這批在帳冊仍記為持有；可再次提交全部出清，替這批產生新的賣出指令。"
)

#: N-166 風控 N2: when an EMERGENCY sell judged executed found its batch already
#: holding nothing, so the book moved no shares and no cash for it
#: (``{exit_items}`` per :data:`SETTLEMENT_EXIT_ITEM`). 風控 2026-11-04 第 1 點:
#: settlement.warnings 中緊接在 SETTLEMENT_SUMMARY 之後；同一次結算也有 W-B3 時，
#: 緊接在 W-B3 之後.
SETTLEMENT_EXIT_NOTHING_MOVED_NOTE = (
    "本次判定成交的出清賣出指令中，有 {count} 筆在判定時該批次在帳冊已無持股，"
    "帳冊股數與現金都未因這幾筆變動：{exit_items}。"
    "帳冊中這幾批只依另一筆賣出指令減少一次股數，判定的日期與價格可能與你實際賣出的不同；"
    "實際成交結果以你的券商回報為準。"
)
SETTLEMENT_EXIT_ITEM = "{symbol}第 {batch_no} 批（預定執行日 {execution_date}）"

#: G1 (ADR-0035 Decision 6′, CEO #88; 風控 CEO #87 回審 二-2): the ``unsettled``
#: reason of a buy whose 預定執行日 has its opening price but whose batch is no
#: longer ``planned``, so the book does not fill it. Replaces
#: :data:`SETTLEMENT_NO_OPEN_PRICE` for that line. ``{batch_state}`` takes one
#: of :data:`SETTLEMENT_BATCH_STATES` only; a ``planned`` batch never renders it.
SETTLEMENT_BATCH_ALREADY_FILLED_NOTE = (
    "{symbol}第 {batch_no} 批買進 {shares} 股（規則 {rule_id}，"
    "預定執行日 {execution_date}）：該日已有日線開盤價，"
    "但帳冊中這一批目前{batch_state}，不是待買進狀態，"
    "帳冊不會依本筆判定成交，股數與現金都未因本筆變動；本筆未結算，維持待結算狀態，"
    "之後的結算會繼續列出。本系統不下單，無法得知你是否已依本筆在券商買進："
    "若已買進且成交，你在券商的這檔持股可能多於帳冊所記，多出的股數不在帳冊內，"
    "S/P 系列不會評估它們的停損停利，全部出清也不會涵蓋它們，"
    "實際持股以你的券商回報為準；若未下單或未成交，帳冊不受本筆影響。"
)

#: The three ``{batch_state}`` values, by batch status.
SETTLEMENT_BATCH_STATES: dict[BatchStatus, str] = {
    "open": "已記為持有",
    "closed": "已記為持有後全數賣出",
    "skipped": "已被跳過",
}

#: 季末 REBALANCE (CEO 裁決一 / 風控 D-1).
REBALANCE_RESULT = (
    "季末 REBALANCE 已執行：總資產 {assets}，TOTAL_DEPLOY 由 {previous} 重算為 {new}"
    "（總資產 ×{ratio}%）。"
)
REBALANCE_OVERSHOOT_WARNING = (
    "【超額】目前部位市值 {deployed} 已超過新的 TOTAL_DEPLOY {new}，超額 {overshoot}；"
    "本規則集沒有自動減碼條款，超額部位不會被系統處分，處理方式須由使用者以書面規則修改提交。"
)
#: The REBALANCE line is a statement, not an order -- said on the line itself.
REBALANCE_NO_ORDER_NOTE = (
    "本列為季末資金重算紀錄，不是下單指令；不會產生買賣，執行日與參考價欄位不適用。"
)
REBALANCE_BLOCKED = (
    "季末 REBALANCE 未執行：{symbols} 沒有可用收盤價，總資產無法核算；"
    "依鐵律⑤不以缺漏資料重算 TOTAL_DEPLOY。"
)

#: ADR-0048 Decision 4 / 修訂一 M-4: the REBALANCE line's ``data_reason`` is built
#: here and nowhere else, from the snapshots its deployed value summed. Wording
#: fixed verbatim by risk-compliance-officer (RC-1857 第二部分,
#: ``work/reviews/2026-12-11-REBALANCE揭露句逐字審-RC1850至RC1857-風控.md``);
#: any change goes back to them. Sections join A -> B -> C with nothing in
#: between and only the sections with content are written.
#:
#: Section A: every non-fresh holding, ``{status_items}`` of
#: :data:`REBALANCE_STATUS_ITEM`; the label comes from :func:`data_status_label` only.
REBALANCE_STATUS_SECTION = "收盤價資料狀態：{status_items}。"
REBALANCE_STATUS_ITEM = "{symbol}「{status_label}」"
#: Section B: one group per distinct full reason string, quoted verbatim.
REBALANCE_REASON_SECTION = "{symbols}的資料說明：{reason}"
#: Section C: only when the summed snapshots' bar dates differ; every symbol is listed.
REBALANCE_DATES_SECTION = "各檔收盤價日期：{date_items}；本列依據資料日為其中最早的一天。"
REBALANCE_DATE_ITEM = "{symbol} {date}"
#: Decision 5: the whole ``data_reason`` of a line written with no holding summed.
REBALANCE_EMPTY_INPUT_REASON = (
    "本列計算時沒有計入任何持倉，沒有使用任何收盤價，因此沒有收盤價資料可揭露；"
    "關於持倉收盤價推算的說明不適用於本列。"
)
#: Joins symbols, status items and date items inside one section.
REBALANCE_LIST_SEPARATOR = "、"
#: The full stop a quoted reason is closed with when it does not end in one.
_FULL_STOP = "。"


class RebalanceInput(NamedTuple):
    """One symbol a REBALANCE line summed, as :func:`rebalance_data_reason` reads it.

    Built by ``service.rebalance_provenance`` from the snapshot of that symbol;
    ``status`` / ``reason`` / ``data_date`` are the snapshot's own, untouched.
    """

    symbol: str
    status: str
    reason: str | None
    data_date: date


def rebalance_data_reason(inputs: Sequence[RebalanceInput]) -> str | None:
    """The REBALANCE line's ``data_reason`` (ADR-0048 Decision 4, 5; RC-1857 第二部分).

    ``inputs`` holds one entry per symbol (a repeated symbol raises: the caller
    de-duplicates). With no input at all the answer is the empty-input sentence
    alone. Otherwise ``None`` exactly when every input is ``fresh``, carries no
    reason (``None`` or empty) and shares one bar date (修訂一 M-4, RC-1853) -- any other input is
    named by symbol in at least one section.
    """
    symbols = [item.symbol for item in inputs]
    if len(set(symbols)) != len(symbols):
        raise ValueError(f"rebalance_data_reason: duplicate symbol in {sorted(symbols)!r}")
    if not inputs:
        return REBALANCE_EMPTY_INPUT_REASON
    ordered = sorted(inputs, key=lambda item: item.symbol)
    sections: list[str] = []

    status_items = [
        REBALANCE_STATUS_ITEM.format(
            symbol=item.symbol, status_label=data_status_label(item.status)
        )
        for item in ordered
        if item.status != "fresh"
    ]
    if status_items:
        sections.append(
            REBALANCE_STATUS_SECTION.format(
                status_items=REBALANCE_LIST_SEPARATOR.join(status_items)
            )
        )

    # Grouped by the complete original string; groups ordered by their smallest
    # symbol, which is the first one met since ``ordered`` is sorted.
    groups: dict[str, list[str]] = {}
    # An empty string carries nothing to quote and counts as no reason.
    for item in ordered:
        if item.reason:
            groups.setdefault(item.reason, []).append(item.symbol)
    for reason, group in groups.items():
        quoted = reason if reason.endswith(_FULL_STOP) else reason + _FULL_STOP
        sections.append(
            REBALANCE_REASON_SECTION.format(
                symbols=REBALANCE_LIST_SEPARATOR.join(group), reason=quoted
            )
        )

    if len({item.data_date for item in ordered}) > 1:
        date_items = [
            REBALANCE_DATE_ITEM.format(symbol=item.symbol, date=item.data_date.isoformat())
            for item in ordered
        ]
        sections.append(
            REBALANCE_DATES_SECTION.format(date_items=REBALANCE_LIST_SEPARATOR.join(date_items))
        )

    return "".join(sections) or None


MODE_REASON_NORMAL = "正常模式：M1 未觸發，組合未凍結。"
MODE_REASON_DEFENSE = "防守模式：指數收盤低於月線連續 {days} 日（M1）。"
MODE_REASON_FROZEN = "全凍結：{reason}，凍結至 {until}。"

#: 覆審: the day counter lives here and is recomputed on every render from the
#: trading calendar. It is never stored as part of a message, because a stored
#: 「第 3/20 交易日」 is wrong on day four.
MODE_REASON_EMERGENCY = (
    "緊急出清後凍結：R 系列（新倉進場）暫停中"
    "（第 {frozen_day}/{freeze_days} 交易日，依交易日曆），預計 {until} 恢復；"
    "S/P 系列停損停利仍照常評估。"
)

#: N-166 風控 S8: the mode line without the day counter, used **only** while
#: more than ``freeze_days + 1`` trading days remain to the 恢復日 (風控
#: 2026-10-31 第二次裁示; a stored later date kept by the max rule, or data two
#: or more sessions behind). The counter would clamp to 「第 1/N」 for days on
#: end there, which is untrue; this is 風控's one exception to VETO-4. See
#: :func:`app.playbook.engine.emergency_mode_reason`.
MODE_REASON_EMERGENCY_UNCOUNTED = (
    "緊急出清後凍結：R 系列（新倉進場）暫停中，預計 {until} 恢復（依交易日曆）；"
    "S/P 系列停損停利仍照常評估。"
)


def _format_shares(shares: int) -> str:
    return f"{shares:,}"


def _format_price(price: Decimal | None) -> str:
    return "—" if price is None else f"{price:.2f}"


def _threshold(value: Decimal | float | int) -> str:
    """A comparison threshold as the rule set writes it (``3``, ``-8``, ``15``)."""
    return f"{value:g}"


def _ratio(value: Decimal) -> str:
    """A cost multiplier as the rule set writes it (``0.90``, ``1.20``)."""
    return f"{value:.2f}"


def ratio_pct(value: Decimal) -> str:
    """A ratio field written as the percentage the sentence shows (``0.30`` -> ``30``).

    Public because :mod:`app.playbook.service` renders the same percentage into
    ``REBALANCE_RESULT``; a caller outside this module reaching for a private
    name is a review finding, not a convention (qa low, 2026-08-12).

    ``Decimal`` keeps the scale of the multiplication (``0.30 × 100`` is
    ``30.00``), which would put trailing zeros the rule set does not write into
    the sentence, so the scale is dropped here.
    """
    scaled = value * 100
    integral = scaled.to_integral_value()
    return _threshold(integral if scaled == integral else scaled.normalize())


def _amount_up(value: Decimal) -> str:
    """Whole dollars rounded up: what is held back is never understated (RC-2007 第 4 點)."""
    return f"{int(value.to_integral_value(rounding=ROUND_CEILING)):,}"


def _amount_down(value: Decimal) -> str:
    """Whole dollars rounded toward the negative (RC-2007 第 4 點)."""
    return f"{int(value.to_integral_value(rounding=ROUND_FLOOR)):,}"


def _ratio_down(value: Decimal) -> str:
    """A ratio as a percentage, one decimal, rounded toward the negative (RC-2007 第 4 點)."""
    return f"{(value * 100).quantize(Decimal('0.1'), rounding=ROUND_FLOOR)}"


def shrink_note(
    *, planned: int, actual: int, reserved_total: Decimal | None, params: RuleParams
) -> str:
    """:data:`SHRINK_NOTE` filled in; the same text goes on the line's ``rule_summary``."""
    if reserved_total is None:
        raise ValueError("a buy is only reduced when the reservation can be computed")
    return SHRINK_NOTE.format(
        cash_floor_ratio=ratio_pct(params.cash_floor_ratio),
        reserved_amount=_amount_up(reserved_total),
        planned=planned,
        actual=actual,
    )


def _unbounded_item(line: ReservedBuy) -> str:
    directive = line.directive
    template = UNBOUNDED_ITEM_NO_BATCH if directive.batch_no is None else UNBOUNDED_ITEM
    return template.format(
        symbol=directive.symbol,
        batch_no=directive.batch_no,
        execution_date=directive.execution_date.isoformat(),
    )


def _paused_reason(reason: CashFloorReason, state: CashFloorState, params: RuleParams) -> str:
    """One reason sentence. A figure its own reason needs but lacks is an error, not a 「—」."""
    template = BUYS_PAUSED_REASONS[reason]
    if reason == "cash_negative":
        return template.format(cash=_amount_down(state.cash))
    if reason == "holding_unvalued":
        return template.format(unvalued_list="、".join(state.unvalued_symbols))
    if reason == "reserve_unbounded":
        unbounded = [line for line in state.reserved if line.worst_price is None]
        return template.format(
            unbounded_count=len(unbounded),
            unbounded_list="、".join(_unbounded_item(line) for line in unbounded),
        )
    if reason == "rules_changed":
        return template
    if state.total_assets is None:
        raise ValueError(f"{reason} without 總資產")
    if reason == "total_assets_not_positive":
        return template.format(total_assets=_amount_down(state.total_assets))
    if state.reserved_total is None or state.ratio_after_reserve is None:
        raise ValueError(f"{reason} without the reservation or the ratio")
    return template.format(
        reserved_amount=_amount_up(state.reserved_total),
        cash_after_reserve=_amount_down(state.cash - state.reserved_total),
        total_assets=_amount_down(state.total_assets),
        ratio_after_reserve=_ratio_down(state.ratio_after_reserve),
        cash_floor_ratio=ratio_pct(params.cash_floor_ratio),
    )


def _allocation_note(
    item: BuyAllocation, state: CashFloorState, params: RuleParams, data_date: date
) -> str | None:
    if item.outcome == "reduced":
        note = shrink_note(
            planned=item.planned,
            actual=item.shares,
            reserved_total=state.reserved_total,
            params=params,
        )
        return f"{item.symbol}：{note}"
    if item.outcome == "exhausted":
        return SHRINK_TO_ZERO_NOTE.format(
            cash_floor_ratio=ratio_pct(params.cash_floor_ratio),
            symbol=item.symbol,
            batch_no=item.batch_no,
        )
    if item.outcome == "no_reference_price":
        return BUY_REFERENCE_PRICE_MISSING_NOTE.format(
            symbol=item.symbol, batch_no=item.batch_no, data_date=data_date.isoformat()
        )
    if item.outcome == "no_worst_price":
        return BUY_WORST_PRICE_UNKNOWN_NOTE.format(symbol=item.symbol, batch_no=item.batch_no)
    return None


def cash_floor_notes(state: CashFloorState, *, params: RuleParams, data_date: date) -> list[str]:
    """Every 鐵律① sentence of one decision, in order (RC-2007, RC-2302, RC-2303).

    The lead and all the reasons when no buy may be opened -- whether or not a buy
    was due today -- then the estimate disclosure, then each buy's own sentence.
    The preview and the locked result are both rendered here and nowhere else.
    """
    notes: list[str] = []
    if state.reasons:
        notes.append(BUYS_PAUSED_NOTE)
        notes.extend(_paused_reason(reason, state, params) for reason in state.reasons)
    if state.estimated_symbols and not state.unvalued_symbols:
        template = (
            TOTAL_ASSETS_ESTIMATED_SHORT_NOTE
            if state.ratio_after_reserve is None
            else TOTAL_ASSETS_ESTIMATED_NOTE
        )
        notes.append(
            template.format(
                symbol_list="、".join(state.estimated_symbols), data_date=data_date.isoformat()
            )
        )
    for item in state.allocations:
        note = _allocation_note(item, state, params, data_date)
        if note is not None:
            notes.append(note)
    return notes


def _rule_text_values(params: RuleParams) -> dict[str, str]:
    """Placeholder -> threshold of the active parameter version.

    Each key is either a :class:`RuleParams` field name or the name 風控 fixed in
    the approved sentence (``blacklist_days``, ``freeze_days``); the percentage
    placeholders render the ratio field they are bound to. Nothing here may be a
    literal, so a dated rule change moves every restatement with it.
    """
    return {
        "r2_change_pct_limit": _threshold(params.r2_change_pct_limit),
        "r2_bias_limit": _threshold(params.r2_bias_limit),
        "r3_max_defers": _threshold(params.r3_max_defers),
        "s1_ratio": _ratio(params.s1_ratio),
        "s1_defense_ratio": _ratio(params.s1_defense_ratio),
        "s2_ratio": _ratio(params.s2_ratio),
        # 覆審 named this placeholder {blacklist_days}; it is s2_blacklist_trading_days.
        "blacklist_days": _threshold(params.s2_blacklist_trading_days),
        "s3_unrealized_pct": _threshold(params.s3_unrealized_pct),
        "s3_freeze_trading_days": _threshold(params.s3_freeze_trading_days),
        "p1_ratio": _ratio(params.p1_ratio),
        "p2_ratio": _ratio(params.p2_ratio),
        "p2_trailing_peak_ratio": _ratio(params.p2_trailing_peak_ratio),
        "p3_bias_limit": _threshold(params.p3_bias_limit),
        "p3_bias_limit_high_vol": _threshold(params.p3_bias_limit_high_vol),
        "p3_cooldown_trading_days": _threshold(params.p3_cooldown_trading_days),
        "m1_consecutive_days": _threshold(params.m1_consecutive_days),
        "cash_floor_ratio": ratio_pct(params.cash_floor_ratio),
        # 覆審 named this placeholder {freeze_days}; it is
        # emergency_freeze_trading_days.
        "freeze_days": _threshold(params.emergency_freeze_trading_days),
        "deploy_ratio": ratio_pct(params.deploy_ratio),
    }


def rule_text(rule_id: str, params: RuleParams) -> str:
    """One rule's restatement, with the thresholds of the version in force."""
    return RULE_TEXT[rule_id].format(**_rule_text_values(params))


def attribution_note(authorship: RuleSetAuthorship) -> str:
    """The 歸屬語 for one response (風控 R2), or the 情境 1 blocking sentence.

    Three branches, exactly as 覆審 defined them: the full sentence with the
    rule set's effective date; the same sentence with the date replaced by the
    one permitted status string; and -- when there is no user record at all --
    the blocking sentence *instead of* the 歸屬語, never a shortened version of
    it.

    EMERGENCY_EXIT does not come through here at all (三輪定稿 題 7): it carries
    :data:`EXIT_ATTRIBUTION` whatever the authorship record says.
    """
    if not authorship.user_authored:
        return ATTRIBUTION_NO_USER_RULES
    if authorship.rule_set_date is None:
        status = ATTRIBUTION_DATE_STATUS_UNREADABLE.format(version=authorship.version)
        return ATTRIBUTION_NOTE_DATE_MISSING.format(RULE_SET_DATE_STATUS=status)
    return ATTRIBUTION_NOTE.format(RULE_SET_DATE=authorship.rule_set_date.isoformat())


def page_summary(
    *,
    data_date: date,
    rules_version: int,
    rules_effective_date: date | None,
    user_authored: bool | None,
) -> list[str]:
    """§6 頁面免責句, the three sentences in their fixed order (題 11).

    Sentence ② has the three branches the ruling defined and is decided by
    ``user_authored`` -- the explicit authorship record, never a date:

    * ``False`` -> (c), the first sentence of :data:`ATTRIBUTION_NO_USER_RULES`.
    * ``True`` with a readable in-force 生效日 -> (a).
    * anything else, **including an undeterminable authorship** -> (b),
      fail-closed. (b) says the date could not be read, which is the weaker of
      the two claims; (a) would assert a 生效日 that is not in evidence.
    """
    if user_authored is False:
        rules_sentence = ATTRIBUTION_NO_USER_RULES_FIRST
    elif user_authored is True and rules_effective_date is not None:
        rules_sentence = PAGE_SUMMARY_RULES.format(
            rules_version=rules_version,
            rules_effective_date=rules_effective_date.isoformat(),
        )
    else:
        rules_sentence = PAGE_SUMMARY_RULES_UNREADABLE.format(version=rules_version)
    return [
        PAGE_SUMMARY_DATA_DATE.format(data_date=data_date.isoformat()),
        rules_sentence,
        PAGE_SUMMARY_ATTRIBUTION,
    ]


class CashFloorGapNotice(NamedTuple):
    """The B-1／B-2 disclosure with the cash floor of one rule version filled in."""

    lead: str
    steps: tuple[str, ...]
    footnotes: tuple[str, ...]


def cash_floor_gap_notice(params: RuleParams) -> CashFloorGapNotice:
    """The 現金下限缺口 disclosure (RC-2284, RC-2285), one string per paragraph."""
    ratio = ratio_pct(params.cash_floor_ratio)
    return CashFloorGapNotice(
        lead=CASH_FLOOR_GAP_LEAD.format(cash_floor_ratio=ratio),
        steps=tuple(step.format(cash_floor_ratio=ratio) for step in CASH_FLOOR_GAP_STEPS),
        footnotes=tuple(note.format(cash_floor_ratio=ratio) for note in CASH_FLOOR_GAP_FOOTNOTES),
    )


def exit_confirm_checks(
    *, freeze_days: int, freeze_until: date, freeze_kept: bool = False
) -> tuple[str, ...]:
    """The EMERGENCY_EXIT confirmation checks, with the dates of this run filled.

    Returned as data so the confirmation screen renders the approved sentences
    and cannot compose its own. ``freeze_kept`` is the F-c case (風控 S9): the
    恢復日 is a stored, later one the exit will keep, so check 2 states that
    instead of a day count that would understate the pause.
    """
    checks = list(EXIT_CONFIRM_CHECKS)
    if freeze_kept:
        checks[1] = EXIT_CONFIRM_FREEZE_KEPT_CHECK
    return tuple(
        check.format(freeze_days=freeze_days, FREEZE_UNTIL=freeze_until.isoformat())
        for check in checks
    )


def date_list(days: Iterable[date]) -> str:
    """De-duplicated, ascending ISO dates joined by 「、」 (風控 N-166 佔位符定義)."""
    return "、".join(day.isoformat() for day in sorted(set(days)))


def freeze_kept_template(template: str) -> str:
    """``template`` with its freeze clause swapped for S7 (風控 F-c).

    Raises rather than appending when the clause is not found: a template that
    lost it would otherwise state both freezes at once.
    """
    head, found, _ = template.partition(_FREEZE_CLAUSE_HEAD)
    if not found:
        raise ValueError("template has no EMERGENCY_EXIT freeze clause to replace")
    return head + EMERGENCY_EXIT_FREEZE_KEPT_CLAUSE


class ExitStale(NamedTuple):
    """One held batch with earlier EMERGENCY lines that no longer cover it (S10).

    ``shares`` is the batch's ``remaining_shares``; ``dates`` are the 預定執行日
    of every such line of the batch.
    """

    symbol: str
    batch_no: int
    shares: int
    dates: tuple[date, ...]


class ExitPending(NamedTuple):
    """The earlier, still unsettled EMERGENCY lines one exit response describes.

    ``batches`` / ``shares`` count the covered **batches** -- de-duplicated by
    ``(symbol, batch_no)``, shares from their ``remaining_shares`` -- never the
    lines: a database written before N-166 can hold two lines for one batch,
    and adding their shares would double the figure again (風控 佔位符定義).

    ``execution_dates`` / ``past_due_dates`` are the opposite: taken from
    **every** line that still covers its batch under 判準 Z, so two such lines
    with two 預定執行日 both show, and a past-due one is never hidden behind a
    later twin (風控 第二次裁示 第 2 項, narrowed by the CEO #87 回審). A line
    that no longer covers is never listed here; it is in ``stale`` and S10
    discloses it, so S3 and S10 never speak about the same line.
    :func:`date_list` de-duplicates the dates for the sentence.
    """

    batches: int
    shares: int
    execution_dates: tuple[date, ...]
    past_due_dates: tuple[date, ...]
    stale: tuple[ExitStale, ...] = ()


class SameBatch(NamedTuple):
    """One W-B1d ``{dup_items}`` entry: a batch two or more K1-distinct buys name.

    ``dates`` are the 預定執行日 of those buys; :func:`date_list` de-duplicates
    and orders them for the sentence.
    """

    symbol: str
    batch_no: int
    dates: tuple[date, ...]


def same_batch_note(batches: Iterable[SameBatch]) -> str | None:
    """W-B1d for ``batches``, by symbol then batch_no; ``None`` when there is none."""
    ordered = sorted(batches, key=lambda item: (item.symbol, item.batch_no))
    if not ordered:
        return None
    return PENDING_ENTRY_SAME_BATCH_NOTE.format(
        dup_batches=len(ordered),
        dup_items="、".join(
            PENDING_ENTRY_SAME_BATCH_ITEM.format(
                symbol=item.symbol, batch_no=item.batch_no, dup_dates=date_list(item.dates)
            )
            for item in ordered
        ),
    )


class ExitLabeled(NamedTuple):
    """One W-B7 ``{labeled_items}`` entry: a labeled batch a sell of this response names.

    ``shares`` is the batch's ``remaining_shares``.
    """

    symbol: str
    batch_no: int
    shares: int


class ExitEntries(NamedTuple):
    """What the N-168 sentences of one EMERGENCY_EXIT message describe (ADR-0034).

    Read under the exit's write lock: the labeled batches its new or covering
    lines are on (W-B7), and the 待成交買單 split by G1's condition -- W-B1 類
    (W-B1, W-B1p, W-B1d) and G1 擋下類 (W-B1b). The two item lists are already
    rendered, K1-deduplicated and ordered by the service, which formats the one
    ``{entry_items}`` template for every sentence that has it.
    """

    labeled: tuple[ExitLabeled, ...] = ()
    #: W-B1's items; empty means W-B1, W-B1p and W-B1d are not rendered.
    entry_items: tuple[str, ...] = ()
    #: W-B1p: the 預定執行日 of W-B1's lines that are before the submission day.
    past_due_dates: tuple[date, ...] = ()
    #: W-B1d: the batches two or more of W-B1's lines share.
    same_batch: tuple[SameBatch, ...] = ()
    #: W-B1b's items.
    blocked_items: tuple[str, ...] = ()


#: An exit that read no labeled batch and no 待成交買單: no N-168 sentence at all.
NO_EXIT_ENTRIES = ExitEntries()


def labeled_items(labeled: Iterable[ExitLabeled]) -> str:
    """W-B7 ``{labeled_items}``: one entry per batch, (symbol, batch_no) ascending."""
    return "、".join(
        EMERGENCY_EXIT_LABELED_ITEM.format(
            symbol=item.symbol, batch_no=item.batch_no, shares=item.shares
        )
        for item in sorted(labeled, key=lambda item: (item.symbol, item.batch_no))
    )


def exit_entry_notes(entries: ExitEntries, *, describes_lines: bool) -> str:
    """［W-B7］＋［W-B1］＋［W-B1p］＋［W-B1d］＋［W-B1b］, in 風控's order (2026-11-01 P2(c)).

    ``describes_lines`` is the RESULT or ALREADY_PENDING branch: W-B7 speaks of
    「上述賣出指令」, so the EMPTY branch never carries it. W-B1p and W-B1d speak
    of 「上述買進指令」, W-B1's lines, so they only follow W-B1.
    """
    notes = ""
    if describes_lines and entries.labeled:
        notes += EMERGENCY_EXIT_LABELED_BATCH_NOTE.format(
            labeled_count=len({(item.symbol, item.batch_no) for item in entries.labeled}),
            labeled_items=labeled_items(entries.labeled),
        )
    if entries.entry_items:
        notes += EMERGENCY_EXIT_PENDING_ENTRY_NOTE.format(
            entry_count=len(entries.entry_items), entry_items="、".join(entries.entry_items)
        )
        if entries.past_due_dates:
            notes += EMERGENCY_EXIT_PENDING_ENTRY_PAST_DUE_NOTE.format(
                entry_past_due_dates=date_list(entries.past_due_dates)
            )
        notes += same_batch_note(entries.same_batch) or ""
    if entries.blocked_items:
        notes += EMERGENCY_EXIT_BLOCKED_ENTRY_NOTE.format(
            blocked_count=len(entries.blocked_items), entry_items="、".join(entries.blocked_items)
        )
    return notes


def stale_items(stale: Iterable[ExitStale]) -> str:
    """S10 ``{stale_items}``: one entry per batch, (symbol, batch_no) ascending."""
    return "、".join(
        EMERGENCY_EXIT_STALE_ITEM.format(
            symbol=item.symbol,
            batch_no=item.batch_no,
            shares=item.shares,
            stale_dates=date_list(item.dates),
        )
        for item in sorted(stale, key=lambda item: (item.symbol, item.batch_no))
    )


def emergency_exit_message(
    *,
    new_batches: int,
    new_shares: int,
    execution_date: date,
    executed_at: date,
    freeze_days: int,
    until: date,
    pending: ExitPending,
    extended_from: date | None,
    freeze_kept: bool,
    entries: ExitEntries = NO_EXIT_ENTRIES,
) -> str:
    """The EMERGENCY_EXIT message, composed in the order 風控 fixed (N-166, N-168).

    * RESULT 支 (lines written now): RESULT ＋［S2］＋［S3］＋［S10］＋［W-B7］＋
      ［W-B1］＋［W-B1p］＋［W-B1d］＋［W-B1b］＋［S6］
    * ALREADY_PENDING 支 (none written, some covered): S1 ＋［S3］＋［S10］＋
      ［W-B7］＋［W-B1］＋［W-B1p］＋［W-B1d］＋［W-B1b］＋［S6］
    * EMPTY 支 (nothing held): EMPTY ＋［W-B1］＋［W-B1p］＋［W-B1d］＋［W-B1b］＋［S6］
      -- S10 and W-B7 need a held batch, so never here.

    The three branch templates are never edited; the N-168 sentences
    (``entries``, :func:`exit_entry_notes`) are appended only (ADR-0034 C-B5,
    風控 2026-11-01 P2(b)(c)).

    ``extended_from`` is the 恢復日 read under the lock when this submission
    moved a running freeze later (S6), else ``None``. ``freeze_kept`` is F-c: a
    stored, later 恢復日 was kept, and the freeze clause becomes S7. The two
    cannot both hold -- a kept date did not move.
    """
    if new_batches:
        template = EMERGENCY_EXIT_RESULT
    elif pending.batches:
        template = EMERGENCY_EXIT_ALREADY_PENDING
    else:
        template = EMERGENCY_EXIT_EMPTY
    if freeze_kept:
        template = freeze_kept_template(template)
    pending_dates = date_list(pending.execution_dates)
    message = template.format(
        batches=new_batches,
        shares=new_shares,
        execution_date=execution_date.isoformat(),
        executed_at=executed_at.isoformat(),
        freeze_days=freeze_days,
        until=until.isoformat(),
        pending_batches=pending.batches,
        pending_shares=pending.shares,
        pending_execution_dates=pending_dates,
    )
    if new_batches and pending.batches:
        message += EMERGENCY_EXIT_PENDING_NOTE.format(
            pending_batches=pending.batches,
            pending_shares=pending.shares,
            pending_execution_dates=pending_dates,
        )
    if pending.batches and pending.past_due_dates:
        message += EMERGENCY_EXIT_PENDING_PAST_DUE_NOTE.format(
            past_due_dates=date_list(pending.past_due_dates)
        )
    if (new_batches or pending.batches) and pending.stale:
        message += EMERGENCY_EXIT_STALE_PENDING_NOTE.format(
            stale_batches=len({(item.symbol, item.batch_no) for item in pending.stale}),
            stale_items=stale_items(pending.stale),
        )
    message += exit_entry_notes(entries, describes_lines=bool(new_batches or pending.batches))
    if extended_from is not None:
        message += EMERGENCY_EXIT_FREEZE_EXTENDED_NOTE.format(
            previous_until=extended_from.isoformat(),
            until=until.isoformat(),
            executed_at=executed_at.isoformat(),
        )
    return message


def emergency_exit_attribution(
    *, new_batches: int, pending_batches: int, stale_batches: int
) -> str | None:
    """Which 歸屬語 an EMERGENCY_EXIT response carries (風控 N-166 對應).

    RESULT 支 without earlier lines -> :data:`EXIT_ATTRIBUTION`; RESULT 支 that
    also describes earlier lines -- covering ones (S2) **or** ones S10 discloses
    -> S5 (CEO #87 回審); ALREADY_PENDING 支 -> S4; EMPTY 支 -> ``None``, because
    no line exists for the sentence to be about.
    """
    if new_batches:
        if pending_batches or stale_batches:
            return EXIT_ATTRIBUTION_MIXED
        return EXIT_ATTRIBUTION
    if pending_batches:
        return EXIT_ATTRIBUTION_PRIOR
    return None


def directive_line(directive: Directive) -> str:
    """The one-line rendering of a directive: 動作／股數／規則／依據資料日.

    Provenance is part of the line, not an expandable detail: 依據資料日,
    預定執行日 and 參考價 always appear (CEO 裁決七 / 風控 R1, R17), and the
    reference price carries what it is *not* (:data:`REFERENCE_PRICE_NOTE`) so no
    reader can take it for a live intraday quote. With no reference price at all
    the line says so (:data:`REFERENCE_PRICE_UNAVAILABLE_NOTE`) rather than
    qualifying a price it does not have.
    """
    action = ACTION_LABELS[directive.action]
    shares = f"{_format_shares(directive.shares)} 股" if directive.shares else "—"
    batch = "" if directive.batch_no is None else f"第 {directive.batch_no} 批"
    head = f"{directive.symbol}{batch}"
    price_note = (
        REFERENCE_PRICE_UNAVAILABLE_NOTE
        if directive.reference_price is None
        else REFERENCE_PRICE_NOTE
    )
    return (
        f"{head}｜{action}｜{shares}｜規則 {directive.rule_id}"
        f"｜依據資料日 {directive.data_date.isoformat()}"
        f"｜預定執行日 {directive.execution_date.isoformat()}"
        f"｜參考價 {_format_price(directive.reference_price)}{price_note}"
    )


def limit_band_note(reference: Decimal, low: Decimal, high: Decimal, pct: Decimal) -> str:
    return LIMIT_BAND_NOTE.format(
        low=_format_price(low),
        high=_format_price(high),
        reference=_format_price(reference),
        pct=f"{pct:g}",
    )


def mode_reason_frozen(reason: str, until: date) -> str:
    return MODE_REASON_FROZEN.format(reason=reason, until=until.isoformat())


def mode_reason_emergency(*, frozen_day: int, freeze_days: int, until: date) -> str:
    """The EMERGENCY_EXIT mode line, counted for the day it is rendered on."""
    return MODE_REASON_EMERGENCY.format(
        frozen_day=frozen_day, freeze_days=freeze_days, until=until.isoformat()
    )


def mode_reason_emergency_uncounted(*, until: date) -> str:
    """S8: the EMERGENCY_EXIT mode line with no counter (風控 N-166 F-c only)."""
    return MODE_REASON_EMERGENCY_UNCOUNTED.format(until=until.isoformat())


def fast_market_note(*, vol: float | None, lookback: int, moves: int, move_pct: Decimal) -> str:
    """快市 statement appended to a refusal, with or without the volatility half."""
    if vol is None:
        return FAST_MARKET_NO_VOL_NOTE.format(
            lookback=lookback, moves=moves, move_pct=_threshold(move_pct)
        )
    return FAST_MARKET_REFUSAL_SUFFIX.format(
        vol=f"{vol:.1f}", lookback=lookback, moves=moves, move_pct=_threshold(move_pct)
    )


def fast_market_reason(*, vol: float | None, lookback: int, moves: int, move_pct: Decimal) -> str:
    """The measurement a 快市 verdict was reached on.

    With no volatility reading the full statement is used instead of the
    two-clause one, because the missing half has to be said rather than dashed
    out (覆審: vol 不可得時禁「—%」).
    """
    if vol is None:
        return FAST_MARKET_NO_VOL_NOTE.format(
            lookback=lookback, moves=moves, move_pct=_threshold(move_pct)
        )
    return FAST_MARKET_REASON.format(
        vol=f"{vol:.1f}", lookback=lookback, moves=moves, move_pct=_threshold(move_pct)
    )


# --- ADR-0051: the recently judged lines -------------------------------------------
# 風控 RC-2491 frozen appendix, copied by program from
# work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md; the R4 丁 sentence and
# the last standing note from work/reviews/2027-01-02-休市日核可後的說明與後續-RC2613起-風控.md
# (RC-2616, RC-2617). tests/test_playbook_recent_settlements_wording.py re-reads both.

#: Shown whenever the block could be read.
RECENT_SETTLEMENTS_PERIOD_NOTE = (
    "列出帳冊判定日（台北）{window_start} 起到 {window_end} 的紀錄；"
    "沒有可用判定日期的排在最後，不受期間限制。"
)

#: Shown in every state, in this order (RC-2493 序 5～10).
RECENT_SETTLEMENTS_STANDING_NOTES: tuple[str, ...] = (
    ("這裡不列未結算的單，也不是上方做法第 3 點說的「結算結果的區塊」；只看這裡，不能恢復加碼。"),
    ("帳冊只用預定執行日的開盤價判定，不知道你有沒有下單、券商有沒有成交，以券商回報為準。"),
    (
        "判定成交不代表帳冊股數一定有變動（該批當時可能已無持股，或處理中斷）"
        "；停損、停利、減碼的逐批賣單，這裡無法逐筆確認帳冊是否減少。同批再出現賣出指示時，"
        "先核對券商剩餘股數並對照自己的下單紀錄，不要賣超過。"
    ),
    (
        "只列買單與停損、停利、減碼的賣出，不含尚未判定的指令、期間以前的紀錄和全部出清的賣出"
        "。全部出清賣出的判定結果目前可能只短暫出現，甚至一開始就看不到；"
        "重新整理或切回頁面後不再顯示，請以券商紀錄為準。"
    ),
    "券商結果和這裡不一致，請告訴我們。",
    (
        "買進仍照頁面上方的暫停加碼做法；我們另外通知過你更嚴的限制時，"
        "以更嚴的為準，第一次買進也一樣。"
    ),
)

RECENT_SETTLEMENTS_EMPTY_NOTE = (
    "這段期間沒有帳冊判定過的買單或停損、停利、減碼賣單。這不代表你沒有下單，"
    "也可能是還沒判定、判定日在期間以前，或屬於全部出清的賣出；以券商回報為準。"
)
RECENT_SETTLEMENTS_ONLY_UNDATED_NOTE = "期間內沒有查到有判定日期的紀錄，下面這些也可能在期間內。"
RECENT_SETTLEMENTS_UNAVAILABLE_NOTE = (
    "這個區塊這次讀取失敗，這不表示沒有紀錄。請以券商回報為準；重新整理後仍失敗，請告訴我們。"
)
RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE = "目前規則集未確認，本頁不會執行結算。"
RECENT_SETTLEMENTS_UNDATED_NOTE = "這些列沒有可用的判定日期，不受期間限制。"
#: Once per block, when any row is ``buy_recorded``.
RECENT_SETTLEMENTS_RECORDED_BUY_NOTE = (
    "下面記為買進的買單，如果你沒有下單或沒有買到，帳冊仍可能記為持有，"
    "之後可能出現那一批的賣出指示。請對照自己的下單紀錄；沒有買到的那一批不要照著賣，"
    "即使你手上有同一檔的其他批。"
)

#: What each kind means for the reader, one sentence a kind, none shared.
RECENT_SETTLEMENT_KIND_NOTES: dict[RecentSettlementKind, str] = {
    "buy_recorded": ("讀取時帳冊已把這一批記為買進。如果沒有買到這一批，就不要照著賣。"),
    "buy_missed": (
        "預定執行日的開盤價不在限價帶內，帳冊沒有因這筆記入持股。之後可能再出現同一批的買進指"
        "示；已經下過單的那一批，不論券商有沒有成交，都不要再買。之後同一批的買單若被帳冊判定"
        "成交，帳冊可能記為持有，即使你沒有再買。券商若已依這筆買到，帳冊不會因此把那些股數納"
        "入停損停利與全部出清，請告訴我們。"
    ),
    "buy_no_batch_number": (
        "這筆沒有批次編號：讀取時帳冊沒有因這筆記入持股或扣現金，停損停利與全部出清不涵蓋這筆"
        "。它可能持續占用買進額度，使之後可買股數變少，或不開新買單。以券商回報為準，"
        "請告訴我們，查明前不加碼。"
    ),
    "buy_batch_not_found": (
        "讀取時帳冊查不到這一批：看不到因這筆記入的持股，也無法確認現金有沒有因這筆變動，"
        "停損停利與全部出清不涵蓋這筆。它可能持續占用買進額度，使之後可買股數變少，"
        "或不開新買單。以券商回報為準，請告訴我們，查明前不加碼。"
    ),
    "buy_not_opened": (
        "讀取時這一批沒有記為買進：帳冊沒有因這筆記入持股或扣現金，停損停利與全部出清不涵蓋這"
        "筆。它可能持續占用買進額度，使之後可買股數變少，或不開新買單。"
        "已經下過單的那一批，不論券商有沒有成交，都不要再買。以券商回報為準；"
        "重新整理後仍然如此，請告訴我們，查明前不加碼。"
    ),
    "buy_multiple_fills": (
        "這一批有不只一筆帳冊判定成交的買單：帳冊可能只記入一筆的股數，"
        "現金可能重複扣除，無法判斷是哪一種；另一筆不一定列在這裡。若有股數沒記入帳冊，"
        "停損停利與全部出清不涵蓋那些股數。以券商回報為準，請告訴我們，"
        "查明前不加碼。"
    ),
    "buy_missed_no_batch": (
        "讀取時這筆對應不到帳冊裡的批次。預定執行日的開盤價不在限價帶內，"
        "帳冊沒有因這筆記入持股。如果依這筆下過單，查明前這一檔先不要再買。"
        "券商若已依這筆買到，帳冊不會因此把那些股數納入停損停利與全部出清，"
        "請告訴我們。"
    ),
    "stop_sell_executed": (
        "帳冊可能已依這筆減少股數，之後不再評估減少部分的停損停利。跌停或無量時券商可能沒賣掉"
        "；如果沒有下單或沒有賣掉，請告訴我們，查明前請自己留意那些股數的價格。"
    ),
    "s2_moved": (
        "帳冊有這筆的減股紀錄，股數不一定等於指令股數；減少部分不再評估停損停利，"
        "該檔可能仍有持股。跌停或無量時券商可能沒賣掉；如果沒有下單或沒有賣掉，"
        "請告訴我們，查明前請自己留意那些股數的價格。"
    ),
    "s2_nothing_moved": (
        "帳冊對這筆記的是 0 股：股數和現金都沒有因這筆變動，通常是帳冊當時已無這檔持股。"
        "券商若還有持股，停損停利可能不涵蓋那些股數，請告訴我們。再出現賣出指示時，"
        "先核對券商剩餘股數並對照自己的下單紀錄，不要賣超過。"
    ),
    "s2_no_move_record": (
        "讀取時查不到這筆的帳冊動帳紀錄，不能確定帳冊股數有沒有減少。以券商回報為準；"
        "重新整理後仍然如此，請告訴我們。再出現賣出指示時，先核對券商剩餘股數並對照自己的下單"
        "紀錄，不要賣超過。"
    ),
    "profit_sell_executed": (
        "帳冊可能已依這筆減少股數，之後不再評估減少部分的停損停利。如果沒有下單或限價沒有成交"
        "，請告訴我們股票代號、第幾批和日期；查明前請自己留意那些股數的價格。"
    ),
    "profit_sell_missed": (
        "預定執行日的開盤價不在限價帶內，帳冊沒有因這筆減少股數。帳冊若仍記為持有，"
        "之後仍可能出現賣出指示；券商若已賣出，請告訴我們。下單前，先核對券商剩餘股數並對照自"
        "己的下單紀錄，不要賣超過。"
    ),
    "unclassified": (
        "這筆資料無法歸類，不要依這筆判斷帳冊有沒有變動；以券商回報為準，"
        "請告訴我們。已經下過單的那一批不要再買；賣出前，先核對券商剩餘股數並對照自己的下單紀"
        "錄，不要賣超過。"
    ),
}
RECENT_SETTLEMENT_NO_DATE_NOTE = "這筆沒有可用的判定日期，不能判斷是否在期間內，所以一律列出。"
RECENT_SETTLEMENT_NO_PRICE_NOTE = (
    "這筆沒有可用的開盤價紀錄，這裡看不到判定當時用的價格。以券商回報為準。"
)

#: The field line of one row; see :func:`recent_settlement_line`.
RECENT_SETTLEMENT_LINE = (
    "{symbol}｜{batch_label}｜{action_label}｜{rule_label}｜指令股數 {shares} 股｜"
    "預定執行日 {execution_date}｜{status_label}｜判定用的開盤價 {open_price}｜"
    "帳冊判定日期（台北）{settled_on}"
)
RECENT_SETTLEMENT_WHOLE_SYMBOL = "整檔"
RECENT_SETTLEMENT_BATCH = "第 {batch_no} 批"
RECENT_SETTLEMENT_NO_BATCH = "沒有批次編號"
RECENT_SETTLEMENT_RULE_LABELS = {
    "R1": "R1 排程日進場",
    "S1": "S1 單批停損",
    "S2": "S2 整檔停損",
    "P1": "P1 停利",
    "P2": "P2 停利（含移動停利）",
    "P3": "P3 過熱減碼",
}
RECENT_SETTLEMENT_UNKNOWN_RULE = "規則名稱無法辨識"
#: Stands in for a missing price or date; never a dash, never blank (B4).
RECENT_SETTLEMENT_NO_RECORD = "沒有可用的紀錄"
#: The words for an outcome wherever one is stated, so the recent list and the
#: settlement block cannot disagree (Decision 11, TB-15).
JUDGED_STATUS_LABELS: dict[Literal["executed", "missed"], str] = {
    "executed": "帳冊判定成交",
    "missed": "帳冊判定未成交（MISSED）",
}

#: The per-line outcome under the settlement block's ``line`` (Decision 11).
#: ``{status_label}`` is :data:`JUDGED_STATUS_LABELS`'s.
SETTLED_RESULT_EXECUTED = (
    "{status_label}｜判定用的開盤價 {open_price}｜上列股數是指令股數；"
    "不代表券商成交，也不代表帳冊股數一定有變動。"
)
SETTLED_RESULT_MISSED = "{status_label}｜判定用的開盤價 {open_price}｜上列股數是指令股數"
SETTLED_RESULT_EXIT_EXECUTED = (
    "全部出清的賣出：{status_label}｜判定用的開盤價 {open_price}｜上列股數是指令股數；"
    "不代表券商成交，也不代表帳冊股數一定有變動。這項結果可能只短暫出現，"
    "重新整理或切回頁面後不再顯示，請以券商紀錄為準。帳冊可能已依這筆減少股數；"
    "如果沒有賣掉，請告訴我們。"
)
#: RC-2616: an EMERGENCY sell has no limit band, so the engine never judges one missed.
#: Should it ever, the page says so; raising would take the stop-loss lines down too.
SETTLED_RESULT_EXIT_MISSED = (
    "全部出清的賣出：{status_label}｜判定用的開盤價 {open_price}｜上列股數是指令股數；"
    "不代表券商沒有成交。這個結果不在預期內，請告訴我們。再賣之前，"
    "先核對券商剩餘股數並對照自己的下單紀錄，不要賣超過。這項結果可能只短暫出現，"
    "重新整理或切回頁面後不再顯示，請以券商紀錄為準。"
)


def recent_settlement_line(
    *,
    symbol: str,
    batch_no: int | None,
    action: Literal["buy", "sell"],
    rule_id: str,
    shares: int,
    execution_date: date,
    status: Literal["executed", "missed"],
    open_price: Decimal | None,
    settled_on: date | None,
) -> str:
    """One row's field line; an absent price or date is said, never left blank."""
    if batch_no is not None:
        batch_label = RECENT_SETTLEMENT_BATCH.format(batch_no=batch_no)
    elif rule_id == "S2":
        batch_label = RECENT_SETTLEMENT_WHOLE_SYMBOL
    else:
        batch_label = RECENT_SETTLEMENT_NO_BATCH
    return RECENT_SETTLEMENT_LINE.format(
        symbol=symbol,
        batch_label=batch_label,
        action_label=ACTION_LABELS[action],
        rule_label=RECENT_SETTLEMENT_RULE_LABELS.get(rule_id, RECENT_SETTLEMENT_UNKNOWN_RULE),
        shares=_format_shares(shares),
        execution_date=execution_date.isoformat(),
        status_label=JUDGED_STATUS_LABELS[status],
        open_price=(
            RECENT_SETTLEMENT_NO_RECORD if open_price is None else _format_price(open_price)
        ),
        settled_on=RECENT_SETTLEMENT_NO_RECORD if settled_on is None else settled_on.isoformat(),
    )


def settled_result_text(
    *, status: Literal["executed", "missed"], is_exit_sell: bool, open_price: Decimal
) -> str:
    """What the book made of one settled line, on shares stated as ordered ones."""
    if is_exit_sell:
        template = (
            SETTLED_RESULT_EXIT_EXECUTED if status == "executed" else SETTLED_RESULT_EXIT_MISSED
        )
    else:
        template = SETTLED_RESULT_EXECUTED if status == "executed" else SETTLED_RESULT_MISSED
    return template.format(
        status_label=JUDGED_STATUS_LABELS[status], open_price=_format_price(open_price)
    )
