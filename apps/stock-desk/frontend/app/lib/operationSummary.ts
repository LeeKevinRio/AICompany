/**
 * Pure transform from an `AdviceResponse` envelope to the shape the
 * operation-summary panel (FR-C1/FR-C6/FR-C7) renders. Kept separate from
 * the React component so the risk-mandated "eight required elements always
 * travel together" contract (`work/stock-desk-phase8-風控定調.md` §2) can be
 * asserted with a plain unit test, without a DOM.
 *
 * DRAFT WORDING NOTICE: strings composed here draw from `adviceWording.ts`,
 * itself marked draft-stage pending risk-compliance-officer's dedicated
 * FR-C6/C7 wording review — see that file's header.
 */

/*
 * 個股頁減負 FR-3（風控預審 C3）→ 揭露下沉頁尾（CEO 裁定 2026-09-06）：§2 八要素中的
 * 「非即時揭露」在整頁只由頁尾揭露區 `app/components/PageFooterDisclosures.tsx` 的
 * 資料來源組（靜態常數、不依賴任何 query）呈現一次，`OperationSummaryPanel` 不自行
 * 渲染 `nonRealtimeNotice`。本模型仍回傳該欄位（供守門測試與其他消費者），但頁面對此
 * 要素的滿足依賴 page.tsx 必定渲染 `<PageFooterDisclosures>`——
 * `componentWordingScan.test.ts` 有守門測試。
 */
import { pickRuleForAction } from "./ruleSelection";
import { ruleDirection } from "./ruleDirection";
import type { BarsPresentation } from "./dailyBarsUsability";
import type { AdviceCard, AdviceResponse, CardAction } from "./types";
import {
  AS_OF_CALENDAR_UNCONFIRMED_STATEMENT,
  AS_OF_DATE_UNKNOWN_FULL_STATEMENT,
  buildAsOfStatement,
  buildAttributedHeadline,
  buildCandidateCoverageStatement,
  buildCandidateSupportiveComposition,
  buildRulesStatement,
  buildStaleDataProminentNotice,
  CANDIDATE_COVERAGE_GAP,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE,
  CANDIDATE_EVIDENCE_NOTICE,
  CANDIDATE_HEADING_LABEL,
  CANDIDATE_NOT_SUPPORTIVE_TEXT,
  CANDIDATE_QUANTITY_BASIS_NOTE,
  CANDIDATE_SUPPORTIVE_DISCLAIMER,
  HELD_ACTION_LABELS,
  NON_REALTIME_NOTICE,
} from "./adviceWording";
import { isDataStaleByTradingDays } from "./tradingCalendar";
import { QUANTITY_ABSENCE_TEXT_BY_CAUSE, resolveQuantityAbsenceCause } from "./quantityAbsenceWording";
import type { QuantityAbsenceCause } from "./quantityAbsenceWording";

/**
 * The eight elements §2 of the wording brief requires on every rendered
 * card: `null` on a field means "not applicable to this card" (e.g. no
 * matched rule yet to quote a counterargument from), never "omitted by
 * mistake" — every field is rendered either by the panel or by the 頁尾揭露區
 * (`buildSummaryFooterItems`, CEO 裁定 2026-09-06), so a missing one is a
 * builder bug, not a display choice. One deliberate exception: the confidence
 * chip is withheld when `showConfidence` is false (conclusion downgraded or
 * capped; interim measure per risk review 2026-10-03) -- that is a gate, not
 * a bug.
 */
