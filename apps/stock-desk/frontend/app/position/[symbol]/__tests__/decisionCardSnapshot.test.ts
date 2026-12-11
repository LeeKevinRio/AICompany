/**
 * F-T8 (RC-874): whole-card baseline snapshots of the decision card, the
 * operation summary, the advice card and the whole page under a USABLE daily
 * bar verdict. Generated BEFORE the F-1 change; the F-1 diff must leave every
 * one of these snapshots byte-identical (no `-u`).
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AdviceResponse } from "../../../lib/types";
import { DecisionCardBody } from "../DecisionCard";
import { SummaryBody } from "../OperationSummaryPanel";
import { AdviceCardView } from "../AdviceCardView";
import {
  candidateAdd,
  goodBars,
  heldAdd,
  heldHold,
  heldReduce,
  renderPageHtml,
} from "./unusableBarsFixtures";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

const CASES: ReadonlyArray<{ name: string; response: AdviceResponse; anchor: "cost" | "close-not-held" }> = [
  { name: "held defensive (reduce)", response: heldReduce(), anchor: "cost" },
  { name: "held non-defensive (hold, medium, 12/12/0/1.0)", response: heldHold(), anchor: "cost" },
  { name: "held non-defensive (add)", response: heldAdd(), anchor: "cost" },
  { name: "candidate (add, 12/11/1)", response: candidateAdd(), anchor: "close-not-held" },
];

describe("F-T8 baseline snapshots, daily bars usable", () => {
  for (const { name, response, anchor } of CASES) {
    it(`${name}: decision card`, () => {
      const html = renderToStaticMarkup(
        createElement(DecisionCardBody, {
          response,
          bars: goodBars(),
          anchorSource: anchor,
          avgCost: 900,
          market: "TW",
          barsUsability: { status: "usable" },
        }),
      );
      expect(html).toMatchSnapshot();
    });

    it(`${name}: operation summary`, () => {
      expect(renderToStaticMarkup(createElement(SummaryBody, { response, barsPresentation: null }))).toMatchSnapshot();
    });

    it(`${name}: advice card`, () => {
      const card = response.advice;
      if (card === null) throw new Error("fixture must carry a card");
      const html = renderToStaticMarkup(
        createElement(AdviceCardView, {
          advice: card,
          lastBarDate: response.data.last_bar_date,
          cap1MigrationNotice: null,
          settingsFallbackNotice: null,
          held: response.held,
          barsPresentation: null,
        }),
      );
      expect(html).toMatchSnapshot();
    });

    it(`${name}: whole page`, () => {
      expect(renderPageHtml(PositionDetailPage, goodBars(), response)).toMatchSnapshot();
    });
  }
});
