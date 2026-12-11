"use client";

import { buildFooterGuidance } from "../../lib/footerDisclosureWording";
import { DETAILS_SUMMARY_KEY_LEVELS, buildKeyLevelsOneLiner } from "../../lib/oneLinerWording";
import type { FooterItem } from "../../components/PageFooterDisclosures";
import { buildCostPnlRow } from "../../lib/decisionCardWording";
import { classifyRangeZone, computeCostPnlPct, computeKeyLevels } from "../../lib/keyLevels";
import type { AnchorSource, KeyLevels, RangeZone } from "../../lib/keyLevels";
import { buildLadderViewModel } from "../../lib/keyLevelsVisuals";
import type { LadderGroup, LadderRung } from "../../lib/keyLevelsVisuals";
import type { EntryObservation } from "../../lib/entryObservation";
import type { Bar } from "../../lib/types";
import { summarizeSuspectedGaps } from "../../lib/dailyBarsUsability";
import type { DailyBarsUsability } from "../../lib/dailyBarsUsability";
import { KEY_LEVELS_LADDER_NOTE, PriceLadder } from "./PriceLadder";
import { RangeGauge } from "./RangeGauge";
import { PriceUnitBadge } from "./PriceUnitBadge";
import { StopQualifier } from "./StopQualifier";
import { TARGET_FORMULA_TAG, TARGET_LADDER_GROUP_TITLE } from "../../lib/riskRemediationWording";

/**
 * 關鍵價位參考 (CEO 需求 2026-09-01；風控 2026-09-01 VETO R1–R12/S2–S5 後
 * 第二版)。全部面向使用者字面由 creative-lead 成稿
 * (`work/stock-desk-關鍵價位-文案成稿.md`)，逐字落地為本檔 exported 常數，
 * 待 risk-compliance-officer 逐字覆核；字面（含標點）不得再改動，任何變更
 * 視為漂移須重送風控。`componentWordingScan.test.ts` 逐字釘住＋禁用詞掃描。
 *
 * 呈現規範：揭露句與計算依據依 CEO 裁定 2026-09-06（兩次）下沉至頁尾揭露區
 * （`PageFooterDisclosures`，L1：text-xs／neutral-400；L2 摺疊條款經 CEO 第三次裁定 2026-09-19
 * 推翻，頁尾整區收成 `<details>`，派工單 §5），本面板只留
 * 大字標籤與一句指引句；S1 採納：大字不帶紅綠語意色。CEO 第二次裁定
 * （2026-09-19 深夜，`work/stock-desk-一眼一句簡化-派工單.md` §4）：
 * `KEY_LEVELS_HEADER_UNADJUSTED_NOTICE`（R7 未還原權值句）與停損大字下的 R6
 * 兩句（`anchorBasisSentence`／ATR 條件句）改收進 `<details>`，字面不動。
 * 數值來源 `app/lib/keyLevels.ts`（display-layer derived；backend/quant
 * 正式化為追蹤中的 follow-up）。
 */

/* ---------- §0 標題與收盤列 ---------- */

export const KEY_LEVELS_PANEL_TITLE = "關鍵價位參考";

export function buildKeyLevelsCloseLine(x: string, d: string): string {
  return `收盤 ${x}（${d}）`;
}

/* ---------- §1 頭部揭露段（四句常駐，順序固定） ---------- */

// 風控 2026-10-26 定稿 K-1（照 creative-lead K-1 原字面）；失效條件 T3、T8。
// 子句「僅供研究與教育用途，非投資建議」已被「並非分析結果，也未經歷史驗證」取代；
// 「亦非任何買賣指示」保留（它否定的是指令，不是建議）。
export const KEY_LEVELS_PANEL_DISCLAIMER =
  "以下數字皆為本面板依固定算式計算之參考水位，並非分析結果，也未經歷史驗證，亦非任何買賣指示；" +
  "每個數字的計算方式，包括收盤資料的來源，皆在「計算依據」中逐項揭露。";

export const KEY_LEVELS_HEADER_STALENESS_SELF_NOTICE =
  "本面板不判斷、也不另行標示所使用的日線資料是否已經過舊。";

export const KEY_LEVELS_HEADER_UNADJUSTED_NOTICE =
  "以下所有計算皆以未還原權值之原始收盤價進行；跨除權息日之區間、均線與 ATR(14) 可能因此失真。";

/**
 * LM-116 (risk 7th batch, DN-c with the risk fix): replaces the earlier wording.
 * Footer item 3 of 「計算依據」, always shown for every `anchorSource`, including
 * "holding-unknown", and always together with LM-117 when that applies (never
 * replaced by it). Scope is `KeyLevelsPanel` only: the opening 「面板中」 must not be
 * cited to explain a 「—」 on the decision card or any other block. The 「—」 is
 * U+2014 and is pinned by `toBe` in componentWordingScan.test.ts.
 */
export const KEY_LEVELS_HEADER_DASH_NOTICE =
  "面板中以「—」呈現的欄位，並非數值為零或計算結果為零，而是該項目沒有可顯示的數字。原因可能是：可用日線根數未達最低計算門檻、持倉狀態未能確定、計算所需的資料不可用。";

/**
 * LM-117 (risk 7th batch, HU-a): rendered only when `anchorSource === "holding-unknown"`
 * (positions query not in success: loading, or failed); never for `cost`,
 * `close-unknown` or `close-not-held` (for `close-unknown` the holding is already
 * confirmed, so this sentence would be false). Placed once in the main view right
 * below the two big numbers, outside `<details>`, at `text-sm` and not visually
 * weakened. It must not be moved to the decision card or elsewhere without a new
 * single-item risk confirmation.
 */
export const KEY_LEVELS_HOLDING_UNKNOWN_DASH_NOTICE =
  "持倉狀態未能確定，因此依賴持倉狀態的欄位以「—」呈現，並非數值為零或計算結果為零。";

/* ---------- §2 位階卡 ---------- */

