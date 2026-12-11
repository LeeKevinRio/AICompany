/**
 * RC-1364 / RC-1365 (RC-1293): the candidate (held !== true) advice card does not render the has_conflict
 * sentence. The held card is unchanged. The opposing-direction note (W-20) does not depend on has_conflict
 * and is not touched. Elements are located by text, never counted.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ADVICE_OPPOSING_DIRECTIONS_NOTE } from "../../../lib/adviceWording";
import type { AdviceCard, DirectionWeight, MatchedRule } from "../../../lib/types";
import { AdviceCardView } from "../AdviceCardView";
import { makeCard } from "./unusableBarsFixtures";

const SENTENCE = "本次命中規則涵蓋一種以上動作，方向分布如上列所示。";
const YELLOW = "mt-2 text-xs text-amber-300";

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

function card(directions: DirectionWeight[], rules: MatchedRule[]): AdviceCard {
  return { ...makeCard({ action: "reduce", aggregated: "reduce", rules, directions }), has_conflict: true };
}

const DEFENSIVE_ONLY: Array<[string, AdviceCard]> = [
  [
    "reduce + stop_loss",
    card([{ direction: "defensive", weight: 0.9, actions: ["reduce", "stop_loss"] }], [rule("d1", "reduce", 0.5), rule("d2", "stop_loss", 0.4)]),
  ],
  [
    "reduce + take_profit",
    card([{ direction: "defensive", weight: 0.9, actions: ["reduce", "take_profit"] }], [rule("d1", "reduce", 0.5), rule("d3", "take_profit", 0.4)]),
  ],
];

const MULTI = card(
  [
    { direction: "constructive", weight: 0.6, actions: ["add"] },
    { direction: "defensive", weight: 0.4, actions: ["reduce"] },
  ],
  [rule("c1", "add", 0.6), rule("d1", "reduce", 0.4)],
);

function render(advice: AdviceCard, held: boolean | null | undefined): string {
  return renderToStaticMarkup(
    createElement(AdviceCardView, { advice, lastBarDate: "2026-04-12", ...(held === undefined ? {} : { held }), barsPresentation: null }),
  );
}

function pTexts(html: string): string[] {
  return [...html.matchAll(/<p class="([^"]*)">([\s\S]*?)<\/p>/g)]
    .filter((m) => m[1] === YELLOW)
    .map((m) => (m[2] ?? "").replace(/<[^>]+>/g, ""));
}

function rows(html: string): string[] {
  const m = html.match(/<ul class="space-y-1 text-sm text-neutral-300">([\s\S]*?)<\/ul>/);
  if (m === null) throw new Error("direction rows list not found");
  return [...(m[1] ?? "").matchAll(/<li>([\s\S]*?)<\/li>/g)].map((x) => (x[1] ?? "").replace(/<[^>]+>/g, ""));
}

describe("RC-1364 candidate card hides the has_conflict sentence", () => {
  for (const held of [false, null, undefined] as const) {
    for (const [name, advice] of DEFENSIVE_ONLY) {
      it(`held=${String(held)}, defensive-only (${name}): sentence absent, direction row and bar present, no opposing note`, () => {
        const html = render(advice, held);
        expect(pTexts(html)).toEqual([]);
        expect(rows(html)).toHaveLength(1);
        expect(html).toContain("命中規則方向");
        expect(html).toContain('role="img"');
      });
    }

    it(`held=${String(held)}, multi-direction: sentence absent, opposing note still shown`, () => {
      const html = render(MULTI, held);
      expect(pTexts(html)).toEqual([ADVICE_OPPOSING_DIRECTIONS_NOTE]);
      expect(rows(html)).toHaveLength(2);
    });
  }
});

describe("RC-1364 held card unchanged", () => {
  for (const [name, advice] of DEFENSIVE_ONLY) {
    it(`held=true, defensive-only (${name}): sentence shown verbatim`, () => {
      expect(pTexts(render(advice, true))).toEqual([SENTENCE]);
    });
  }

  it("held=true, multi-direction: sentence then opposing note, wording unchanged", () => {
    expect(pTexts(render(MULTI, true))).toEqual([SENTENCE, ADVICE_OPPOSING_DIRECTIONS_NOTE]);
  });

  it("held=true with has_conflict false: no sentence", () => {
    expect(pTexts(render({ ...MULTI, has_conflict: false }, true))).toEqual([ADVICE_OPPOSING_DIRECTIONS_NOTE]);
  });
});
