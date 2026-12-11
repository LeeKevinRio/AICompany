/**
 * RC-1131 / RC-1161: whole-module banned-term scan of `adviceWording.ts`.
 *
 * Two layers, complementary. Layer (B) is the one that matters; layer (A) is a
 * supplement.
 *
 * (B) Export exhaustiveness. Every runtime export of `adviceWording.ts` must be
 *     named in exactly one of the classified sets below. A new export that is
 *     not classified fails the name-set assertion, which is the missing link the
 *     two hand-listed scans (`adviceWording.test.ts`, `componentWordingScan.test.ts`)
 *     never had. Strings are scanned directly, `Record<string, string>` values
 *     one by one, and every function is called with the explicit representative
 *     arguments in `FUNCTION_CALLS` and its return value scanned. A function with
 *     no entry there fails. Only `FRONTEND_FORBIDDEN_TERMS` (the banned list
 *     itself) is excluded.
 * (A) Source text. `adviceWording.ts` is read as text, the
 *     `FRONTEND_FORBIDDEN_TERMS` array block is cut out and comments are
 *     stripped, then the rest is scanned. The only exemptions are that block and
 *     comments; there is no per-line allowlist. Failing to find the block
 *     boundaries, or an empty remainder, is a failure (never a silent green).
 *
 * Known limitations (do not read this file as a stronger guarantee than it is):
 *   - `stripComments` is a regex approximation: a `//` or comment opener inside
 *     a string literal can be cut wrongly.
 *   - A banned term split across a string concatenation (for example
 *     `"a" + "b"`) or assembled from another module's value is not caught by
 *     either layer on the source text; layer (B) only sees it if a listed call
 *     actually renders it.
 *   - Layer (B) only covers the arguments listed in `FUNCTION_CALLS`; output
 *     for other arguments, and any backend-supplied text, is not scanned.
 *   - Banned terms are plain substring matches; the bare "即時" check only
 *     looks at the character right before it.
 *
 * This file is one of three tests that guard `adviceWording.ts`. The other two
 * stay as they are: `adviceWording.test.ts` (hand-listed rendered output plus
 * verbatim pins) and `componentWordingScan.test.ts` (hand-listed F-1 / W-20 /
 * `RULE_INVALIDATION_DISCLOSURES` constants plus verbatim pins). Neither checks
 * that its list is complete; this file does.
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import * as adviceWording from "../adviceWording";
import { FRONTEND_FORBIDDEN_TERMS } from "../adviceWording";
import { findBareRealtimeClaims, stripComments } from "./wordingScanHelpers";

const BLOCK_START_MARKER = "export const FRONTEND_FORBIDDEN_TERMS";
const BLOCK_END_MARKER = "\n];";

/** The banned list itself legitimately contains every banned term. */
const EXCLUDED_EXPORTS: readonly string[] = ["FRONTEND_FORBIDDEN_TERMS"];

