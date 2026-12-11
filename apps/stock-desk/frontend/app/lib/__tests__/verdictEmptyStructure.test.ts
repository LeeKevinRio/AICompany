/**
 * ADR-0045 F-3, F-T7 empty cell (F-2 qa NON_BLOCKING 2): an `empty` verdict and a `usable` verdict over the very same
 * zero bars differ ONLY inside the technical-analysis section. The usable result is forced through a stand-in for the
 * evaluator (an empty batch cannot come out of the real one as usable), everything else is the real page. A candidate
 * card is used because the entry gate legitimately closes for `empty` (RC-882) and a held card's rules condition would
 * differ by design; a candidate card has no rules condition to judge.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { TECHNICAL_SECTION_NO_DATA_STATEMENT } from "../dailyBarsUsability";
import type { Bar, Market } from "../types";
import { NO_POSITIONS, barsResponse, candidateAdd } from "../../position/[symbol]/__tests__/unusableBarsFixtures";

const forced = vi.hoisted(() => ({ value: undefined as unknown }));

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));
vi.mock("../dailyBarsUsability", async (importOriginal) => {
  const real = await importOriginal<typeof import("../dailyBarsUsability")>();
  return {
    ...real,
    evaluateDailyBarsUsability: (bars: readonly Bar[], market: Market) =>
      forced.value === undefined ? real.evaluateDailyBarsUsability(bars, market) : forced.value,
  };
});

const { default: PositionDetailPage } = await import("../../position/[symbol]/page");

function render(verdict: unknown): string {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["bars", "2330", "TW"], barsResponse([]));
  client.setQueryData(["advice", "2330", "TW"], candidateAdd());
  client.setQueryData(["positions"], NO_POSITIONS);
  client.setQueryData(["signals", "2330", "TW"], {
    symbol: "2330",
    market: "TW",
    status: "insufficient_data",
    reason: "x",
    data: barsResponse([]).data,
    as_of: "x",
    signals: null,
  });
  forced.value = verdict;
  try {
    return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
  } finally {
    forced.value = undefined;
  }
}

/** The technical-analysis section: from its section tag to the closing tag before the next top-level block. */
function cutTechnicalSection(html: string): { rest: string; cut: string } {
  const heading = html.indexOf("技術分析</h2>");
  expect(heading, "technical heading").toBeGreaterThan(-1);
  const start = html.lastIndexOf('<section class="mt-6 rounded-lg border border-neutral-800 p-4">', heading);
  expect(start).toBeGreaterThan(-1);
  const end = html.indexOf("</section>", heading) + "</section>".length;
  return { rest: html.slice(0, start) + html.slice(end), cut: html.slice(start, end) };
}

describe("F-T7 empty cell: structure comparison against usable (differences only in the technical section)", () => {
  const empty = render(undefined);
  const usable = render({ status: "usable" });

  it("the two pages differ, and only inside the technical-analysis section", () => {
    expect(empty).not.toBe(usable);
    const e = cutTechnicalSection(empty);
    const u = cutTechnicalSection(usable);
    expect(e.rest).toBe(u.rest);
    expect(e.cut).not.toBe(u.cut);
  });

  it("inside the section the empty page collapses to the one sentence and the usable page does not", () => {
    const e = cutTechnicalSection(empty);
    const u = cutTechnicalSection(usable);
    expect(e.cut.split(TECHNICAL_SECTION_NO_DATA_STATEMENT).length - 1).toBe(1);
    expect(u.cut).not.toContain(TECHNICAL_SECTION_NO_DATA_STATEMENT);
  });
});
