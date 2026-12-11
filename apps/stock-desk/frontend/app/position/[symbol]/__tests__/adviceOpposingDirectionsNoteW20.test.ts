/**
 * W-20 small PR (RC-995 current defect; wording RC-1000; assertions RC-1005 items 3 to 12; F-T15 and K-22).
 *
 * `AdviceCardView` receives the shared daily-bar verdict only as the boolean `barsUnusable`
 * (`page.tsx`: `barsUnusable`, set in an exhaustive switch on the verdict), so the verdict states map to
 * it as: usable, empty and null -> false, unusable and unknown values -> true (F-T15 cases are at the end of this file).
 * `gap` does not exist yet (F-3); that case is added by the PR that introduces it.
 *
 * Held versus candidate is not a prop of `AdviceCardView`; the six opposing fixtures cover both through the
 * card contents the engine produces for each outcome.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ADVICE_OPPOSING_DIRECTIONS_NOTE } from "../../../lib/adviceWording";
import type { AdviceCard, CardAction, DirectionWeight, MatchedRule } from "../../../lib/types";
import { AdviceCardView, hasOpposingDirections } from "../AdviceCardView";
import { makeCard } from "./unusableBarsFixtures";

const NOTE_LITERAL = "本次同時命中方向相反的規則，無論上方操作摘要呈現的是什麼，這兩個方向的規則都已命中。";
const OLD_SENTENCE = "本次同時命中方向相反的規則，上方操作摘要的結論只代表權重較高的一方。";
const OLD_SENTENCE_CLAIM = "上方操作摘要的結論只代表權重較高的一方";
const HAS_CONFLICT_SENTENCE = "本次命中規則涵蓋一種以上動作，方向分布如上列所示。";
const NOTE_CLASS = "mt-2 text-xs text-amber-300";
const D1_DOWNGRADE_NOTICE = "另有 1 條防禦型規則同時命中（均線空頭排列），加碼建議改為觀望。";

const DEF = (weight: number): DirectionWeight => ({ direction: "defensive", weight, actions: ["reduce", "stop_loss", "take_profit"] });
const CON = (weight: number): DirectionWeight => ({ direction: "constructive", weight, actions: ["add"] });
const NEU = (weight: number): DirectionWeight => ({ direction: "neutral", weight, actions: ["hold"] });

function rule(id: string, action: string, weight: number): MatchedRule {
  return {
    id,
    name: `fixture ${id}`,
    action,
    weight,
    weight_meaning: "fixture weight meaning",
    explanation: `fixture ${id} explanation`,
    invalidation: null,
  };
}

interface Fixture {
  name: string;
  opposing: boolean;
  card: AdviceCard;
}

function build(
  name: string,
  opposing: boolean,
  action: CardAction,
  aggregated: CardAction,
  directions: DirectionWeight[],
  rules: MatchedRule[],
  extra: Partial<AdviceCard> = {},
): Fixture {
  const card = makeCard({ action, aggregated, rules, directions });
  return { name, opposing, card: { ...card, has_conflict: true, ...extra } };
}

const FIXTURES: Fixture[] = [
  build("held, defensive strictly heaviest (reduce)", true, "reduce", "reduce", [DEF(0.6), CON(0.4)], [rule("d1", "reduce", 0.6), rule("c1", "add", 0.4)]),
  build(
    "held, constructive heavier but turned into hold, with the D-1 downgrade notice",
    true,
    "hold",
    "add",
    [CON(0.6), DEF(0.4)],
    [rule("c1", "add", 0.6), rule("d1", "reduce", 0.4)],
    { downgrade_notices: [D1_DOWNGRADE_NOTICE] },
  ),
  build(
    "held, constructive heavier but completeness too low, insufficient_data",
    true,
    "insufficient_data",
    "insufficient_data",
    [CON(0.6), DEF(0.4)],
    [rule("c1", "add", 0.6), rule("d1", "reduce", 0.4)],
  ),
  build("held, neutral heaviest (hold)", true, "hold", "hold", [NEU(0.6), DEF(0.2), CON(0.2)], [rule("n1", "hold", 0.6), rule("d1", "reduce", 0.2), rule("c1", "add", 0.2)]),
  build("held, defensive and constructive tied (awarded to defensive)", true, "reduce", "reduce", [DEF(0.5), CON(0.5)], [rule("d1", "reduce", 0.5), rule("c1", "add", 0.5)]),
  build("candidate, constructive heavier but turned into hold", true, "hold", "add", [CON(0.6), DEF(0.4)], [rule("c1", "add", 0.6), rule("d1", "reduce", 0.4)]),
  build("defensive plus neutral only (not opposing)", false, "reduce", "reduce", [DEF(0.6), NEU(0.4)], [rule("d1", "reduce", 0.6), rule("n1", "hold", 0.4)]),
  build("constructive plus neutral only (not opposing)", false, "add", "add", [CON(0.6), NEU(0.4)], [rule("c1", "add", 0.6), rule("n1", "hold", 0.4)]),
];
const OPPOSING = FIXTURES.filter((f) => f.opposing);
const NOT_OPPOSING = FIXTURES.filter((f) => !f.opposing);

function opposingAt(index: number): Fixture {
  const f = OPPOSING[index];
  if (f === undefined) throw new Error(`missing opposing fixture ${index}`);
  return f;
}

/** Verdict states that exist today, as the boolean `AdviceCardView` receives (page.tsx derivation is pinned below). */
const STATES: ReadonlyArray<readonly [string, boolean]> = [
  ["usable", false],
  ["null", false],
  ["unusable", true],
];

