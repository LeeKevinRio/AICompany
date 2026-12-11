/**
 * L-8 small PR (RC-1085 ~ RC-1087): the candidate (not held) advice card must not render the held-mode
 * action labels in the 命中規則方向 rows. Held cards are byte-identical to before.
 *
 * Fixture rule names, explanations and weight meanings contain no `HELD_ACTION_LABELS` value, so any label
 * found in the card can only come from the card's own rendering.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { HELD_ACTION_LABELS } from "../../../lib/adviceWording";
import type { AdviceCard, AdviceResponse, DirectionWeight, MatchedRule } from "../../../lib/types";
import { AdviceCardView } from "../AdviceCardView";
import { goodBars, makeCard, makeResponse, renderPageHtml } from "./unusableBarsFixtures";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

const PAREN = "（命中動作：";
const CONFLICT_SENTENCE = "本次命中規則涵蓋一種以上動作，方向分布如上列所示。";
const FORBIDDEN_LABELS = Object.entries(HELD_ACTION_LABELS)
  .filter(([action]) => action !== "insufficient_data")
  .map(([, label]) => label);

// Together these cover add / hold / reduce / stop_loss / take_profit.
const DIRECTIONS: DirectionWeight[] = [
  { direction: "constructive", weight: 0.6, actions: ["add"] },
  { direction: "defensive", weight: 0.3, actions: ["reduce", "stop_loss", "take_profit"] },
  { direction: "neutral", weight: 0.1, actions: ["hold"] },
];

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

const RULES = [rule("c1", "add", 0.6), rule("d1", "reduce", 0.3), rule("n1", "hold", 0.1)];

function pathBCard(): AdviceCard {
  return {
    ...makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: RULES,
      directions: DIRECTIONS,
      evaluation: { total_rules: 12, evaluated_rules: 6, matched_rules: 3, data_completeness: 0.45, skipped_rules: [] },
    }),
    has_conflict: true,
    blocked_notices: [],
    downgrade_notices: [],
  };
}

function decidedCard(): AdviceCard {
  return { ...makeCard({ action: "add", aggregated: "add", rules: RULES, directions: DIRECTIONS }), has_conflict: true };
}

const CARDS: Array<[string, () => AdviceCard]> = [
  ["decided card", decidedCard],
  ["insufficient-data path B card", pathBCard],
];

function renderCard(card: AdviceCard, held: boolean | null | undefined): string {
  return renderToStaticMarkup(
    createElement(AdviceCardView, {
      advice: card,
      lastBarDate: "2026-04-12",
      cap1MigrationNotice: null,
      settingsFallbackNotice: null,
      ...(held === undefined ? {} : { held }),
      barsPresentation: null,
    }),
  );
}

/** Text of every li / p element that contains `needle`, so a failure names the element, not a count. */
function elementsContaining(html: string, needle: string): string[] {
  const hits: string[] = [];
  for (const m of html.matchAll(/<(li|p)\b[^>]*>([\s\S]*?)<\/\1>/g)) {
    const text = (m[2] ?? "").replace(/<[^>]+>/g, "");
    if (text.includes(needle)) hits.push(text);
  }
  return hits;
}

function directionRows(html: string): string[] {
  const m = html.match(/<ul class="space-y-1 text-sm text-neutral-300">([\s\S]*?)<\/ul>/);
  if (m === null) throw new Error("direction rows list not found");
  return [...(m[1] ?? "").matchAll(/<li>([\s\S]*?)<\/li>/g)].map((x) => (x[1] ?? "").replace(/<[^>]+>/g, ""));
}

describe("L-8 candidate card direction rows", () => {
  it("fixture directions cover all five held-mode actions", () => {
    const actions = new Set(DIRECTIONS.flatMap((d) => d.actions));
    expect([...actions].sort()).toEqual(["add", "hold", "reduce", "stop_loss", "take_profit"]);
  });

  for (const [name, make] of CARDS) {
    for (const [heldName, held] of [
      ["held=false", false],
      ["held=null", null],
      ["held omitted", undefined],
    ] as const) {
      it(`${name}, ${heldName}: no held-mode action label and no "${PAREN}" anywhere in the card`, () => {
        const html = renderCard(make(), held);
        expect(elementsContaining(html, PAREN)).toEqual([]);
        for (const label of FORBIDDEN_LABELS) {
          expect(elementsContaining(html, label)).toEqual([]);
        }
        expect(directionRows(html)).toEqual(["建設性：權重 0.60", "防禦型：權重 0.30", "中性：權重 0.10"]);
      });

      it(`${name}, ${heldName}: block title and bar unchanged; has_conflict sentence not shown (RC-1364)`, () => {
        const html = renderCard(make(), held);
        expect(html).toContain("命中規則方向");
        expect(html).toContain('role="img"');
        expect(elementsContaining(html, CONFLICT_SENTENCE)).toEqual([]);
      });
    }

    it(`${name}, held=true: has_conflict sentence keeps its wording`, () => {
      expect(elementsContaining(renderCard(make(), true), CONFLICT_SENTENCE)).toEqual([CONFLICT_SENTENCE]);
    });

    it(`${name}, held=true: direction rows keep the held-mode wording, byte for byte`, () => {
      const html = renderCard(make(), true);
      expect(directionRows(html)).toEqual([
        `建設性：權重 0.60${PAREN}${HELD_ACTION_LABELS.add}）`,
        `防禦型：權重 0.30${PAREN}${HELD_ACTION_LABELS.reduce}、${HELD_ACTION_LABELS.stop_loss}、${HELD_ACTION_LABELS.take_profit}）`,
        `中性：權重 0.10${PAREN}${HELD_ACTION_LABELS.hold}）`,
      ]);
    });

    it(`${name}: candidate output differs from held output only inside the direction rows`, () => {
      const stripParens = (s: string) =>
        s
          .replace(/（命中動作：[^）]*）/g, "")
          .replace(/<p class="mt-2 text-xs text-amber-300">本次命中規則涵蓋一種以上動作，方向分布如上列所示。<\/p>/, "")
          .replace(/<!-- -->/g, "");
      expect(renderCard(make(), false)).toBe(stripParens(renderCard(make(), true)));
    });
  }
});

describe("L-8 page passes advice.data.held through", () => {
  function page(card: AdviceCard, held: boolean | null): string {
    const response = { ...makeResponse(card, false), held } as unknown as AdviceResponse;
    return renderPageHtml(PositionDetailPage, goodBars(), response);
  }

  for (const [name, make] of CARDS) {
    it(`${name}: page with held=false renders no parenthesis; with held=null likewise (fail-closed)`, () => {
      for (const held of [false, null]) {
        expect(elementsContaining(page(make(), held), PAREN)).toEqual([]);
      }
    });

    it(`${name}: page with held=true keeps the parenthesis on every direction row`, () => {
      const hits = elementsContaining(page(make(), true), PAREN);
      expect(hits).toHaveLength(3);
    });
  }
});
