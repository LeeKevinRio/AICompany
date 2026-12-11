/**
 * ADR-0045 F-3: the G rule (F-T4, supplement 5.2 and the 2026-12-11 T-2 correction). Exact comparison on the raw close
 * strings with scaled integers (BigInt of a string, no floating point); only a pair that is outside the contract falls
 * back to floating point, per pair. Every price in these tests is the same string for open, high, low and close and the
 * dates ascend, so V-3 never depends on the comparison under test.
 */
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  GAP_DAILY_LIMIT_PERCENT,
  GAP_THRESHOLD_PERCENT,
  GAP_TOLERANCE_PERCENT,
  evaluateDailyBarsUsability,
  isGapRuleApplicable,
  summarizeSuspectedGaps,
} from "../dailyBarsUsability";
import type { SuspectedGap } from "../dailyBarsUsability";
import type { Bar, Market } from "../types";
import { mk } from "./fixtures/barsVerdictGolden";
import { stripComments } from "./wordingScanHelpers";

/** Bars whose four prices are the same string; dates ascend from 2026-01-02. */
function series(prices: readonly string[], patch: Record<string, unknown> = {}): Bar[] {
  return prices.map((p, i) =>
    mk(`2026-01-${String(2 + i).padStart(2, "0")}`, { open: p, high: p, low: p, close: p, ...patch }),
  );
}

function statusOf(prices: readonly string[], market: Market = "TW"): string {
  return evaluateDailyBarsUsability(series(prices), market).status;
}

function pair(a: string, b: string): { usable: boolean; gap: boolean } {
  const status = statusOf([a, b]);
  return { usable: status === "usable", gap: status === "gap" };
}

describe("G-1: the constants are whole percentage points defined in the verdict module", () => {
  it("10 + 1, a number", () => {
    expect(GAP_DAILY_LIMIT_PERCENT).toBe(10);
    expect(GAP_TOLERANCE_PERCENT).toBe(1);
    expect(GAP_THRESHOLD_PERCENT).toBe(11);
    expect(typeof GAP_THRESHOLD_PERCENT).toBe("number");
  });

  it("is cross-pinned against ADR-0016 F7 and sectors/definition.py lines 69 and 70 (read as text only)", () => {
    const root = fileURLToPath(new URL("../../../../../..", import.meta.url));
    const definition = readFileSync(`${root}/apps/stock-desk/backend/app/sectors/definition.py`, "utf8").split("\n");
    const limit = /daily_price_limit: float = ([0-9.]+)/.exec(definition[68] ?? "");
    const tolerance = /daily_price_limit_tolerance: float = ([0-9.]+)/.exec(definition[69] ?? "");
    expect(limit, "definition.py:69").not.toBeNull();
    expect(tolerance, "definition.py:70").not.toBeNull();
    expect(Math.round(Number(limit?.[1]) * 100)).toBe(GAP_DAILY_LIMIT_PERCENT);
    expect(Math.round(Number(tolerance?.[1]) * 100)).toBe(GAP_TOLERANCE_PERCENT);
    const adrDir = `${root}/docs/adr`;
    const adrFile = readdirSync(adrDir).find((name) => name.startsWith("0016-"));
    expect(adrFile).toBeDefined();
    const adr = readFileSync(`${adrDir}/${adrFile}`, "utf8");
    expect(adr).toContain('漲跌停 `Decimal("10")` 加容忍 `Decimal("1")`');
    expect(adr).toContain("11 由本模組兩個常數相加而得");
  });
});

describe("F-T4: the 11% boundary is strict, in both directions", () => {
  it("100 -> 111 is not a gap, 100 -> 111.01 is", () => {
    expect(pair("100", "111")).toEqual({ usable: true, gap: false });
    expect(pair("100", "111.01")).toEqual({ usable: false, gap: true });
  });

  it("downward: 100 -> 89 is not a gap, 100 -> 88.99 is", () => {
    expect(pair("100", "89")).toEqual({ usable: true, gap: false });
    expect(pair("100", "88.99")).toEqual({ usable: false, gap: true });
  });

  it("the same data is usable under US (the G rule is TW only)", () => {
    expect(statusOf(["100", "111.01"], "US")).toBe("usable");
    expect(statusOf(["100", "300"], "US")).toBe("usable");
    expect(isGapRuleApplicable("TW")).toBe(true);
    expect(isGapRuleApplicable("US")).toBe(false);
  });
});

