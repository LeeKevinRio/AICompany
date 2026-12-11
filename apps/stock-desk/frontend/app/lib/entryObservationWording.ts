import type { ConditionId, ConditionStatus } from "./entryObservation";
import type { BasisItem } from "../position/[symbol]/KeyLevelsPanel";
import type { FooterItem } from "../components/PageFooterDisclosures";

/**
 * 六項觀察條件面板字面（CEO 需求 2026-09-06「進場點的觀察」；PRD
 * `work/stock-desk-進場觀察條件-PRD.md` §4b，風控預審 R-01～R-22）。creative-lead 起草
 * （路徑 B：標題不含「進場」），risk-compliance-officer 逐字審；字面（含標點）不得再改動，
 * 任何變更視為漂移須重送風控。`componentWordingScan.test.ts` 逐字釘住＋禁用詞掃描＋
 * 本案組合正則（條件成立／進場…成立／成立率／分數／還差／全部成立／進場點／買點／時機）。
 */

export const ENTRY_PANEL_TITLE = "六項觀察條件";

export const ENTRY_PANEL_TAGLINE = "這裡逐條列出六項條件的現況，明細列於下方。";

/** R-05: a sentence, never a fraction; the 無法判定 clause appears whenever unavailable > 0 (T11). */
export function buildConditionCount(met: number, unavailable: number): string {
  const head = `6 條中成立 ${met} 條`;
  return unavailable > 0 ? `${head}，其中 ${unavailable} 條無法判定。` : `${head}。`;
}

export const ENTRY_STATUS_LABELS: Record<ConditionStatus, string> = {
  met: "成立",
  unmet: "未成立",
  unavailable: "無法判定",
};

/** R-11: named by data item; the range row prints its real bar count (R-14) via `buildRangeConditionLabel`. */
export const ENTRY_CONDITION_LABELS: Record<Exclude<ConditionId, "range">, string> = {
  trend: "收盤與 MA60",
  pullback: "距 MA20",
  momentum: "RSI(14)",
  volume: "成交量 z",
  rules: "防禦型規則",
};

export function buildRangeConditionLabel(rangeBarCount: number | null): string {
  return rangeBarCount === null ? "位階" : `近 ${rangeBarCount} 根位階`;
}

/** Thresholds printed beside each name (R-11) — the numbers match `entryObservation.ts`. */
export const ENTRY_CONDITION_THRESHOLDS: Record<ConditionId, string> = {
  range: "≤ 70%",
  trend: "收盤 > MA60",
  pullback: "±3% 內",
  momentum: "30–70（不含端點）",
  volume: "−2～2（不含端點）",
  rules: "= 0（未持有時無法判定）",
};

/** The observed-value column for the rules row (命中數 moved out of the name). */
export function buildDefensiveHitsText(count: number): string {
  return `命中 ${count} 條`;
}

/* ---------- E-1～E-4：面板內常駐（不適用 2026-09-06 兩次下沉裁定） ---------- */

export const ENTRY_E1_QUALIFIER =
  "以上六條門檻皆為本面板自訂之固定值；成立數僅為符合門檻的條數，不代表機率、達成率或任何買賣判斷。";

// 風控 2026-10-26 定稿；失效條件 T2（連動 xref 1：「信心等級」已隨信心 chip 下架而移除）
export const ENTRY_E2_XREF = "本面板不是操作摘要結論的一部分；結論與免責事項見上方操作摘要。";

export const ENTRY_E3_DASH_NOTE = "「—」代表無法判定，不代表數值為零，也不代表未成立。";

const DATE_ONLY_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

/** Shown when a query carries no usable date; never a dash (E-3 reserves 「—」 for 無法判定). */
const DATA_AS_OF_UNKNOWN = "日期不明";

/**
 * One date cell of E-4. Only a bare `YYYY-MM-DD` is accepted: this year prints
 * `MM-DD`, any other year prints the full date, and null / empty / anything
 * else (ISO timestamps included) prints 「日期不明」. Validation lives here, not in the badge.
 */
export function formatDataAsOfDate(lastBarDate: string | null): string {
  if (lastBarDate === null || !DATE_ONLY_PATTERN.test(lastBarDate)) return DATA_AS_OF_UNKNOWN;
  const currentYear = String(new Date().getFullYear());
  return lastBarDate.slice(0, 4) === currentYear ? lastBarDate.slice(5) : lastBarDate;
}

/**
 * E-4 (PRD §4b; 風控 L-10b 核可字面，唯一版型): each query's own `data.last_bar_date`
 * (bars / signals / advice), always listed separately. There is deliberately no equality
 * or collapse branch: equal dates do not mean equal data (REQ-3's sync check is superseded).
 */
export function buildDataAsOfLine(bars: string | null, signals: string | null, advice: string | null): string {
  return `資料截至：日線 ${formatDataAsOfDate(bars)}｜指標 ${formatDataAsOfDate(signals)}｜規則評估 ${formatDataAsOfDate(advice)}`;
}

