/**
 * ADR-0045 F-3 page-level matrix (supplement 5.8): F-T7 gap column, F-T9 supplement, F-T13, F-T16, F-T18, F-T19, F-T20
 * and F-T21 (page layer), RC-770 H1, RC-1016 items 5 to 12. Everything renders the whole position page (or the
 * component under test) from seeded query data; nothing is stubbed except the router and `next/dynamic`.
 */
import { createElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ADVICE_CARD_GAP_TOP_NOTE,
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_CARD_XREF_GAP,
  ADVICE_CARD_XREF_INSUFFICIENT_DATA,
  ADVICE_CARD_XREF_UNUSABLE_BARS,
  ADVICE_EVALUATION_ROW_GAP,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  CANDIDATE_COVERAGE_GAP,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  CANDIDATE_GAP_COMPOSITION,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  HELD_GAP_HEADLINE,
  HELD_UNUSABLE_BARS_HEADLINE,
  MATCHED_RULES_EMPTY_GAP,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_GAP,
  OPERATION_GAP_NOTE_DEFENSIVE,
  OPERATION_GAP_NOTE_TRACE_ONLY,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  QUANTITY_GAP_STATEMENT,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  VOLATILITY_CAP_GAP_LIST_NOTE,
  VOLATILITY_CAP_GAP_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
  VOLATILITY_CAP_VIOLATED_GAP_NOTE,
  VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE,
} from "../../../lib/adviceWording";
import {
  DECISION_CARD_GAP_SECOND_LINE,
  DECISION_CARD_GAP_SECOND_LINE_HIDDEN,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  QUANTITY_GAP_CELL,
  QUANTITY_UNUSABLE_BARS_CELL,
  buildDecisionCardGapLine1,
  buildDecisionCardUnusableBarsLine1,
} from "../../../lib/decisionCardWording";
import {
  ENTRY_BASIS_RULES,
  ENTRY_NO_DATA_GAP_STATEMENT,
  ENTRY_NO_DATA_STATEMENT,
  buildConditionCount,
  buildEntryBasisRange,
} from "../../../lib/entryObservationWording";
import { buildLimitNotices } from "../../../lib/limitNotices";
import { ADVICE_OPPOSING_DIRECTIONS_NOTE } from "../../../lib/adviceWording";
import { buildNotEvaluableLimitsNotice } from "../../../lib/riskRemediationWording";
import { ADVICE_HIT_COUNT_GAP, ADVICE_HIT_COUNT_UNUSABLE_BARS, buildTechOneLiner, buildTechnicalSectionGapStatement } from "../../../lib/oneLinerWording";
import { ADVICE_CARD_XREF_TO_SUMMARY } from "../../../lib/sectionTaglines";
import { TECHNICAL_SECTION_NO_DATA_STATEMENT, evaluateDailyBarsUsability } from "../../../lib/dailyBarsUsability";
import type { DailyBarsUsability } from "../../../lib/dailyBarsUsability";
import { VOLATILITY_CAP_ID } from "../../../lib/limitNotices";
import type { AdviceResponse, Bar, Market } from "../../../lib/types";
import {
  KEY_LEVELS_FALSE_NEGATIVE_STATEMENT,
  KEY_LEVELS_LADDER_RUNG_CLOSE,
  KEY_LEVELS_NO_DATA_STATEMENT,
  KEY_LEVELS_STOP_CARD_TITLE,
  KEY_LEVELS_USABLE_DETECTION_NOTICE,
  buildKeyLevelsGapStatement,
  fmtPct,
} from "../KeyLevelsPanel";
import { DecisionCardBody } from "../DecisionCard";
import { SummaryBody } from "../OperationSummaryPanel";
import { buildOperationSummary } from "../../../lib/operationSummary";
import { KeyLevelsPanel } from "../KeyLevelsPanel";
import { calmBars, changeText, gapBars } from "./gapFixtures";
import {
  META,
  NO_POSITIONS,
  barsResponse,
  candidateAdd,
  heldAdd,
  heldHold,
  heldReduce,
  makeCard,
  makeLimits,
  makeResponse,
} from "./unusableBarsFixtures";

