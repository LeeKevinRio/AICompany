/**
 * F-T17 / K-25 (ADR-0045 supplement 3, RC-1043): the insufficient-data card (decision card kind `no_action`)
 * shows the limit violation sentences (2-V / 2-M) and 2-O in the main view, exactly as a held card does for the
 * same `limits_check`; 2-R and the blocked-add sentence never appear.
 *
 * 風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1
 *
 * Judgement states covered here are the ones that exist today: `usable`, `unusable`, and `null` (no verdict).
 * `empty` and unknown values belong to F-2; `gap` belongs to F-3 (the PR that introduces it adds its case).
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AdviceCard, AdviceResponse, Bar, BarsResponse, DataMeta, LimitCheck, LimitStatus } from "../types";
import type { DailyBarsUsability } from "../dailyBarsUsability";
import { DecisionCardBody } from "../../position/[symbol]/DecisionCard";
import { AdviceCardView } from "../../position/[symbol]/AdviceCardView";
import { KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE } from "../../position/[symbol]/KeyLevelsPanel";
import { buildDecisionCardUnusableBarsLine1 } from "../decisionCardWording";
import { buildLimitNotices } from "../limitNotices";
import { OPERATION_REFERENCE_DISCLAIMER, buildNotEvaluableLimitsNotice } from "../riskRemediationWording";
import { ADVICE_CARD_TITLE } from "../sectionTitles";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../../position/[symbol]/page");

function limit(
  index: number,
  id: string,
  name: string,
  status: LimitStatus,
  observed: number | null,
  threshold: number | null,
): LimitCheck {
  return { index, id, name, status, detail: `${name} detail`, observed, threshold };
}

const CAP1_VIOLATED = limit(1, "single_position_weight", "單一標的佔比上限", "violated", 0.3579, 0.15);
const CAP2_NOT_EVALUABLE = limit(2, "sector_weight", "單一產業佔比上限", "not_evaluable", null, 0.3);
const CAP3_PASSED = limit(3, "gross_exposure", "總曝險上限", "passed", 0.5, 1);
const CAP4_VIOLATED = limit(4, "per_trade_loss", "單筆最大可承受虧損", "violated", 0.0152, 0.01);
const CAP4_PASSED = limit(4, "per_trade_loss", "單筆最大可承受虧損", "passed", 0.005, 0.01);
const CAP5_NOT_EVALUABLE = limit(5, "kelly_fraction", "分數 Kelly 部位上限", "not_evaluable", null, null);

const LIMIT_SETS: Record<string, LimitCheck[]> = {
  violatedOnly: [CAP1_VIOLATED, CAP4_VIOLATED, CAP3_PASSED],
  notEvaluableOnly: [CAP2_NOT_EVALUABLE, CAP3_PASSED],
  both: [CAP1_VIOLATED, CAP2_NOT_EVALUABLE, CAP4_VIOLATED, CAP5_NOT_EVALUABLE],
  neither: [CAP3_PASSED, CAP4_PASSED],
};

const META: DataMeta = {
  status: "fresh",
  source: "twse",
  staleness_minutes: 5,
  is_within_ttl: null,
  bar_count: 80,
  first_bar_date: "2026-01-01",
  last_bar_date: "2026-04-12",
  trading_days_behind: null,
  reason: null,
};

function goodBars(): Bar[] {
  return Array.from({ length: 80 }, (_, i) => ({
    date: `2026-0${1 + Math.floor(i / 28)}-${String(1 + (i % 28)).padStart(2, "0")}`,
    open: "900",
    high: "930",
    low: "890",
    close: String(900 + (i % 9) * 2),
    volume: 1000,
    currency: "TWD",
    source: "twse",
  }));
}

function badBars(): Bar[] {
  return goodBars().map((b, i) => (i === 40 ? { ...b, close: "0" } : b));
}

const BASE_CARD: AdviceCard = {
  symbol: "2330",
  action: "hold",
  quantity_range: null,
  matched_rules: [],
  counterarguments: [],
  invalidation_conditions: [],
  confidence: "low",
  confidence_meaning: "信心等級反映規則一致性與資料完整度，非勝率或機率",
  rules_version: "1.0.2",
  as_of: "2026-04-12T09:00:00+08:00",
  observation_window: { start: "2025-05-01", end: "2026-04-12", bars: 300 },
  disclaimer: "x",
  limits_check: [],
  action_weights: [],
  direction_weights: [],
  has_conflict: false,
  aggregated_action: "hold",
  blocked_action: null,
  blocked_notices: [],
  downgrade_notices: [],
  evaluation: { total_rules: 3, evaluated_rules: 3, matched_rules: 0, data_completeness: 1, skipped_rules: [] },
};

const MATCHED_ADD = {
  id: "uptrend_ma_stack",
  name: "均線多頭排列",
  action: "add",
  weight: 0.5,
  weight_meaning: "權重為規則優先序，非機率、勝率或預期報酬",
  explanation: "5 日、20 日、60 日均線由上而下排列。",
  invalidation: null,
};

/** The three engine paths that yield `insufficient_data` (ADR-0045 supplement 2, 補二 1). */
const PATHS: Record<string, Partial<AdviceCard>> = {
  pathA: {
    evaluation: { total_rules: 3, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: [] },
  },
  pathB: {
    aggregated_action: "add",
    matched_rules: [MATCHED_ADD],
    direction_weights: [{ direction: "constructive", weight: 0.6, actions: ["add"] }],
    evaluation: { total_rules: 3, evaluated_rules: 3, matched_rules: 1, data_completeness: 0.3, skipped_rules: [] },
  },
  pathC: {
    evaluation: { total_rules: 3, evaluated_rules: 2, matched_rules: 0, data_completeness: 0.3, skipped_rules: [] },
  },
};

