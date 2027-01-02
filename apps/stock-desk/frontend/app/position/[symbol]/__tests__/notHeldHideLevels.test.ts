/**
 * ADR-0025 supplement 1 (CEO option 甲, 2026-12-09): a not-held page shows no upward price level
 * (+20% fixed, 2R), and a not-held page whose advice is insufficient data (a `no_action` card, or the
 * no-price outcome on the panel) shows no stop number. Held pages: zero difference.
 *
 * Two kinds of test live here:
 *  - SC-2 / SC-3 / SC-6 / T-8 / RC-1343..1345: behaviour of the not-held pages (explicit assertions).
 *  - SC-4 / S-5: the zero-difference matrix. Each case is hashed (sha256 of the rendered HTML of the panel,
 *    the decision card and the footer group) and the hash is a `toMatchSnapshot` value. These snapshots were
 *    generated on the commit BEFORE this change (origin/product/stock-desk e46f8a5b, extra props are ignored
 *    there) and are not to be updated with `-u` unless the diff is inside SC-2/SC-3.
 */
import { createHash } from "node:crypto";
import { createElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { afterAll, describe, expect, it, vi } from "vitest";
import type { AdviceResponse, Bar } from "../../../lib/types";
import type { AnchorSource } from "../../../lib/keyLevels";
import { computeKeyLevels } from "../../../lib/keyLevels";
import { buildLadderViewModel } from "../../../lib/keyLevelsVisuals";
import { isInsufficientDataCard, isNoPriceResponse } from "../../../lib/operationSummary";
import { DecisionCardBody } from "../DecisionCard";
import {
  KEY_LEVELS_BASIS_CLOSE_DISTANCE,
  KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD,
  KEY_LEVELS_BASIS_STOP,
  KEY_LEVELS_BASIS_TARGET,
  KEY_LEVELS_BASIS_TARGET_NOT_HELD,
  KEY_LEVELS_PANEL_TITLE,
  KEY_LEVELS_STOP_ABSENT_INSUFFICIENT,
  KEY_LEVELS_STOP_CONDITION_ATR_AVAILABLE,
  KEY_LEVELS_TARGET_ANCHOR_CROSS_REF,
  KEY_LEVELS_TARGET_ROW_2R,
  KEY_LEVELS_TARGET_ROW_FIXED_PCT,
  KEY_LEVELS_TARGET_ROW_TRAILING_LABEL,
  KEY_LEVELS_TARGET_STANDING_NOTICE,
  KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD,
  KeyLevelsPanel,
  buildKeyLevelsFooterItems,
  buildStopBasisConfirmedNotHeld,
  buildStopBasisConfirmedNotHeldInsufficient,
} from "../KeyLevelsPanel";
import {
  NO_POSITIONS,
  barsResponse,
  candidateAdd,
  goodBars,
  heldAdd,
  makeCard,
  makeResponse,
} from "./unusableBarsFixtures";
import { evaluateDailyBarsUsability } from "../../../lib/dailyBarsUsability";
import { NEXT_YEAR_CLOCK, SAME_YEAR_CLOCK, atClock, insertedYearDates } from "../../../lib/__tests__/crossYearClock";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

// Pinned at module level because some renders happen at collection time. Only `Date` is faked.
vi.useFakeTimers({ toFake: ["Date"] });
vi.setSystemTime(new Date(SAME_YEAR_CLOCK));
afterAll(() => {
  vi.useRealTimers();
});

/* ---------- fixtures ---------- */

const BARS = goodBars();
const LEVELS = (() => {
  const l = computeKeyLevels(BARS, evaluateDailyBarsUsability(BARS, "TW"));
  if (l === null) throw new Error("fixture bars must produce key levels");
  return l;
})();

function fmt2(n: number): string {
  return n.toLocaleString("zh-TW", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const TARGET_FIXED_TEXT = fmt2(LEVELS.targetFixedPct);
const TARGET_2R_TEXT = fmt2(LEVELS.target2R);
const STOP_TEXT = fmt2(LEVELS.stopSuggested);
const STOP_ATR_TEXT = LEVELS.stopAtr === null ? null : fmt2(LEVELS.stopAtr);
const STOP_FIXED_TEXT = fmt2(LEVELS.stopFixedPct);

function noAction(held: boolean): AdviceResponse {
  return makeResponse(makeCard({ action: "insufficient_data", aggregated: null, rules: [], directions: [] }), held);
}

/** The no-price outcome: the response itself is `insufficient_data`, no card. */
function noPrice(): AdviceResponse {
  return { ...makeResponse(makeCard({ action: "hold", aggregated: null, rules: [], directions: [] }), false), status: "insufficient_data", advice: null, reason: "資料不足，無法計算。" };
}

/** `held` that the backend contract types as boolean but that a stale or partial payload may carry as null / missing. */
function withHeld(base: AdviceResponse, held: null | undefined): AdviceResponse {
  return Object.assign({}, base, { held });
}

function panelHtml(anchorSource: AnchorSource, adviceInsufficient: boolean, bars: Bar[] = BARS): string {
  return renderToStaticMarkup(
    createElement(KeyLevelsPanel, { bars, avgCost: anchorSource === "cost" ? 900 : null, anchorSource, market: "TW", adviceInsufficient, verdict: evaluateDailyBarsUsability(bars, "TW"), gapRuleApplicable: false }),
  );
}

function cardHtml(response: AdviceResponse, anchorSource: AnchorSource, bars: Bar[] | null = BARS): string {
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      response,
      bars,
      anchorSource,
      avgCost: anchorSource === "cost" ? 900 : null,
      market: "TW",
      barsUsability: { status: "usable" },
    }),
  );
}

