/**
 * Shared fixtures for the F-1 (ADR-delta 5.1 unusable column) tests and the
 * decision-card whole-card baseline snapshots (F-T8, RC-874). Plain data
 * builders only; no assertions live here.
 */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type {
  AdviceCard,
  AdviceResponse,
  Bar,
  BarsResponse,
  CardAction,
  DataMeta,
  DirectionWeight,
  LimitCheck,
  MatchedRule,
  PositionsResponse,
} from "../../../lib/types";

export const META: DataMeta = {
  status: "fresh",
  source: "twse",
  staleness_minutes: 5,
  is_within_ttl: null,
  bar_count: 100,
  first_bar_date: "2026-01-01",
  last_bar_date: "2026-04-12",
  trading_days_behind: null,
  reason: null,
};

export function goodBars(): Bar[] {
  return Array.from({ length: 100 }, (_, i) => ({
    date: `2026-0${1 + Math.floor(i / 28)}-${String(1 + (i % 28)).padStart(2, "0")}`,
    open: "900",
    high: "930",
    low: "890",
    close: String(900 + (i % 9) * 2),
    volume: 1000,
    currency: "TWD",
    source: "twse",
  }));
}

/** One bar with close = 0: `evaluateDailyBarsUsability` judges this "unusable". */
export function badBars(): Bar[] {
  return goodBars().map((b, i) => (i === 40 ? { ...b, close: "0" } : b));
}

export const LIMIT_IDS = [
  "single_position_weight",
  "sector_weight",
  "gross_exposure",
  "per_trade_loss",
  "kelly_fraction",
] as const;

const LIMIT_NAMES: Record<(typeof LIMIT_IDS)[number], string> = {
  single_position_weight: "單一標的佔比上限",
  sector_weight: "單一產業佔比上限",
  gross_exposure: "總曝險上限",
  per_trade_loss: "單筆最大可承受虧損",
  kelly_fraction: "分數 Kelly 部位上限",
};

/** Five caps, all "passed", with the backend's fixed ids and 1-based indexes. */
export function makeLimits(): LimitCheck[] {
  return LIMIT_IDS.map((id, i) => ({
    index: i + 1,
    id,
    name: LIMIT_NAMES[id],
    status: "passed" as const,
    detail: `第 ${i + 1} 條檢查通過的說明。`,
    observed: 0.05,
    threshold: 0.2,
  }));
}

function rule(id: string, name: string, action: string, weight: number): MatchedRule {
  return {
    id,
    name,
    action,
    weight,
    weight_meaning: "權重為規則優先序，非機率、勝率或預期報酬",
    explanation: `${name}的說明。`,
    invalidation: `${name}的失效條件。`,
  };
}

const BASE_DISCLAIMER =
  "依固定規則產生的操作參考，規則與價位未經歷史驗證；可能有誤，照做也可能虧損，是否採用由你決定。日線收盤資料，非即時。";

export interface CardSpec {
  action: CardAction;
  aggregated: CardAction | null;
  blocked?: string | null;
  rules: MatchedRule[];
  directions: DirectionWeight[];
  evaluation?: AdviceCard["evaluation"];
  withRange?: boolean;
}

export function makeCard(spec: CardSpec): AdviceCard {
  return {
    symbol: "2330",
    action: spec.action,
    quantity_range: spec.withRange
      ? {
          min_shares: 500,
          max_shares: 1000,
          restores_compliance: true,
          basis: "以「單一標的佔比上限」為最小可用額度換算，最多可再買進 1000 股。",
        }
      : null,
    matched_rules: spec.rules,
    counterarguments: ["近期量能不足，趨勢可能不延續。"],
    invalidation_conditions: spec.rules.map((r) => r.invalidation ?? "").filter((t) => t !== ""),
    confidence: "medium",
    confidence_meaning: "信心等級反映規則一致性與資料完整度，非勝率或機率",
    rules_version: "1.0.2",
    as_of: "2026-04-12T09:00:00+08:00",
    observation_window: { start: "2025-05-01", end: "2026-04-12", bars: 300 },
    disclaimer: BASE_DISCLAIMER,
    limits_check: makeLimits(),
    action_weights: [],
    direction_weights: spec.directions,
    has_conflict: false,
    aggregated_action: spec.aggregated,
    blocked_action: spec.blocked ?? null,
    blocked_notices: [],
    downgrade_notices: [],
    evaluation: spec.evaluation ?? {
      total_rules: 12,
      evaluated_rules: 12,
      matched_rules: spec.rules.length,
      data_completeness: 1,
      skipped_rules: [],
    },
  };
}

