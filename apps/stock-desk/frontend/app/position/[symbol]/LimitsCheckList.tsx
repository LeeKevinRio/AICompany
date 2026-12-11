import type { LimitCheck } from "../../lib/types";
import { formatPercent, limitStatusLabel } from "../../lib/format";
import { riskGaugeChipClass } from "../../lib/riskGauge";
import { CAP5_SUNSET_UNRELIABLE_NOTE, cap5SunsetDisplayStatus, showsCap5SunsetNote } from "../../lib/cap1SunsetWording";
import { VOLATILITY_CAP_ID } from "../../lib/limitNotices";
import { SettingsFallbackNoticeLine } from "../../components/SettingsFallbackNoticeLine";
import type { BarsPresentation } from "../../lib/dailyBarsUsability";
import {
  VOLATILITY_CAP_GAP_LIST_NOTE,
  VOLATILITY_CAP_GAP_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
  VOLATILITY_CAP_VIOLATED_GAP_NOTE,
  VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE,
} from "../../lib/adviceWording";

// Single source of the cap 4 id lives in `limitNotices.ts` (the decision card uses the same condition).
export { VOLATILITY_CAP_ID };

/**
 * Renders every risk-budget cap (`app.advice.limits.LimitCheck`, verified
 * source) with its own status. `not_evaluable` caps are shown with the same
 * prominence as `passed`/`violated` ones and always carry their `detail`
 * reason — this list must never collapse to "全部通過" when some caps
 * could not actually be checked (risk-compliance requirement).
 */
export function LimitsCheckList({
  limits,
  cap1MigrationNotice = null,
  settingsFallbackNotice = null,
  barsPresentation,
}: {
  limits: LimitCheck[];
  /**
   * ADR-delta F-1 / ADR-0045 F-3: how the page's ONE shared daily-bar verdict is presented. "unusable" and
   * "gap" are classified the same way (P-1, supplement 4.4): cap 4's status then reads 「無法評估」 (never
   * 「通過」) with its own note (the unusable or the gap wording); when no item carries `VOLATILITY_CAP_ID`
   * the whole list carries the list-level note (fail-closed). `null` = today's output, byte for byte.
   * Required, no default.
   */
  barsPresentation: BarsPresentation;
  /**
   * `AdviceResponse.settings_fallback_notice` (ADR-0032 N-1／N-2／N-3), the
   * backend's verbatim: list level, above every cap. `null` = none.
   */
  settingsFallbackNotice?: string | null;
  /**
   * The S2 sentence (CEO #63) for cap 1, the backend's verbatim
   * (`AdviceResponse.cap1_migration_notice`) — the same one the risk gauge's
   * cap-1 row shows (#2', S1, I-2). `null` = none.
   */
  cap1MigrationNotice?: string | null;
}) {
  const cap4Identified = limits.some((limit) => limit.id === VOLATILITY_CAP_ID);
  const barsHidden = barsPresentation !== null;
  const isGap = barsPresentation === "gap";
  return (
    <>
      <SettingsFallbackNoticeLine text={settingsFallbackNotice} className="mb-2" />
      <ul className="space-y-2">
        {limits.map((limit) => {
          const cap4Unusable = barsHidden && limit.id === VOLATILITY_CAP_ID;
          // RC-949: a backend "violated" is never overwritten; it keeps its status chip and gets W-14c.
          const cap4Violated = cap4Unusable && limit.status === "violated";
          const cap4NotEvaluable = cap4Unusable && !cap4Violated;
          // RC-1390: a sunset cap 5 `passed` reads 「無法評估」, like cap 4 above; violated is untouched.
          const chipStatus = cap4NotEvaluable ? "not_evaluable" : cap5SunsetDisplayStatus(limit.id, limit.status);
          return (
          <li
            key={limit.id}
            className="rounded-md border border-neutral-800 p-3 text-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-neutral-100">
                第 {limit.index} 條・{limit.name}
              </span>
              <span
                className={`inline-flex items-center justify-center rounded-md border px-2 py-0.5 text-xs font-semibold ${riskGaugeChipClass(chipStatus)}`}
              >
                {/* F-1: a cap 4 row that cannot be judged shows the existing not-evaluable status, never 「通過」. */}
                {limitStatusLabel(chipStatus)}
              </span>
            </div>
            {cap4Unusable ? (
              // W-14a (not evaluable) or W-14c (violated) right after the status chip, inside this row. The
              // row's name stays; the verdict text and the observed value below are withheld because they
              // were computed from the same unusable bars (RC-948).
              <p className="mt-1 text-neutral-400">
                {cap4Violated
                  ? isGap
                    ? VOLATILITY_CAP_VIOLATED_GAP_NOTE
                    : VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE
                  : isGap
                    ? VOLATILITY_CAP_GAP_NOTE
                    : VOLATILITY_CAP_UNUSABLE_BARS_NOTE}
              </p>
            ) : (
              <p className="mt-1 text-neutral-400">{limit.detail}</p>
            )}
            {/* Plan D sunset (日落期間字面表, required): after cap 5's detail. */}
            {showsCap5SunsetNote(limit.id, limit.status) && (
              <p className="mt-1 text-neutral-400">{CAP5_SUNSET_UNRELIABLE_NOTE}</p>
            )}
            {!cap4Unusable && (
              <p className="mt-1 text-xs text-neutral-400">
                觀察值：{formatPercent(limit.observed)}　上限：{formatPercent(limit.threshold)}
              </p>
            )}
            {/* #2' / S1, S1' (I-2): under the 觀察值／上限 line, cap 1 only.
                同位原則：隨第 1 條狀態走 — it stays in the same <li> as cap 1's
                status chip, never in a nested <details>, no truncation
                (風控 2026-10-26 四項裁定 第三節).
                F-i: if cap 1's status chip, its blocked notice or any cap-1
                「已違反」 reaches the position page's main view, or the advice
                card stops being collapsed, this sentence moves with cap 1's
                status and goes back to risk-compliance. */}
            {limit.index === 1 && cap1MigrationNotice !== null && (
              <p className="mt-1 text-xs text-amber-300">{cap1MigrationNotice}</p>
            )}
          </li>
          );
        })}
      </ul>
      {/* W-14b: cap 4 could not be identified by id, so the list itself says what a 「通過」 may not mean. */}
      {barsHidden && !cap4Identified && (
        <p className="mt-2 text-sm text-neutral-300">
          {isGap ? VOLATILITY_CAP_GAP_LIST_NOTE : VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE}
        </p>
      )}
    </>
  );
}
