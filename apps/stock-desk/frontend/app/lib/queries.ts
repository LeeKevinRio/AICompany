"use client";

import type { QueryClient } from "@tanstack/react-query";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ApiError,
  ackAlertEvent,
  createAlert,
  createPosition,
  deleteAlert,
  deletePosition,
  evaluateAlertsNow,
  deleteKellyInput,
  getAdvice,
  getAlertEvents,
  getAlerts,
  getBars,
  getHealth,
  getKellyDisclosures,
  getLeverageChapter,
  getPlaybookRuleSet,
  getPlaybookToday,
  getPortfolioLimits,
  getPortfolioSummary,
  getPositions,
  getSectorMomentum,
  getSectors,
  getSettings,
  getSignals,
  importKellyBacktest,
  importPositionsCsv,
  patchAlert,
  patchPosition,
  postPlaybookConfirmRules,
  postPlaybookEmergencyExit,
  putKellyInput,
  resolveDirectorySymbol,
  runBacktest,
  searchDirectory,
  updatePosition,
  updateSettings,
} from "./api";
import { DIRECTORY_STATUS_PROBE_LIMIT, DIRECTORY_STATUS_PROBE_QUERY } from "./directorySearch";
import type { ExitReceiptSink } from "./exitReceiptStore";
import type {
  AlertRuleInput,
  AlertRulePatch,
  AppSettingsPatch,
  BacktestRequest,
  CreatePositionInput,
  KellyManualInput,
  Market,
  PlaybookConfirmRulesInput,
  PlaybookEmergencyExitResponse,
  PositionPatchInput,
  PositionsResponse,
  UpdatePositionInput,
} from "./types";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    retry: false,
    staleTime: 0,
  });
}

export function usePortfolioSummary(enabled: boolean) {
  return useQuery({
    queryKey: ["portfolio-summary"],
    queryFn: getPortfolioSummary,
    enabled,
    retry: 1,
  });
}

/** FR-8: `GET /api/portfolio/limits` — the five risk caps judged over the whole book. */
export function usePortfolioLimits(enabled: boolean) {
  return useQuery({
    queryKey: ["portfolio-limits"],
    queryFn: getPortfolioLimits,
    enabled,
    retry: 1,
  });
}

export function usePositions(enabled: boolean) {
  return useQuery({
    queryKey: ["positions"],
    queryFn: getPositions,
    enabled,
    retry: 1,
  });
}

/**
 * Query-key prefixes a position change can stale. A quantity / cost edit moves
 * market value, risk limits and (through the held flag and cost basis) the
 * per-symbol advice and leverage views, so all five prefixes are invalidated
 * together by every position mutation.
 */
export const POSITION_DEPENDENT_QUERY_KEYS = [
  "positions",
  "portfolio-summary",
  "portfolio-limits",
  "advice",
  "leverage",
] as const;

export function invalidatePositionQueries(queryClient: QueryClient): void {
  for (const key of POSITION_DEPENDENT_QUERY_KEYS) {
    void queryClient.invalidateQueries({ queryKey: [key] });
  }
}

export function useCreatePosition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CreatePositionInput) => createPosition(input),
    onSuccess: () => invalidatePositionQueries(queryClient),
  });
}

export function useUpdatePosition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: UpdatePositionInput }) =>
      updatePosition(id, input),
    onSuccess: () => invalidatePositionQueries(queryClient),
  });
}

/**
 * Inline inventory edit: `PATCH /api/positions/{id}` with only the changed
 * subset of `{quantity, avg_cost, note}`. The server's response replaces that
 * row in the cached list (server-confirmed data, not an optimistic guess) so
 * the row never flashes its old value, and every dependent query is then
 * re-fetched.
 */
export function usePatchPosition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: PositionPatchInput }) =>
      patchPosition(id, input),
    onSuccess: (saved) => {
      queryClient.setQueryData<PositionsResponse>(["positions"], (current) =>
        current
          ? { ...current, items: current.items.map((item) => (item.id === saved.id ? saved : item)) }
          : current,
      );
      invalidatePositionQueries(queryClient);
    },
  });
}