export interface RequiredElements {
  /** §2.1 */
  disclaimer: string;
  /** §2.2 */
  confidence: AdviceCard["confidence"];
  confidenceMeaning: string;
  /** §2.3 */
  asOfStatement: string;
  /** §2.4 */
  nonRealtimeNotice: string;
  /** §2.5 (full text, not a link) */
  counterarguments: string[];
  invalidationConditions: string[];
  /** §2.6 */
  rulesStatement: string;
  /** §2.7 — exactly one of the two is non-null */
  quantityRangeText: string | null;
  /**
   * The details sentence when there is no quantity range, chosen by
   * `quantityAbsenceCause` (風控 2026-10-26 股數成因 D-a／D-b／C-0).
   */
  quantityAbsenceReason: string | null;
  /**
   * 風控 2026-10-26 股數成因 J-2: the card's `blocked_action`, passed through
   * untouched. Together with `action` it is the only input of the cause.
   */
  blockedAction: string | null;
  /**
   * `resolveQuantityAbsenceCause(kind, quantity_range, action, blocked_action)`;
   * null exactly when the card has a quantity range. Drives both the decision
   * card's 「股數參考」 cell text and `quantityAbsenceReason`.
   */
  quantityAbsenceCause: QuantityAbsenceCause | null;
  /**
   * 個股頁減負批次 4 (`work/stock-desk-一眼一句-實作規格.md` §2.3 第 4 點):
   * `quantityRangeText` above bundles "{min} ~ {max} 股" together with the
   * card's own `basis` sentence as one string — the panel used to render
   * that whole string AND, separately, `restoresComplianceWarning` (the SAME
   * `basis` text, verbatim, whenever the quantity range does not restore
   * compliance on a defensive action), printing the identical sentence
   * twice. These two fields split the bundle so the panel can render the
   * share count exactly once and decide, in exactly one place, whether the
   * basis sentence goes into the alert box or the `<details>` (風控 R4:
   * basis must render exactly once, page-wide). `quantityRangeText` is kept
   * unchanged (and un-rendered by the panel) only for `operationSummary.test.ts`'s
   * existing pinned assertions.
   */
  quantityRangeShares: string | null;
  quantityRangeBasis: string | null;
  /** §2.8 — candidate mode only */
  candidateEvidenceNotice: string | null;
}

export interface HeldSummary {
  kind: "held";
  attributedHeadline: string;
  action: CardAction;
  /**
   * AC-C6.1: "該結論的主要依據（權重最高的命中規則一句話）" — the heaviest rule
   * proposing the card's own action. `null` when nothing matched, or when the
   * conclusion was downgraded / capped (action !== aggregated_action) and so
   * came from no rule at all (risk review 2026-10-03).
   */
  topMatchedRule: { name: string; explanation: string } | null;
  /**
   * The `id` of `topMatchedRule` (`null` exactly when `topMatchedRule` is). Kept as its own field so the
   * drawdown notice (risk remediation 4-appendix, C-12) can match by rule id, never by wording.
   */
  topMatchedRuleId: string | null;
  /**
   * Whether the summary's confidence chip renders. `false` when the conclusion
   * was downgraded or capped (action !== aggregated_action, including a null
   * aggregated_action): the confidence was computed for the pre-override
   * direction, so showing it next to the final conclusion misleads.
   *
   * INTERIM MEASURE: a conservative stop-gap that applies the same gate as the
   * decision card (`DecisionCard.tsx`, commit d585594) and `pickTopMatchedRule`,
   * pending a defined meaning for confidence on a downgraded conclusion. Source:
   * `work/reviews/2026-10-03-決策卡-實作-風控複審.md` 「列管事項」. Only the chip
   * is gated; `required.confidenceMeaning` (inside `<details>`) is unchanged.
   */
  showConfidence: boolean;
  restoresComplianceWarning: string | null;
  staleDataNotice: string | null;
  required: RequiredElements;
}

export interface CandidateSummary {
  kind: "candidate";
  headingLabel: typeof CANDIDATE_HEADING_LABEL;
  supportive: boolean;
  compositionText: string | null;
  supportiveDisclaimer: string | null;
  notSupportiveText: string | null;
  quantityBasisNote: string | null;
  coverageStatement: string;
  notComparableNote: string;
  /**
   * Whether the summary's confidence chip renders. `false` when the conclusion
   * was downgraded or capped (action !== aggregated_action, including a null
   * aggregated_action): the confidence was computed for the pre-override
   * direction, so showing it next to the final conclusion misleads.
   *
   * INTERIM MEASURE: a conservative stop-gap that applies the same gate as the
   * decision card (`DecisionCard.tsx`, commit d585594) and `pickTopMatchedRule`,
   * pending a defined meaning for confidence on a downgraded conclusion. Source:
   * `work/reviews/2026-10-03-決策卡-實作-風控複審.md` 「列管事項」. Only the chip
   * is gated; `required.confidenceMeaning` (inside `<details>`) is unchanged.
   */
  showConfidence: boolean;
  staleDataNotice: string | null;
  required: RequiredElements;
}

export interface NoPriceSummary {
  kind: "no_price";
  reason: string;
  nonRealtimeNotice: string;
  /** D3③ (risk-fix-review.md N3 列管): see `buildOperationSummary`. */
  staleDataNotice: string | null;
}