function insufficientCard(path: string, limits: LimitCheck[]): AdviceCard {
  return {
    ...BASE_CARD,
    action: "insufficient_data",
    aggregated_action: "insufficient_data",
    ...PATHS[path],
    limits_check: limits,
  };
}

/** The held `hold` control card carrying the same `limits_check`. */
function controlCard(limits: LimitCheck[]): AdviceCard {
  return { ...BASE_CARD, action: "hold", aggregated_action: "hold", limits_check: limits };
}

function response(card: AdviceCard, held: boolean, overrides: Partial<AdviceResponse> = {}): AdviceResponse {
  return {
    symbol: "2330",
    market: "TW",
    status: "ok",
    reason: null,
    as_of: "2026-04-12T09:00:00+08:00",
    held,
    position_ids: held ? [1] : [],
    portfolio_context: {} as unknown as AdviceResponse["portfolio_context"],
    context_notes: [],
    cap1_migration_notice: null,
    settings_fallback_notice: null,
    advice: card,
    data: META,
    ...overrides,
  };
}

const USABLE: DailyBarsUsability = { status: "usable" };
const UNUSABLE: DailyBarsUsability = { status: "unusable" };
const VERDICTS: Array<[string, DailyBarsUsability | null]> = [
  ["usable", USABLE],
  ["unusable", UNUSABLE],
  ["null", null],
];

function render(card: AdviceCard, held: boolean, verdict: DailyBarsUsability | null): string {
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      response: response(card, held),
      bars: verdict?.status === "unusable" ? badBars() : goodBars(),
      anchorSource: held ? "cost" : "close-not-held",
      avgCost: held ? 900 : null,
      market: "TW",
      barsUsability: verdict,
    }),
  );
}

const BLOCK_OPEN = '<div class="mt-3 space-y-2">';
const VIOLATION_BOX = /<div class="rounded-md border border-rose-800[^"]*">[\s\S]*?<\/div>/;
const NOT_EVALUABLE_LINE = /<p class="text-sm text-neutral-200">(?:另有|有) \d+ 條上限無法評估[^<]*<\/p>/;

/** Only 2-V / 2-M, 2-O and the container class are compared (2-R may legitimately differ on the control card). */
function limitSentences(html: string): { container: string | null; violation: string | null; notEvaluable: string | null } {
  return {
    container: html.includes(BLOCK_OPEN) ? BLOCK_OPEN : null,
    violation: html.match(VIOLATION_BOX)?.[0] ?? null,
    notEvaluable: html.match(NOT_EVALUABLE_LINE)?.[0] ?? null,
  };
}

function count(haystack: string, needle: string): number {
  return haystack.split(needle).length - 1;
}

