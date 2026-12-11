/**
 * W-21 small PR (RC-1019 current defect; wording RC-1045; assertions RC-1050 / RC-1051 / RC-1059 / RC-1082;
 * F-T16, K-23, K-24, C-2, C-3, C-4, C-5).
 *
 * The daily-bar verdict states that exist today are `usable`, `unusable` and `null` (no ok bars envelope).
 * `empty` and unknown values are added by F-2 and `gap` by F-3, in the PRs that introduce them.
 *
 * Fixture rule names, explanations and weight meanings deliberately contain no `HELD_ACTION_LABELS` value
 * (RC-1082), so any label found on a page can only come from the page's own rendering.
 */
import { readFileSync, readdirSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import {
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_CARD_XREF_INSUFFICIENT_DATA,
  ADVICE_CARD_XREF_UNUSABLE_BARS,
  ADVICE_OPPOSING_DIRECTIONS_NOTE,
  HELD_ACTION_LABELS,
  INSUFFICIENT_DATA_NO_EVALUATION,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
  buildStaleDataProminentNotice,
  pickAdviceCardXrefInsufficientLayer,
} from "../../../lib/adviceWording";
import { buildDecisionCardUnusableBarsLine1 } from "../../../lib/decisionCardWording";
import { buildOperationSummary, isInsufficientDataCard } from "../../../lib/operationSummary";
import { OPERATION_REFERENCE_DISCLAIMER, UNVALIDATED_LABEL } from "../../../lib/riskRemediationWording";
import { ADVICE_CARD_XREF_TO_SUMMARY } from "../../../lib/sectionTaglines";
import type { DailyBarsUsability } from "../../../lib/dailyBarsUsability";
import type { AdviceCard, AdviceResponse, Bar, CardAction, DirectionWeight, MatchedRule } from "../../../lib/types";
import { AdviceCardView } from "../AdviceCardView";
import { DecisionCardBody } from "../DecisionCard";
import { KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE } from "../KeyLevelsPanel";
import { SummaryBody } from "../OperationSummaryPanel";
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
  makeResponse,
} from "./unusableBarsFixtures";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

const W21 = "本次沒有產生結論；本卡以下的命中規則與跳過的規則不是結論，也不是操作建議。";
const XREF_CLASS = "text-xs text-neutral-400";
const CONTAINER_OPEN = '<div class="space-y-3 border-t border-neutral-800 p-5">';
const ADVICE_DETAILS_OPEN = '<details class="group rounded-lg border border-neutral-800">';
const SETTINGS_FALLBACK = "fixture settings fallback sentence";

// ---------------------------------------------------------------------------------------------------------
// Fixtures (F-T16): held and candidate for each of the three engine paths.
// ---------------------------------------------------------------------------------------------------------

const CON = (weight: number): DirectionWeight => ({ direction: "constructive", weight, actions: ["add"] });
const DEF = (weight: number): DirectionWeight => ({ direction: "defensive", weight, actions: ["reduce", "stop_loss", "take_profit"] });
const NEU = (weight: number): DirectionWeight => ({ direction: "neutral", weight, actions: ["hold"] });

function rule(id: string, action: string, weight: number): MatchedRule {
  return {
    id,
    name: `fixture rule ${id}`,
    action,
    weight,
    weight_meaning: "fixture weight meaning",
    explanation: `fixture rule ${id} explanation`,
    invalidation: null,
  };
}

function skipped(n: number): AdviceCard["evaluation"]["skipped_rules"] {
  return Array.from({ length: n }, (_, i) => ({
    id: `skipped_${i}`,
    name: `fixture skipped ${i}`,
    reason: "fixture skip reason",
    missing_fields: ["fixture_field"],
  }));
}

type Path = "A" | "B" | "C";

interface Fixture {
  name: string;
  path: Path;
  held: boolean;
  opposing: boolean;
  violated: boolean;
  response: AdviceResponse;
}

