import { HELD_ACTION_LABELS } from "./adviceWording";
import { formatPercent } from "./format";
import {
  buildLimitsDoNotChangeActionNotice,
  buildMultiViolationLine,
  buildMultiViolationTitle,
  buildNotEvaluableLimitsNotice,
  buildSingleViolationLine,
} from "./riskRemediationWording";
import type { AdviceCard, CardAction, LimitCheck } from "./types";

/**
 * View model for the decision card's limit block (risk remediation items 2-V,
 * 2-M, 2-R, 2-O and the lifted blocked-add sentence; constraints C-5, C-6).
 *
 * Pure: no React, no side effects, so every display condition is unit-tested
 * without a DOM. 風控 2026-10-26 定稿；失效條件 T1、T9.
 *
 * C-5 as revised: the block is shown for the decision card kinds `held`,
 * `candidate` and `no_action` (the insufficient-data card); `no_price` never
 * gets one. 2-R and the blocked-add sentence stay `held` only, so `no_action`
 * yields 2-V / 2-M and 2-O only.
 * 風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1
 *
 * Cap 5 (`kelly_fraction`) and these lists — 風控 2026-10-26
 * `第1條上限下修審查` D-4, which revises C-5 for the Kelly sunset (plan D):
 * - 2-V / 2-M / 2-R exclude cap 5 **by its status**, never by its id. During
 *   the sunset cap 5 can still be `violated` and still blocks an add
 *   (`engine.py`'s blocked notice names it), so it is listed like any other
 *   cap; once 5-K reports it as `disabled`, it drops out on its own because
 *   only `violated` checks enter these lists. Batch two must keep it that way
 *   and not reintroduce an id filter here.
 * - 2-O keeps excluding cap 5 by id in both periods: its inputs are frozen, so
 *   「無法評估」 there leaves the user nothing to act on. RC-1390 badge-remapped
 *   cap 5 passed is likewise excluded from 2-O (RC-1401).
 * - 2-O counts the union of two sets, each limit at most once: (a) every limit
 *   other than cap 5 whose status is `not_evaluable`; (b) while the daily-bar
 *   verdict is unusable (the `barsUnusable` argument), cap 4 in any status other
 *   than `violated`, because the limits list shows it as 「無法評估」 then. A
 *   `violated` cap 4 still goes through 2-V / 2-M and is never counted by 2-O.
 *   風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10
 */

/** The limit id 2-O keeps out of its count (C-5, D-4). 風控 2026-10-26 定稿；失效條件 T1 */
const NOT_EVALUABLE_EXCLUDED_LIMIT_ID = "kelly_fraction";

/**
 * Held actions on which the 2-R sentence may appear: `hold` only. add, reduce, take_profit, stop_loss and
 * insufficient_data never show it (on the sell side the sentence is empty or clashes with the quantity range).
 * 風控 2026-10-26 裁定修訂 C-6；失效條件 T1、T9
 */
const NOTICE_ACTIONS: readonly CardAction[] = ["hold"];

export interface LimitNotices {
  /** 2-M title; null when there are 0 or 1 violated limits (1 uses 2-V, which has no title). */
  violationTitle: string | null;
  /** One line for 2-V, one per limit for 2-M, empty when nothing is violated. */
  violationLines: string[];
  /** The backend's own blocked-add sentences, verbatim; held only, empty otherwise. */
  blockedNotices: string[];
  /** 2-R; null unless every C-6 condition holds. */
  actionNotice: string | null;
  /**
   * 2-O; null when no limit other than cap 5 is not_evaluable and, while the daily bars are unusable, cap 4 is
   * violated or absent (a non-violated cap 4 counts then, as the limits list shows it as not evaluable).
   * 風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10
   */
  notEvaluableNotice: string | null;
  /** True when anything above is non-empty (the caller renders nothing otherwise). */
  hasAny: boolean;
}

