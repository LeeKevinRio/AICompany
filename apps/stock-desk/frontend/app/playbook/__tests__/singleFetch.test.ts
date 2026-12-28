/**
 * Opening `/playbook` asks `GET /api/playbook/today` exactly once.
 *
 * Every GET settles orders, and only the response of that run carries the
 * settlement results, so a second request on open replaces them on screen.
 *
 * The project has no jsdom, so no effects run here. Instead the options the
 * real page and the real `PendingExitBlock` hand to `useQuery` are recorded
 * from a static render, then replayed on real `QueryObserver`s in mount order
 * (page first, block once the data has arrived) with the real query function
 * and a counting `fetch`. The browser-level check belongs to the E2E pass.
 */

import { readdirSync, readFileSync } from "node:fs";
import { focusManager, QueryClient, QueryClientProvider, QueryObserver } from "@tanstack/react-query";
import type { QueryObserverOptions } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ExitReceiptStoreProvider } from "../../lib/exitReceiptContext";
import type { PlaybookPendingExitBlock, PlaybookTodayResponse } from "../../lib/types";
import PlaybookPage from "../page";
import { PendingExitBlock } from "../PendingExitBlock";
import { todayResponse } from "./pageFixtures";

const recorded = vi.hoisted(() => ({ options: [] as unknown[] }));

vi.mock("@tanstack/react-query", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-query")>();
  return {
    ...actual,
    useQuery: (...args: Parameters<typeof actual.useQuery>) => {
      recorded.options.push(args[0]);
      return actual.useQuery(...args);
    },
  };
});

type Options = QueryObserverOptions<PlaybookTodayResponse>;

function pendingBlock(title: string): PlaybookPendingExitBlock {
  return {
    title,
    lead_template: "SENTINEL-LEAD {read_at}",
    sections: [
      {
        kind: "current",
        label: null,
        lead: "SENTINEL-SECTION",
        rows: [
          {
            symbol: "SENTINEL",
            batch_no: 1,
            text: "SENTINEL-ROW",
            notes: [],
            entry_before_exit_note: null,
          },
        ],
      },
    ],
    closing_notes: [],
  } as unknown as PlaybookPendingExitBlock;
}

function render(client: QueryClient, element: ReactElement): string {
  return renderToStaticMarkup(
    createElement(QueryClientProvider, { client }, createElement(ExitReceiptStoreProvider, null, element)),
  );
}

/** The `playbook-today` options of the page and of the block, in render order. */
function recordOptions(): [Options, Options] {
  const seeded = new QueryClient();
  seeded.setQueryData(["playbook-today"], todayResponse());
  recorded.options.length = 0;
  render(seeded, createElement(PlaybookPage));
  const found = (recorded.options as Options[]).filter((o) => o.queryKey?.[0] === "playbook-today");
  seeded.clear();
  expect(found).toHaveLength(2);
  return [found[0]!, found[1]!];
}

let client: QueryClient;
let requests: string[];
const cleanups: Array<() => void> = [];

beforeEach(() => {
  requests = [];
  vi.stubGlobal("fetch", async (url: string) => {
    requests.push(url);
    const n = requests.length;
    return new Response(
      JSON.stringify(
        todayResponse({
          mode_reason: `SENTINEL-RESPONSE-${n}`,
          pending_exit_block: pendingBlock(`SENTINEL-TITLE-${n}`),
        }),
      ),
    );
  });
  client = new QueryClient();
  client.mount(); // wires focus events to the cache, as the provider does
});

afterEach(() => {
  cleanups.splice(0).forEach((c) => c());
  client.unmount();
  client.clear();
  focusManager.setFocused(undefined);
  vi.unstubAllGlobals();
});

function subscribe(options: Options): QueryObserver<PlaybookTodayResponse> {
  const observer = new QueryObserver<PlaybookTodayResponse>(client, options);
  cleanups.push(observer.subscribe(() => {}));
  return observer;
}

const idle = () => vi.waitFor(() => expect(client.isFetching()).toBe(0));

/** Page mounts, its data arrives, then the block mounts. */
async function openPage(): Promise<QueryObserver<PlaybookTodayResponse>> {
  const [pageOptions, blockOptions] = recordOptions();
  subscribe(pageOptions);
  await idle();
  const block = subscribe(blockOptions);
  await idle();
  return block;
}

const todayRequests = () => requests.filter((u) => u.endsWith("/api/playbook/today"));

describe("/playbook requests today's data once on open", () => {
  it("mounting the block after the first response sends nothing and keeps that response", async () => {
    const block = await openPage();
    expect(todayRequests()).toHaveLength(1);
    expect(requests).toHaveLength(1);
    expect(block.getCurrentResult().data?.mode_reason).toBe("SENTINEL-RESPONSE-1");
  });

  it("the block alone never fetches, and renders nothing without cached data", async () => {
    expect(render(client, createElement(PendingExitBlock))).toBe("");
    subscribe(recordOptions()[1]);
    await idle();
    expect(requests).toHaveLength(0);
  });

  it("invalidation (exit, rule confirmation) still updates the block", async () => {
    const block = await openPage();
    expect(render(client, createElement(PendingExitBlock))).toContain("SENTINEL-TITLE-1");

    await client.invalidateQueries({ queryKey: ["playbook-today"] });

    expect(todayRequests()).toHaveLength(2);
    expect(block.getCurrentResult().data?.mode_reason).toBe("SENTINEL-RESPONSE-2");
    const markup = render(client, createElement(PendingExitBlock));
    expect(markup).toContain("SENTINEL-TITLE-2");
    expect(markup).not.toContain("SENTINEL-TITLE-1");
  });

  it("returning to the tab still refetches (expected remainder, left to the backend fix)", async () => {
    const block = await openPage();
    expect(todayRequests()).toHaveLength(1);

    focusManager.setFocused(false);
    focusManager.setFocused(true);
    // The cache reacts to focus asynchronously, so wait for the request itself.
    await vi.waitFor(() => expect(todayRequests()).toHaveLength(2));
    await idle();

    expect(block.getCurrentResult().data?.mode_reason).toBe("SENTINEL-RESPONSE-2");
  });
});

describe("only the page owns the request (source)", () => {
  /** Every product source under `app/playbook`, tests excluded, comments stripped. */
  function sources(dir: URL): string[] {
    return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
      if (entry.isDirectory()) {
        return entry.name === "__tests__" ? [] : sources(new URL(`${entry.name}/`, dir));
      }
      if (!/\.tsx?$/.test(entry.name)) return [];
      const text = readFileSync(new URL(entry.name, dir), "utf8");
      return [text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "")];
    });
  }

  it("app/playbook calls usePlaybookToday(true) exactly once", () => {
    const calls = sources(new URL("../", import.meta.url)).flatMap(
      (code) => code.match(/usePlaybookToday\(\s*true\s*\)/g) ?? [],
    );
    expect(calls).toHaveLength(1);
  });
});