function footerJson(anchorSource: AnchorSource | undefined, adviceInsufficient: boolean): string {
  return JSON.stringify(buildKeyLevelsFooterItems(BARS, evaluateDailyBarsUsability(BARS, "TW"), anchorSource, adviceInsufficient));
}

/** The page's own boolean, recomputed the way page.tsx does, for the panel-level fixtures. */
function insufficientOf(response: AdviceResponse): boolean {
  return isNoPriceResponse(response) || isInsufficientDataCard(response);
}

function pageHtml(advice: AdviceResponse | null): string {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["bars", "2330", "TW"], barsResponse(BARS));
  if (advice !== null) client.setQueryData(["advice", "2330", "TW"], advice);
  client.setQueryData(["positions"], NO_POSITIONS);
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
}

/** The key-levels section of a whole page (other sections legitimately read `held`, e.g. the entry observation). */
function keyLevelsSection(page: string): string {
  const h2 = page.indexOf(`>${KEY_LEVELS_PANEL_TITLE}</h2>`);
  expect(h2).toBeGreaterThan(-1);
  const start = page.lastIndexOf("<section", h2);
  return page.slice(start, page.indexOf("</section>", start));
}

function mainView(html: string): string {
  const i = html.indexOf('<details class="group mt-3">');
  expect(i).toBeGreaterThan(-1);
  return html.slice(0, i);
}

const UPWARD_TEXTS = [
  KEY_LEVELS_TARGET_ROW_2R,
  KEY_LEVELS_TARGET_ROW_FIXED_PCT,
  KEY_LEVELS_TARGET_ANCHOR_CROSS_REF,
  TARGET_FIXED_TEXT,
  TARGET_2R_TEXT,
  "2R=",
  "固定停利=",
  "×1.2",
  "賺賠比 2:1",
];

/* ---------- fixture sanity: the numbers used as probes are distinct and really rendered for a held page ---------- */

describe("fixture sanity", () => {
  it("the probe numbers are distinct and all appear on a held page (so their absence elsewhere is meaningful)", () => {
    expect(new Set([TARGET_FIXED_TEXT, TARGET_2R_TEXT, STOP_TEXT]).size).toBe(3);
    expect(STOP_ATR_TEXT).not.toBeNull();
    const held = panelHtml("cost", false);
    for (const t of [TARGET_FIXED_TEXT, TARGET_2R_TEXT, STOP_TEXT, STOP_FIXED_TEXT]) expect(held, t).toContain(t);
    expect(held).toContain(KEY_LEVELS_TARGET_ROW_2R);
    expect(held).toContain(KEY_LEVELS_TARGET_ROW_FIXED_PCT);
  });
});

/* ---------- SC-2: not-held panel, no upward levels ---------- */

