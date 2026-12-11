"use client";

import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { AdviceResponse, Bar } from "../../lib/types";
import type { AnchorSource } from "../../lib/keyLevels";
import { summarizeSuspectedGaps } from "../../lib/dailyBarsUsability";
import type { DailyBarsUsability } from "../../lib/dailyBarsUsability";
import { computeCostPnlPct, computeKeyLevels } from "../../lib/keyLevels";
import { buildOperationSummary, resolveUnusableBarsBranch } from "../../lib/operationSummary";
import type { OperationSummaryModel, UnusableBarsBranch } from "../../lib/operationSummary";
import {
  CANDIDATE_GAP_COMPOSITION,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  HELD_GAP_HEADLINE,
  HELD_UNUSABLE_BARS_HEADLINE,
  INSUFFICIENT_DATA_NO_EVALUATION,
  NOT_HELD_BADGE,
  RULE_SOURCE_CHIP,
} from "../../lib/adviceWording";
import { invalidationDisclosureForRule, pickRuleForAction } from "../../lib/ruleSelection";
import { buildLimitNotices } from "../../lib/limitNotices";
import type { LimitNotices } from "../../lib/limitNotices";
import { buildDataAsOfBadge } from "../../lib/oneLinerWording";
import { QUANTITY_ABSENT_SHORT_BY_CAUSE } from "../../lib/quantityAbsenceWording";
import {
  DECISION_CARD_ARIA_LABEL,
  DECISION_CARD_COST_PNL_UNAVAILABLE,
  DECISION_CARD_QUANTITY_LABEL,
  DECISION_CARD_GAP_SECOND_LINE,
  DECISION_CARD_GAP_SECOND_LINE_HIDDEN,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  QUANTITY_GAP_CELL,
  QUANTITY_UNUSABLE_BARS_CELL,
  buildCostPnlRow,
  buildDecisionCardGapLine1,
  buildDecisionCardUnusableBarsLine1,
  buildDecisionCardDistance,
  pickInvalidationPrefix,
} from "../../lib/decisionCardWording";
import { OPERATION_REFERENCE_DISCLAIMER } from "../../lib/riskRemediationWording";
import { PriceUnitBadge } from "./PriceUnitBadge";
import { UnvalidatedNotice } from "./UnvalidatedNotice";
import { StopQualifier } from "./StopQualifier";
import { SkeletonBlock } from "../../components/SkeletonBlock";
import { ErrorPanel } from "../../components/ErrorPanel";
import { InsufficientPanel } from "../../components/InsufficientPanel";
import { DataMetaStatusBadge } from "../../components/DataMetaStatusBadge";
import { SettingsFallbackNoticeLine } from "../../components/SettingsFallbackNoticeLine";
import { StaleDataAlert } from "./OperationSummaryPanel";
import {
  KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE,
  KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE_HELD,
  KEY_LEVELS_LADDER_RUNG_CLOSE,
  KEY_LEVELS_STOP_CARD_TITLE,
  buildStopBasisConfirmedNotHeld,
  buildStopBasisConfirmedNotHeldInsufficient,
  buildStopBasisHeld,
  fmtPct,
} from "./KeyLevelsPanel";

