/**
 * Pure rendering-decision logic for `RiskGauge` (FR-8), split out of the
 * component so the risk-compliance-mandated invariants below can be asserted
 * with a plain unit test, without a DOM.
 *
 * Risk-compliance ruling carried forward unchanged from the previous
 * (all-`not_evaluable`) version of `RiskGauge.tsx` (commit
 * "fix: RiskGauge 對比度升級並移除 not_evaluable 空進度條"): a cap whose
 * `status` is `not_evaluable` must never draw a progress bar, not even an
 * empty (0-width) one — a bar reads as "this was measured", which is false
 * for a cap the backend could not evaluate. `shouldShowLimitBar` is the one
 * place that decision is made; every call site must go through it rather
 * than re-deriving the condition.
 */

import { cap5SunsetDisplayStatus } from "./cap1SunsetWording";
import type { BookLimitCheck, LimitStatus, SymbolDataMeta } from "./types";

/**
 * Whether one cap's row should draw a progress bar. `status` alone decides
 * the `not_evaluable` case; `threshold` is guarded separately because a
 * `null` or non-positive threshold has no denominator to draw a ratio
 * against, whatever the status says (defensive — `app/advice/book_limits.py`
 * only ever pairs a non-`not_evaluable` status with a real threshold today,
 * but this function must not assume that invariant holds forever).
 *
 * RC-1400: the status that decides is the *displayed* one. During the Kelly
 * sunset a cap 5 `passed` is badged 「無法評估」 (RC-1390), so it must draw no
 * bar either (H1); `cap5SunsetDisplayStatus` is the only place that knows
 * that, and a `violated` cap 5 is unchanged (RC-1393). Hence `limitId`.
 */
export function shouldShowLimitBar(limitId: string, status: LimitStatus, threshold: number | null): boolean {
  return (
    status !== "not_evaluable" &&
    cap5SunsetDisplayStatus(limitId, status) !== "not_evaluable" &&
    threshold !== null &&
    threshold > 0
  );
}

/**
 * `observed / threshold` as a 0-100 percentage, clamped to the track's
 * range. A violated cap (`observed` past `threshold`) still draws a full
 * bar rather than overflowing the track; a negative `observed` (not
 * expected from any current cap, but not excluded by the type) floors at 0.
 */
export function limitBarWidthPercent(observed: number | null, threshold: number | null): number {
  if (observed === null || threshold === null || threshold <= 0) return 0;
  return Math.min(100, Math.max(0, (observed / threshold) * 100));
}

/** What `LimitGaugeItem` needs to decide, computed once per cap. */
export interface LimitGaugeViewModel {
  showBar: boolean;
  barWidthPercent: number;
  hasExcluded: boolean;
  excludedCount: number;
}

export function buildLimitGaugeViewModel(check: BookLimitCheck): LimitGaugeViewModel {
  const showBar = shouldShowLimitBar(check.limit_id, check.status, check.threshold);
  return {
    showBar,
    barWidthPercent: showBar ? limitBarWidthPercent(check.observed, check.threshold) : 0,
    hasExcluded: check.excluded.length > 0,
    excludedCount: check.excluded.length,
  };
}

/**
 * FR-8 風控快審附帶條件（work/reviews/股數區間文案裁決.md，2026-08-09）：the
 * sources block's summary line must carry a warning whenever any source is
 * not `fresh`.
 *
 * 2026-09-19 H5 取代 2026-08-09「非 fresh 時 details 預設展開」條件，改為主
 * 視圖保留新鮮度半句（`work/stock-desk-一眼一句-實作規格.md` §3.2）：
 * `RiskGauge` 的共用 `<details>` 不再因任一 source 非 fresh 而自動展開，改成
 * summary 右側常駐附一句「其中 N 檔非即時」，使用者不用展開就看得到警示訊號。
 * `allFresh`/`staleCount` 仍是這句半句的唯一資料來源；原本的 `defaultOpen`
 * 欄位已無任何消費者，移除。
 */
export interface SourcesSummaryViewModel {
  allFresh: boolean;
  staleCount: number;
}

export function buildSourcesSummaryViewModel(sources: SymbolDataMeta[]): SourcesSummaryViewModel {
  const staleCount = sources.filter((source) => source.data.status !== "fresh").length;
  const allFresh = staleCount === 0;
  return { allFresh, staleCount };
}

/**
 * H2 status-chip colour upgrade (首頁「一眼一句」簡化，
 * `work/stock-desk-一眼一句-視覺規範.md` B.3): a translucent-background chip.
 * Since 2026-10-03 (home reflow spec §14 G4) this is the single chip palette
 * for limit status: the position page `LimitsCheckList.tsx` uses it too, and
 * the old plain-text `limitStatusColorClass` was removed from `format.ts`.
 *
 * Home reflow, phase 1 (CEO 2026-10-03; `work/stock-desk-首頁重排-視覺規範-
 * 2026-10-03.md` §5.2): "passed / violated" no longer uses red/green. Taiwan
 * convention is red-up green-down for P&L, so two colour semantics would clash
 * and colour-blind users could not tell them apart. Now: quiet "passed" (grey
 * outline), loud "violated" (solid orange); red/green is reserved for P&L
 * figures. Wording unchanged, classes only; the ✓ ✕ ？ glyphs would be new
 * visible characters and were dropped (art-lead 2026-10-03: the text label is
 * already the strongest non-colour cue).
 */
const RISK_GAUGE_CHIP_CLASS: Record<LimitStatus, string> = {
  passed: "border-neutral-600 bg-transparent text-neutral-300",
  violated: "border-orange-400 bg-orange-400 font-semibold text-neutral-950",
  not_evaluable: "border-dashed border-amber-700 bg-amber-950/40 text-amber-300",
};

/**
 * Progress-bar fill (首頁重排第一階段, art-lead 2026-10-03 §5.2): the same
 * non-red/green pairing as the chip — quiet grey while within the cap, solid
 * orange once violated. `not_evaluable` never draws a bar (H1), so it has no
 * entry; the neutral fallback is only for type completeness.
 */
export function riskGaugeBarFillClass(status: LimitStatus): string {
  return status === "violated" ? "bg-orange-400" : "bg-neutral-400";
}

export function riskGaugeChipClass(status: LimitStatus): string {
  return RISK_GAUGE_CHIP_CLASS[status];
}
