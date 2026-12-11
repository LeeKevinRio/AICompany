/**
 * RC-1630 / RC-1634 item 6: the "資料來源：" prefix is dropped on all three
 * sites (page bars line, page signals line, OperationSummaryPanel's
 * DataMetaPrefixLine) only when source is "none" AND status is "unavailable".
 * The three sites share one set of assertions.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import type { BarsResponse, DataMeta, SignalsResponse } from "../../../lib/types";
import { SummaryBody } from "../OperationSummaryPanel";
import { META, NO_POSITIONS, candidateAdd, goodBars, heldHold } from "./unusableBarsFixtures";

vi.mock("next/navigation", () => ({
  useParams: () => ({ symbol: "2330" }),
  useSearchParams: () => new URLSearchParams("market=TW"),
}));
vi.mock("next/dynamic", () => ({ default: () => () => null }));

const { default: PositionDetailPage } = await import("../page");

// Verbatim from backend app/data/gate_wording.py (W-a US, W-b TW, W-e).
const W_A_US =
  "本系統只查詢這種形式的美股代號：1 至 5 個英文字母，可接單一字母的類別字尾（如 BRK.B）；" +
  "此代號不在其內，未向任何來源查詢。帶其他字尾的代號可能是外國交易所的掛牌（價格單位未必是美元），" +
  "也可能是特別股等美國商品，系統無法逐一分辨。";
const W_B_TW =
  "此台股代號是「數字後接英文字母 K」的形式，本系統不處理這種形式，未向任何來源查詢。" +
  "這類代號可能是以外幣計價的掛牌商品，價格單位未必是新台幣。";
const W_E =
  "此代號以「^」開頭，本系統的個股日線不處理這種形式，未向任何來源查詢。" +
  "這種寫法通常是指數，系統無法逐一分辨。";
// COOLDOWN_NO_CACHE_REASON from backend app/data/service.py, formatted with minutes=30, cooldown_hours=4.
const COOLDOWN =
  "本機尚無此標的的日線資料，最近一次向來源取得已於約 30 分鐘前未成功，冷卻期內暫不重試。" +
  "冷卻期為 4 小時，冷卻期內系統不會自動重試；" +
  "冷卻期結束後的下一次查詢才會重新向來源取得。";

function meta(over: Partial<DataMeta>): DataMeta {
  return { ...META, ...over };
}

type Site = "bars" | "signals" | "advice";

function renderSite(site: Site, data: DataMeta): string {
  if (site === "advice") {
    const html = [heldHold(), candidateAdd()].map((advice) =>
      renderToStaticMarkup(createElement(SummaryBody, { response: { ...advice, data }, barsPresentation: null })),
    );
    return html.join("\n");
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["positions"], NO_POSITIONS);
  if (site === "bars") {
    const bars: BarsResponse = {
      symbol: "2330", market: "TW", status: data.status === "unavailable" ? "insufficient_data" : "ok",
      reason: null, data, as_of: "x", bars: data.status === "unavailable" ? [] : goodBars(),
    };
    client.setQueryData(["bars", "2330", "TW"], bars);
  } else {
    const signals: SignalsResponse = {
      symbol: "2330", market: "TW", status: "insufficient_data", reason: null, data, as_of: "x", signals: null,
    };
    client.setQueryData(["signals", "2330", "TW"], signals);
  }
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
}

/** Visible text only: tags (and class names such as `list-none`) are not user-visible. */
function visibleText(html: string): string {
  return html.replace(/<[^>]*>/g, "");
}

const SITES: Site[] = ["bars", "signals", "advice"];

describe.each(SITES)("RC-1630 data source prefix at %s", (site) => {
  describe("refusal reasons (none + unavailable)", () => {
    it.each([
      ["W-a US", W_A_US],
      ["W-b TW", W_B_TW],
      ["W-e", W_E],
    ])("%s: no prefix, no bare none, reason kept", (_name, reason) => {
      const html = renderSite(site, meta({ source: "none", status: "unavailable", reason, bar_count: 0 }));
      expect(html).not.toContain("資料來源：");
      expect(visibleText(html)).not.toMatch(/\bnone\b/i);
      expect(html).toContain("資料不足");
      expect(html).toContain(reason);
    });
  });

  describe("failure paths (none + unavailable)", () => {
    it.each([
      ["cooldown reason", COOLDOWN as string | null],
      ["null reason", null],
    ])("%s: no prefix, no bare none, badge kept", (_name, reason) => {
      const html = renderSite(site, meta({ source: "none", status: "unavailable", reason, bar_count: 0 }));
      expect(html).not.toContain("資料來源：");
      expect(visibleText(html)).not.toMatch(/\bnone\b/i);
      expect(html).toContain("資料不足");
      if (reason !== null) expect(html).toContain(reason);
    });
  });

  describe("prefix still shown", () => {
    it("normal source keeps the prefix verbatim", () => {
      expect(renderSite(site, meta({ source: "twse", status: "fresh" }))).toContain("資料來源：twse");
    });
    it("real source with unavailable keeps the prefix", () => {
      expect(renderSite(site, meta({ source: "twse", status: "unavailable", reason: W_E }))).toContain("資料來源：twse");
    });
    it.each(["fresh", "backup", "cached_stale"])("none with %s still prints the prefix", (status) => {
      expect(renderSite(site, meta({ source: "none", status }))).toContain("資料來源：none");
    });
  });
});
