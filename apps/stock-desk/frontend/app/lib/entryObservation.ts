import type { DailyBarsUsability } from "./dailyBarsUsability";
import type { KeyLevels } from "./keyLevels";
import { rsiBand, volumeZBand } from "./indicatorBands";
import { ruleDirection } from "./ruleDirection";
import type { AdviceCard, SignalsPayload } from "./types";

/**
 * 進場觀察條件 (CEO 需求 2026-09-06「進場點的觀察」; PRD
 * `work/stock-desk-進場觀察條件-PRD.md`): six FIXED observation conditions,
 * each evaluated to a tri-state — met / unmet / unavailable — from data the
 * position page already holds (KeyLevels from bars, the signals payload, the
 * advice card). Nothing here is a signal or an instruction: the thresholds
 * are this panel's own textbook constants (same nature as the −8% stop and
 * the 30/70 RSI bands), the count of met conditions is a count and nothing
 * more, and every observed value travels with its verdict so the UI can print
 * the number next to the word.
 *
 * `unavailable` is never folded into `unmet`: a condition the data cannot
 * answer stays visibly undecided (same posture as the 「—」 rule elsewhere).
 */

export type ConditionStatus = "met" | "unmet" | "unavailable";

export type ConditionId = "range" | "trend" | "pullback" | "momentum" | "volume" | "rules";

export const ENTRY_CONDITION_IDS: readonly ConditionId[] = ["range", "trend", "pullback", "momentum", "volume", "rules"];

/** Threshold constants — printed on the page beside each condition, so keep them here as the single source. */
export const ENTRY_RANGE_MAX_PCT = 70;
export const ENTRY_PULLBACK_MAX_ABS_PCT = 3;

export interface ConditionResult {
  readonly id: ConditionId;
  readonly status: ConditionStatus;
  /**
   * The number(s) the verdict was read from, already formatted for display by
   * the caller's formatter; `null` when unavailable. Kept as raw numbers here
   * so tests can assert on values, not strings.
   */
  readonly observed: number | null;
  /** A second observed number where the condition compares two (close vs MA60). */
  readonly reference: number | null;
}

export interface EntryObservation {
  readonly conditions: readonly ConditionResult[];
  readonly metCount: number;
  readonly unmetCount: number;
  readonly unavailableCount: number;
  /** True when every condition is unavailable — the UI shows its no-data sentence instead of a count. */
  readonly allUnavailable: boolean;
  /** MA20 ±3% band, or null when MA20 is unavailable (the ladder then marks nothing). */
  readonly observationBand: { readonly low: number; readonly high: number } | null;
}

function fin(n: number | null | undefined): number | null {
  return typeof n === "number" && Number.isFinite(n) ? n : null;
}

/**
 * RC-862 / ADR-0045 (F-2): the ONE fail-closed gate for the conditions that
 * read backend payloads (momentum, volume and rules) instead of the
 * client-side key levels. It only reads the shared verdict from
 * `evaluateDailyBarsUsability` (handed in by the page, never recomputed here).
 * It is deliberately an allow-list: only an explicit "usable" opens it.
 * "unusable", "empty", "gap", a missing verdict (`null`: bars not loaded, error,
 * not `ok`), `undefined` and any status added in the future (default branch)
 * all keep it shut. Zero bars is its own verdict ("empty"), so no key-levels
 * detour is needed. "gap" is shut by ADR-0045 section 3 on its own (ADR-0045
 * section 4 (c)): it is NOT decided as a side effect of `computeKeyLevels`
 * returning null, and it is the reason every rules, momentum and volume
 * result is "unavailable" with `observed` and `reference` null (RC-862 (g)
 * flipped for "gap"). The shut-gate guard further down stays even once the
 * backend applies the same verdict (ADR-0045 section 4 (f)). No bar values are scanned here and no backend status is
 * consulted: backend statuses may only make a result stricter, never replace
 * this gate.
 */