export interface NoActionSummary {
  kind: "no_action";
  reason: string;
  disclaimer: string;
  nonRealtimeNotice: string;
  /** D3③ (risk-fix-review.md N3 列管): see `buildOperationSummary`. */
  staleDataNotice: string | null;
}

export type OperationSummaryModel = HeldSummary | CandidateSummary | NoPriceSummary | NoActionSummary;

export const DEFENSIVE_ACTIONS: readonly CardAction[] = ["reduce", "stop_loss", "take_profit"];

/**
 * ADR-delta F-1 (5.1 / 5.2): which presentation a card gets while the shared
 * daily-bar verdict is "unusable". `null` = no change (verdict usable, or a
 * kind that carries no conclusion to replace).
 *  - `held_defensive`: the held conclusion is defensive; its label stays, with
 *    the approved note (W-6a) and the unchanged second line.
 *  - `held_replaced`: every other held case, direction unknown included
 *    (fail-closed): the headline is replaced (W-4).
 *  - `candidate`: the candidate composition is replaced (W-10).
 */
export type UnusableBarsBranch = "held_defensive" | "held_replaced" | "candidate";

/**
 * The card's own direction, read ONLY from `direction_weights[].actions` the
 * same way `ruleDirection` does (never from a client-side action table). An
 * action listed under no direction is not defensive (fail-closed).
 */
export function isCardActionDefensive(card: Pick<AdviceCard, "action" | "direction_weights">): boolean {
  return ruleDirection(card, card.action) === "defensive";
}

export function resolveUnusableBarsBranch(
  model: OperationSummaryModel,
  card: Pick<AdviceCard, "action" | "direction_weights"> | null,
  barsUnusable: boolean,
): UnusableBarsBranch | null {
  if (!barsUnusable) return null;
  if (model.kind === "candidate") return "candidate";
  if (model.kind === "held") {
    return card !== null && isCardActionDefensive(card) ? "held_defensive" : "held_replaced";
  }
  return null;
}

/**
 * Single source of "is this the no-price outcome" (`buildOperationSummary(...).kind === "no_price"`):
 * the response itself is `insufficient_data`, or it carries no advice card. `buildOperationSummary`
 * and the key-levels panel gate (ADR-0025 supplement 1, S-3) both call it; the condition must not
 * be written a second time anywhere.
 */
export function isNoPriceResponse(response: Pick<AdviceResponse, "status" | "advice">): boolean {
  return response.status === "insufficient_data" || response.advice === null;
}

/**
 * Single source of "is this an insufficient-data card" (ADR-0045 supplement 2, 2.1): the response is
 * not itself `insufficient_data` (that is the no-price kind), carries an advice card, and the engine's
 * final action is `insufficient_data`. Same guard order as `buildOperationSummary`. Both the
 * operation-summary branch below and the advice card's first-line selection in `page.tsx` call it;
 * the condition must not be written a second time anywhere.
 */
export function isInsufficientDataCard(response: Pick<AdviceResponse, "status" | "advice">): boolean {
  return (
    response.status !== "insufficient_data" &&
    response.advice !== null &&
    response.advice.action === "insufficient_data"
  );
}

/**
 * True when the card's conclusion came straight from the rules, i.e.
 * `action === aggregated_action` and `aggregated_action` is not null. A
 * downgraded or capped conclusion (or a null `aggregated_action`) returns
 * false. Single source of the gate shared by `pickTopMatchedRule` and
 * `showConfidence` (risk review 2026-10-03).
 */
export function isConclusionFromRules(card: AdviceCard): boolean {
  return card.aggregated_action !== null && card.action === card.aggregated_action;
}

/**
 * AC-C6.1's main basis, direction-fixed (risk-compliance review 2026-10-03,
 * item 4-4): the heaviest matched rule *proposing the card's own action* --
 * option C, shared with the decision card's invalidation line via
 * `pickRuleForAction` so 依據 and 失效條件 come from the same rule. The old
 * "heaviest rule overall" pick showed `uptrend_ma_stack` (add 0.5) as the basis
 * of a 減碼參考 conclusion when `rsi_overbought` (reduce 0.4) and
 * `kd_high_level_weakening` (reduce 0.35) outweighed it as a direction.
 * `matched_rules` is in rule-file order, not weight order; ties keep the
 * earlier rule. `null` when the conclusion was downgraded or capped (gate
 * below) or when no matched rule proposes the card's action: no basis is
 * quoted rather than one pointing the other way.
 */