export function useDeletePosition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deletePosition(id),
    onSuccess: () => invalidatePositionQueries(queryClient),
    // A 404 means the row is already gone elsewhere: re-fetch so the list
    // catches up instead of keeping a stale row.
    onError: (error) => {
      if (error instanceof ApiError && error.status === 404) invalidatePositionQueries(queryClient);
    },
  });
}

/** `GET /api/positions/sectors` (FR-12) — a closed enumeration, so a longer `staleTime` is safe. */
export function useSectors(enabled: boolean) {
  return useQuery({
    queryKey: ["sectors"],
    queryFn: getSectors,
    enabled,
    retry: 1,
    staleTime: 5 * 60 * 1000,
  });
}

/**
 * `GET /api/sectors/momentum` (ADR-0012 D-10) — the homepage 族群動能排行 card
 * (第四波). Independent query key from every portfolio query: this card has
 * no positions dependency of its own beyond the read-only `held` flags the
 * backend already resolves server-side (C-34), so no positions mutation here
 * invalidates it.
 */
export function useSectorMomentum(enabled: boolean) {
  return useQuery({
    queryKey: ["sector-momentum"],
    queryFn: () => getSectorMomentum("TW"),
    enabled,
    retry: 1,
  });
}

export function useImportPositionsCsv() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => importPositionsCsv(file),
    onSuccess: () => invalidatePositionQueries(queryClient),
  });
}

/* --- M7: signals / advice / leverage / backtest / settings / alerts ----- */

export function useSignals(symbol: string, market: Market, enabled: boolean) {
  return useQuery({
    queryKey: ["signals", symbol, market],
    queryFn: () => getSignals(symbol, market),
    enabled: enabled && symbol.length > 0,
    retry: 1,
  });
}

export function useBars(symbol: string, market: Market, enabled: boolean) {
  return useQuery({
    queryKey: ["bars", symbol, market],
    queryFn: () => getBars(symbol, market),
    enabled: enabled && symbol.length > 0,
    retry: 1,
  });
}

export function useAdvice(symbol: string, market: Market, enabled: boolean) {
  return useQuery({
    queryKey: ["advice", symbol, market],
    queryFn: () => getAdvice(symbol, market),
    enabled: enabled && symbol.length > 0,
    retry: 1,
  });
}

export function useLeverageChapter(symbol: string, market: Market, enabled: boolean) {
  return useQuery({
    queryKey: ["leverage", symbol, market],
    queryFn: () => getLeverageChapter(symbol, market),
    enabled: enabled && symbol.length > 0,
    // A symbol with no matching position is an expected 404, not a transient fault. The stock page
    // only enables this query for held symbols (F-8), so 404 is now the rare fallback-path case.
    retry: false,
  });
}

export function useRunBacktest() {
  return useMutation({
    mutationFn: (input: BacktestRequest) => runBacktest(input),
  });
}

export function useSettings(enabled: boolean) {
  return useQuery({
    queryKey: ["settings"],
    queryFn: getSettings,
    enabled,
    retry: 1,
  });
}

export function useUpdateSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AppSettingsPatch) => updateSettings(input),
    onSuccess: (data) => {
      queryClient.setQueryData(["settings"], data);
      // Risk budget and net worth feed evaluate_book_limits directly; without this
      // the overview gauge only stays correct because a route change remounts it.
      void queryClient.invalidateQueries({ queryKey: ["portfolio-limits"] });
      void queryClient.invalidateQueries({ queryKey: ["portfolio-summary"] });
      // ADR-0032: the advice, limits and Kelly screens say whether a section is
      // on its defaults; an overwrite must not leave them saying so.
      void queryClient.invalidateQueries({ queryKey: ["advice"] });
      void queryClient.invalidateQueries({ queryKey: ["kelly-disclosures"] });
    },
  });
}

export function useAlerts(enabled: boolean) {
  return useQuery({
    queryKey: ["alerts"],
    queryFn: () => getAlerts(),
    enabled,
    retry: 1,
  });
}

export function useEvaluateAlertsNow() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: evaluateAlertsNow,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alert-events"] });
    },
  });
}

export function useCreateAlert() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AlertRuleInput) => createAlert(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useUpdateAlert() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: AlertRulePatch }) => patchAlert(id, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useDeleteAlert() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteAlert(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alerts"] });
    },
  });
}

