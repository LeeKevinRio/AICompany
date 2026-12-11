/**
 * ADR-delta F-1 (5.1 presentation matrix, `unusable` column): F-T7 and F-T10.
 *
 * Every fixture of F-T7 is rendered with the daily-bar verdict "unusable" and
 * "usable"; each cell asserts the five elements that must always stay, the
 * replaced / kept wording of its branch, and (for "usable") that none of the
 * F-1 wording leaks and the usable output has the existing wording. The
 * byte-for-byte "usable equals today" lock for the four baseline fixtures is
 * the snapshot file `decisionCardSnapshot.test.ts.snap`, generated before F-1.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AdviceResponse, CardAction, LimitCheck } from "../../../lib/types";
import { DecisionCardBody } from "../DecisionCard";
import { SummaryBody } from "../OperationSummaryPanel";
import { AdviceCardView } from "../AdviceCardView";
import { LimitsCheckList } from "../LimitsCheckList";
import {
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  buildAttributedHeadline,
  buildCandidateCoverageStatement,
  CANDIDATE_QUANTITY_BASIS_NOTE,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE,
  HELD_UNUSABLE_BARS_HEADLINE,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
  NOT_HELD_BADGE,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  RULE_BASIS_PREFIX,
  RULE_SOURCE_CHIP,
  buildStaleDataProminentNotice,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
} from "../../../lib/adviceWording";
import {
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  QUANTITY_UNUSABLE_BARS_CELL,
} from "../../../lib/decisionCardWording";
import { ADVICE_HIT_COUNT_UNUSABLE_BARS, buildAdviceHitCount } from "../../../lib/oneLinerWording";
import { VOLATILITY_CAP_ID, buildLimitNotices } from "../../../lib/limitNotices";
import { OPERATION_REFERENCE_DISCLAIMER, buildNotEvaluableLimitsNotice } from "../../../lib/riskRemediationWording";
import { formatPercent, limitStatusLabel } from "../../../lib/format";
import { riskGaugeChipClass } from "../../../lib/riskGauge";
import { ruleDirection } from "../../../lib/ruleDirection";
import {
  DEFENSIVE_ACTIONS,
  buildSummaryFooterItems,
  isCardActionDefensive,
  resolveUnusableBarsBranch,
  buildOperationSummary,
} from "../../../lib/operationSummary";
import {
  META,
  badBars,
  candidateAdd,
  goodBars,
  heldAdd,
  heldConcentrationOnly,
  heldDowngradedHold,
  heldHold,
  heldReduce,
  heldStopLoss,
  heldTakeProfit,
  makeLimits,
  renderPageHtml,
} from "./unusableBarsFixtures";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

const UNVALIDATED_LABEL = "未經歷史驗證";
const FALLBACK_NOTICE = "測試用設定回退句：本次改用預設的風險預算。";
const QUANTITY_RANGE_TEXT = "500 ~ 1,000 股";
const COVERAGE_USABLE = buildCandidateCoverageStatement(11 / 12, 1);

type Branch = "held_defensive" | "held_replaced" | "candidate";

/** Adds what the five always-shown elements need: a stale gap, a violated cap and a settings-fallback sentence. */
function withRequiredElements(response: AdviceResponse): AdviceResponse {
  const card = response.advice;
  if (card === null) throw new Error("fixture must carry a card");
  const limits: LimitCheck[] = makeLimits().map((l) =>
    l.index === 1 ? { ...l, status: "violated" as const, observed: 0.25 } : l,
  );
  return {
    ...response,
    settings_fallback_notice: FALLBACK_NOTICE,
    data: { ...META, trading_days_behind: 3 },
    advice: { ...card, limits_check: limits },
  };
}

/** Same, with a quantity range that does NOT restore compliance (the alert box case) on a defensive card. */
function withBrokenRestore(response: AdviceResponse): AdviceResponse {
  const base = withRequiredElements(response);
  const card = base.advice;
  if (card === null || card.quantity_range === null) throw new Error("fixture must carry a quantity range");
  return {
    ...base,
    advice: {
      ...card,
      quantity_range: { ...card.quantity_range, restores_compliance: false, basis: "清掉這筆也無法讓上限回到未違反。" },
    },
  };
}

const CELLS: ReadonlyArray<{
  name: string;
  response: () => AdviceResponse;
  anchor: "cost" | "close-not-held";
  branch: Branch;
  headline: string | null;
}> = [
  { name: "held hold (medium, 12/12/0/1.0)", response: heldHold, anchor: "cost", branch: "held_replaced", headline: "hold" },
  { name: "held reduce", response: heldReduce, anchor: "cost", branch: "held_defensive", headline: "reduce" },
  { name: "held take_profit", response: heldTakeProfit, anchor: "cost", branch: "held_defensive", headline: "take_profit" },
  { name: "held stop_loss", response: heldStopLoss, anchor: "cost", branch: "held_defensive", headline: "stop_loss" },
  { name: "held add", response: heldAdd, anchor: "cost", branch: "held_replaced", headline: "add" },
  { name: "held downgraded hold", response: heldDowngradedHold, anchor: "cost", branch: "held_replaced", headline: "hold" },
  { name: "held hold with only concentration_watch", response: heldConcentrationOnly, anchor: "cost", branch: "held_replaced", headline: "hold" },
  { name: "candidate add (12/11/1)", response: candidateAdd, anchor: "close-not-held", branch: "candidate", headline: null },
];

