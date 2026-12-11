/**
 * ADR-0045 F-3 source scans (supplement 5 section 3): X-2, X-3, X-6, X-13, X-14, X-15, K-12 companions and the
 * range-18 reading places. Only non-test files under `app/` are scanned; comments are stripped first, so a doc
 * comment can quote a shape without tripping a scan.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { stripComments } from "./wordingScanHelpers";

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
const all = sources(root).map((path) => {
  const text = readFileSync(path, "utf8");
  return { rel: path.slice(root.length).replace(/\\/g, "/").replace(/^\//, ""), text, code: stripComments(text) };
});
const filesWith = (needle: string | RegExp): string[] =>
  all
    .filter((f) => (typeof needle === "string" ? f.code.includes(needle) : needle.test(f.code)))
    .map((f) => f.rel)
    .sort();
const file = (rel: string): { rel: string; text: string; code: string } => {
  const f = all.find((x) => x.rel === rel);
  if (f === undefined) throw new Error(`missing source ${rel}`);
  return f;
};

describe("X-2: the page is the only caller of evaluateDailyBarsUsability", () => {
  it("only the page and the module that defines it mention the call", () => {
    expect(filesWith("evaluateDailyBarsUsability(")).toEqual(["lib/dailyBarsUsability.ts", "position/[symbol]/page.tsx"]);
    expect((file("position/[symbol]/page.tsx").code.match(/evaluateDailyBarsUsability\(/g) ?? []).length).toBe(1);
  });

  it("the page passes the market as the second argument", () => {
    expect(file("position/[symbol]/page.tsx").code).toContain("evaluateDailyBarsUsability(bars.data.bars, market)");
  });
});

describe("X-3: no file but the verdict module builds a verdict value", () => {
  it("the four status literals appear only in lib/dailyBarsUsability.ts", () => {
    for (const status of ["usable", "unusable", "empty", "gap"]) {
      expect(filesWith(`status: "${status}"`), status).toEqual(["lib/dailyBarsUsability.ts"]);
    }
  });
});

describe("X-6: one applicability test, no second market comparison near the gap code", () => {
  it("isGapRuleApplicable is defined once and its body is the only market comparison in the gap path", () => {
    const module = file("lib/dailyBarsUsability.ts");
    expect((module.code.match(/export function isGapRuleApplicable/g) ?? []).length).toBe(1);
    expect((module.code.match(/market === "TW"/g) ?? []).length).toBe(1);
    expect(filesWith("isGapRuleApplicable")).toEqual(["lib/dailyBarsUsability.ts", "position/[symbol]/page.tsx"]);
    for (const rel of [
      "position/[symbol]/KeyLevelsPanel.tsx",
      "position/[symbol]/DecisionCard.tsx",
      "position/[symbol]/page.tsx",
      "lib/keyLevels.ts",
      "lib/entryObservation.ts",
      "lib/adviceWording.ts",
    ]) {
      expect(file(rel).code, rel).not.toMatch(/market\s*===\s*"TW"/);
    }
  });

  it("W-22's condition comes from the required prop, never from the optional market prop", () => {
    const panel = file("position/[symbol]/KeyLevelsPanel.tsx").code;
    expect(panel).toMatch(/gapRuleApplicable: boolean;/);
    expect(panel).toContain("gapRuleApplicable && verdictIsUsable");
    expect(panel).not.toMatch(/market\s*===/);
    expect(panel).not.toMatch(/market\s*!==/);
  });
});

describe("X-13 / K-31: the gap versions are wired to their own constants", () => {
  const GAP_NAMES = [
    "HELD_GAP_HEADLINE",
    "QUANTITY_GAP_CELL",
    "QUANTITY_GAP_STATEMENT",
    "OPERATION_GAP_NOTE_DEFENSIVE",
    "OPERATION_GAP_NOTE_TRACE_ONLY",
    "ADVICE_HIT_COUNT_GAP",
    "ADVICE_EVALUATION_ROW_GAP",
    "CANDIDATE_GAP_COMPOSITION",
    "DECISION_CARD_GAP_SECOND_LINE_HIDDEN",
    "MATCHED_RULES_HEADING_GAP",
    "MATCHED_RULES_EMPTY_GAP",
    "ADVICE_CARD_GAP_TOP_NOTE",
    "VOLATILITY_CAP_GAP_NOTE",
    "VOLATILITY_CAP_GAP_LIST_NOTE",
    "VOLATILITY_CAP_VIOLATED_GAP_NOTE",
    "CANDIDATE_COVERAGE_GAP",
    "ENTRY_NO_DATA_GAP_STATEMENT",
    "ADVICE_CARD_XREF_GAP",
  ];

  it("every gap constant is used by at least one component or lib file besides its own definition", () => {
    const definitionFiles = new Set(["lib/adviceWording.ts", "lib/decisionCardWording.ts", "lib/oneLinerWording.ts", "lib/entryObservationWording.ts"]);
    for (const name of GAP_NAMES) {
      const users = filesWith(new RegExp(`\\b${name}\\b`)).filter((rel) => !definitionFiles.has(rel) || rel === "lib/adviceWording.ts" && name === "ADVICE_CARD_XREF_GAP");
      expect(users.length, name).toBeGreaterThan(0);
    }
  });

  it("W-12a: the advice card's gap branch references the gap constant by name (RC-1458, RC-1497)", () => {
    const card = file("position/[symbol]/AdviceCardView.tsx").code;
    expect(card).toContain("MATCHED_RULES_HEADING_GAP");
    expect(card).toContain("MATCHED_RULES_HEADING_UNUSABLE_BARS");
    expect(file("lib/adviceWording.ts").code).toMatch(/export const ADVICE_CARD_XREF_GAP =\s*"[^"]+";/);
  });

  it("W-19: the verdict layer's gap branch returns ADVICE_CARD_XREF_GAP; the page holds no W-19 literal", () => {
    const wording = file("lib/adviceWording.ts").code;
    expect(wording).toMatch(/case "gap":\s*return ADVICE_CARD_XREF_GAP;/);
    expect(wording).toMatch(/case "unusable":\s*return ADVICE_CARD_XREF_UNUSABLE_BARS;/);
    expect(file("position/[symbol]/page.tsx").code).not.toContain("免責事項請見上方操作摘要");
    expect((wording.match(/"insufficient_data"/g) ?? []).length).toBe(0);
  });

  it("「上述變動」 appears only in W-11 (gap) and the RC-763 second line", () => {
    expect(filesWith("上述變動")).toEqual(["lib/decisionCardWording.ts"]);
    expect((file("lib/decisionCardWording.ts").code.match(/上述變動/g) ?? []).length).toBe(2);
  });
});

describe("X-14: the suspect list has one source and the retracted RC-800 wording is gone", () => {
  it("no non-test source contains 「指標數值可能因此失真」", () => {
    expect(filesWith("指標數值可能因此失真")).toEqual([]);
  });

  it("only the three presentation sites read .suspects, each through the one summary function", () => {
    expect(filesWith(".suspects")).toEqual([
      "position/[symbol]/DecisionCard.tsx",
      "position/[symbol]/KeyLevelsPanel.tsx",
      "position/[symbol]/page.tsx",
    ]);
    for (const rel of ["position/[symbol]/DecisionCard.tsx", "position/[symbol]/KeyLevelsPanel.tsx", "position/[symbol]/page.tsx"]) {
      expect(file(rel).code, rel).toContain("summarizeSuspectedGaps(");
      expect(file(rel).code, rel).not.toMatch(/\.suspects\[/);
      expect(file(rel).code, rel).not.toMatch(/\.suspects\.(length|map|filter|reduce)/);
    }
    expect((file("lib/dailyBarsUsability.ts").code.match(/export function summarizeSuspectedGaps/g) ?? []).length).toBe(1);
  });

  it("the W-1 wording is not defined in the verdict module (RC-1492)", () => {
    expect(file("lib/dailyBarsUsability.ts").code).not.toContain("本區的指標不顯示");
    expect(filesWith("本區的指標不顯示")).toEqual(["lib/oneLinerWording.ts"]);
  });
});

describe("X-15: no index-symbol special case anywhere in the front end", () => {
  it("no TWII, no startsWith of a caret and no %5E comparison in non-test code", () => {
    expect(filesWith("TWII")).toEqual([]);
    expect(filesWith('startsWith("^")')).toEqual([]);
    expect(filesWith("%5E")).toEqual([]);
    const verdictSignature = file("lib/dailyBarsUsability.ts").code;
    expect(verdictSignature).toContain("export function evaluateDailyBarsUsability(bars: readonly Bar[], market: Market): DailyBarsUsability");
    expect(verdictSignature).not.toMatch(/isIndex/);
  });

  it("the page takes the symbol with no format check", () => {
    expect(file("position/[symbol]/page.tsx").code).toContain("const symbol = decodeURIComponent(params.symbol);");
  });
});

describe("range item 18: every reading place of the verdict status is an exhaustive switch", () => {
  it("each of the six switches on the verdict and ends with a never check", () => {
    const places: ReadonlyArray<readonly [string, RegExp]> = [
      ["position/[symbol]/page.tsx", /switch \(dailyBarsUsability\.status\)/],
      ["position/[symbol]/DecisionCard.tsx", /switch \(barsUsability\.status\)/],
      ["position/[symbol]/KeyLevelsPanel.tsx", /switch \(verdict\.status\)/],
      ["lib/keyLevels.ts", /switch \(verdict\.status\)/],
      ["lib/entryObservation.ts", /switch \(usability\.status\)/],
      ["lib/adviceWording.ts", /switch \(verdict\.status\)/],
    ];
    for (const [rel, pattern] of places) {
      const code = file(rel).code;
      expect(code, rel).toMatch(pattern);
      expect(code, rel).toMatch(/: never = /);
      expect(code, rel).toContain("default:");
    }
  });

  it("the other components read only the presentation variant (never a status)", () => {
    for (const rel of [
      "position/[symbol]/OperationSummaryPanel.tsx",
      "position/[symbol]/AdviceCardView.tsx",
      "position/[symbol]/LimitsCheckList.tsx",
      "position/[symbol]/EntryObservationPanel.tsx",
      "lib/operationSummary.ts",
    ]) {
      const code = file(rel).code;
      expect(code, rel).not.toMatch(/\.status\s*===\s*"(un)?usable"/);
      expect(code, rel).not.toMatch(/\.status\s*===\s*"gap"/);
      expect(code, rel).not.toMatch(/case "usable"/);
    }
  });

  it("the old boolean prop is gone from every non-test source", () => {
    for (const rel of [
      "position/[symbol]/page.tsx",
      "position/[symbol]/OperationSummaryPanel.tsx",
      "position/[symbol]/AdviceCardView.tsx",
      "position/[symbol]/LimitsCheckList.tsx",
    ]) {
      expect(file(rel).code, rel).not.toMatch(/\bbarsUnusable\b/);
    }
  });
});
