/**
 * ADR-0045 supplement four (RC-1078), F-T18 and K-26: while the daily-bar verdict is unusable, the decision card's
 * main view 2-O also counts cap 4 (`VOLATILITY_CAP_ID`) in every status but `violated`, because the limits list
 * shows it as 「無法評估」 then. Test kind: 行為新增 (風控 RC-1078).
 *
 * `no_action` (the insufficient-data card, supplement three K-25) is covered by the third fixture: its 2-O follows
 * the same rule as a held card (K-26). Not covered here by design: the verdict states `gap` (F-3) and unknown
 * value (F-2); the verdict type only has `usable` and `unusable` today, so `empty` is an empty bar array and null
 * is a missing verdict.
 */
import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AdviceResponse, LimitCheck, LimitStatus } from "../../../lib/types";
import { DecisionCardBody } from "../DecisionCard";
import { LimitsCheckList } from "../LimitsCheckList";
import { VOLATILITY_CAP_ID, buildLimitNotices } from "../../../lib/limitNotices";
import { buildNotEvaluableLimitsNotice } from "../../../lib/riskRemediationWording";
import { limitStatusLabel } from "../../../lib/format";
import {
  badBars,
  candidateAdd,
  makeCard,
  makeResponse,
  goodBars,
  heldDowngradedHold,
  heldHold,
  makeLimits,
} from "./unusableBarsFixtures";

/** A value outside the `LimitStatus` union, injected by assertion to model a runtime-unknown status. */
const UNKNOWN_STATUS = "mystery_status" as unknown as LimitStatus;

type CapPatch = Partial<Record<string, LimitStatus>>;

function withLimits(response: AdviceResponse, patch: CapPatch, dropCap4 = false): AdviceResponse {
  const card = response.advice;
  if (card === null) throw new Error("fixture must carry a card");
  const limits: LimitCheck[] = makeLimits()
    .filter((l) => !(dropCap4 && l.id === VOLATILITY_CAP_ID))
    .map((l) => {
      const status = patch[l.id];
      return status === undefined ? l : { ...l, status };
    });
  return { ...response, advice: { ...card, limits_check: limits } };
}

function cardOf(response: AdviceResponse): NonNullable<AdviceResponse["advice"]> {
  if (response.advice === null) throw new Error("fixture must carry a card");
  return response.advice;
}

type Verdict = "usable" | "unusable" | "empty" | "null";

function decisionCard(response: AdviceResponse, verdict: Verdict): string {
  const bars = verdict === "unusable" ? badBars() : verdict === "empty" ? [] : goodBars();
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      response,
      bars,
      anchorSource: response.held ? "cost" : "close-not-held",
      avgCost: 900,
      market: "TW",
      barsUsability: verdict === "null" ? null : { status: verdict === "unusable" ? "unusable" : "usable" },
    }),
  );
}

function listHtml(response: AdviceResponse, barsUnusable: boolean): string {
  return renderToStaticMarkup(
    createElement(LimitsCheckList, { limits: cardOf(response).limits_check, barsUnusable }),
  );
}

/** Number of non-Kelly rows the list marks with the not-evaluable status chip. */
function listNotEvaluableRows(response: AdviceResponse): string[] {
  const html = listHtml(response, true);
  const label = limitStatusLabel("not_evaluable");
  return html
    .split("<li")
    .slice(1)
    .filter((row) => row.includes(label) && !row.includes("分數 Kelly"))
    .map((row) => row);
}

/** True when `needle` first occurs outside every `<details>` element. */
function outsideAnyDetails(html: string, needle: string): boolean {
  const at = html.indexOf(needle);
  if (at < 0) return false;
  let depth = 0;
  const tokens = /<details[\s>]|<\/details>/g;
  for (let m = tokens.exec(html); m !== null && m.index < at; m = tokens.exec(html)) {
    depth += m[0] === "</details>" ? -1 : 1;
  }
  return depth === 0;
}

const NOTICE_MARK = "無法評估，不代表已通過";
/** The insufficient-data card (decision card kind `no_action`): no rules, no direction weights. */
function insufficientData(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "insufficient_data",
      aggregated: "insufficient_data",
      rules: [],
      directions: [],
      evaluation: { total_rules: 3, evaluated_rules: 0, matched_rules: 0, data_completeness: 0, skipped_rules: [] },
    }),
    true,
  );
}

type Kind = "held" | "candidate" | "no_action";
const FIXTURES: ReadonlyArray<{ name: string; kind: Kind; response: () => AdviceResponse }> = [
  { name: "held hold", kind: "held", response: heldHold },
  { name: "held replaced (downgraded hold)", kind: "held", response: heldDowngradedHold },
  { name: "candidate add", kind: "candidate", response: candidateAdd },
  { name: "no_action (insufficient data)", kind: "no_action", response: insufficientData },
];