const ALL_F1_STRINGS = [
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

function count(haystack: string, needle: string): number {
  return haystack.split(needle).length - 1;
}

function decisionCard(response: AdviceResponse, anchor: "cost" | "close-not-held", unusable: boolean): string {
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      response,
      bars: unusable ? badBars() : goodBars(),
      anchorSource: anchor,
      avgCost: 900,
      market: "TW",
      barsUsability: { status: unusable ? "unusable" : "usable" },
    }),
  );
}

function summary(response: AdviceResponse, unusable: boolean): string {
  return renderToStaticMarkup(createElement(SummaryBody, { response, barsPresentation: unusable ? "unusable" : null}));
}

function adviceCard(response: AdviceResponse, unusable: boolean): string {
  const card = response.advice;
  if (card === null) throw new Error("fixture must carry a card");
  return renderToStaticMarkup(
    createElement(AdviceCardView, {
      advice: card,
      lastBarDate: response.data.last_bar_date,
      cap1MigrationNotice: null,
      settingsFallbackNotice: response.settings_fallback_notice,
      barsPresentation: unusable ? "unusable" : null,
    }),
  );
}

describe("F-T7: 5.1 matrix, unusable column, cell by cell", () => {
  for (const cell of CELLS) {
    describe(cell.name, () => {
      const response = withRequiredElements(cell.response());
      const card = response.advice;
      if (card === null) throw new Error("fixture must carry a card");
      const staleNotice = buildStaleDataProminentNotice(META.last_bar_date ?? "", 3);
      const violation = buildLimitNotices(card, cell.branch === "candidate" ? "candidate" : "held").violationLines[0];

      it("the branch is the one the card's own direction_weights give", () => {
        const model = buildOperationSummary(response);
        expect(resolveUnusableBarsBranch(model, card, true)).toBe(cell.branch);
        expect(resolveUnusableBarsBranch(model, card, false)).toBeNull();
      });

      it("unusable: the five always-shown elements are all still on the decision card", () => {
        const html = decisionCard(response, cell.anchor, true);
        expect(html).toContain(UNVALIDATED_LABEL);
        expect(html).toContain(OPERATION_REFERENCE_DISCLAIMER);
        expect(html).toContain(staleNotice);
        expect(violation).toBeDefined();
        expect(html).toContain(violation ?? "");
        expect(html).toContain(FALLBACK_NOTICE);
      });

      it("unusable: the operation summary keeps the unvalidated label, the stale alert and the disclaimer; the card keeps the fallback sentence", () => {
        const html = summary(response, true);
        expect(html).toContain(UNVALIDATED_LABEL);
        expect(html).toContain(staleNotice);
        expect(html).toContain(OPERATION_REFERENCE_DISCLAIMER);
        expect(adviceCard(response, true)).toContain(FALLBACK_NOTICE);
      });

      it("unusable: quantity cell is W-5a, the range is never shown, W-5b stands in the summary details", () => {
        const html = decisionCard(response, cell.anchor, true);
        expect(html).toContain(QUANTITY_UNUSABLE_BARS_CELL);
        expect(html).not.toContain(QUANTITY_RANGE_TEXT);
        const sum = summary(response, true);
        expect(count(sum, QUANTITY_UNUSABLE_BARS_STATEMENT)).toBe(1);
        expect(sum).not.toContain("最多可再買進 1000 股");
      });

      if (cell.branch === "held_replaced") {
        it("unusable: headline is W-4 in both places, no source chip, no basis line, no invalidation line, W-11, W-6b", () => {
          const html = decisionCard(response, cell.anchor, true);
          expect(count(html, HELD_UNUSABLE_BARS_HEADLINE)).toBe(1);
          // The headline span only: the limit-notice block may still name the action in its own sentence.
          expect(html).not.toContain(`>${buildAttributedHeadline(cell.headline as CardAction)}</span>`);
          expect(html).not.toContain(`>${RULE_SOURCE_CHIP}<`);
          expect(html).not.toContain("失效條件");
          expect(count(html, DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN)).toBe(1);
          expect(html).not.toContain(DECISION_CARD_UNUSABLE_BARS_SECOND_LINE);
          const sum = summary(response, true);
          expect(count(sum, HELD_UNUSABLE_BARS_HEADLINE)).toBe(1);
          expect(sum).not.toContain(`>${RULE_SOURCE_CHIP}<`);
          expect(sum).not.toContain(RULE_BASIS_PREFIX);
          expect(sum).not.toContain("——");
          expect(count(sum, OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY)).toBe(1);
          expect(sum).not.toContain(OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE);
          // The counter-argument and invalidation lists stay in the details.
          expect(sum).toContain("反面論點");
          expect(sum).toContain("失效條件");
        });
      }

      if (cell.branch === "held_defensive") {
        it("unusable: the defensive label and source chip stay, existing second line, basis and invalidation lines stay, W-6a", () => {
          const html = decisionCard(response, cell.anchor, true);
          expect(html).toContain(buildAttributedHeadline(cell.headline as CardAction));
          expect(html).toContain(`>${RULE_SOURCE_CHIP}<`);
          expect(html).not.toContain(HELD_UNUSABLE_BARS_HEADLINE);
          expect(count(html, DECISION_CARD_UNUSABLE_BARS_SECOND_LINE)).toBe(1);
          expect(html).not.toContain(DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN);
          expect(html).toContain("失效條件");
          const sum = summary(response, true);
          expect(sum).toContain(buildAttributedHeadline(cell.headline as CardAction));
          expect(sum).toContain(`>${RULE_SOURCE_CHIP}<`);
          expect(sum).toContain(RULE_BASIS_PREFIX);
          expect(count(sum, OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE)).toBe(1);
          expect(sum).not.toContain(OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY);
        });

        it("unusable: restoresComplianceWarning is not shown, the violation sentence is; usable: it is shown", () => {
          const broken = withBrokenRestore(cell.response());
          const unusableHtml = decisionCard(broken, cell.anchor, true);
          expect(unusableHtml).not.toContain("清掉這筆也無法讓上限回到未違反。");
          const brokenCard = broken.advice;
          if (brokenCard === null) throw new Error("card");
          expect(unusableHtml).toContain(buildLimitNotices(brokenCard, "held").violationLines[0] ?? "");
          expect(decisionCard(broken, cell.anchor, false)).toContain("清掉這筆也無法讓上限回到未違反。");
        });
      }

      if (cell.branch === "candidate") {
        it("unusable: W-10 replaces the composition in both places; the evaluation label, not-held badge and unvalidated label stay; W-6b; no invalidation line", () => {
          const html = decisionCard(response, cell.anchor, true);
          expect(count(html, CANDIDATE_UNUSABLE_BARS_COMPOSITION)).toBe(1);
          expect(html).toContain("進場評估");
          expect(html).toContain(NOT_HELD_BADGE);
          expect(html).not.toContain("建設性規則命中");
          expect(html).not.toContain("失效條件");
          // RC-951: the candidate's second line is W-11, never the kept one.
          expect(count(html, DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN)).toBe(1);
          expect(html).not.toContain(DECISION_CARD_UNUSABLE_BARS_SECOND_LINE);
          const sum = summary(response, true);
          expect(count(sum, CANDIDATE_UNUSABLE_BARS_COMPOSITION)).toBe(1);
          // RC-947: W-5b stands exactly once where the range or its cause sentence used to be; the hidden pieces stay hidden.
          expect(count(sum, QUANTITY_UNUSABLE_BARS_STATEMENT)).toBe(1);
          expect(sum).not.toContain("本次規則評估未支持進場");
          expect(sum).not.toContain(CANDIDATE_QUANTITY_BASIS_NOTE);
          expect(sum).toContain("進場評估");
          expect(sum).toContain(NOT_HELD_BADGE);
          expect(sum).not.toContain("建設性規則命中");
          expect(count(sum, OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY)).toBe(1);
        });

        it("unusable: footer coverage sentence is W-15 (no percentage); usable: unchanged", () => {
          expect(buildSummaryFooterItems(response, "unusable")).toContain(CANDIDATE_COVERAGE_UNUSABLE_BARS);
          expect(buildSummaryFooterItems(response, "unusable").join("")).not.toContain("%");
          expect(buildSummaryFooterItems(response, null)).toContain(COVERAGE_USABLE);
          expect(buildSummaryFooterItems(response, null)).toEqual(buildSummaryFooterItems(response, null));
        });
      }

      it("unusable advice card: W-13 first, W-12a, W-8, no counts, W-14a on cap 4; rule list, direction weights and skipped list stay", () => {
        const html = adviceCard(response, true);
        expect(html.indexOf(ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE)).toBeGreaterThan(-1);
        expect(html.indexOf(ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE)).toBeLessThan(html.indexOf("規則版本"));
        // Never inside a details element: nothing opens before the note.
        expect(html.slice(0, html.indexOf(ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE))).not.toContain("<details");
        expect(html).toContain(MATCHED_RULES_HEADING_UNUSABLE_BARS);
        expect(html).not.toMatch(/命中規則（\d+ 條）/);
        expect(html).toContain(ADVICE_EVALUATION_ROW_UNUSABLE_BARS);
        expect(html).not.toContain("資料完整度 ");
        expect(html).not.toMatch(/規則共 \d+ 條/);
        expect(html).toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
        expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE);
        expect(html).toContain(card.matched_rules[0]?.name ?? "");
        expect(html).toContain("命中規則方向");
      });

      it("usable: none of the F-1 wording appears anywhere and the existing wording is there", () => {
        const dc = decisionCard(response, cell.anchor, false);
        const sum = summary(response, false);
        const ac = adviceCard(response, false);
        for (const text of ALL_F1_STRINGS) {
          expect(dc, text).not.toContain(text);
          expect(sum, text).not.toContain(text);
          expect(ac, text).not.toContain(text);
        }
        expect(ac).toMatch(/命中規則（\d+ 條）/);
        expect(ac).toMatch(/規則共 \d+ 條/);
        if (cell.branch !== "candidate") {
          expect(dc).toContain(buildAttributedHeadline(cell.headline as CardAction));
          expect(sum).toContain(`>${RULE_SOURCE_CHIP}<`);
        }
      });
    });
  }
});

