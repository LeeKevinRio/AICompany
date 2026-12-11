/**
 * RC-1655' point 5: the 帳冊 row shows a Chinese label after "資料狀態".
 * Assertions are scoped to the single <p> that contains "資料狀態", never the
 * whole row, so `rule_summary` and other notes cannot cause a false verdict.
 */
import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { findAll, parseHtml, textOf } from "../../backtest/__tests__/htmlTree";
import type { PlaybookDirectiveLine } from "../../lib/types";
import { DirectiveLedger } from "../DirectiveLedger";

// Verbatim from apps/stock-desk/backend/app/data/service.py MIXED_SOURCES_REASON
// (the only backend text read for this test), `{sources}` filled.
const MIXED_SOURCES_REASON =
  "這段日線資料由多個來源拼接（twse、tpex），每筆保留原本的來源；" +
  "不同來源的價格處理方式可能不同，接合處的數值可能出現落差。";

function row(dataStatus: string, reason: string | null): PlaybookDirectiveLine {
  return {
    line: "賣出｜100 股｜規則 S2｜x｜依據資料日 2026-11-03｜預定執行日 2026-11-04｜參考價 10",
    directive: {
      symbol: "2330",
      batch_no: null,
      action: "sell",
      shares: 100,
      rule_id: "S2",
      rule_summary: "SENTINEL-SUMMARY",
      data_date: "2026-11-03",
      execution_date: "2026-11-04",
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

function statusParagraph(item: PlaybookDirectiveLine): string {
  const html = renderToStaticMarkup(
    createElement(DirectiveLedger, { directives: [item], dataDate: "2026-11-03", noDirectiveNote: null }),
  );
  const matches = findAll(parseHtml(html), (el) => el.tag === "p" && textOf(el).includes("資料狀態"));
  expect(matches).toHaveLength(1);
  return textOf(matches[0] as NonNullable<(typeof matches)[number]>);
}

const RAW_WORDS = /\b(fresh|backup|cached_stale|unavailable)\b/;

describe("DirectiveLedger 資料狀態 line (RC-1655')", () => {
  it("fresh renders 主要源 with source", () => {
    const t = statusParagraph(row("fresh", null));
    expect(t).toContain("資料狀態 主要源・來源 SENTINEL-SRC");
    expect(t).not.toMatch(RAW_WORDS);
    expect(t).not.toContain("「");
  });

  it("backup renders 備援源 and keeps the badge reason", () => {
    const reason = "SENTINEL-BACKUP-REASON";
    const t = statusParagraph(row("backup", reason));
    expect(t).toContain("資料狀態 備援源・來源 SENTINEL-SRC");
    expect(t).toContain(reason);
    expect(t).not.toMatch(RAW_WORDS);
  });

  it("cached_stale renders 快取資料 and keeps the badge reason", () => {
    const reason = "SENTINEL-STALE-REASON";
    const t = statusParagraph(row("cached_stale", reason));
    expect(t).toContain("資料狀態 快取資料・來源 SENTINEL-SRC");
    expect(t).toContain(reason);
    expect(t).not.toMatch(RAW_WORDS);
  });

  it("fresh with MIXED_SOURCES_REASON shows both the label and the full sentence", () => {
    const t = statusParagraph(row("fresh", MIXED_SOURCES_REASON));
    expect(t).toContain("資料狀態 主要源");
    expect(t).toContain("來源 SENTINEL-SRC");
    expect(t).toContain(MIXED_SOURCES_REASON);
    expect(t).not.toMatch(RAW_WORDS);
  });

  it("unknown value foo is printed as is", () => {
    const t = statusParagraph(row("foo", null));
    expect(t).toContain("資料狀態 foo・來源 SENTINEL-SRC");
  });

  it("MIXED_SOURCES_REASON copy equals the backend constant", () => {
    const src = readFileSync(
      new URL("../../../../backend/app/data/service.py", import.meta.url),
      "utf8",
    );
    const block = /MIXED_SOURCES_REASON = \(\n([\s\S]*?)\n\)/.exec(src);
    expect(block).not.toBeNull();
    const joined = [...(block?.[1] ?? "").matchAll(/"([^"]*)"/g)].map((m) => m[1]).join("");
    expect(joined.replace("{sources}", "twse、tpex")).toBe(MIXED_SOURCES_REASON);
  });
});