export function useAlertEvents(unacknowledged: boolean | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ["alert-events", unacknowledged ?? "all"],
    queryFn: () => getAlertEvents(unacknowledged),
    enabled,
    retry: 1,
  });
}

export function useAckAlertEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => ackAlertEvent(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["alert-events"] });
    },
  });
}

/* --- Security directory (FR-3/4/6/7) ------------------------------------ */

/**
 * NavBar combobox candidates (FR-4). `q` is the already-debounced query —
 * the debounce itself lives in `directorySearch.ts`'s `createDebouncer`, not
 * here, so this hook stays a thin, ordinary query. `retry: false` because a
 * failed search should fall back to the plain symbol-direct path (FR-7)
 * immediately, not spin retrying while the user keeps typing.
 */
export function useDirectorySearch(q: string, enabled: boolean) {
  return useQuery({
    queryKey: ["directory-search", q],
    queryFn: () => searchDirectory(q),
    enabled: enabled && q.length > 0,
    retry: false,
  });
}

/**
 * 設定頁「證券目錄」說明區塊(work/機會清單.md D1,2026-08-10 派工單)用的同步
 * 狀態——沒有專用端點,借用 `searchDirectory` 帶一個探測用 query/limit(見
 * `directorySearch.ts` 的常數註解),只讀回應的 `directory_synced`/`as_of`。
 * 獨立的 query key,不與 NavBar 的 `["directory-search", q]` 共用,因為這裡的
 * `q` 是探測值而非使用者輸入。
 */
export function useDirectoryStatus() {
  return useQuery({
    queryKey: ["directory-status"],
    queryFn: () => searchDirectory(DIRECTORY_STATUS_PROBE_QUERY, DIRECTORY_STATUS_PROBE_LIMIT),
    retry: false,
  });
}

/**
 * One symbol's directory entry (FR-2/FR-6), used by both the individual
 * position page's title and — fanned out via `useDirectoryNames` below —
 * the positions table. Shares the `["directory-resolve", symbol]` cache key
 * with that hook so the two surfaces never issue duplicate requests for the
 * same symbol. `data` is `null` (not an error) on a directory miss —
 * `resolveDirectorySymbol` turns both the backend's `found: false` body and a
 * legacy 404 into that.
 */
export function useDirectoryResolve(symbol: string, enabled: boolean) {
  return useQuery({
    queryKey: ["directory-resolve", symbol],
    queryFn: () => resolveDirectorySymbol(symbol),
    enabled: enabled && symbol.length > 0,
    retry: false,
    staleTime: 5 * 60 * 1000,
  });
}

/**
 * Batches per-row company-name lookups for `PositionsTable` (FR-6/AC-14).
 * The backend contract (`app/api/directory.py`) only exposes a single-symbol
 * `resolve` endpoint, no batch form — rather than add an unverified batch
 * endpoint, this fans out one `resolve` per *unique* symbol via
 * `useQueries`, relying on react-query's cache (shared key with
 * `useDirectoryResolve`) to dedupe against the individual position page and
 * across re-renders. Returns only confirmed hits; a miss or a still-loading
 * row is simply absent from the map, so callers render "symbol only" for
 * both without needing to distinguish them (FR-7 fallback is the same
 * either way).
 */
/* --- 排程台 / Playbook (app/api/playbook.py) ----------------------------- */

/**
 * `GET /api/playbook/today` — the single query the whole `/playbook` page is
 * built on (mode badge, ledger, snapshot, settlement all come from this one
 * response). `retry: 1` matches this app's other single-resource queries.
 *
 * Only the page passes `enabled: true`. A child that mounts after the data has
 * arrived passes `false`: with no `staleTime`, an enabled observer would refetch
 * on mount, and the second response no longer carries the settlement results.
 */
export function usePlaybookToday(enabled: boolean) {
  return useQuery({
    queryKey: ["playbook-today"],
    queryFn: getPlaybookToday,
    enabled,
    retry: 1,
  });
}

/**
 * `GET /api/playbook/rule-set` — the thresholds the 確認規則集 block renders and
 * the authorship record it acts on. A separate query from `playbook-today`
 * because it is read-only and only the blocked state needs it (`enabled`).
 */
export function usePlaybookRuleSet(enabled: boolean) {
  return useQuery({
    queryKey: ["playbook-rule-set"],
    queryFn: getPlaybookRuleSet,
    enabled,
    retry: 1,
  });
}