// Re-submitted wording after risk review (RC-700..RC-705); locked verbatim in componentWordingScan.test.ts.
// Keep this name and keep it after buildDataAsOfLine (a test slices up to this declaration).
export const ENTRY_NO_DATA_STATEMENT = "目前六條條件均無法判定。";

/**
 * ADR-0045 F-3 W-3 (RC-1490, RC-1493): replaces `ENTRY_NO_DATA_STATEMENT` when the shared daily-bar verdict is
 * "gap" and all six conditions are unavailable. The parenthesis uses the same words as the RC-803 rewrite and
 * RC-762 (RC-1457). Locked verbatim in `gapWordingConstants.test.ts`.
 */
export const ENTRY_NO_DATA_GAP_STATEMENT = "六條條件均無法判定：日線疑似跳空（相鄰兩根的收盤價變動幅度較大）。";

/* ---------- 價位階梯：MA20 ±3% 標籤（R-18：直接印門檻） ---------- */

export const LADDER_BAND_TAG = "MA20 ±3%";

/** 風控 REQ-2：指向標籤而非「此列」（多列同時命中時指涉明確）。 */
export const LADDER_BAND_NOTE = "有「MA20 ±3%」標籤的列，價位皆在該範圍內。";

/* ---------- 頁尾組（組名＝面板標題） ---------- */

export function buildEntryBasisRange(n: number | null): BasisItem {
  const nn = n === null ? "N" : String(n);
  return {
    formula: [`位階(近${nn}根)＝(收盤−近${nn}根最低價)/(近${nn}根最高價−近${nn}根最低價)×100%；門檻 ≤ 70%`],
    // RC-700..RC-705 (re-submitted wording after risk review) is the prefix up to the semicolon; the tail is the
    // RC-803 rewrite (RC-1490, RC-1491), which lands together with the G rule and the RC-860 rewrite (RC-1516).
    // Always shown (also when usable), so it must not carry any state word such as 疑似, 跳空 or 公司行動.
    qualifier:
      "沒有可用日線、未滿 60 根或區間最高最低價相同時，本條無法判定；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。",
  };
}

export const ENTRY_BASIS_TREND: BasisItem = {
  formula: ["MA60＝近60根收盤價簡單平均；門檻：收盤 > MA60"],
  qualifier: "收盤與 MA60 皆取自同一批日線資料，兩者不會分屬不同批次。",
};

export const ENTRY_BASIS_PULLBACK: BasisItem = {
  formula: ["距MA20＝|收盤/MA20−1|×100%；門檻 ≤ 3%"],
  qualifier: "MA20 無法取得或為零時，本條無法判定。",
};

export const ENTRY_BASIS_MOMENTUM: BasisItem = {
  formula: ["RSI(14)＝14 期相對強弱指標；門檻：30 < RSI(14) < 70（不含端點）"],
  qualifier: "RSI(14) 無法取得時，本條無法判定；30、70 兩端點本身不算成立。",
};

export const ENTRY_BASIS_VOLUME: BasisItem = {
  formula: ["成交量z＝(當日成交量−近 20 根成交量平均)/近 20 根成交量標準差（母體）；門檻：−2 < z < 2（不含端點）"],
  qualifier: "z 值無法取得時，本條無法判定；−2、2 兩端點本身不算成立。",
};

export const ENTRY_BASIS_RULES: BasisItem = {
  formula: ["防禦型規則命中數＝本次規則評估中，方向為防禦型之命中規則筆數；門檻 ＝ 0"],
  // RC-860 rewrite (RC-1494, RC-1510, risk-final): the old sentence is the prefix up to the semicolon; the tail is
  // the same words as the RC-803 rewrite (RC-1513 item 5). Always shown; it replaces the old sentence and must
  // never be hidden when the verdict is "gap" (that would drop the 「不因未命中而視為成立」 disclosure).
  qualifier:
    "未持有此標的，或持有狀態未定時，本條一律無法判定，不因未命中而視為成立；沒有可用日線時，本條也無法判定；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。",
};

/** R-14: the 位階≠估值 semantic restated for this panel (not verbatim `buildRangeNotValuationNote`). */
export function buildEntryRangeNotValuationNote(n: number | null): string {
  const nn = n === null ? "N" : String(n);
  return `位階數字僅反映價格在近 ${nn} 根區間中的相對位置，與便宜或昂貴的估值判斷無關。`;
}

export function buildEntryFooterItems(rangeBarCount: number | null): FooterItem[] {
  return [
    buildEntryBasisRange(rangeBarCount),
    ENTRY_BASIS_TREND,
    ENTRY_BASIS_PULLBACK,
    ENTRY_BASIS_MOMENTUM,
    ENTRY_BASIS_VOLUME,
    ENTRY_BASIS_RULES,
    buildEntryRangeNotValuationNote(rangeBarCount),
  ];
}