/**
 * 決策卡（`work/stock-desk-一眼一句簡化-派工單.md` §5.4 dev-lead 草案／CEO 第三次
 * 裁定 §5.1／§5.3；視覺規範 B.7；文案稿 `work/stock-desk-決策卡-文案稿.md`：不設
 * 標題，只留動作大字）。整頁第一張卡，放在標題列與技術分析之間；全部數字沿用
 * 既有計算結果的重排（`buildOperationSummary`／`computeKeyLevels`），不新增任何
 * 模型或算式，本卡本身不設「詳細」——下方各區塊本身就是它的展開版。
 *
 * 決策卡第二輪修正（風控複審 APPROVE_WITH_CONDITIONS 新增 R1–R3；qa NEEDS_CHANGES
 * Q1–Q4；dev-lead 視覺修正 V1–V2）：
 *   R1. `DECISION_CARD_QUANTITY_LABEL` 改為「股數參考」（見 `decisionCardWording.ts`）。
 *   R2. 兩來源不一致時降級為 close-unknown（`effectiveAnchorSource`）：
 *       `model.kind === "held"` 但 `anchorSource === "close-not-held"`，或
 *       `model.kind === "candidate"` 但 `anchorSource === "cost"`——這兩種組合代表
 *       advice 與 positions 兩個查詢對「是否持有」給出矛盾答案，一律不顯示任何
 *       持有/未持有的暗示，等同 close-unknown。`no_price`／`no_action` 不受影響
 *       （這兩種 kind 從不觸發上述條件）。
 *   R3. 卡片底部常駐 `buildFooterGuidance(PAGE_FOOTER_DISCLOSURES_TITLE)`，不在
 *       任何摺疊內（本卡本來就不設 `<details>`）。
 *   Q1. 未持有徽章與 `buildStopBasisConfirmedNotHeld` 全句同一個閘門
 *       （`effectiveAnchorSource === "close-not-held"`），不得只看 `levels !== null`
 *       ——`levels === null` 時全句仍常駐，價格代入 `fmt(null)`（即「—」）。
 *   Q2. `no_price`／`no_action` 的股數格印「—」，不印 `QUANTITY_RANGE_ABSENT_SHORT`
 *       （該五字只用於 held／candidate 且 `quantity_range === null` 的 C-0 情境；
 *       held 的續抱成因改用 Q-a／Q-b，見 `quantityAbsenceWording.ts`）。
 *   V1. `NumberCell` 的 `distance` 為 `undefined`（收盤／股數格，無距離概念）或
 *       `null`（水位缺席）時渲染不可見佔位（`aria-hidden`＋`&nbsp;`），不得印
 *       "—" -- `KEY_LEVELS_HEADER_DASH_NOTICE` (LM-116) defines the "—" inside
 *       `KeyLevelsPanel` as "this item has no number to show" (causes: too few
 *       daily bars, holding status undetermined, required inputs unavailable);
 *       borrowing "—" for "this cell has no distance" would mislead. LM-116 is
 *       scoped to the panel only ("面板中"): it does NOT explain any "—" on this
 *       card (a cause sentence for the card is a separate item, tracked as S-1).
 *       LM-117 (`KEY_LEVELS_HOLDING_UNKNOWN_DASH_NOTICE`) renders only in the
 *       panel, only for `anchorSource === "holding-unknown"`, and must not be
 *       moved onto this card without a new single-item risk confirmation.
 *   V2. （已被 V3 取代）四格 `value` 的 `<p>` 曾加 `whitespace-nowrap`。
 *   V3. qa-e2e 2026-10-03 第四輪：「3,168 ~ 5,000 股」這類長股數字串在 375px 使頁面
 *       橫向溢位、1280px 與左鄰數字貼合。移除 `whitespace-nowrap` 改 `break-words`
 *       （可折行，不截斷、不縮字），格子加 `min-w-0`，四格 grid 與主字／四格的
 *       左右並排斷點由 `sm` 改 `md`（<md 為 2×2、主字在上四格在下，<md 左對齊、
 *       md+ 右對齊且折行文字同樣右對齊），列／欄間距 `gap-x-4 gap-y-3`、md+ `gap-x-6`。
 *
 * 風控 2026-09-19 預審 APPROVE_WITH_CONDITIONS（逐條對應本檔）：
 *   1/2. 距離小字固定前綴「距最新收盤 」（`buildDecisionCardDistance`），符號由
 *        (水位－最新收盤)/最新收盤×100 算出，一律複用 `PriceLadder.tsx` 的
 *        `fmtSigned`（同一份實作，未另寫）。R-6（風控 A-15，2026-10-16）後停損／
 *        停利一律以最新收盤為錨，唯一分母恆為最新收盤；2026-10-04 核可的「越過」
 *        句型與其揭露行已隨 B0 整組移除（見 `decisionCardWording.ts`）。
 *   3. 頁尾「關鍵價位參考」組新增的 `KEY_LEVELS_BASIS_CLOSE_DISTANCE` 算式行見
 *      `KeyLevelsPanel.tsx`／`buildKeyLevelsFooterItems`。
 *   4. 本卡不設可見標題；`<section aria-label={DECISION_CARD_ARIA_LABEL}>`。
 *   5. 基準來源標籤（持有：`KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE_HELD`（LM-17）；
 *      未持有：`_CLOSE`）與停損／停利同層常駐一次（`anchorLabel` 段落）。持有時其下
 *      接 LM-16 基準句與一列相對成本損益（LM-19，成本未取得時以 LM-53 取代整列）。
 *   6. 未持有（`close-not-held`）：`NOT_HELD_BADGE` 徽章＋
 *      `buildStopBasisConfirmedNotHeld` 全句同時常駐。
 *   7. 持倉狀態未知（`close-unknown`）：不顯示「未持有」、停損／停利兩格「—」、
 *      不畫距離、不印基準標籤（`suppressAnchor`）。
 *   8. 候選模式支持分支：`compositionText`＋`CANDIDATE_SUPPORTIVE_DISCLAIMER`
 *      同層不可分離（兩者皆已烤進 `model.compositionText`／`model.supportiveDisclaimer`，
 *      本檔原樣渲染，不重新拼字）；不支持時 `model.notSupportiveText`
 *      （＝`CANDIDATE_NOT_SUPPORTIVE_TEXT`）。主字 `model.headingLabel`
 *      （＝`CANDIDATE_HEADING_LABEL`「進場評估」）。
 *   9. 第四格股數：`model.required.quantityRangeShares`，或依
 *      `model.required.quantityAbsenceCause` 取 `QUANTITY_ABSENT_SHORT_BY_CAUSE`
 *      （風控 2026-10-26 股數成因 Q-a／Q-b／C-0）；`restoresComplianceWarning` 非 null 時卡內
 *      同層 `role="alert"`（沿用 `OperationSummaryPanel.tsx` 既有 alert 樣式，
 *      import 自該檔的 `StaleDataAlert` 同款作法，非另寫一份）。全頁「股數＋
 *      warning」恰一次：`OperationSummaryPanel.tsx` 的對應主視圖渲染已移除
 *      （見該檔 header 說明），本卡是全頁唯一渲染處。
 *   10. 徽章列：`buildDataAsOfBadge(advice.data.data.last_bar_date)` ＋
 *       `DataMetaStatusBadge compact`（advice envelope 的 `DataMeta`）；
 *       `StaleDataAlert`（`model.staleDataNotice`）渲染在卡片內頂部。
 *   11. 停損／停利大字與距離 % 不上紅綠（`text-neutral-100`／`text-neutral-400`）。
 *   12. 兩處動作大字（本卡與 `OperationSummaryPanel`）同一資料來源：都呼叫
 *       `buildOperationSummary(advice.data)`；bars 不 ok、advice 為 no_price
 *       （`model.kind === "no_price"`，R-2-a），或 `computeKeyLevels` 為 null
 *       → 收盤／停損／停利三格「—」、不畫距離。
 *
 * 版面依視覺規範 B.7（首頁重排規範第 13 節修訂）：<md 主字在上、2×2 在下；md–lg 主字左、2×2 右；lg 起四欄一列（`grid grid-cols-2 md:grid-cols-2 lg:grid-cols-4`，V3，art-lead 2026-10-03 追認）；
 * 主字 `text-2xl font-bold`（不超過 `h1`）；數字 `font-mono text-xl font-bold
 * text-neutral-100`；標籤 `text-sm text-neutral-400`；距離小字
 * `text-xs text-neutral-400`。
 */