export function buildRangeCardTitle(n: number): string {
  return `近 ${n} 根日線位階`;
}

export const KEY_LEVELS_ZONE_LABEL_LOW = "區間下緣";
export const KEY_LEVELS_ZONE_LABEL_MID = "區間中段";
export const KEY_LEVELS_ZONE_LABEL_HIGH = "區間上緣";

const ZONE_LABEL: Record<RangeZone, string> = {
  low: KEY_LEVELS_ZONE_LABEL_LOW,
  mid: KEY_LEVELS_ZONE_LABEL_MID,
  high: KEY_LEVELS_ZONE_LABEL_HIGH,
};

export function buildRangeLabel(n: number): string {
  return `近 ${n} 根區間`;
}

export const KEY_LEVELS_MA60_DEVIATION_LABEL = "對 MA60 乖離";

export function buildRangeNotValuationNote(n: number): string {
  return `位階描述價格相對自身近 ${n} 根區間的位置，不等於便宜或昂貴的估值判斷。`;
}

export function buildRangeInsufficientReason(n: number): string {
  return `日線根數不足，本次無法計算區間位階（僅有 ${n} 根，至少需要 60 根）。`;
}

export function buildRangeFlatReason(n: number): string {
  return `本次採樣的 ${n} 根日線中，最高價與最低價相同，位階公式的分母為零，無法定義位階。`;
}

/* ---------- §3 拉回觀察卡 ---------- */

export const KEY_LEVELS_PULLBACK_CARD_TITLE = "拉回觀察參考";

export const KEY_LEVELS_PULLBACK_EXPLAIN_NOTE =
  "本面板固定以 MA20、MA60、近 60 日低點作為拉回觀察區；是否跌破為觀察條件，不是進出指令；" +
  "並非本系統對任何族群實際行為的統計，本系統未持有此類統計資料。";

export const KEY_LEVELS_PULLBACK_ROW_MA20 = "MA20";
export const KEY_LEVELS_PULLBACK_ROW_MA60 = "MA60";
export const KEY_LEVELS_PULLBACK_ROW_RECENT_LOW60 = "近 60 日低點";

/* ---------- §4 停損參考卡 ---------- */

export const KEY_LEVELS_STOP_CARD_TITLE = "停損參考";

/**
 * LM-16 (R-6, risk-approved verbatim): the basis sentence shared by the held
 * branch with a known cost AND the held/unknown branch without one. The cost
 * P&L is listed on the line directly below it ("另列於下"), at every width.
 */
export function buildStopBasisHeld(x: string, d: string): string {
  return `停損參考與停利參考以最新收盤 ${x}（${d}）為基準計算；相對成本的損益另列於下。`;
}

export function buildStopBasisConfirmedNotHeld(x: string): string {
  return `未持有此標的，以最新收盤 ${x} 試算；此數字不是任何進場暗示。`;
}

/**
 * ADR-0025 supplement 1 (RC-1344, risk-approved verbatim): the not-held sentence for a not-held
 * symbol whose advice card is insufficient data (`no_action` on the decision card, the whole stop block
 * on this panel). No 「試算」: no number is derived from the close on that screen. Use it ONLY when `x` is
 * an actual number; when `x` would print 「—」 the caller must fall back to `buildStopBasisConfirmedNotHeld`.
 * The outer not-held gate (badge and sentence share it, Q1) is never changed by the choice of string.
 */
export function buildStopBasisConfirmedNotHeldInsufficient(x: string): string {
  return `未持有此標的；最新收盤為 ${x}，此數字不是任何進場暗示。`;
}

/**
 * ADR-0025 supplement 1 (RC-1345, risk-approved verbatim): shown in the main view in place of the
 * stop big number when the symbol is not held and the advice is insufficient data (card or no-price).
 * Real text node, text-sm, no lighter than neutral-300; exact complement of the stop figure.
 */
export const KEY_LEVELS_STOP_ABSENT_INSUFFICIENT = "因資料不足，不提供停損參考。";

export const KEY_LEVELS_STOP_CONDITION_ATR_AVAILABLE =
  "大字為 2×ATR(14) 與 −8% 兩者中較緊（虧損較小）者。";

export const KEY_LEVELS_STOP_CONDITION_ATR_UNAVAILABLE =
  "ATR(14) 資料不足，大字僅為 −8% 固定停損。";

export const KEY_LEVELS_STOP_ROW_ATR = "2×ATR(14)";
export const KEY_LEVELS_STOP_ROW_FIXED_PCT = "−8% 固定停損";

/* ---------- §5 停利參考卡 ---------- */

export const KEY_LEVELS_TARGET_CARD_TITLE = "停利參考";

export const KEY_LEVELS_TARGET_ANCHOR_CROSS_REF =
  "本卡數字所用之基準價，與「停損參考」卡片相同。";

export const KEY_LEVELS_TARGET_STANDING_NOTICE =
  "以下數字皆由固定算式自基準價推得，僅為算式計算結果，不代表價格未來會到達此水位；" +
  "「2R」所稱賺賠比 2:1，僅描述算式中兩個差值之間的比例關係，不代表任何達成機率。";

/**
 * ADR-0025 supplement 1 (RC-1340, risk-approved verbatim): the footer standing notice on a not-held
 * page, where the 2R and +20% rows are not shown. Replaces `KEY_LEVELS_TARGET_STANDING_NOTICE` there.
 */
export const KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD =
  "以下數字僅為固定算式的計算結果，不代表價格未來會到達此水位。";

export const KEY_LEVELS_TARGET_ROW_2R = "2R（賺賠比 2:1）";
export const KEY_LEVELS_TARGET_ROW_FIXED_PCT = "+20% 固定停利";
export const KEY_LEVELS_TARGET_ROW_TRAILING_LABEL = "移動停利觀察";

export const KEY_LEVELS_TARGET_ROW_TRAILING_NOTE =
  "（與「拉回觀察」卡片的 MA20 為同一數字；系統並未另行計算移動停利水位，僅以跌破 MA20 作為觀察條件）";

