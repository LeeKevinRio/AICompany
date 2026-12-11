/**
 * ADR-0045 F-3 fixtures: daily-bar series for the suspected-gap tests. Every bar keeps open <= close <= high and
 * low <= open (V-3 passes), dates ascend, so the only reason a series is not "usable" is the G rule.
 */
import type { Bar } from "../../../lib/types";

const LOW_LEVEL = 900;
const HIGH_LEVEL = 1300;

function dateOf(i: number): string {
  return new Date(Date.UTC(2025, 5, 1 + i)).toISOString().slice(0, 10);
}

/**
 * `length` bars. The price level flips between 900 and 1300 right AFTER each index in `jumps`... precisely: at
 * every index listed in `jumps` the level changes (900 -> 1300 -> 900 ...), so that bar's close differs by +44% or
 * -31% from the previous one. Inside a level the closes wobble by at most 16 (well under the 11% limit).
 */
export function gapBars(length: number, jumps: readonly number[], currency = "TWD"): Bar[] {
  let level = LOW_LEVEL;
  return Array.from({ length }, (_, i) => {
    if (jumps.includes(i)) level = level === LOW_LEVEL ? HIGH_LEVEL : LOW_LEVEL;
    return {
      date: dateOf(i),
      open: String(level),
      high: String(level + 30),
      low: String(level - 10),
      close: String(level + (i % 9) * 2),
      volume: 1000,
      currency,
      source: "twse",
    };
  });
}

/** The same shape with no jump at all: "usable" under both markets. */
export function calmBars(length: number): Bar[] {
  return gapBars(length, []);
}

/** The observed change the wording prints for the pair ending at `index`, in the same `+x.x%` shape as `fmtPct`. */
export function changeText(bars: readonly Bar[], index: number): string {
  const prev = Number(bars[index - 1]?.close);
  const cur = Number(bars[index]?.close);
  const pct = (cur / prev - 1) * 100;
  return `${pct >= 0 ? "+" : ""}${pct.toFixed(1)}%`;
}