function isBarsGateOpen(usability: DailyBarsUsability | null | undefined): boolean {
  if (usability === null || usability === undefined) return false;
  switch (usability.status) {
    case "usable":
      return true;
    case "unusable":
    case "empty":
    case "gap":
      return false;
    default: {
      const unknownStatus: never = usability;
      void unknownStatus;
      return false;
    }
  }
}

function rangeCondition(levels: KeyLevels | null): ConditionResult {
  const pct = fin(levels?.rangePositionPct);
  if (pct === null) return { id: "range", status: "unavailable", observed: null, reference: null };
  // Same epsilon posture as the pullback condition: an exact 70.00% is met.
  return { id: "range", status: pct <= ENTRY_RANGE_MAX_PCT + 1e-9 ? "met" : "unmet", observed: pct, reference: null };
}

function trendCondition(levels: KeyLevels | null): ConditionResult {
  const close = fin(levels?.close);
  const ma60 = fin(levels?.ma60);
  if (close === null || ma60 === null) return { id: "trend", status: "unavailable", observed: null, reference: null };
  return { id: "trend", status: close > ma60 ? "met" : "unmet", observed: close, reference: ma60 };
}

function pullbackCondition(levels: KeyLevels | null): ConditionResult {
  const close = fin(levels?.close);
  const ma20 = fin(levels?.ma20);
  if (close === null || ma20 === null || ma20 <= 0) {
    return { id: "pullback", status: "unavailable", observed: null, reference: null };
  }
  const distPct = (close / ma20 - 1) * 100;
  return {
    id: "pullback",
    // Tiny epsilon so an exact ±3.00% (103/100) is not tipped over by binary rounding.
    status: Math.abs(distPct) <= ENTRY_PULLBACK_MAX_ABS_PCT + 1e-9 ? "met" : "unmet",
    observed: distPct,
    reference: ma20,
  };
}

/**
 * RC-862: unavailable whenever the shared daily-bar gate is shut. The RSI the
 * backend returns is computed from the same batch, bad bars included, and its
 * `status` stays "ok" on them, so a number would be printed beside bars the
 * page itself calls unusable.
 */
function momentumCondition(signals: SignalsPayload | null, barsGateOpen: boolean): ConditionResult {
  if (!barsGateOpen) return { id: "momentum", status: "unavailable", observed: null, reference: null };
  const rsiResult = signals?.technical?.rsi;
  const rsi = rsiResult && rsiResult.status === "ok" ? fin(rsiResult.last.rsi) : null;
  const band = rsiBand(rsi);
  if (band === null) return { id: "momentum", status: "unavailable", observed: null, reference: null };
  return { id: "momentum", status: band === "mid" ? "met" : "unmet", observed: rsi, reference: null };
}

/** RC-862: same gate as `momentumCondition`; the volume z-score is also computed from the unfiltered batch. */
function volumeCondition(signals: SignalsPayload | null, barsGateOpen: boolean): ConditionResult {
  if (!barsGateOpen) return { id: "volume", status: "unavailable", observed: null, reference: null };
  const vz = signals?.technical?.volume_zscore;
  const z = vz && vz.status === "ok" ? fin(vz.last.zscore) : null;
  const band = volumeZBand(z);
  if (band === null) return { id: "volume", status: "unavailable", observed: null, reference: null };
  return { id: "volume", status: band === "mid" ? "met" : "unmet", observed: z, reference: null };
}

/**
 * "No defensive-direction rule matched this time." Direction per rule is read
 * back from the card's own `direction_weights` (never re-derived); a matched
 * rule whose action the card does not list is counted as unknown and makes
 * the condition unavailable rather than silently met.
 *
 * RC-862: when the daily bars cannot be used (any bad bar anywhere in the
 * batch, bars not loaded, or zero bars) the condition is ALWAYS unavailable,
 * whatever `held` is and even when `matched_rules` is empty. The backend
 * builds the advice card from the whole batch including bad bars and only
 * refuses when the latest close is bad, so a held position with no defensive
 * hit would otherwise read "met" (reassuring) on data the page itself calls
 * unusable. This gate stays even if the backend later rejects bad batches
 * (RC-865 point 1).
 */