function violatedLimits(card: AdviceCard): AdviceCard["limits_check"] {
  return card.limits_check.map((l) =>
    l.index === 2 ? { ...l, status: "violated" as const, detail: "fixture violated detail", observed: 0.35, threshold: 0.3 } : l,
  );
}

function build(
  name: string,
  path: Path,
  held: boolean,
  opts: { opposing?: boolean; violated?: boolean; contextNotes?: string[] } = {},
): Fixture {
  const opposing = opts.opposing ?? false;
  const violated = opts.violated ?? false;
  let card: AdviceCard;
  if (path === "A") {
    card = makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: [],
      directions: [],
      evaluation: { total_rules: 12, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: skipped(3) },
    });
  } else if (path === "C") {
    card = makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: [],
      directions: [],
      evaluation: { total_rules: 12, evaluated_rules: 5, matched_rules: 0, data_completeness: 0.4, skipped_rules: skipped(7) },
    });
  } else {
    const rules = opposing ? [rule("c1", "add", 0.6), rule("d1", "reduce", 0.4)] : [rule("c1", "add", 0.6), rule("n1", "hold", 0.4)];
    const directions = opposing ? [CON(0.6), DEF(0.4)] : [CON(0.6), NEU(0.4)];
    card = makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules,
      directions,
      evaluation: { total_rules: 12, evaluated_rules: 6, matched_rules: rules.length, data_completeness: 0.45, skipped_rules: skipped(6) },
    });
    card = { ...card, has_conflict: true };
  }
  card = { ...card, confidence: "low", blocked_notices: [], downgrade_notices: [] };
  if (violated) card = { ...card, limits_check: violatedLimits(card) };
  const response = {
    ...makeResponse(card, held),
    context_notes: opts.contextNotes ?? [],
    settings_fallback_notice: SETTINGS_FALLBACK,
    data: { ...makeResponse(card, held).data, trading_days_behind: 10 },
  };
  return { name, path, held, opposing, violated, response };
}

const FIXTURES: Fixture[] = [];
for (const held of [true, false]) {
  const who = held ? "held" : "candidate";
  FIXTURES.push(
    build(`${who} / path A`, "A", held),
    build(`${who} / path B opposing`, "B", held, { opposing: true }),
    build(`${who} / path B not opposing, with a violated cap`, "B", held, { violated: true }),
    build(`${who} / path C`, "C", held),
    build(`${who} / path C with context_notes`, "C", held, { contextNotes: ["fixture context note"] }),
  );
}

/** Verdict states that exist today. `bars === null` means the page has no ok bars envelope. */
interface State {
  name: string;
  bars: Bar[] | null;
  verdict: DailyBarsUsability | null;
  unusable: boolean;
}
const STATES: State[] = [
  { name: "usable", bars: goodBars(), verdict: { status: "usable" }, unusable: false },
  { name: "unusable", bars: badBars(), verdict: { status: "unusable" }, unusable: true },
  { name: "null", bars: null, verdict: null, unusable: false },
];

function renderPage(bars: Bar[] | null, advice: AdviceResponse): string {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  if (bars !== null) client.setQueryData(["bars", "2330", "TW"], barsResponse(bars));
  client.setQueryData(["advice", "2330", "TW"], advice);
  client.setQueryData(["positions"], NO_POSITIONS);
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
}

function renderDecisionCard(f: AdviceResponse, s: State, held: boolean): string {
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      response: f,
      bars: s.bars,
      anchorSource: held ? "cost" : "close-not-held",
      avgCost: held ? 900 : null,
      market: "TW",
      barsUsability: s.verdict,
    }),
  );
}

function count(html: string, needle: string): number {
  return html.split(needle).length - 1;
}

function indexesOf(html: string, needle: string): number[] {
  const out: number[] = [];
  let at = html.indexOf(needle);
  while (at !== -1) {
    out.push(at);
    at = html.indexOf(needle, at + needle.length);
  }
  return out;
}