/**
 * `POST /api/playbook/confirm-rules`. Invalidates `playbook-today` on success —
 * the confirmation is what lifts the 歸屬語情境 1 block, so the mode badge,
 * 歸屬語 and ledger all change with it — and `playbook-rule-set`, whose
 * authorship fields the response just moved.
 */
export function useConfirmPlaybookRules() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: PlaybookConfirmRulesInput) => postPlaybookConfirmRules(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["playbook-today"] });
      void queryClient.invalidateQueries({ queryKey: ["playbook-rule-set"] });
    },
  });
}

/**
 * Mutation options for `POST /api/playbook/emergency-exit`, split out of the
 * hook so the behaviour can be exercised against a plain `MutationObserver` in
 * the node test environment (no React, no jsdom).
 *
 * `onSuccess` (hook level) records the accepted response in the receipt store
 * (風控 2026-11-01 FE-2). Hook-level callbacks belong to the *mutation*, not to
 * an observer, so they run even if `/playbook` has unmounted by the time the
 * response lands — say the user pressed 返回 while the request was in flight.
 * The mutate-level `onSuccess` of the page's observer would not run then
 * (TanStack skips mutate callbacks once the observer has no listener). The
 * closure captures only the Providers-scope store, which outlives the page, so
 * the receipt is never lost; a page that mounts later reads it from the store.
 * Dialog closing stays a page concern and is done by the page's own
 * mutate-level callback.
 *
 * `onSettled` runs for success and failure alike (FR-8a, 風控 必改項 11): the
 * status bar must reflect the backend's real mode after *any* ending, because
 * a 5xx may sit on either side of the write. It does two things, in this order
 * (FE-C13, tech-architect Q14):
 *
 * 1. `cancelQueries` — `invalidateQueries` only cancels an in-flight request
 *    when the query already holds data. During the first load there is no
 *    data, the refetch is folded into the request already in flight, and that
 *    request (sent before the exit, carrying the pre-exit `normal` mode) would
 *    be applied when it lands (AC-55). Cancelling first reverts the query to
 *    its pre-fetch state without dispatching an error, so the skeleton stays.
 * 2. `invalidateQueries` — starts the fresh request.
 *
 * Neither is awaited, and the callbacks return nothing: hook-level callbacks
 * are awaited before the mutation resolves, so returning either promise would
 * hold 「送出中」 until `/today` answered.
 */
export function emergencyExitMutationOptions(queryClient: QueryClient, receipts: ExitReceiptSink) {
  return {
    mutationFn: () => postPlaybookEmergencyExit(),
    // 風控 2026-11-01 FE-R1 (VETO on the default): this mutation, and only this one,
    // never waits for the browser to report 「online」. With the default
    // `'online'`, an offline press of 確認送出 leaves the mutation `pending` +
    // `isPaused` -- the button says 「送出中…」 while nothing has been sent, 取消
    // and Esc are locked, and when the connection returns TanStack sends the
    // request by itself, possibly after the user left the page or after the
    // Taipei midnight, i.e. an irreversible confirmation carrying stale facts
    // (R-5) and a deferred, queued submit (VETO-4). `'always'` sends now; offline
    // that fails at once and the NB-6 panel shows, which the user can retry.
    // Set here and not in `providers.tsx` / `defaultOptions` /
    // `setMutationDefaults` (FE-C1: the `QueryClient` literal stays untouched).
    // Deliberately no `retry` (it passes through the tab-focus gate and can pause
    // too) and no `scope` (it queues): both are deferred submits.
    networkMode: "always" as const,
    onSuccess: (response: PlaybookEmergencyExitResponse): void => {
      // The ONLY thing this callback does (ADR-0037 補充一 FE-C4(a)): synchronous,
      // returns nothing, and nothing catches what `accept()` throws. TanStack awaits
      // this callback with no try/catch around it (`mutation.ts:246`), so an
      // exception here ends the mutation in `error` -- the NB-6 panel shows, the
      // dialog stays open, and re-sending is answered by N-166 with the full
      // restatement (S1). That is the point (INV-1): a `success` status always means
      // the receipt is in the store, so 「2xx arrived, dialog closed, no banner」
      // cannot happen. Swallowing the exception here would produce exactly that
      // (風控 FE-R3). `accept()` itself commits the snapshot first and isolates
      // subscriber exceptions, so only a failure *before* the commit can get out.
      // It touches no UI state: closing the dialog and releasing the lock are the
      // page's mutate-level callbacks.
      receipts.accept(response);
    },
    onSettled: (): void => {
      void queryClient.cancelQueries({ queryKey: ["playbook-today"] });
      void queryClient.invalidateQueries({ queryKey: ["playbook-today"] });
    },
  };
}

