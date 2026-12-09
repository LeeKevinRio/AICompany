/**
 * Golden fixture for the daily-bar verdict (ADR-0045 F-T6, bars-verdict-v1). Each case records the expected status and,
 * for "unusable", the complete violation list in its fixed order (bar index, then code, then field).
 *
 * Rules for this file: no price string with trailing non-numeric characters (such as "12abc"); every case judged
 * "usable" keeps adjacent closes within 11% so a later gap rule (F-3) cannot change its expected result.
 */
import type { BarsViolation } from "../../dailyBarsUsability";
import type { Bar } from "../../types";

export interface GoldenCase {
  readonly name: string;
  readonly bars: readonly Bar[];
  readonly status: "usable" | "unusable" | "empty";
  readonly violations: readonly BarsViolation[];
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

export const GOLDEN_CASES: readonly GoldenCase[] = [
  { name: "zero bars", bars: [], status: "empty", violations: [] },
  { name: "one clean bar", bars: [mk(D1)], status: "usable", violations: [] },
  { name: "three clean bars", bars: [mk(D1), mk(D2, { close: "103" }), mk(D3, { close: "108", high: "110" })], status: "usable", violations: [] },
  {
    name: "O = H = L = C",
    bars: [mk(D1, { open: "100", high: "100", low: "100", close: "100" })],
    status: "usable",
    violations: [],
  },
  {
    name: "V-3 equality: open = low, close = high, high = low edges all pass",
    bars: [
      mk(D1, { open: "95", close: "105" }),
      mk(D2, { open: "105", close: "95" }),
      mk(D3, { open: "100", high: "100", low: "100", close: "100" }),
    ],
    status: "usable",
    violations: [],
  },
  { name: "volume 0 is legal", bars: [mk(D1, { volume: 0 })], status: "usable", violations: [] },
  { name: "V-1: open not a number", bars: [mk(D1, { open: "abc" })], status: "unusable", violations: [v(D1, "open", "V-1")] },
  { name: "V-1: high empty string", bars: [mk(D1, { high: "" })], status: "unusable", violations: [v(D1, "high", "V-1")] },
  { name: "V-1: low NaN text", bars: [mk(D1, { low: "NaN" })], status: "unusable", violations: [v(D1, "low", "V-1")] },
  { name: "V-1: close Infinity text", bars: [mk(D1, { close: "Infinity" })], status: "unusable", violations: [v(D1, "close", "V-1")] },
  { name: "V-1: price missing at runtime", bars: [mk(D1, { close: undefined })], status: "unusable", violations: [v(D1, "close", "V-1")] },
  { name: "V-2: low is 0 (still within [low, high])", bars: [mk(D1, { low: "0" })], status: "unusable", violations: [v(D1, "low", "V-2")] },
  {
    name: "V-2 and V-3 on open",
    bars: [mk(D1, { open: "0" })],
    status: "unusable",
    violations: [v(D1, "open", "V-2"), v(D1, "open", "V-3")],
  },
  {
    name: "V-2 and V-3 on close, negative",
    bars: [mk(D1, { close: "-1" })],
    status: "unusable",
    violations: [v(D1, "close", "V-2"), v(D1, "close", "V-3")],
  },
  { name: "V-3: open above high", bars: [mk(D1, { open: "106" })], status: "unusable", violations: [v(D1, "open", "V-3")] },
  { name: "V-3: open below low", bars: [mk(D1, { open: "94" })], status: "unusable", violations: [v(D1, "open", "V-3")] },
  { name: "V-3: close above high", bars: [mk(D1, { close: "106" })], status: "unusable", violations: [v(D1, "close", "V-3")] },
  { name: "V-3: close below low", bars: [mk(D1, { close: "94" })], status: "unusable", violations: [v(D1, "close", "V-3")] },
  {
    name: "V-3: high below low (open and close also outside)",
    bars: [mk(D1, { high: "95", low: "105" })],
    status: "unusable",
    violations: [v(D1, "open", "V-3"), v(D1, "high", "V-3"), v(D1, "close", "V-3")],
  },
  {
    name: "V-3 is skipped when any price failed V-1",
    bars: [mk(D1, { open: "abc", close: "999" })],
    status: "unusable",
    violations: [v(D1, "open", "V-1")],
  },
  { name: "V-4: volume missing", bars: [mk(D1, { volume: undefined })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume null", bars: [mk(D1, { volume: null })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume empty string", bars: [mk(D1, { volume: "" })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume numeric string", bars: [mk(D1, { volume: "1000" })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume NaN", bars: [mk(D1, { volume: Number.NaN })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume Infinity", bars: [mk(D1, { volume: Number.POSITIVE_INFINITY })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume 1.5", bars: [mk(D1, { volume: 1.5 })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  { name: "V-4: volume negative", bars: [mk(D1, { volume: -1 })], status: "unusable", violations: [v(D1, "volume", "V-4")] },
  {
    name: "V-5: duplicate date (recorded on the later bar)",
    bars: [mk(D1), mk(D2), mk(D2)],
    status: "unusable",
    violations: [v(D2, "date", "V-5")],
  },
  {
    name: "V-5: descending date",
    bars: [mk(D2), mk(D1)],
    status: "unusable",
    violations: [v(D1, "date", "V-5")],
  },
  { name: "V-5: month and day not zero padded", bars: [mk("2026-1-5")], status: "unusable", violations: [v("2026-1-5", "date", "V-5")] },
  { name: "V-5: slashes", bars: [mk("2026/01/05")], status: "unusable", violations: [v("2026/01/05", "date", "V-5")] },
  { name: "V-5: timestamp suffix", bars: [mk("2026-01-05T00:00:00")], status: "unusable", violations: [v("2026-01-05T00:00:00", "date", "V-5")] },
  { name: "V-5: date missing at runtime (recorded as empty string)", bars: [mk("", { date: undefined })], status: "unusable", violations: [v("", "date", "V-5")] },
  {
    name: "V-5: no comparison against a malformed previous date",
    bars: [mk("bad"), mk(D1)],
    status: "unusable",
    violations: [v("bad", "date", "V-5")],
  },
  {
    name: "several violations on one bar are listed by code then field",
    bars: [mk(D1, { open: "abc", low: "0", volume: -1 })],
    status: "unusable",
    violations: [v(D1, "open", "V-1"), v(D1, "low", "V-2"), v(D1, "volume", "V-4")],
  },
  {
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