describe("F-T18 assertion 1: unusable, cap 4 passed, nothing else abnormal", () => {
  for (const f of FIXTURES) {
    it(`${f.name}: 2-O counts one and sits outside any <details>`, () => {
      const response = withLimits(f.response(), {});
      const kind = f.kind;
      const n = buildLimitNotices(cardOf(response), kind, true);
      expect(n.notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(1, false));
      expect(n.hasAny).toBe(true);
      const html = decisionCard(response, "unusable");
      expect(outsideAnyDetails(html, buildNotEvaluableLimitsNotice(1, false))).toBe(true);
    });
  }

  it("an unknown status value (outside the type union) counts exactly like passed, and the list marks it", () => {
    for (const f of FIXTURES) {
      const passed = withLimits(f.response(), {});
      const unknown = withLimits(f.response(), { [VOLATILITY_CAP_ID]: UNKNOWN_STATUS });
      const kind = f.kind;
      expect(buildLimitNotices(cardOf(unknown), kind, true)).toEqual(buildLimitNotices(cardOf(passed), kind, true));
      expect(buildLimitNotices(cardOf(unknown), kind, true).notEvaluableNotice).toBe(
        buildNotEvaluableLimitsNotice(1, false),
      );
      expect(listNotEvaluableRows(unknown).length).toBe(1);
      expect(outsideAnyDetails(decisionCard(unknown, "unusable"), buildNotEvaluableLimitsNotice(1, false))).toBe(true);
    }
  });
});

describe("F-T18 assertion 2: other abnormal limits with cap 4 passed", () => {
  it("another not_evaluable: the count is 2; another violated: the 「另有」 wording of the same builder", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      const two = withLimits(f.response(), { sector_weight: "not_evaluable" });
      expect(buildLimitNotices(cardOf(two), kind, true).notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(2, false));
      const viol = withLimits(f.response(), { single_position_weight: "violated" });
      expect(buildLimitNotices(cardOf(viol), kind, true).notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(1, true));
      expect(decisionCard(viol, "unusable")).toContain(buildNotEvaluableLimitsNotice(1, true));
    }
  });
});

describe("F-T18 assertion 3: cap 4 not_evaluable is counted once", () => {
  it("count is 1, not 2", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      const response = withLimits(f.response(), { [VOLATILITY_CAP_ID]: "not_evaluable" });
      expect(buildLimitNotices(cardOf(response), kind, true).notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(1, false));
      expect(listNotEvaluableRows(response).length).toBe(1);
    }
  });
});

describe("F-T18 assertion 4: cap 4 violated is not counted by 2-O", () => {
  it("2-O is null, the figures stay hidden (RC-960), the violation goes through 2-V", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      const response = withLimits(f.response(), { [VOLATILITY_CAP_ID]: "violated" });
      const n = buildLimitNotices(cardOf(response), kind, true);
      expect(n.notEvaluableNotice).toBeNull();
      expect(n.violationLines.length).toBe(1);
      expect(n.violationLines[0]).toContain("第 4 條");
      expect(n.violationLines[0]).not.toContain("%");
      expect(decisionCard(response, "unusable")).not.toContain(NOTICE_MARK);
    }
  });
});

describe("F-T18 assertion 5: only cap 5 not_evaluable", () => {
  it("2-O stays null (D-4), also while unusable", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      const response = withLimits(f.response(), { kelly_fraction: "not_evaluable" });
      // cap 4 is passed here, so while unusable it is the one counted; cap 5 alone never is
      expect(buildLimitNotices(cardOf(response), kind, false).notEvaluableNotice).toBeNull();
      expect(buildLimitNotices(cardOf(response), kind, true).notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(1, false));
      const cap4Violated = withLimits(f.response(), { kelly_fraction: "not_evaluable", [VOLATILITY_CAP_ID]: "violated" });
      expect(buildLimitNotices(cardOf(cap4Violated), kind, true).notEvaluableNotice).toBeNull();
    }
  });
});

describe("F-T18 assertion 6 and E-8: usable, empty, null keep today's output", () => {
  const STATUSES: LimitStatus[] = ["passed", "violated", "not_evaluable", UNKNOWN_STATUS];
  it("a false third argument equals the default call, and 2-O follows the pre-change rule only", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      for (const cap4 of STATUSES) {
        for (const other of [{}, { sector_weight: "not_evaluable" as const }, { kelly_fraction: "not_evaluable" as const }]) {
          const card = cardOf(withLimits(f.response(), { [VOLATILITY_CAP_ID]: cap4, ...other }));
          const off = buildLimitNotices(card, kind, false);
          expect(off).toEqual(buildLimitNotices(card, kind));
          const legacyCount = card.limits_check.filter(
            (l) => l.id !== "kelly_fraction" && l.status === "not_evaluable",
          ).length;
          expect(off.notEvaluableNotice).toBe(
            legacyCount === 0
              ? null
              : buildNotEvaluableLimitsNotice(legacyCount, card.limits_check.some((l) => l.status === "violated")),
          );
        }
      }
    }
  });

  it("the rendered decision card shows no 2-O for cap 4 when the verdict is usable, empty or null", () => {
    for (const f of FIXTURES) {
      for (const verdict of ["usable", "empty", "null"] as const) {
        for (const cap4 of ["passed", UNKNOWN_STATUS] as const) {
          const response = withLimits(f.response(), { [VOLATILITY_CAP_ID]: cap4 });
          expect(decisionCard(response, verdict)).not.toContain(NOTICE_MARK);
        }
      }
    }
  });
});

