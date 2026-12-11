/**
 * ADR-0045 F-3 (F-T5 (g), F-T9 supplement): with the verdict "gap" every condition that reads a backend payload is
 * unavailable whatever `held` and `matched_rules` say, and `observed` / `reference` are null. The levels are null for
 * a gap batch (K-27), so range, trend and pullback are unavailable as well: all six conditions.
 */
import { describe, expect, it } from "vitest";
import { evaluateDailyBarsUsability } from "../dailyBarsUsability";
import { evaluateEntryObservation } from "../entryObservation";
import { computeKeyLevels } from "../keyLevels";
import type { AdviceCard, SignalsPayload } from "../types";
import { gapBars } from "../../position/[symbol]/__tests__/gapFixtures";

const signals = {
  technical: {
    rsi: { status: "ok", last: { rsi: 50 }, name: "", params: {}, dates: [], series: {}, inputs_used: {}, as_of: null, source: null },
    volume_zscore: { status: "ok", last: { zscore: 0.5 }, name: "", params: {}, dates: [], series: {}, inputs_used: {}, as_of: null, source: null },
  },
} as unknown as SignalsPayload;

const cardWith = (actions: string[]): AdviceCard =>
  ({
    matched_rules: actions.map((a, i) => ({ id: `r${i}`, action: a })),
    direction_weights: [
      { direction: "constructive", weight: 0.5, actions: ["add"] },
      { direction: "defensive", weight: 0.5, actions: ["reduce", "stop_loss", "take_profit"] },
    ],
    action_weights: [],
  }) as unknown as AdviceCard;

describe("gap shuts the entry gate: all six conditions are unavailable, nothing is observed", () => {
  const bars = gapBars(100, [90]);
  const verdict = evaluateDailyBarsUsability(bars, "TW");
  const levels = computeKeyLevels(bars, verdict);

  it("the verdict is gap and the key levels are null", () => {
    expect(verdict.status).toBe("gap");
    expect(levels).toBeNull();
  });

  for (const held of [true, false, null]) {
    for (const actions of [[], ["add"], ["reduce"], ["add", "reduce"]]) {
      it(`held=${String(held)}, matched actions [${actions.join(",")}]`, () => {
        const result = evaluateEntryObservation(levels, signals, cardWith(actions), held, verdict);
        expect(result.conditions).toHaveLength(6);
        for (const c of result.conditions) {
          expect(c.status, c.id).toBe("unavailable");
          expect(c.observed, c.id).toBeNull();
          expect(c.reference, c.id).toBeNull();
        }
        expect(result.allUnavailable).toBe(true);
        expect(result.metCount).toBe(0);
        expect(result.unmetCount).toBe(0);
      });
    }
  }

  it("the same inputs with a usable verdict do judge the backend-fed conditions (the gate, not the data, shut them)", () => {
    const calm = gapBars(100, []);
    const usable = evaluateDailyBarsUsability(calm, "TW");
    const result = evaluateEntryObservation(computeKeyLevels(calm, usable), signals, cardWith([]), true, usable);
    expect(result.conditions.find((c) => c.id === "momentum")?.status).toBe("met");
    expect(result.conditions.find((c) => c.id === "volume")?.status).toBe("met");
    expect(result.conditions.find((c) => c.id === "rules")?.status).toBe("met");
  });
});