/** The advice card's expanded container, from its opening tag to the end of the section. */
function adviceRegion(html: string): string {
  const start = html.indexOf(ADVICE_DETAILS_OPEN);
  expect(start).toBeGreaterThan(-1);
  return html.slice(start, html.indexOf("</div></details></section>", start));
}

function directionSection(html: string): string | null {
  const start = html.indexOf(">命中規則方向</h3>");
  if (start === -1) return null;
  return html.slice(start, html.indexOf(">風險上限檢查</h3>", start));
}

function limitsSection(html: string): string {
  const start = html.indexOf(">風險上限檢查</h3>");
  expect(start).toBeGreaterThan(-1);
  return html.slice(start, html.indexOf(">資料完整度</h3>", start));
}

function readApp(rel: string): string {
  return readFileSync(fileURLToPath(new URL(`../../../${rel}`, import.meta.url)), "utf8");
}

function walkSources(dir: string, out: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (entry === "__tests__" || entry === "node_modules") continue;
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walkSources(full, out);
    else if (/\.(ts|tsx)$/.test(entry)) out.push(full);
  }
  return out;
}
const APP_DIR = fileURLToPath(new URL("../../../", import.meta.url));

// ---------------------------------------------------------------------------------------------------------

describe("W-21 F-T16: fixtures really are insufficient-data cards of the three engine paths", () => {
  it("every fixture is judged an insufficient-data card and is a no_action operation summary", () => {
    expect(FIXTURES).toHaveLength(10);
    for (const f of FIXTURES) {
      expect(isInsufficientDataCard(f.response), f.name).toBe(true);
      expect(buildOperationSummary(f.response).kind, f.name).toBe("no_action");
      const card = f.response.advice;
      expect(card?.blocked_notices, f.name).toEqual([]);
      expect(card?.downgrade_notices, f.name).toEqual([]);
      expect(card?.confidence, f.name).toBe("low");
    }
  });

  it("the fixtures cover held and candidate, paths A, B (opposing and not) and C, a violated cap and context_notes", () => {
    for (const held of [true, false]) {
      const group = FIXTURES.filter((f) => f.held === held);
      expect(new Set(group.map((f) => f.path))).toEqual(new Set(["A", "B", "C"]));
      expect(group.some((f) => f.path === "B" && f.opposing)).toBe(true);
      expect(group.some((f) => f.path === "B" && !f.opposing)).toBe(true);
      expect(group.some((f) => f.violated)).toBe(true);
      expect(group.some((f) => f.response.context_notes.length > 0)).toBe(true);
    }
  });

  it("no fixture text contains any HELD_ACTION_LABELS value (RC-1082)", () => {
    const labels = Object.values(HELD_ACTION_LABELS);
    for (const f of FIXTURES) {
      const card = f.response.advice;
      expect(card).not.toBeNull();
      const texts = [
        ...(card?.matched_rules ?? []).flatMap((r) => [r.name, r.explanation, r.weight_meaning]),
        ...(card?.evaluation.skipped_rules ?? []).flatMap((r) => [r.name, r.reason]),
        ...(card?.limits_check ?? []).flatMap((l) => [l.name, l.detail]),
        ...f.response.context_notes,
        SETTINGS_FALLBACK,
      ];
      for (const t of texts) for (const label of labels) expect(t, `${f.name}: ${t}`).not.toContain(label);
    }
  });
});