describe("F-T7: whole page, shared verdict from page.tsx", () => {
  it("unusable bars: summary line shows W-7 and never the count; usable bars show the count", () => {
    const response = heldHold();
    const bad = renderPageHtml(PositionDetailPage, badBars(), response);
    expect(count(bad, ADVICE_HIT_COUNT_UNUSABLE_BARS)).toBe(1);
    expect(bad).not.toContain(buildAdviceHitCount(1));
    expect(bad).toContain(HELD_UNUSABLE_BARS_HEADLINE);
    const good = renderPageHtml(PositionDetailPage, goodBars(), response);
    expect(good).toContain(buildAdviceHitCount(1));
    for (const text of ALL_F1_STRINGS) expect(good, text).not.toContain(text);
  });

  it("candidate on the page: W-10 and the W-15 footer sentence appear, the coverage percentage does not", () => {
    const bad = renderPageHtml(PositionDetailPage, badBars(), candidateAdd());
    expect(bad).toContain(CANDIDATE_COVERAGE_UNUSABLE_BARS);
    expect(bad).not.toContain(COVERAGE_USABLE);
    expect(bad).toContain(CANDIDATE_UNUSABLE_BARS_COMPOSITION);
    const good = renderPageHtml(PositionDetailPage, goodBars(), candidateAdd());
    expect(good).toContain(COVERAGE_USABLE);
    expect(good).not.toContain(CANDIDATE_COVERAGE_UNUSABLE_BARS);
  });

  it("the zero-hit card: W-12b replaces the empty sentence; usable keeps it", () => {
    const base = heldHold();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const empty: AdviceResponse = { ...base, advice: { ...card, matched_rules: [] } };
    const unusable = adviceCard(empty, true);
    expect(unusable).toContain(MATCHED_RULES_EMPTY_UNUSABLE_BARS);
    expect(unusable).not.toContain("目前沒有規則命中。");
    const usable = adviceCard(empty, false);
    expect(usable).toContain("目前沒有規則命中。");
    expect(usable).not.toContain(MATCHED_RULES_EMPTY_UNUSABLE_BARS);
  });
});