function rulesCondition(advice: AdviceCard | null, held: boolean | null, barsGateOpen: boolean): ConditionResult {
  if (!barsGateOpen) return { id: "rules", status: "unavailable", observed: null, reference: null };
  // 風控 RED-1 路徑 (a): in candidate mode (not held, or holding status
  // undetermined) the position-dependent defensive rules are skipped by the
  // engine, which would bias this condition towards "met" exactly for the
  // reader who is considering an entry — so it is undecidable here, never met.
  if (!advice || held !== true) return { id: "rules", status: "unavailable", observed: null, reference: null };
  let defensive = 0;
  for (const rule of advice.matched_rules) {
    const direction = ruleDirection(advice, rule.action);
    if (direction === null) return { id: "rules", status: "unavailable", observed: null, reference: null };
    if (direction === "defensive") defensive += 1;
  }
  return { id: "rules", status: defensive === 0 ? "met" : "unmet", observed: defensive, reference: null };
}

export function evaluateEntryObservation(
  levels: KeyLevels | null,
  signals: SignalsPayload | null,
  advice: AdviceCard | null,
  /** `AdviceResponse.held`; `null` while the holding status is undetermined. */
  held: boolean | null,
  /**
   * The shared verdict from `evaluateDailyBarsUsability`, computed once by the
   * page; `null` when the bars did not load as an `ok` envelope. Required (no
   * default) so a caller can never fall back to "usable" by omission.
   */
  barsUsability: DailyBarsUsability | null,
): EntryObservation {
  const barsGateOpen = isBarsGateOpen(barsUsability);
  const conditions: ConditionResult[] = [
    rangeCondition(levels),
    trendCondition(levels),
    pullbackCondition(levels),
    momentumCondition(signals, barsGateOpen),
    volumeCondition(signals, barsGateOpen),
    rulesCondition(advice, held, barsGateOpen),
  ];
  const metCount = conditions.filter((c) => c.status === "met").length;
  const unmetCount = conditions.filter((c) => c.status === "unmet").length;
  const unavailableCount = conditions.length - metCount - unmetCount;
  const ma20 = fin(levels?.ma20);
  const observationBand =
    ma20 !== null && ma20 > 0
      ? { low: ma20 * (1 - ENTRY_PULLBACK_MAX_ABS_PCT / 100), high: ma20 * (1 + ENTRY_PULLBACK_MAX_ABS_PCT / 100) }
      : null;
  return {
    conditions,
    metCount,
    unmetCount,
    unavailableCount,
    allUnavailable: unavailableCount === conditions.length,
    observationBand,
  };
}

/**
 * Whether the six conditions must wait instead of being counted.
 *
 * The three payloads (bars, signals, advice) are separate queries that land at
 * different times — on a cold backend `/api/signals` also fetches the benchmark
 * index and routinely arrives seconds after `/api/bars`. A query still on its
 * first load has no `data`, so `evaluateEntryObservation` would read it as
 * "unavailable" and the panel would print a count ("6 條中成立 3 條，其中 2 條
 * 無法判定") that is not a property of the data at all but of the arrival
 * order, and that flips once the slow query lands. Undecidable must mean "the
 * data cannot answer", never "the answer has not arrived yet".
 *
 * `isPending` is React Query's "no data yet" state, which also covers the
 * retry window of a first load. A settled query (success, or error after its
 * retries) is not pending: its data is final for this page view and a
 * condition it cannot answer is genuinely undecidable. A background refetch
 * of already-loaded data is not pending either, so the count never blinks.
 */
export function isEntryObservationPending(
  queries: readonly { readonly isPending: boolean }[],
): boolean {
  return queries.some((query) => query.isPending);
}

/** Whether a price sits inside the MA20 ±3% band (used by the ladder's 觀察區 marking). */
export function isInObservationBand(price: number, band: EntryObservation["observationBand"]): boolean {
  return band !== null && price >= band.low && price <= band.high;
}
