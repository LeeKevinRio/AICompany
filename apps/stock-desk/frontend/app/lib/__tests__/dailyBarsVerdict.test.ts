/**
 * ADR-0045 F-2: the daily-bar verdict mechanism (bars-verdict-v1). Covers F-T1 (nine-word lock on the exported strings),
 * F-T2 (key levels follow the verdict), F-T3 (V-1 to V-5, with the full violation list), F-T5 (entry gate allow-list),
 * F-T6 (golden fixture, version) and the K-12 source scan of every non-test reader of the verdict status.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import * as verdictModule from "../dailyBarsUsability";
import {
  BARS_VERDICT_VERSION,
  evaluateDailyBarsUsability,
  isGapRuleApplicable,
  listBarsViolations,
  type DailyBarsUsability,
} from "../dailyBarsUsability";
import { evaluateEntryObservation } from "../entryObservation";
import { computeKeyLevels } from "../keyLevels";
import type { AdviceCard, SignalsPayload } from "../types";
import { F2_GOLDEN_CASES, G_GOLDEN_CASES, GOLDEN_CASES, mk } from "./fixtures/barsVerdictGolden";
import { stripComments } from "./wordingScanHelpers";

const NINE_WORDS = ["資料錯誤", "損壞", "重新抓取", "暫", "恢復", "後端", "照常", "無效", "不要依據"];

describe("F-T1 (RC-873): the nine RC-808 words are locked out of every exported string constant", () => {
  const strings = Object.entries(verdictModule).filter(([, value]) => typeof value === "string");
  it("the module exports string constants to scan, and the version constant is among them", () => {
    expect(strings.length).toBeGreaterThanOrEqual(2);
    expect(strings.map(([name]) => name)).toContain("BARS_VERDICT_VERSION");
  });
  for (const [name, value] of strings) {
    it(`${name} carries none of the nine words`, () => {
      for (const word of NINE_WORDS) expect(String(value), word).not.toContain(word);
    });
  }
  it("no exported string constant besides the version and the no-data sentence exists", () => {
    expect(strings.map(([name]) => name).sort()).toEqual(["BARS_VERDICT_VERSION", "TECHNICAL_SECTION_NO_DATA_STATEMENT"]);
  });
});

describe("F-T6: version and golden fixture", () => {
  it("the verdict version is bars-verdict-v1", () => {
    expect(BARS_VERDICT_VERSION).toBe("bars-verdict-v1");
  });

  for (const c of GOLDEN_CASES) {
    it(`golden: ${c.name}`, () => {
      const verdict = evaluateDailyBarsUsability(c.bars, c.market);
      expect(verdict.status).toBe(c.status);
      expect(listBarsViolations(c.bars)).toEqual(c.violations);
      if (verdict.status === "gap") {
        // F-T6 addendum: dates exactly, the observed change within 1e-9 (the float form is not part of the contract).
        expect(verdict.suspects.length, c.name).toBe(c.suspects?.length);
        verdict.suspects.forEach((got, k) => {
          const want = c.suspects?.[k];
          expect(got.previousDate, c.name).toBe(want?.previousDate);
          expect(got.date, c.name).toBe(want?.date);
          expect(Math.abs(got.changePct - (want?.changePct ?? Number.NaN)), c.name).toBeLessThanOrEqual(1e-9);
        });
      } else {
        expect(c.suspects, c.name).toBeUndefined();
        expect(Object.keys(verdict), c.name).toEqual(["status"]);
      }
    });
  }

  it("the golden fixture is the F-2 cases followed by the G cases, the F-2 part unchanged in order", () => {
    expect(GOLDEN_CASES).toEqual([...F2_GOLDEN_CASES, ...G_GOLDEN_CASES]);
    expect(F2_GOLDEN_CASES.every((c) => c.market === "TW")).toBe(true);
  });

  it("property: unusable <=> non-empty batch with a non-empty list; usable or gap <=> non-empty with an empty list; gap only where the G rule applies", () => {
    for (const c of GOLDEN_CASES) {
      const status = evaluateDailyBarsUsability(c.bars, c.market).status;
      const list = listBarsViolations(c.bars);
      expect(status === "unusable", c.name).toBe(c.bars.length > 0 && list.length > 0);
      // H-9 (ADR-0045 F-3): the usable row now also covers "gap".
      expect(status === "usable" || status === "gap", c.name).toBe(c.bars.length > 0 && list.length === 0);
      expect(status === "empty", c.name).toBe(c.bars.length === 0);
      if (status === "gap") expect(isGapRuleApplicable(c.market), c.name).toBe(true);
    }
    expect(listBarsViolations([])).toEqual([]);
  });

  it("the golden fixture covers every rule, every status, and keeps the F-2 usable cases within the 11% adjacent-close limit", () => {
    const codes = new Set(GOLDEN_CASES.flatMap((c) => c.violations.map((x) => x.code)));
    expect([...codes].sort()).toEqual(["V-1", "V-2", "V-3", "V-4", "V-5"]);
    // H-10 (ADR-0045 F-3): four statuses now, gap included.
    expect(new Set(GOLDEN_CASES.map((c) => c.status))).toEqual(new Set(["usable", "unusable", "empty", "gap"]));
    // H-11: the float 11% guard keeps running over the F-2 cases only; the G cases are protected by exact assertions.
    for (const c of F2_GOLDEN_CASES.filter((x) => x.status === "usable")) {
      for (let i = 1; i < c.bars.length; i++) {
        const prev = Number.parseFloat(c.bars[i - 1]!.close);
        const cur = Number.parseFloat(c.bars[i]!.close);
        expect(Math.abs(cur / prev - 1), c.name).toBeLessThanOrEqual(0.11);
      }
    }
  });

  it("no golden price string is a number followed by non-numeric characters", () => {
    // H-12: the F-2 cases keep the old pattern; the G cases may only use a plain decimal or a `str(Decimal)` scientific
    // form, and all four prices of a bar are the same string.
    for (const c of F2_GOLDEN_CASES) {
      for (const b of c.bars) {
        for (const raw of [b.open, b.high, b.low, b.close]) {
          if (typeof raw !== "string" || raw === "") continue;
          if (Number.isFinite(Number.parseFloat(raw))) expect(raw, c.name).toMatch(/^-?\d+(\.\d+)?$/);
        }
      }
    }
    for (const c of G_GOLDEN_CASES) {
      for (const b of c.bars) {
        expect(new Set([b.open, b.high, b.low, b.close]).size, c.name).toBe(1);
        for (const raw of [b.open, b.high, b.low, b.close]) {
          if (typeof raw !== "string" || raw === "") continue;
          if (Number.isFinite(Number.parseFloat(raw))) {
            expect(/^\d+(\.\d+)?$/.test(raw) || /^\d(\.\d+)?E[-+]\d+$/.test(raw), `${c.name}: ${raw}`).toBe(true);
          }
        }
      }
    }
  });
});

describe("F-T3: V-1 to V-5, status and the complete list in one assertion", () => {
  it("a clean batch is usable with an empty list", () => {
    const bars = [mk("2026-01-02"), mk("2026-01-05")];
    expect(evaluateDailyBarsUsability(bars, "TW")).toEqual({ status: "usable" });
    expect(listBarsViolations(bars)).toEqual([]);
  });

  it("zero bars is empty with an empty list", () => {
    expect(evaluateDailyBarsUsability([], "TW")).toEqual({ status: "empty" });
    expect(listBarsViolations([])).toEqual([]);
  });

  it("every price field is checked by V-1 (open included)", () => {
    for (const field of ["open", "high", "low", "close"] as const) {
      const bars = [mk("2026-01-02", { [field]: "abc" })];
      expect(evaluateDailyBarsUsability(bars, "TW")).toEqual({ status: "unusable" });
      expect(listBarsViolations(bars)).toEqual([{ date: "2026-01-02", field, code: "V-1" }]);
    }
  });

  it("V-3 equality boundary passes: open = low, open = high, close = low, close = high, high = low", () => {
    for (const patch of [{ open: "95" }, { open: "105" }, { close: "95" }, { close: "105" }]) {
      expect(evaluateDailyBarsUsability([mk("2026-01-02", patch)], "TW")).toEqual({ status: "usable" });
    }
    expect(
      evaluateDailyBarsUsability([mk("2026-01-02", { open: "100", high: "100", low: "100", close: "100" })], "TW"),
    ).toEqual({ status: "usable" });
  });

  it("V-3 just outside the boundary fails", () => {
    for (const patch of [{ open: "94.99" }, { open: "105.01" }, { close: "94.99" }, { close: "105.01" }, { high: "94", low: "96" }]) {
      expect(evaluateDailyBarsUsability([mk("2026-01-02", patch)], "TW"), JSON.stringify(patch)).toEqual({ status: "unusable" });
    }
  });

  it("V-4: missing, empty string, numeric string, NaN, 1.5 and negative volumes are unusable; 0 and integers are usable", () => {
    for (const volume of [undefined, null, "", "1000", Number.NaN, Number.POSITIVE_INFINITY, 1.5, -1]) {
      const bars = [mk("2026-01-02", { volume })];
      expect(evaluateDailyBarsUsability(bars, "TW"), String(volume)).toEqual({ status: "unusable" });
      expect(listBarsViolations(bars), String(volume)).toEqual([{ date: "2026-01-02", field: "volume", code: "V-4" }]);
    }
    for (const volume of [0, 1, 1000]) {
      expect(evaluateDailyBarsUsability([mk("2026-01-02", { volume })], "TW")).toEqual({ status: "usable" });
    }
  });

  it("V-5: duplicate and descending dates are unusable", () => {
    expect(evaluateDailyBarsUsability([mk("2026-01-02"), mk("2026-01-02")], "TW")).toEqual({ status: "unusable" });
    expect(evaluateDailyBarsUsability([mk("2026-01-05"), mk("2026-01-02")], "TW")).toEqual({ status: "unusable" });
    expect(listBarsViolations([mk("2026-01-02"), mk("2026-01-02")])).toEqual([
      { date: "2026-01-02", field: "date", code: "V-5" },
    ]);
  });

  // 12-09 additions (task sheet, F-T3 supplement).
  it("(a) volume = 0 is usable and the list is []", () => {
    const bars = [mk("2026-01-02", { volume: 0 })];
    expect(evaluateDailyBarsUsability(bars, "TW")).toEqual({ status: "usable" });
    expect(listBarsViolations(bars)).toEqual([]);
  });

  it("(b) a date that is not fixed-width YYYY-MM-DD is unusable, one V-5 per bar, the date copied as is (T-4(a))", () => {
    for (const date of ["2026-01-02T00:00:00", "2026-1-2"]) {
      const bars = [mk(date)];
      expect(evaluateDailyBarsUsability(bars, "TW"), date).toEqual({ status: "unusable" });
      expect(listBarsViolations(bars), date).toEqual([{ date, field: "date", code: "V-5" }]);
    }
  });

  it("(c) high < low records three V-3 entries on that bar, in the fixed sort order of T-1 item 5 (field open < high < low < close)", () => {
    const bars = [mk("2026-01-02", { high: "95", low: "105" })];
    expect(evaluateDailyBarsUsability(bars, "TW")).toEqual({ status: "unusable" });
    expect(listBarsViolations(bars)).toEqual([
      { date: "2026-01-02", field: "open", code: "V-3" },
      { date: "2026-01-02", field: "high", code: "V-3" },
      { date: "2026-01-02", field: "close", code: "V-3" },
    ]);
  });

  it("one bar with several violations, and several bars with violations, give the full ordered list", () => {
    const one = [mk("2026-01-02", { open: "abc", low: "0", volume: -1 })];
    expect(listBarsViolations(one)).toEqual([
      { date: "2026-01-02", field: "open", code: "V-1" },
      { date: "2026-01-02", field: "low", code: "V-2" },
      { date: "2026-01-02", field: "volume", code: "V-4" },
    ]);
    const many = [mk("2026-01-02", { volume: 1.5 }), mk("2026-01-05", { close: "106" }), mk("2026-01-05")];
    expect(listBarsViolations(many)).toEqual([
      { date: "2026-01-02", field: "volume", code: "V-4" },
      { date: "2026-01-05", field: "close", code: "V-3" },
      { date: "2026-01-05", field: "date", code: "V-5" },
    ]);
  });
});

describe("F-T2 / F-T19: computeKeyLevels takes the verdict as a required second parameter and is null exactly for every verdict but usable", () => {
  it("the signature has two parameters", () => {
    expect(computeKeyLevels.length).toBe(2);
  });

  for (const c of GOLDEN_CASES) {
    it(`${c.name}: null <=> verdict is empty, unusable or gap`, () => {
      const verdict = evaluateDailyBarsUsability(c.bars, c.market);
      const levels = computeKeyLevels([...c.bars], verdict);
      expect(levels === null).toBe(verdict.status === "empty" || verdict.status === "unusable" || verdict.status === "gap");
    });
  }

  it("a usable verdict with bars is never null; empty, unusable, gap and unknown verdicts are null for the very same bars", () => {
    const bars = Array.from({ length: 70 }, (_, i) => mk(new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10)));
    expect(computeKeyLevels(bars, { status: "usable" })).not.toBeNull();
    const gap = { status: "gap", suspects: [{ previousDate: "2026-01-02", date: "2026-01-03", changePct: 12 }] } as const;
    for (const verdict of [{ status: "empty" }, { status: "unusable" }, gap, { status: "something-else" }]) {
      expect(computeKeyLevels(bars, verdict as DailyBarsUsability), JSON.stringify(verdict)).toBeNull();
    }
    expect(computeKeyLevels([], { status: "usable" })).toBeNull();
  });
});

describe("F-T5: the entry gate is an allow-list of the verdict only", () => {
  const signals: SignalsPayload = {
    technical: {
      rsi: { status: "ok", last: { rsi: 50 }, name: "", params: {}, dates: [], series: {}, inputs_used: {}, as_of: null, source: null },
      volume_zscore: { status: "ok", last: { zscore: 0.5 }, name: "", params: {}, dates: [], series: {}, inputs_used: {}, as_of: null, source: null },
    },
  } as unknown as SignalsPayload;
  const advice = { matched_rules: [], direction_weights: [], action_weights: [] } as unknown as AdviceCard;
  const clean = Array.from({ length: 80 }, (_, i) =>
    mk(new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10), { close: String(100 + (i % 3)) }),
  );
  const levels = computeKeyLevels(clean, evaluateDailyBarsUsability(clean, "TW"));

  function momentum(verdict: unknown): string | undefined {
    // The unknown values are passed through `unknown` on purpose: the gate must stay shut for them at runtime.
    const result = evaluateEntryObservation(levels, signals, advice, true, verdict as DailyBarsUsability | null);
    return result.conditions.find((c) => c.id === "momentum")?.status;
  }

  it("the evaluator takes the verdict as its last argument and the gate has no levels argument (5 parameters in total)", () => {
    expect(evaluateEntryObservation.length).toBe(5);
    const src = readFileSync(fileURLToPath(new URL("../entryObservation.ts", import.meta.url)), "utf8");
    expect(src).toMatch(/function isBarsGateOpen\(usability: DailyBarsUsability \| null \| undefined\): boolean/);
  });

  it("usable opens the gate (momentum is judged)", () => {
    expect(momentum({ status: "usable" })).toBe("met");
  });

  it("empty, unusable, null, undefined and unknown values keep it shut", () => {
    // H-7 (ADR-0045 F-3): "gap" is a known member now (with its list); the same gate result, still shut. The list-less
    // `{ status: "gap" }` stays in as a malformed value, which must keep the gate shut as well.
    const gap = { status: "gap", suspects: [{ previousDate: "2026-01-02", date: "2026-01-03", changePct: 12 }] };
    for (const verdict of [{ status: "empty" }, { status: "unusable" }, gap, null, undefined, { status: "gap" }, { status: "x" }, {}]) {
      expect(momentum(verdict), JSON.stringify(verdict)).toBe("unavailable");
    }
  });

  it("ok envelope with [] is judged empty and the gate stays shut", () => {
    const verdict = evaluateDailyBarsUsability([], "TW");
    expect(verdict).toEqual({ status: "empty" });
    expect(momentum(verdict)).toBe("unavailable");
  });
});

describe("K-12: every non-test reader of the verdict status is an exhaustive switch", () => {
  function sources(dir: string): string[] {
    const out: string[] = [];
    for (const name of readdirSync(dir)) {
      if (name === "__tests__" || name === "node_modules" || name === ".next") continue;
      const path = join(dir, name);
      if (statSync(path).isDirectory()) out.push(...sources(path));
      else if (/\.(ts|tsx)$/.test(name) && !/\.test\./.test(name)) out.push(path);
    }
    return out;
  }
  const root = fileURLToPath(new URL("../..", import.meta.url));
  const all = sources(root).map((path) => ({ path, text: readFileSync(path, "utf8") }));

  it("no direct comparison of a verdict status with usable or unusable remains outside tests", () => {
    for (const { path, text } of all) {
      // Code only: a doc comment in a file this PR must not touch may still quote the old shape.
      const code = stripComments(text);
      expect(code, path).not.toMatch(/\.status\s*[!=]==?\s*"(un)?usable"/);
      expect(code, path).not.toMatch(/"(un)?usable"\s*[!=]==?\s*[A-Za-z_.?]*\.status/);
    }
  });

  // H-8 (ADR-0045 F-3, range item 18): the six places that read the verdict status.
  const READERS = [
    "lib/entryObservation.ts",
    "lib/keyLevels.ts",
    "lib/adviceWording.ts",
    "position/[symbol]/page.tsx",
    "position/[symbol]/DecisionCard.tsx",
    "position/[symbol]/KeyLevelsPanel.tsx",
  ];

  it("the six reading places switch on the status with a never check and treat the default like unusable", () => {
    for (const rel of READERS) {
      const file = all.find((f) => f.path.endsWith(rel));
      expect(file, rel).toBeDefined();
      expect(file!.text, rel).toMatch(/switch \((\w+\??)\.status\)/);
      expect(file!.text, rel).toMatch(/: never = /);
      expect(file!.text, rel).toContain("default:");
    }
  });

  it("no other non-test file reads the verdict status: exactly those six files switch on a verdict status", () => {
    const readers = all
      .filter(({ path, text }) => !path.endsWith("lib/dailyBarsUsability.ts") && /case "usable":/.test(stripComments(text)))
      .map(({ path }) => path.slice(root.length).replace(/\\/g, "/").replace(/^\//, ""))
      .sort();
    expect(readers).toEqual([...READERS].sort());
  });

  it("listBarsViolations is called only from dailyBarsUsability.ts", () => {
    for (const { path, text } of all) {
      if (path.endsWith("lib/dailyBarsUsability.ts")) continue;
      expect(text, path).not.toContain("listBarsViolations");
    }
  });

  it("the violation list is never handed to a component: no .tsx file mentions the code type or the list", () => {
    for (const { path, text } of all.filter((f) => f.path.endsWith(".tsx"))) {
      expect(text, path).not.toContain("BarsViolation");
    }
  });
});