/* ---------- §5b 價位階梯的基準價／收盤列標籤（圖形化 item 2） ---------- */

/** LM-17 (R-6, risk-approved verbatim): the anchor label of the held branch (cost known or not). */
export const KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE_HELD = "基準價（最新收盤）";
export const KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE = "基準價（最新收盤，試算）";
export const KEY_LEVELS_LADDER_RUNG_CLOSE = "最新收盤";

/* ---------- §6 計算依據（常駐清單，不摺疊——風控 R7；P2 算式行改寫） ---------- */

/**
 * 個股頁減負批次 3（風控替代路徑 P2；`work/stock-desk-個股頁減負-P2算式行起草.md`）：
 * 每條計算依據拆為「算式行」（半形符號、等寬字型）＋「限定語句」（原限定／否定式
 * 子句一字不動）。落地條件（風控）：算式行與限定語必須在同一個 <li>、同字級同顏色
 * （text-sm text-neutral-400），font-mono 只套在算式行且不得伴隨任何字級／顏色／
 * 字重／opacity 差異；不得摺疊或 line-clamp。
 */
export interface BasisItem {
  /** 算式行（可多行），等寬呈現。 */
  readonly formula: readonly string[];
  /** 限定語句（一字不動保留）；無限定語時為 null。 */
  readonly qualifier: string | null;
}

export const KEY_LEVELS_BASIS_SECTION_TITLE = "計算依據（逐項揭露）";

export function buildBasisClose(x: string, d: string): BasisItem {
  return {
    formula: [`收盤（本面板所有計算所稱之）=系統行情資料鏈中該標的最近一根日線收盤價，與頂部「收盤 ${x}（${d}）」同一數字。`],
    qualifier: null,
  };
}

export function buildBasisRange(n: number): BasisItem {
  return {
    formula: [`位階(近${n}根)=(收盤-近${n}根K線最低價)/(近${n}根K線最高價-近${n}根K線最低價)×100%`],
    qualifier: `${n} 最多取 252 根，不足 252 根時以實際根數計算，未滿 60 根時不計算位階。`,
  };
}

export const KEY_LEVELS_BASIS_ZONE: BasisItem = {
  formula: ["分類：位階≤30%→標示「區間下緣」；≥70%→標示「區間上緣」；其餘→標示「區間中段」；"],
  qualifier: "30%／70% 這兩個門檻為本面板自訂之分類標準，並無實證依據，亦非任何機構或研究之結論。",
};

export const KEY_LEVELS_BASIS_MA: BasisItem = {
  formula: ["MA20＝近20根收盤價簡單平均；MA60＝近60根收盤價簡單平均；MA60乖離%=(收盤/MA60-1)×100%"],
  qualifier: null,
};

export const KEY_LEVELS_BASIS_RECENT_LOW60: BasisItem = {
  formula: ["近60日低點=近60根日線最低價最小值"],
  qualifier: null,
};

export const KEY_LEVELS_BASIS_ATR: BasisItem = {
  formula: ["ATR(14)=近14根日線真實波幅(TR)簡單平均"],
  qualifier: "未滿 15 根日線時無法計算，本面板不以其他方式估算或填補。",
};

export const KEY_LEVELS_BASIS_STOP: BasisItem = {
  formula: [
    "停損參考：",
    "ATR(14)可得→大字=「基準價-2×ATR(14)」與「基準價×0.92」中較緊(虧損較小)者",
    "ATR(14)不可得→大字=基準價×0.92",
  ],
  qualifier:
    "本面板固定採 −8% 作為固定停損比例，僅為本面板自訂之算式參數，並非本系統對任何族群實際行為的統計，本系統未持有此類統計資料。",
};

export const KEY_LEVELS_BASIS_TARGET: BasisItem = {
  formula: ["停利參考：", "2R=基準價+2×(基準價-上方停損參考大字)", "固定停利=基準價×1.2（本面板固定採 +20%）"],
  qualifier:
    "此為算式定義下賺賠比 2:1 的計算結果，不代表任何達成機率；" +
    "同樣僅為本面板自訂之算式參數，並非本系統對任何族群實際行為的統計，本系統未持有此類統計資料；" +
    "「移動停利觀察」顯示的是 MA20 的同一數字，系統並未另行計算移動停利水位，僅以跌破 MA20 作為觀察條件。",
};

/**
 * ADR-0025 supplement 1 (RC-1341, risk-approved verbatim): the not-held variant of
 * `KEY_LEVELS_BASIS_TARGET` (no 2R, no fixed +20%). Formula line and qualifier stay in one <li>.
 */
export const KEY_LEVELS_BASIS_TARGET_NOT_HELD: BasisItem = {
  formula: ["停利參考：", "移動停利觀察=MA20"],
  qualifier:
    "「移動停利觀察」顯示的是 MA20 的同一數字，系統並未另行計算移動停利水位，僅以跌破 MA20 作為觀察條件。",
};

/**
 * 決策卡（`work/stock-desk-一眼一句簡化-派工單.md` §5.4／視覺規範 B.7）required
 * 條件 3（風控 2026-09-19 預審 APPROVE_WITH_CONDITIONS）：決策卡的停損／停利
 * 距離小字是新推導數字，需在本組（關鍵價位參考）補一條算式行——分母為最新
 * 收盤；風控 2026-10-04 核可補兩行越過時的算式（分母改為該參考本身），
 * qualifier 改為逐字揭露分母依條件而定、不是持倉平均成本、距離亦非持倉損益。
 * 順序：緊接 `KEY_LEVELS_BASIS_TARGET` 之後、
 * `KEY_LEVELS_BASIS_ANCHOR` 之前（`buildKeyLevelsFooterItems` 同步）。
 */