/** Exports that must be plain strings. */
const STRING_EXPORTS: readonly string[] = [
  "ADVICE_CARD_GAP_TOP_NOTE",
  "ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE",
  "ADVICE_CARD_XREF_GAP",
  "ADVICE_CARD_XREF_INSUFFICIENT_DATA",
  "ADVICE_CARD_XREF_UNUSABLE_BARS",
  "ADVICE_EVALUATION_ROW_GAP",
  "ADVICE_EVALUATION_ROW_UNUSABLE_BARS",
  "ADVICE_OPPOSING_DIRECTIONS_NOTE",
  "AS_OF_AGE_UNKNOWN_STATEMENT",
  "AS_OF_CALENDAR_UNCONFIRMED_STATEMENT",
  "AS_OF_DATE_UNKNOWN_FULL_STATEMENT",
  "AS_OF_DATE_UNKNOWN_STATEMENT",
  "CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE",
  "CANDIDATE_COVERAGE_GAP",
  "CANDIDATE_COVERAGE_UNUSABLE_BARS",
  "CANDIDATE_EVIDENCE_NOTICE",
  "CANDIDATE_GAP_COMPOSITION",
  "CANDIDATE_HEADING_LABEL",
  "CANDIDATE_NOT_SUPPORTIVE_TEXT",
  "CANDIDATE_NOT_SUPPORTIVE_TEXT_LEGACY",
  "CANDIDATE_QUANTITY_BASIS_NOTE",
  "CANDIDATE_SUPPORTIVE_DISCLAIMER",
  "CANDIDATE_UNUSABLE_BARS_COMPOSITION",
  "CONFIDENCE_PREFIX",
  "HELD_GAP_HEADLINE",
  "HELD_UNUSABLE_BARS_HEADLINE",
  "INSUFFICIENT_DATA_NO_EVALUATION",
  "MATCHED_RULES_EMPTY_GAP",
  "MATCHED_RULES_EMPTY_UNUSABLE_BARS",
  "MATCHED_RULES_HEADING_GAP",
  "MATCHED_RULES_HEADING_UNUSABLE_BARS",
  "NON_REALTIME_NOTICE",
  "NOT_HELD_BADGE",
  "OPERATION_GAP_NOTE_DEFENSIVE",
  "OPERATION_GAP_NOTE_TRACE_ONLY",
  "OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE",
  "OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY",
  "QUANTITY_GAP_STATEMENT",
  "QUANTITY_RANGE_ABSENCE_TEXT",
  "QUANTITY_RANGE_ABSENT_SHORT",
  "QUANTITY_UNUSABLE_BARS_STATEMENT",
  "RULE_BASIS_PREFIX",
  "RULE_SOURCE_CHIP",
  "VOLATILITY_CAP_GAP_LIST_NOTE",
  "VOLATILITY_CAP_GAP_NOTE",
  "VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE",
  "VOLATILITY_CAP_UNUSABLE_BARS_NOTE",
  "VOLATILITY_CAP_VIOLATED_GAP_NOTE",
  "VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE",
];

/** Exports that must be plain objects whose values are all strings. */
const RECORD_EXPORTS: readonly string[] = [
  "HELD_ACTION_LABELS",
  "HELD_ACTION_LABELS_LEGACY",
  "RULE_INVALIDATION_DISCLOSURES",
];

interface FunctionCall {
  /** Arguments of one representative call. */
  readonly args: readonly unknown[];
  /** True only for a call that is meant to return `null` (nothing to scan). */
  readonly returnsNull?: boolean;
}

/**
 * Explicit representative arguments per function export. A function export with
 * no entry here (or an entry with no calls) fails, so a new function cannot be
 * added without deciding what to call it with.
 */
const FUNCTION_CALLS: Readonly<Record<string, readonly FunctionCall[]>> = {
  buildAsOfStatement: [{ args: ["2026-08-04"] }],
  buildAttributedHeadline: [
    { args: ["add"] },
    { args: ["hold"] },
    { args: ["reduce"] },
    { args: ["take_profit"] },
    { args: ["stop_loss"] },
    { args: ["insufficient_data"] },
  ],
  buildCandidateCoverageStatement: [{ args: [0.75, 4] }, { args: [1, 0] }, { args: [0, 12] }],
  buildCandidateSupportiveComposition: [{ args: [0] }, { args: [3] }],
  buildRulesStatement: [{ args: ["1.0.2"] }],
  buildStaleDataProminentNotice: [{ args: ["2026-08-04", 15] }],
  pickAdviceCardXrefInsufficientLayer: [
    { args: [true, null] },
    { args: [true, "unusable"] },
    { args: [false, null], returnsNull: true },
  ],
  // W-19 second layer (ADR-0045 F-3, RC-1016 item 6): the verdict is the only input.
  pickAdviceCardXrefVerdictLayer: [
    { args: [{ status: "unusable" }] },
    { args: [{ status: "gap", suspects: [{ previousDate: "2026-01-02", date: "2026-01-03", changePct: 12 }] }] },
    { args: [{ status: "usable" }], returnsNull: true },
    { args: [{ status: "empty" }], returnsNull: true },
    { args: [null], returnsNull: true },
  ],
  summaryConfidenceLabel: [{ args: ["low"] }, { args: ["medium"] }, { args: ["high"] }],
};

