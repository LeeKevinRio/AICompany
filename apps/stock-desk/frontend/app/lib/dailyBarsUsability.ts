import type { Bar } from "./types";

/**
 * RC-767 / RC-764 / ADR-0045 (F-2): ONE shared verdict on whether a daily-bar
 * series can be used at all. The key-levels calculation, the technical-analysis
 * section, the decision card and the entry conditions must all read this same
 * result instead of re-deriving it.
 *
 * Evaluation order (ADR-0045 1.2): zero bars -> "empty"; otherwise the V rules
 * are applied to the WHOLE batch, and any violation makes it "unusable". Bad
 * bars are never dropped to compute on the remainder.
 *
 * Consumers must switch exhaustively on `status` (with a `never` check) and
 * treat an unknown value like "unusable". The entry gate deliberately uses an
 * allow-list: only an explicit "usable" opens it; "unusable", "empty", `null`,
 * `undefined` and any status added in the future keep it shut. The "gap" state
 * is not part of this verdict version.
 */
export type DailyBarsUsability = { status: "usable" } | { status: "unusable" } | { status: "empty" };

/** Verdict rule-set version (ADR-0045 1.5). Loosening a rule requires a new version. */
export const BARS_VERDICT_VERSION = "bars-verdict-v1";

export type BarsViolationCode = "V-1" | "V-2" | "V-3" | "V-4" | "V-5";
export type BarsViolationField = "open" | "high" | "low" | "close" | "volume" | "date";
export interface BarsViolation {
  readonly date: string;
  readonly field: BarsViolationField;
  readonly code: BarsViolationCode;
}

/**
 * RC-764 (final wording, risk-approved): shown once, in place of the chart,
 * indicator chips, one-line conclusion, indicator cards and the bar-count
 * line. Its leading clause must stay identical to the prefix of
 * `KEY_LEVELS_NO_DATA_STATEMENT` (RC-770 locks this in a test).
 */
export const TECHNICAL_SECTION_NO_DATA_STATEMENT =
  "目前沒有可用的日線資料，技術分析區的圖表與指標不顯示。";

const PRICE_FIELDS = ["open", "high", "low", "close"] as const;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Same parse as `computeKeyLevels` (parseFloat). */
function parsePrice(raw: unknown): number {
  return Number.parseFloat(raw as string);
}

function isWellFormedDate(date: unknown): date is string {
  return typeof date === "string" && ISO_DATE.test(date);
}

/**
 * Every V-rule violation of the batch (bars-verdict-v1), one entry per
 * (bar, code, field), ordered by bar index, then code, then field. This is the
 * ONLY scan of the V rules; `evaluateDailyBarsUsability` is derived from it.
 * Only this module may call it.
 *
 * V-1: price is a finite number. V-2: price > 0 (only when V-1 passed).
 * V-3: high >= low, open and close within [low, high] (only when all four
 * prices passed V-1; equality passes). V-4: volume is a finite integer >= 0.
 * V-5: date is a fixed-width YYYY-MM-DD string and strictly increasing; the
 * dates are compared as strings, never parsed.
 */
export function listBarsViolations(bars: readonly Bar[]): readonly BarsViolation[] {
  const out: BarsViolation[] = [];
  bars.forEach((b, i) => {
    const date = typeof b.date === "string" ? b.date : "";
    const add = (code: BarsViolationCode, field: BarsViolationField): void => {
      out.push({ date, field, code });
    };
    const nums = PRICE_FIELDS.map((f) => parsePrice(b[f]));
    const finite = nums.map((n) => Number.isFinite(n));
    PRICE_FIELDS.forEach((f, k) => {
      if (!finite[k]) add("V-1", f);
    });
    PRICE_FIELDS.forEach((f, k) => {
      if (finite[k] && nums[k]! <= 0) add("V-2", f);
    });
    if (finite.every(Boolean)) {
      const [open, high, low, close] = nums as [number, number, number, number];
      if (open < low || open > high) add("V-3", "open");
      if (high < low) add("V-3", "high");
      if (close < low || close > high) add("V-3", "close");
    }
    const volume: unknown = b.volume;
    if (!(typeof volume === "number" && Number.isInteger(volume) && volume >= 0)) add("V-4", "volume");
    if (!isWellFormedDate(b.date)) {
      add("V-5", "date");
    } else if (i > 0) {
      const prev = bars[i - 1]!.date;
      if (isWellFormedDate(prev) && b.date <= prev) add("V-5", "date");
    }
  });
  return out;
}

/**
 * An empty series is "empty" (it answers nothing); callers that need "at least
 * one bar" (e.g. `computeKeyLevels`) keep their own length check.
 */
export function evaluateDailyBarsUsability(bars: readonly Bar[]): DailyBarsUsability {
  if (bars.length === 0) return { status: "empty" };
  return listBarsViolations(bars).length > 0 ? { status: "unusable" } : { status: "usable" };
}