export const KEY_LEVELS_BASIS_CLOSE_DISTANCE: BasisItem = {
  formula: [
    "距最新收盤：",
    "停損距離=(停損參考-最新收盤)/最新收盤×100%",
    "停利距離=(停利參考-最新收盤)/最新收盤×100%",
    "最新收盤高於停利參考、或低於停損參考時，該項距離改為：",
    "距離=(最新收盤-該參考)/該參考×100%",
  ],
  qualifier:
    "停損參考與停利參考皆由基準價推得；此處距離之分母依上列條件為最新收盤或該參考本身，" +
    "不是持倉平均成本，距離亦非持倉損益；" +
    "距離為算式結果，不代表價格會依此幅度到達任一價位。",
};

/**
 * ADR-0025 supplement 1 (RC-1343, risk-approved verbatim): the not-held (not insufficient-data)
 * variant of `KEY_LEVELS_BASIS_CLOSE_DISTANCE`, without the take-profit distance. The decision card on
 * a not-held page therefore must not print any take-profit distance small text. Not shown at all
 * when the not-held page is also insufficient data (RC-1315 (5)).
 */
export const KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD: BasisItem = {
  formula: [
    "距最新收盤：",
    "停損距離=(停損參考-最新收盤)/最新收盤×100%",
    "最新收盤低於停損參考時，距離改為：",
    "距離=(最新收盤-停損參考)/停損參考×100%",
  ],
  qualifier:
    "停損參考由基準價推得；此處距離之分母依上列條件為最新收盤或停損參考本身，" +
    "不是持倉平均成本，距離亦非持倉損益；" +
    "距離為算式結果，不代表價格會依此幅度到達任一價位。",
};

/**
 * LM-18 (R-6, risk-approved verbatim): replaces the two held-branch formula
 * lines. The not-held line below it is untouched (it stays until B2).
 */
export const KEY_LEVELS_BASIS_ANCHOR_FORMULA = "基準價=最新收盤（持有與未持有相同；未持有時為試算）";

export const KEY_LEVELS_BASIS_ANCHOR: BasisItem = {
  formula: [
    "基準價：",
    KEY_LEVELS_BASIS_ANCHOR_FORMULA,
    "未持有→基準價=最新收盤(試算)；此數字不是任何進場暗示。",
  ],
  qualifier: null,
};

export const KEY_LEVELS_BASIS_PULLBACK: BasisItem = {
  formula: ["拉回觀察區=固定觀察價位{MA20,MA60,近60日低點}；是否跌破為觀察條件，不是進出指令；"],
  qualifier: "其餘限制說明見上方『拉回觀察參考』卡片，本處不重複列出。",
};

export const KEY_LEVELS_BASIS_UNADJUSTED_XREF =
  "以上計算皆以未還原權值之原始收盤價進行，跨除權息日可能失真；完整說明見面板頂部揭露。";

/* ---------- §7 無資料狀態句 ---------- */

export const KEY_LEVELS_NO_DATA_STATEMENT =
  "目前沒有可用的日線資料，本面板無法計算任何關鍵價位。";

/* ---------- ADR-0045 F-3: suspected-gap wording (RC-762, RC-804) ---------- */

/**
 * RC-762 false-negative sentence (risk-final, ADR-0045 5.5 confirmed consistent by quant). It exists as ONE
 * constant: the W-2 block shows it under the gap statement, and W-22 is assembled from it (RC-804).
 * Verbatim; any change is wording drift and must go back to risk review.
 */
export const KEY_LEVELS_FALSE_NEGATIVE_STATEMENT =
  "這項偵測只比較相鄰兩根日線的收盤價：比例小的減資、配股可能偵測不到；兩根日線之間隔了好幾個交易日時，隔得越久，連分割這類比例大的事件也可能偵測不到。";

/**
 * W-2 (RC-762, risk-final): why the panel computes no levels while the verdict is "gap". One suspected pair
 * uses the single version; two or more use the multiple version (`count` is the length of the ONE suspect
 * list; `date` and `change` belong to its latest entry, `change` is `fmtPct`'s output; X-14).
 */
export function buildKeyLevelsGapStatement(summary: {
  readonly count: number;
  readonly date: string;
  readonly change: string;
}): string {
  return summary.count === 1
    ? `${summary.date} 的收盤價與前一根日線的收盤價相比變動 ${summary.change}，幅度較大，可能是公司行動（如除權息、分割、減資）造成，也可能是價格本身的大幅變動；本面板無法分辨，因此不計算關鍵價位。`
    : `日線中有 ${summary.count} 處相鄰兩根的收盤價變動幅度較大，最近一處是 ${summary.date}，與前一根日線的收盤價相比變動 ${summary.change}；這些變動可能是公司行動（如除權息、分割、減資）造成，也可能是價格本身的大幅變動，本面板無法分辨，因此不計算關鍵價位。`;
}

/**
 * W-22 (RC-804, risk-final; ADR-0045 5.1 and 5.7 (a)): the standing disclosure inside the details element of a
 * Taiwan-stock panel that has computed levels. Assembled as prefix + `KEY_LEVELS_FALSE_NEGATIVE_STATEMENT` +
 * suffix so the false-negative sentence has exactly one source. Verbatim; shown only by F-3 and never before.
 */
export const KEY_LEVELS_USABLE_DETECTION_NOTICE =
  "本面板所用的日線中，有相鄰兩根的收盤價變動幅度較大時，不計算關鍵價位；但" +
  KEY_LEVELS_FALSE_NEGATIVE_STATEMENT +
  "偵測不到時，這些事件造成的失真會留在本面板的數字裡。";

/* ---------- §8 頁尾樣本句 ---------- */

// 風控 2026-10-26 定稿 K-2；失效條件 T8。第二句「本面板僅供研究與教育用途，不構成投資建議。」已刪除。
export function buildFooterSample(n: number, d: string): string {
  return `計算樣本：${n} 根日線，最後一根 ${d}。`;
}

/* ---------- 呈現 ---------- */