describe("SC-2 not-held panel: no +20% / 2R anywhere", () => {
  for (const insufficient of [false, true]) {
    it(`close-not-held, adviceInsufficient=${insufficient}: no upward level rows, numbers, cross reference or formula words`, () => {
      const html = panelHtml("close-not-held", insufficient);
      for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
      // The trailing-stop observation row (same number as MA20) and its card stay (RC-1312).
      expect(html).toContain(KEY_LEVELS_TARGET_ROW_TRAILING_LABEL);
      expect(html).toContain("停利參考");
    });
  }

  it("the ladder drops the two rungs BEFORE the distance scale is computed", () => {
    const full = buildLadderViewModel(LEVELS, "close-not-held");
    const gated = buildLadderViewModel(LEVELS, "close-not-held", ["target-fixed", "target-2r"]);
    expect(full.rungs.map((r) => r.id)).toContain("target-fixed");
    expect(gated.rungs.map((r) => r.id)).not.toContain("target-fixed");
    expect(gated.rungs.map((r) => r.id)).not.toContain("target-2r");
    const expectedMax = Math.max(...gated.rungs.map((r) => Math.abs(r.distancePct)));
    expect(gated.maxAbsDistancePct).toBe(expectedMax);
    // The +20% rung is the longest bar on the full ladder; the gated scale must be smaller (not merely hidden).
    expect(full.maxAbsDistancePct).toBeGreaterThan(gated.maxAbsDistancePct);
    // The prices are untouched: every remaining rung equals the ungated one.
    for (const r of gated.rungs) expect(full.rungs.find((x) => x.id === r.id)?.price).toBe(r.price);
  });

  it("rendered ladder: the longest remaining bar fills its half track (50%) (the scale itself is pinned by the view-model test above)", () => {
    const html = panelHtml("close-not-held", false);
    const widths = [...html.matchAll(/style="left:[^"]*;width:([0-9.]+)%"/g)].map((m) => Number(m[1]));
    expect(widths.length).toBeGreaterThan(0);
    expect(Math.max(...widths)).toBeCloseTo(50, 6);
  });

  it("held pages keep both rungs and the full scale (cost, close-unknown)", () => {
    for (const a of ["cost", "close-unknown"] as const) {
      const html = panelHtml(a, true);
      expect(html).toContain(KEY_LEVELS_TARGET_ROW_2R);
      expect(html).toContain(KEY_LEVELS_TARGET_ROW_FIXED_PCT);
    }
  });
});

/* ---------- SC-2 footer + T-12 + RC-1340/1341/1343 ---------- */

describe("footer group for a not-held page", () => {
  it("N (not insufficient): not-held variants of notice, target basis and distance basis; stop formula kept", () => {
    const json = footerJson("close-not-held", false);
    const items = buildKeyLevelsFooterItems(BARS, evaluateDailyBarsUsability(BARS, "TW"), "close-not-held", false);
    expect(items).toContain(KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD);
    expect(items).toContain(KEY_LEVELS_BASIS_TARGET_NOT_HELD);
    expect(items).toContain(KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD);
    expect(items).toContain(KEY_LEVELS_BASIS_STOP);
    expect(items).not.toContain(KEY_LEVELS_TARGET_STANDING_NOTICE);
    expect(items).not.toContain(KEY_LEVELS_BASIS_TARGET);
    expect(items).not.toContain(KEY_LEVELS_BASIS_CLOSE_DISTANCE);
    for (const t of ["2R=", "固定停利=", "×1.2", "賺賠比 2:1", "停利距離"]) expect(json, t).not.toContain(t);
  });

  it("N and insufficient: the stop formula and the distance basis are not shown either; the protective anchor line stays", () => {
    const items = buildKeyLevelsFooterItems(BARS, evaluateDailyBarsUsability(BARS, "TW"), "close-not-held", true);
    expect(items).not.toContain(KEY_LEVELS_BASIS_STOP);
    expect(items).not.toContain(KEY_LEVELS_BASIS_CLOSE_DISTANCE);
    expect(items).not.toContain(KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD);
    expect(items).toContain(KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD);
    expect(items).toContain(KEY_LEVELS_BASIS_TARGET_NOT_HELD);
    expect(footerJson("close-not-held", true)).toContain("此數字不是任何進場暗示");
  });

  it("held / unknown anchors: the footer is identical whatever the insufficient flag says (SC-4: held footer zero diff)", () => {
    const original = JSON.stringify(buildKeyLevelsFooterItems(BARS, evaluateDailyBarsUsability(BARS, "TW")));
    for (const a of ["cost", "close-unknown", "holding-unknown"] as const) {
      expect(footerJson(a, true), a).toBe(original);
      expect(footerJson(a, false), a).toBe(original);
    }
    expect(footerJson(undefined, true)).toBe(original);
    const items = buildKeyLevelsFooterItems(BARS, evaluateDailyBarsUsability(BARS, "TW"), "cost", true);
    expect(items).toContain(KEY_LEVELS_TARGET_STANDING_NOTICE);
    expect(items).toContain(KEY_LEVELS_BASIS_TARGET);
    expect(items).toContain(KEY_LEVELS_BASIS_CLOSE_DISTANCE);
    expect(items).toContain(KEY_LEVELS_BASIS_STOP);
  });
});

/* ---------- SC-3 panel: not held AND insufficient ---------- */

describe("SC-3 panel, not held and insufficient (no_action or no_price): no stop number, RC-1345 sentence", () => {
  const html = panelHtml("close-not-held", true);

  it("no stop number anywhere: big number, details block, ladder stop group, ladder tag", () => {
    for (const t of [STOP_TEXT, STOP_FIXED_TEXT, ...(STOP_ATR_TEXT === null ? [] : [STOP_ATR_TEXT])]) {
      expect(html, t).not.toContain(t);
    }
    expect(html).not.toContain("2×ATR(14)");
    expect(html).not.toContain("−8% 固定停損");
    expect(html).not.toContain("大字所示");
    expect(html).not.toContain(KEY_LEVELS_STOP_CONDITION_ATR_AVAILABLE);
    expect(html).not.toContain('font-mono text-xl font-bold');
    // SC-6: the panel never prints 「—」 in place of the removed numbers (the anchor row's own distance cell is the only dash).
    expect(html).not.toContain("停損參考</p><p class=\"mt-1 font-mono");
  });

  it("RC-1345: the absence sentence is a real text node in the main view, text-sm, not lighter than neutral-300, not aria-hidden", () => {
    const main = mainView(html);
    expect(main).toContain(`<p class="mt-1 text-sm text-neutral-300">${KEY_LEVELS_STOP_ABSENT_INSUFFICIENT}</p>`);
    expect(main).not.toMatch(/aria-hidden[^>]*>[^<]*因資料不足/);
    expect(html.split(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT).length - 1).toBe(1);
  });

  it("T-8 / RC-1317: the details block keeps only the insufficient-data not-held sentence (no title, no condition line)", () => {
    const details = html.slice(html.indexOf('<details class="group mt-3">'));
    const x = fmt2(LEVELS.anchorPrice);
    expect(details).toContain(`<div><p class="mt-1">${buildStopBasisConfirmedNotHeldInsufficient(x)}</p></div>`);
    expect(details).not.toContain(buildStopBasisConfirmedNotHeld(x));
  });

  it("the sentence and the stop number are exact complements: not held with advice insufficient=false shows the number and not the sentence", () => {
    const shown = panelHtml("close-not-held", false);
    expect(shown).toContain(STOP_TEXT);
    expect(shown).not.toContain(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT);
    expect(shown).toContain(KEY_LEVELS_STOP_CONDITION_ATR_AVAILABLE);
    expect(shown).toContain(buildStopBasisConfirmedNotHeld(fmt2(LEVELS.anchorPrice)));
  });

  it("the protective disclosure and the anchor row survive on the panel", () => {
    expect(html).toContain("基準價（最新收盤，試算）");
    expect(html).toContain("此數字不是任何進場暗示");
  });
});

/* ---------- SC-3 decision card: held true / false / null identical ---------- */

describe("SC-3 decision card, not held and no_action", () => {
  const variants: ReadonlyArray<[string, AdviceResponse]> = [
    ["held=true", noAction(true)],
    ["held=false", noAction(false)],
    ["held=null", withHeld(noAction(false), null)],
    ["held missing", withHeld(noAction(false), undefined)],
  ];
  const htmls = variants.map(([name, r]) => [name, cardHtml(r, "close-not-held")] as const);

  it("the four variants render byte-identically (S-4a: the gate never reads `held`)", () => {
    const first = htmls[0]?.[1];
    for (const [name, html] of htmls) expect(html, name).toBe(first);
  });

  it("no stop number, no distance, no qualifier, no basis label, no take-profit distance; the cell stays with U+2014", () => {
    const html = htmls[0]?.[1] ?? "";
    expect(html).not.toContain(STOP_TEXT);
    expect(html).not.toContain("基準價（");
    expect(html).not.toContain("停利");
    expect(html).not.toContain("固定停損");
    // The stop cell: label, a dash value, and the invisible placeholder for the distance line.
    expect(html).toContain('停損參考</p><p class="mt-1 break-words font-mono text-xl font-bold text-neutral-100">—</p><p class="mt-0.5 text-xs" aria-hidden="true">\u00a0</p>');
    // Main slot reasons are still there next to the dash.
    expect(html).toContain("資料不足");
    expect(html).toContain("本次不提供操作評估");
  });

  it("RC-1344: the new sentence (badge and sentence share the unchanged not-held gate) with the real close", () => {
    const html = htmls[0]?.[1] ?? "";
    expect(html).toContain("未持有");
    expect(html).toContain(buildStopBasisConfirmedNotHeldInsufficient(fmt2(LEVELS.anchorPrice)));
    expect(html).not.toContain("以最新收盤");
  });

  it("RC-1344: no_action with levels === null (bars unavailable): the badge and the CURRENT sentence with the dash, never the new variant", () => {
    const html = cardHtml(noAction(false), "close-not-held", null);
    expect(html).toContain("未持有");
    expect(html).toContain(buildStopBasisConfirmedNotHeld("—"));
    expect(html).not.toContain("最新收盤為");
  });

  it("RC-1344: no_price keeps the current sentence (levels are never computed there)", () => {
    const html = cardHtml(noPrice(), "close-not-held");
    expect(html).toContain(buildStopBasisConfirmedNotHeld("—"));
    expect(html).not.toContain("最新收盤為");
  });

  it("not held with a non-insufficient advice card (candidate): stop number, distance and basis label unchanged; no take-profit distance (RC-1343)", () => {
    const html = cardHtml(candidateAdd(), "close-not-held");
    expect(html).toContain(STOP_TEXT);
    expect(html).toContain("基準價（最新收盤，試算）");
    expect(html).toContain(buildStopBasisConfirmedNotHeld(fmt2(LEVELS.anchorPrice)));
    expect(html).not.toContain("停利");
  });

  it("S-5: advice says held but the anchor is close-not-held, insufficient card (no_action does not take part in R2): stop number not shown", () => {
    const html = cardHtml(noAction(true), "close-not-held");
    expect(html).not.toContain(STOP_TEXT);
  });
});

/* ---------- whole page wiring: the one boolean, held true / false / null ---------- */

describe("page wiring (adviceInsufficient), anchor close-not-held (no positions)", () => {
  it("no_action with held true / false / null / missing: identical key-levels sections, absence sentence shown, no stop number, no upward level", () => {
    const pages = [noAction(true), noAction(false), withHeld(noAction(false), null), withHeld(noAction(false), undefined)].map((r) =>
      keyLevelsSection(pageHtml(r)),
    );
    for (const p of pages) expect(p).toBe(pages[0]);
    const html = pages[0] ?? "";
    expect(html).toContain(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT);
    expect(html).not.toContain(STOP_TEXT);
    for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
  });

  it("no_price + not held (panel only): absence sentence shown, no stop number, no upward level", () => {
    const html = pageHtml(noPrice());
    expect(html).toContain(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT);
    expect(html).not.toContain(STOP_TEXT);
    for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
  });

  it("advice not in success (still loading): the stop number stays as today, no absence sentence; upward levels still gone (S-4)", () => {
    const html = pageHtml(null);
    expect(html).not.toContain(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT);
    expect(html).toContain(STOP_TEXT);
    for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
  });

  it("not held with an ordinary advice card: stop number shown, no absence sentence, upward levels gone", () => {
    const html = pageHtml(candidateAdd());
    expect(html).toContain(STOP_TEXT);
    expect(html).not.toContain(KEY_LEVELS_STOP_ABSENT_INSUFFICIENT);
    for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
  });

  it("advice says held, anchor is close-not-held, ordinary card: not a held page for the panel (S-5): upward levels gone, stop number shown", () => {
    const html = pageHtml(heldAdd());
    expect(html).toContain(STOP_TEXT);
    for (const t of UPWARD_TEXTS) expect(html, t).not.toContain(t);
  });
});

/* ---------- single sources ---------- */

describe("S-3 single predicates", () => {
  it("the page boolean is exactly no-price OR insufficient-data card", () => {
    expect(insufficientOf(noAction(false))).toBe(true);
    expect(insufficientOf(noPrice())).toBe(true);
    expect(insufficientOf(candidateAdd())).toBe(false);
    expect(insufficientOf(heldAdd())).toBe(false);
  });
});

/* ---------- SC-4 / S-5: zero-difference matrix (hash snapshots generated on the pre-change commit) ---------- */

function sha(s: string): string {
  return createHash("sha256").update(s).digest("hex");
}

const ZERO_DIFF_ADVICE: ReadonlyArray<[string, AdviceResponse]> = [
  ["no_action", noAction(true)],
  ["no_price", noPrice()],
  ["ordinary held card", heldAdd()],
  ["ordinary candidate card", candidateAdd()],
];

describe("SC-4 zero difference: held pages and unknown states", () => {
  for (const anchor of ["cost", "close-unknown", "holding-unknown"] as const) {
    for (const [advName, response] of ZERO_DIFF_ADVICE) {
      it(`${anchor} + ${advName}: panel, decision card and footer group`, () => {
        const insufficient = insufficientOf(response);
        const out = {
          panel: sha(panelHtml(anchor, insufficient)),
          card: sha(cardHtml(response, anchor)),
          footer: sha(footerJson(anchor, insufficient)),
        };
        expect(out).toMatchSnapshot();
      });
    }
  }

  it("held=null + cost (candidate-kind card, R2 downgrade to close-unknown): decision card", () => {
    expect(sha(cardHtml(withHeld(candidateAdd(), null), "cost"))).toMatchSnapshot();
    expect(sha(cardHtml(withHeld(noAction(false), null), "cost"))).toMatchSnapshot();
  });

  it("held=null + cost, whole pages are not reachable without positions; panel and footer do not read `held`", () => {
    expect(sha(panelHtml("cost", true))).toBe(sha(panelHtml("cost", false)));
  });

  it("advice judged held but the anchor is close-not-held, kind held: decision card zero difference", () => {
    expect(sha(cardHtml(heldAdd(), "close-not-held"))).toMatchSnapshot();
  });

  it("advice query not in success: held anchors zero difference (panel and footer, flag false)", () => {
    for (const a of ["cost", "close-unknown", "holding-unknown"] as const) {
      expect({ a, panel: sha(panelHtml(a, false)), footer: sha(footerJson(a, false)) }).toMatchSnapshot();
    }
  });
});

/* ---------- T4 (RC-2619): cross-year rendering of the same screens ---------- */

// Every data-date spot of each screen; the fixtures' last bar date is 2026-04-12.
const EXPECTED_DATES: Record<string, string[]> = {
  "decision card, not held and no_action": ["2026-04-12"],
  "decision card, not held candidate": ["2026-04-12"],
  "decision card, held": ["2026-04-12"],
  "whole page, not held and no_action": ["2026-04-12", "2026-04-12", "2026-04-12", "2026-04-12"],
  "whole page, not held candidate": ["2026-04-12", "2026-04-12", "2026-04-12", "2026-04-12"],
};

describe("T4 cross-year: the only difference from the same-year render is the added year", () => {
  const screens: ReadonlyArray<readonly [string, () => string]> = [
    ["decision card, not held and no_action", () => cardHtml(noAction(false), "close-not-held")],
    ["decision card, not held candidate", () => cardHtml(candidateAdd(), "close-not-held")],
    ["decision card, held", () => cardHtml(heldAdd(), "cost")],
    ["whole page, not held and no_action", () => pageHtml(noAction(false))],
    ["whole page, not held candidate", () => pageHtml(candidateAdd())],
  ];

  for (const [screen, draw] of screens) {
    it(`${screen}: prints the full year`, () => {
      const same = atClock(SAME_YEAR_CLOCK, draw);
      const cross = atClock(NEXT_YEAR_CLOCK, draw);
      expect(same).not.toContain("資料截至 2026-");
      expect(cross).toContain("資料截至 2026-");
      expect(insertedYearDates(same, cross)).toEqual(EXPECTED_DATES[screen]);
    });
  }
});
