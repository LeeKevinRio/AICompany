/**
 * ADR-0049 PR-1: the cash-floor sentences are much longer than before. Every
 * surface that shows them must render the whole string and must not clip it.
 * The fixtures are long sentinels on purpose -- a wording change needs no
 * front-end diff.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { ancestorsOf, findAll, parseHtml, textOf } from "../../backtest/__tests__/htmlTree";
import type { PlaybookTodayResponse } from "../../lib/types";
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

/** A long list sentence ending in a tail marker, so a cut anywhere is visible. */
function long(tag: string): string {
  const items = Array.from({ length: 8 }, (_, i) => `ITEM-${i} -17,932 (-35.9%)`).join(", ");
  return `${tag}-HEAD ${items} ${tag}-TAIL`;
}

const WARNINGS = [long("WARN-A"), long("WARN-B")];
const SUMMARY = long("RULE-SUMMARY");

const CLIPPING = /(^|\s|:)(truncate|line-clamp-\S+|overflow(-[xy])?-(hidden|clip)|text-ellipsis|whitespace-nowrap|h-\d\S*|max-h-\S+|break-all)(\s|$)/;

describe("long cash-floor sentences on /playbook", () => {
  const overrides: Partial<PlaybookTodayResponse> = {
    mode: "normal",
    warnings: WARNINGS,
    directives: [
      {
        line: "A｜B｜C｜D｜E｜F｜G",
        directive: {
          symbol: "2330",
          batch_no: 1,
          action: "buy",
          shares: 343,
          rule_id: "R1",
          rule_summary: SUMMARY,
          data_date: "2026-10-27",
          execution_date: "2026-10-28",
          reference_price: "100",
          limit_low: null,
          limit_high: null,
          limit_note: "SENTINEL-LIMIT",
          data_status: "fresh",
          source: "SENTINEL-SRC",
          data_reason: null,
          status: "pending",
        },
      },
    ],
  };
  state.today = todayResponse(overrides);
  const root = parseHtml(
    renderToStaticMarkup(createElement(ExitReceiptStoreProvider, null, createElement(PlaybookPage))),
  );

  it.each([...WARNINGS, SUMMARY])("renders the whole string with nothing clipping it: %s", (text) => {
    const hits = findAll(root, (el) => el.tag === "p" && textOf(el) === text);
    expect(hits).toHaveLength(1);
    for (const el of [hits[0]!, ...ancestorsOf(hits[0]!)]) {
      expect(el.attrs["class"] ?? "").not.toMatch(CLIPPING);
    }
  });
});
