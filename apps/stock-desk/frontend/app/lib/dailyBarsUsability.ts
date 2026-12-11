import type { Bar, Market } from "./types";

/**
 * RC-767 / RC-764 / ADR-0045 (F-2, F-3): ONE shared verdict on whether a daily-bar
 * series can be used at all. The key-levels calculation, the technical-analysis
 * section, the decision card and the entry conditions must all read this same
 * result instead of re-deriving it; the page evaluates it exactly once (X-2).
 *
 * Evaluation order (ADR-0045 1.2): zero bars -> "empty"; otherwise the V rules
 * are applied to the WHOLE batch, and any violation makes it "unusable". Bad
 * bars are never dropped to compute on the remainder. Only when the V rules
 * pass, and only for a market where the G rule applies (`isGapRuleApplicable`),
 * the G rule scans the batch: any suspected pair makes it "gap"; otherwise
 * "usable". V therefore always wins over G.
 *
 * Consumers must switch exhaustively on `status` (with a `never` check) and
 * treat an unknown value like "unusable". The entry gate deliberately uses an
 * allow-list: only an explicit "usable" opens it; "unusable", "empty", "gap",
 * `null`, `undefined` and any status added in the future keep it shut.
 *
 * The "gap" member carries the non-empty, read-only list of suspected pairs
 * (ADR-0045 1.1; F-3 T-1), ordered by the later bar's date ascending. It is
 * the presentation input of `{d}`, `{x}` and `{k}`, which every consumer takes
 * from `summarizeSuspectedGaps` and never computes on its own (X-14). The other
 * members carry nothing but `status`. The list is plain data (no bigint), so a
 * verdict can always be `JSON.stringify`-ed.
 */
export interface SuspectedGap {
  /** Date of the earlier bar of the pair (as given). */
  readonly previousDate: string;
  /** Date of the later bar of the pair (as given): the `{d}` of the wording. */
  readonly date: string;
  /** Observed change of the raw close, in percent, e.g. -51.2 (display only, never used to decide). */
  readonly changePct: number;
}

export type DailyBarsUsability =
  | { status: "usable" }
  | { status: "unusable" }
  | { status: "empty" }
  | { status: "gap"; readonly suspects: readonly [SuspectedGap, ...SuspectedGap[]] };

/**
 * How the page presents the verdict to the advice-side components: `null` = unchanged presentation,
 * "unusable" = the F-1 replaced presentation (an unknown status counts), "gap" = the same hiding with the
 * gap wording. Derived once in `page.tsx` by an exhaustive switch; those components read only this value.
 */
export type BarsPresentation = "unusable" | "gap" | null;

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

/* ---------- G rule (ADR-0045 1.4, TW only; G-3 transitional frontend version) ---------- */

/**
 * G-1: c = 10% + 1%, strictly greater. Whole percentage points, defined here on purpose; the test cross-pins
 * them against ADR-0016 F7 and `sectors/definition.py` (`daily_price_limit`, `daily_price_limit_tolerance`).
 */
export const GAP_DAILY_LIMIT_PERCENT = 10;
export const GAP_TOLERANCE_PERCENT = 1;
export const GAP_THRESHOLD_PERCENT = GAP_DAILY_LIMIT_PERCENT + GAP_TOLERANCE_PERCENT;

/**
 * The ONLY test of whether the G rule applies (G-5, X-6): the verdict, W-2, W-22 and the page all call this
 * and nobody else compares the market. Never take it from an optional prop.
 */
export function isGapRuleApplicable(market: Market): boolean {
  return market === "TW";
}

/**
 * Exact syntax of a close string (module private): plain decimal, trailing zeros and `str(Decimal)`'s
 * scientific forms. The mantissa takes no sign (negatives are stopped by V-2 before the G scan).
 */
const EXACT_CLOSE = /^(\d+)(?:\.(\d+))?(?:[eE]([-+]?\d+))?$/;