/** Every banned-term hit plus every bare "即時" claim found in `text`. */
function collectViolations(text: string, terms: readonly string[] = FRONTEND_FORBIDDEN_TERMS): string[] {
  const violations: string[] = [];
  for (const term of terms) {
    if (text.includes(term)) {
      violations.push(`banned term ${JSON.stringify(term)}`);
    }
  }
  for (const context of findBareRealtimeClaims(text)) {
    violations.push(`bare "即時" in ${JSON.stringify(context)}`);
  }
  return violations;
}

/** Names present in `actual` but not classified, and classified but not present. */
function classificationProblems(
  actual: readonly string[],
  classified: readonly string[],
): { unclassified: string[]; missing: string[] } {
  const classifiedSet = new Set(classified);
  const actualSet = new Set(actual);
  return {
    unclassified: actual.filter((name) => !classifiedSet.has(name)).sort(),
    missing: classified.filter((name) => !actualSet.has(name)).sort(),
  };
}

/**
 * Layer (A): drops the banned-list array block, then comments. Throws instead of
 * returning a weak result when the block boundaries are not found or nothing is
 * left to scan.
 */
function sourceWithoutExemptions(source: string): string {
  const start = source.indexOf(BLOCK_START_MARKER);
  if (start === -1) {
    throw new Error(`start of the banned-term block not found (${BLOCK_START_MARKER})`);
  }
  const end = source.indexOf(BLOCK_END_MARKER, start);
  if (end === -1) {
    throw new Error("end of the banned-term block not found");
  }
  const remainder = stripComments(source.slice(0, start) + source.slice(end + BLOCK_END_MARKER.length));
  if (remainder.trim().length === 0) {
    throw new Error("nothing left to scan after removing the block and comments");
  }
  return remainder;
}

const exportsByName = adviceWording as unknown as Record<string, unknown>;
const exportNames = Object.keys(exportsByName).sort();
const CLASSIFIED_NAMES: readonly string[] = [
  ...EXCLUDED_EXPORTS,
  ...STRING_EXPORTS,
  ...RECORD_EXPORTS,
  ...Object.keys(FUNCTION_CALLS),
];

/** Every rendered string for one export, or a thrown error describing the misclassification. */
function renderedStrings(name: string): string[] {
  const value = exportsByName[name];
  if (STRING_EXPORTS.includes(name)) {
    expect(typeof value, `${name} is classified as a string export`).toBe("string");
    return [value as string];
  }
  if (RECORD_EXPORTS.includes(name)) {
    expect(typeof value === "object" && value !== null, `${name} is classified as a record export`).toBe(true);
    const values = Object.values(value as Record<string, unknown>);
    expect(values.length, `${name} must not be an empty record`).toBeGreaterThan(0);
    for (const item of values) {
      expect(typeof item, `${name} must only hold string values`).toBe("string");
    }
    return values as string[];
  }
  const calls = FUNCTION_CALLS[name] ?? [];
  expect(typeof value, `${name} is classified as a function export`).toBe("function");
  expect(calls.length, `${name} needs at least one entry in FUNCTION_CALLS`).toBeGreaterThan(0);
  const fn = value as (...args: unknown[]) => unknown;
  const results: string[] = [];
  for (const call of calls) {
    const result = fn(...call.args);
    if (call.returnsNull === true) {
      expect(result, `${name}(${JSON.stringify(call.args)}) is listed as returning null`).toBeNull();
    } else {
      expect(typeof result, `${name}(${JSON.stringify(call.args)}) must return a string`).toBe("string");
      results.push(result as string);
    }
  }
  expect(results.length, `${name} must have at least one call that returns a string`).toBeGreaterThan(0);
  return results;
}

