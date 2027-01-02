/**
 * Helpers for the year-boundary tests (RC-2619). Nothing here installs fake
 * timers: each test file that needs a pinned clock does that itself.
 */
import { vi } from "vitest";

/** Same year as the 2026 fixtures. */
export const SAME_YEAR_CLOCK = "2026-12-27T08:00:00Z";
/** One year after the 2026 fixtures. */
export const NEXT_YEAR_CLOCK = "2027-01-03T08:00:00Z";

/** Run `fn` with the (already faked) clock at `iso`, then put the previous time back. */
export function atClock<T>(iso: string, fn: () => T): T {
  const previous = new Date();
  vi.setSystemTime(new Date(iso));
  try {
    return fn();
  } finally {
    vi.setSystemTime(previous);
  }
}

/**
 * The dates that gained a `2026-` prefix in `crossYear`, or `null` when the two
 * strings differ in any other way.
 */
export function insertedYearDates(sameYear: string, crossYear: string): string[] | null {
  const dates: string[] = [];
  let i = 0;
  let j = 0;
  while (j < crossYear.length) {
    if (sameYear[i] === crossYear[j]) {
      i += 1;
      j += 1;
      continue;
    }
    const date = crossYear.slice(j, j + 10);
    if (!/^2026-\d{2}-\d{2}$/.test(date)) return null;
    dates.push(date);
    j += 5;
  }
  return i === sameYear.length ? dates : null;
}