const route = vi.hoisted(() => ({ market: "TW" }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams(`market=${route.market}`),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

afterEach(() => {
  route.market = "TW";
});

// -------------------------------------------------------------------------------------------------
// helpers
// -------------------------------------------------------------------------------------------------

function renderPage(bars: Bar[] | null, advice: AdviceResponse, market: Market = "TW"): string {
  route.market = market;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (bars !== null) client.setQueryData(["bars", "2330", market], { ...barsResponse(bars), market });
  client.setQueryData(["advice", "2330", market], { ...advice, market });
  client.setQueryData(["positions"], NO_POSITIONS);
  // The signals query is settled with an insufficient-data envelope so the entry panel is not "pending".
  client.setQueryData(["signals", "2330", market], {
    symbol: "2330",
    market,
    status: "insufficient_data",
    reason: SIGNALS_REASON,
    data: META,
    as_of: "x",
    signals: null,
  });
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
}

const SIGNALS_REASON = "SIGNALS-REASON-MARK";

function count(html: string, needle: string): number {
  return needle === "" ? 0 : html.split(needle).length - 1;
}

/** The advice section's details element up to the end of the page (the card and everything after it). */
function adviceRegion(html: string): string {
  const at = html.indexOf('<details class="group rounded-lg border border-neutral-800">');
  expect(at, "the advice card details element").toBeGreaterThan(-1);
  return html.slice(at);
}

/** The key-levels panel section (from its heading to the entry-observation heading). */
function keyLevelsRegion(html: string): string {
  const at = html.indexOf("關鍵價位參考</h2>");
  expect(at, "key-levels heading").toBeGreaterThan(-1);
  const end = html.indexOf("六項觀察條件</h2>", at + 5);
  return html.slice(at, end > at ? end : undefined);
}

const CONTAINER_OPEN = '<div class="space-y-3 border-t border-neutral-800 p-5">';
const XREF_CLASS = "text-xs text-neutral-400";

const EIGHT_WORDS = ["偵測到公司行動", "確認", "已除權", "資料錯誤", "未偵測到", "沒有公司行動", "已檢查", "已還原"];
const RC860_OLD =
  "未持有此標的，或持有狀態未定時，本條一律無法判定，不因未命中而視為成立；沒有可用日線時，本條也無法判定。";
const RC860_NEW = ENTRY_BASIS_RULES.qualifier ?? "";
const RC803_NEW = buildEntryBasisRange(null).qualifier ?? "";

/** One jump at index 90 of 100 bars: k = 1, inside the last 252 bars. */
const BARS_K1 = gapBars(100, [90]);
/** Two jumps (up at 60, back down at 90): k = 2. */
const BARS_K2 = gapBars(100, [60, 90]);
/** 300 bars with the only jump at index 20: the suspect pair is older than the last 252 bars. */
const BARS_OLD = gapBars(300, [20]);

function k1Line1(): string {
  return buildDecisionCardGapLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE, {
    count: 1,
    date: BARS_K1[90]!.date,
    change: changeText(BARS_K1, 90),
  });
}

function w2(bars: Bar[], jumpIndexes: number[]): string {
  const last = jumpIndexes[jumpIndexes.length - 1]!;
  return buildKeyLevelsGapStatement({
    count: jumpIndexes.length,
    date: bars[last]!.date,
    change: changeText(bars, last),
  });
}

function heldNoRules(): AdviceResponse {
  const card = makeCard({
    action: "hold",
    aggregated: "hold",
    rules: [],
    directions: [{ direction: "neutral", weight: 0.5, actions: ["hold"] }],
  });
  return makeResponse(card, true);
}

function withCap4(response: AdviceResponse, status: "passed" | "violated" | "not_evaluable"): AdviceResponse {
  const card = response.advice;
  if (card === null) throw new Error("card expected");
  return {
    ...response,
    advice: {
      ...card,
      limits_check: makeLimits().map((l) => (l.id === VOLATILITY_CAP_ID ? { ...l, status, detail: "DETAIL-4" } : l)),
    },
  };
}

const BRANCHES: ReadonlyArray<{ name: string; kind: "held-defensive" | "held-replaced" | "candidate"; make: () => AdviceResponse }> = [
  { name: "held defensive", kind: "held-defensive", make: heldReduce },
  { name: "held non-defensive", kind: "held-replaced", make: heldHold },
  { name: "candidate", kind: "candidate", make: candidateAdd },
];

/** The unusable-version literals that must never appear on a gap page (W-12a is the approved same-characters case). */
const UNUSABLE_LITERALS: readonly string[] = [
  HELD_UNUSABLE_BARS_HEADLINE,
  QUANTITY_UNUSABLE_BARS_CELL,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  ADVICE_HIT_COUNT_UNUSABLE_BARS,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  ENTRY_NO_DATA_STATEMENT,
  TECHNICAL_SECTION_NO_DATA_STATEMENT,
  KEY_LEVELS_NO_DATA_STATEMENT,
  buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE),
  "目前沒有可用的日線資料",
  "判定為不可用",
];

// -------------------------------------------------------------------------------------------------
// F-T7 gap column, F-T9 supplement, F-T21 page layer
// -------------------------------------------------------------------------------------------------