function fmt(n: number | null): string {
  if (n === null || !Number.isFinite(n)) return "—";
  return n.toLocaleString("zh-TW", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function fmtPct(n: number | null): string {
  if (n === null || !Number.isFinite(n)) return "—";
  return `${n >= 0 ? "+" : ""}${n.toFixed(1)}%`;
}

function LevelRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-2">
      <span className="text-sm text-neutral-400">{label}</span>
      <span className="font-mono text-sm text-neutral-100">{value}</span>
    </div>
  );
}

/** Single place deciding whether a range zone (and its 位階≠估值 sentence) exists — shared by render and footer builder. */
function rangeZoneOf(levels: KeyLevels): RangeZone | null {
  return levels.rangePositionPct !== null ? classifyRangeZone(levels.rangePositionPct) : null;
}

/**
 * 一眼一句 §2.4 `KEYLEVELS_ONE_LINER`'s `{zone}` slot: the suffix half of the
 * already risk-approved `ZONE_LABEL` ("區間下緣"/"區間中段"/"區間上緣") with
 * the leading "區間" stripped, since the sentence template itself already
 * supplies "近 {n} 根區間" — reusing the approved label's own substring
 * rather than drafting a new word, so "近 252 根區間" + "下緣" reads as one
 * phrase instead of repeating "區間" twice.
 */
function zoneSuffix(zone: RangeZone): string {
  return ZONE_LABEL[zone].replace("區間", "");
}

function anchorBasisSentence(
  source: Exclude<AnchorSource, "holding-unknown">,
  levels: KeyLevels,
  stopHidden: boolean,
): string {
  const x = fmt(levels.anchorPrice);
  if (source === "close-not-held") {
    // RC-1344: the insufficient-data variant only when X is an actual number; otherwise the current sentence.
    return stopHidden && Number.isFinite(levels.anchorPrice)
      ? buildStopBasisConfirmedNotHeldInsufficient(x)
      : buildStopBasisConfirmedNotHeld(x);
  }
  // R-6: cost known ("cost") and cost not obtained ("close-unknown") share LM-16.
  return buildStopBasisHeld(x, levels.closeDate);
}

/**
 * The cost P&L row listed directly under the basis sentence (LM-19, or LM-53
 * in place of the whole row when no cost is available). Null for a CONFIRMED
 * not-held symbol: there is no cost to compare with, and the not-held basis
 * sentence does not promise a P&L "below". Display only (PV-29): this value
 * feeds no stop/take-profit number.
 */
function costPnlRow(
  source: Exclude<AnchorSource, "holding-unknown">,
  levels: KeyLevels,
  avgCost: number | null,
): string | null {
  if (source === "close-not-held") return null;
  return buildCostPnlRow(source === "cost" ? computeCostPnlPct(levels.close, avgCost) : null);
}

/** Ladder rung → the panel's existing pinned row label (no new wording per rung). */
function ladderRungLabel(rung: LadderRung, anchorSource: Exclude<AnchorSource, "holding-unknown">): string {
  switch (rung.id) {
    case "target-fixed":
      return KEY_LEVELS_TARGET_ROW_FIXED_PCT;
    case "target-2r":
      return KEY_LEVELS_TARGET_ROW_2R;
    case "anchor":
      // LM-17 for both held branches (cost known / not obtained); the trial label only for a confirmed not-held symbol.
      return anchorSource === "close-not-held" ? KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE : KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE_HELD;
    case "ma20":
      return KEY_LEVELS_PULLBACK_ROW_MA20;
    case "ma60":
      return KEY_LEVELS_PULLBACK_ROW_MA60;
    case "recent-low60":
      return KEY_LEVELS_PULLBACK_ROW_RECENT_LOW60;
    case "stop-atr":
      return KEY_LEVELS_STOP_ROW_ATR;
    case "stop-fixed":
      return KEY_LEVELS_STOP_ROW_FIXED_PCT;
    default: {
      // Exhaustiveness guard (qa-reviewer): a new rung id must get a label here.
      const unreachable: never = rung.id;
      return unreachable;
    }
  }
}

/** Ladder group → the card title it belongs to (null for the anchor/close rows). */
function ladderGroupLabel(group: LadderGroup): string | null {
  switch (group) {
    case "target":
      // Risk remediation 4-T (風控 2026-10-26 定稿；失效條件 T4): the group title carries the formula tag.
      return TARGET_LADDER_GROUP_TITLE;
    case "pullback":
      return KEY_LEVELS_PULLBACK_CARD_TITLE;
    case "stop":
      return KEY_LEVELS_STOP_CARD_TITLE;
    default:
      return null;
  }
}

