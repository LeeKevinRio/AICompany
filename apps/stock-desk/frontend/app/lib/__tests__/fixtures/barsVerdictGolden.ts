/**
 * Golden fixture for the daily-bar verdict (ADR-0045 F-T6, bars-verdict-v1). Each case records the expected status and,
 * for "unusable", the complete violation list in its fixed order (bar index, then code, then field).
 *
 * Rules for this file: no price string with trailing non-numeric characters (such as "12abc"); every F-2 case judged
 * "usable" keeps adjacent closes within 11% so the gap rule (F-3) cannot change its expected result. The F-3 G cases
 * (`G_GOLDEN_CASES`) use only the two price shapes a backend `str(Decimal)` can print: plain decimals
 * (`/^\d+(\.\d+)?$/`) and scientific forms (`/^\d(\.\d+)?E[-+]\d+$/`), one string for all four prices of a bar.
 * `GOLDEN_CASES` is the F-2 cases followed by the G cases; the F-2 part keeps its content and order.
 */
import type { BarsViolation, SuspectedGap } from "../../dailyBarsUsability";
import type { Bar, Market } from "../../types";

export interface GoldenCase {
  readonly name: string;
  /** The market handed to `evaluateDailyBarsUsability` (I-2: every F-2 case is "TW"). */
  readonly market: Market;
  readonly bars: readonly Bar[];
  readonly status: "usable" | "unusable" | "empty" | "gap";
  readonly violations: readonly BarsViolation[];
  /** Only for "gap": the complete suspect list (dates compared exactly, the observed change within 1e-9). */
  readonly suspects?: readonly SuspectedGap[];
}

const BASE: Bar = {
  date: "2026-01-02",
  open: "100",
  high: "105",
  low: "95",
  close: "100",
  volume: 1000,
  currency: "TWD",
  source: "fixture",
};

/** A valid bar with the given fixed-width ISO date; `patch` may carry values of any runtime type. */
export function mk(date: string, patch: Record<string, unknown> = {}): Bar {
  return Object.assign({}, BASE, { date }, patch);
}

const D1 = "2026-01-02";
const D2 = "2026-01-05";
const D3 = "2026-01-06";

const v = (date: string, field: BarsViolation["field"], code: BarsViolation["code"]): BarsViolation => ({
  date,
  field,
  code,
});