function pickTopMatchedRuleId(card: AdviceCard): string | null {
  if (!isConclusionFromRules(card)) {
    return null;
  }
  return pickRuleForAction(card.matched_rules, card.action)?.id ?? null;
}

function pickTopMatchedRule(card: AdviceCard): { name: string; explanation: string } | null {
  // Risk review 2026-10-03 (limited re-review): when the conclusion was
  // downgraded or capped (action !== aggregated_action, including a null
  // aggregated_action) no rule produced it, so quoting one -- even a hold rule
  // that happens to match -- would misattribute the conclusion. Same gate as
  // the decision card's confidence and invalidation lines.
  if (!isConclusionFromRules(card)) {
    return null;
  }
  const top = pickRuleForAction(card.matched_rules, card.action);
  return top === null ? null : { name: top.name, explanation: top.explanation };
}

/**
 * S5 fix (risk-final-review.md 列管項): picks the same date `buildAsOfStatement`
 * used to receive via `lastBarDate ?? card.observation_window.end ?? "—"`,
 * except that when both sources are `null` this returns the honest
 * `AS_OF_DATE_UNKNOWN_FULL_STATEMENT` instead of formatting the `"—"`
 * placeholder as if it were a date. Pure and unit-tested in isolation from the
 * rest of `buildRequiredElements` so the three branches (last-bar date,
 * observation-window fallback, both absent) each have a direct assertion.
 *
 * R-D5②-1 (2026-08-16): the unknown-date branch returns *both* approved
 * sentences as one string — the missing date also takes the 資料過舊 notice
 * down with it, and silence there reads as "the data is recent". Composed in
 * `adviceWording.ts` so this slot renders them together, in the same
 * `<p>` (`OperationSummaryPanel.tsx`'s `RequiredElementsFooter`), at the same
 * size and contrast, with nothing able to fold one of them away.
 *
 * 句 1 CONFIRMED (2026-08-19, `work/reviews/2026-08-19-句1句3重寫-風控批審.md`
 * 落地條件 1): a third, narrower gap. The date can be known while
 * `tradingDaysBehind` is `null` — the trading calendar itself could not be
 * consulted (see `tradingCalendar.ts`'s header) — in which case
 * `staleDataNotice` (computed separately in `buildOperationSummary`) stays
 * silent for a reason that has nothing to do with the data being current.
 * The trigger is deliberately `tradingDaysBehind === null`, not
 * `lastBarDate === null`: `dateIso` can still resolve from
 * `observationEnd` when `lastBarDate` itself is `null`
 * (`staleDataNotice`'s own `lastBarDate !== null` guard would otherwise miss
 * this exact cell — see the review's required-1 rationale). This branch
 * appends `AS_OF_CALENDAR_UNCONFIRMED_STATEMENT` to the same date sentence,
 * as one string, mutually exclusive with `AS_OF_DATE_UNKNOWN_FULL_STATEMENT`
 * (the date-known and date-unknown branches can never both apply).
 */
export function resolveAsOfStatement(
  lastBarDate: string | null,
  observationEnd: string | null,
  tradingDaysBehind: number | null,
): string {
  const dateIso = lastBarDate ?? observationEnd;
  if (dateIso === null) return AS_OF_DATE_UNKNOWN_FULL_STATEMENT;
  if (tradingDaysBehind === null) return buildAsOfStatement(dateIso) + AS_OF_CALENDAR_UNCONFIRMED_STATEMENT;
  return buildAsOfStatement(dateIso);
}