describe("F-T4: the comparison is exact (floating point would flip these)", () => {
  it("small decimals: 1.00 -> 1.11 is not a gap, 1.00 -> 1.1101 is", () => {
    expect(pair("1.00", "1.11")).toEqual({ usable: true, gap: false });
    expect(pair("1.00", "1.1101")).toEqual({ usable: false, gap: true });
  });

  // Exact result usable, floating-point result gap: one test per class so a float implementation is red in each.
  it("float-trap, plain: 1.00 -> 1.11 is usable", () => {
    expect(pair("1.00", "1.11").usable).toBe(true);
  });

  it("float-trap, trailing zeros: 1.000 -> 1.110 is usable", () => {
    expect(pair("1.000", "1.110").usable).toBe(true);
  });

  it("float-trap, scientific: 1E+0 -> 1.11E+0 and 100E-2 -> 111E-2 are usable", () => {
    expect(pair("1E+0", "1.11E+0").usable).toBe(true);
    expect(pair("100E-2", "111E-2").usable).toBe(true);
  });

  it("float-trap, long decimal: 1.0000000000000000001 -> 1.11 is usable", () => {
    expect(pair("1.0000000000000000001", "1.11").usable).toBe(true);
  });

  it("trailing zeros", () => {
    for (const [a, b] of [["100.00", "111.00"], ["580.00", "643.80"], ["100.0", "111"]] as const) {
      expect(pair(a, b), `${a} -> ${b}`).toEqual({ usable: true, gap: false });
    }
    for (const [a, b] of [["100.00", "111.01"], ["580.00", "643.8000001"], ["100", "111.010"]] as const) {
      expect(pair(a, b), `${a} -> ${b}`).toEqual({ usable: false, gap: true });
    }
  });

  it("scientific forms (str(Decimal) shapes, lower-case e and unsigned exponents included)", () => {
    for (const [a, b] of [
      ["1E+2", "111"],
      ["100", "1.11E+2"],
      ["1E+2", "89"],
      ["1E-7", "1.11E-7"],
      ["1E+16", "1.11E+16"],
      ["1.5E+1", "16.65"],
      ["1e2", "111"],
    ] as const) {
      expect(pair(a, b), `${a} -> ${b}`).toEqual({ usable: true, gap: false });
    }
    for (const [a, b] of [
      ["1E+2", "111.01"],
      ["100", "1.1101E+2"],
      ["1E+2", "8.899E+1"],
      ["1E-7", "1.1101E-7"],
      ["1E+16", "11100000000000001"],
      ["1.5E+1", "16.6501"],
      ["1e2", "111.01"],
    ] as const) {
      expect(pair(a, b), `${a} -> ${b}`).toEqual({ usable: false, gap: true });
    }
  });

  it("long decimals", () => {
    expect(pair("1.0000000000000000001", "1.11")).toEqual({ usable: true, gap: false });
    expect(pair("0.30000000000000004", "0.333")).toEqual({ usable: true, gap: false });
    expect(pair("1", "1.1100000000000000001")).toEqual({ usable: false, gap: true });
    expect(pair("0.30000000000000004", "0.33300000000000005")).toEqual({ usable: false, gap: true });
  });
});

describe("F-T4: a pair outside the contract falls back to floating point for that pair only", () => {
  it("gap: 100 -> 120abc, with the change about 20", () => {
    const verdict = evaluateDailyBarsUsability(series(["100", "120abc"]), "TW");
    expect(verdict.status).toBe("gap");
    if (verdict.status === "gap") expect(verdict.suspects[0]?.changePct).toBeCloseTo(20, 6);
  });

  it("gap: 100abc -> 112", () => {
    expect(statusOf(["100abc", "112"])).toBe("gap");
  });

  it("usable: 100 -> 105abc and 100abc -> 111 (neither skipped as a gap nor judged unusable)", () => {
    expect(statusOf(["100", "105abc"])).toBe("usable");
    expect(statusOf(["100abc", "111"])).toBe("usable");
  });

  it("only that pair degrades: the neighbouring exact pair is still compared exactly", () => {
    // pair 1 (1.00 -> 1.11) is exact and exactly on the limit, so usable; in floating point 1.11 / 1.00 - 1 is
    // slightly above 0.11 and would read as a gap. Pair 2 (1.11 -> 1.11abc) is out of contract and calm.
    // A whole-batch floating point fallback would therefore turn this series into a gap.
    expect(statusOf(["1.00", "1.11", "1.11abc"])).toBe("usable");
  });
});

describe("F-T4: V comes first, and a V violation is never a gap", () => {
  it("100 -> -0 is unusable (V-2)", () => {
    expect(statusOf(["100", "-0"])).toBe("unusable");
  });

  it("1E+2 -> 1E+400 is unusable (V-1)", () => {
    expect(statusOf(["1E+2", "1E+400"])).toBe("unusable");
  });

  it("1E+2 -> 1E-400 is unusable (parseFloat gives 0, V-2)", () => {
    expect(statusOf(["1E+2", "1E-400"])).toBe("unusable");
  });

  it("V and G together: only the unusable verdict (no suspect list)", () => {
    const verdict = evaluateDailyBarsUsability(series(["100", "300"], {}).map((b, i) => (i === 1 ? { ...b, volume: -1 } : b)), "TW");
    expect(verdict).toEqual({ status: "unusable" });
  });
});

