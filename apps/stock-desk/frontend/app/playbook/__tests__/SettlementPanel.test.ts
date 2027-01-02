/**
 * ADR-0051 TB-11: every judged line of the settlement block is followed by the
 * backend's `result_text`, the full exit's included.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { PlaybookSettledLine, PlaybookSettlementResponse } from "../../lib/types";
import { SettlementPanel } from "../SettlementPanel";

// `wording.py`'s SETTLED_RESULT_* rendered with sample values.
const RESULTS = [
  "帳冊判定成交｜判定用的開盤價 100.00｜上列股數是指令股數；不代表券商成交，也不代表帳冊股數一定有變動。",
  "帳冊判定未成交（MISSED）｜判定用的開盤價 101.00｜上列股數是指令股數",
  "全部出清的賣出：帳冊判定成交｜判定用的開盤價 102.00｜上列股數是指令股數；不代表券商成交，也不代表帳冊股數一定有變動。這項結果可能只短暫出現，重新整理或切回頁面後不再顯示，請以券商紀錄為準。帳冊可能已依這筆減少股數；如果沒有賣掉，請告訴我們。",
];

function settled(id: number, result_text?: string): PlaybookSettledLine {
  return {
    directive_id: id,
    line: `SENTINEL-LINE-${id}`,
    status: "executed",
    open_price: "100",
    directive: {} as PlaybookSettledLine["directive"],
    ...(result_text === undefined ? {} : { result_text }),
  };
}

function render(lines: PlaybookSettledLine[]): string {
  const settlement: PlaybookSettlementResponse = {
    settled_on: "2026-12-29",
    executed: lines.length,
    missed: 0,
    settled: lines,
    unsettled: [],
    warnings: [],
    as_of: "2026-12-29T00:00:00+00:00",
  };
  return renderToStaticMarkup(createElement(SettlementPanel, { settlement }));
}

const items = (markup: string) => [...markup.matchAll(/<li\b[^>]*>(.*?)<\/li>/g)].map((m) => m[1]!);

describe("settlement panel result_text (ADR-0051 Decision 11)", () => {
  it("shows each line's result_text verbatim in its own paragraph after the line", () => {
    const rendered = items(render(RESULTS.map((text, i) => settled(i, text))));
    expect(rendered).toHaveLength(RESULTS.length);
    rendered.forEach((item, i) => {
      expect(item).toMatch(new RegExp(`^SENTINEL-LINE-${i}<p [^>]*>`));
      expect(item.replace(/<[^>]+>/g, "")).toBe(`SENTINEL-LINE-${i}${RESULTS[i]}`);
    });
  });

  it("is text-sm neutral-200 and never truncated or collapsed", () => {
    const markup = render([settled(1, RESULTS[2])]);
    expect(markup).toContain('<p class="mt-1 text-sm text-neutral-200">');
    expect(markup).not.toMatch(/<details|title=|aria-hidden|hidden|sr-only|truncate|line-clamp/);
  });

  it("adds nothing when an older backend does not send the field", () => {
    expect(items(render([settled(1)]))).toEqual(["SENTINEL-LINE-1"]);
  });
});