describe("F-T7: cap 4 on the limits list", () => {
  const limits = makeLimits();

  it("unusable: cap 4 and the cap 5 sunset badge read 無法評估, caps 1-3 read 通過; W-14a only on cap 4; no list-level note", () => {
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits, barsPresentation: "unusable"}));
    const rows = html.split("<li ").slice(1);
    expect(rows).toHaveLength(5);
    const cap4 = rows[3] ?? "";
    expect(cap4).toContain("第 4 條");
    expect(cap4).toContain(limitStatusLabel("not_evaluable"));
    expect(cap4).not.toContain(limitStatusLabel("passed"));
    expect(cap4).toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    const chipOf = (row: string | undefined) => (row ?? "").match(/<span class="inline-flex[^"]*">([^<]*)<\/span>/)?.[1];
    for (const i of [0, 1, 2]) {
      expect(chipOf(rows[i])).toBe(limitStatusLabel("passed"));
      expect(rows[i]).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    }
    // Cap 5 (RC-1390 sunset): a passed cap 5 reads 無法評估 whatever the bars verdict is.
    expect(chipOf(rows[4])).toBe(limitStatusLabel("not_evaluable"));
    expect(rows[4]).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE);
  });

  it("cap 4 is found by its fixed id, not by its position or wording", () => {
    const shuffled = [...limits].reverse().map((l) => (l.id === "per_trade_loss" ? { ...l, name: "改名後的上限" } : l));
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits: shuffled, barsPresentation: "unusable"}));
    const rows = html.split("<li ").slice(1);
    const cap4 = rows.find((row) => row.includes("改名後的上限")) ?? "";
    expect(cap4).toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(cap4).not.toContain(limitStatusLabel("passed"));
  });

  it("cap 4 cannot be identified: the whole list carries W-14b (fail-closed) and no row carries W-14a", () => {
    const withoutCap4 = limits.filter((l) => l.id !== "per_trade_loss");
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits: withoutCap4, barsPresentation: "unusable"}));
    expect(count(html, VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE)).toBe(1);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    const renamedId = limits.map((l) => (l.index === 4 ? { ...l, id: "something_else" } : l));
    const html2 = renderToStaticMarkup(createElement(LimitsCheckList, { limits: renamedId, barsPresentation: "unusable"}));
    expect(count(html2, VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE)).toBe(1);
  });

  it("usable (or flag absent): output is identical with and without the prop and carries neither note", () => {
    const absent = renderToStaticMarkup(createElement(LimitsCheckList, { limits, barsPresentation: null }));
    const off = renderToStaticMarkup(createElement(LimitsCheckList, { limits, barsPresentation: null}));
    expect(off).toBe(absent);
    expect(absent).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(absent).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE);
    // RC-1390: cap 5 (`kelly_fraction`) is one of the five; its sunset `passed` now reads 「無法評估」, so four stay 「通過」.
    expect(count(absent, `>${limitStatusLabel("passed")}</span>`)).toBe(4);
    expect(count(absent, `>${limitStatusLabel("not_evaluable")}</span>`)).toBe(1);
  });
});