/** The F-2 cases, unchanged except for the new `market` column (I-2: every existing case is "TW"). */
export const F2_GOLDEN_CASES: readonly GoldenCase[] = [
  { market: "TW", name: "zero bars", bars: [], status: "empty", violations: [] },
  { market: "TW", name: "one clean bar", bars: [mk(D1)], status: "usable", violations: [] },
  { market: "TW", name: "three clean bars", bars: [mk(D1), mk(D2, { close: "103" }), mk(D3, { close: "108", high: "110" })], status: "usable", violations: [] },
  {
    market: "TW",
    name: "O = H = L = C",
    bars: [mk(D1, { open: "100", high: "100", low: "100", close: "100" })],
    status: "usable",
    violations: [],
  },
  {
    market: "TW",
    name: "V-3 equality: open = low, close = high, high = low edges all pass",
    bars: [
      mk(D1, { open: "95", close: "105" }),
      mk(D2, { open: "105", close: "95" }),
      mk(D3, { open: "100", high: "100", low: "100", close: "100" }),
    ],
    status: "usable",
    violations: [],
  },
  { market: "TW", name: "volume 0 is legal", bars: [mk(D1, { volume: 0 })], status: "usable", violations: [] },
  { market: "TW", name: "V-1: open not a number", bars: [mk(D1, { open: "abc" })], status: "unusable", violations: [v(D1, "open", "V-1")] },
  { market: "TW", name: "V-1: high empty string", bars: [mk(D1, { high: "" })], status: "unusable", violations: [v(D1, "high", "V-1")] },
  { market: "TW", name: "V-1: low NaN text", bars: [mk(D1, { low: "NaN" })], status: "unusable", violations: [v(D1, "low", "V-1")] },
  { market: "TW", name: "V-1: close Infinity text", bars: [mk(D1, { close: "Infinity" })], status: "unusable", violations: [v(D1, "close", "V-1")] },
  { market: "TW", name: "V-1: price missing at runtime", bars: [mk(D1, { close: undefined })], status: "unusable", violations: [v(D1, "close", "V-1")] },
  { market: "TW", name: "V-2: low is 0 (still within [low, high])", bars: [mk(D1, { low: "0" })], status: "unusable", violations: [v(D1, "low", "V-2")] },
  {
    market: "TW",
    name: "V-2 and V-3 on open",
    bars: [mk(D1, { open: "0" })],
    status: "unusable",
    violations: [v(D1, "open", "V-2"), v(D1, "open", "V-3")],
  },
  {
    market: "TW",
    name: "V-2 and V-3 on close, negative",
    bars: [mk(D1, { close: "-1" })],
    status: "unusable",
    violations: [v(D1, "close", "V-2"), v(D1, "close", "V-3")],
  },
  { market: "TW", name: "V-3: open above high", bars: [mk(D1, { open: "106" })], status: "unusable", violations: [v(D1, "open", "V-3")] },
  { market: "TW", name: "V-3: open below low", bars: [mk(D1, { open: "94" })], status: "unusable", violations: [v(D1, "open", "V-3")] },
  { market: "TW", name: "V-3: close above high", bars: [mk(D1, { close: "106" })], status: "unusable", violations: [v(D1, "close", "V-3")] },
  { market: "TW", name: "V-3: close below low", bars: [mk(D1, { close: "94" })], status: "unusable", violations: [v(D1, "close", "V-3")] },
  {
    market: "TW",
    name: "V-3: high below low (open and close also outside)",
    bars: [mk(D1, { high: "95", low: "105" })],
    status: "unusable",
    violations: [v(D1, "open", "V-3"), v(D1, "high", "V-3"), v(D1, "close", "V-3")],
  },
  {
    market: "TW",
    name: "V-3 is skipped when any price failed V-1",
    bars: [mk(D1, { open: "abc", close: "999" })],
    status: "unusable",
    violations: [v(D1, "open", "V-1")],
  },
  { market: "TW", name: "V-4: volume missing", bars: [mk(D1, { volume: undefined })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume null", bars: [mk(D1, { volume: null })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume empty string", bars: [mk(D1, { volume: "" })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume numeric string", bars: [mk(D1, { volume: "1000" })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume NaN", bars: [mk(D1, { volume: Number.NaN })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume Infinity", bars: [mk(D1, { volume: Number.POSITIVE_INFINITY })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume 1.5", bars: [mk(D1, { volume: 1.5 })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { market: "TW", name: "V-4: volume negative", bars: [mk(D1, { volume: -1 })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  {
    market: "TW",
    name: "V-5: duplicate date (recorded on the later bar)",
    bars: [mk(D1), mk(D2), mk(D2)],
    status: "unusable",
    violations: [v(D2, "date", "V-5")],
  },
  {
    market: "TW",
    name: "V-5: descending date",
    bars: [mk(D2), mk(D1)],
    status: "unusable",
    violations: [v(D1, "date", "V-5")],
  },
  { market: "TW", name: "V-5: month and day not zero padded", bars: [mk("2026-1-5")], status: "unusable", violations: [v("2026-1-5", "date", "V-5")] },
  { market: "TW", name: "V-5: slashes", bars: [mk("2026/01/05")], status: "unusable", violations: [v("2026/01/05", "date", "V-5")] },
  { market: "TW", name: "V-5: timestamp suffix", bars: [mk("2026-01-05T00:00:00")], status: "unusable", violations: [v("2026-01-05T00:00:00", "date", "V-5")] },
  { market: "TW", name: "V-5: date missing at runtime (recorded as empty string)", bars: [mk("", { date: undefined })], status: "unusable", violations: [v("", "date", "V-5")] },
  {
    market: "TW",
    name: "V-5: no comparison against a malformed previous date",
    bars: [mk("bad"), mk(D1)],
    status: "unusable",
    violations: [v("bad", "date", "V-5")],
  },
  {
    market: "TW",
    name: "several violations on one bar are listed by code then field",
    bars: [mk(D1, { open: "abc", low: "0", volume: -1 })],
    status: "unusable",
    violations: [v(D1, "open", "V-1"), v(D1, "low", "V-2"), v(D1, "volume", "V-4")],
  },
  {
    market: "TW",
    name: "violations on several bars are listed by bar index",
    bars: [mk(D1, { volume: 1.5 }), mk(D2), mk(D2, { close: "106" }), mk(D1, { high: "" })],
    status: "unusable",
    violations: [
      v(D1, "volume", "V-4"),
      v(D2, "close", "V-3"),
      v(D2, "date", "V-5"),
      v(D1, "high", "V-1"),
      v(D1, "date", "V-5"),
    ],
  },
];

/** A bar whose open, high, low and close are the same string (so V-3 never depends on a price comparison). */
function flat(date: string, price: string, patch: Record<string, unknown> = {}): Bar {
  return mk(date, { open: price, high: price, low: price, close: price, ...patch });
}

const D4 = "2026-01-07";
const D5 = "2026-01-08";

const gapOf = (previousDate: string, date: string, changePct: number): SuspectedGap => ({ previousDate, date, changePct });

/**
 * F-3 G cases (ADR-0045 1.4, G-1 to G-3; supplement 5.2; F-T6 addendum). The rule: |P(d) - P(d-)| * 100 > 11 * P(d-),
 * strictly greater, on the raw closes, TW only. `changePct` is the observed change in percent.
 */
export const G_GOLDEN_CASES: readonly GoldenCase[] = [
  { name: "G: plain boundary 100 -> 111 is not a gap", market: "TW", bars: [flat(D1, "100"), flat(D2, "111")], status: "usable", violations: [] },
  {
    name: "G: plain 100 -> 111.01 is a gap",
    market: "TW",
    bars: [flat(D1, "100"), flat(D2, "111.01")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, 11.01)],
  },
  { name: "G: downward boundary 100 -> 89 is not a gap", market: "TW", bars: [flat(D1, "100"), flat(D2, "89")], status: "usable", violations: [] },
  {
    name: "G: downward 100 -> 88.99 is a gap",
    market: "TW",
    bars: [flat(D1, "100"), flat(D2, "88.99")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, -11.01)],
  },
  { name: "G: trailing zeros 100.00 -> 111.00 is not a gap", market: "TW", bars: [flat(D1, "100.00"), flat(D2, "111.00")], status: "usable", violations: [] },
  {
    name: "G: trailing zeros 100.00 -> 111.01 is a gap",
    market: "TW",
    bars: [flat(D1, "100.00"), flat(D2, "111.01")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, 11.01)],
  },
  { name: "G: small decimals 1.00 -> 1.11 is not a gap", market: "TW", bars: [flat(D1, "1.00"), flat(D2, "1.11")], status: "usable", violations: [] },
  {
    name: "G: small decimals 1.00 -> 1.1101 is a gap",
    market: "TW",
    bars: [flat(D1, "1.00"), flat(D2, "1.1101")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, 11.01)],
  },
  { name: "G: scientific 1E+4 -> 1.11E+4 is not a gap", market: "TW", bars: [flat(D1, "1E+4"), flat(D2, "1.11E+4")], status: "usable", violations: [] },
  {
    name: "G: scientific 1E-7 -> 1.1101E-7 is a gap",
    market: "TW",
    bars: [flat(D1, "1E-7"), flat(D2, "1.1101E-7")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, 11.01)],
  },
  {
    name: "G: long decimal 1.0000000000000000001 -> 1.11 is not a gap",
    market: "TW",
    bars: [flat(D1, "1.0000000000000000001"), flat(D2, "1.11")],
    status: "usable",
    violations: [],
  },
  {
    name: "G: the same big jump under US is usable (the G rule is TW only)",
    market: "US",
    bars: [flat(D1, "100"), flat(D2, "250")],
    status: "usable",
    violations: [],
  },
  {
    name: "G: a V violation and a big jump together are unusable (V before G), with only the V list",
    market: "TW",
    bars: [flat(D1, "100"), flat(D2, "250", { volume: -1 })],
    status: "unusable",
    violations: [v(D2, "volume", "V-4")],
  },
  {
    name: "G: k = 1, the pair is dated by the later bar",
    market: "TW",
    bars: [flat(D1, "100"), flat(D2, "101"), flat(D3, "150"), flat(D4, "151")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D2, D3, (150 / 101 - 1) * 100)],
  },
  {
    name: "G: k >= 2, the list is ascending by date and the latest pair is last",
    market: "TW",
    bars: [flat(D1, "100"), flat(D2, "150"), flat(D3, "151"), flat(D4, "100"), flat(D5, "101")],
    status: "gap",
    violations: [],
    suspects: [gapOf(D1, D2, 50), gapOf(D3, D4, (100 / 151 - 1) * 100)],
  },
];

export const GOLDEN_CASES: readonly GoldenCase[] = [...F2_GOLDEN_CASES, ...G_GOLDEN_CASES];
