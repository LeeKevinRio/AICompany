/**
 * 風控 RC-2287: the cash-floor gap disclosure on `/playbook`. The fixtures are
 * sentinels on purpose -- the page must render whatever the backend sends, so a
 * wording change needs no front-end diff.
 */
import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { PlaybookCashFloorGapNotice, PlaybookMode, PlaybookTodayResponse } from "../../lib/types";
import { todayResponse } from "./pageFixtures";

const state = vi.hoisted(() => ({ today: undefined as unknown }));

vi.mock("../../lib/queries", () => ({
  usePlaybookToday: () => ({
    isPending: false,
    isError: false,
    isSuccess: true,
    error: null,
    data: state.today,
  }),
  usePlaybookRuleSet: () => ({ isPending: true, isError: false, isSuccess: false, error: null }),
  useConfirmPlaybookRules: () => ({ mutate: () => undefined, isPending: false, isError: false, error: null }),
  useEmergencyExit: () => ({
    mutate: () => undefined,
    reset: () => undefined,
    isPending: false,
    isError: false,
    error: null,
  }),
}));

const { default: PlaybookPage } = await import("../page");
const { ExitReceiptStoreProvider } = await import("../../lib/exitReceiptContext");

const NOTICE: PlaybookCashFloorGapNotice = {
  lead: "SENTINEL-LEAD 30% (2026-12-15)",
  steps: ["1. SENTINEL-STEP-A", "2. SENTINEL-STEP-B", "3. SENTINEL-STEP-C", "4. SENTINEL-STEP-D"],
  footnotes: ["SENTINEL-FOOTNOTE-A", "SENTINEL-FOOTNOTE-B 30%"],
};
const EXPECTED = [NOTICE.lead, ...NOTICE.steps, ...NOTICE.footnotes];

const MODES: PlaybookMode[] = ["normal", "defense", "frozen", "emergency_frozen", "unconfirmed"];

function render(overrides: Partial<PlaybookTodayResponse>): string {
  state.today = todayResponse({ mode: "normal", ...overrides });
  return renderToStaticMarkup(
    createElement(ExitReceiptStoreProvider, null, createElement(PlaybookPage)),
  );
}

const BLOCK = /<div data-testid="cash-floor-gap-notice"[^>]*>(.*?)<\/div>/;

/** Text of each paragraph in the notice block, inline spans removed. */
function paragraphs(markup: string): string[] {
  const inner = BLOCK.exec(markup)?.[1];
  if (inner === undefined) throw new Error("notice block not rendered");
  return [...inner.matchAll(/<p>(.*?)<\/p>/g)].map((m) => m[1]!.replace(/<[^>]+>/g, ""));
}

describe("cash-floor gap notice (RC-2287)", () => {
  it("renders lead, steps and footnotes verbatim, one paragraph each, in order", () => {
    expect(paragraphs(render({ cash_floor_gap_notice: NOTICE }))).toEqual(EXPECTED);
  });

  it("adds no numbering of its own: no list element, each step number appears once", () => {
    const block = BLOCK.exec(render({ cash_floor_gap_notice: NOTICE }))![0];
    expect(block).not.toMatch(/<(ol|ul|li)\b/);
    for (const n of [1, 2, 3, 4]) expect(block.split(`${n}. `)).toHaveLength(2);
  });

  it.each(MODES)("is shown in mode %s with an empty ledger", (mode) => {
    const markup = render({ mode, directives: [], snapshot: [], cash_floor_gap_notice: NOTICE });
    expect(paragraphs(markup)).toEqual(EXPECTED);
  });

  it("sits before the attribution and page_summary", () => {
    const markup = render({ cash_floor_gap_notice: NOTICE });
    const last = markup.indexOf("SENTINEL-FOOTNOTE-B");
    expect(last).toBeGreaterThan(-1);
    expect(markup.indexOf("SENTINEL-ATTRIBUTION")).toBeGreaterThan(last);
    expect(markup.indexOf("SENTINEL-SUMMARY-ONE")).toBeGreaterThan(last);
  });

  it("is text-sm neutral-200, never collapsed, hidden or a tooltip", () => {
    const block = BLOCK.exec(render({ cash_floor_gap_notice: NOTICE }))![0];
    expect(block).toMatch(/text-sm text-neutral-200/);
    expect(block).not.toMatch(/<details|title=|aria-hidden|hidden|sr-only|truncate|line-clamp/);
  });

  it("an older backend without the field renders the page and no empty box", () => {
    const markup = render({});
    expect(markup).not.toContain("cash-floor-gap-notice");
    expect(markup).toContain("SENTINEL-ATTRIBUTION");
  });

  it("carries no wording of its own and is not part of the exit dialog", () => {
    const read = (p: string) => readFileSync(new URL(p, import.meta.url), "utf8");
    const code = read("../CashFloorGapNotice.tsx").replace(/\/\*[\s\S]*?\*\//g, "");
    expect(code).not.toMatch(/[\u3000-\u9fff\uff00-\uffef]/);
    expect(read("../EmergencyExitDialog.tsx")).not.toContain("cash_floor_gap");
  });
});