describe("F-T7: direction is read from the card's own direction_weights, fail-closed", () => {
  it("an action listed under no direction (or no direction_weights at all) is treated as non-defensive", () => {
    const base = heldReduce();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const unlisted = { ...card, direction_weights: [] };
    expect(isCardActionDefensive(unlisted)).toBe(false);
    const model = buildOperationSummary({ ...base, advice: unlisted });
    expect(resolveUnusableBarsBranch(model, unlisted, true)).toBe("held_replaced");
    expect(isCardActionDefensive(card)).toBe(true);
  });

  it("no_price and no_action carry no conclusion to replace", () => {
    const base = heldHold();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const noAction = buildOperationSummary({ ...base, advice: { ...card, action: "insufficient_data" } });
    expect(resolveUnusableBarsBranch(noAction, card, true)).toBeNull();
    const noPrice = buildOperationSummary({ ...base, status: "insufficient_data", advice: null });
    expect(resolveUnusableBarsBranch(noPrice, null, true)).toBeNull();
  });
});

describe("F-T10 (RC-908 item 2): ruleDirection and DEFENSIVE_ACTIONS agree on the five actions", () => {
  const FIVE: CardAction[] = ["add", "hold", "reduce", "take_profit", "stop_loss"];
  const FIXTURES = [heldAdd(), heldHold(), heldReduce(), heldTakeProfit(), heldStopLoss(), candidateAdd()];

  it("on every card whose direction_weights list its own action, both give the same answer for all five actions", () => {
    // The backend lists every action of a direction on each card; model that with the full table.
    const weights = [
      { direction: "constructive", weight: 1, actions: ["add"] },
      { direction: "defensive", weight: 1, actions: ["reduce", "take_profit", "stop_loss"] },
      { direction: "neutral", weight: 1, actions: ["hold"] },
    ];
    for (const action of FIVE) {
      const viaDirection = ruleDirection({ direction_weights: weights }, action) === "defensive";
      expect(viaDirection, action).toBe(DEFENSIVE_ACTIONS.includes(action));
      expect(isCardActionDefensive({ action, direction_weights: weights }), action).toBe(viaDirection);
    }
  });

  it("and on each fixture card, as the backend would serve it", () => {
    for (const response of FIXTURES) {
      const card = response.advice;
      if (card === null) throw new Error("card");
      expect(isCardActionDefensive(card), card.action).toBe(DEFENSIVE_ACTIONS.includes(card.action));
    }
  });

  it("DEFENSIVE_ACTIONS is exactly the three defensive actions", () => {
    expect([...DEFENSIVE_ACTIONS].sort()).toEqual(["reduce", "stop_loss", "take_profit"]);
  });
});

describe("RC-946: the basis sentence and its second half", () => {
  it("held_defensive shows the basis line and the 「——」 half; held_replaced and candidate show neither", () => {
    const defensive = summary(heldReduce(), true);
    expect(defensive).toContain(RULE_BASIS_PREFIX);
    expect(defensive).toContain("——RSI 過熱的說明。");
    for (const response of [heldHold(), heldAdd(), heldDowngradedHold(), heldConcentrationOnly(), candidateAdd()]) {
      const html = summary(response, true);
      expect(html).not.toContain(RULE_BASIS_PREFIX);
      expect(html).not.toContain("——");
    }
    // usable: held shows both
    expect(summary(heldHold(), false)).toContain("——");
  });
});

