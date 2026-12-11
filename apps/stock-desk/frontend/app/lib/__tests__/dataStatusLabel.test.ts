import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { dataStatusLabel } from "../dataStatusLabel";

// RC-1671-L is re-read from the risk ruling transcript so the literals cannot drift.
const RULING = new URL(
  "../../../../../../work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md",
  import.meta.url,
);

function readLTable(): Array<[string, string]> {
  const text = readFileSync(RULING, "utf8");
  const start = text.indexOf("**RC-1671-L 狀態標籤共同字面表**");
  const end = text.indexOf("**RC-1671-L2", start);
  expect(start).toBeGreaterThanOrEqual(0);
  expect(end).toBeGreaterThan(start);
  const rows: Array<[string, string]> = [];
  for (const row of text.slice(start, end).split("\n")) {
    const m = /^\|\s*([a-z_]+)\s*\|\s*([^|]+?)\s*\|$/.exec(row);
    if (m && m[1] !== undefined && m[2] !== undefined) rows.push([m[1], m[2]]);
  }
  return rows;
}

describe("dataStatusLabel (RC-1655' / RC-1671-L)", () => {
  it("matches the L table of the ruling, exactly four rows", () => {
    const table = readLTable();
    expect(table).toHaveLength(4);
    expect(table).toEqual([
      ["fresh", "主要源"],
      ["backup", "備援源"],
      ["cached_stale", "快取資料"],
      ["unavailable", "資料不足"],
    ]);
  });

  it.each(readLTable())("maps %s to %s", (status, label) => {
    expect(dataStatusLabel(status)).toBe(label);
  });

  it.each([["insufficient_data"], ["foo"], [""], ["constructor"], ["toString"]])(
    "returns %j unchanged",
    (value) => {
      expect(dataStatusLabel(value)).toBe(value);
    },
  );

  it("no label contains forbidden wording", () => {
    for (const [status] of readLTable()) {
      expect(dataStatusLabel(status)).not.toMatch(/[、]|即時|最新|今日|已更新/);
    }
  });
});
