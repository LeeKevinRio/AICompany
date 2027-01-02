/**
 * ADR-0051 TB-10 (front end): the block shows exactly the backend's strings, in
 * the order heading, notes, rows, undated_note, undated_rows.
 */
import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { PlaybookRecentSettlementsBlock } from "../../lib/types";
import { RecentSettlementsBlock } from "../RecentSettlementsBlock";
import {
  DATED_ROW,
  EMPTY_NOTE,
  HEADING,
  ONLY_UNDATED_NOTE,
  PERIOD_NOTE,
  recentBlock,
  STANDING_NOTES,
  UNAVAILABLE_NOTE,
  UNDATED_NOTE,
  UNDATED_ROW,
} from "./recentSettlementFixtures";

function render(block: PlaybookRecentSettlementsBlock | undefined): string {
  return renderToStaticMarkup(createElement(RecentSettlementsBlock, { block }));
}

/** Text of every heading and paragraph, in document order, inline spans removed. */
function texts(markup: string): string[] {
  return [...markup.matchAll(/<(h2|p)\b[^>]*>(.*?)<\/\1>/g)].map((m) =>
    m[2]!.replace(/<[^>]+>/g, ""),
  );
}

/** The whole visible text, so nothing outside a heading or paragraph slips by. */
const visible = (markup: string) => markup.replace(/<[^>]+>/g, "");

function expected(block: PlaybookRecentSettlementsBlock): string[] {
  return [
    block.heading,
    ...block.notes,
    ...block.rows.flatMap((row) => [row.text, ...row.notes]),
    ...(block.undated_note === null ? [] : [block.undated_note]),
    ...block.undated_rows.flatMap((row) => [row.text, ...row.notes]),
  ];
}

const CASES: [string, PlaybookRecentSettlementsBlock][] = [
  ["listed", recentBlock()],
  [
    "unavailable",
    recentBlock({ state: "unavailable", notes: [UNAVAILABLE_NOTE, ...STANDING_NOTES], rows: [] }),
  ],
  [
    "empty",
    recentBlock({ state: "empty", notes: [PERIOD_NOTE, EMPTY_NOTE, ...STANDING_NOTES], rows: [] }),
  ],
  [
    "only undated rows",
    recentBlock({
      notes: [PERIOD_NOTE, ONLY_UNDATED_NOTE, ...STANDING_NOTES],
      rows: [],
      undated_note: UNDATED_NOTE,
      undated_rows: [UNDATED_ROW],
    }),
  ],
  [
    "dated and undated rows",
    recentBlock({ undated_note: UNDATED_NOTE, undated_rows: [UNDATED_ROW] }),
  ],
];

describe("recent settlements block (ADR-0051)", () => {
  it.each(CASES)("%s: exactly the backend's strings, in order", (_name, block) => {
    const markup = render(block);
    expect(texts(markup)).toEqual(expected(block));
    expect(visible(markup)).toBe(expected(block).join(""));
  });

  it("keeps the order the backend sent the rows in and lists every one", () => {
    const rows = Array.from({ length: 40 }, (_, i) => ({
      ...DATED_ROW,
      directive_id: 100 - i,
      text: `${DATED_ROW.text}${i}`,
    }));
    const block = recentBlock({ rows });
    expect(texts(render(block))).toEqual(expected(block));
  });

  it("does not build any wording from the other fields", () => {
    const changed = {
      ...DATED_ROW,
      kind: "unclassified" as const,
      status: "missed" as const,
      symbol: "9999",
      rule_id: "X9",
    };
    expect(render(recentBlock({ rows: [changed] }))).toBe(render(recentBlock()));
  });

  it("keeps ISO dates on one line", () => {
    expect(render(recentBlock())).toContain('<span class="whitespace-nowrap">2026-12-29</span>');
  });

  it("is text-sm neutral-200, never collapsed, truncated, hidden or a tooltip", () => {
    const markup = render(recentBlock({ undated_note: UNDATED_NOTE, undated_rows: [UNDATED_ROW] }));
    expect(markup).toMatch(/text-sm text-neutral-200/);
    expect(markup).not.toMatch(
      /<details|<button|title=|aria-hidden|hidden|sr-only|truncate|line-clamp|overflow-|max-h-|text-xs|text-neutral-[3-9]00/,
    );
    expect(markup).toContain(`>${HEADING}</h2>`);
  });

  it("renders nothing when an older backend does not send the field", () => {
    expect(render(undefined)).toBe("");
  });

  it("carries no wording of its own", () => {
    const code = readFileSync(new URL("../RecentSettlementsBlock.tsx", import.meta.url), "utf8")
      .replace(/\/\*[\s\S]*?\*\//g, "");
    expect(code).not.toMatch(/[\u3000-\u9fff\uff00-\uffef]/);
  });
});