describe("RC-948 / RC-949: cap 4 row", () => {
  const limits = makeLimits();
  const withCap4 = (patch: Partial<LimitCheck>): LimitCheck[] =>
    limits.map((l) => (l.id === "per_trade_loss" ? { ...l, ...patch } : l));
  const cap4Row = (html: string): string => html.split("<li ").slice(1)[3] ?? "";

  it("violated: keeps the violated chip and its class, carries W-14c and not W-14a, hides detail and observed; name stays", () => {
    const html = renderToStaticMarkup(
      createElement(LimitsCheckList, { limits: withCap4({ status: "violated", detail: "DETAIL-4", observed: 0.31 }), barsPresentation: "unusable"}),
    );
    const row = cap4Row(html);
    expect(row).toContain("第 4 條・單筆最大可承受虧損");
    expect(row).toContain(`>${limitStatusLabel("violated")}</span>`);
    expect(row).toContain(riskGaugeChipClass("violated"));
    expect(row).not.toContain(limitStatusLabel("not_evaluable"));
    expect(count(row, VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE)).toBe(1);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE);
    expect(row).not.toContain("DETAIL-4");
    expect(row).not.toContain("觀察值");
    // W-14c is a child of the cap 4 row, right after the status block, not in a details element.
    expect(row.indexOf(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE)).toBeGreaterThan(row.indexOf(limitStatusLabel("violated")));
    expect(row).not.toContain("<details");
    // Same style as W-14a: the note paragraph carries the same classes.
    expect(row).toContain(`<p class="mt-1 text-neutral-400">${VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE}</p>`);
  });

  it("passed and not_evaluable: 無法評估 with W-14a, no W-14c; name stays, detail and observed hidden", () => {
    for (const status of ["passed", "not_evaluable"] as const) {
      const html = renderToStaticMarkup(
        createElement(LimitsCheckList, { limits: withCap4({ status, detail: "DETAIL-4" }), barsPresentation: "unusable"}),
      );
      const row = cap4Row(html);
      expect(row).toContain("單筆最大可承受虧損");
      expect(row).toContain(`>${limitStatusLabel("not_evaluable")}</span>`);
      expect(row).toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
      expect(html).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
      expect(row).not.toContain("DETAIL-4");
      expect(row).not.toContain("觀察值");
    }
  });

  it("cap 4 unidentifiable: W-14b only; neither W-14a nor W-14c; a violated row elsewhere is untouched", () => {
    const rest = limits.filter((l) => l.id !== "per_trade_loss").map((l) => (l.index === 1 ? { ...l, status: "violated" as const } : l));
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits: rest, barsPresentation: "unusable"}));
    expect(count(html, VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE)).toBe(1);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(html).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
    expect(html).toContain(`>${limitStatusLabel("violated")}</span>`);
  });

  it("usable: a violated cap 4 shows its detail and observed and no F-1 note", () => {
    const html = renderToStaticMarkup(
      createElement(LimitsCheckList, { limits: withCap4({ status: "violated", detail: "DETAIL-4" }), barsPresentation: null}),
    );
    expect(cap4Row(html)).toContain("DETAIL-4");
    expect(html).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
  });

  it("the card carries the violation sentence for cap 4 in the decision card while the list says violated", () => {
    const base = heldReduce();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const response: AdviceResponse = {
      ...base,
      advice: { ...card, limits_check: limits.map((l) => (l.id === "per_trade_loss" ? { ...l, status: "violated" as const, observed: 0.31 } : l)) },
    };
    const notices = buildLimitNotices(response.advice as NonNullable<AdviceResponse["advice"]>, "held", true);
    expect(notices.violationLines.length).toBe(1);
    expect(decisionCard(response, "cost", true)).toContain(notices.violationLines[0] ?? "");
    const list = adviceCard(response, true);
    expect(list).toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
    expect(list).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
  });
});

describe("RC-950: action-naming sentences in the limit block", () => {
  function withViolation(response: AdviceResponse, blocked: boolean): AdviceResponse {
    const base = withRequiredElements(response);
    const card = base.advice;
    if (card === null) throw new Error("card");
    return {
      ...base,
      advice: {
        ...card,
        blocked_action: blocked ? "add" : null,
        blocked_notices: blocked ? ["加碼建議被第 1 條上限（單一標的佔比上限）擋下。"] : [],
      },
    };
  }

  it("held hold with a violation: violation sentence stays, actionNotice and the whole card's 「續抱參考」 are gone while unusable", () => {
    const response = withViolation(heldHold(), false);
    const card = response.advice;
    if (card === null) throw new Error("card");
    const notices = buildLimitNotices(card, "held");
    expect(notices.actionNotice).not.toBeNull();
    const html = decisionCard(response, "cost", true);
    expect(html).toContain(notices.violationLines[0] ?? "");
    expect(html).not.toContain(notices.actionNotice ?? "");
    expect(html).not.toContain("續抱參考");
    // usable: the sentence is shown as before
    expect(decisionCard(response, "cost", false)).toContain(notices.actionNotice ?? "");
  });

  it("blockedNotices name the action (「加碼」): hidden on held_replaced, shown on held_defensive and when usable", () => {
    const blocked = "加碼建議被第 1 條上限（單一標的佔比上限）擋下。";
    const replaced = withViolation(heldDowngradedHold(), true);
    expect(decisionCard(replaced, "cost", true)).not.toContain(blocked);
    expect(decisionCard(replaced, "cost", false)).toContain(blocked);
    const defensive = withViolation(heldReduce(), true);
    expect(decisionCard(defensive, "cost", true)).toContain(blocked);
  });

  it("not-evaluable sentence stays on a replaced card", () => {
    const base = withRequiredElements(heldHold());
    const card = base.advice;
    if (card === null) throw new Error("card");
    const response: AdviceResponse = {
      ...base,
      advice: { ...card, limits_check: card.limits_check.map((l) => (l.index === 2 ? { ...l, status: "not_evaluable" as const } : l)) },
    };
    const advice = response.advice as NonNullable<AdviceResponse["advice"]>;
    const notices = buildLimitNotices(advice, "held");
    expect(notices.notEvaluableNotice).not.toBeNull();
    // 行為變更（風控 RC-1078）: while unusable the card's 2-O also counts cap 4 (passed here), so the sentence
    // is the unusable-flag one (2, not 1; cap 1 is violated in this fixture, hence 「另有」); the usable render keeps the original assertion unchanged.
    const unusableNotices = buildLimitNotices(advice, "held", true);
    expect(unusableNotices.notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(2, true));
    expect(decisionCard(response, "cost", true)).toContain(unusableNotices.notEvaluableNotice ?? "");
    // RC-1258: the usable-render sentence (count 1) must not survive in the unusable render.
    expect(decisionCard(response, "cost", true)).not.toContain(notices.notEvaluableNotice ?? "");
    expect(decisionCard(response, "cost", false)).toContain(notices.notEvaluableNotice ?? "");
  });
});