/**
 * `POST /api/playbook/emergency-exit`. The receipt (橫幅) is *not* derived from
 * this mutation's state: `reset()`, the next `mutate()` and observer unmount
 * all drop `mutation.data`, so the receipt lives in the Providers-scope store
 * (`exitReceiptStore.ts`, VETO-1). The caller passes the store's narrow sink; this
 * module imports no context and no page code. Call this hook once, at page
 * level, so the observer outlives every `/today` state (VETO-2).
 */
export function useEmergencyExit(receipts: ExitReceiptSink) {
  const queryClient = useQueryClient();
  return useMutation(emergencyExitMutationOptions(queryClient, receipts));
}

/* --- Kelly input (ADR-0006 D-8, C5, app/api/kelly.py) -------------------- */

/**
 * `GET /api/kelly-inputs/{symbol}/disclosures` — one instrument's Kelly
 * screen. Keyed on `(symbol, market)` like every other per-instrument query
 * here (`useAdvice`, `useLeverageChapter`, …), so switching the symbol picker
 * in `KellyInputsSection` cannot render a stale symbol's disclosures under a
 * new one's heading.
 */
export function useKellyDisclosures(symbol: string, market: Market, enabled: boolean) {
  return useQuery({
    queryKey: ["kelly-disclosures", symbol, market],
    queryFn: () => getKellyDisclosures(symbol, market),
    enabled: enabled && symbol.length > 0,
    retry: 1,
  });
}

/**
 * `PUT /api/kelly-inputs/{symbol}` — writes a hand-entered pair. Invalidates
 * only this row's own disclosures query: a Kelly input never feeds the
 * portfolio-wide summary/limits queries the way `RiskBudget` settings do (cap
 * 5 reads the stored row directly on each advice/portfolio-limits call, not
 * through react-query's cache), so there is nothing else to invalidate.
 */
export function useUpdateKellyInput() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      symbol,
      market,
      input,
    }: {
      symbol: string;
      market: Market;
      input: KellyManualInput;
    }) => putKellyInput(symbol, market, input),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["kelly-disclosures", variables.symbol, variables.market],
      });
    },
  });
}

/** `DELETE /api/kelly-inputs/{symbol}` — removes the input row (the attempt log is untouched, 約束 35). */
export function useDeleteKellyInput() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ symbol, market }: { symbol: string; market: Market }) =>
      deleteKellyInput(symbol, market),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["kelly-disclosures", variables.symbol, variables.market],
      });
    },
  });
}

/**
 * `POST /api/kelly-inputs/{symbol}/import-backtest` — 條件 74: this hook's
 * `mutate` may only ever be called from `KellyImportDialog`'s confirm
 * handler. See that component's doc comment and `callSiteGuard.test.ts` for
 * the enforcement.
 */
export function useImportKellyBacktest() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      symbol,
      market,
      body,
    }: {
      symbol: string;
      market: Market;
      body: BacktestRequest;
    }) => importKellyBacktest(symbol, market, body),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({
        queryKey: ["kelly-disclosures", variables.symbol, variables.market],
      });
    },
  });
}

export function useDirectoryNames(symbols: string[]): Record<string, string> {
  const uniqueSymbols = Array.from(new Set(symbols));
  const results = useQueries({
    queries: uniqueSymbols.map((symbol) => ({
      queryKey: ["directory-resolve", symbol],
      queryFn: () => resolveDirectorySymbol(symbol),
      retry: false,
      staleTime: 5 * 60 * 1000,
    })),
  });
  const names: Record<string, string> = {};
  uniqueSymbols.forEach((symbol, index) => {
    const entry = results[index]?.data;
    if (entry) names[symbol] = entry.name;
  });
  return names;
}