function fmt(n: number | null): string {
  if (n === null || !Number.isFinite(n)) return "—";
  return n.toLocaleString("zh-TW", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/**
 * V1（dev-lead 視覺修正）：`distance` 只在停損／停利兩格有意義。`undefined`
 * （收盤／股數格，這兩格根本沒有距離概念）或 `null`（水位本身缺席，如
 * close-unknown／bars 不可用）一律渲染不可見佔位，保留行高，不得印「—」——
 * `KEY_LEVELS_HEADER_DASH_NOTICE` (LM-116) defines the "—" inside `KeyLevelsPanel`
 * as "this item has no number to show" (causes: too few daily bars, holding
 * status undetermined, required inputs unavailable). Borrowing "—" for "this
 * cell has no distance" would clash with that definition and mislead. LM-116 is
 * scoped to the panel ("面板中") and does not cover this card's "—" (S-1).
 */
function NumberCell({
  label,
  value,
  distance,
  note,
  className = "",
}: {
  label: string;
  value: string;
  distance?: string | null;
  /** Extra block under the distance line (the stop cell's 4-Q qualifier and its 4-E explanation). */
  note?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`flex min-h-[4.5rem] min-w-0 flex-col items-start text-left md:items-end md:text-right ${className}`.trimEnd()}
    >
      <p className="text-sm text-neutral-400">{label}</p>
      <p className="mt-1 break-words font-mono text-xl font-bold text-neutral-100">
        {value}
      </p>
      {distance != null ? (
        <p className="mt-0.5 text-xs text-neutral-400">{distance}</p>
      ) : (
        <p className="mt-0.5 text-xs" aria-hidden="true">
          &nbsp;
        </p>
      )}
      {note}
    </div>
  );
}

/**
 * 主字位（動作大字＋緊鄰狀態）：四種 `model.kind` 各自的既有字面，原樣重排，
 * 不新造任何字面——沿用 `OperationSummaryPanel.tsx`「詳細」之外主視圖曾經的
 * 同一組常數與 class（held：`RULE_SOURCE_CHIP`；candidate：`NOT_HELD_BADGE`／
 * `compositionText`／`supportiveDisclaimer`／`notSupportiveText`；no_action：
 * `INSUFFICIENT_DATA_NO_EVALUATION`；no_price：`InsufficientPanel`）。
 */
function MainSlot({
  model,
  unusableBranch,
  isGap,
}: {
  model: OperationSummaryModel;
  /** ADR-delta F-1: `null` = unchanged presentation. */
  unusableBranch: UnusableBarsBranch | null;
  /** ADR-0045 F-3: the replaced presentation uses the gap wording (W-4, W-10) instead of the unusable wording. */
  isGap: boolean;
}) {
  if (model.kind === "no_price") {
    return <InsufficientPanel reason={model.reason} />;
  }

  if (model.kind === "no_action") {
    return (
      <>
        <span className="inline-block rounded-md border border-neutral-700 bg-neutral-900 px-4 py-2 text-2xl font-bold text-neutral-100">
          {model.reason}
        </span>
        <span className="text-sm text-neutral-400">
          {INSUFFICIENT_DATA_NO_EVALUATION}
        </span>
      </>
    );
  }

  if (model.kind === "candidate") {
    return (
      <>
        <span className="inline-block rounded-md border border-sky-800 bg-sky-950/40 px-4 py-2 text-2xl font-bold text-sky-300">
          {model.headingLabel}
        </span>
        {unusableBranch === "candidate" ? (
          // ADR-delta F-1 W-10: replaces the composition, the supportive disclaimer and the not-supportive sentence.
          <span className="text-sm text-neutral-200">
            {isGap ? CANDIDATE_GAP_COMPOSITION : CANDIDATE_UNUSABLE_BARS_COMPOSITION}
          </span>
        ) : model.supportive ? (
          <span className="text-sm text-neutral-200">
            {model.compositionText}
            <span className="font-semibold text-amber-300">
              {" "}
              {model.supportiveDisclaimer}
            </span>
          </span>
        ) : (
          <span className="text-sm text-neutral-200">
            {model.notSupportiveText}
          </span>
        )}
        {/* Risk remediation 1-L (C-4): always shown for candidate, not gated on the action matching the rules. */}
        <UnvalidatedNotice />
      </>
    );
  }

  // model.kind === "held"
  // ADR-delta F-1: a replaced headline (W-4) drops the source chip with it.
  const headlineReplaced = unusableBranch === "held_replaced";
  return (
    <>
      <span
        className={`inline-block rounded-md border border-neutral-700 bg-neutral-900 px-4 py-2 text-2xl font-bold text-neutral-100${headlineReplaced ? " max-w-full break-words [overflow-wrap:anywhere]" : ""}`}
      >
        {headlineReplaced ? (isGap ? HELD_GAP_HEADLINE : HELD_UNUSABLE_BARS_HEADLINE) : model.attributedHeadline}
      </span>
      {!headlineReplaced && (
        <span className="rounded-md border border-neutral-700 bg-neutral-900 px-2 py-0.5 text-xs text-neutral-400">
          {RULE_SOURCE_CHIP}
        </span>
      )}
      {/*
        Risk remediation 1-L (CEO #59, C-4): the old 「信心 {低/中/高}」 chip is
        gone. The standing 「未經歷史驗證」 label takes its slot on the same row,
        always for held (never gated on `action === aggregated_action`), with the
        click-to-open 1-X explanation. 風控 2026-10-26 定稿；失效條件 T2.
      */}
      <UnvalidatedNotice />
    </>
  );
}

/**
 * The limit block on the main screen (risk remediation 2-V / 2-M, the lifted
 * blocked-add sentence, 2-R, 2-O; constraints C-5 and C-6). Always in the main
 * view, never inside a `<details>`, `text-sm` at the smallest. The sentences
 * and their display conditions come from `buildLimitNotices`; this component
 * only lays them out. 風控 2026-10-26 定稿；失效條件 T1、T9.
 */
function LimitNoticeBlock({ notices }: { notices: LimitNotices }) {
  const hasViolation = notices.violationLines.length > 0;
  return (
    <div className="mt-3 space-y-2">
      {hasViolation && (
        <div className="rounded-md border border-rose-800 bg-rose-950/50 px-4 py-3 text-sm text-rose-300">
          {notices.violationTitle !== null ? (
            <>
              <p className="font-semibold">{notices.violationTitle}</p>
              <ul className="mt-1 space-y-1">
                {notices.violationLines.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="font-semibold">{notices.violationLines[0]}</p>
          )}
        </div>
      )}
      {notices.blockedNotices.map((notice, i) => (
        <p key={i} className="text-sm text-neutral-200">
          {notice}
        </p>
      ))}
      {notices.actionNotice !== null && (
        <p className="text-sm text-neutral-200">{notices.actionNotice}</p>
      )}
      {notices.notEvaluableNotice !== null && (
        <p className="text-sm text-neutral-200">{notices.notEvaluableNotice}</p>
      )}
    </div>
  );
}

/**
 * Exported (only) so `decisionCard.test.ts` can render it directly via
 * `renderToStaticMarkup`, mirroring `OperationSummaryPanel.tsx`'s own
 * `SummaryBody` export for the same reason — every other caller goes through
 * `DecisionCard` below.
 */
export function DecisionCardBody({
  response,
  bars,
  anchorSource,
  avgCost,
  market,
  barsUsability,
}: {
  response: AdviceResponse;
  bars: Bar[] | null;
  anchorSource: AnchorSource;
  avgCost: number | null;
  /** RC-801: the page's ONE shared verdict (`evaluateDailyBarsUsability`); never re-derived in this file. Required (X-4): no default. */
  barsUsability: DailyBarsUsability | null;
  /** Page market; the price-unit chip (F-7) prints only for a known market whose bars agree. Absent = no chip. */
  market?: string;
}) {
  const model = buildOperationSummary(response);

  // R2（決策卡第二輪修正）：advice 與 positions 兩個查詢對「是否持有」給出矛盾
  // 答案時（held 卻讀到 close-not-held；candidate 卻讀到 cost）一律降級為
  // close-unknown，不顯示任何持有/未持有的暗示。`no_price`／`no_action` 這兩種
  // kind 從不參與這個判斷，不受影響。
  const inconsistentHeld =
    model.kind === "held" && anchorSource === "close-not-held";
  const inconsistentCandidate =
    model.kind === "candidate" && anchorSource === "cost";
  // "holding-unknown" (positions query not in success: loading, or failed -- also a refetch
  // failure that keeps older data; a refetch in progress keeps using the last successful data)
  // behaves exactly like "close-unknown" on this card (unchanged: stop/target "—", no anchor label).
  const effectiveAnchorSource: AnchorSource =
    inconsistentHeld || inconsistentCandidate || anchorSource === "holding-unknown"
      ? "close-unknown"
      : anchorSource;

  // R-2-a (F-1 portfolio valuation guard): when the advice itself is no_price the
  // latest close is untrustworthy, so treat bars as unavailable and never derive
  // any value from them (computeKeyLevels is not called). Decided solely by
  // model.kind; no bar-content threshold and no separate read of response.status.
  const barsForLevels: Bar[] | null = model.kind === "no_price" ? null : bars;

  // R-6: the stop/target anchor is the latest close in every holding state;
  // the average cost is not an input here (it only feeds the cost P&L row).
  // ADR-0045 5.3: the page's ONE shared verdict is handed through; a missing verdict (bars not an `ok`
  // envelope) means there is nothing to compute from.
  const levels =
    barsForLevels !== null && barsUsability !== null ? computeKeyLevels(barsForLevels, barsUsability) : null;
  // 風控 required 條件 7：持倉狀態未知時，停損／停利兩格「—」、不畫距離、不印
  // 基準標籤——即使 bars 足夠算出試算值，也不得暗示任何一種持有狀態。
  const suppressAnchor = effectiveAnchorSource === "close-unknown";
  const notHeld = effectiveAnchorSource === "close-not-held";

  // ADR-0025 supplement 1 (S-1(b), S-3, S-5): a not-held card whose advice is an insufficient-data card shows no
  // stop number and no distance derived from it. Read only from `notHeld` (effective anchor source) and
  // `model.kind === "no_action"` (= `isInsufficientDataCard`); `no_action` never takes part in the R2 downgrade, so an
  // advice-held card with a `close-not-held` anchor is also covered here. `no_price` has no `levels` at all.
  const stopHidden = notHeld && model.kind === "no_action";

  const closeText = levels !== null ? fmt(levels.close) : "—";
  // SC-6 exception (RC-1316): the cell stays, value 「—」 (U+2014), distance null (the invisible placeholder);
  // the 4-Q qualifier goes with it through the existing C-10 gate (stop is not 「—」).
  const stopText =
    levels !== null && !suppressAnchor && !stopHidden ? fmt(levels.stopSuggested) : "—";
  // The anchor is the latest close, so the latest close is always the
  // denominator and the stop is never above / the target never below it.
  const stopDistance =
    levels !== null && !suppressAnchor && !stopHidden
      ? buildDecisionCardDistance(
          ((levels.stopSuggested - levels.close) / levels.close) * 100,
        )
      : null;
  // Held branch (cost known): LM-17 label, then the LM-16 basis sentence, then
  // the cost P&L row (LM-19) directly below it. Not held: the existing trial label.
  const heldWithCost = levels !== null && effectiveAnchorSource === "cost";
  // RC-1315 (7): the 「基準價（最新收盤，試算）」 label goes with the stop number it qualified.
  const anchorLabel =
    levels !== null && !suppressAnchor && !stopHidden
      ? effectiveAnchorSource === "cost"
        ? KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE_HELD
        : KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE
      : null;
  // Cost P&L row. Display only (PV-29): it feeds no stop/take-profit number.
  //  - cost known and the latest close available: LM-19.
  //  - advice says held but the cost is not obtained (including the R2
  //    downgrade): LM-53 replaces the whole row. The stop/target cells stay
  //    suppressed in that state, so no LM-16 sentence is printed.
  const costPnlRow = heldWithCost
    ? buildCostPnlRow(computeCostPnlPct(levels.close, avgCost))
    : model.kind === "held" && effectiveAnchorSource === "close-unknown"
      ? DECISION_CARD_COST_PNL_UNAVAILABLE
      : null;

  // Q2（qa medium）：the no-range text is only for held／candidate cards whose
  // quantity_range is null; no_price／no_action have no quantity_range at all,
  // so the cell prints 「—」（the same convention as every other absent number）
  // and never borrows the five-character 「未提供股數」 or any cause sentence.
  // 風控 2026-10-26 股數成因 J-3: only this cell's text changes by cause
  // (Q-a／Q-b for a held card, C-0 「未提供股數」 otherwise, candidate included);
  // no new element, no `distance` sub-line.
  const quantityText =
    model.kind === "held" || model.kind === "candidate"
      ? (model.required.quantityRangeShares ??
        QUANTITY_ABSENT_SHORT_BY_CAUSE[model.required.quantityAbsenceCause ?? "unspecified"])
      : "—";

  // RC-801: two lines under the three cells when the shared verdict says the
  // daily bars are unusable. The `bars.length > 0` guard below is kept on purpose (RC-842 item 2): the
  // caller requires a non-null, non-empty `bars` (null = envelope not `ok`), so an empty array or a non-ok
  // envelope shows neither line. `no_price` shows neither line; `no_action` shows line 1 only.
  // ADR-0045 (F-2): exhaustive switch; "empty" does not trigger, an unknown value does (like "unusable").
  // ADR-0045 F-3 (K-12): "gap" hides exactly what "unusable" hides, with the gap wording; the suspect summary
  // (`{k}`, `{d}`, `{x}`) comes from the ONE suspect list and is never computed here (X-14).
  let verdictIsUnusable = false;
  let gapSummary: ReturnType<typeof summarizeSuspectedGaps> | null = null;
  if (barsUsability !== null) {
    switch (barsUsability.status) {
      case "usable":
      case "empty":
        break;
      case "unusable":
        verdictIsUnusable = true;
        break;
      case "gap":
        verdictIsUnusable = true;
        gapSummary = summarizeSuspectedGaps(barsUsability.suspects);
        break;
      default: {
        const unknownStatus: never = barsUsability;
        void unknownStatus;
        verdictIsUnusable = true;
      }
    }
  }
  const isGap = gapSummary !== null;
  // RC-1496: line 1 (RC-763), W-11 and the line-2 choice all hang on this ONE boolean; `buildLimitNotices`
  // receives the same boolean (RC-960, supplement 4.4, K-26), so the number hiding and the cap-4 classification
  // can never come apart.
  const showUnusableBarsNotice =
    verdictIsUnusable &&
    bars !== null &&
    bars.length > 0 &&
    model.kind !== "no_price";
  const showUnusableBarsLine2 =
    showUnusableBarsNotice && (model.kind === "held" || model.kind === "candidate");
  // ADR-delta F-1 (5.1 unusable column): same trigger as the two lines above. Decided from the card's own
  // `direction_weights` (never from a client-side action table); null = unchanged presentation.
  const unusableBranch = resolveUnusableBarsBranch(model, response.advice, showUnusableBarsNotice);
  // The quantity range and `restoresComplianceWarning` are never shown while the verdict is unusable, whatever
  // the direction (W-5a); the violation itself stays in `LimitNoticeBlock`.
  const quantityCellText =
    unusableBranch !== null ? (isGap ? QUANTITY_GAP_CELL : QUANTITY_UNUSABLE_BARS_CELL) : quantityText;
  const restoresWarning =
    model.kind === "held" && unusableBranch === null ? model.restoresComplianceWarning : null;
  // The basis line and the invalidation line belong to the headline: shown only while it is kept as is.
  const keepsRuleAttribution = unusableBranch === null || unusableBranch === "held_defensive";

  // Risk review 2026-10-03 BLOCKING 3: when the conclusion was downgraded or
  // capped (action !== aggregated_action) the invalidation line does not
  // render -- the conclusion no longer comes from the rules. (The confidence
  // chip that used to share this gate was replaced by the 「未經歷史驗證」
  // label, which is always shown; risk remediation 1-L.)
  const card = response.advice;
  const conclusionFromRules =
    card !== null && card.action === card.aggregated_action;

  // 失效條件行：只在 held，或候選且「支持進場」（action === "add"）時渲染；
  // A candidate that is not supported for entry renders nothing (BLOCKING 5).
  // The body comes only from `pickRuleForAction(...)?.invalidation` (rule text
  // verbatim), never from an `invalidation_conditions` index (BLOCKING 1); when
  // nothing is found the whole line is omitted, no substitute wording.
  const invalidationRule =
    card !== null &&
    keepsRuleAttribution &&
    conclusionFromRules &&
    card.invalidation_conditions.length > 0 &&
    (model.kind === "held" || (model.kind === "candidate" && model.supportive))
      ? pickRuleForAction(card.matched_rules, card.action)
      : null;
  const invalidationBody = invalidationRule?.invalidation ?? null;
  // Risk remediation item 2 (C-5 as revised, C-6): held, candidate and no_action (the insufficient-data card)
  // show the limit block; no_price never does (no advice card for 2-O to point at). The kinds are listed
  // explicitly on purpose (never `card !== null` alone, never `!== "no_price"`), and `model.kind` is passed
  // through as is: no_action is not converted to held or candidate.
  // 風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1
  const limitNotices =
    card !== null && (model.kind === "held" || model.kind === "candidate" || model.kind === "no_action")
      ? buildLimitNotices(card, model.kind, showUnusableBarsNotice)
      : null;
  // RC-950: when the headline is replaced (held_replaced / candidate) the two sentences that name or lean on
  // the suppressed action ("加碼建議被…擋下" and the 「…不代表你的部位在上限內」 action sentence) are hidden.
  // The violation sentences and the not-evaluable sentence stay; nothing else changes.
  const hidesActionReferences = unusableBranch === "held_replaced" || unusableBranch === "candidate";
  const shownLimitNotices: LimitNotices | null =
    limitNotices !== null && hidesActionReferences
      ? {
          ...limitNotices,
          blockedNotices: [],
          actionNotice: null,
          hasAny: limitNotices.violationLines.length > 0 || limitNotices.notEvaluableNotice !== null,
        }
      : limitNotices;
  // Risk review 2026-10-04 R1 (position B): keyed by the picked rule's id.
  const invalidationDisclosure = invalidationDisclosureForRule(invalidationRule);
  const invalidationPrefix =
    card !== null ? pickInvalidationPrefix(card.invalidation_conditions.length) : null;

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex flex-wrap items-center gap-1.5 text-xs text-neutral-400">
          {buildDataAsOfBadge(response.data.last_bar_date) !== null && (
            <span className="rounded border border-neutral-700 px-1.5 py-0.5 text-neutral-400">
              {buildDataAsOfBadge(response.data.last_bar_date)}
            </span>
          )}
          <DataMetaStatusBadge
            status={response.data.status}
            stalenessMinutes={response.data.staleness_minutes}
            isWithinTtl={response.data.is_within_ttl}
            lastBarDate={response.data.last_bar_date}
            reason={response.data.reason}
            compact
          />
          {notHeld && (
            <span className="rounded-md border border-neutral-700 bg-neutral-900 px-2 py-0.5 text-neutral-400">
              {NOT_HELD_BADGE}
            </span>
          )}
          {/* F-7 (P0): last badge; same gate as the prices below (`levels !== null`, closeText/stopText/targetText). */}
          {levels !== null && <PriceUnitBadge market={market} bars={barsForLevels} />}
        </span>
      </div>

      {/*
        風控 required 條件 6／qa Q1（high）：未持有時，徽章與這句全句用同一個
        閘門（`notHeld`），不得只看 `levels !== null`——`levels` 為 `null`（bars
        不可用）時全句仍常駐，價格代入 `fmt(null)`（即「—」），確保「徽章有、
        全句無」或反過來的情況不會發生。
      */}
      {notHeld && (
        <p className="mt-1 text-xs text-neutral-400">
          {/*
            RC-1344: the no_action variant only when X is an actual number; X would print 「—」
            (levels null or a non-finite anchor) falls back to the current sentence. The `notHeld` gate is untouched.
          */}
          {stopHidden && levels !== null && Number.isFinite(levels.anchorPrice)
            ? buildStopBasisConfirmedNotHeldInsufficient(fmt(levels.anchorPrice))
            : buildStopBasisConfirmedNotHeld(
                fmt(levels !== null ? levels.anchorPrice : null),
              )}
        </p>
      )}

      <div className="mt-1">
        <StaleDataAlert notice={model.staleDataNotice} />
      </div>

      <div className="mt-3 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex min-h-[3.5rem] flex-wrap items-center gap-3">
          <MainSlot model={model} unusableBranch={unusableBranch} isGap={isGap} />
        </div>

        {/*
          Risk remediation C-11: the take-profit cell and its distance line are gone from the
          main view (4 cells -> 3). The stop cell carries the 4-Q qualifier and the 4-E
          explanation only when the stop figure is a number (C-10); when opened it takes the
          whole grid row so the long sentence does not squeeze into one narrow cell.
        */}
        <div className="grid grid-cols-2 gap-x-4 gap-y-3 md:grid-cols-2 md:gap-x-6 lg:grid-cols-3">
          <NumberCell label={KEY_LEVELS_LADDER_RUNG_CLOSE} value={closeText} />
          <NumberCell
            label={KEY_LEVELS_STOP_CARD_TITLE}
            value={stopText}
            distance={stopDistance}
            className="has-open:col-span-full"
            note={
              levels !== null && stopText !== "—" ? (
                <StopQualifier atr14Available={levels.atr14 !== null} />
              ) : null
            }
          />
          <NumberCell
            label={DECISION_CARD_QUANTITY_LABEL}
            value={quantityCellText}
          />
        </div>
      </div>

      {/*
        RC-801 (risk-final wording): directly under the three cells, main view,
        never inside a <details>; text-xs text-neutral-400 is the floor.
      */}
      {showUnusableBarsNotice && (
        <p className="mt-2 text-xs text-neutral-400">
          {gapSummary !== null
            ? buildDecisionCardGapLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE, {
                count: gapSummary.count,
                date: gapSummary.date,
                change: fmtPct(gapSummary.changePct),
              })
            : buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE)}
        </p>
      )}
      {showUnusableBarsLine2 && (
        <p className="mt-1 text-xs text-neutral-400">
          {unusableBranch === "held_replaced" || unusableBranch === "candidate"
            ? isGap
              ? DECISION_CARD_GAP_SECOND_LINE_HIDDEN
              : DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN
            : isGap
              ? DECISION_CARD_GAP_SECOND_LINE
              : DECISION_CARD_UNUSABLE_BARS_SECOND_LINE}
        </p>
      )}

      {shownLimitNotices !== null && shownLimitNotices.hasAny && <LimitNoticeBlock notices={shownLimitNotices} />}

      {/*
        ADR-0032 (N-156; 風控 2026-10-29 N-156 字面定稿 第 2 項, required): the
        settings-fallback sentence once more in the main view, in the same zone
        as the limit block above, because the advice card below is collapsed
        and a user would otherwise not see why an add became a hold. Held and
        candidate both; never inside a <details>; text-sm and no lighter than
        neutral-300. The backend's sentence, verbatim, `null` = none. The
        list-level copy lives in `LimitsCheckList`.
      */}
      {(model.kind === "held" || model.kind === "candidate") && (
        <SettingsFallbackNoticeLine text={response.settings_fallback_notice} className="mt-3" />
      )}

      {/*
        Risk remediation 3-S (C-7): the transitional disclaimer, every kind (held, candidate,
        no_action, no_price). After the limit block and before the invalidation line; at least
        text-sm and never lighter than neutral-300; never inside a <details>, no truncate /
        line-clamp / tooltip. Character-identical to the backend DISCLAIMER (parity tests).
        風控 2026-10-26 定稿；失效條件 T2、T7、T8.
      */}
      <p className="mt-3 text-sm text-neutral-300">{OPERATION_REFERENCE_DISCLAIMER}</p>

      {/*
        Risk review 2026-10-03 item 4: prefix and body share one <p> at the
        same size and grey (text-xs text-neutral-400 is the floor: nothing
        fainter, smaller or italic); wrapping allowed, no truncate / line-clamp /
        max-h / overflow / nowrap / tooltip; never inside <details>; body
        verbatim with nothing spliced before or after.
      */}
      {invalidationBody !== null &&
        invalidationBody !== "" &&
        invalidationPrefix !== null && (
          <p className="mt-2 text-xs text-neutral-400">
            {invalidationPrefix}
            {invalidationBody}
          </p>
        )}
      {/*
        Risk review 2026-10-04 R1 (position B): directly beneath the invalidation
        line, same size and grey (text-xs text-neutral-400); never inside
        <details>, no title / tooltip / opacity / sr-only. Rendered only when the
        invalidation line above is rendered.
      */}
      {invalidationBody !== null &&
        invalidationBody !== "" &&
        invalidationPrefix !== null &&
        invalidationDisclosure !== null && (
          <p className="mt-1 text-xs text-neutral-400">{invalidationDisclosure}</p>
        )}

      {/* 風控 required 條件 5：基準來源標籤與停損／停利同層常駐一次。 */}
      {anchorLabel !== null && (
        <p className="mt-2 text-xs text-neutral-400">{anchorLabel}</p>
      )}

      {/*
        R-6 (risk A-15 R-6, B0): held branch with a known cost. LM-16 states the
        basis; the cost P&L row (LM-19) is its own block-level line directly
        below it, so "另列於下" holds at every width (375 and 1280). Same size
        and grey as the neighbouring lines; no colour (no red/green), no
        <details>, no title, no tooltip, no opacity / sr-only.
      */}
      {heldWithCost && (
        <p className="mt-1 text-xs text-neutral-400">
          {buildStopBasisHeld(fmt(levels.close), levels.closeDate)}
        </p>
      )}
      {costPnlRow !== null && (
        <p className="mt-1 text-xs text-neutral-400">{costPnlRow}</p>
      )}

      {/* 風控 required 條件 9：restoresComplianceWarning 與股數同層，全頁唯一渲染處。 */}
      {restoresWarning !== null && (
        <p
          role="alert"
          className="mt-3 rounded-md border border-rose-800 bg-rose-950/50 px-4 py-3 text-sm font-semibold text-rose-300"
        >
          {restoresWarning}
        </p>
      )}

      {/*
        The R3 guidance sentence that pointed at the page footer used to close the card here.
        Removed by risk-compliance on 2026-10-26: the 3-S disclaimer above replaces it
        (R3 revoked); where a figure comes from is now carried by the 4-E explanation.
      */}
    </>
  );
}

