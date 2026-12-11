/**
 * #61 batch one, plan D (CEO #62, 2026-10-26): the Kelly sunset on screen —
 * cap 5's「計算方式有誤」line after its detail (日落期間字面表, required) and
 * the two paused write controls. The Kelly lead (#3) is pinned in
 * `kellyGuidanceSentencePairing.test.ts`.
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RiskGaugeView } from "../../components/RiskGauge";
import { LimitsCheckList } from "../../position/[symbol]/LimitsCheckList";
import { makeLimits } from "../../position/[symbol]/__tests__/unusableBarsFixtures";
import { KellyManualInputForm } from "../../settings/KellyManualInputForm";
import { limitStatusLabel } from "../format";
import { riskGaugeChipClass } from "../riskGauge";
import { VOLATILITY_CAP_UNUSABLE_BARS_NOTE, VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE } from "../adviceWording";
import { CAP5_SUNSET_UNRELIABLE_NOTE, cap5SunsetDisplayStatus, showsCap5SunsetNote } from "../cap1SunsetWording";
import type { BookLimitCheck, LimitCheck, LimitStatus, PortfolioLimitsResponse } from "../types";

function bookCheck(overrides: Partial<BookLimitCheck>): BookLimitCheck {
  return {
    index: 1,
    limit_id: "single_position_weight",
    name: "單一標的佔比上限",
    status: "violated",
    observed: 0.12,
    threshold: 0.1,
    detail: "detail",
    worst_symbol: "2330",
    evaluated_count: 3,
    violated_count: 2,
    excluded: [],
    ...overrides,
  };
}

function gauge(limits: BookLimitCheck[], notice: string | null): string {
  const data: PortfolioLimitsResponse = {
    limits,
    notes: [],
    sources: [],
    cap1_migration_notice: notice,
    settings_fallback_notice: null,
    as_of: "2026-10-27T00:00:00Z",
  };
  return renderToStaticMarkup(createElement(RiskGaugeView, { data }));
}

const CAP5: BookLimitCheck = bookCheck({
  index: 5,
  limit_id: "kelly_fraction",
  name: "分數 Kelly 部位上限",
  status: "passed",
  observed: 0.05,
  worst_symbol: null,
  violated_count: 0,
  detail: "CAP5_DETAIL",
});

describe("cap 5 sunset line (日落期間字面表)", () => {
  it("is the approved sentence verbatim", () => {
    expect(CAP5_SUNSET_UNRELIABLE_NOTE).toBe("計算方式有誤，算出的數字不可靠。");
  });

  it.each<[LimitStatus, boolean]>([
    ["passed", true],
    ["violated", true],
    ["not_evaluable", false],
  ])("cap 5 %s -> shown: %s", (status, shown) => {
    expect(showsCap5SunsetNote("kelly_fraction", status)).toBe(shown);
    expect(showsCap5SunsetNote("single_position_weight", status)).toBe(false);
  });

  it("follows cap 5's detail in the gauge's details list", () => {
    const html = gauge([bookCheck({}), CAP5], null);
    expect(html.indexOf(CAP5_SUNSET_UNRELIABLE_NOTE)).toBeGreaterThan(html.indexOf("CAP5_DETAIL"));
    const blocked = gauge([bookCheck({}), { ...CAP5, status: "not_evaluable" }], null);
    expect(blocked).not.toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
  });
});

/**
 * The status chip text of the `<li>` row for cap `index`: located by element
 * (the row that names the cap, then its chip span), never by counting text.
 */
function chipTextOfRow(html: string, index: number): string | null {
  const row = html.split("<li").find((part) => part.includes(`第 ${index} 條・`) && part.includes("inline-flex"));
  const chip = row?.match(/<span class="inline-flex[^"]*">([^<]*)<\/span>/);
  return chip?.[1] ?? null;
}

/** The class attribute of the status chip span of cap `index`'s row (located by element). */
function chipClassOfRow(html: string, index: number): string | null {
  const row = html.split("<li").find((part) => part.includes(`第 ${index} 條・`) && part.includes("inline-flex"));
  return row?.match(/<span class="(inline-flex[^"]*)">[^<]*<\/span>/)?.[1] ?? null;
}

function rowOf(html: string, index: number): string {
  const row = html.split("<li").find((part) => part.includes(`第 ${index} 條・`) && part.includes("inline-flex"));
  if (row === undefined) throw new Error(`row ${index} not found`);
  return row;
}

