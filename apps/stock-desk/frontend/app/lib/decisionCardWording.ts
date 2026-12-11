/**
 * 決策卡（`work/stock-desk-一眼一句簡化-派工單.md` §5.4／視覺規範 B.7）新字面。
 *
 * 風控 2026-09-19 預審 APPROVE_WITH_CONDITIONS（派工單 required 條件，逐一對應）：
 *   - 條件 1／2：距離小字固定前綴「距最新收盤 」（含尾空白）取代 creative-lead
 *     草案「距現價」（風控 VETO，此三字不得出現於任何面向使用者的字面）；符號
 *     一律複用 `PriceLadder.tsx` 既有的 `fmtSigned`（四捨五入為 0 印 `0.0%`，
 *     不得 `-0.0%`），本檔不另寫一份格式化邏輯。
 *   - 條件 4：`DECISION_CARD_ARIA_LABEL`「決策摘要」是風控本次唯一核可的標題
 *     字面，只能用於 `<section aria-label>`，不得另外渲染為可見的 `<h2>` 之類
 *     標題（不設可見標題是 creative-lead 推薦案，見
 *     `work/stock-desk-決策卡-文案稿.md` 最終提案）。
 *   - 條件 9：卡片第四格股數標籤——盤點既有釘住常數（`KeyLevelsPanel.tsx`／
 *     `adviceWording.ts`）皆無對應的標籤可沿用，故為新字面，一併列入本批風控
 *     複審清單。
 *
 * 決策卡第二輪修正（風控複審 APPROVE_WITH_CONDITIONS R1）：`DECISION_CARD_QUANTITY_LABEL`
 * 原提案「股數」不予核可，改為「股數參考」（與「停損參考」「停利參考」同一命名
 * 慣例，避免裸詞「股數」讀起來像未附任何限定的絕對數字）。
 *
 * 字面（含標點與空白）不得再改動，任何變更視為漂移須重送風控。
 * `componentWordingScan.test.ts` 逐字釘住。
 */

import { fmtSigned } from "../position/[symbol]/PriceLadder";

/** 風控 required 條件 4：唯一核可的標題字面，只用於 `<section aria-label>`。 */
export const DECISION_CARD_ARIA_LABEL = "決策摘要";

/** 風控 required 條件 1：距離小字固定前綴（含尾空白）；「距現價」為 VETO 字面。 */
export const DECISION_CARD_DISTANCE_PREFIX = "距最新收盤 ";

/**
 * 風控 required 條件 9：股數格標籤新字面（既有常數清單中無對應項）。
 * 第二輪修正 R1：「股數」不予核可，定案為「股數參考」。
 */
export const DECISION_CARD_QUANTITY_LABEL = "股數參考";

/**
 * 風控 required 條件 2：`pct` 由呼叫端算出後，本函式只負責套上固定前綴
 * 「距最新收盤 」並呼叫既有 `fmtSigned` 決定符號與四捨五入——不得在此重新實作
 * 正負號或無條件捨去邏輯。
 *
 * Denominator: always the latest close, `pct` = (level - latest close) /
 * latest close x 100. Since R-6 (risk A-15 R-6, 2026-10-16) the stop and
 * take-profit references are anchored on the latest close in every holding
 * state, so the stop is never above and the target never below the latest
 * close; the "crossed" sentences risk approved on 2026-10-04 (reference level
 * as denominator) can no longer occur and were removed together with their
 * conditional disclosure line (risk B0 required item 4).
 */
export function buildDecisionCardDistance(pct: number): string {
  return `${DECISION_CARD_DISTANCE_PREFIX}${fmtSigned(pct)}`;
}

/**
 * R-6 / PV-29: cost P&L, listed beside (never inside) the stop and
 * take-profit references. LM-19, risk-approved verbatim
 * (`work/reviews/2026-10-16-新定位第一批字面逐字審-LM01至LM28-風控.md`
 * appendix): "相對成本損益 {±q}%". The label includes the trailing space; the
 * signed percentage comes from the existing `fmtSigned`. Display only: it must
 * never be used as a reason for a stop or a reduction.
 */
export const DECISION_CARD_COST_PNL_LABEL = "相對成本損益 ";

/** LM-19 with the signed percentage filled in. */
export function buildDecisionCardCostPnl(pct: number): string {
  return `${DECISION_CARD_COST_PNL_LABEL}${fmtSigned(pct)}`;
}

/**
 * LM-53 (risk second batch, R2-13 PLB-a, verbatim): the WHOLE string replaces
 * the whole row when the cost is not available, so no second "相對成本損益"
 * label may be added next to it. Never a reason for a stop or a reduction.
 */
export const DECISION_CARD_COST_PNL_UNAVAILABLE = "相對成本損益：未取得持倉成本，無法計算";

/**
 * The single cost P&L row shared by the decision card and the 關鍵價位參考
 * details: LM-19 with a usable percentage, otherwise LM-53 in place of the
 * whole row.
 */
export function buildCostPnlRow(pct: number | null): string {
  return pct !== null && Number.isFinite(pct) ? buildDecisionCardCostPnl(pct) : DECISION_CARD_COST_PNL_UNAVAILABLE;
}

/**
 * Prefixes for the decision card's "invalidation condition" line, approved
 * word-for-word by risk-compliance-officer (2026-10-03 review, item 3:
 * `work/reviews/2026-10-03-決策卡-信心與失效條件-風控審查.md`).
 * Full-width colon; prefix and body share one `<p>`, same size and grey.
 * The body is the backend `matched_rules[].invalidation` text, verbatim,
 * trailing "。" kept. `invalidation_conditions.length === 1` uses
 * `DECISION_CARD_INVALIDATION_PREFIX`, `>= 2` uses `..._ONE_OF`.
 * Pinned verbatim by `componentWordingScan.test.ts`; any change is wording
 * drift and must go back to risk review.
 */