export function makeResponse(card: AdviceCard, held: boolean): AdviceResponse {
  return {
    symbol: "2330",
    market: "TW",
    status: "ok",
    reason: null,
    as_of: "2026-04-12T09:00:00+08:00",
    held,
    position_ids: held ? [1] : [],
    portfolio_context: {} as unknown as AdviceResponse["portfolio_context"],
    context_notes: [],
    cap1_migration_notice: null,
    settings_fallback_notice: null,
    advice: card,
    data: META,
  };
}

const NEUTRAL_HOLD: DirectionWeight = { direction: "neutral", weight: 0.5, actions: ["hold"] };
const CONSTRUCTIVE_ADD: DirectionWeight = { direction: "constructive", weight: 0.5, actions: ["add"] };

/** Held, `hold`, medium confidence, 12/12/0/1.0, no quantity range. */
export function heldHold(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "hold",
      aggregated: "hold",
      rules: [rule("neutral_range", "區間整理", "hold", 0.5)],
      directions: [NEUTRAL_HOLD],
    }),
    true,
  );
}

/** Held, `reduce` (defensive direction listed on the card). */
export function heldReduce(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "reduce",
      aggregated: "reduce",
      withRange: true,
      rules: [rule("rsi_overbought", "RSI 過熱", "reduce", 0.6)],
      directions: [{ direction: "defensive", weight: 0.6, actions: ["reduce", "stop_loss", "take_profit"] }],
    }),
    true,
  );
}

export function heldTakeProfit(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "take_profit",
      aggregated: "take_profit",
      withRange: true,
      rules: [rule("profit_target_hit", "獲利達標", "take_profit", 0.6)],
      directions: [{ direction: "defensive", weight: 0.6, actions: ["reduce", "stop_loss", "take_profit"] }],
    }),
    true,
  );
}

export function heldStopLoss(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "stop_loss",
      aggregated: "stop_loss",
      withRange: true,
      rules: [rule("deep_drawdown_stop", "深度回撤停損", "stop_loss", 0.6)],
      directions: [{ direction: "defensive", weight: 0.6, actions: ["reduce", "stop_loss", "take_profit"] }],
    }),
    true,
  );
}

/** Held, constructive `add`. */
export function heldAdd(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "add",
      aggregated: "add",
      withRange: true,
      rules: [rule("uptrend_ma_stack", "均線多頭排列", "add", 0.5)],
      directions: [CONSTRUCTIVE_ADD],
    }),
    true,
  );
}

/** Held, concluded `hold` after the rules proposed `add` (downgraded / capped). */
export function heldDowngradedHold(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "hold",
      aggregated: "add",
      blocked: "add",
      rules: [rule("uptrend_ma_stack", "均線多頭排列", "add", 0.5)],
      directions: [CONSTRUCTIVE_ADD],
    }),
    true,
  );
}

/** Held, only `concentration_watch` matched, concluded `hold`. */
export function heldConcentrationOnly(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "hold",
      aggregated: "hold",
      rules: [rule("concentration_watch", "集中度觀察", "hold", 0.4)],
      directions: [{ direction: "neutral", weight: 0.4, actions: ["hold"] }],
    }),
    true,
  );
}

/** Candidate (not held), `add`, 12 / 11 / 1 (one skipped rule). */
export function candidateAdd(): AdviceResponse {
  return makeResponse(
    makeCard({
      action: "add",
      aggregated: "add",
      withRange: true,
      rules: [rule("uptrend_ma_stack", "均線多頭排列", "add", 0.5)],
      directions: [CONSTRUCTIVE_ADD],
      evaluation: {
        total_rules: 12,
        evaluated_rules: 11,
        matched_rules: 1,
        data_completeness: 11 / 12,
        skipped_rules: [
          { id: "concentration_watch", name: "集中度觀察", reason: "依賴持倉資料", missing_fields: ["position"] },
        ],
      },
    }),
    false,
  );
}

export const NO_POSITIONS: PositionsResponse = { items: [], as_of: "x" };

export function barsResponse(bars: Bar[]): BarsResponse {
  return { symbol: "2330", market: "TW", status: "ok", reason: null, data: META, as_of: "x", bars };
}

/** Whole-page render with the given bars and advice seeded into the query cache. */
export function renderPageHtml(
  PositionDetailPage: () => ReturnType<typeof createElement> | null,
  bars: Bar[],
  advice: AdviceResponse,
): string {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["bars", "2330", "TW"], barsResponse(bars));
  client.setQueryData(["advice", "2330", "TW"], advice);
  client.setQueryData(["positions"], NO_POSITIONS);
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(PositionDetailPage)));
}