/** The limit's name without its trailing 「上限」 (C-5: short name). */
export function limitShortName(name: string): string {
  return name.replace(/上限$/, "");
}

/**
 * ADR-delta F-1: cap 4 (the one sized by recent volatility, ATR) is identified
 * by the backend's fixed limit id (`LIMIT_IDS` in
 * `apps/stock-desk/backend/app/advice/limits.py`: "per_trade_loss", the fourth
 * entry; `PRICE_INPUT_LIMIT_IDS` there holds only this id), never by its wording
 * or its position in the list. Keep in step with that tuple by hand. Shared by
 * the limits list row and the decision card's violation sentence.
 */
export const VOLATILITY_CAP_ID = "per_trade_loss";

function describe(limit: LimitCheck, hideNumbers: boolean): {
  index: number;
  shortName: string;
  observed: string | null;
  threshold: string | null;
} {
  // 風控 2026-11-30 RC-960；失效條件：cap 4 的 observed 不再依日線/ATR 計算，或 unusable 判定邏輯變更
  // While the daily-bar verdict is unusable, cap 4's figures (computed from the same ATR) are withheld: passing
  // null makes the approved wording builders take their no-number branch. Identified by id only.
  const complete = !hideNumbers && limit.observed !== null && limit.threshold !== null;
  return {
    index: limit.index,
    shortName: limitShortName(limit.name),
    observed: complete ? formatPercent(limit.observed) : null,
    threshold: complete ? formatPercent(limit.threshold) : null,
  };
}

export function buildLimitNotices(
  card: AdviceCard,
  // The decision card's `model.kind`, passed through unchanged (never converted). `no_price` is not accepted.
  // 風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1
  kind: "held" | "candidate" | "no_action",
  barsUnusable = false,
): LimitNotices {
  const hides = (limit: LimitCheck): boolean => barsUnusable && limit.id === VOLATILITY_CAP_ID;
  // D-4: by status only; a disabled cap (5-K) is never `violated`.
  const violated = card.limits_check.filter((limit) => limit.status === "violated");
  // 風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10
  // Single filter, so a limit matching both clauses is counted once. Clause (b): the list marks cap 4 as not
  // evaluable in every status but `violated` while the bars are unusable; keep the two classifications in step.
  const notEvaluable = card.limits_check.filter(
    (limit) =>
      (limit.id !== NOT_EVALUABLE_EXCLUDED_LIMIT_ID && limit.status === "not_evaluable") ||
      (barsUnusable && limit.id === VOLATILITY_CAP_ID && limit.status !== "violated"),
  );

  let violationTitle: string | null = null;
  let violationLines: string[] = [];
  if (violated.length === 1) {
    const only = describe(violated[0]!, hides(violated[0]!));
    violationLines = [buildSingleViolationLine(only.index, only.shortName, only.observed, only.threshold)];
  } else if (violated.length >= 2) {
    violationTitle = buildMultiViolationTitle(violated.length);
    violationLines = violated.map((limit) => {
      const d = describe(limit, hides(limit));
      return buildMultiViolationLine(d.index, d.shortName, d.observed, d.threshold);
    });
  }

  const blockedNotices = kind === "held" ? [...card.blocked_notices] : [];

  const actionNotice =
    kind === "held" && violated.length > 0 && NOTICE_ACTIONS.includes(card.action)
      ? buildLimitsDoNotChangeActionNotice(HELD_ACTION_LABELS[card.action])
      : null;

  const notEvaluableNotice =
    notEvaluable.length > 0
      ? buildNotEvaluableLimitsNotice(notEvaluable.length, violated.length > 0)
      : null;

  return {
    violationTitle,
    violationLines,
    blockedNotices,
    actionNotice,
    notEvaluableNotice,
    hasAny:
      violationLines.length > 0 ||
      blockedNotices.length > 0 ||
      actionNotice !== null ||
      notEvaluableNotice !== null,
  };
}