describe("cap 5 sunset badge (RC-1390 / RC-1391)", () => {
  it.each<[LimitStatus, LimitStatus]>([
    ["passed", "not_evaluable"],
    ["violated", "violated"],
    ["not_evaluable", "not_evaluable"],
  ])("cap 5 %s is displayed as %s", (status, shown) => {
    expect(cap5SunsetDisplayStatus("kelly_fraction", status)).toBe(shown);
  });

  it("never changes another cap's status", () => {
    for (const status of ["passed", "violated", "not_evaluable"] as const) {
      expect(cap5SunsetDisplayStatus("single_position_weight", status)).toBe(status);
    }
  });

  it("gauge: cap 5 passed shows 無法評估 (not 通過) and keeps the line; caps 1-4 are untouched", () => {
    const others = [1, 2, 3, 4].map((i) => bookCheck({ index: i, status: "passed", name: `CAP_${i}` }));
    const html = gauge([...others, CAP5], null);
    expect(chipTextOfRow(html, 5)).toBe("無法評估");
    expect(html).toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
    for (const i of [1, 2, 3, 4]) expect(chipTextOfRow(html, i)).toBe("通過");
  });

  it("gauge: cap 5 violated still shows 已違反 and keeps the line", () => {
    const html = gauge([{ ...CAP5, status: "violated" }], null);
    expect(chipTextOfRow(html, 5)).toBe("已違反");
    expect(html).toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
  });

  it("gauge: cap 5 passed draws no progressbar; violated does; caps 1-4 passed do (RC-1400)", () => {
    const others = [1, 2, 3, 4].map((i) => bookCheck({ index: i, status: "passed", observed: 0.05, name: `CAP_${i}` }));
    const passedHtml = gauge([...others, CAP5], null);
    expect(rowOf(passedHtml, 5)).not.toContain('role="progressbar"');
    for (const i of [1, 2, 3, 4]) expect(rowOf(passedHtml, i)).toContain('role="progressbar"');
    expect(rowOf(gauge([{ ...CAP5, status: "violated" }], null), 5)).toContain('role="progressbar"');
  });

  it("gauge: cap 5 passed keeps its observed / threshold figures", () => {
    const html = gauge([CAP5], null);
    expect(html).toContain("5.00%／10.00%");
  });
});

function limit(overrides: Partial<LimitCheck>): LimitCheck {
  return {
    index: 1,
    id: "single_position_weight",
    name: "單一標的佔比上限",
    status: "violated",
    detail: "CAP1_DETAIL",
    observed: 0.12,
    threshold: 0.1,
    ...overrides,
  };
}

describe("LimitsCheckList cap 5 line", () => {
  it("follows cap 5's detail and only while cap 5 is passed or violated", () => {
    const cap5 = limit({ index: 5, id: "kelly_fraction", name: "分數 Kelly 部位上限", status: "violated", detail: "CAP5_DETAIL" });
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits: [limit({}), cap5], barsPresentation: null }));
    expect(html.indexOf(CAP5_SUNSET_UNRELIABLE_NOTE)).toBeGreaterThan(html.indexOf("CAP5_DETAIL"));
    const blocked = renderToStaticMarkup(
      createElement(LimitsCheckList, { limits: [{ ...cap5, status: "not_evaluable" }], barsPresentation: null }),
    );
    expect(blocked).not.toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
  });
});

describe("LimitsCheckList cap 5 badge (RC-1390 / RC-1391)", () => {
  const cap5 = limit({ index: 5, id: "kelly_fraction", name: "分數 Kelly 部位上限", status: "passed", detail: "CAP5_DETAIL" });
  const others = [1, 2, 3, 4].map((i) => limit({ index: i, id: `cap_${i}`, status: "passed", name: `CAP_${i}` }));

  it("passed: badge reads 無法評估, the line, detail and observed/threshold stay; caps 1-4 stay 通過", () => {
    const html = renderToStaticMarkup(createElement(LimitsCheckList, { limits: [...others, cap5], barsPresentation: null }));
    expect(chipTextOfRow(html, 5)).toBe("無法評估");
    expect(html).toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
    expect(html).toContain("CAP5_DETAIL");
    expect(html).toContain("觀察值：12.00%");
    for (const i of [1, 2, 3, 4]) expect(chipTextOfRow(html, i)).toBe("通過");
  });

  it("violated: badge stays 已違反 and the line stays", () => {
    const html = renderToStaticMarkup(
      createElement(LimitsCheckList, { limits: [...others, { ...cap5, status: "violated" }], barsPresentation: null }),
    );
    expect(chipTextOfRow(html, 5)).toBe("已違反");
    expect(html).toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
  });
});