export function KeyLevelsPanel({
  bars,
  avgCost,
  anchorSource,
  observationBand = null,
  market,
  adviceInsufficient = false,
  verdict,
  gapRuleApplicable,
}: {
  bars: Bar[];
  /** ADR-0045 5.3: the page's ONE shared verdict for these bars (required, never re-derived here). */
  verdict: DailyBarsUsability;
  /**
   * ADR-0045 T-4 (X-6): `isGapRuleApplicable(market)`, evaluated once by the page and handed in. Required, and
   * deliberately NOT derived from the optional `market` prop below (that one only drives the F-7 unit chip):
   * W-22 shows exactly when this is true, the verdict is "usable" and levels were computed.
   */
  gapRuleApplicable: boolean;
  avgCost: number | null;
  anchorSource: AnchorSource;
  /**
   * ADR-0025 supplement 1 (S-1(b)(c), S-3): true only when the advice query is in success AND the response is an
   * insufficient-data card (`isInsufficientDataCard`) or the no-price outcome (`isNoPriceResponse`). Computed once in
   * `page.tsx` from those two single sources; never derived from `held`, cost or quantity. Default false = judge nothing.
   */
  adviceInsufficient?: boolean;
  /** 六項觀察條件 R-18: MA20 ±3% band handed to the ladder; null marks nothing. */
  observationBand?: EntryObservation["observationBand"];
  /** Page market for the F-7 price-unit chip; absent or unknown = no chip. */
  market?: string;
}) {
  const levels = computeKeyLevels(bars, verdict);
  // ADR-0045 5.3 / K-12: ONE exhaustive switch on the shared verdict; an unknown status counts like "unusable".
  let verdictIsUsable = false;
  let gapSummary: ReturnType<typeof summarizeSuspectedGaps> | null = null;
  switch (verdict.status) {
    case "usable":
      verdictIsUsable = true;
      break;
    case "gap":
      gapSummary = summarizeSuspectedGaps(verdict.suspects);
      break;
    case "unusable":
    case "empty":
      break;
    default: {
      const unknownStatus: never = verdict;
      void unknownStatus;
    }
  }

  if (levels === null && gapSummary !== null) {
    // X-8 (ADR-0045 supplement 5): the null branch of this panel. "gap" says W-2 (single or multiple version,
    // from the ONE suspect list) with the false-negative sentence below it, both in the main view; it never
    // says `KEY_LEVELS_NO_DATA_STATEMENT`. The false-negative sentence appears once per page, here.
    return (
      <section className="mt-6 rounded-lg border border-neutral-800 p-4">
        <h2 className="text-lg font-semibold text-neutral-100">{KEY_LEVELS_PANEL_TITLE}</h2>
        <p className="mt-2 text-sm text-neutral-400">
          {buildKeyLevelsGapStatement({
            count: gapSummary.count,
            date: gapSummary.date,
            change: fmtPct(gapSummary.changePct),
          })}
        </p>
        <p className="mt-2 text-xs text-neutral-400">{KEY_LEVELS_FALSE_NEGATIVE_STATEMENT}</p>
      </section>
    );
  }

  if (levels === null) {
    return (
      <section className="mt-6 rounded-lg border border-neutral-800 p-4">
        <h2 className="text-lg font-semibold text-neutral-100">{KEY_LEVELS_PANEL_TITLE}</h2>
        <p className="mt-2 text-sm text-neutral-400">{KEY_LEVELS_NO_DATA_STATEMENT}</p>
      </section>
    );
  }

  const zone = rangeZoneOf(levels);
  // 風控 B0 required 1: while the holding status itself is undetermined (positions
  // query not in success: loading, or failed -- including a refetch failure that keeps older data;
  // a refetch merely in progress keeps using the last successful data) the held-only wording (LM-16 / LM-17 / LM-53) is never rendered.
  // Like the decision card, the anchor-derived numbers fail closed to "—" and the
  // anchored ladder is not drawn. No new wording is introduced.
  // The held / not-held helpers only accept the narrowed union, so they cannot
  // see "holding-unknown" at all.
  const holdingKnown = anchorSource !== "holding-unknown";
  // ADR-0025 supplement 1: display gates only. Not held -> the two upward levels (+20%, 2R) are not shown;
  // not held AND insufficient advice -> the stop numbers are not shown either. Read from `anchorSource` and
  // `adviceInsufficient` only. The excluded rungs are dropped before the ladder's distance scale is computed.
  const notHeld = anchorSource === "close-not-held";
  const stopHidden = notHeld && adviceInsufficient;
  const excludedRungIds: Array<LadderRung["id"]> = [
    ...(notHeld ? (["target-fixed", "target-2r"] as const) : []),
    ...(stopHidden ? (["stop-atr", "stop-fixed"] as const) : []),
  ];
  const ladder = anchorSource !== "holding-unknown" ? buildLadderViewModel(levels, anchorSource, excludedRungIds) : null;
  const pnlRow = anchorSource !== "holding-unknown" ? costPnlRow(anchorSource, levels, avgCost) : null;

  // 一眼一句 §2.4 `KEYLEVELS_ONE_LINER`／R7 fallback: the same three-way branch
  // the old position card used to decide its own headline (zone vs. the two
  // insufficient/flat reasons), now driving the panel's single 一句結論.
  const oneLiner =
    zone !== null && levels.rangePositionPct !== null
      ? buildKeyLevelsOneLiner(fmt(levels.close), levels.rangeBarCount, zoneSuffix(zone))
      : levels.rangeUnavailableCause === "flat-range"
        ? buildRangeFlatReason(levels.rangeBarCount)
        : buildRangeInsufficientReason(levels.barCount);

  return (
    <section className="mt-6 rounded-lg border border-neutral-800 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        {/* F-7 (P1): chip next to the h2 (never inside it). This branch is the `levels !== null` branch, the same gate as every price below. */}
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <h2 className="text-lg font-semibold text-neutral-100">{KEY_LEVELS_PANEL_TITLE}</h2>
          <PriceUnitBadge market={market} bars={bars} />
        </div>
        <span className="ml-auto text-sm text-neutral-400">{buildKeyLevelsCloseLine(fmt(levels.close), levels.closeDate)}</span>
      </div>

      {/* 一眼一句 §2.4: 一句結論，取代舊版位階卡大字（該卡連同 RangeGauge 移入詳細）。 */}
      <p className="mt-2 text-sm text-neutral-200">{oneLiner}</p>

      {/*
        圖形化 item 2（主視覺）: the `PriceLadder` is the overview of every
        level; 一眼一句 §2.4 keeps it as the panel's sole main-view graphic
        (RangeGauge moves into `<details>` with the rest of the position card).
      */}
      {ladder !== null && anchorSource !== "holding-unknown" && (
        <div className="mt-3">
          <PriceLadder
            model={ladder}
            rungLabel={(rung) => ladderRungLabel(rung, anchorSource)}
            groupLabel={ladderGroupLabel}
            fmt={fmt}
            observationBand={observationBand}
          />
        </div>
      )}

      {/*
        停損參考大字（無紅綠，風控 S1）。風控 2026-10-26 定稿 C-11：停利大字已移出主視圖，
        停利數字只留在下方「詳細」內的停利參考卡與價位階梯的停利組。
        4-Q／4-E（C-10）：停損數字不是「—」時，大字下方顯示限定語，點擊展開說明。
      */}
      <div className="mt-4">
        <p className="text-sm text-neutral-400">{KEY_LEVELS_STOP_CARD_TITLE}</p>
        {stopHidden ? (
          // RC-1345: exact complement of the stop figure (same boolean); a real text node, main view, text-sm, >= neutral-300.
          <p className="mt-1 text-sm text-neutral-300">{KEY_LEVELS_STOP_ABSENT_INSUFFICIENT}</p>
        ) : (
          <>
            <p className="mt-1 font-mono text-xl font-bold text-neutral-100">{holdingKnown ? fmt(levels.stopSuggested) : "—"}</p>
            {holdingKnown && <StopQualifier atr14Available={levels.atr14 !== null} />}
          </>
        )}
        {/* CEO 第二次裁定 2026-09-19: R6 兩句改收進 <details>（見下方）。 */}
      </div>

      {/* LM-117: only while the holding status is undetermined; one instance, main view, not inside <details>. */}
      {anchorSource === "holding-unknown" && (
        <p className="mt-3 text-sm text-neutral-300">{KEY_LEVELS_HOLDING_UNKNOWN_DASH_NOTICE}</p>
      )}

      <details className="group mt-3">
        <summary className="flex cursor-pointer list-none items-center gap-1.5 text-sm text-neutral-400 hover:text-neutral-300 [&::-webkit-details-marker]:hidden">
          <span aria-hidden="true" className="inline-block text-xs transition-transform duration-150 group-open:rotate-90">
            ▸
          </span>
          {DETAILS_SUMMARY_KEY_LEVELS}
        </summary>
        <div className="mt-3 space-y-3 border-t border-neutral-800 pt-3 text-xs text-neutral-400">
          {/* R7（CEO 第二次裁定 2026-09-19 收進詳細，字面不動）：未還原權值句。 */}
          <p>{KEY_LEVELS_HEADER_UNADJUSTED_NOTICE}</p>

          {/*
            W-22 (RC-804, ADR-0045 5.1 and 5.7 (a)): its own paragraph right after R7 (never joined to it) and before
            the R6 block, outside the `anchorSource !== "holding-unknown"` guard below. Shown only for a market where
            the G rule applies, a "usable" verdict and a panel that computed levels (this branch). No class that
            would weaken it (the container supplies text-xs text-neutral-400); it moves with R7.
          */}
          {gapRuleApplicable && verdictIsUsable && <p>{KEY_LEVELS_USABLE_DETECTION_NOTICE}</p>}

          {/*
            R6（CEO 第二次裁定 2026-09-19 收進詳細，字面不動）：停損大字下的
            基準句與 ATR 條件句，原本緊接在主視圖的停損參考大字下方。
          */}
          {anchorSource !== "holding-unknown" && (
            <div>
              {/* ADR-0025 supplement 1 (RC-1315 (8), T-8): with the stop hidden the title and the condition line are not
                  rendered (they describe a big number that is not there); the not-held sentence stays in place. */}
              {!stopHidden && <p className="text-neutral-400">{KEY_LEVELS_STOP_CARD_TITLE}</p>}
              {/*
                風控 B0 required 2: the 「大字為…（虧損較小）」 condition line comes BEFORE the
                LM-16 sentence, so it is never directly under the cost P&L row (LM-19).
                LM-16 -> LM-19 stay adjacent siblings ("另列於下").
              */}
              {!stopHidden && (
                <p className="mt-1">
                  {levels.atr14 !== null ? KEY_LEVELS_STOP_CONDITION_ATR_AVAILABLE : KEY_LEVELS_STOP_CONDITION_ATR_UNAVAILABLE}
                </p>
              )}
              <p className="mt-1">{anchorBasisSentence(anchorSource, levels, stopHidden)}</p>
              {/* R-6 "另列於下": the cost P&L row sits directly under the LM-16 sentence (LM-19, or LM-53 replacing the whole row). */}
              {pnlRow !== null && <p className="mt-1">{pnlRow}</p>}
            </div>
          )}

          {/*
            圖形化 item 1 (CEO 2026-09-06): 位階卡（RangeGauge＋MA60 乖離列），
            一眼一句 §2.4 決定整卡移入詳細（主視圖改由 PriceLadder 承擔主視覺）。
          */}
          <div className="rounded-md border border-neutral-800 bg-neutral-900/60 p-3">
            {zone !== null && levels.rangePositionPct !== null ? (
              <>
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <p className="text-neutral-400">{buildRangeCardTitle(levels.rangeBarCount)}</p>
                  <p className="text-base font-bold text-neutral-100">
                    {ZONE_LABEL[zone]}
                    <span className="ml-2 align-middle font-mono text-xs font-normal text-neutral-400">
                      {levels.rangePositionPct.toFixed(0)}%
                    </span>
                  </p>
                </div>
                <RangeGauge
                  rangeBarCount={levels.rangeBarCount}
                  rangePositionPct={levels.rangePositionPct}
                  zone={zone}
                  zoneLabels={ZONE_LABEL}
                  rangeLabel={buildRangeLabel(levels.rangeBarCount)}
                  lowText={fmt(levels.rangeLow)}
                  highText={fmt(levels.rangeHigh)}
                />
                <div className="mt-2 space-y-1">
                  <LevelRow label={KEY_LEVELS_MA60_DEVIATION_LABEL} value={fmtPct(levels.ma60DeviationPct)} />
                </div>
              </>
            ) : (
              <>
                <p className="text-neutral-400">{buildRangeCardTitle(levels.rangeBarCount)}</p>
                <p className="mt-2 text-neutral-300">
                  {levels.rangeUnavailableCause === "flat-range"
                    ? buildRangeFlatReason(levels.rangeBarCount)
                    : buildRangeInsufficientReason(levels.barCount)}
                </p>
              </>
            )}
          </div>

          {/* 拉回觀察卡（完整） */}
          <div className="rounded-md border border-neutral-800 bg-neutral-900/60 p-3">
            <p className="text-neutral-400">{KEY_LEVELS_PULLBACK_CARD_TITLE}</p>
            <div className="mt-2 space-y-1">
              <LevelRow label={KEY_LEVELS_PULLBACK_ROW_MA20} value={fmt(levels.ma20)} />
              <LevelRow label={KEY_LEVELS_PULLBACK_ROW_MA60} value={fmt(levels.ma60)} />
              <LevelRow label={KEY_LEVELS_PULLBACK_ROW_RECENT_LOW60} value={fmt(levels.recentLow60)} />
            </div>
            <p className="mt-2 text-neutral-400">{KEY_LEVELS_PULLBACK_EXPLAIN_NOTE}</p>
          </div>

          {/* 停利參考卡（完整：本檔決定收進詳細的三列與 anchor cross ref、trailing note）。 */}
          <div className="rounded-md border border-neutral-800 bg-neutral-900/60 p-3">
            <p className="text-neutral-400">{KEY_LEVELS_TARGET_CARD_TITLE}</p>
            {/* Risk remediation 4-T (C-11): formula tag directly under the card title. 風控 2026-10-26 定稿；失效條件 T4. */}
            <p className="mt-1 text-neutral-400">{TARGET_FORMULA_TAG}</p>
            {/* ADR-0025 supplement 1 (RC-1315 (1)): on a not-held page the card has no number derived from the anchor, so the cross reference goes with them. */}
            {holdingKnown && !notHeld && <p className="mt-1 text-neutral-300">{KEY_LEVELS_TARGET_ANCHOR_CROSS_REF}</p>}
            <div className="mt-2 space-y-1">
              {/* ADR-0025 supplement 1 (S-1(a), SC-6): not rendered on a not-held page, and no 「—」 in their place. */}
              {!notHeld && <LevelRow label={KEY_LEVELS_TARGET_ROW_2R} value={holdingKnown ? fmt(levels.target2R) : "—"} />}
              {!notHeld && <LevelRow label={KEY_LEVELS_TARGET_ROW_FIXED_PCT} value={holdingKnown ? fmt(levels.targetFixedPct) : "—"} />}
              <LevelRow label={KEY_LEVELS_TARGET_ROW_TRAILING_LABEL} value={fmt(levels.ma20)} />
            </div>
            <p className="mt-1 text-neutral-400">{KEY_LEVELS_TARGET_ROW_TRAILING_NOTE}</p>
          </div>

          {/*
            計算依據十條、樣本句、資料過舊自述句：依 CEO 裁定 2026-09-06 下沉至頁尾
            （`buildKeyLevelsFooterItems` → `PageFooterDisclosures`），此處留指引句（風控 L5）。
          */}
          <p className="text-sm text-neutral-300">{buildFooterGuidance(KEY_LEVELS_PANEL_TITLE)}</p>
        </div>
      </details>
    </section>
  );
}