describe("F-T4: the suspect list", () => {
  it("k = 1: previous date, date and the observed change", () => {
    const verdict = evaluateDailyBarsUsability(series(["100", "150"]), "TW");
    expect(verdict.status).toBe("gap");
    if (verdict.status === "gap") {
      expect(verdict.suspects).toHaveLength(1);
      expect(verdict.suspects[0]).toEqual({ previousDate: "2026-01-02", date: "2026-01-03", changePct: 50 });
    }
  });

  it("k >= 2: ascending by date; the summary takes the latest pair", () => {
    const verdict = evaluateDailyBarsUsability(series(["100", "150", "151", "100", "101"]), "TW");
    expect(verdict.status).toBe("gap");
    if (verdict.status !== "gap") return;
    expect(verdict.suspects.map((s) => s.date)).toEqual(["2026-01-03", "2026-01-05"]);
    const dates = verdict.suspects.map((s) => s.date);
    expect([...dates].sort()).toEqual(dates);
    const summary = summarizeSuspectedGaps(verdict.suspects);
    expect(summary.count).toBe(2);
    expect(summary.date).toBe("2026-01-05");
    expect(summary.changePct).toBeCloseTo((100 / 151 - 1) * 100, 9);
  });

  it("the summary of a single pair is that pair", () => {
    const one: readonly [SuspectedGap, ...SuspectedGap[]] = [{ previousDate: "2026-01-02", date: "2026-01-03", changePct: -51.2 }];
    expect(summarizeSuspectedGaps(one)).toEqual({ count: 1, date: "2026-01-03", changePct: -51.2 });
  });

  it("the verdict is plain data: JSON.stringify works and the observed change is a number", () => {
    const verdict = evaluateDailyBarsUsability(series(["100", "150"]), "TW");
    expect(() => JSON.stringify(verdict)).not.toThrow();
    if (verdict.status === "gap") {
      for (const s of verdict.suspects) {
        expect(typeof s.changePct).toBe("number");
        expect(typeof s.date).toBe("string");
        expect(typeof s.previousDate).toBe("string");
      }
    }
    expect(JSON.parse(JSON.stringify(verdict))).toEqual(verdict);
  });

  it("usable, unusable and empty members carry nothing but status (T-1)", () => {
    expect(evaluateDailyBarsUsability(series(["100", "101"]), "TW")).toEqual({ status: "usable" });
    expect(evaluateDailyBarsUsability(series(["100", "-1"]), "TW")).toEqual({ status: "unusable" });
    expect(evaluateDailyBarsUsability([], "TW")).toEqual({ status: "empty" });
  });
});

describe("T-2 constraints on the module source (qa-reviewer checklist)", () => {
  const src = readFileSync(fileURLToPath(new URL("../dailyBarsUsability.ts", import.meta.url)), "utf8");
  const code = stripComments(src);

  it("no BigInt literal, no BigInt of a number or of a parse result, no bigint exponent, no feature detection", () => {
    expect(code).not.toMatch(/\b\d+n\b/);
    expect(code).not.toMatch(/BigInt\(\s*\d/);
    expect(code).not.toMatch(/BigInt\(\s*(Number|parse|Math)/);
    expect(code).not.toContain("typeof BigInt");
    expect(code).not.toMatch(/\*\*/);
    for (const banned of ["Math.pow", "toFixed", "toPrecision", "Number(digits", "parseFloat(digits"]) {
      expect(code, banned).not.toContain(banned);
    }
  });

  it("the exact-syntax regex is private, one float parser exists (the one V-1 uses), no bigint field", () => {
    expect(code).toMatch(/const EXACT_CLOSE = \/\^\(\\d\+\)/);
    expect(code).not.toMatch(/export const EXACT_CLOSE/);
    expect((code.match(/Number\.parseFloat\(/g) ?? []).length).toBe(1);
    expect(code).not.toMatch(/\bbigint\b/);
  });

  it("one G scan, run only after the V scan came back empty; no market comparison outside isGapRuleApplicable", () => {
    expect((code.match(/listSuspectedGaps\(/g) ?? []).length).toBe(2); // the definition and its single call
    expect(code.indexOf("listBarsViolations(bars).length > 0")).toBeGreaterThan(-1);
    expect(code.indexOf("listBarsViolations(bars).length > 0")).toBeLessThan(code.indexOf("listSuspectedGaps(bars);"));
    expect((code.match(/market === "TW"/g) ?? []).length).toBe(1);
    expect(code).not.toMatch(/\^TWII|TWII|startsWith\("\^"\)|%5E/);
  });
});
