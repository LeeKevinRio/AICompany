/**
 * ADR-0045 F-2: whole-page tests of the daily-bar verdict states `empty` and unknown value (F-T14 to F-T18, K-12).
 * The unknown value cannot come out of the real evaluator, so `evaluateDailyBarsUsability` is replaced by a switch
 * that returns a forced value when one is set and the real result otherwise.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import {
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_CARD_XREF_INSUFFICIENT_DATA,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  ADVICE_OPPOSING_DIRECTIONS_NOTE,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  HELD_UNUSABLE_BARS_HEADLINE,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
} from "../adviceWording";
import { ADVICE_HIT_COUNT_UNUSABLE_BARS } from "../oneLinerWording";
import { DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN, QUANTITY_UNUSABLE_BARS_CELL } from "../decisionCardWording";
import { TECHNICAL_SECTION_NO_DATA_STATEMENT } from "../dailyBarsUsability";
import { buildDecisionCardUnusableBarsLine1 } from "../decisionCardWording";
import { buildLimitNotices } from "../limitNotices";
import { buildNotEvaluableLimitsNotice } from "../riskRemediationWording";
import type { AdviceCard, AdviceResponse, Bar, Market } from "../types";
import { KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE } from "../../position/[symbol]/KeyLevelsPanel";
import {
  NO_POSITIONS,
  badBars,
  barsResponse,
  candidateAdd,
  goodBars,
  heldAdd,
  heldConcentrationOnly,
  heldDowngradedHold,
  heldHold,
  heldReduce,
  heldStopLoss,
  heldTakeProfit,
  makeCard,
  makeLimits,
  makeResponse,
} from "../../position/[symbol]/__tests__/unusableBarsFixtures";

const forced = vi.hoisted(() => ({ value: undefined as unknown }));

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("../dailyBarsUsability", async (importOriginal) => {
  const real = await importOriginal<typeof import("../dailyBarsUsability")>();
  return {
    ...real,
    evaluateDailyBarsUsability: (bars: readonly Bar[], market: Market) =>
      forced.value === undefined ? real.evaluateDailyBarsUsability(bars, market) : forced.value,
  };
});

const { default: PositionDetailPage } = await import("../../position/[symbol]/page");

type StateName = "usable" | "unusable" | "empty" | "null" | "unknown";
const STATE_NAMES: readonly StateName[] = ["usable", "unusable", "empty", "null", "unknown"];
/** The two states that must present exactly like "unusable" (the unknown value is treated like it, fail-closed). */
const UNUSABLE_LIKE: ReadonlySet<StateName> = new Set<StateName>(["unusable", "unknown"]);

function render(state: StateName, advice: AdviceResponse): string {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const bars = state === "usable" ? goodBars() : state === "empty" ? [] : badBars();
  if (state !== "null") client.setQueryData(["bars", "2330", "TW"], barsResponse(bars));
  client.setQueryData(["advice", "2330", "TW"], advice);
  client.setQueryData(["positions"], NO_POSITIONS);
  forced.value = state === "unknown" ? { status: "some-future-state" } : undefined;
  try {
    return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
  } finally {
    forced.value = undefined;
  }
}

function count(html: string, needle: string): number {
  return html.split(needle).length - 1;
}

const LINE1 = buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE);

function opposingResponse(): AdviceResponse {
  const rule = (id: string, action: string, weight: number) => ({
    id,
    name: `fixture ${id}`,
    action,
    weight,
    weight_meaning: "fixture weight meaning",
    explanation: `fixture ${id} explanation`,
    invalidation: null,
  });
  return makeResponse(
    makeCard({
      action: "reduce",
      aggregated: "reduce",
      rules: [rule("d1", "reduce", 0.6), rule("c1", "add", 0.4)],
      directions: [
        { direction: "defensive", weight: 0.6, actions: ["reduce", "stop_loss", "take_profit"] },
        { direction: "constructive", weight: 0.4, actions: ["add"] },
      ],
    }),
    true,
  );
}

function insufficientCardWithLimits(): AdviceResponse {
  const limits = makeLimits().map((l) => (l.id === "sector_weight" ? { ...l, status: "not_evaluable" as const } : l));
  const card: AdviceCard = makeCard({
    action: "insufficient_data",
    aggregated: "insufficient_data",
    rules: [],
    directions: [],
    evaluation: { total_rules: 3, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: [] },
  });
  return makeResponse({ ...card, limits_check: limits }, true);
}

/** The list rows (`<li>`) of the risk limits list, keyed by "第 N 條". */
function listRow(html: string, index: number): string | null {
  const rows = html.split("<li ").slice(1);
  return rows.find((row) => row.includes(`第 ${index} 條・`) || row.includes(`第 <!-- -->${index}<!-- --> 條・`)) ?? null;
}