function buildRequiredElements(
  card: AdviceCard,
  candidate: boolean,
  lastBarDate: string | null,
  tradingDaysBehind: number | null,
): RequiredElements {
  const quantityRangeShares =
    card.quantity_range === null
      ? null
      : `${card.quantity_range.min_shares.toLocaleString("zh-Hant-TW")} ~ ` +
        `${card.quantity_range.max_shares.toLocaleString("zh-Hant-TW")} 股`;
  const quantityRangeText =
    card.quantity_range === null ? null : `${quantityRangeShares}。${card.quantity_range.basis}`;
  const quantityAbsenceCause = resolveQuantityAbsenceCause(
    candidate ? "candidate" : "held",
    card.quantity_range,
    card.action,
    card.blocked_action,
  );

  return {
    disclaimer: card.disclaimer,
    confidence: card.confidence,
    confidenceMeaning: card.confidence_meaning,
    // §2 item 3 / AC-C8.2: the literal YYYY-MM-DD trading date behind the
    // evaluation, NOT `card.as_of` (row-level provenance; not rendered,
    // ADR-0019 D-5 (b)). Under `cached_stale`/backup-source conditions the
    // retrieval time and the bar's own trading date can genuinely differ, so
    // this must come from `response.data.last_bar_date` (verified against
    // the same `DataMeta` the bars endpoint publishes), falling back to the
    // card's own `observation_window.end` only when the envelope carried no
    // `last_bar_date` at all.
    //
    // S5 fix (risk-final-review.md 列管項): when *neither* field is present,
    // this used to fall back to the placeholder `"—"` and hand it straight
    // to `buildAsOfStatement`, degrading the §2-mandatory as-of sentence
    // into an unreadable "本評估基於 —收盤資料。" instead of disclosing the
    // gap. `resolveAsOfStatement` below states that gap honestly instead.
    asOfStatement: resolveAsOfStatement(lastBarDate, card.observation_window.end, tradingDaysBehind),
    nonRealtimeNotice: NON_REALTIME_NOTICE,
    counterarguments: card.counterarguments,
    invalidationConditions: card.invalidation_conditions,
    rulesStatement: buildRulesStatement(card.rules_version),
    quantityRangeText,
    quantityAbsenceReason: quantityAbsenceCause === null ? null : QUANTITY_ABSENCE_TEXT_BY_CAUSE[quantityAbsenceCause],
    blockedAction: card.blocked_action,
    quantityAbsenceCause,
    quantityRangeShares,
    quantityRangeBasis: card.quantity_range === null ? null : card.quantity_range.basis,
    candidateEvidenceNotice: candidate ? CANDIDATE_EVIDENCE_NOTICE : null,
  };
}

export function buildOperationSummary(
  response: Pick<AdviceResponse, "status" | "reason" | "advice" | "held" | "data">,
): OperationSummaryModel {
  const lastBarDate = response.data.last_bar_date;
  // R4 fix (risk-final-review.md): this notice is about data *age*, not
  // source degradation — it must fire off how old `last_bar_date` is, not
  // off `data.status === "cached_stale"` (a same-day `cached_stale` read is
  // not stale). `cached_stale` itself continues to be surfaced separately
  // by `DataMetaStatusBadge`.
  //
  // C4 (2026-08-13): "how old" is now the backend's `trading_days_behind` —
  // sessions the market was observed to have had since `last_bar_date` —
  // replacing the B1 stop-gap that counted plain calendar days against a >10
  // buffer because no trading calendar reached the browser. The threshold is
  // back to one missed session, and the fail-safe is unchanged: an unmodelled
  // closure produces no sessions to count (no false alarm), and a `null` gap
  // means the calendar could not be consulted and nothing is claimed. See
  // `tradingCalendar.ts`'s header.
  //
  // D3③ (risk-fix-review.md N3 列管): computed ahead of *every* branch, so
  // the two insufficient_data outcomes carry it too. The old shape computed
  // it only after the no_price return and attached it only to held/candidate
  // cards, so an "insufficient data" screen built over week-old bars said
  // nothing about their age — the reader most in need of the age disclosure
  // was the one not shown it. The sentence itself is the risk-approved
  // `buildStaleDataProminentNotice`, reused verbatim; when the envelope has
  // no `last_bar_date`/`trading_days_behind` (the common no-data case) this
  // stays `null` and those screens render exactly as before.
  const tradingDaysBehind = response.data.trading_days_behind;
  const staleDataNotice =
    lastBarDate !== null && tradingDaysBehind !== null && isDataStaleByTradingDays(tradingDaysBehind)
      ? buildStaleDataProminentNotice(lastBarDate, tradingDaysBehind)
      : null;

  // The `response.advice === null` operand below is for type narrowing only: it is already part of
  // `isNoPriceResponse` and never changes the outcome.
  if (isNoPriceResponse(response) || response.advice === null) {
    return {
      kind: "no_price",
      reason: response.reason ?? "資料不足，無法計算。",
      nonRealtimeNotice: NON_REALTIME_NOTICE,
      staleDataNotice,
    };
  }

  const card = response.advice;

  if (isInsufficientDataCard(response)) {
    return {
      kind: "no_action",
      reason: HELD_ACTION_LABELS.insufficient_data,
      disclaimer: card.disclaimer,
      nonRealtimeNotice: NON_REALTIME_NOTICE,
      staleDataNotice,
    };
  }

  if (!response.held) {
    const supportive = card.action === "add";
    const constructiveCount = card.matched_rules.filter((rule) => rule.action === "add").length;
    return {
      kind: "candidate",
      headingLabel: CANDIDATE_HEADING_LABEL,
      supportive,
      compositionText: supportive ? buildCandidateSupportiveComposition(constructiveCount) : null,
      supportiveDisclaimer: supportive ? CANDIDATE_SUPPORTIVE_DISCLAIMER : null,
      notSupportiveText: supportive ? null : CANDIDATE_NOT_SUPPORTIVE_TEXT,
      quantityBasisNote: card.quantity_range === null ? null : CANDIDATE_QUANTITY_BASIS_NOTE,
      coverageStatement: buildCandidateCoverageStatement(
        card.evaluation.data_completeness,
        card.evaluation.skipped_rules.length,
      ),
      notComparableNote: CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE,
      showConfidence: isConclusionFromRules(card),
      staleDataNotice,
      required: buildRequiredElements(card, true, lastBarDate, tradingDaysBehind),
    };
  }

  const restoresComplianceWarning =
    card.quantity_range !== null &&
    !card.quantity_range.restores_compliance &&
    DEFENSIVE_ACTIONS.includes(card.action)
      ? card.quantity_range.basis
      : null;

  return {
    kind: "held",
    attributedHeadline: buildAttributedHeadline(card.action),
    action: card.action,
    topMatchedRule: pickTopMatchedRule(card),
    topMatchedRuleId: pickTopMatchedRuleId(card),
    showConfidence: isConclusionFromRules(card),
    restoresComplianceWarning,
    staleDataNotice,
    required: buildRequiredElements(card, false, lastBarDate, tradingDaysBehind),
  };
}