interface ScaledClose {
  /** Integer digits followed by fraction digits. */
  readonly digits: string;
  /** Power of ten applied to `digits`. */
  readonly exp: number;
}

/** Splits a close string into digits and exponent without any floating point; null = outside the syntax. */
function scaleClose(raw: unknown): ScaledClose | null {
  if (typeof raw !== "string") return null;
  const m = EXACT_CLOSE.exec(raw);
  if (m === null) return null;
  const fraction = m[2] ?? "";
  const written = Number(m[3] ?? "0");
  if (!Number.isSafeInteger(written)) return null;
  const exp = written - fraction.length;
  if (!Number.isSafeInteger(exp)) return null;
  return { digits: (m[1] ?? "") + fraction, exp };
}

/**
 * G-2: |P(d) - P(d-)| * 100 > 11 * P(d-), strictly greater, for one adjacent pair of raw closes (G-3, g = 1).
 * Both closes in the exact syntax: scaled integers via `BigInt(<string>)`, no floating point anywhere.
 * Otherwise (contract-external value; unreachable for a real API response) ONLY THIS PAIR falls back to the
 * same formula in floating point with the same `parsePrice` the V rules use, so the runtime stays defined.
 */
function pairExceedsLimit(previousClose: unknown, close: unknown): boolean {
  const previous = scaleClose(previousClose);
  const current = scaleClose(close);
  if (previous !== null && current !== null) {
    const exp = Math.min(previous.exp, current.exp);
    const p0 = BigInt(previous.digits + "0".repeat(previous.exp - exp));
    const p1 = BigInt(current.digits + "0".repeat(current.exp - exp));
    const diff = p1 > p0 ? p1 - p0 : p0 - p1;
    return diff * BigInt("100") > BigInt(String(GAP_THRESHOLD_PERCENT)) * p0;
  }
  const p = parsePrice(previousClose);
  const c = parsePrice(close);
  return Math.abs(c - p) * 100 > GAP_THRESHOLD_PERCENT * p;
}

/**
 * The ONLY G scan: every adjacent pair of the batch whose raw closes differ by more than the limit, ordered by
 * the later bar's date (the batch is strictly ascending once V-5 passed). Runs only after `listBarsViolations`
 * is empty, so every close here already passed V-1 and V-2 and is not re-checked.
 */
function listSuspectedGaps(bars: readonly Bar[]): readonly SuspectedGap[] {
  const out: SuspectedGap[] = [];
  for (let i = 1; i < bars.length; i += 1) {
    const previous = bars[i - 1]!;
    const current = bars[i]!;
    if (pairExceedsLimit(previous.close, current.close)) {
      const p = parsePrice(previous.close);
      out.push({
        previousDate: previous.date,
        date: current.date,
        changePct: ((parsePrice(current.close) - p) / p) * 100,
      });
    }
  }
  return out;
}

/**
 * `{k}`, `{d}` and `{x}` of the suspected-gap wording (X-14): the count is the list length, the date and the
 * observed change are those of the latest pair. W-1, W-2 and RC-763 line 1 all take them from here.
 */
export function summarizeSuspectedGaps(suspects: readonly [SuspectedGap, ...SuspectedGap[]]): {
  readonly count: number;
  readonly date: string;
  readonly changePct: number;
} {
  const latest = suspects[suspects.length - 1] ?? suspects[0];
  return { count: suspects.length, date: latest.date, changePct: latest.changePct };
}

/**
 * An empty series is "empty" (it answers nothing); callers that need "at least
 * one bar" (e.g. `computeKeyLevels`) keep their own length check.
 */
export function evaluateDailyBarsUsability(bars: readonly Bar[], market: Market): DailyBarsUsability {
  if (bars.length === 0) return { status: "empty" };
  if (listBarsViolations(bars).length > 0) return { status: "unusable" };
  if (isGapRuleApplicable(market)) {
    const [first, ...rest] = listSuspectedGaps(bars);
    if (first !== undefined) return { status: "gap", suspects: [first, ...rest] };
  }
  return { status: "usable" };
}