describe("F-T17 insufficient-data card vs held control card (same limits_check)", () => {
  for (const [verdictName, verdict] of VERDICTS) {
    for (const path of Object.keys(PATHS)) {
      for (const [setName, limits] of Object.entries(LIMIT_SETS)) {
        for (const held of [true, false]) {
          const label = `${verdictName} / ${path} / ${setName} / ${held ? "held" : "candidate"}`;

          it(`2-V/2-M, 2-O and container match the control: ${label}`, () => {
            const html = render(insufficientCard(path, limits), held, verdict);
            const control = render(controlCard(limits), true, verdict);
            expect(limitSentences(html)).toEqual(limitSentences(control));
          });

          it(`no 2-R, no blocked-add sentence, nothing inside <details>: ${label}`, () => {
            const card = insufficientCard(path, limits);
            const html = render(card, held, verdict);
            expect(html).not.toContain("不代表你的部位在上限內");
            expect(html).not.toContain("擋下");
            for (const block of html.match(/<details[\s\S]*?<\/details>/g) ?? []) {
              expect(block).not.toContain("已違反");
              expect(block).not.toContain("條上限無法評估");
            }
          });
        }
      }
    }
  }

  it("2-R and the blocked-add sentence are not produced even when the card carries blocked_notices", () => {
    const card = {
      ...insufficientCard("pathB", LIMIT_SETS.both!),
      blocked_notices: ["加碼建議被第 1 條上限（單一標的佔比上限）擋下。"],
    };
    const n = buildLimitNotices(card, "no_action");
    expect(n.blockedNotices).toEqual([]);
    expect(n.actionNotice).toBeNull();
    const html = render(card, true, USABLE);
    expect(html).not.toContain("擋下");
    expect(html).not.toContain("不代表你的部位在上限內");
  });

  it("neither violated nor not evaluable: the container is not rendered and no pass-style wording appears", () => {
    for (const [, verdict] of VERDICTS) {
      for (const held of [true, false]) {
        const html = render(insufficientCard("pathA", LIMIT_SETS.neither!), held, verdict);
        // 行為變更（風控 RC-1078）: while the verdict is unusable, cap 4 (passed here) counts as not evaluable
        // (supplement four, 補 4.5 point 2), so this set is no longer the "neither" set; it is verified by
        // F-T18 assertion 1 below. The other verdicts keep every original assertion.
        if (verdict?.status === "unusable") {
          const twoO = buildNotEvaluableLimitsNotice(1, false);
          // RC-1256: the whole <p> equals the 2-O sentence (a "另有 1 條" variant must not satisfy a substring match).
          expect(limitSentences(html).notEvaluable).toBe(`<p class="text-sm text-neutral-200">${twoO}</p>`);
          // RC-1256: the 2-O sentence appears exactly once.
          expect(count(html, twoO)).toBe(1);
          expect(html).not.toContain("已違反");
          // RC-1256: nothing but the 2-O sentence may carry pass-style wording once it is removed.
          const rest = html.replace(twoO, "");
          expect(rest).not.toContain("通過");
          expect(rest).not.toContain("符合");
          continue;
        }
        expect(html).not.toContain(BLOCK_OPEN);
        expect(html).not.toContain("已違反");
        expect(html).not.toContain("無法評估，不代表已通過");
        expect(html).not.toContain("通過");
        expect(html).not.toContain("符合");
      }
    }
  });

  it("the sentences are really shown (guards against a vacuous equality with an empty control)", () => {
    const html = render(insufficientCard("pathA", LIMIT_SETS.both!), true, USABLE);
    expect(html).toContain("已違反 2 條上限：");
    expect(html).toContain("另有 1 條上限無法評估，不代表已通過；見下方建議卡。");
  });
});