describe("adviceWording.ts full scan: scanner self-tests", () => {
  it("the banned list is non-empty and contains the term used by these self-tests", () => {
    expect(FRONTEND_FORBIDDEN_TERMS.length).toBeGreaterThan(0);
    expect(FRONTEND_FORBIDDEN_TERMS).toContain("保證");
  });

  it("a string containing a banned term is a violation", () => {
    expect(collectViolations("這個做法保證獲利。")).not.toEqual([]);
  });

  it("a string containing a bare 即時 is a violation, while 非即時 is not", () => {
    expect(collectViolations("提供即時報價。")).not.toEqual([]);
    expect(collectViolations("本產品非即時報價系統。")).toEqual([]);
  });

  it("an export name that is not classified is reported", () => {
    const problems = classificationProblems([...CLASSIFIED_NAMES, "BRAND_NEW_EXPORT"], CLASSIFIED_NAMES);
    expect(problems.unclassified).toEqual(["BRAND_NEW_EXPORT"]);
    expect(problems.missing).toEqual([]);
  });

  it("a classified name that no longer exists is reported", () => {
    const problems = classificationProblems(CLASSIFIED_NAMES.slice(1), CLASSIFIED_NAMES);
    expect(problems.missing).toEqual([CLASSIFIED_NAMES[0]]);
  });

  it("source layer: a banned literal outside the block is a violation, inside the block or a comment it is not", () => {
    const block = `export const FRONTEND_FORBIDDEN_TERMS: readonly string[] = [\n  "保證",\n];\n`;
    const clean = `// comment may say 保證\nexport const A = "ok";\n${block}`;
    expect(collectViolations(sourceWithoutExemptions(clean))).toEqual([]);
    const dirty = `export const A = "保證獲利";\n${block}`;
    expect(collectViolations(sourceWithoutExemptions(dirty))).not.toEqual([]);
    const dirtyRealtime = `export const A = "即時報價";\n${block}`;
    expect(collectViolations(sourceWithoutExemptions(dirtyRealtime))).not.toEqual([]);
  });

  it("source layer: missing block boundaries or an empty remainder fail", () => {
    expect(() => sourceWithoutExemptions('export const A = "ok";\n')).toThrow(/start of the banned-term block/);
    expect(() => sourceWithoutExemptions('export const FRONTEND_FORBIDDEN_TERMS = [\n  "x",\n')).toThrow(
      /end of the banned-term block/,
    );
    expect(() => sourceWithoutExemptions("// only a comment\nexport const FRONTEND_FORBIDDEN_TERMS = [\n];")).toThrow(
      /nothing left to scan/,
    );
  });
});

describe("adviceWording.ts full scan: (B) export exhaustiveness", () => {
  it("the set of runtime export names equals the set of classified names", () => {
    expect(classificationProblems(exportNames, CLASSIFIED_NAMES)).toEqual({ unclassified: [], missing: [] });
  });

  it("the classified sets do not overlap", () => {
    expect(new Set(CLASSIFIED_NAMES).size).toBe(CLASSIFIED_NAMES.length);
  });

  const scannedNames = exportNames.filter((name) => !EXCLUDED_EXPORTS.includes(name));

  it.each(scannedNames)("%s renders no banned term and no bare 即時", (name) => {
    const violations = renderedStrings(name).flatMap((text) => collectViolations(text));
    expect(violations).toEqual([]);
  });
});

describe("adviceWording.ts full scan: (A) source text", () => {
  const source = readFileSync(fileURLToPath(new URL("../adviceWording.ts", import.meta.url)), "utf-8");

  it("the source has no banned term and no bare 即時 outside the banned-list block and comments", () => {
    expect(collectViolations(sourceWithoutExemptions(source))).toEqual([]);
  });
});