describe("W-21 F-T16 / K-23: the whole page, every fixture, every verdict state", () => {
  for (const f of FIXTURES) {
    for (const s of STATES) {
      it(`${f.name} / ${s.name}: first child of the expanded container is W-21, once, in place`, () => {
        const html = renderPage(s.bars, f.response);
        const region = adviceRegion(html);
        // First child of the expanded container, verbatim, with the existing element and class.
        expect(region).toContain(`${CONTAINER_OPEN}<p class="${XREF_CLASS}">${W21}</p>`);
        expect(region.indexOf(CONTAINER_OPEN) + CONTAINER_OPEN.length).toBe(
          region.indexOf(`<p class="${XREF_CLASS}">${W21}</p>`),
        );
        expect(count(html, W21)).toBe(1);
        expect(count(html, `<p class="${XREF_CLASS}">${W21}</p>`)).toBe(1);
        // Neither the old sentence nor any W-19 text.
        expect(html).not.toContain(ADVICE_CARD_XREF_TO_SUMMARY);
        expect(html).not.toContain("已完整列於上方操作摘要");
        // The only `<details>` among its ancestors is the advice card's outer one.
        const before = region.slice(0, region.indexOf(W21));
        expect(count(before, "<details")).toBe(1);
        expect(count(before, "</details>")).toBe(0);
        // W-21 does not depend on the verdict state.
        const fromContainer = (r: string) => r.slice(r.indexOf(CONTAINER_OPEN), r.indexOf("</p>", r.indexOf(CONTAINER_OPEN)) + 4);
        expect(fromContainer(region)).toBe(fromContainer(adviceRegion(renderPage(STATES[0]?.bars ?? null, f.response))));
      });

      it(`${f.name} / ${s.name}: the named sections are always rendered (matched-rules title, skipped list)`, () => {
        const html = renderPage(s.bars, f.response);
        const region = adviceRegion(html);
        const title = s.unusable ? MATCHED_RULES_HEADING_UNUSABLE_BARS : `命中規則（${f.response.advice?.matched_rules.length ?? -1} 條）`;
        expect(title).toContain("命中規則");
        expect(region).toContain(`>${title}</h3>`);
        expect(region).toContain("因資料不足被跳過的規則");
        expect(region).toContain("fixture skipped 0");
      });

      it(`${f.name} / ${s.name}: operation summary equals the usable output; decision card keeps the disclaimer outside any <details>`, () => {
        const usable = renderToStaticMarkup(createElement(SummaryBody, { response: f.response, barsPresentation: null}));
        const here = renderToStaticMarkup(createElement(SummaryBody, { response: f.response, barsPresentation: s.unusable ? "unusable" : null}));
        expect(here).toBe(usable);

        const card = renderDecisionCard(f.response, s, f.held);
        const at = card.indexOf(OPERATION_REFERENCE_DISCLAIMER);
        expect(at).toBeGreaterThan(-1);
        const before = card.slice(0, at);
        expect(count(before, "<details") - count(before, "</details>")).toBe(0);

        // 5.1 last row: each of the five elements is present exactly when it is in the usable state.
        const vector = (html: string) => [
          html.includes(OPERATION_REFERENCE_DISCLAIMER),
          html.includes(UNVALIDATED_LABEL),
          html.includes(SETTINGS_FALLBACK),
          html.includes("border-rose-800"),
          html.includes(buildStaleDataProminentNotice("2026-04-12", 10)),
        ];
        const usableCard = renderDecisionCard(f.response, STATES[0] as State, f.held);
        expect(vector(card)).toEqual(vector(usableCard));
        expect(vector(card)[0]).toBe(true);
      });
    }
  }

  it("the same advice yields the identical W-21 node text and class in every verdict state", () => {
    for (const f of FIXTURES) {
      const nodes = STATES.map((s) => {
        const region = adviceRegion(renderPage(s.bars, f.response));
        const start = region.indexOf(`<p class="${XREF_CLASS}">`);
        return region.slice(start, region.indexOf("</p>", start) + 4);
      });
      expect(new Set(nodes).size, f.name).toBe(1);
      expect(nodes[0]).toBe(`<p class="${XREF_CLASS}">${W21}</p>`);
    }
  });
});

