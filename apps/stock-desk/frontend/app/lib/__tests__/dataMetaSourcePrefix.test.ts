import { describe, expect, it } from "vitest";
import { shouldShowDataSourcePrefix } from "../dataMetaSourcePrefix";

describe("shouldShowDataSourcePrefix (RC-1630 / RC-1634)", () => {
  const rows: Array<[string, string, boolean]> = [
    ["none", "unavailable", false],
    ["none", "fresh", true],
    ["none", "backup", true],
    ["none", "cached_stale", true],
    ["twse", "unavailable", true],
    ["twse", "fresh", true],
    ["yfinance", "unavailable", true],
    ["yfinance", "fresh", true],
  ];
  it.each(rows)("source=%s status=%s -> show=%s", (source, status, expected) => {
    expect(shouldShowDataSourcePrefix(source, status)).toBe(expected);
  });
});