describe("K-25 / K-26: the insufficient-data card counts 2-O exactly like a held card", () => {
  it("same limits_check, same verdict flag: the same notEvaluableNotice and hasAny as held", () => {
    for (const cap4 of ["passed", "violated", "not_evaluable", UNKNOWN_STATUS] as const) {
      for (const other of [{}, { sector_weight: "not_evaluable" as const }, { single_position_weight: "violated" as const }]) {
        for (const flag of [true, false]) {
          const patch = { [VOLATILITY_CAP_ID]: cap4, ...other };
          const none = buildLimitNotices(cardOf(withLimits(insufficientData(), patch)), "no_action", flag);
          const held = buildLimitNotices(cardOf(withLimits(heldHold(), patch)), "held", flag);
          expect(none.notEvaluableNotice).toBe(held.notEvaluableNotice);
          // hasAny equality holds only because blocked_notices is empty in these fixtures (makeCard default; withLimits
          // never sets it): the blocked-add sentence and 2-R (actionNotice) are held-only, and 2-R needs a violation,
          // which already makes hasAny true through violationLines on both sides.
          expect(none.hasAny).toBe(held.hasAny);
        }
      }
    }
  });
});

describe("F-T18 assertion 7: held_replaced and the candidate branch keep 2-O", () => {
  it("2-O is rendered while the headline is replaced (RC-950)", () => {
    for (const f of [FIXTURES[1]!, FIXTURES[2]!]) {
      const response = withLimits(f.response(), {});
      expect(decisionCard(response, "unusable")).toContain(buildNotEvaluableLimitsNotice(1, false));
    }
  });
});

describe("F-T18 assertion 8: inclusion, every counted limit is marked not evaluable in the list", () => {
  const CASES: ReadonlyArray<[string, CapPatch]> = [
    ["cap 4 passed", {}],
    ["cap 4 unknown", { [VOLATILITY_CAP_ID]: UNKNOWN_STATUS }],
    ["cap 4 not_evaluable", { [VOLATILITY_CAP_ID]: "not_evaluable" }],
    ["cap 4 violated", { [VOLATILITY_CAP_ID]: "violated" }],
    ["cap 4 passed, others abnormal", { sector_weight: "not_evaluable", single_position_weight: "violated", kelly_fraction: "not_evaluable" }],
    ["cap 4 not_evaluable, others abnormal", { [VOLATILITY_CAP_ID]: "not_evaluable", sector_weight: "not_evaluable", gross_exposure: "violated" }],
  ];
  for (const f of FIXTURES) {
    for (const [name, patch] of CASES) {
      it(`${f.name}, ${name}: the count equals the non-Kelly not-evaluable rows of the list`, () => {
        const response = withLimits(f.response(), patch);
        const kind = f.kind;
        const n = buildLimitNotices(cardOf(response), kind, true);
        const rows = listNotEvaluableRows(response);
        const hasViolation = cardOf(response).limits_check.some((l) => l.status === "violated");
        expect(n.notEvaluableNotice).toBe(rows.length === 0 ? null : buildNotEvaluableLimitsNotice(rows.length, hasViolation));
      });
    }
  }
});

describe("F-T18 assertion 9: a limits_check without cap 4", () => {
  it("2-O follows the current rule while unusable too", () => {
    for (const f of FIXTURES) {
      const kind = f.kind;
      const clean = withLimits(f.response(), {}, true);
      expect(buildLimitNotices(cardOf(clean), kind, true).notEvaluableNotice).toBeNull();
      const one = withLimits(f.response(), { sector_weight: "not_evaluable" }, true);
      expect(buildLimitNotices(cardOf(one), kind, true).notEvaluableNotice).toBe(buildNotEvaluableLimitsNotice(1, false));
      expect(buildLimitNotices(cardOf(one), kind, true)).toEqual(buildLimitNotices(cardOf(one), kind, false));
    }
  });
});

describe("F-T18 assertion 10 and E-3: source scan of limitNotices.ts", () => {
  const source = readFileSync(new URL("../../../lib/limitNotices.ts", import.meta.url), "utf8");
  it('"per_trade_loss" appears only in the VOLATILITY_CAP_ID definition (comments aside)', () => {
    const code = source
      .split("\n")
      .filter((line) => !/^\s*(\/\/|\*|\/\*)/.test(line))
      .join("\n");
    expect(code.match(/per_trade_loss/g)?.length ?? 0).toBe(1);
    expect(code).toContain('export const VOLATILITY_CAP_ID = "per_trade_loss";');
    expect(code).not.toMatch(/limits_check\s*\[/);
    expect(code).not.toMatch(/\.index\s*===/);
  });

  it("carries the traceability mark verbatim at the three rewritten places", () => {
    const mark = "風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10";
    expect(source.split(mark).length - 1).toBeGreaterThanOrEqual(3);
  });
});