describe("W-21 RC-1059: decision card and operation summary say the same thing on every verdict state", () => {
  for (const f of FIXTURES) {
    for (const s of STATES) {
      it(`${f.name} / ${s.name}: title is the insufficient-data label, small line is INSUFFICIENT_DATA_NO_EVALUATION`, () => {
        const title = `<span class="inline-block rounded-md border border-neutral-700 bg-neutral-900 px-4 py-2 text-2xl font-bold text-neutral-100">${HELD_ACTION_LABELS.insufficient_data}</span>`;
        const small = `<span class="text-sm text-neutral-400">${INSUFFICIENT_DATA_NO_EVALUATION}</span>`;
        const card = renderDecisionCard(f.response, s, f.held);
        const summary = renderToStaticMarkup(createElement(SummaryBody, { response: f.response, barsPresentation: s.unusable ? "unusable" : null}));
        for (const html of [card, summary]) {
          expect(html).toContain(title);
          expect(html).toContain(small);
        }
        expect(HELD_ACTION_LABELS.insufficient_data).toBe("資料不足");
        expect(INSUFFICIENT_DATA_NO_EVALUATION).toBe("本次不提供操作評估");
      });
    }

    it(`${f.name} / unusable: the decision card main view carries the current unusable-bars first line verbatim`, () => {
      const card = renderDecisionCard(f.response, STATES[1] as State, f.held);
      const line1 = buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE);
      expect(card).toContain(`<p class="mt-2 text-xs text-neutral-400">${line1}</p>`);
      const at = card.indexOf(line1);
      const before = card.slice(0, at);
      expect(count(before, "<details") - count(before, "</details>")).toBe(0);
    });
  }
});

describe("W-21 F-T16: opposing group keeps W-20, violated group keeps its violation, no blocked or downgrade block", () => {
  it("opposing fixtures render W-20 once and W-21 once", () => {
    const opposing = FIXTURES.filter((f) => f.opposing);
    expect(opposing).toHaveLength(2);
    for (const f of opposing) {
      for (const s of STATES) {
        const html = renderPage(s.bars, f.response);
        expect(count(html, ADVICE_OPPOSING_DIRECTIONS_NOTE), `${f.name} / ${s.name}`).toBe(1);
        expect(count(html, W21), `${f.name} / ${s.name}`).toBe(1);
      }
    }
    for (const f of FIXTURES.filter((x) => !x.opposing)) {
      expect(renderPage(goodBars(), f.response)).not.toContain(ADVICE_OPPOSING_DIRECTIONS_NOTE);
    }
  });

  it("violated fixtures: the limits list still marks the violation; no blocked block, no downgrade block", () => {
    const violated = FIXTURES.filter((f) => f.violated);
    expect(violated.length).toBeGreaterThan(0);
    for (const f of violated) {
      for (const s of STATES) {
        const html = renderPage(s.bars, f.response);
        const limits = limitsSection(html);
        expect(limits, `${f.name} / ${s.name}`).toContain("已違反");
        expect(limits).toContain("fixture violated detail");
        const region = adviceRegion(html);
        expect(region).not.toContain("加碼建議被風險上限擋下");
        expect(region).not.toContain('role="alert"');
        expect(region).not.toContain('<div role="alert" class="mt-4 rounded-md border border-rose-800');
        expect(region).not.toContain('<div class="mt-4 rounded-md border border-amber-800 bg-amber-950/40');
      }
    }
  });

  it("violated fixtures: the violated row is byte-identical to the same advice with a non-insufficient action", () => {
    for (const f of FIXTURES.filter((x) => x.violated)) {
      const card = f.response.advice as AdviceCard;
      const control: AdviceCard = { ...card, action: "hold" as CardAction, aggregated_action: "hold" as CardAction };
      for (const s of STATES) {
        const renderCard = (c: AdviceCard) =>
          renderToStaticMarkup(createElement(AdviceCardView, { advice: c, lastBarDate: "2026-04-12", barsPresentation: s.unusable ? "unusable" : null}));
        const row = (html: string) => {
          const sec = limitsSection(html);
          const li = sec.indexOf("第 2 條・");
          return sec.slice(sec.lastIndexOf("<li", li), sec.indexOf("</li>", li) + 5);
        };
        expect(row(renderCard(card)), `${f.name} / ${s.name}`).toBe(row(renderCard(control)));
        expect(row(renderCard(card))).toContain("已違反");
      }
    }
  });
});