describe("gap page (TW, k = 1): the 5.1 gap column on the whole page, per branch", () => {
  for (const branch of BRANCHES) {
    it(`${branch.name}: technical section, key levels, entry observation`, () => {
      const html = renderPage(BARS_K1, branch.make());
      // technical section: the K-line stays, W-1 once in the main view, none of the collapsed pieces
      expect(count(html, buildTechnicalSectionGapStatement(BARS_K1[90]!.date, changeText(BARS_K1, 90)))).toBe(1);
      expect(html).toContain('aria-label="日K線與均線圖"');
      expect(html).not.toContain("均線資料不足");
      expect(html).not.toContain(buildTechOneLiner(100, "1,300.00"));
      expect(html).not.toContain("近 100 根日線，收盤");
      expect(html).toContain("共 100 根日線");
      expect(html).not.toContain(TECHNICAL_SECTION_NO_DATA_STATEMENT);
      // key levels: W-2 (single version) once, the false-negative sentence once on the whole page
      expect(count(html, w2(BARS_K1, [90]))).toBe(1);
      expect(count(html, KEY_LEVELS_FALSE_NEGATIVE_STATEMENT)).toBe(1);
      expect(count(html, KEY_LEVELS_NO_DATA_STATEMENT)).toBe(0);
      expect(count(html, KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
      // entry observation: W-3 once, no old no-data sentence, no count sentence
      expect(count(html, ENTRY_NO_DATA_GAP_STATEMENT)).toBe(1);
      expect(count(html, ENTRY_NO_DATA_STATEMENT)).toBe(0);
      expect(html).not.toContain(buildConditionCount(0, 6));
      // the standing footer sentences: the old RC-860 sentence is gone, the rewrite is shown exactly once (not hidden)
      expect(count(html, RC860_OLD)).toBe(0);
      expect(count(html, RC860_NEW)).toBe(1);
      expect(count(html, RC803_NEW)).toBe(1);
    });

    it(`${branch.name}: no unusable-version literal appears anywhere on the page`, () => {
      const html = renderPage(BARS_K1, branch.make());
      for (const literal of UNUSABLE_LITERALS) expect(html, literal).not.toContain(literal);
    });
  }

  it("the whole page carries no page-level negative the RC-1499 list forbids (W-2, RC-763, W-22 are exempt by name)", () => {
    const html = renderPage(BARS_K1, heldHold());
    for (const gapOnly of [HELD_GAP_HEADLINE, ADVICE_HIT_COUNT_GAP, ADVICE_CARD_GAP_TOP_NOTE]) {
      expect(count(html, gapOnly), gapOnly).toBeGreaterThanOrEqual(1);
    }
    // the signals insufficient panel sits at the chips position in a normal page; in gap it is not shown (T-7)
    expect(html).not.toContain(SIGNALS_REASON);
    for (const word of EIGHT_WORDS) {
      expect(buildKeyLevelsGapStatement({ count: 1, date: "d", change: "x" }), word).not.toContain(word);
    }
  });
});

describe("RC-770 H1 (decision card, gap): lines, number cells, quantity cell", () => {
  for (const branch of BRANCHES) {
    it(`${branch.name}: line 1 is RC-763 (single version) once, in the main view; the number cells are dashes`, () => {
      const html = renderPage(BARS_K1, branch.make());
      expect(count(html, k1Line1())).toBe(1);
      expect(html).toContain(`${KEY_LEVELS_LADDER_RUNG_CLOSE}`);
      // the quantity cell shows W-5a, and no quantity range and no restore-compliance alert
      expect(count(html, QUANTITY_GAP_CELL)).toBeGreaterThanOrEqual(1);
      expect(html).not.toContain("500 ~ 1000");
      expect(html).not.toContain("以「單一標的佔比上限」為最小可用額度換算");
      expect(html).not.toContain('role="alert" class="mt-3 rounded-md border border-rose-800');
    });

    it(`${branch.name}: line 2 follows the branch (A version for held defensive, W-11 otherwise) and comes from the same boolean as line 1`, () => {
      const html = renderPage(BARS_K1, branch.make());
      const a = count(html, DECISION_CARD_GAP_SECOND_LINE);
      const w11 = count(html, DECISION_CARD_GAP_SECOND_LINE_HIDDEN);
      if (branch.kind === "held-defensive") {
        expect([a, w11]).toEqual([1, 0]);
      } else {
        expect([a, w11]).toEqual([0, 1]);
      }
      // line 1 sits right above line 2 (same size, main view)
      const line1At = html.indexOf(k1Line1());
      const line2 = branch.kind === "held-defensive" ? DECISION_CARD_GAP_SECOND_LINE : DECISION_CARD_GAP_SECOND_LINE_HIDDEN;
      const between = html.slice(line1At + k1Line1().length, html.indexOf(line2));
      expect(between).toBe('</p><p class="mt-1 text-xs text-neutral-400">');
    });
  }

  it("k >= 2: line 1 is the multiple version, W-2 the multiple version, and both name the latest pair", () => {
    const html = renderPage(BARS_K2, heldHold());
    const line1 = buildDecisionCardGapLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE, {
      count: 2,
      date: BARS_K2[90]!.date,
      change: changeText(BARS_K2, 90),
    });
    expect(count(html, line1)).toBe(1);
    expect(count(html, w2(BARS_K2, [60, 90]))).toBe(1);
    expect(count(html, buildTechnicalSectionGapStatement(BARS_K2[90]!.date, changeText(BARS_K2, 90)))).toBe(1);
    expect(count(html, k1Line1())).toBe(0);
  });

  it("all three places take {k}, {d} and {x} from the same latest pair (X-14)", () => {
    const html = renderPage(BARS_K2, candidateAdd());
    const date = BARS_K2[90]!.date;
    const change = changeText(BARS_K2, 90);
    expect(change).toBe(fmtPct((Number(BARS_K2[90]!.close) / Number(BARS_K2[89]!.close) - 1) * 100));
    for (const fragment of [`最近一處是 ${date}，該日收盤價與前一根日線的收盤價相比變動 ${change}。`, `最近一處是 ${date}，與前一根日線的收盤價相比變動 ${change}；`, `最近一處是 ${date}，變動 ${change}，`]) {
      expect(count(html, fragment), fragment).toBe(1);
    }
    expect(count(html, "日線中有 2 處相鄰兩根的收盤價變動幅度較大")).toBe(2);
  });

  it("no_price and non-TW: neither line 1 nor W-11 appears (RC-770 H1 item 4)", () => {
    const noPrice = makeResponse(
      { ...(heldHold().advice!), }, true,
    );
    const insufficient: AdviceResponse = { ...noPrice, status: "insufficient_data", reason: "資料不足，無法計算。", advice: null };
    const html = renderPage(BARS_K1, insufficient);
    expect(html).not.toContain("兩格不顯示數字：");
    expect(html).not.toContain(DECISION_CARD_GAP_SECOND_LINE_HIDDEN);
    const us = renderPage(BARS_K1, candidateAdd(), "US");
    expect(us).not.toContain("兩格不顯示數字：");
    expect(us).not.toContain(DECISION_CARD_GAP_SECOND_LINE_HIDDEN);
  });
});

describe("gap page: operation summary, advice card, limits list, footer (F-T21 page layer)", () => {
  it("W-6a on a held defensive card; W-6b on held non-defensive and candidate cards; W-5b, W-4, W-10 in their places", () => {
    const defensive = renderPage(BARS_K1, heldReduce());
    expect(count(defensive, OPERATION_GAP_NOTE_DEFENSIVE)).toBe(1);
    expect(count(defensive, OPERATION_GAP_NOTE_TRACE_ONLY)).toBe(0);
    const heldNon = renderPage(BARS_K1, heldHold());
    expect(count(heldNon, OPERATION_GAP_NOTE_TRACE_ONLY)).toBeGreaterThanOrEqual(1);
    expect(count(heldNon, OPERATION_GAP_NOTE_DEFENSIVE)).toBe(0);
    expect(count(heldNon, HELD_GAP_HEADLINE)).toBeGreaterThanOrEqual(1);
    const candidate = renderPage(BARS_K1, candidateAdd());
    expect(count(candidate, OPERATION_GAP_NOTE_TRACE_ONLY)).toBeGreaterThanOrEqual(1);
    expect(count(candidate, CANDIDATE_GAP_COMPOSITION)).toBeGreaterThanOrEqual(1);
    for (const html of [heldNon, candidate]) expect(count(html, QUANTITY_GAP_STATEMENT)).toBe(1);
  });

  it("advice card: W-7 in the summary, W-13 on the card body, W-8 for the evaluation row, W-12a and W-12b", () => {
    for (const branch of BRANCHES) {
      const html = renderPage(BARS_K1, branch.make());
      const region = adviceRegion(html);
      expect(count(html, ADVICE_HIT_COUNT_GAP), branch.name).toBe(1);
      expect(count(region, ADVICE_CARD_GAP_TOP_NOTE), branch.name).toBe(1);
      expect(count(region, ADVICE_EVALUATION_ROW_GAP), branch.name).toBe(1);
      expect(count(region, MATCHED_RULES_HEADING_GAP), branch.name).toBe(1);
    }
    const none = renderPage(BARS_K1, heldNoRules());
    expect(count(adviceRegion(none), MATCHED_RULES_EMPTY_GAP)).toBe(1);
  });

  it("cap 4: W-14a when passed, W-14c (no 'cannot be evaluated', no W-14a in the same row) when violated", () => {
    const passed = renderPage(BARS_K1, withCap4(heldHold(), "passed"));
    expect(count(passed, VOLATILITY_CAP_GAP_NOTE)).toBe(1);
    expect(count(passed, VOLATILITY_CAP_VIOLATED_GAP_NOTE)).toBe(0);
    const violated = renderPage(BARS_K1, withCap4(heldHold(), "violated"));
    expect(count(violated, VOLATILITY_CAP_VIOLATED_GAP_NOTE)).toBe(1);
    expect(count(violated, VOLATILITY_CAP_GAP_NOTE)).toBe(0);
    const row = violated.slice(violated.indexOf(VOLATILITY_CAP_VIOLATED_GAP_NOTE) - 600, violated.indexOf(VOLATILITY_CAP_VIOLATED_GAP_NOTE) + 200);
    expect(row).toContain("已違反");
    expect(row).not.toContain("無法評估");
  });

  it("the list-level W-14b appears when cap 4 cannot be identified (fail-closed)", () => {
    const response = heldHold();
    const card = response.advice!;
    const dropped: AdviceResponse = { ...response, advice: { ...card, limits_check: makeLimits().filter((l) => l.id !== VOLATILITY_CAP_ID) } };
    const html = renderPage(BARS_K1, dropped);
    expect(count(html, VOLATILITY_CAP_GAP_LIST_NOTE)).toBe(1);
    expect(count(html, VOLATILITY_CAP_GAP_NOTE)).toBe(0);
  });

  it("candidate footer: W-15 replaces the coverage sentence; held shows no coverage sentence", () => {
    expect(count(renderPage(BARS_K1, candidateAdd()), CANDIDATE_COVERAGE_GAP)).toBe(1);
    expect(count(renderPage(BARS_K1, heldHold()), CANDIDATE_COVERAGE_GAP)).toBe(0);
  });

  it("W-19 premise (RC-1016 item 9, supplement 2.6): unusable and gap, all three branches: the summary's details render the card's own disclaimer, not empty after trim", () => {
    for (const presentation of ["unusable", "gap"] as const) {
      for (const branch of BRANCHES) {
        const response = branch.make();
        const card = response.advice!;
        const model = buildOperationSummary(response);
        expect(model.kind, `${presentation} / ${branch.name}`).not.toBe("no_action");
        if (model.kind !== "held" && model.kind !== "candidate") throw new Error("held or candidate expected");
        expect(model.required.disclaimer, `${presentation} / ${branch.name}`).toBe(card.disclaimer);
        expect(model.required.disclaimer.trim(), `${presentation} / ${branch.name}`).not.toBe("");
        const html = renderToStaticMarkup(createElement(SummaryBody, { response, barsPresentation: presentation }));
        expect(html, `${presentation} / ${branch.name}`).toContain(card.disclaimer);
      }
    }
  });
});

describe("W-19 on the whole page (F-T13, RC-1016 items 5 to 12)", () => {
  function firstLineOf(html: string): string {
    const region = adviceRegion(html);
    const at = region.indexOf(CONTAINER_OPEN);
    expect(at).toBeGreaterThan(-1);
    const rest = region.slice(at + CONTAINER_OPEN.length);
    const m = /^<p class="([^"]*)">([^<]*)<\/p>/.exec(rest);
    expect(m, "the first child of the expanded container is the cross-reference paragraph").not.toBeNull();
    return `${m![1]}|${m![2]}`;
  }

  it("usable and empty bars keep the original sentence; an unusable verdict gets the W-19 unusable version; gap gets the W-19 gap version", () => {
    const usable = renderPage(calmBars(100), heldHold());
    expect(firstLineOf(usable)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_TO_SUMMARY}`);
    const empty = renderPage([], heldHold());
    expect(firstLineOf(empty)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_TO_SUMMARY}`);
    const noBars = renderPage(null, heldHold());
    expect(firstLineOf(noBars)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_TO_SUMMARY}`);
    const unusable = renderPage(calmBars(100).map((b, i) => (i === 40 ? { ...b, close: "0" } : b)), heldHold());
    expect(firstLineOf(unusable)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_UNUSABLE_BARS}`);
    const gap = renderPage(BARS_K1, heldHold());
    expect(firstLineOf(gap)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_GAP}`);
  });

  it("the W-19 sentence appears once on the whole page, is not inside a nested details, and is identical for all three branches", () => {
    const lines = new Set<string>();
    for (const branch of BRANCHES) {
      const html = renderPage(BARS_K1, branch.make());
      expect(count(html, ADVICE_CARD_XREF_GAP), branch.name).toBe(1);
      expect(html, branch.name).not.toContain(ADVICE_CARD_XREF_TO_SUMMARY);
      const region = adviceRegion(html);
      const upToLine = region.slice(0, region.indexOf(ADVICE_CARD_XREF_GAP));
      expect(count(upToLine, "<details"), branch.name).toBe(1);
      expect(count(upToLine, "</details>"), branch.name).toBe(0);
      lines.add(firstLineOf(html));
    }
    expect(lines.size).toBe(1);
  });

  it("the same page for an insufficient-data card keeps W-21 as the first line in the gap state", () => {
    const card = makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: [],
      directions: [],
      evaluation: { total_rules: 12, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: [] },
    });
    const html = renderPage(BARS_K1, makeResponse(card, true));
    expect(firstLineOf(html)).toBe(`${XREF_CLASS}|${ADVICE_CARD_XREF_INSUFFICIENT_DATA}`);
    expect(html).not.toContain(ADVICE_CARD_XREF_GAP);
    // F-T16: the decision card main view still carries RC-763 line 1, and there is no second line for no_action
    expect(count(html, k1Line1())).toBe(1);
    expect(html).not.toContain(DECISION_CARD_GAP_SECOND_LINE);
    expect(html).not.toContain(DECISION_CARD_GAP_SECOND_LINE_HIDDEN);
  });
});

// -------------------------------------------------------------------------------------------------
// F-T18, F-T19, F-T20
// -------------------------------------------------------------------------------------------------

describe("F-T18 gap case: the third parameter is true and the number hiding follows the same boolean", () => {
  const gapVerdict = evaluateDailyBarsUsability(BARS_K1, "TW");

  function decisionCard(response: AdviceResponse, verdict: DailyBarsUsability, bars: Bar[]): string {
    return renderToStaticMarkup(
      createElement(DecisionCardBody, {
        response,
        bars,
        anchorSource: response.held ? "cost" : "close-not-held",
        avgCost: 900,
        market: "TW",
        barsUsability: verdict,
      }),
    );
  }

  it("a gap verdict gives the same limit notices as an unusable one (2-O counts cap 4, RC-960 hides the values)", () => {
    expect(gapVerdict.status).toBe("gap");
    for (const make of [heldHold, candidateAdd]) {
      const response = make();
      const card = response.advice!;
      const kind = response.held ? "held" : "candidate";
      const notices = buildLimitNotices(card, kind, true);
      expect(notices.notEvaluableNotice).not.toBeNull();
      const gapHtml = decisionCard(response, gapVerdict, BARS_K1);
      const unusableHtml = decisionCard(response, { status: "unusable" }, BARS_K1);
      expect(gapHtml).toContain(notices.notEvaluableNotice!);
      expect(unusableHtml).toContain(notices.notEvaluableNotice!);
      for (const sentence of [notices.notEvaluableNotice!, ...notices.violationLines, ...notices.blockedNotices]) {
        expect(count(gapHtml, sentence), sentence).toBe(count(unusableHtml, sentence));
      }
    }
  });

  it("with a violated cap 4 the violation line is still shown on the gap card (the violation itself is never hidden)", () => {
    const response = withCap4(heldHold(), "violated");
    const html = decisionCard(response, gapVerdict, BARS_K1);
    const notices = buildLimitNotices(response.advice!, "held", true);
    for (const line of notices.violationLines) expect(html).toContain(line);
  });
});

describe("F-T19: one verdict object, four readers, null branch of the panel", () => {
  it("the page evaluates the verdict once and all four readers receive that same object (same reference)", async () => {
    vi.resetModules();
    const calls: Array<{ verdict: unknown }> = [];
    let evaluated: unknown[] = [];
    vi.doMock("../../../lib/dailyBarsUsability", async (importOriginal) => {
      const real = await importOriginal<typeof import("../../../lib/dailyBarsUsability")>();
      return {
        ...real,
        evaluateDailyBarsUsability: (...args: Parameters<typeof real.evaluateDailyBarsUsability>) => {
          const result = real.evaluateDailyBarsUsability(...args);
          evaluated.push(result);
          return result;
        },
      };
    });
    vi.doMock("../../../lib/keyLevels", async (importOriginal) => {
      const real = await importOriginal<typeof import("../../../lib/keyLevels")>();
      return {
        ...real,
        computeKeyLevels: (...args: Parameters<typeof real.computeKeyLevels>) => {
          calls.push({ verdict: args[1] });
          return real.computeKeyLevels(...args);
        },
      };
    });
    route.market = "TW";
    const { default: Page } = await import("../page");
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["bars", "2330", "TW"], barsResponse(BARS_K1));
    client.setQueryData(["advice", "2330", "TW"], heldHold());
    client.setQueryData(["positions"], NO_POSITIONS);
    renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(Page)));
    vi.doUnmock("../../../lib/dailyBarsUsability");
    vi.doUnmock("../../../lib/keyLevels");
    vi.resetModules();
    expect(evaluated).toHaveLength(1);
    // entryLevels, DecisionCard, KeyLevelsPanel and buildKeyLevelsFooterItems
    expect(calls).toHaveLength(4);
    for (const call of calls) expect(call.verdict).toBe(evaluated[0]);
  });

  it("gap: the panel holds only W-2 and the false-negative sentence (no levels), and the footer group is empty", () => {
    const html = renderPage(BARS_K1, heldHold());
    const region = keyLevelsRegion(html);
    expect(count(region, w2(BARS_K1, [90]))).toBe(1);
    expect(count(region, KEY_LEVELS_FALSE_NEGATIVE_STATEMENT)).toBe(1);
    expect(count(region, KEY_LEVELS_NO_DATA_STATEMENT)).toBe(0);
    expect(region).not.toContain("<details");
    expect(region).not.toContain("停損參考</p>");
  });

  it("a suspect pair older than the last 252 bars still gives W-2 and the false-negative sentence, and none of the four negative literals", () => {
    const html = renderPage(BARS_OLD, heldHold());
    const region = keyLevelsRegion(html);
    expect(count(region, w2(BARS_OLD, [20]))).toBe(1);
    expect(count(region, KEY_LEVELS_FALSE_NEGATIVE_STATEMENT)).toBe(1);
    for (const negative of [RC860_OLD, ENTRY_NO_DATA_STATEMENT, TECHNICAL_SECTION_NO_DATA_STATEMENT, KEY_LEVELS_NO_DATA_STATEMENT]) {
      expect(html, negative).not.toContain(negative);
    }
    expect(count(html, buildTechnicalSectionGapStatement(BARS_OLD[20]!.date, changeText(BARS_OLD, 20)))).toBe(1);
  });
});

describe("F-T20: W-22 shows exactly when the market applies the G rule, the verdict is usable and levels were computed", () => {
  it("TW usable: once, inside the panel's details element, right after R7 and before the R6 block, as its own paragraph", () => {
    const html = renderPage(calmBars(100), heldHold());
    expect(count(html, KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(1);
    const region = keyLevelsRegion(html);
    const r7 = "<p>以下所有計算皆以未還原權值之原始收盤價進行；跨除權息日之區間、均線與 ATR(14) 可能因此失真。</p>";
    expect(region).toContain(`${r7}<p>${KEY_LEVELS_USABLE_DETECTION_NOTICE}</p>`);
    expect(count(region, KEY_LEVELS_FALSE_NEGATIVE_STATEMENT)).toBe(1);
    expect(html).not.toContain(KEY_LEVELS_NO_DATA_STATEMENT);
    expect(html).toContain(RC860_NEW);
    expect(html).not.toContain(RC860_OLD);
  });

  it("once for every anchor source (holding-unknown included) and with the stop hidden", () => {
    const bars = calmBars(100);
    const verdict = evaluateDailyBarsUsability(bars, "TW");
    expect(verdict.status).toBe("usable");
    for (const anchorSource of ["cost", "close-not-held", "close-unknown", "holding-unknown"] as const) {
      for (const adviceInsufficient of [false, true]) {
        const html = renderToStaticMarkup(
          createElement(KeyLevelsPanel, {
            bars,
            verdict,
            gapRuleApplicable: true,
            avgCost: anchorSource === "cost" ? 900 : null,
            anchorSource,
            adviceInsufficient,
          }),
        );
        expect(count(html, KEY_LEVELS_USABLE_DETECTION_NOTICE), `${anchorSource} / insufficient=${adviceInsufficient}`).toBe(1);
      }
    }
  });

  it("not shown by the panel when the page says the G rule does not apply, whatever the verdict", () => {
    const bars = calmBars(100);
    const verdict = evaluateDailyBarsUsability(bars, "TW");
    const html = renderToStaticMarkup(
      createElement(KeyLevelsPanel, { bars, verdict, gapRuleApplicable: false, avgCost: null, anchorSource: "close-not-held", market: "TW" }),
    );
    expect(count(html, KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
  });

  it("not shown for US, unusable, empty, gap, an old gap, and when bars are missing", () => {
    expect(count(renderPage(calmBars(100), heldHold(), "US"), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage(gapBars(100, [90], "USD"), heldHold(), "US"), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage(calmBars(100).map((b, i) => (i === 40 ? { ...b, close: "0" } : b)), heldHold()), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage([], heldHold()), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage(BARS_K1, heldHold()), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage(BARS_OLD, heldHold()), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
    expect(count(renderPage(null, heldHold()), KEY_LEVELS_USABLE_DETECTION_NOTICE)).toBe(0);
  });

  it("an insufficient_data bars envelope with no bars (the shape a ^ symbol gets): the panel is not mounted, no W-22, W-2 or false-negative sentence", () => {
    route.market = "TW";
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["bars", "2330", "TW"], {
      ...barsResponse([]),
      status: "insufficient_data",
      reason: "any reason string",
    });
    client.setQueryData(["advice", "2330", "TW"], heldHold());
    client.setQueryData(["positions"], NO_POSITIONS);
    const html = renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
    for (const text of [KEY_LEVELS_USABLE_DETECTION_NOTICE, KEY_LEVELS_FALSE_NEGATIVE_STATEMENT, w2(BARS_K1, [90])]) {
      expect(html).not.toContain(text);
    }
    expect(html).not.toContain("關鍵價位參考</h2>");
  });

  it("the usable page's W-22 is its own paragraph with no weakening class (the container supplies text-xs text-neutral-400)", () => {
    const html = renderPage(calmBars(100), heldHold());
    const at = html.indexOf(`<p>${KEY_LEVELS_USABLE_DETECTION_NOTICE}</p>`);
    expect(at).toBeGreaterThan(-1);
    const container = html.lastIndexOf("<div", at);
    expect(html.slice(container, at)).toContain("text-xs text-neutral-400");
    for (const weak of ["opacity", "line-clamp", "truncate", "sr-only", "aria-hidden", "max-h"]) {
      expect(html.slice(container, at + 20), weak).not.toContain(weak);
    }
  });
});

describe("RC-860 / RC-803 standing sentences on every state (T-8: the only approved usable difference)", () => {
  it("usable, unusable and gap pages each show the RC-860 rewrite exactly once and never the old sentence", () => {
    for (const bars of [calmBars(100), calmBars(100).map((b, i) => (i === 40 ? { ...b, close: "0" } : b)), BARS_K1]) {
      const html = renderPage(bars, heldHold());
      expect(count(html, RC860_NEW)).toBe(1);
      expect(count(html, RC860_OLD)).toBe(0);
    }
  });
});

describe("F-T15 / F-T17 gap cases", () => {
  it("F-T15: the opposing-directions sentence (W-20) is shown once in gap, as in every other state", () => {
    const rule = (id: string, action: string, weight: number) => ({
      id,
      name: `fixture ${id}`,
      action,
      weight,
      weight_meaning: "fixture weight meaning",
      explanation: `fixture ${id} explanation`,
      invalidation: null,
    });
    const response = makeResponse(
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
    expect(count(renderPage(BARS_K1, response), ADVICE_OPPOSING_DIRECTIONS_NOTE)).toBe(1);
    expect(count(renderPage(calmBars(100), response), ADVICE_OPPOSING_DIRECTIONS_NOTE)).toBe(1);
  });

  it("F-T17: an insufficient-data card counts the cap-4 row as not evaluable in gap exactly like in unusable (same boolean)", () => {
    const limits = makeLimits().map((l) => (l.id === "sector_weight" ? { ...l, status: "not_evaluable" as const } : l));
    const card = makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: [],
      directions: [],
      evaluation: { total_rules: 3, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: [] },
    });
    const response = makeResponse({ ...card, limits_check: limits }, true);
    const gap = renderPage(BARS_K1, response);
    const unusable = renderPage(calmBars(100).map((b, i) => (i === 40 ? { ...b, close: "0" } : b)), response);
    expect(count(gap, buildNotEvaluableLimitsNotice(2, false))).toBe(count(unusable, buildNotEvaluableLimitsNotice(2, false)));
    expect(count(gap, buildNotEvaluableLimitsNotice(2, false))).toBeGreaterThanOrEqual(1);
    // cap 4 is classified as not evaluable by the list in both states
    expect(count(gap, VOLATILITY_CAP_GAP_NOTE)).toBe(1);
    expect(count(unusable, VOLATILITY_CAP_UNUSABLE_BARS_NOTE)).toBe(1);
  });
});