export function DecisionCard({
  advice,
  bars,
  anchorSource,
  avgCost,
  market,
  barsUsability,
}: {
  advice: UseQueryResult<AdviceResponse, Error>;
  /** Only bars from an `ok` envelope — `null` means "not usable this render". */
  bars: Bar[] | null;
  anchorSource: AnchorSource;
  avgCost: number | null;
  /** Required here (the only production caller is page.tsx) so a forgotten prop fails tsc, not silently drops the F-7 chip. */
  market: string;
  /** RC-801: the page's shared `evaluateDailyBarsUsability` result for the same bars (`null` when bars are not an `ok` envelope). Required so a forgotten prop fails tsc. */
  barsUsability: DailyBarsUsability | null;
}) {
  return (
    <section
      aria-label={DECISION_CARD_ARIA_LABEL}
      className="mt-6 rounded-lg border border-neutral-800 p-4"
    >
      {advice.isPending && <SkeletonBlock className="h-40 w-full" />}
      {advice.isError && (
        <ErrorPanel label="無法載入決策摘要" error={advice.error} />
      )}
      {advice.isSuccess && (
        <DecisionCardBody
          response={advice.data}
          bars={bars}
          anchorSource={anchorSource}
          avgCost={avgCost}
          market={market}
          barsUsability={barsUsability}
        />
      )}
    </section>
  );
}