describe("paused Kelly manual submit (plan D)", () => {
  it("shows the backend's paused label and is disabled", () => {
    const html = renderToStaticMarkup(
      createElement(
        QueryClientProvider,
        { client: new QueryClient() },
        createElement(KellyManualInputForm, {
          symbol: "2330",
          market: "TW",
          current: null,
          writesPausedLabel: "PAUSED_STAND_IN",
        }),
      ),
    );
    expect(html).toMatch(/<button type="submit" disabled=""[^>]*>PAUSED_STAND_IN<\/button>/);
  });
});

describe("paused Kelly import trigger (plan D)", () => {
  const source = readFileSync(
    fileURLToPath(new URL("../../settings/KellyImportDialog.tsx", import.meta.url)),
    "utf-8",
  );

  it("labels the trigger with the backend's paused label (also its aria-label) and disables it", () => {
    expect(source).toContain(
      "const triggerLabel = disclosures.writes_paused_label ?? disclosures.import_trigger_label;",
    );
    expect(source).toContain("aria-label={triggerLabel}");
    expect(source).toContain("disabled={writesPaused || mutation.isPending");
  });
});

describe("RC-1424: cap 4 F-1 not-evaluable takes precedence; the cap 5 sunset badge still applies", () => {
  const STATUSES = ["passed", "violated", "not_evaluable"] as const;
  const build = (cap4: LimitStatus, cap5: LimitStatus): LimitCheck[] =>
    makeLimits().map((l) =>
      l.id === "per_trade_loss" ? { ...l, status: cap4 } : l.id === "kelly_fraction" ? { ...l, status: cap5 } : l,
    );
  const render = (limits: LimitCheck[], barsUnusable: boolean) =>
    renderToStaticMarkup(createElement(LimitsCheckList, { limits, barsPresentation: barsUnusable ? "unusable" : null}));

  it("unusable bars, all passed: cap 4 and cap 5 both read 無法評估, each with only its own note; caps 1-3 read 通過", () => {
    const html = render(build("passed", "passed"), true);
    expect(chipTextOfRow(html, 4)).toBe("無法評估");
    expect(rowOf(html, 4)).toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    expect(rowOf(html, 4)).not.toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
    expect(chipTextOfRow(html, 5)).toBe("無法評估");
    expect(rowOf(html, 5)).toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
    expect(rowOf(html, 5)).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
    for (const i of [1, 2, 3]) expect(chipTextOfRow(html, i)).toBe("通過");
  });

  for (const barsUnusable of [true, false]) {
    for (const cap4 of STATUSES) {
      for (const cap5 of STATUSES) {
        it(`bars unusable=${barsUnusable}, cap 4 ${cap4}, cap 5 ${cap5}: chip text, class and notes follow the displayed status`, () => {
          const html = render(build(cap4, cap5), barsUnusable);
          // F-1 first, but RC-949 keeps a backend violated; RC-1390 sunset turns a cap 5 passed into not_evaluable.
          const shown4: LimitStatus = barsUnusable && cap4 !== "violated" ? "not_evaluable" : cap4;
          const shown5: LimitStatus = cap5 === "passed" ? "not_evaluable" : cap5;
          expect(chipTextOfRow(html, 4)).toBe(limitStatusLabel(shown4));
          expect(chipClassOfRow(html, 4)).toContain(riskGaugeChipClass(shown4));
          expect(chipTextOfRow(html, 5)).toBe(limitStatusLabel(shown5));
          expect(chipClassOfRow(html, 5)).toContain(riskGaugeChipClass(shown5));
          for (const i of [1, 2, 3]) expect(chipTextOfRow(html, i)).toBe("通過");

          const row4 = rowOf(html, 4);
          const row5 = rowOf(html, 5);
          expect(row4.includes(VOLATILITY_CAP_UNUSABLE_BARS_NOTE)).toBe(barsUnusable && cap4 !== "violated");
          expect(row4.includes(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE)).toBe(barsUnusable && cap4 === "violated");
          expect(row4).not.toContain(CAP5_SUNSET_UNRELIABLE_NOTE);
          expect(row5.includes(CAP5_SUNSET_UNRELIABLE_NOTE)).toBe(cap5 !== "not_evaluable");
          expect(row5).not.toContain(VOLATILITY_CAP_UNUSABLE_BARS_NOTE);
          expect(row5).not.toContain(VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE);
        });
      }
    }
  }
});