function render(card: AdviceCard, barsUnusable: boolean, held?: boolean): string {
  return renderToStaticMarkup(
    createElement(AdviceCardView, { advice: card, lastBarDate: "2026-04-12", barsPresentation: barsUnusable ? "unusable" : null, ...(held === undefined ? {} : { held }) }),
  );
}

function count(html: string, needle: string): number {
  return html.split(needle).length - 1;
}

const NOTE_ELEMENT = `<p class="${NOTE_CLASS}">${NOTE_LITERAL}</p>`;

function readSource(rel: string): string {
  return readFileSync(fileURLToPath(new URL(rel, import.meta.url)), "utf8");
}

describe("W-20 F-T15: opposing fixtures render the note once, in place, in every verdict state", () => {
  it("every opposing fixture really satisfies hasOpposingDirections; the two negative fixtures do not", () => {
    expect(OPPOSING).toHaveLength(6);
    for (const f of OPPOSING) expect(hasOpposingDirections(f.card), f.name).toBe(true);
    for (const f of NOT_OPPOSING) expect(hasOpposingDirections(f.card), f.name).toBe(false);
  });

  for (const f of OPPOSING) {
    for (const [state, barsUnusable] of STATES) {
      it(`${f.name} / ${state}: W-20 exactly once, no old sentence, in the direction section after the list, with the existing class`, () => {
        const html = render(f.card, barsUnusable);
        expect(count(html, NOTE_LITERAL)).toBe(1);
        expect(count(html, NOTE_ELEMENT)).toBe(1);
        expect(html).not.toContain(OLD_SENTENCE);
        expect(html).not.toContain(OLD_SENTENCE_CLAIM);
        expect(html).not.toContain("權重較高");

        const sectionStart = html.indexOf(">命中規則方向</h3>");
        const listEnd = html.indexOf("</ul>", html.indexOf("<ul", sectionStart));
        const noteAt = html.indexOf(NOTE_LITERAL);
        const nextSection = html.indexOf(">風險上限檢查</h3>");
        expect(sectionStart).toBeGreaterThan(-1);
        expect(listEnd).toBeGreaterThan(sectionStart);
        expect(noteAt).toBeGreaterThan(listEnd);
        expect(noteAt).toBeLessThan(nextSection);

        // The element carrying W-20 has exactly the existing class (RC-1005 item 4).
        const tagStart = html.lastIndexOf("<p", noteAt);
        expect(html.slice(tagStart, html.indexOf(">", tagStart) + 1)).toBe(`<p class="${NOTE_CLASS}">`);
      });
    }

    it(`${f.name}: the rendered W-20 text is identical across all verdict states`, () => {
      const texts = STATES.map(([, barsUnusable]) => {
        const html = render(f.card, barsUnusable);
        const at = html.indexOf(NOTE_LITERAL);
        const tagStart = html.lastIndexOf("<p", at);
        return html.slice(tagStart, html.indexOf("</p>", at) + 4);
      });
      expect(new Set(texts).size).toBe(1);
      expect(texts[0]).toBe(NOTE_ELEMENT);
    });

    it(`${f.name}: the has_conflict sentence is unchanged and directly precedes W-20 (RC-1005 item 10)`, () => {
      for (const [, barsUnusable] of STATES) {
        // RC-1364: the has_conflict sentence is held-only now, so this check renders the held card.
        const html = render(f.card, barsUnusable, true);
        expect(count(html, HAS_CONFLICT_SENTENCE)).toBe(1);
        expect(html).toContain(`<p class="${NOTE_CLASS}">${HAS_CONFLICT_SENTENCE}</p>${NOTE_ELEMENT}`);
        expect(html.indexOf(HAS_CONFLICT_SENTENCE)).toBeLessThan(html.indexOf(NOTE_LITERAL));
      }
    });
  }

  it("selection does not look at the verdict: barsUnusable true and false give the same W-20 node (RC-1005 item 12)", () => {
    for (const f of OPPOSING) {
      const a = render(f.card, true);
      const b = render(f.card, false);
      expect(a, f.name).toContain(NOTE_ELEMENT);
      expect(b, f.name).toContain(NOTE_ELEMENT);
      const slice = (html: string) => html.slice(html.lastIndexOf("<p", html.indexOf(NOTE_LITERAL)), html.indexOf("</p>", html.indexOf(NOTE_LITERAL)) + 4);
      expect(slice(a), f.name).toBe(slice(b));
    }
  });

  it("W-20 does not depend on direction_weights beyond hasOpposingDirections: same text for different weights and orders", () => {
    const base = opposingAt(0).card;
    const variants: DirectionWeight[][] = [
      [DEF(0.9), CON(0.1)],
      [CON(0.9), DEF(0.1)],
      [CON(0.5), DEF(0.5)],
      [NEU(0.8), CON(0.1), DEF(0.1)],
    ];
    for (const directions of variants) {
      const html = render({ ...base, direction_weights: directions }, false);
      expect(html).toContain(NOTE_ELEMENT);
    }
  });

  it("the D-1 downgrade notice and W-20 appear together, both verbatim (fixture 2)", () => {
    const f = opposingAt(1);
    for (const [, barsUnusable] of STATES) {
      const html = render(f.card, barsUnusable);
      expect(html).toContain(`<li>${D1_DOWNGRADE_NOTICE}</li>`);
      expect(html).toContain(NOTE_ELEMENT);
    }
  });
});