describe("W-21 RC-1082: action labels on an insufficient-data page stay inside direction rows", () => {
  const LABELS = Object.entries(HELD_ACTION_LABELS)
    .filter(([key]) => key !== "insufficient_data")
    .map(([, value]) => value);

  /** Every label occurrence must sit inside a direction-row `<li>` (text含「（命中動作：」) of the direction section. */
  function misplacedLabels(html: string): string[] {
    const bad: string[] = [];
    const section = directionSection(html);
    const sectionStart = section === null ? -1 : html.indexOf(section);
    for (const label of LABELS) {
      for (const at of indexesOf(html, label)) {
        const liStart = html.lastIndexOf("<li", at);
        const liEnd = html.indexOf("</li>", at);
        const closedBefore = html.indexOf("</li>", liStart);
        const insideSingleLi = liStart !== -1 && liEnd !== -1 && closedBefore === liEnd;
        const liText = insideSingleLi ? html.slice(liStart, liEnd) : "";
        const inSection = section !== null && at >= sectionStart && at < sectionStart + section.length;
        if (!(insideSingleLi && inSection && liText.includes("（命中動作："))) bad.push(`${label} @${at}`);
      }
    }
    return bad;
  }

  it("path B, held cards: every label occurrence is inside a direction row; the section and the prefix exist", () => {
    const group = FIXTURES.filter((x) => x.path === "B" && x.held);
    expect(group).toHaveLength(2);
    for (const f of group) {
      for (const s of STATES) {
        const html = renderPage(s.bars, f.response);
        expect(misplacedLabels(html), `${f.name} / ${s.name}`).toEqual([]);
        const section = directionSection(html);
        expect(section, `${f.name} / ${s.name}`).not.toBeNull();
        expect(section).toContain("（命中動作：");
        expect(html).toContain(">命中規則方向</h3>");
        // The check is not vacuous: a held path B card really prints at least one label.
        expect(LABELS.some((l) => (section ?? "").includes(l))).toBe(true);
      }
    }
  });

  // RC-1086: before the L-8 small PR a candidate direction row prints the parenthesis, after it does not;
  // both states are accepted, so only the section is asserted here (rule 1 still applies below).
  it("path B, candidate cards: the direction section exists; rule 1 holds whether or not the parenthesis is printed", () => {
    const group = FIXTURES.filter((x) => x.path === "B" && !x.held);
    expect(group).toHaveLength(2);
    for (const f of group) {
      for (const s of STATES) {
        const html = renderPage(s.bars, f.response);
        expect(misplacedLabels(html), `${f.name} / ${s.name}`).toEqual([]);
        expect(directionSection(html), `${f.name} / ${s.name}`).not.toBeNull();
        expect(html).toContain(">命中規則方向</h3>");
      }
    }
  });

  it("paths A and C: no label other than the insufficient-data one anywhere, and no direction section", () => {
    for (const f of FIXTURES.filter((x) => x.path !== "B")) {
      for (const s of STATES) {
        const html = renderPage(s.bars, f.response);
        for (const label of LABELS) expect(html, `${f.name} / ${s.name}: ${label}`).not.toContain(label);
        expect(html).not.toContain(">命中規則方向</h3>");
      }
    }
  });

  it("the helper itself rejects a label placed outside a direction row", () => {
    expect(misplacedLabels(`<p>${LABELS[0]}</p>`)).toHaveLength(1);
  });
});