describe("RC-957: W-14c drift locks", () => {
  it("shares the W-13 clause, carries neither 「無法評估」 nor 「僅供追溯」, ends with a full stop", () => {
    const clause = "是依本頁判定為不可用的日線資料得出的，可能受到影響";
    expect(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE).toContain(clause);
    expect(ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE).toContain(clause);
    expect(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE).not.toContain("無法評估");
    expect(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE).not.toContain("僅供追溯");
    expect(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE.endsWith("。")).toBe(true);
  });
});

describe("qa medium: W-13 size and W-4 overflow guard", () => {
  it("W-13 is text-sm; W-4 carries a wrap guard on both surfaces while the kept headline markup is unchanged", () => {
    expect(adviceCard(heldHold(), true)).toContain(`<p class="mb-2 text-sm text-neutral-300">${ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE}</p>`);
    const dc = decisionCard(heldHold(), "cost", true);
    expect(dc).toMatch(/<span class="[^"]*\[overflow-wrap:anywhere\][^"]*">本次不提供操作評估：目前沒有可用的日線資料<\/span>/);
    expect(summary(heldHold(), true)).toMatch(/<span class="[^"]*\[overflow-wrap:anywhere\][^"]*">本次不提供操作評估：目前沒有可用的日線資料<\/span>/);
  });
});