describe("W-20 F-T15: non-opposing fixtures show neither the old sentence nor W-20", () => {
  for (const f of NOT_OPPOSING) {
    for (const [state, barsUnusable] of STATES) {
      it(`${f.name} / ${state}`, () => {
        const html = render(f.card, barsUnusable);
        expect(html).not.toContain(NOTE_LITERAL);
        expect(html).not.toContain(OLD_SENTENCE);
        expect(html).not.toContain(OLD_SENTENCE_CLAIM);
      });
    }
  }
});

describe("W-20 anti-drift (RC-1005 items 7 to 9)", () => {
  const cardSource = readSource("../AdviceCardView.tsx");

  it("item 7: the old sentence is gone from every render and from the source", () => {
    for (const f of FIXTURES) {
      for (const [, barsUnusable] of STATES) {
        expect(render(f.card, barsUnusable), f.name).not.toContain(OLD_SENTENCE_CLAIM);
      }
    }
    expect(cardSource).not.toContain(OLD_SENTENCE);
    expect(cardSource).not.toContain(OLD_SENTENCE_CLAIM);
  });

  it("RC-1004 / merge condition 12: the rewritten comment keeps no claim about where the action comes from", () => {
    expect(cardSource).not.toMatch(/highest[- ]weight/i);
    expect(cardSource).not.toContain("derived from");
  });

  it("item 8: single source, the component references the constant and holds no copy of the literal", () => {
    expect(cardSource).toContain("ADVICE_OPPOSING_DIRECTIONS_NOTE");
    expect(cardSource).toContain("{ADVICE_OPPOSING_DIRECTIONS_NOTE}");
    expect(cardSource).not.toContain(NOTE_LITERAL);
    expect(cardSource).not.toContain("無論上方操作摘要");
    expect(ADVICE_OPPOSING_DIRECTIONS_NOTE).toBe(NOTE_LITERAL);
  });

  it("RC-1004: the display condition is hasOpposingDirections alone, with no extra branch around the note", () => {
    const at = cardSource.indexOf("{ADVICE_OPPOSING_DIRECTIONS_NOTE}");
    const gate = cardSource.lastIndexOf("{hasOpposingDirections(advice) &&", at);
    expect(gate).toBeGreaterThan(-1);
    const between = cardSource.slice(gate, at);
    expect(between).not.toMatch(/barsUnusable|action|aggregated_action|direction_weights|<details|\?/);
  });

  it("item 9: the note carries none of the negative substrings", () => {
    const NEGATIVE = ["權重", "較高", "較重", "多數", "較強", "權衡", "代表", "結論", "只", "僅", "加碼", "觀望", "減碼", "改為"];
    for (const term of NEGATIVE) {
      expect(ADVICE_OPPOSING_DIRECTIONS_NOTE, term).not.toContain(term);
    }
  });

  it("the verdict reaches AdviceCardView only as page.tsx's presentation variant (so usable, empty and null are all null)", () => {
    const page = readSource("../page.tsx");
    // ADR-0045 F-2 / F-3 / K-12 (source-shape assertion, H-8): the variant is set inside an exhaustive switch now.
    expect(page).toContain("let barsPresentation: BarsPresentation = null;");
    expect(page).not.toContain('dailyBarsUsability?.status === "unusable"');
    expect(page).toContain("barsPresentation={barsPresentation}");
  });
});