export const DECISION_CARD_INVALIDATION_PREFIX = "失效條件：";
export const DECISION_CARD_INVALIDATION_PREFIX_ONE_OF = "失效條件之一：";

/** Prefix by the total count of the card's invalidation conditions. */
export function pickInvalidationPrefix(conditionCount: number): string {
  return conditionCount === 1
    ? DECISION_CARD_INVALIDATION_PREFIX
    : DECISION_CARD_INVALIDATION_PREFIX_ONE_OF;
}

/**
 * RC-801 (risk-final wording, `work/reviews/2026-11-26-RC772補起草逐字審RC800至RC809-風控.md`):
 * the two lines shown under the three number cells when the shared daily-bar
 * verdict (`evaluateDailyBarsUsability`) is "unusable".
 *
 * Line 1: 「最新收盤」與「停損參考」兩格不顯示數字：目前沒有可用的日線資料。
 * Line 2: 本卡依規則得出的結論與「股數參考」也用到同一批日線資料，可能同樣受到影響。
 *
 * The cell names come from the existing constants (never retyped): the two
 * `KeyLevelsPanel` labels are passed in by the caller (importing them here
 * would make this module and `KeyLevelsPanel` import each other), and the
 * quantity label is `DECISION_CARD_QUANTITY_LABEL` above. The clause after
 * the colon must stay identical to the prefix of `KEY_LEVELS_NO_DATA_STATEMENT`
 * (locked by a test). Any change is wording drift and must go back to risk review.
 */
export const DECISION_CARD_UNUSABLE_BARS_CAUSE = "目前沒有可用的日線資料";

export function buildDecisionCardUnusableBarsLine1(closeLabel: string, stopLabel: string): string {
  return `「${closeLabel}」與「${stopLabel}」兩格不顯示數字：${DECISION_CARD_UNUSABLE_BARS_CAUSE}。`;
}

export const DECISION_CARD_UNUSABLE_BARS_SECOND_LINE = `本卡依規則得出的結論與「${DECISION_CARD_QUANTITY_LABEL}」也用到同一批日線資料，可能同樣受到影響。`;

/**
 * ADR-delta F-1 W-5a (risk-final, RC-922): the quantity cell's value when the
 * shared daily-bar verdict is "unusable" (held and candidate alike); the cell
 * label stays `DECISION_CARD_QUANTITY_LABEL`. Composed from the approved cause
 * constant so the two can never drift.
 */
export const QUANTITY_UNUSABLE_BARS_CELL = `不顯示：${DECISION_CARD_UNUSABLE_BARS_CAUSE}`;

/**
 * ADR-delta F-1 W-11 (risk-final, RC-926): second line when the held headline
 * is replaced (non-defensive or direction unknown); the defensive branch keeps
 * `DECISION_CARD_UNUSABLE_BARS_SECOND_LINE`. Differs from it only in the tail.
 */
export const DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN = `本卡依規則得出的結論與「${DECISION_CARD_QUANTITY_LABEL}」也不顯示：它們用到同一批日線資料。`;

/* ==========================================================================
 * ADR-0045 F-3: wording shown when the shared daily-bar verdict is "gap". RC-1490 (W-5a, W-11) and
 * RC-763 (the two lines under the three number cells; line 2 is the risk-approved version A, RC-809).
 * Copied verbatim: any change is wording drift and must go back to risk review.
 * ========================================================================== */

/** W-5a (gap, RC-1490): the quantity cell's value; the cell label stays `DECISION_CARD_QUANTITY_LABEL`. */
export const QUANTITY_GAP_CELL = "不顯示：日線疑似跳空";

/**
 * W-11 (gap, RC-1490, RC-1496): second line for a held non-defensive (or direction-unknown) card and for a
 * candidate card. "上述變動" points back at line 1 (`buildDecisionCardGapLine1`), so both lines must come
 * from the same boolean.
 */
export const DECISION_CARD_GAP_SECOND_LINE_HIDDEN = `本卡依規則得出的結論與「${DECISION_CARD_QUANTITY_LABEL}」也不顯示：它們用到同一段日線，可能同樣受到上述變動影響。`;

/** RC-763 line 2, version A (held defensive): the same sentence the risk review fixed in RC-763 and RC-809. */
export const DECISION_CARD_GAP_SECOND_LINE = `本卡依規則得出的結論與「${DECISION_CARD_QUANTITY_LABEL}」也用到同一段日線，可能同樣受到上述變動影響。`;

/**
 * RC-763 line 1 (single and multiple suspected gaps). `closeLabel` and `stopLabel` are the cell names
 * (`KEY_LEVELS_LADDER_RUNG_CLOSE`, `KEY_LEVELS_STOP_CARD_TITLE`; passed in because importing them here would
 * make this module and `KeyLevelsPanel` import each other). `date`, `change` and `count` come from the ONE
 * suspect summary (`summarizeSuspectedGaps`), never computed per consumer (X-14).
 */
export function buildDecisionCardGapLine1(
  closeLabel: string,
  stopLabel: string,
  summary: { readonly count: number; readonly date: string; readonly change: string },
): string {
  const head = `「${closeLabel}」與「${stopLabel}」兩格不顯示數字：`;
  return summary.count === 1
    ? `${head}${summary.date} 的收盤價與前一根日線的收盤價相比變動 ${summary.change}，可能是公司行動，也可能是價格本身的大幅變動。`
    : `${head}日線中有 ${summary.count} 處相鄰兩根的收盤價變動幅度較大，最近一處是 ${summary.date}，變動 ${summary.change}，可能是公司行動，也可能是價格本身的大幅變動。`;
}