describe("W-21 F-T13: non-insufficient cards never show W-21 and keep the current first line", () => {
  const OTHERS: ReadonlyArray<readonly [string, AdviceResponse]> = [
    ["held hold", heldHold()],
    ["held reduce", heldReduce()],
    ["held take_profit", heldTakeProfit()],
    ["held stop_loss", heldStopLoss()],
    ["held add", heldAdd()],
    ["held downgraded hold", heldDowngradedHold()],
    ["held concentration only", heldConcentrationOnly()],
    ["candidate add", candidateAdd()],
  ];

  it("none of the F-T13 fixtures is an insufficient-data card, and none yields no_action", () => {
    for (const [name, response] of OTHERS) {
      expect(isInsufficientDataCard(response), name).toBe(false);
      expect(buildOperationSummary(response).kind, name).not.toBe("no_action");
    }
  });

  it("C-4: usable, empty and missing verdicts keep the byte-identical ADVICE_CARD_XREF_TO_SUMMARY first line; an unusable verdict shows W-19 (H-3)", () => {
    for (const [name, response] of OTHERS) {
      for (const s of STATES) {
        const html = renderPage(s.bars, response);
        expect(html, `${name} / ${s.name}`).not.toContain(W21);
        // ADR-0045 F-3 (H-3, supplement 1 2.1 first row, RC-975): the unusable verdict gets the W-19 unusable
        // sentence; the other states are unchanged.
        const first = s.unusable ? ADVICE_CARD_XREF_UNUSABLE_BARS : ADVICE_CARD_XREF_TO_SUMMARY;
        expect(adviceRegion(html), `${name} / ${s.name}`).toContain(
          `${CONTAINER_OPEN}<p class="${XREF_CLASS}">${first}</p>`,
        );
      }
    }
  });

  it("a response whose advice is null, or whose status is insufficient_data, is not an insufficient-data card", () => {
    expect(isInsufficientDataCard({ status: "ok", advice: null })).toBe(false);
    expect(isInsufficientDataCard({ status: "insufficient_data", advice: heldHold().advice })).toBe(false);
    expect(buildOperationSummary({ ...heldHold(), status: "insufficient_data" }).kind).toBe("no_price");
  });
});

describe("W-21 C-3: the picker takes only the judgement result and the verdict state", () => {
  it("true: every verdict state, including null and an unknown string, returns W-21", () => {
    for (const verdict of ["usable", "unusable", "empty", null, "gap", "some-unknown-state"]) {
      expect(pickAdviceCardXrefInsufficientLayer(true, verdict), String(verdict)).toBe(W21);
    }
  });

  it("false: every verdict state falls through to the next layer (null)", () => {
    for (const verdict of ["usable", "unusable", "empty", null, "gap", "some-unknown-state"]) {
      expect(pickAdviceCardXrefInsufficientLayer(false, verdict), String(verdict)).toBeNull();
    }
  });

  it("the signature has exactly two parameters", () => {
    expect(pickAdviceCardXrefInsufficientLayer.length).toBe(2);
  });
});