describe("F-T17 unusable: hiding of figures computed from daily bars, and main view order", () => {
  it("cap 4 figures are hidden exactly as on the control card; other caps keep their figures", () => {
    const html = render(insufficientCard("pathA", LIMIT_SETS.both!), true, UNUSABLE);
    const control = render(controlCard(LIMIT_SETS.both!), true, UNUSABLE);
    expect(limitSentences(html).violation).toEqual(limitSentences(control).violation);
    expect(html).not.toContain("1.52%");
    expect(html).toContain("35.79%");
  });

  for (const held of [true, false]) {
    it(`order: grid -> RC-801 line 1 -> limit block -> disclaimer (${held ? "held" : "candidate"})`, () => {
      const html = render(insufficientCard("pathA", LIMIT_SETS.both!), held, UNUSABLE);
      const line1 = buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE);
      const grid = html.indexOf('<div class="grid');
      const line = html.indexOf(line1);
      const block = html.indexOf(BLOCK_OPEN);
      const disclaimer = html.indexOf(OPERATION_REFERENCE_DISCLAIMER);
      for (const idx of [grid, line, block, disclaimer]) expect(idx).toBeGreaterThan(-1);
      expect(grid).toBeLessThan(line);
      expect(line).toBeLessThan(block);
      expect(block).toBeLessThan(disclaimer);
    });
  }

  it("the limit block is not a descendant of the headline container (RC-1064), and no connective word precedes it", () => {
    const html = render(insufficientCard("pathA", LIMIT_SETS.both!), true, USABLE);
    const slot = html.match(/<div class="flex min-h-\[3\.5rem\][^"]*">([\s\S]*?)<\/div><div class="grid/);
    expect(slot).not.toBeNull();
    expect(slot![1]).not.toContain("條上限");
    expect(slot![1]).not.toContain("已違反");
    expect(html.indexOf(BLOCK_OPEN)).toBeGreaterThan(html.indexOf('<div class="grid'));
    const violation = html.match(VIOLATION_BOX)![0];
    for (const connective of ["因此", "所以", "由於"]) expect(violation).not.toContain(connective);
  });
});

describe("F-T17 page level: advice card exists and its expanded content carries the limits list (ADR-0045 補 3.4)", () => {
  const NO_POSITIONS = { items: [], as_of: "x" };

  function renderPage(advice: AdviceResponse, bars: Bar[]): string {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const barsResponse: BarsResponse = { symbol: "2330", market: "TW", status: "ok", reason: null, data: META, as_of: "x", bars };
    client.setQueryData(["bars", "2330", "TW"], barsResponse);
    client.setQueryData(["advice", "2330", "TW"], advice);
    client.setQueryData(["positions"], NO_POSITIONS);
    return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
  }

  /** The list rows (`<li>`) of the risk limits list, keyed by "第 N 條". */
  function listRow(html: string, index: number): string | null {
    const rows = html.split("<li ").slice(1);
    return rows.find((row) => row.includes(`第 ${index} 條・`) || row.includes(`第 <!-- -->${index}<!-- --> 條・`)) ?? null;
  }

  for (const [setName, limits] of Object.entries(LIMIT_SETS)) {
    if (setName === "neither") continue;
    it(`${setName}: the advice card sits below, collapsed, and its content has the list (2-O ⊆ list "無法評估")`, () => {
      for (const bars of [goodBars(), badBars()]) {
        const html = renderPage(response(insufficientCard("pathA", limits), true), bars);
        // The limit sentences are in the main view, before the (collapsed) advice card.
        const cardStart = html.indexOf(`<h2 class="text-lg font-semibold text-neutral-100">${ADVICE_CARD_TITLE}</h2>`);
        expect(cardStart).toBeGreaterThan(-1);
        const blockAt = html.indexOf(BLOCK_OPEN);
        expect(blockAt).toBeGreaterThan(-1);
        expect(blockAt).toBeLessThan(cardStart);
        const details = html.slice(html.lastIndexOf('<details class="group rounded-lg border border-neutral-800"', cardStart));
        expect(details.startsWith('<details class="group rounded-lg border border-neutral-800">')).toBe(true);
        expect(details).not.toMatch(/^<details[^>]*\bopen\b/);
        // Every cap counted by 2-O (not cap 5) is labelled 無法評估 on the list. Containment only, no equality of counts.
        for (const cap of limits.filter((l) => l.status === "not_evaluable" && l.id !== "kelly_fraction")) {
          const row = listRow(details, cap.index);
          expect(row, `row for cap ${cap.index}`).not.toBeNull();
          expect(row!).toContain("無法評估");
        }
      }
    });
  }

  it("unusable with cap 4 passed: 2-O counts cap 4 too (2), without the flag it stays 1, and the list shows both rows", () => {
    const limits = [CAP2_NOT_EVALUABLE, CAP4_PASSED];
    const html = renderPage(response(insufficientCard("pathA", limits), true), badBars());
    const n = buildLimitNotices(insufficientCard("pathA", limits), "no_action", true);
    // 行為變更（風控 RC-1078）: with the verdict unusable, cap 4 (passed) is counted too, so 2-O is 2 here
    // (supplement four, 補 4.5 point 2; F-T18 assertion 1). Without the flag the original count of 1 holds.
    expect(n.notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(2, false));
    expect(buildLimitNotices(insufficientCard("pathA", limits), "no_action").notEvaluableNotice).toContain("有 1 條上限無法評估");
    expect(listRow(html, 2)!).toContain("無法評估");
    expect(listRow(html, 4)!).toContain("無法評估");
  });

  it("cap 5 not_evaluable: excluded from 2-O, so the list may show more", () => {
    const limits = [CAP3_PASSED, CAP5_NOT_EVALUABLE];
    const n = buildLimitNotices(insufficientCard("pathA", limits), "no_action");
    expect(n.notEvaluableNotice).toBeNull();
    const html = renderToStaticMarkup(
      createElement(AdviceCardView, { advice: insufficientCard("pathA", limits), lastBarDate: "2026-04-12", barsPresentation: null }),
    );
    expect(listRow(html, 5)!).toContain("無法評估");
  });

  it("the list holds every cap on the card (AdviceCardView renders the list unconditionally)", () => {
    const html = renderToStaticMarkup(
      createElement(AdviceCardView, { advice: insufficientCard("pathA", LIMIT_SETS.both!), lastBarDate: "2026-04-12", barsPresentation: null }),
    );
    for (const cap of LIMIT_SETS.both!) expect(listRow(html, cap.index), `cap ${cap.index}`).not.toBeNull();
  });
});