function pickCandidateCoverage(barsPresentation: BarsPresentation, normal: string): string {
  switch (barsPresentation) {
    case null:
      return normal;
    case "unusable":
      return CANDIDATE_COVERAGE_UNUSABLE_BARS;
    case "gap":
      return CANDIDATE_COVERAGE_GAP;
    default: {
      const unknownPresentation: never = barsPresentation;
      void unknownPresentation;
      return CANDIDATE_COVERAGE_UNUSABLE_BARS;
    }
  }
}

/**
 * 揭露下沉頁尾（CEO 裁定 2026-09-06，含第二次裁定推翻風控 A+1～A+3）：the summary
 * sentences the footer takes over, verbatim, in the panel's original reading
 * order — candidate: candidateEvidenceNotice、notComparableNote、
 * coverageStatement (full numbers, never summarised)、asOfStatement、
 * rulesStatement; held: asOfStatement、rulesStatement. Returns [] for the
 * no_price / no_action branches, exactly as the panel never rendered those
 * sentences there either. `componentWordingScan.test.ts` +
 * `operationSummary.test.ts` pin both branches so a sunk sentence can never
 * silently become a deleted one.
 */
export function buildSummaryFooterItems(response: AdviceResponse, barsPresentation: BarsPresentation): string[] {
  const model = buildOperationSummary(response);
  // CEO 第二次裁定 2026-09-06（推翻風控 A+1～A+3）：notComparableNote、
  // asOfStatement 亦下沉；順序沿用面板原本的呈現順序。
  //
  // 一眼一句實作規格 §2.3（R2）: `candidateEvidenceNotice` moved BACK out of
  // this footer and into the panel's main view (常駐一行, text-xs
  // neutral-400) — the panel now renders it itself, exactly once, so it is
  // deliberately dropped from this list rather than rendered twice.
  if (model.kind === "candidate") {
    // ADR-delta F-1 W-15: the coverage percentage is not shown while the shared daily-bar verdict is "unusable";
    // ADR-0045 F-3: the same hiding with the gap wording while it is "gap". The variant is required (X-4).
    const coverage = pickCandidateCoverage(barsPresentation, model.coverageStatement);
    return [model.notComparableNote, coverage, model.required.asOfStatement, model.required.rulesStatement];
  }
  if (model.kind === "held") return [model.required.asOfStatement, model.required.rulesStatement];
  return [];
}