describe("W-21 K-24 / C-2 / C-5: single source of the judgement and of the wording (source scan)", () => {
  const pageSrc = readApp("position/[symbol]/page.tsx");
  const wordingSrc = readApp("lib/adviceWording.ts");

  it("the judgement `action === \"insufficient_data\"` is written only in operationSummary.ts", () => {
    const hits = walkSources(APP_DIR).filter((file) => /action\s*[!=]==?\s*"insufficient_data"/.test(readFileSync(file, "utf8")));
    expect(hits.map((file) => file.slice(APP_DIR.length))).toEqual(["lib/operationSummary.ts"]);
    expect(readApp("lib/operationSummary.ts")).toContain("isInsufficientDataCard(response)");
    expect(pageSrc).toContain("isInsufficientDataCard(advice.data)");
  });

  it("C-2: page.tsx has no more double-quoted \"insufficient_data\" than the base (exactly the 3 status comparisons); adviceWording.ts has none", () => {
    expect(count(pageSrc, '"insufficient_data"')).toBe(3);
    expect(count(wordingSrc, '"insufficient_data"')).toBe(0);
  });

  it("C-5: the literal exists in exactly one non-test source file, adviceWording.ts; page.tsx references only the picker", () => {
    const hits = walkSources(APP_DIR).filter((file) => readFileSync(file, "utf8").includes(W21));
    expect(hits.map((file) => file.slice(APP_DIR.length))).toEqual(["lib/adviceWording.ts"]);
    expect(pageSrc).not.toContain(W21);
    expect(pageSrc).not.toContain("{ADVICE_CARD_XREF_INSUFFICIENT_DATA}");
    expect(wordingSrc).toContain(`export const ADVICE_CARD_XREF_INSUFFICIENT_DATA = "${W21}";`);
  });

  it("the constant's right-hand side is a string literal, not an alias", () => {
    expect(wordingSrc).toMatch(/export const ADVICE_CARD_XREF_INSUFFICIENT_DATA = "[^"]+";/);
  });

  it("the first line in page.tsx is chosen only by the picker's result and sits before any other child", () => {
    const region = pageSrc.slice(pageSrc.indexOf('<details className="group rounded-lg border border-neutral-800">'));
    const xrefAt = region.indexOf("{xrefInsufficientLayer}");
    const holdAt = region.indexOf("advice.data.held");
    expect(xrefAt).toBeGreaterThan(-1);
    expect(xrefAt).toBeLessThan(holdAt);
    expect(pageSrc).toContain("pickAdviceCardXrefInsufficientLayer(");
  });
});

describe("W-21 RC-1050: wording pins", () => {
  const text = ADVICE_CARD_XREF_INSUFFICIENT_DATA;

  it("item 1: the constant equals the approved wording, punctuation included", () => {
    expect(text).toBe("本次沒有產生結論；本卡以下的命中規則與跳過的規則不是結論，也不是操作建議。");
  });

  it("item 3: positive substrings", () => {
    for (const needle of ["沒有產生結論", "命中規則", "跳過的規則", "不是結論", "也不是操作建議"]) expect(text).toContain(needle);
  });

  it("item 4: negative substrings", () => {
    const NEGATIVE = [
      "上方", "下方", "上列", "下列", "頁尾", "決策卡", "請見", "參見", "詳見",
      "免責", "反面論點", "失效", "數量", "區間", "摘要",
      "完整", "全部", "所有", "僅", "只", "條數", "條", "（", "）",
      "資料", "日線", "不可用", "跳空", "原因", "門檻", "影響", "追溯",
      "恢復", "暫", "稍後", "之後", "自動", "補上", "目前", "尚未", "還沒", "待",
      "加碼", "減碼", "觀望", "續抱", "停損", "獲利", "買", "賣", "進場", "出場", "建設", "防禦", "中立", "方向", "分布", "權重", "較高", "較重", "多數", "改為",
      "上限", "違反", "違規", "通過", "無效", "有效", "不適用", "忽略", "成立", "作廢",
      "參考", "評估", "無論", "可能",
    ];
    for (const needle of NEGATIVE) expect(text, needle).not.toContain(needle);
    expect(text).not.toMatch(/[0-9０-９%％]/);
  });

  it("item 5: neither side contains the other for the neighbouring sentences", () => {
    const others = [
      ADVICE_CARD_XREF_TO_SUMMARY,
      ADVICE_OPPOSING_DIRECTIONS_NOTE,
      MATCHED_RULES_HEADING_UNUSABLE_BARS,
      MATCHED_RULES_EMPTY_UNUSABLE_BARS,
      ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
    ];
    for (const other of others) {
      expect(text.includes(other)).toBe(false);
      expect(other.includes(text)).toBe(false);
    }
  });

  it("item 7: the pinned insufficient-data labels are unchanged", () => {
    expect(HELD_ACTION_LABELS.insufficient_data).toBe("資料不足");
    expect(INSUFFICIENT_DATA_NO_EVALUATION).toBe("本次不提供操作評估");
  });
});