describe("K-25 source scan: one constructor, kind passed through", () => {
  const card = readFileSync(fileURLToPath(new URL("../../position/[symbol]/DecisionCard.tsx", import.meta.url)), "utf8");
  const notices = readFileSync(fileURLToPath(new URL("../limitNotices.ts", import.meta.url)), "utf8");

  it("exactly one buildLimitNotices call in DecisionCard.tsx, passing model.kind as is", () => {
    expect(count(card, "buildLimitNotices(")).toBe(1);
    expect(card).toContain("buildLimitNotices(card, model.kind, showUnusableBarsNotice)");
  });

  it("D-3: the condition lists the three kinds explicitly", () => {
    expect(card).toContain(
      'card !== null && (model.kind === "held" || model.kind === "candidate" || model.kind === "no_action")',
    );
    expect(card).not.toMatch(/model\.kind\s*!==\s*"no_price"\s*\?\s*buildLimitNotices/);
  });

  it("D-3: no conversion of no_action into held or candidate before the call", () => {
    const call = card.slice(card.indexOf("const limitNotices"), card.indexOf("buildLimitNotices(card, model.kind"));
    expect(call).not.toContain("card.held");
    expect(call).not.toContain('"held" :');
    expect(call).not.toContain('"candidate" :');
  });

  it("D-3: the kind parameter admits no_action, and the existing held-only checks are untouched", () => {
    expect(notices).toContain('kind: "held" | "candidate" | "no_action"');
    expect(notices).toContain('kind === "held" ? [...card.blocked_notices] : []');
    expect(notices).toContain('kind === "held" && violated.length > 0 && NOTICE_ACTIONS.includes(card.action)');
  });

  it("D-4: NOTICE_ACTIONS still holds only hold", () => {
    expect(notices).toContain('const NOTICE_ACTIONS: readonly CardAction[] = ["hold"];');
  });

  it("the traceability mark is verbatim (C-15)", () => {
    const mark = "風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1";
    expect(card).toContain(mark);
    expect(notices).toContain(mark);
  });

  it("page.tsx still gates the advice card on status ok and a non-null advice, inside a collapsed <details> (補 3.4 (1), (2))", () => {
    const page = readFileSync(fileURLToPath(new URL("../../position/[symbol]/page.tsx", import.meta.url)), "utf8");
    expect(page).toContain('advice.isSuccess && advice.data.status === "ok" && advice.data.advice && (');
    expect(page).toContain('<details className="group rounded-lg border border-neutral-800">');
    expect(page).toContain("{ADVICE_CARD_TITLE}");
  });
});
