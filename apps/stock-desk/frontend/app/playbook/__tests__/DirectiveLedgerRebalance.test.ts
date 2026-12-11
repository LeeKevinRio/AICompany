/**
 * ADR-0048 Z-13' (a)-(f), Z-12: the REBALANCE 帳冊 row's status line.
 * Assertions are scoped to the single <p> containing the 資料狀態 prefix.
 */
import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { findAll, parseHtml, textOf } from "../../backtest/__tests__/htmlTree";
import { dataStatusLabel } from "../../lib/dataStatusLabel";
import { REBALANCE_ROW_DISCLOSURE } from "../../lib/rebalanceDisclosureWording";
import type { PlaybookDirectiveLine, PlaybookRuleId } from "../../lib/types";
import { DirectiveLedger } from "../DirectiveLedger";

const TEMPLATE_A = "收盤價資料狀態：1101「備援源」、2330「快取資料」。";
const TEMPLATE_B = "2330的資料說明：SENTINEL-REASON-B。";
const TEMPLATE_C = "各檔收盤價日期：1101 為 2026-12-09、2330 為 2026-12-10；本列依據資料日為其中最早的一天。";
const EMPTY_INPUT_REASON = "SENTINEL-EMPTY-INPUT-SENTENCE";

function row(dataStatus: string, reason: string | null, ruleId: PlaybookRuleId = "REBALANCE"): PlaybookDirectiveLine {
  return {
    line: "再平衡｜0 股｜規則 REBALANCE｜x｜依據資料日 2026-12-10｜預定執行日 —｜參考價 —",
    directive: {
      symbol: "PORTFOLIO",
      batch_no: null,
      action: "sell",
      shares: 0,
      rule_id: ruleId,
      rule_summary: "SENTINEL-SUMMARY",
      data_date: "2026-12-10",
      execution_date: "2026-12-11",
      reference_price: "10",
      limit_low: null,
      limit_high: null,
      limit_note: "SENTINEL-LIMIT",
      data_status: dataStatus,
      source: "SENTINEL-SRC",
      data_reason: reason,
      status: "pending",
    },
  };
}

function render(item: PlaybookDirectiveLine): string {
  return renderToStaticMarkup(
    createElement(DirectiveLedger, { directives: [item], dataDate: "2026-12-10", noDirectiveNote: null }),
  );
}

function statusParagraph(item: PlaybookDirectiveLine) {
  const matches = findAll(parseHtml(render(item)), (el) => el.tag === "p" && textOf(el).includes("資料狀態"));
  expect(matches).toHaveLength(1);
  return matches[0] as NonNullable<(typeof matches)[number]>;
}

const SHAPES: ReadonlyArray<readonly [string, string, string | null]> = [
  ["old row", "fresh", null],
  ["new row backup, template A", "backup", TEMPLATE_A],
  ["new row cached_stale, template A+B+C", "cached_stale", `${TEMPLATE_A}\n${TEMPLATE_B}\n${TEMPLATE_C}`],
  ["new row backup, template B", "backup", TEMPLATE_B],
  ["new row cached_stale, template C", "cached_stale", TEMPLATE_C],
  ["empty input", "unavailable", EMPTY_INPUT_REASON],
];

describe("DirectiveLedger REBALANCE status line (Z-13')", () => {
  for (const [name, status, reason] of SHAPES) {
    describe(name, () => {
      const item = row(status, reason);

      it("(a) never renders the fresh label anywhere in the row", () => {
        expect(render(item)).not.toContain(dataStatusLabel("fresh"));
      });

      it("(c) has the 資料狀態 prefix and the approved disclosure", () => {
        const t = textOf(statusParagraph(item));
        expect(t.startsWith("資料狀態 " + REBALANCE_ROW_DISCLOSURE)).toBe(true);
      });

      it("(d) shows data_reason verbatim and in full", () => {
        const t = textOf(statusParagraph(item));
        if (reason !== null) expect(t).toContain(reason);
      });

      it("(e) does not render the source value or the 來源 segment", () => {
        const html = render(item);
        expect(html).not.toContain("SENTINEL-SRC");
        expect(textOf(statusParagraph(item))).not.toContain("・來源");
      });

      it("(f) status line has no truncate / line-clamp, tooltip or collapsible, and keeps text-xs text-neutral-400", () => {
        const p = statusParagraph(item);
        const html = render(item);
        const cls = String(p.attrs?.class ?? "");
        expect(cls).not.toMatch(/truncate|line-clamp/);
        expect(cls).toContain("text-xs");
        expect(cls).toContain("text-neutral-400");
        expect(html).not.toMatch(/<details|<summary|title=|role="tooltip"/);
      });
    });
  }

  it("(c) with data_reason null, all four data_status values render identical status-line text", () => {
    const texts = ["fresh", "backup", "cached_stale", "unavailable"].map((s) =>
      textOf(statusParagraph(row(s, null))),
    );
    expect(new Set(texts).size).toBe(1);
    expect(texts[0]).toBe("資料狀態 " + REBALANCE_ROW_DISCLOSURE);
  });

  // Structural reinforcement only: it reads the component source to check the
  // branch text. The behavioral proof that no row-level label, badge or source
  // is rendered lives in (a), (c) and (e) above.
  it("(b) the REBALANCE branch does not call dataStatusLabel or render the badge", () => {
    const src = readFileSync(new URL("../DirectiveLedger.tsx", import.meta.url), "utf8");
    const start = src.indexOf('directive.rule_id === "REBALANCE"');
    const elseAt = src.indexOf(") : (", start);
    expect(start).toBeGreaterThan(-1);
    expect(elseAt).toBeGreaterThan(start);
    const branch = src.slice(start, elseAt);
    expect(branch).not.toContain("dataStatusLabel");
    expect(branch).not.toContain("DataMetaStatusBadge");
    expect(branch).not.toContain("directive.source");
  });

  it("Z-12: branching is by rule_id only; a non-REBALANCE row with REBALANCE-like text keeps the old line", () => {
    const item = row("fresh", null, "S2");
    item.directive.rule_summary = "REBALANCE";
    item.directive.source = "REBALANCE";
    const t = textOf(statusParagraph(item));
    expect(t).toBe("資料狀態 主要源・來源 REBALANCE");
    expect(t).not.toContain(REBALANCE_ROW_DISCLOSURE);
  });
});