describe("F-T14: whole page, every verdict state (usable, unusable, empty, null, unknown value)", () => {
  for (const state of STATE_NAMES) {
    it(`${state}: technical section collapse and decision-card lines follow the 5.1 matrix`, () => {
      const html = render(state, heldReduce());
      // usable and null keep the section; unusable, empty and an unknown value collapse it to the one sentence.
      expect(count(html, TECHNICAL_SECTION_NO_DATA_STATEMENT)).toBe(state === "usable" || state === "null" ? 0 : 1);
      // The decision-card lines belong to unusable and the unknown value only (empty is not "bad bars").
      expect(count(html, LINE1)).toBe(UNUSABLE_LIKE.has(state) ? 1 : 0);
    });
  }

  it("the unknown value renders byte for byte like unusable on the same bars", () => {
    expect(render("unknown", heldReduce())).toBe(render("unusable", heldReduce()));
    expect(render("unknown", insufficientCardWithLimits())).toBe(render("unusable", insufficientCardWithLimits()));
  });

  it("empty (ok envelope with []) collapses the technical section but leaves the advice presentation unreplaced", () => {
    const html = render("empty", heldReduce());
    expect(count(html, TECHNICAL_SECTION_NO_DATA_STATEMENT)).toBe(1);
    expect(html).not.toContain(LINE1);
  });
});

describe("F-T15: W-20 opposing-directions note on the page, every verdict state", () => {
  for (const state of STATE_NAMES) {
    it(`${state}: the note appears exactly once`, () => {
      expect(count(render(state, opposingResponse()), ADVICE_OPPOSING_DIRECTIONS_NOTE)).toBe(1);
    });
  }
});

describe("F-T16: W-21 on the insufficient-data card, every verdict state", () => {
  for (const state of STATE_NAMES) {
    it(`${state}: W-21 appears once; decision-card line 1 only for unusable and the unknown value`, () => {
      const html = render(state, insufficientCardWithLimits());
      expect(count(html, ADVICE_CARD_XREF_INSUFFICIENT_DATA)).toBe(1);
      expect(count(html, LINE1)).toBe(UNUSABLE_LIKE.has(state) ? 1 : 0);
    });
  }

  it("unknown value: the main view of the insufficient-data card holds the verbatim line 1 (補 3.12)", () => {
    const html = render("unknown", insufficientCardWithLimits());
    expect(html).toContain(`<p class="mt-2 text-xs text-neutral-400">${LINE1}</p>`);
  });
});

describe("F-T17: insufficient-data card, limits notice and list, empty and unknown value", () => {
  it("empty counts the not-evaluable cap once (cap 4 is not added); the unknown value counts both like unusable", () => {
    const empty = render("empty", insufficientCardWithLimits());
    expect(empty).toContain(buildNotEvaluableLimitsNotice(1, false));
    expect(empty).not.toContain(buildNotEvaluableLimitsNotice(2, false));
    for (const state of ["unusable", "unknown"] as const) {
      const html = render(state, insufficientCardWithLimits());
      expect(html, state).toContain(buildNotEvaluableLimitsNotice(2, false));
    }
  });

  it("the limits list marks cap 4 as not evaluable for unusable and the unknown value, not for empty", () => {
    for (const state of STATE_NAMES) {
      const row = listRow(render(state, insufficientCardWithLimits()), 4);
      expect(row, state).not.toBeNull();
      expect(row!.includes("無法評估"), state).toBe(UNUSABLE_LIKE.has(state));
    }
  });
});

describe("F-T18: unknown value, buildLimitNotices third argument and P-1 on the page", () => {
  it("the third argument is true for the unknown value (the same set that marks cap 4 not evaluable in the list)", () => {
    const html = render("unknown", insufficientCardWithLimits());
    const card = insufficientCardWithLimits().advice!;
    expect(html).toContain(buildLimitNotices(card, "no_action", true).notEvaluableNotice ?? "never");
  });

  it("P-1: whenever the decision card prints line 1, the list's cap 4 row is marked not evaluable, in every state", () => {
    for (const state of STATE_NAMES) {
      const html = render(state, insufficientCardWithLimits());
      if (html.includes(LINE1)) {
        expect(listRow(html, 4)!, state).toContain("無法評估");
      }
    }
    expect(render("unknown", insufficientCardWithLimits()).includes(LINE1)).toBe(true);
  });
});

/** Every F-1 wording that belongs to the unusable presentation only (the same list F-T7 uses for its usable cells). */
const F1_UNUSABLE_STRINGS = [
  HELD_UNUSABLE_BARS_HEADLINE,
  QUANTITY_UNUSABLE_BARS_CELL,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  ADVICE_HIT_COUNT_UNUSABLE_BARS,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
];

const F_T7_FIXTURES: ReadonlyArray<readonly [string, () => AdviceResponse]> = [
  ["held hold", heldHold],
  ["held reduce", heldReduce],
  ["held take_profit", heldTakeProfit],
  ["held stop_loss", heldStopLoss],
  ["held add", heldAdd],
  ["held downgraded hold", heldDowngradedHold],
  ["held concentration only", heldConcentrationOnly],
  ["candidate add", candidateAdd],
];

describe("F-T7 (5.1 matrix): the empty column and the unknown value, cell by cell on the whole page", () => {
  for (const [name, make] of F_T7_FIXTURES) {
    it(`${name}: the unknown value presents byte for byte like unusable`, () => {
      expect(render("unknown", make())).toBe(render("unusable", make()));
    });

    it(`${name}: empty keeps the usable presentation (no F-1 wording) and only collapses the technical section`, () => {
      const html = render("empty", make());
      for (const text of F1_UNUSABLE_STRINGS) expect(html, text).not.toContain(text);
      expect(count(html, TECHNICAL_SECTION_NO_DATA_STATEMENT)).toBe(1);
    });

    it(`${name}: unusable still shows the F-1 wording (the control for the two cells above)`, () => {
      const html = render("unusable", make());
      expect(F1_UNUSABLE_STRINGS.some((text) => html.includes(text))).toBe(true);
    });
  }
});