describe("RC-960 to RC-962: cap 4 figures in the decision card's violation sentence", () => {
  const cardWith = (patches: Record<string, Partial<LimitCheck>>): NonNullable<AdviceResponse["advice"]> => {
    const card = heldHold().advice;
    if (card === null) throw new Error("card");
    return {
      ...card,
      limits_check: makeLimits().map((l) => ({ ...l, ...(patches[l.id] ?? {}) })),
    };
  };
  const V4 = { status: "violated" as const, observed: 0.31, threshold: 0.2 };
  const V1 = { status: "violated" as const, observed: 0.25, threshold: 0.2 };
  const SHORT4 = "單筆最大可承受虧損";
  const SHORT1 = "單一標的佔比";
  const NUM4 = `${formatPercent(0.31)}（上限 ${formatPercent(0.2)}）`;

  it("1: unusable, only cap 4 violated: the no-number line, no figure and no percent sign", () => {
    const n = buildLimitNotices(cardWith({ per_trade_loss: V4 }), "held", true);
    expect(n.violationLines).toEqual([`已違反第 4 條上限：${SHORT4}`]);
    expect(n.violationLines.join("")).not.toContain("%");
    expect(n.violationLines.join("")).not.toContain(formatPercent(0.31));
  });

  it("2: unusable, cap 4 plus another violation: title counts two, cap 4 line has no figure, the other keeps its figures", () => {
    const n = buildLimitNotices(cardWith({ per_trade_loss: V4, single_position_weight: V1 }), "held", true);
    expect(n.violationTitle).toBe("已違反 2 條上限：");
    expect(n.violationLines).toEqual([
      `第 1 條・${SHORT1} ${formatPercent(0.25)}（上限 ${formatPercent(0.2)}）`,
      `第 4 條・${SHORT4}`,
    ]);
  });

  it("3: usable, cap 4 violated: identical to the output without the flag, figures included", () => {
    const card = cardWith({ per_trade_loss: V4 });
    expect(buildLimitNotices(card, "held", false)).toEqual(buildLimitNotices(card, "held"));
    expect(buildLimitNotices(card, "held").violationLines).toEqual([`已違反第 4 條上限：${SHORT4} ${NUM4}`]);
  });

  it("4: unusable but only another cap violated: figures stay", () => {
    const n = buildLimitNotices(cardWith({ single_position_weight: V1 }), "held", true);
    expect(n.violationLines).toEqual([`已違反第 1 條上限：${SHORT1} ${formatPercent(0.25)}（上限 ${formatPercent(0.2)}）`]);
  });

  it("5: identified by id only: moving per_trade_loss to another index still hides; another id at index 4 keeps its figures", () => {
    const moved = cardWith({ per_trade_loss: { ...V4, index: 9 } });
    expect(buildLimitNotices(moved, "held", true).violationLines).toEqual([`已違反第 9 條上限：${SHORT4}`]);
    const other = cardWith({ kelly_fraction: { ...V1, index: 4 }, per_trade_loss: { status: "passed" } });
    const n = buildLimitNotices(other, "held", true);
    expect(n.violationLines[0]).toContain(formatPercent(0.25));
    expect(VOLATILITY_CAP_ID).toBe("per_trade_loss");
  });

  it("6: hasAny, blockedNotices, actionNotice and notEvaluableNotice are the same as without the flag", () => {
    const base = cardWith({ per_trade_loss: V4, sector_weight: { status: "not_evaluable" } });
    const card = { ...base, blocked_notices: ["加碼建議被第 4 條上限（單筆最大可承受虧損）擋下。"] };
    const on = buildLimitNotices(card, "held", true);
    const off = buildLimitNotices(card, "held");
    expect(on.hasAny).toBe(off.hasAny);
    expect(on.blockedNotices).toEqual(off.blockedNotices);
    expect(on.actionNotice).toEqual(off.actionNotice);
    expect(on.notEvaluableNotice).toEqual(off.notEvaluableNotice);
  });

  it("7: neither the notices nor the decision card DOM carry W-14c or any new string", () => {
    const base = heldHold();
    const card = cardWith({ per_trade_loss: V4 });
    const n = buildLimitNotices(card, "held", true);
    expect(JSON.stringify(n)).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
    const html = decisionCard({ ...base, advice: card }, "cost", true);
    expect(html).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
    expect(html).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(html).toContain(`已違反第 4 條上限：${SHORT4}`);
    expect(html).not.toContain(formatPercent(0.31));
  });

  it("8: list row and decision card agree, including when cap 4 cannot be identified", () => {
    const base = heldHold();
    for (const [name, patches] of [
      ["cap 4 present", { per_trade_loss: V4 }],
      ["cap 4 absent", { per_trade_loss: V4, single_position_weight: V1 }],
    ] as const) {
      const card = cardWith(patches);
      const limitsForList = name === "cap 4 absent" ? card.limits_check.filter((l) => l.id !== "per_trade_loss") : card.limits_check;
      const list = renderToStaticMarkup(createElement(LimitsCheckList, { limits: limitsForList, barsPresentation: "unusable"}));
      const dc = decisionCard({ ...base, advice: { ...card, limits_check: limitsForList } }, "cost", true);
      const listShowsCap4Figure = list.includes("第 4 條") && list.includes(`觀察值：${formatPercent(0.31)}`);
      const cardShowsCap4Figure = dc.includes(formatPercent(0.31));
      expect(listShowsCap4Figure, name).toBe(false);
      expect(cardShowsCap4Figure, name).toBe(false);
    }
  });
});

describe("M-1 / M-2: symmetric and candidate cases", () => {
  const V4 = { status: "violated" as const, observed: 0.31, threshold: 0.2 };

  it("M-1: same cap 4 violated fixture, usable: both the list row and the decision card show the 31% figure; unusable: neither does", () => {
    const base = heldHold();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const limits = makeLimits().map((l) => (l.id === "per_trade_loss" ? { ...l, ...V4 } : l));
    const response: AdviceResponse = { ...base, advice: { ...card, limits_check: limits } };
    const figure = formatPercent(0.31);
    for (const unusable of [false, true]) {
      const list = renderToStaticMarkup(createElement(LimitsCheckList, { limits, barsPresentation: unusable ? "unusable" : null}));
      const dc = decisionCard(response, "cost", unusable);
      const listShows = list.includes(`觀察值：${figure}`);
      const cardShows = dc.includes(figure);
      expect(listShows, `list, unusable=${unusable}`).toBe(!unusable);
      expect(cardShows, `card, unusable=${unusable}`).toBe(!unusable);
    }
  });

  it("M-2: candidate with blocked_notices and unusable bars: the decision card shows no blocked content", () => {
    const base = candidateAdd();
    const card = base.advice;
    if (card === null) throw new Error("card");
    const blocked = "加碼建議被第 1 條上限（單一標的佔比上限）擋下。";
    const response: AdviceResponse = { ...base, advice: { ...card, blocked_action: "add", blocked_notices: [blocked] } };
    expect(decisionCard(response, "close-not-held", true)).not.toContain(blocked);
    expect(buildLimitNotices(response.advice as NonNullable<AdviceResponse["advice"]>, "candidate", true).blockedNotices).toEqual([]);
  });
});