/* ---------- 頁尾揭露組（CEO 裁定 2026-09-06 揭露下沉；風控 ACCEPT_WITH_CONDITIONS） ---------- */

/**
 * The 關鍵價位參考 group of `PageFooterDisclosures`: every sentence the panel
 * no longer renders in place, verbatim and in the panel's original order —
 * 資料過舊自述句、「計算依據（逐項揭露）」十條（with its XREF and the
 * title as a sub-heading, P2 formula/qualifier pairing intact) and the 樣本句.
 * Computes its own `KeyLevels` from the same inputs the panel uses, so the
 * numbers inside the formula lines (收盤 X、近 N 根) can never diverge from
 * the panel. Returns [] when the panel itself would show the no-data state.
 */
export function buildKeyLevelsFooterItems(
  bars: Bar[],
  /** ADR-0045 5.3: the page's ONE shared verdict for these bars (required, never re-derived here). */
  verdict: DailyBarsUsability,
  /** ADR-0025 supplement 1 (T-10): only these two are read, and only to pick the not-held wording variants. */
  anchorSource?: AnchorSource,
  adviceInsufficient = false,
): FooterItem[] {
  const levels = computeKeyLevels(bars, verdict);
  if (levels === null) return [];
  const notHeld = anchorSource === "close-not-held";
  const stopHidden = notHeld && adviceInsufficient;
  // Order mirrors the panel's original top-to-bottom reading order (CEO 第二次裁定
  // 2026-09-06 added DISCLAIMER／DASH／位階≠估值／停利 standing notice／階梯註記).
  const zone = rangeZoneOf(levels);
  return [
    KEY_LEVELS_PANEL_DISCLAIMER,
    KEY_LEVELS_HEADER_STALENESS_SELF_NOTICE,
    KEY_LEVELS_HEADER_DASH_NOTICE,
    ...(zone !== null ? [buildRangeNotValuationNote(levels.rangeBarCount)] : []),
    notHeld ? KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD : KEY_LEVELS_TARGET_STANDING_NOTICE,
    KEY_LEVELS_LADDER_NOTE,
    { heading: KEY_LEVELS_BASIS_SECTION_TITLE },
    KEY_LEVELS_BASIS_UNADJUSTED_XREF,
    buildBasisClose(fmt(levels.close), levels.closeDate),
    buildBasisRange(levels.rangeBarCount),
    KEY_LEVELS_BASIS_ZONE,
    KEY_LEVELS_BASIS_MA,
    KEY_LEVELS_BASIS_RECENT_LOW60,
    KEY_LEVELS_BASIS_ATR,
    ...(stopHidden ? [] : [KEY_LEVELS_BASIS_STOP]),
    notHeld ? KEY_LEVELS_BASIS_TARGET_NOT_HELD : KEY_LEVELS_BASIS_TARGET,
    ...(stopHidden
      ? []
      : [notHeld ? KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD : KEY_LEVELS_BASIS_CLOSE_DISTANCE]),
    KEY_LEVELS_BASIS_ANCHOR,
    KEY_LEVELS_BASIS_PULLBACK,
    buildFooterSample(levels.barCount, levels.closeDate),
  ];
}
