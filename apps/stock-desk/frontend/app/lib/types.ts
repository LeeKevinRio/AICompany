/**
 * Domain types for the stock-desk frontend.
 *
 * All monetary and quantity fields are transmitted by the backend as
 * stringified `Decimal` values (per the API contract) to avoid floating
 * point precision loss in transit. We only convert them to `number` at
 * the point of display formatting, never for further arithmetic — any
 * aggregation (totals, contributions) is computed server-side and must
 * be rendered verbatim.
 *
 * Every shape below has been verified directly against the backend
 * source (not just the prose contract), to avoid the class of bug where
 * a self-consistent-but-wrong TS type passes `tsc` while the real API
 * response shape differs at runtime:
 *   - backend/app/positions/models.py       (PositionInput / Position)
 *   - backend/app/api/positions.py          (PositionListResponse)
 *   - backend/app/portfolio/valuation.py    (PriceInfo / PnlOriginal / Valuation)
 *   - backend/app/portfolio/summary.py      (Totals / SummaryPosition / PortfolioSummary)
 *   - backend/app/data/interface.py         (DataStatus)
 */

export interface HealthResponse {
  status: string;
  service?: string;
  as_of: string;
}

export type Market = "TW" | "US";
export type Currency = "TWD" | "USD";
export type InstrumentType = "stock" | "etf" | "leveraged_etf" | "futures_etf";

/**
 * Backend `PositionInput` — the POST/PUT request body (everything the user
 * supplies about a position, excluding id/timestamps). Also the shape a
 * validated CSV import row must satisfy.
 */
export interface PositionInput {
  symbol: string;
  market: Market;
  quantity: string;
  avg_cost: string;
  currency: Currency;
  // Optional (app/positions/models.py `opened_at: date | None`): a date
  // string e.g. "2026-07-24", or `null` when left blank on the form.
  opened_at: string | null;
  instrument_type: InstrumentType;
  // Optional TWSE industry category (FR-12, `app/positions/models.py`
  // `sector: str | None = None`). `null`/omitted means "not stated". Only a
  // TW position may carry one — the backend rejects a non-null value on a US
  // position (see `SECTOR_US_REJECTED_MESSAGE`). Optional here (not just
  // nullable) so callers that never touch this field, like `ManualAddForm`,
  // keep compiling: the backend default already covers the omitted case.
  sector?: string | null;
  note: string | null;
}

/** Backend `Position` — a stored position: `PositionInput` + id + audit timestamps. */
export interface Position extends PositionInput {
  id: number;
  created_at: string;
  updated_at: string;
}

export interface PositionsResponse {
  items: Position[];
  as_of: string;
}

/**
 * Backend `SectorListResponse` (app/api/positions.py, verified) —
 * `GET /api/positions/sectors`. The dropdown's option source: values are
 * fetched rather than duplicated in the client so the form and the backend
 * validator cannot drift apart (FR-12).
 */
export interface SectorListResponse {
  items: string[];
  taxonomy: string;
  markets: string[];
}

export type CreatePositionInput = PositionInput;
export type UpdatePositionInput = PositionInput;

/**
 * Body of `PATCH /api/positions/{id}`: only the three fields the inventory
 * page edits inline. Decimals travel as strings; `note: null` clears the
 * note. Only keys that actually changed are ever present.
 */
export interface PositionPatchInput {
  quantity?: string;
  avg_cost?: string;
  note?: string | null;
}

/**
 * The fields `EditPositionModal` reads. Both `Position` (`GET /api/positions`,
 * the inventory page) and `SummaryPositionItem` (portfolio summary) satisfy
 * it, so the modal no longer depends on the valuation-carrying shape.
 */
export interface EditablePosition {
  id: number;
  symbol: string;
  market: Market;
  quantity: string;
  avg_cost: string;
  currency: Currency;
  instrument_type: InstrumentType;
  opened_at: string | null;
  sector?: string | null;
  note: string | null;
}

/** Backend `DataStatus` (StrEnum) — the four-layer price degradation ladder. */
export type PriceDataStatus = "fresh" | "backup" | "cached_stale" | "unavailable";

/**
 * Backend `PriceInfo.price_kind` (ADR-0016 K-8). The frontend reads it, never
 * infers it. This release the backend only ever sends `"daily_close"`.
 */
export type PriceKind = "daily_close" | "intraday_quote";

/** Backend `PriceInfo`. */
export interface PositionPrice {
  value: string;
  as_of: string;
  source: string;
  /** Which kind of price `value` is; always `"daily_close"` this release (ADR-0016 K-8). */
  price_kind: PriceKind;
  data_status: PriceDataStatus;
  /**
   * Only meaningful for `cached_stale`: `true` means the local cache already
   * holds the latest completed session (as current as a live fetch); `false`
   * means it is known to be short of one. `null` for live sources.
   */
  is_within_ttl: boolean | null;
  /** The data layer's user-facing degradation reason, `null` on success. */
  reason: string | null;
}

/** Backend `PnlOriginal` — unrealized P&L in the position's own currency. */
export interface PnlOriginal {
  value: string;
  currency: Currency;
}

/**
 * Backend `FxInfo` (app/portfolio/valuation.py, ADR-0011) — the FX rate used
 * for `fx_now`, with provenance. Present for every non-TWD position whether
 * or not a rate was actually found, so the summary can disclose a
 * backup-sourced rate (`data_status === "backup"`) exactly where the
 * converted figures are shown, and can say "no rate" when
 * `data_status === "unavailable"`. `source_note` is the source's standing
 * disclosure sentence, fixed verbatim by risk-compliance — never
 * paraphrased client-side. When `data_status === "unavailable"` the backend
 * always sends it empty (F-1b F1b-R10) and the frontend does not read it
 * either.
 */
export interface PositionFx {
  pair: string;
  as_of: string | null;
  source: string;
  data_status: PriceDataStatus;
  source_note: string;
  /**
   * Same contract as `PositionPrice.is_within_ttl`. The FX data layer has no
   * cache rung (ADR-0011), so the backend currently always sends `null`.
   */
  is_within_ttl: boolean | null;
  /** The FX data layer's user-facing degradation reason, `null` on success. */
  reason: string | null;
}

export type ValuationStatus = "ok" | "insufficient_data";

/**
 * Backend `Valuation` — nested under `SummaryPosition.valuation`. IMPORTANT:
 * `price`/`fx`/`pnl_original`/`pnl_twd`/`asset_contribution_twd`/
 * `fx_contribution_twd` live here, NOT as sibling fields directly on the
 * position (see backend/app/portfolio/valuation.py::Valuation).
 */
export interface PositionValuation {
  status: ValuationStatus;
  missing: string[];
  price: PositionPrice | null;
  //: `null` for a TWD position (no conversion, nothing to disclose).
  fx: PositionFx | null;
  //: The FX rate at `opened_at` (the cost-basis side of the FX contribution),
  //: same shape as `fx`. Always present in the payload (PR-RK5a, task RK-5);
  //: `null` for a TWD position, a position without `opened_at`, or a row the
  //: backend short-circuited before any FX lookup (currency/market mismatch).
  fx_open: PositionFx | null;
  pnl_original: PnlOriginal | null;
  pnl_twd: string | null;
  asset_contribution_twd: string | null;
  fx_contribution_twd: string | null;
}

/**
 * Backend `SummaryPosition` — one position's identity fields plus its
 * nested `valuation`. Deliberately NOT `Position` + valuation, because the
 * backend does not echo back `created_at`/`updated_at` here.
 */
export interface SummaryPositionItem {
  id: number;
  symbol: string;
  market: Market;
  quantity: string;
  avg_cost: string;
  currency: Currency;
  instrument_type: InstrumentType;
  opened_at: string | null;
  //: TWSE industry category, or `null` when the user did not state one
  //: (FR-12). Never inferred from the symbol (backend `SummaryPosition.sector`).
  sector: string | null;
  note: string | null;
  valuation: PositionValuation;
  //: This position's own contribution to `totals.market_value_twd`, or `null`
  //: when it could not be valued (backend `SummaryPosition.market_value_twd`).
  market_value_twd: string | null;
  //: The matching contribution to `totals.cost_twd`, or `null` on the same
  //: terms (backend `SummaryPosition.cost_twd`).
  cost_twd: string | null;
  //: Price change against the previous close (ADR-0016), or `null` when the
  //: backend fail-closed it. Rendered as "—" when `null`; no reason string is
  //: ever sent (K-6).
  change: PriceChange | null;
}

/** Backend `PriceChange.basis_kind` (ADR-0016 D-1). */
export type ChangeBasisKind = "close" | "intraday";

/**
 * Backend `PriceChange` (ADR-0016 D-1) — computed by the backend only; the
 * frontend never recomputes `pct` from prices (K-5).
 */
export interface PriceChange {
  /**
   * Percent units as a decimal string quantised to 0.0001 (e.g. `"2.5900"`).
   * Display-only: never used for arithmetic that changes the value.
   */
  pct: string;
  basis_kind: ChangeBasisKind;
  /** `YYYY-MM-DD` of the close the change is measured against. */
  basis_date: string;
  /** Raw (unadjusted) close on `basis_date`. Not displayed. */
  basis_price: string;
}

/**
 * Backend `PortfolioSummary.change_mode` (ADR-0016 D-8): fixed per deployment
 * by the valuator's constructor, never by data. `"close_only"` this release.
 */
export type ChangeMode = "close_only" | "may_include_intraday";

export type SummaryStatus = "complete" | "partial" | "no_data";

/**
 * Backend `Totals`. The five amounts are null iff status is `no_data` (the
 * empty book included): no total exists, and null is never to be read as 0
 * (T1-12, ADR-0025 D-12).
 */
export interface PortfolioTotals {
  cost_twd: string | null;
  market_value_twd: string | null;
  unrealized_pnl_twd: string | null;
  asset_contribution_twd: string | null;
  fx_contribution_twd: string | null;
  status: SummaryStatus;
}

/** Backend `PortfolioSummary` — `as_of` is always present at the top level. */
export interface PortfolioSummaryResponse {
  as_of: string;
  totals: PortfolioTotals;
  positions: SummaryPositionItem[];
  //: ADR-0011; 風控 2026-09-19 條件 (1): the standing disclosure of every FX
  //: source whose rate went into this book's TWD figures, in first-seen
  //: order, each sentence once. Rendered verbatim, never paraphrased.
  fx_disclosures: string[];
  //: ADR-0016 D-8: the only input that decides the change column header, its
  //: sort-option names and whether intraday rows may render.
  change_mode: ChangeMode;
}

/** Backend `RowError`. */
export interface ImportPositionError {
  row: number;
  field: string;
  reason: string;
}

/** Backend `ImportResult`. */
export interface ImportPositionsResponse {
  imported: number;
  errors: ImportPositionError[];
}

/* ============================================================================
 * M7 (Phase 6): signals / advice / leverage / backtest / settings / alerts
 *
 * Every shape below was re-verified directly against dev-lead's router source
 * once it landed mid-implementation (an earlier draft of this file had to
 * guess several of these before the routers existed; that draft has been
 * discarded in favour of this one). Sources actually read:
 *   - backend/app/api/common.py         (EnvelopeBase / DataMeta / PayloadStatus)
 *   - backend/app/api/signals.py        (SignalsResponse)
 *   - backend/app/api/advice.py         (AdviceResponse)
 *   - backend/app/api/leverage.py       (LeverageResponse)
 *   - backend/app/api/backtest.py       (BacktestRequest / BacktestResponse)
 *   - backend/app/api/settings.py       (SettingsResponse)
 *   - backend/app/api/alerts.py         (rule/event list envelopes, evaluate)
 *   - backend/app/settings/models.py    (AppSettings / CostModelSettings / AlertSettings)
 *   - backend/app/alerts/models.py      (AlertRule / AlertEvent / discriminated params)
 *   - backend/app/advice/book.py        (PortfolioContext assembly + its notes)
 *   - backend/app/backtest/strategies.py (STRATEGY_IDS)
 *   - backend/app/signals/service.py / models.py / technical.py / risk.py
 *   - backend/app/advice/engine.py      (build_advice card dict)
 *   - backend/app/advice/limits.py      (LimitCheck / QuantityRange / RiskBudget / LIMIT_IDS)
 *   - backend/app/leverage/service.py + detect.py + drag.py + erosion.py
 *
 * Known gap (not a bug in this file): no endpoint returns raw OHLC bars, only
 * computed indicators (`compute_signals` never included them, and no bars
 * router exists). `PriceChart` therefore cannot draw candlesticks against real
 * data and says so explicitly instead of inventing bars — see its component
 * doc comment.
 * ==========================================================================*/

/** Backend `PayloadStatus` (app/api/common.py). */
export type PayloadStatus = "ok" | "insufficient_data";

/** Backend `DataMeta` (app/api/common.py) — provenance of the bars behind a response. */
export interface DataMeta {
  status: string;
  source: string;
  staleness_minutes: number | null;
  /**
   * Backend `DataMeta.is_within_ttl` (app/api/common.py). Only meaningful when
   * `status === "cached_stale"`: since ADR-0009 `true` means the cache already
   * holds the latest session the market has published (as current as a live
   * fetch, whatever its age), `false` means it is known or suspected to be
   * short of a session. The name predates ADR-0009; read it as "cache holds
   * latest session". `null` on every live rung, where the question does not
   * apply (ADR-0005 D-2).
   */
  is_within_ttl: boolean | null;
  bar_count: number;
  first_bar_date: string | null;
  last_bar_date: string | null;
  /**
   * Backend `DataMeta.trading_days_behind` (app/api/common.py, C4): how many
   * sessions the market was *observed* to have had since `last_bar_date` —
   * the data-*age* measure, as opposed to the source-*degradation* one
   * `status` carries. `null` means no trading calendar could be consulted and
   * must not be rounded to "fresh"; `0` means the market has had no session
   * since, which is also what a closure looks like. Only the advice endpoint
   * populates it today; every other envelope reports `null`.
   */
  trading_days_behind: number | null;
  reason: string | null;
}

/** Fields shared by every symbol-scoped envelope (backend `EnvelopeBase`). */
export interface EnvelopeBase {
  symbol: string;
  market: string;
  status: PayloadStatus;
  reason: string | null;
  data: DataMeta;
  as_of: string;
}

/** Backend `app.signals.models.Status` / `app.leverage.*` `Status`. */
export type MeasureStatus = "ok" | "insufficient_data";

/** Backend `InputsUsed` (app/signals/models.py). */
export interface InputsUsed {
  columns: string[];
  window: Record<string, number>;
  description: string;
}

/** Backend `IndicatorResult` (app/signals/models.py). */
export interface IndicatorResult {
  name: string;
  status: MeasureStatus;
  params: Record<string, number>;
  dates: string[];
  series: Record<string, (number | null)[]>;
  last: Record<string, number | null>;
  inputs_used: InputsUsed;
  as_of: string | null;
  source: string | null;
}

/** Backend `VolatilityResult` (app/signals/risk.py). */
export interface VolatilityResult {
  status: MeasureStatus;
  annualized_volatility: number | null;
  daily_volatility: number | null;
  observations: number;
  inputs_used: InputsUsed;
  as_of: string | null;
  source: string | null;
}

/** Backend `DrawdownResult` (app/signals/risk.py). */
export interface DrawdownResult {
  status: MeasureStatus;
  max_drawdown: number | null;
  peak_date: string | null;
  trough_date: string | null;
  /**
   * Latest close vs. the highest close in the window (`<= 0`), and the most
   * recent date the close stood at that highest level (app/signals/risk.py).
   * Optional + nullable: older payloads omit them, and a backend that cannot
   * compute them sends `null` — the UI prints "—" for either, never a zero.
   */
  current?: number | null;
  current_peak_date?: string | null;
  observations: number;
  inputs_used: InputsUsed;
  as_of: string | null;
  source: string | null;
}

/** Backend `BetaResult` (app/signals/risk.py). */
export interface BetaResult {
  status: MeasureStatus;
  beta: number | null;
  observations: number;
  benchmark: string | null;
  inputs_used: InputsUsed;
  as_of: string | null;
  source: string | null;
}

/** The `technical` block of a `compute_signals` output (app/signals/service.py). */
export interface SignalsTechnicalBlock {
  moving_averages: IndicatorResult;
  rsi: IndicatorResult;
  macd: IndicatorResult;
  bollinger: IndicatorResult;
  atr: IndicatorResult;
  kd: IndicatorResult;
  volume_zscore: IndicatorResult;
}

/** The `risk` block of a `compute_signals` output (app/signals/service.py). */
export interface SignalsRiskBlock {
  volatility: VolatilityResult;
  drawdown: DrawdownResult;
  beta: BetaResult;
}

/**
 * `compute_signals()` return dict verbatim (app/signals/service.py) — the
 * `signals` field of `GET /api/signals/{symbol}` (app/api/signals.py,
 * verified). No `bars` field: `compute_signals` is signals-only by design and
 * no endpoint anywhere returns raw OHLC (confirmed by reading every router).
 */
export interface SignalsPayload {
  symbol: string;
  bar_count: number;
  as_of: string | null;
  source: string | null;
  technical?: SignalsTechnicalBlock;
  risk?: SignalsRiskBlock;
}

/** Backend `SignalsResponse` (app/api/signals.py, verified). */
export interface SignalsResponse extends EnvelopeBase {
  signals: SignalsPayload | null;
}

/**
 * Backend `Bar` (app/api/bars.py, verified) — one daily OHLCV bar as the chart
 * consumes it. OHLC are `Decimal` and serialize as strings (project-wide
 * convention, see `PositionInput` above); `volume` stays a plain integer.
 * `symbol`/`market`/`as_of` are dropped here because the envelope already
 * carries them.
 */
export interface Bar {
  date: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: number;
  currency: string;
  source: string;
}

/**
 * Backend `BarsResponse` (app/api/bars.py, verified) — `GET /api/bars/{symbol}`.
 * IMPORTANT: `bars` is a top-level field, a sibling of `data` (`DataMeta`), NOT
 * nested inside it. Ascending by date; empty when `status` is
 * `"insufficient_data"`. Uses the same default `lookback_days` (540) and the
 * same loader as `/api/signals`, so the two responses cover the same range and
 * a K-line + MA overlay lines up bar-for-bar.
 */
export interface BarsResponse extends EnvelopeBase {
  bars: Bar[];
}

/* --- Advice (backend/app/api/advice.py + advice/engine.py + advice/book.py) */

/** Backend `CardAction` (app/advice/engine.py). */
export type CardAction =
  | "add"
  | "hold"
  | "reduce"
  | "stop_loss"
  | "take_profit"
  | "insufficient_data";

/** Backend `Confidence` (app/advice/engine.py). */
export type Confidence = "low" | "medium" | "high";

/** Backend `LimitStatus` (app/advice/limits.py). */
export type LimitStatus = "passed" | "violated" | "not_evaluable";

/**
 * Backend `SelfReportedNetWorth` (app/advice/limits.py, verified). The three
 * fields travel together: an amount whose report time is unknown cannot be
 * judged for freshness, and FR-9 (b) forbids computing a verdict from one that
 * has not been confirmed for 30 days.
 */
export interface SelfReportedNetWorth {
  amount_twd: number;
  reported_at: string;
  age_days: number;
}

/** Backend `LimitCheck` (app/advice/limits.py). */
export interface LimitCheck {
  index: number;
  id: string;
  name: string;
  status: LimitStatus;
  detail: string;
  observed: number | null;
  threshold: number | null;
}

/**
 * Backend `QuantityRange` (app/advice/limits.py, verified). `restores_compliance`
 * is the machine-readable half of what `basis` says in prose: whether acting on
 * the suggested quantity actually leaves the binding cap non-violated. Always
 * `true` on the buy side; can be `false` on the sell side when the cap is
 * driven by *other* positions, so selling this whole holding still does not
 * clear it — that case must be surfaced as prominently as `blocked_notices`,
 * not left to the `basis` prose alone.
 */
export interface QuantityRange {
  min_shares: number;
  max_shares: number;
  restores_compliance: boolean;
  basis: string;
}

/** One entry of `build_advice()`'s `matched_rules` (app/advice/engine.py). */
export interface MatchedRule {
  id: string;
  name: string;
  action: string;
  weight: number;
  weight_meaning: string;
  explanation: string;
  /**
   * The rule's own invalidation text, verbatim from the rule file (backend
   * `matched_rules[].invalidation`). `null` when the backend predates the field.
   */
  invalidation: string | null;
}

/** One entry of `build_advice()`'s `evaluation.skipped_rules`. */
export interface SkippedRule {
  id: string;
  name: string;
  reason: string;
  missing_fields: string[];
}

/** One entry of `build_advice()`'s `action_weights`. */
export interface ActionWeight {
  action: string;
  weight: number;
  rule_ids: string[];
}

/** One entry of `build_advice()`'s `direction_weights`. */
export interface DirectionWeight {
  direction: string;
  weight: number;
  actions: string[];
}

/** `build_advice()`'s `evaluation` block. */
export interface AdviceEvaluation {
  total_rules: number;
  evaluated_rules: number;
  matched_rules: number;
  data_completeness: number;
  skipped_rules: SkippedRule[];
}

/** `build_advice()`'s `observation_window` block. */
export interface ObservationWindow {
  start: string | null;
  end: string | null;
  bars: number | null;
}

/**
 * Backend `build_advice()` return dict (app/advice/engine.py), verbatim as
 * the `advice` field of `GET /api/advice/{symbol}` (app/api/advice.py).
 */
export interface AdviceCard {
  symbol: string;
  action: CardAction;
  quantity_range: QuantityRange | null;
  matched_rules: MatchedRule[];
  counterarguments: string[];
  invalidation_conditions: string[];
  confidence: Confidence;
  confidence_meaning: string;
  rules_version: string;
  as_of: string | null;
  observation_window: ObservationWindow;
  disclaimer: string;
  limits_check: LimitCheck[];
  action_weights: ActionWeight[];
  direction_weights: DirectionWeight[];
  has_conflict: boolean;
  aggregated_action: string | null;
  blocked_action: string | null;
  blocked_notices: string[];
  downgrade_notices: string[];
  evaluation: AdviceEvaluation;
}

/**
 * Backend `PortfolioContext.model_dump()` (app/advice/limits.py), as returned
 * on `AdviceResponse.portfolio_context` (app/api/advice.py). Built by
 * `app.advice.book.build_book_context` — `total_equity_twd` there is *defined*
 * as the book's valued market value (no cash/account balance exists anywhere
 * in this product); that assumption always rides along in `context_notes`.
 */
export interface PortfolioContextOut {
  symbol: string;
  total_equity_twd: number | null;
  position_market_value_twd: number | null;
  position_cost_twd: number | null;
  gross_exposure_twd: number | null;
  /**
   * Backend `SelfReportedNetWorth` (app/advice/limits.py) — the denominator of
   * the gross-exposure cap and of nothing else (FR-9 option B). `null` until
   * the user reports one on the settings page, which is the state that leaves
   * that cap `not_evaluable`. `total_equity_twd` above keeps its own meaning
   * (the valued book) whether this is present or not.
   */
  net_worth: SelfReportedNetWorth | null;
  /** Whether every stored position could be valued; cap 3 needs a `true`. */
  book_fully_valued: boolean | null;
  quantity: number | null;
  close: number | null;
  fx_to_twd: number;
  atr: number | null;
  sector: string | null;
  sector_market_value_twd: number | null;
  win_rate: number | null;
  payoff_ratio: number | null;
}

/** Backend `AdviceResponse` (app/api/advice.py, verified). */
export interface AdviceResponse extends EnvelopeBase {
  advice: AdviceCard | null;
  held: boolean;
  position_ids: number[];
  portfolio_context: PortfolioContextOut;
  context_notes: string[];
  /**
   * The S2 sentence (CEO #63) `LimitsCheckList` shows under cap 1 — the same
   * one the risk gauge's cap-1 row shows — branch chosen and slots filled by
   * the backend (`Cap1MigrationRecord.short_notice`); `null` = none. Rendered
   * verbatim; this app composes nothing around it.
   */
  cap1_migration_notice: string | null;
  /**
   * ADR-0032 (N-156) N-1／N-2／N-3: `LimitsCheckList` shows it above the caps
   * and the position page's main view shows it once more outside the advice
   * `<details>`; `null` = none (no risk_budget / net_worth fallback, or
   * `insufficient_data`). Rendered verbatim; this app composes nothing.
   */
  settings_fallback_notice: string | null;
}

/* ============================================================================
 * FR-8: GET /api/portfolio/limits — the same five caps `LimitCheck` answers
 * per symbol, aggregated over the whole book. Verified against
 * backend/app/advice/book_limits.py (BookLimits / BookLimitCheck /
 * ExcludedSymbol) and backend/app/api/portfolio.py (PortfolioLimitsResponse /
 * SymbolDataMeta).
 * ==========================================================================*/

/**
 * Backend `ExcludedSymbol` (app/advice/book_limits.py) — one holding left out
 * of a cap's book-level comparison, with the cap's own verbatim reason
 * (never paraphrased client-side, per that module's rule 2).
 */
export interface ExcludedSymbol {
  symbol: string;
  market: Market;
  reason: string;
}

/**
 * Backend `BookLimitCheck` (app/advice/book_limits.py) — one cap's book-level
 * verdict. `threshold` is `null` only for cap 5 (`kelly_fraction`) when the
 * win-rate/payoff-ratio inputs are entirely absent (see
 * `_check_kelly_fraction` in app/advice/limits.py) — every other `threshold`
 * absence would be a bug, but the type stays nullable to match the wire
 * shape exactly rather than assert a narrower one client-side.
 */
export interface BookLimitCheck {
  index: number;
  limit_id: string;
  name: string;
  status: LimitStatus;
  observed: number | null;
  threshold: number | null;
  detail: string;
  /** The holding `observed` came from; `null` for cap 2 and the two book-level caps. */
  worst_symbol: string | null;
  evaluated_count: number;
  /**
   * How many compared holdings (cap 2: industries) had their own verdict
   * `violated`, counted by the backend off the same checks `worst_symbol` came
   * from — never recounted here. Cap 1 uses it for the ledger summary line.
   */
  violated_count: number;
  excluded: ExcludedSymbol[];
}

/** Backend `SymbolDataMeta` (app/api/portfolio.py) — one holding's bar provenance. */
export interface SymbolDataMeta {
  symbol: string;
  market: Market;
  data: DataMeta;
}

/** Backend `PortfolioLimitsResponse` (app/api/portfolio.py) — `GET /api/portfolio/limits`. */
export interface PortfolioLimitsResponse {
  limits: BookLimitCheck[];
  notes: string[];
  sources: SymbolDataMeta[];
  /**
   * The S2 sentence (CEO #63) for the gauge's cap-1 row, branch chosen and
   * slots filled by the backend; `null` = none. Rendered verbatim.
   */
  cap1_migration_notice: string | null;
  /** ADR-0032 (N-156): shown above the gauge's cap list; `null` = none. Verbatim. */
  settings_fallback_notice: string | null;
  as_of: string;
}

/* --- Leverage chapter (backend/app/api/leverage.py + leverage/service.py) - */

/** Backend `ChapterStatus` (app/leverage/service.py). */
export type ChapterStatus = "ok" | "partial" | "insufficient_data" | "not_applicable";

/** Backend `DetectionStatus` (app/leverage/detect.py). */
export type DetectionStatus = "ok" | "insufficient_data" | "not_applicable";

/** Backend `LeverageDetection` (app/leverage/detect.py). */
export interface LeverageDetection {
  status: DetectionStatus;
  symbol: string;
  normalized_symbol: string;
  instrument_type: InstrumentType;
  is_daily_reset_leveraged: boolean;
  leverage_factor: number | null;
  underlying_index: string | null;
  expense_ratio_annual: number | null;
  metadata_verified: boolean;
  metadata_verified_on: string | null;
  source_note: string | null;
  classification_mismatch: boolean;
  reason: string | null;
  notes: string[];
}

/** `build_leverage_chapter()`'s `holding` block (app/leverage/service.py `_holding_block`). */
export interface LeverageHolding {
  status: MeasureStatus;
  opened_at: string;
  first_bar_date: string | null;
  last_bar_date: string | null;
  bars_since_opened_at: number;
  holding_trading_days: number | null;
  holding_days: number | null;
  reason: string | null;
}

/** Backend `HoldingWindow` (app/leverage/drag.py). */
export interface DragHoldingWindow {
  start_date: string | null;
  end_date: string | null;
  aligned_bars: number;
  trading_days: number;
  calendar_days: number | null;
  opened_at: string | null;
  days_since_opened_at: number | null;
}

/** Backend `TheoreticalDrag` (app/leverage/drag.py). */
export interface TheoreticalDrag {
  status: MeasureStatus;
  formula: string;
  annualized_volatility: number | null;
  daily_volatility: number | null;
  horizon_years: number | null;
  observations: number;
  theoretical_drag: number | null;
  measured_reset_effect: number | null;
  difference: number | null;
  reason: string | null;
}

/** Backend `IndexBasis` (app/leverage/index_mapping.py). */
export type LeverageIndexBasis = "official_index" | "proxy_etf" | "unmapped";

/** Backend `ReturnBasis` (app/leverage/index_mapping.py). */
export type LeverageIndexReturnBasis = "price" | "total_return" | "unknown";

/** Backend `DragDecomposition` (app/leverage/drag.py). */
export interface DragDecomposition {
  status: MeasureStatus;
  leverage_factor: number;
  expense_ratio_annual: number;
  window: DragHoldingWindow;
  index_return: number | null;
  actual_return: number | null;
  naive_expected_return: number | null;
  ideal_daily_reset_return: number | null;
  gap: number | null;
  fee_effect: number | null;
  reset_effect: number | null;
  residual: number | null;
  identity_abs_error: number | null;
  ideal_path_wiped_out: boolean;
  theoretical: TheoreticalDrag;
  assumptions: string[];
  inputs_used: InputsUsed;
  /** row-level provenance (PriceBar.as_of); never render (ADR-0019 K-13) */
  as_of: string | null;
  source: string | null;
  /** Trading date (`YYYY-MM-DD`) of the latest ETF bar; `null` when no ETF series. */
  last_bar_date: string | null;
  /** row-level provenance (PriceBar.as_of); never render (ADR-0019 K-13) */
  index_as_of: string | null;
  index_source: string | null;
  /** Trading date (`YYYY-MM-DD`) of the latest underlying-index bar; `null` when no index series. */
  index_last_bar_date: string | null;
  /** How the index series relates to the fund's stated benchmark (not rendered). */
  index_basis: LeverageIndexBasis;
  /** Dividend treatment of the index series (not rendered). */
  index_return_basis: LeverageIndexReturnBasis;
  /** `true` when `|residual|` crossed `residual_alert_threshold` (not rendered). */
  residual_alert: boolean;
  residual_alert_threshold: number;
  /** Qualifiers about this result (not rendered). */
  notes: string[];
  reason: string | null;
}

/** Backend `ErosionScenario` (app/leverage/erosion.py). */
export interface ErosionScenario {
  label: string;
  horizon_trading_days: number;
  horizon_years: number;
  volatility_drag_pct: number;
  expense_pct: number;
  total_expected_erosion_pct: number;
}

/** Backend `ErosionEstimate` (app/leverage/erosion.py). */
export interface ErosionEstimate {
  status: MeasureStatus;
  nature: string;
  leverage_factor: number;
  expense_ratio_annual: number;
  window: number;
  observations: number;
  min_observations: number;
  annualized_volatility: number | null;
  daily_volatility: number | null;
  scenarios: ErosionScenario[];
  assumptions: string[];
  inputs_used: InputsUsed;
  /** row-level provenance (PriceBar.as_of); never render (ADR-0019 K-13) */
  as_of: string | null;
  source: string | null;
  /** Trading date (`YYYY-MM-DD`) of the latest underlying-index bar; `null` when no index series. */
  index_last_bar_date: string | null;
  reason: string | null;
}

/** Backend `build_leverage_chapter()` return dict (app/leverage/service.py). */
export interface LeverageChapter {
  symbol: string;
  position_id: number;
  generated_at: string;
  disclosure: string;
  detection: LeverageDetection;
  holding: LeverageHolding;
  drag: DragDecomposition | null;
  erosion: ErosionEstimate | null;
  notes: string[];
  chapter_status: ChapterStatus;
  reason: string | null;
}

/**
 * Backend `LeverageResponse` (app/api/leverage.py, verified). A symbol with no
 * matching stored position is a 404 (`ApiError`), not this shape — the
 * chapter needs a real holding's `opened_at` to measure from.
 */
export interface LeverageResponse extends EnvelopeBase {
  chapter: LeverageChapter | null;
  position_id: number | null;
  index_bars_available: boolean;
}

/* --- Backtest (backend/app/api/backtest.py + backtest/report.py + strategies.py) */

/** Backend `PerformanceMetrics` (app/backtest/report.py). */
export interface PerformanceMetrics {
  label: string;
  start_date: string | null;
  end_date: string | null;
  observations: number;
  start_equity: number | null;
  end_equity: number | null;
  total_return: number | null;
  cagr: number | null;
  annualized_volatility: number | null;
  sharpe: number | null;
  sortino: number | null;
  max_drawdown: number | null;
  max_drawdown_peak_date: string | null;
  max_drawdown_trough_date: string | null;
  win_rate: number | null;
  profit_factor: number | null;
  num_trades: number;
  num_closing_trades: number;
  turnover: number | null;
  /**
   * C8-6: the denominator `win_rate` was measured over, read off the same
   * backend `RoundTripStats`. `null` = no round-trip attribution exists for
   * this column at all (the Buy & Hold peer trades nothing); `0` = attribution
   * ran and found no complete round trip, which is what explains a `win_rate`
   * of `null` sitting beside a non-zero settlement count. Rendered as its own
   * row and never recomputed or inferred from the other counts on this side.
   */
  num_round_trips: number | null;
}

/**
 * `PerformanceMetrics` plus the `round_trip_payoff_ratio` field the backend has
 * always served (`PerformanceMetrics.round_trip_payoff_ratio`, app/backtest/
 * report.py): Kelly's b, i.e. mean winning round-trip return over the absolute
 * mean losing one, `null` when either side is empty and on the Buy & Hold peer.
 *
 * F11-A-46 asked for the field on `PerformanceMetrics` itself. It lives on this
 * extension instead because `backtestRoundTripCountRender.test.ts` (C8-13, which
 * may not be edited) builds a `PerformanceMetrics` literal without it: a
 * required key on the base type would turn that suite red under `tsc`, and an
 * optional one would let a mistyped key read as `undefined` and render a silent
 * 「—」, which is exactly what A-46 exists to prevent. As a required key on a
 * subtype, a wrong name here is a compile error.
 */
export interface PerformanceMetricsWithPayoff extends PerformanceMetrics {
  round_trip_payoff_ratio: number | null;
}

/** Backend `SegmentReport` (app/backtest/report.py). */
export interface SegmentReport {
  strategy: PerformanceMetricsWithPayoff;
  buy_and_hold: PerformanceMetricsWithPayoff;
}

/** Backend `WalkForwardReport` (app/backtest/report.py). */
export interface WalkForwardReport {
  in_sample: SegmentReport;
  out_of_sample: SegmentReport;
}

/**
 * Mirrors backend `CostModelSettings` (app/settings/models.py) — a validating
 * mirror of `CostModel` (app/backtest/costs.py) with the same rate-provenance
 * contract: `verified_on: null` means UNVERIFIED. Used both as the cost block
 * inside `GET/PUT /api/settings` and as the optional per-run override on
 * `POST /api/backtest`.
 */
export interface CostModelSettings {
  tw_broker_fee_rate: number;
  tw_tax_rate_stock: number;
  tw_tax_rate_etf: number;
  us_broker_fee_rate: number;
  us_sell_regulatory_fee_rate: number;
  slippage_bps: number;
  verified_on: string | null;
}

/**
 * Backend `STRATEGY_IDS` (app/backtest/strategies.py, verified) — the shipped
 * strategies (FR-10/FR-11 added `rsi_reversal` and `breakout`; CEO 2026-09-09
 * 回測 added `five_conditions`, the first five rows of the 六項觀察條件 panel —
 * the sixth, rule-engine row is out of a price-only backtest's reach). Each
 * is a textbook example the walk-forward engine can measure, not a
 * recommendation; the form's option labels stay descriptive nouns for the
 * same reason (see `STRATEGY_OPTIONS` in `lib/format.ts`).
 */
export type BacktestStrategy = "ma_cross" | "rsi_reversal" | "breakout" | "five_conditions";

/** Backend `BacktestRequest` (app/api/backtest.py, verified). */
export interface BacktestRequest {
  symbol: string;
  market: Market;
  strategy: BacktestStrategy;
  start: string; // date, e.g. "2024-01-01"
  end: string; // date
  instrument_type: InstrumentType;
  initial_cash: number;
  train_size: number;
  test_size: number;
  //: Per-run cost overrides; omitted -> the stored settings are used.
  cost?: CostModelSettings;
}

/** One fold's index geometry (app/api/backtest.py `folds` list). */
export interface WalkForwardFoldInfo {
  fold: number;
  train_start: number;
  train_stop: number;
  test_start: number;
  test_stop: number;
}

/**
 * Backend `_dividend_block` (app/api/backtest.py, verified) — whether the
 * price series was 除權息-adjusted for this run, and if not, why not.
 * `note` mirrors one entry of `DIVIDEND_NOTE_BY_CODE` server-side and is the
 * single "已還原/未還原" disclosure sentence for this run; `last_synced_at`
 * is the dividend event store's last sync time (`DividendEventStore.last_synced_at`),
 * independent of `as_of` (the backtest's own as-of time).
 */
export interface DividendAdjustment {
  requested: boolean;
  applied: boolean;
  reason_code: string;
  note: string | null;
  events_applied: number;
  events_skipped: number;
  first_ex_date: string | null;
  last_ex_date: string | null;
  raw_return_understatement: number | null;
  last_synced_at: string | null;
}

/**
 * Backend `BacktestMetricLabels` (app/api/backtest.py).
 *
 * C8-3 路徑 (a): the two risk-approved metric labels on the report table are
 * backend copy with a single definition site (`app/api/kelly_wording.py`). This
 * app renders whatever these fields carry and holds no literal of its own for
 * them — the reason `BacktestReportView.tsx` has no Traditional-Chinese
 * win-rate label in its source at all.
 */
export interface BacktestMetricLabels {
  win_rate: string;
  round_trips: string;
}

/** Backend `BacktestResponse` (app/api/backtest.py, verified). */
/**
 * One walk-forward segment's per-bar series (backend `SegmentCurves`,
 * app/backtest/report.py). The four arrays are index-aligned and, apart from
 * the documented degenerate case (first close <= 0 -> empty `buy_and_hold`),
 * the same length as that segment's `PerformanceMetrics.observations`.
 * `strategy` / `buy_and_hold` are equity amounts on the report's own scale;
 * `drawdown` is the strategy's `equity / running_peak - 1` (<= 0) so that
 * `min(drawdown)` equals the segment's `max_drawdown`.
 */
export interface SegmentCurves {
  dates: string[];
  strategy: number[];
  buy_and_hold: number[];
  drawdown: number[];
}

export interface CurveTrade {
  date: string;
  side: "buy" | "sell";
  price: number;
}

/** Backend `WalkForwardCurves`: null whenever `report` is null. */
export interface WalkForwardCurves {
  in_sample: SegmentCurves;
  out_of_sample: SegmentCurves;
  /** First out-of-sample bar (= `out_of_sample.dates[0]`), null when that segment is empty. */
  split_date: string | null;
  trades: CurveTrade[];
}

/* --- F-11 round-trip detail (backend/app/api/backtest.py `RoundTripDetail`,
 * backtest/report.py `SegmentRoundTripDetail`, api/backtest_wording.py). ------
 *
 * Key names mirror the backend models one for one (pinned by
 * `app/backtest/__tests__/backtestFrontendBoundary.test.ts` against the backend models' source).
 * Every user-facing sentence arrives in `labels`, already filled in by the
 * backend; this app renders it verbatim and holds no copy of its own. */

/** One complete round trip as the detail list shows it: exactly five facts. */
export interface RoundTripRow {
  entry_date: string;
  exit_date: string;
  /** Daily bars, `exit_idx - entry_idx` (PRD D-4). */
  holding_bars: number;
  /** Realized P&L over the equity before entry (PRD D-3). */
  return_on_entry_equity: number;
  realized_pnl: number;
}

export interface LosingStreak {
  length: number;
  start_date: string | null;
  end_date: string | null;
}

/** Why a segment lists no round trip; decided by the backend from counts alone. */
export type RoundTripEmptyState = "no_position" | "excluded_only";

export interface SegmentRoundTripDetail {
  num_round_trips: number;
  num_winning_round_trips: number;
  num_losing_round_trips: number;
  round_trips: RoundTripRow[];
  lowest_return_round_trips: RoundTripRow[];
  mean_winning_return: number | null;
  mean_losing_return: number | null;
  longest_losing_streak: LosingStreak | null;
  excluded_boundary_trips: number;
  open_trip_at_end: number;
  in_market_ratio: number | null;
  /** 1.0 by definition (not a measurement), `null` when there is no such path. */
  buy_and_hold_in_market_ratio: number | null;
  warmup_flat_intervals: number;
  /** Decided by the backend; this app never compares a count with a threshold. */
  below_display_minimum: boolean;
  /** `null` when the segment has a round trip to list. */
  empty_state: RoundTripEmptyState | null;
}

export interface RoundTripCoverage {
  last_bar_date: string | null;
  unattributed_tail_bars: number;
  unattributed_tail_start_date: string | null;
}

/** The copy of one segment, every placeholder already filled by the backend. */
export interface SegmentRoundTripLabels {
  detail_title: string;
  lowest_returns_heading: string;
  longest_losing_streak_value: string;
  /** Rendered after `formatPercent(mean)`; the dash and the side count are in the text. */
  mean_winning_return_suffix: string;
  mean_losing_return_suffix: string;
  payoff_ratio_pointer: string;
  in_market_ratio_definition: string;
  expand_control: string;
  collapse_control: string;
  expand_control_aria: string;
  collapse_control_aria: string;
}

export interface RoundTripDetailLabels {
  entry_date: string;
  exit_date: string;
  holding_bars: string;
  return_on_entry_equity: string;
  realized_pnl: string;
  columns_note: string;
  longest_losing_streak: string;
  longest_losing_streak_definition: string;
  mean_winning_return: string;
  mean_losing_return: string;
  payoff_ratio: string;
  payoff_ratio_definition: string;
  profit_factor_definition: string;
  in_market_ratio: string;
  sample_below_minimum: string;
  sample_count_reminder: string;
  excluded_heading: string;
  excluded_closed_trips: string;
  excluded_open_trips: string;
  excluded_note: string;
  cost_and_settings_note: string;
  detail_opening: string;
  empty_state_no_position: string;
  empty_state_excluded_only: string;
  unattributed_tail: string;
  in_sample: SegmentRoundTripLabels;
  out_of_sample: SegmentRoundTripLabels;
}

/** Exactly four keys (F11-A-38). */
export interface RoundTripDetail {
  in_sample: SegmentRoundTripDetail;
  out_of_sample: SegmentRoundTripDetail;
  coverage: RoundTripCoverage;
  labels: RoundTripDetailLabels;
}

export interface BacktestResponse {
  symbol: string;
  market: string;
  strategy: string;
  status: PayloadStatus;
  reason: string | null;
  report: WalkForwardReport | null;
  curves: WalkForwardCurves | null;
  /** F-11 round-trip detail of the same run; `null` exactly when `report` is. */
  round_trip_detail: RoundTripDetail | null;
  folds: WalkForwardFoldInfo[];
  cost_model: CostModelSettings;
  rates_verified: boolean;
  dividend_adjustment: DividendAdjustment;
  notes: string[];
  /**
   * 風控 2026-09-12 REQ-W10／R-2: the backend's own sentence saying the bars
   * are the offline demo set (`DEMO_DATA_WARNING`), or null for market data.
   * Kept apart from `notes` so the page can show it as a standing alert above
   * every other disclosure instead of as one bullet among them.
   */
  data_warning: string | null;
  data: DataMeta;
  as_of: string;
  metric_labels: BacktestMetricLabels;
}

/* --- Event study (backend/app/api/event_study.py, ADR-0008) --------------- */

export interface EventStudyHeaderItem {
  /** `meta` | `notice` | `legend` — rendered top to bottom, never reordered. */
  role: string;
  text: string;
}

export interface EventStudySection {
  key: string;
  title: string;
  note: string;
  extra_note: string | null;
  no_events_note: string | null;
  empty_statement: string | null;
  /** Backend-built inline SVG (numbers only, every text node escaped); null with `empty_statement`. */
  svg: string | null;
}

export interface EventStudyPage {
  title: string;
  header: EventStudyHeaderItem[];
  sections: EventStudySection[];
  footnotes_heading: string;
  footnotes: string[];
}

export interface EventStudyResponse {
  symbol: string;
  market: string;
  status: PayloadStatus;
  reason: string | null;
  /** null exactly when `status` is `insufficient_data`. */
  page: EventStudyPage | null;
  data: DataMeta;
  as_of: string;
}

/* --- Settings (backend/app/api/settings.py + settings/models.py) --------- */

/** Mirrors backend `RiskBudget` (app/advice/limits.py) field-for-field. */
export interface RiskBudgetSettings {
  max_position_weight: number;
  max_sector_weight: number;
  max_gross_exposure: number;
  max_loss_per_trade: number;
  atr_stop_multiple: number;
  kelly_fraction_cap: number;
  kelly_position_cap: number;
}

/** Backend `AlertSettings` (app/settings/models.py). */
export interface AlertSettings {
  enabled: boolean;
  evaluation_interval_minutes: number;
  cooldown_minutes: number;
  notify_webhooks: boolean;
}

/**
 * Backend `NetWorthSettings` (app/settings/models.py) — the stored half of the
 * FR-9 field: the current figure and when the *server* stamped it. Both `null`
 * until the user reports one for the first time.
 */
export interface NetWorthSettings {
  total_net_worth_twd: number | null;
  updated_at: string | null;
  /**
   * The valued book at the moment of the report, kept so the "this is many
   * times your book" disclosure can be restated on every read without pricing
   * anything again. `null` when nothing could be valued then.
   */
  valued_book_twd_at_report: number | null;
}

/**
 * Backend `NetWorthInput` (app/settings/models.py) — the `PUT` half. Only the
 * amount: `updated_at` is refused by the backend so a client cannot backdate a
 * figure into looking fresher than it is.
 */
export interface NetWorthInput {
  total_net_worth_twd: number;
}

/**
 * Backend `NetWorthFreshness` (app/api/settings.py). `fallback` (ADR-0032): a
 * figure was stored but failed validation, so nothing about it can be shown.
 * The page still decides that from `SettingsResponse.settings_fallback.sections`,
 * never from this value or from the figure.
 */
export type NetWorthFreshness = "absent" | "fresh" | "ageing" | "expired" | "fallback";

/**
 * Backend `NetWorthView` (app/api/settings.py, verified) — the freshness block
 * the settings page renders.
 *
 * `warnings` is the prominent, one-off form shown by the response to the write
 * that raised it. Its standing counterpart lives in `notes` and is present on
 * every read, restated from `valued_book_twd_at_report`; neither costs a price
 * lookup, because a read that priced positions would spend provider quota every
 * time the page opened.
 */
export interface NetWorthView {
  total_net_worth_twd: number | null;
  updated_at: string | null;
  age_days: number | null;
  freshness: NetWorthFreshness;
  notes: string[];
  warnings: string[];
}

/** Backend `AppSettings` (app/settings/models.py) — the full settings document. */
export interface AppSettings {
  risk_budget: RiskBudgetSettings;
  cost_model: CostModelSettings;
  alerts: AlertSettings;
  net_worth: NetWorthSettings;
}

/** Backend `Cap1MigrationStatus` (app/settings/migrations.py). */
export type Cap1MigrationStatus = "migrated" | "not_applicable" | "skipped";

/** Backend `Cap1SettingsNoticeView` (app/api/settings.py): title over ordered「標籤｜正文」items. */
export interface Cap1SettingsNotice {
  title: string;
  items: { label: string; body: string }[];
}

/**
 * Backend `Cap1MigrationView` (app/api/settings.py): the S2 record of the
 * cap-1 default migration (CEO #63). Read-only — it lives in its own table and
 * is never part of the `PUT` body. `notice` is what the settings page shows
 * beside the cap-1 field, every branch chosen and every slot filled by the
 * backend (`null` = none); this app renders it and composes nothing.
 */
export interface Cap1MigrationView {
  status: Cap1MigrationStatus;
  previous_value: number | null;
  new_value: number | null;
  failed_sections: string[];
  basis: string;
  /** ISO 8601 UTC; for `skipped`, the latest attempt. */
  recorded_at: string;
  changed_by_user: boolean;
  notice: Cap1SettingsNotice | null;
}

/**
 * Backend `OverwritePanelView` (app/settings/fallback_wording.py): a W-2
 * confirmation panel shown before saving over fallback sections, every
 * sentence and label decided there. `checkboxes` is empty on the net-worth
 * panel, whose confirm button is itself the confirmation.
 */
export interface OverwritePanelView {
  /** The fallback sections this panel covers. */
  sections: string[];
  title: string;
  /** In display order. */
  paragraphs: string[];
  checkboxes: { section: string; label: string }[];
  confirm_label: string;
  cancel_label: string;
}

/**
 * Backend `SettingsFallbackView` (app/settings/fallback_wording.py, ADR-0032):
 * the sections served with their defaults plus everything the page says about
 * them. `null` on the response when no section fell back. `sections` is the
 * only input the page may branch on for anything fallback-related (K-6); every
 * string here is rendered verbatim.
 */
export interface SettingsFallbackView {
  sections: string[];
  notice: Cap1SettingsNotice;
  /** Section id -> the line under that section's h2; fallback sections only. */
  section_markers: Record<string, string>;
  form_overwrite_panel: OverwritePanelView | null;
  net_worth_overwrite_panel: OverwritePanelView | null;
}

/** Backend `SettingsResponse` (app/api/settings.py, verified). */
export interface SettingsResponse {
  settings: AppSettings;
  rates_verified: boolean;
  notes: string[];
  net_worth: NetWorthView;
  cap1_migration: Cap1MigrationView | null;
  /** ADR-0032 (N-156): `null` when no section fell back. */
  settings_fallback: SettingsFallbackView | null;
  /**
   * `PUT` only: replaces「設定已儲存。」when the write left fallback sections
   * unwritten; `null` on `GET` and on a `PUT` that left none. Verbatim.
   */
  partial_save_notice: string | null;
  as_of: string;
}

/**
 * Backend `AppSettingsPatch` (app/settings/models.py) — the `PUT` body. Each
 * section is optional and replaced *as a whole* when present; an omitted
 * section is left untouched server-side. This app always submits every
 * section together (see `SettingsForm`), so in practice all three are sent.
 */
export interface AppSettingsPatch {
  risk_budget?: RiskBudgetSettings;
  cost_model?: CostModelSettings;
  alerts?: AlertSettings;
  /**
   * Sent *only* when the user acted on the net-worth field (`NetWorthSection`
   * has its own submit for exactly this reason). Every `PUT` carrying this
   * section re-stamps the report time, so including it in the main form's save
   * would let "I changed a fee rate" refresh a figure nobody looked at.
   */
  net_worth?: NetWorthInput;
  /**
   * ADR-0032 W-2: the fallback sections (stored, but failing validation) the
   * user confirmed overwriting with what this body carries. A fallback section
   * the user did not confirm is not in the body at all (K-11); one carried
   * without being listed here is refused with a 409 that writes nothing.
   */
  overwrite_fallback_sections?: string[];
}

/* --- Security directory (backend/app/api/directory.py, FR-4/5/6/7) ------- */

/**
 * Backend `DirectoryItem` (app/api/directory.py, verified) — one search
 * candidate or a `resolve` hit: 代號 → 公司名稱 → 市場, single source of
 * truth per the PRD (`work/stock-desk-代號目錄-PRD.md`).
 */
export interface DirectoryItem {
  symbol: string;
  name: string;
  market: Market;
  source: string;
  as_of: string;
  /**
   * The security's TWSE industry category, when the directory has one
   * (CEO 指示 2026-08-16). Always one of `SectorListResponse.items`, so it can
   * be submitted back as a `PositionInput.sector` unchanged. `null` means the
   * directory has no category for this security — 上櫃 and ETFs are absent
   * from the TWSE sector dataset entirely, and a directory synced by an older
   * build has none at all. A `null` must leave the form field empty; it is
   * never a category in its own right.
   */
  sector: string | null;
  /**
   * The sector's own provenance: it comes from a different TWSE dataset,
   * fetched in a separate request from the `source`/`as_of` above, so those
   * two fields do not describe it. `null` whenever `sector` is.
   */
  sector_source: string | null;
  sector_as_of: string | null;
}

/**
 * Backend `ResolveMiss` (app/api/directory.py) — `GET
 * /api/directory/resolve/{symbol}` when the directory has no entry for the
 * symbol: `200` with `found: false`, never a `DirectoryItem` with blank
 * fields. A hit carries no `found` key at all, so `found === false` is the
 * only discriminator. `directory_synced: false` means the directory has
 * never been synced (FR-7), as on `DirectorySearchResponse`.
 */
export interface DirectoryResolveMiss {
  found: false;
  symbol: string;
  directory_synced: boolean;
  as_of: string;
}

/**
 * Backend `SearchResponse` (app/api/directory.py, verified) —
 * `GET /api/directory/search`. `directory_synced: false` means the local
 * directory has never been synced (FR-7): the caller must degrade to plain
 * symbol-direct entry rather than treat an empty `items` as "no matches".
 * `truncated: true` means more candidates matched than `limit` allows
 * (AC-7) — never claim the returned list is exhaustive.
 */
export interface DirectorySearchResponse {
  query: string;
  items: DirectoryItem[];
  truncated: boolean;
  directory_synced: boolean;
  limit: number;
  as_of: string;
}

/* --- Alerts (backend/app/api/alerts.py + alerts/models.py) --------------- */

/** Backend `AlertType` (app/alerts/models.py). */
export type AlertType = "price_above" | "price_below" | "signal_condition" | "risk_limit_breach";

/** Backend `ComparisonOp` (app/advice/loader.py), reused verbatim by `signal_condition` rules. */
export type ComparisonOp = "gt" | "gte" | "lt" | "lte" | "eq" | "ne" | "abs_gt" | "abs_lt";

/** Backend `Comparison` (app/advice/loader.py) as embedded in `SignalConditionParams`. */
export interface ComparisonInput {
  field: string;
  op: ComparisonOp;
  value?: number | null;
  ref?: string | null;
}

/** Backend `PriceThresholdParams` (app/alerts/models.py) — `price_above` / `price_below`. */
export interface PriceThresholdParams {
  threshold: number;
}

/** Backend `SignalConditionParams` (app/alerts/models.py). */
export interface SignalConditionParams {
  condition: ComparisonInput;
}

/** Backend `LimitSelector` (app/alerts/models.py) — a named cap, or `"any"`. */
export type LimitSelector =
  | "any"
  | "single_position_weight"
  | "sector_weight"
  | "gross_exposure"
  | "per_trade_loss"
  | "kelly_fraction";

/** Backend `RiskLimitParams` (app/alerts/models.py) — `risk_limit_breach`. */
export interface RiskLimitParams {
  limit_id: LimitSelector;
}

export type AlertParams = PriceThresholdParams | SignalConditionParams | RiskLimitParams;

/** Backend `AlertRuleInput` (app/alerts/models.py) — the `POST /api/alerts` body. */
export interface AlertRuleInput {
  type: AlertType;
  symbol: string;
  market: Market;
  params: AlertParams;
  enabled: boolean;
  note: string | null;
}

/** Backend `AlertRule` (app/alerts/models.py) — a stored rule. */
export interface AlertRule extends AlertRuleInput {
  id: number;
  created_at: string;
  updated_at: string;
}

/**
 * Backend `AlertRulePatch` (app/alerts/models.py, verified) — the
 * `PATCH /api/alerts/{rule_id}` body: any subset of the user fields, per
 * *field* not per document (FR-1 AC-1.2). `note` and `clear_note` together
 * decide the note's fate: omit both to leave it alone, set `note` to replace
 * it, or set `clear_note: true` to remove it — sending both lets
 * `clear_note` win (mirrors the backend's `apply_to`, AC-1.6 wording).
 */
export interface AlertRulePatch {
  type?: AlertType;
  symbol?: string;
  market?: Market;
  params?: AlertParams;
  enabled?: boolean;
  note?: string | null;
  clear_note?: boolean;
}

/** Backend `AlertRuleListResponse` (app/api/alerts.py). */
export interface AlertRuleListResponse {
  items: AlertRule[];
  as_of: string;
}

/** Backend `AlertEvent` (app/alerts/models.py) — one firing of one rule. */
export interface AlertEvent {
  id: number;
  rule_id: number;
  rule_type: AlertType;
  symbol: string;
  market: Market;
  message: string;
  observed: Record<string, number | string | null>;
  triggered_at: string;
  acknowledged: boolean;
  acknowledged_at: string | null;
}

/** Backend `AlertEventListResponse` (app/api/alerts.py). */
export interface AlertEventListResponse {
  items: AlertEvent[];
  as_of: string;
}

/** One entry of `EvaluationResponse.outcomes` (app/api/alerts.py `_evaluation_response`). */
export interface AlertEvaluationOutcome {
  rule_id: number;
  status: string;
  reason: string | null;
}

/** Backend `EvaluationResponse` (app/api/alerts.py) — `POST /api/alerts/evaluate`. */
export interface AlertEvaluationResponse {
  evaluated: number;
  fired: number;
  events: AlertEvent[];
  outcomes: AlertEvaluationOutcome[];
  as_of: string;
}

/* ============================================================================
 * 排程台 / Playbook (backend/app/api/playbook.py + playbook/models.py +
 * playbook/wording.py, verified field-for-field against source). Every
 * Decimal field below arrives as a JSON string, never a float (same
 * project-wide convention `bars.py`'s doc comment states and `types.ts`'s own
 * header restates) — `reference_price`/`limit_low`/`limit_high`/`cost`/
 * `close`/`peak_close`/`unrealized_pct`/`open_price` are all `Decimal | None`
 * server-side with no explicit `str()` cast in most cases (pydantic v2
 * serializes `Decimal` as a JSON string by default), so they are typed
 * `string | null` here exactly like `PositionInput.quantity`/`avg_cost`.
 * ==========================================================================*/

/** Backend `Action` (app/playbook/models.py). */
export type PlaybookAction = "buy" | "sell" | "defer" | "skip" | "none";

/** Backend `Mode` (app/playbook/models.py) — 正常／防守／全凍結／緊急出清後凍結／待確認規則集. */
export type PlaybookMode = "normal" | "defense" | "frozen" | "emergency_frozen" | "unconfirmed";

/** Backend `BatchStatus` (app/playbook/models.py). */
export type PlaybookBatchStatus = "planned" | "open" | "closed" | "skipped";

/** Backend `DirectiveStatus` (app/playbook/models.py) — CEO 裁決七 T+1 outcome. */
export type PlaybookDirectiveStatus = "pending" | "executed" | "missed";

/** Backend `RuleId` (app/playbook/models.py), verbatim. */
export type PlaybookRuleId =
  | "R1"
  | "R2"
  | "R3"
  | "R4"
  | "S1"
  | "S2"
  | "S3"
  | "P1"
  | "P2"
  | "P3"
  | "M1"
  | "IRON1"
  | "EMERGENCY"
  | "REBALANCE";

/** Backend `Directive` (app/playbook/models.py). */
export interface PlaybookDirective {
  symbol: string;
  batch_no: number | null;
  action: PlaybookAction;
  shares: number;
  rule_id: PlaybookRuleId;
  //: 最小事實陳述 rendered server-side (公式與輸入來源逐字可見, R1) — never
  //: re-derived or paraphrased client-side.
  rule_summary: string;
  data_date: string;
  execution_date: string;
  reference_price: string | null;
  limit_low: string | null;
  limit_high: string | null;
  //: Why the band is what it is, or 「停損不設滑價帶」 — always backend text.
  limit_note: string;
  data_status: string;
  source: string;
  //: The data layer's own sentence about the series this line was decided on
  //: (served from cache, spliced from more than one source — ADR-0009 D-7),
  //: persisted with the line; `null` when there was nothing to say.
  data_reason: string | null;
  status: PlaybookDirectiveStatus;
}

/**
 * Backend `DirectiveLine` (app/api/playbook.py) — a directive plus its
 * server-rendered one-line form (`wording.directive_line`), "so the UI cannot
 * re-word it" (backend's own doc comment). `line` is the single source for
 * 動作／股數／規則／依據資料日／預定執行日／參考價 — the frontend never
 * reconstructs this sentence from the raw `directive` fields.
 */
export interface PlaybookDirectiveLine {
  line: string;
  directive: PlaybookDirective;
  //: W-B2L for a sell line of a labeled batch, in a field of its own — never
  //: part of `line` (ADR-0034 補充一 S-3 第 4 點; ADR-0035 補充四 2.2(b)/(d)).
  //: Owner N-168: non-null only on an S/P/EMERGENCY sell of a batch carrying
  //: W-B2 — W-B2L; on an S2 line (`batch_no` null) of a symbol with such a
  //: batch it is W-B2LS (+ W-B2LSr) or W-B2LSf instead, already composed.
  //: Render it verbatim on the same row as `line`, unfolded, never as a tooltip.
  //: Optional because an older backend does not send it; a missing key reads as `null`.
  entry_before_exit_note?: string | null;
}

/** Backend `SettledLineResponse` (app/api/playbook.py). */
export interface PlaybookSettledLine {
  directive_id: number;
  line: string;
  status: string;
  open_price: string;
  directive: PlaybookDirective;
  //: ADR-0051 Decision 11: the outcome in words, rendered verbatim after `line`.
  //: Optional only because an older backend does not send it — then nothing is
  //: rendered and nothing is written in its place.
  result_text?: string;
}

/** Backend `UnsettledLineResponse` (app/api/playbook.py). */
export interface PlaybookUnsettledLine {
  directive_id: number;
  line: string;
  reason: string;
  directive: PlaybookDirective;
}

/** Backend `SettlementResponse` (app/api/playbook.py) — `POST /settle` and `TodayResponse.settlement`. */
export interface PlaybookSettlementResponse {
  settled_on: string;
  executed: number;
  missed: number;
  settled: PlaybookSettledLine[];
  unsettled: PlaybookUnsettledLine[];
  //: Every unsettled line's reason, plus the rendered SETTLEMENT_SUMMARY /
  //: SETTLEMENT_NOTHING_PENDING sentence as the last entry (app/playbook/service.py
  //: `settle_pending`, verified) — rendered here as-is, never recomposed.
  warnings: string[];
  as_of: string;
}

/**
 * Backend `FastMarketState` (app/playbook/models.py) — CEO 裁決六. `reason`
 * is the backend-rendered measurement sentence (`wording.fast_market_reason`)
 * when the state was actually measured today; `null` is possible even while
 * `active` is `true` on a carried-forward verdict, per the backend model doc.
 */
export interface PlaybookFastMarketState {
  active: boolean;
  annualized_vol_20d: number | null;
  large_move_days: number;
  reason: string | null;
  carried_forward: boolean;
  measured_on: string | null;
  //: The backend-rendered 沿用／尚無前次判定 sentence
  //: (`wording.FAST_MARKET_CARRIED_NOTE` / `FAST_MARKET_NO_HISTORY_NOTE`) on a
  //: carried-forward verdict, `null` on a measured one. It is the explanation
  //: an `active` badge with no `reason` has to render next to it.
  carried_note: string | null;
}

/**
 * Backend `ExitConfirm` (app/playbook/models.py) — the EMERGENCY_EXIT
 * confirmation facts, recomputed on every `/today` response from the rule
 * parameters in force and the trading calendar. `checks` is the rendered
 * output of `wording.exit_confirm_checks` (the four risk-compliance-approved
 * sentences with this day's numbers already substituted), so the confirmation
 * modal renders them verbatim and never mirrors `freeze_days` itself.
 */
export interface PlaybookExitConfirm {
  freeze_days: number;
  //: 預計恢復日 (ISO date), counted `freeze_days` trading days ahead.
  freeze_until: string;
  checks: string[];
}

/**
 * Backend `PlaybookCap1Disclosure` (app/api/playbook_cap1_wording.py) — the
 * 排程台 × 第 1 條 disclosure (N-155, ADR-0031), carried by `/today`,
 * `/rule-set` and `/confirm-rules`. Every string arrives fully rendered:
 * `title` and `lines` are rendered verbatim and in order, never re-composed,
 * re-computed, compared or wrapped in a sentence of the client's own (AV-13).
 * Whether it is shown never depends on `mode` or on any of these values; there
 * is deliberately no comparison or status field to branch on.
 *
 * The backend also sends `rules_version` (an integer kept for backend-side
 * reconciliation only, never displayed); it is left out of this type so the
 * disclosure carries nothing but strings (F-3).
 */
export interface PlaybookCap1Disclosure {
  //: 區塊標題, sent by the backend so no heading is hard-coded client-side.
  title: string;
  //: Sentences ① to ④ with every number already filled in; a missing value
  //: already has its 讀取失敗 sentence swapped in. Never empty.
  lines: string[];
  //: The per-target share as rendered into ① (e.g. `"14%"`); `null` when it
  //: cannot be computed. Already inside `lines` — not for separate display.
  per_target_pct: string | null;
  //: The cap-1 setting as rendered into ② (e.g. `"10%"`); `null` when the
  //: setting could not be read. Already inside `lines`.
  cap1_pct: string | null;
  //: 1 ÷ n_targets as rendered into ③ (e.g. `"20%"`); `null` when it cannot
  //: be computed. Already inside `lines`.
  per_target_book_pct: string | null;
}

/**
 * Backend `CashFloorGapNoticeResponse` (app/api/playbook.py). One paragraph per
 * string; the `steps` strings already carry their numbering.
 */
export interface PlaybookCashFloorGapNotice {
  lead: string;
  steps: string[];
  footnotes: string[];
}

/** Backend `RecentSettlementKind` (app/playbook/models.py). Never shown on screen. */
export type PlaybookRecentSettlementKind =
  | "buy_recorded"
  | "buy_missed"
  | "buy_no_batch_number"
  | "buy_batch_not_found"
  | "buy_not_opened"
  | "buy_multiple_fills"
  | "buy_missed_no_batch"
  | "stop_sell_executed"
  | "s2_moved"
  | "s2_nothing_moved"
  | "s2_no_move_record"
  | "profit_sell_executed"
  | "profit_sell_missed"
  | "unclassified";

/**
 * Backend `RecentSettlementRow` (app/playbook/models.py, ADR-0051). The client
 * renders `text` and `notes` verbatim and builds nothing from the other fields.
 */
export interface PlaybookRecentSettlementRow {
  directive_id: number;
  symbol: string;
  batch_no: number | null;
  action: "buy" | "sell";
  rule_id: string;
  //: Ordered shares, never the shares the book moved.
  shares: number;
  execution_date: string;
  status: "executed" | "missed";
  open_price: string | null;
  settled_on: string | null;
  kind: PlaybookRecentSettlementKind;
  text: string;
  notes: string[];
}

/** Backend `RecentSettlementsBlock` — `TodayResponse.recent_settlements`. */
export interface PlaybookRecentSettlementsBlock {
  state: "listed" | "empty" | "unavailable";
  rule_set_confirmed: boolean;
  window_start: string;
  window_end: string;
  window_degraded: boolean;
  heading: string;
  notes: string[];
  rows: PlaybookRecentSettlementRow[];
  //: Set only when `undated_rows` is not empty.
  undated_note: string | null;
  undated_rows: PlaybookRecentSettlementRow[];
}

/** Backend `TodayResponse` (app/api/playbook.py) — `GET /api/playbook/today`. */
export interface PlaybookTodayResponse {
  data_date: string;
  execution_date: string;
  mode: PlaybookMode;
  //: Server-rendered Chinese label (`wording.MODE_LABELS`) — never mapped
  //: client-side from the raw `mode` enum.
  mode_label: string;
  //: Server-rendered mode explanation sentence (`wording.MODE_REASON_*`).
  mode_reason: string;
  is_schedule_day: boolean;
  fast_market: PlaybookFastMarketState;
  rules_version: number;
  //: 生效日 of the rule version in force (`RuleParams.effective_date` of the
  //: stored row, never a derived date); `null` when no stored row answers.
  rules_effective_date: string | null;
  //: §6 頁面免責句 — three server-rendered sentences in a fixed order
  //: (`wording.page_summary`, 四輪收斂裁決 題 11), shown above the ledger,
  //: never collapsed and never re-composed client-side.
  page_summary: string[];
  directives: PlaybookDirectiveLine[];
  snapshot: PlaybookBatchSnapshot[];
  warnings: string[];
  //: 題 12 完整性旗標: every R/S/P input was available and every series was
  //: evaluated. Only then does an empty `directives` mean 「無任何規則命中」.
  rules_fully_evaluated: boolean;
  //: `wording.NO_RULE_HIT_NOTE`, sent **only** on a day the flag above is true
  //: and the ledger is empty; `null` otherwise (and absent on an older backend,
  //: which the UI treats the same way — see `noDirectiveNote`).
  no_directive_note: string | null;
  //: 風控 R2 常駐歸屬語, or the 情境 1 blocking sentence; `null` only on the
  //: pure-engine path no response actually reads (backend doc comment) — the
  //: UI still treats `null` as "render nothing" per the EMPTY contract.
  attribution: string | null;
  //: The T+1 settlement that ran before this evaluation (CEO 裁決七); `null`
  //: only when no settlement run has ever happened for this book.
  settlement: PlaybookSettlementResponse | null;
  //: EMERGENCY_EXIT Step 2 的核取句與凍結事實; the backend fills this on every
  //: service path (including 待確認規則集), so `null` means the response itself
  //: was degraded — see `EXIT_CONFIRM_FALLBACK_CHECKS` for what renders then.
  exit_confirm: PlaybookExitConfirm | null;
  //: 排程台 × 第 1 條 disclosure, from the rule parameters this evaluation ran
  //: with. Optional only because an older backend does not send it — then
  //: nothing is rendered and nothing is written in its place.
  cap1_disclosure?: PlaybookCap1Disclosure;
  //: Cash-floor gap disclosure (風控 RC-2287), rendered verbatim. The backend
  //: always sends it; optional only because an older backend does not.
  cash_floor_gap_notice?: PlaybookCashFloorGapNotice;
  //: ADR-0051: recently judged lines, on every `/today`. The backend always
  //: sends it; optional only because an older backend does not.
  recent_settlements?: PlaybookRecentSettlementsBlock;
  as_of: string;
  //: ADR-0035 補充四 2.2(a)/(d) (切面): three in-flight lists, each in a field of
  //: its own and never mixed into `directives` or each other (ADR-0034 補充一
  //: S-3 第 6 點). Optional because an older backend does not send them; a
  //: missing key reads as `[]`. No view renders them yet.
  //: Owner N-171 (ADR-0039 Decision 1): every unsettled EMERGENCY sell on an open
  //: batch -- covering, stale and unclassified alike -- by symbol, batch_no,
  //: execution_date, id. Raw data: no view renders text from it (補充一 S-1 第 4 點).
  pending_exit_directives?: PlaybookDirectiveLine[];
  //: Owner N-168 (ADR-0034 補充一 S-3 第 6 點): W-B1 類.
  entry_before_exit_directives?: PlaybookDirectiveLine[];
  //: Owner N-168 (ADR-0034 補充一 S-3 第 6 點): G1 擋下類.
  entry_before_exit_blocked_directives?: PlaybookDirectiveLine[];
  //: Owner N-171 (ADR-0039 Decision 1, additive): the pending-exit block,
  //: composed server-side. Optional because an older backend does not send it;
  //: a missing key or `null` renders nothing at all (C1, C14). Render only when
  //: the query succeeded and this is non-null, in the order the backend gives —
  //: never re-sorted, filtered or re-worded, and never from
  //: `pending_exit_directives`, which is raw data (C22).
  pending_exit_block?: PlaybookPendingExitBlock | null;
}

/** Which kind a pending-exit row / section is (ADR-0039 Decision 1). */
export type PlaybookPendingExitCoverage = "covering" | "stale" | "unclassified";

/**
 * Backend `PendingExitRowResponse` (app/api/playbook.py). Render `text`, then
 * `notes` in list order, then `entry_before_exit_note` when non-null — the
 * fixed same-row order of ADR-0039 補充一 S-1 第 4 點.
 */
export interface PlaybookPendingExitRow {
  symbol: string;
  batch_no: number;
  //: The batch's `remaining_shares` as read; never a sum of lines.
  shares: number;
  coverage: PlaybookPendingExitCoverage;
  //: 風控 P-2; `null` on an unclassified (unauthored) row.
  batch_has_covering: boolean | null;
  //: ISO dates, de-duplicated, ascending.
  execution_dates: string[];
  //: A-5, or `EMERGENCY_EXIT_STALE_ITEM` on a stale row.
  text: string;
  //: Same-row notes, already ordered: [A-6], [A-15]; or A-11/A-12, [A-15].
  notes: string[];
  //: W-B2L (N-168); `null` until N-168 lands — then nothing is rendered for it.
  entry_before_exit_note: string | null;
}

/** Backend `PendingExitSectionResponse`: `label` (when non-null), `lead`, then `rows`. */
export interface PlaybookPendingExitSection {
  kind: PlaybookPendingExitCoverage;
  //: A-7 or A-8; `null` means no label is rendered.
  label: string | null;
  //: A-3, A-9 or A-4.
  lead: string;
  rows: PlaybookPendingExitRow[];
}

/**
 * Backend `PendingExitBlockResponse` — the pending-exit block, titled A-1 (ADR-0039 Decision 1, 5).
 * Order: `title`, `lead_template` with `{read_at}` replaced exactly once by
 * `formatDateTime(as_of)` of the same response (Decision 16 P-8, C19), each
 * section in list order, then `closing_notes` in list order.
 */
export interface PlaybookPendingExitBlock {
  title: string;
  lead_template: string;
  sections: PlaybookPendingExitSection[];
  closing_notes: string[];
}

/** Backend `BatchSnapshot` (app/playbook/models.py) — one row of 部位快照. */
export interface PlaybookBatchSnapshot {
  symbol: string;
  batch_no: number;
  status: PlaybookBatchStatus;
  entry_date: string | null;
  cost: string | null;
  close: string | null;
  remaining_shares: number;
  peak_close: string | null;
  //: (close - cost) / cost **already expressed in percent** (e.g. `"12.34"`
  //: means +12.34%) — unlike `AdviceCard`'s plain-number percent fields, this
  //: is a stringified `Decimal` already scaled, so `formatPercent` (which
  //: multiplies by 100) must not be used here; see `formatScaledPercent`.
  unrealized_pct: string | null;
  //: ADR-0034 補充一 S-3 第 3 點 (N-168), additive; optional because an older
  //: backend does not send them, and a missing key reads as `null`.
  //: The stored L4 fact (ISO date of the exit that stamped the buy); raw data,
  //: kept after the batch closes. Never render text from it.
  entry_before_exit_on?: string | null;
  //: W-B2 `ENTRY_BEFORE_EXIT_LABEL`, non-null only while the batch is open and
  //: labeled. Render verbatim; never shortened or cut off (風控 回審 if it does not fit).
  entry_before_exit_label?: string | null;
  //: W-B2L `ENTRY_BEFORE_EXIT_NOTE`, same condition: on the same batch row,
  //: right after `entry_before_exit_label`, unfolded, never as a tooltip.
  entry_before_exit_note?: string | null;
}

/**
 * Backend `RuleTextItem` (app/api/playbook.py) — one rule's restatement with
 * the thresholds of the version in force already substituted
 * (`wording.rule_text`). Rendered verbatim; the client never composes a rule
 * summary of its own.
 */
export interface PlaybookRuleTextItem {
  rule_id: string;
  text: string;
}

/**
 * Backend `RuleParamItem` (app/api/playbook.py) — one threshold of the version
 * in force. `field` is the backend `RuleParams` field name verbatim (an
 * identifier, not a label): the backend's own doc comment states that naming
 * each threshold in prose would invent user-facing wording nobody approved.
 */
export interface PlaybookRuleParamItem {
  field: string;
  value: string;
}

/**
 * Backend `RuleSetResponse` (app/api/playbook.py) — the answer of both
 * `GET /api/playbook/rule-set` and `POST /api/playbook/confirm-rules`, always
 * describing the state *after* the call ran.
 */
export interface PlaybookRuleSetResponse {
  //: 風控 R2 authorship record; `false` is the 歸屬語情境 1 block that stops
  //: `GET /today` from producing any rule-driven directive.
  user_authored: boolean;
  //: `null` while unauthored — a system default's version number is not the
  //: user's rule set version, and is never shown as one.
  rules_version: number | null;
  //: 生效日 of the stored row in force; `null` when no stored row answers.
  rules_effective_date: string | null;
  //: 風控 R2 常駐歸屬語 or the 情境 1 blocking sentence, rendered server-side.
  attribution: string;
  rules: PlaybookRuleTextItem[];
  params: PlaybookRuleParamItem[];
  //: `deploy_ratio` of the version in force, already written the way the
  //: approved 資金用途句 shows it: the percentage **with its `%` sign**
  //: (`"70%"`). Substituted as it stands — the client never multiplies by 100
  //: and never appends a `%` of its own (五輪定稿 ④).
  deploy_ratio_pct: string;
  //: 排程台 × 第 1 條 disclosure, from the same parameter version as `params`.
  //: Optional only because an older backend does not send it — then nothing
  //: is rendered and nothing is written in its place.
  cap1_disclosure?: PlaybookCap1Disclosure;
  //: The recorded capital and its provenance (CEO 裁決 D-2) — stringified
  //: `Decimal`s, same convention as every other money field here.
  cash: string;
  total_deploy: string;
  total_deploy_set_at: string | null;
  total_deploy_source: string | null;
  as_of: string;
}

/**
 * Body of `POST /api/playbook/confirm-rules`. `capital` is sent as a **string**
 * so the `Decimal` round-trips exactly (project-wide money convention); the
 * backend refuses anything ≤ 0 with a 422. No threshold may be sent: the rule
 * set being confirmed is the one already in force (鐵律④).
 */
export interface PlaybookConfirmRulesInput {
  capital: string;
}

/** Backend `EmergencyExitResponse` (app/api/playbook.py) — `POST /api/playbook/emergency-exit`. */
export interface PlaybookEmergencyExitResponse {
  executed_at: string;
  execution_date: string;
  total_shares: number;
  freeze_until: string;
  //: `wording.EMERGENCY_EXIT_RESULT`, `EMERGENCY_EXIT_ALREADY_PENDING` or
  //: `EMERGENCY_EXIT_EMPTY` (ADR-0033 C-8), fully rendered with any 風控 N-166
  //: notes already appended.
  message: string;
  mode_reason: string;
  //: EMERGENCY_EXIT 專用歸屬語 (`wording.EXIT_ATTRIBUTION`, or
  //: `EXIT_ATTRIBUTION_MIXED` / `EXIT_ATTRIBUTION_PRIOR` when earlier lines are
  //: described); `null` only when the message describes no line (no batch
  //: held) — the EMPTY contract again.
  attribution: string | null;
  //: Only the lines this call wrote (ADR-0033 C-7).
  directives: PlaybookDirectiveLine[];
  //: Earlier, still unsettled EMERGENCY lines that still cover the other held
  //: batches under 判準 Z (CEO #87／#89) — every one of them, so a batch logged
  //: twice before N-166 shows both, as the message's date list does (ADR-0033
  //: C-7, 風控 2026-10-31 第二次裁示 第 2 項). Lines that no longer cover are not
  //: here; `message` discloses them (S10).
  //: Additive; nothing is required to render it, and any view that does must
  //: list them all (or go to 風控 first).
  pending_directives: PlaybookDirectiveLine[];
  warnings: string[];
  as_of: string;
  //: ADR-0034 C-B4 (補充一 S-3 第 6 點, N-168), additive: the pending R buys this
  //: exit read under its lock and stamped, one per K1 — W-B1 類, then G1 擋下類.
  //: Raw data: `message` already states them (W-B1, W-B1b); never mixed into
  //: `directives` or `pending_directives`. Optional because an older backend
  //: does not send them; a missing key reads as `[]`.
  entry_before_exit_directives?: PlaybookDirectiveLine[];
  entry_before_exit_blocked_directives?: PlaybookDirectiveLine[];
}

/* --- Kelly input (ADR-0006 D-8, C5, backend/app/api/kelly.py + app/kelly/models.py) --- */

/**
 * Backend `KellySource` (app/kelly/models.py). `manual` — typed by the user;
 * `backtest` — imported and untouched since; `backtest_overridden` — imported,
 * then hand-edited (the import's own numbers stay on the row, see
 * `KellyInputRow.backtest_win_rate` / `backtest_payoff_ratio`).
 */
export type KellySource = "manual" | "backtest" | "backtest_overridden";

/** Backend `KellyFreshness` (app/kelly/models.py). "Never entered" is the absence of a row, not a freshness. */
export type KellyFreshness = "fresh" | "ageing" | "expired";

/** Backend `KellyGateReasonCode` (app/kelly/models.py) — one reason per import gate (D-3). */
export type KellyGateReasonCode =
  | "low_round_trips"
  | "low_win_trips"
  | "low_loss_trips"
  | "pb_none"
  | "symbol_mismatch"
  | "insufficient_data";

/**
 * Backend `KellyInputRow` (`app/kelly/models.py`) — one stored Kelly input row,
 * verbatim field-for-field. Every provenance/interval field is `null` for a
 * manual row; only `source == "backtest"` populates the FR-5 sample columns.
 * These raw numeric fields (`win_rate`, `p_ci_low`, …) are **never** formatted
 * client-side (約束 21/落地條件 3) — every value a screen shows is read from
 * `KellyDisclosuresView` instead, which carries the same numbers already
 * rendered as approved strings. This type exists so a caller can read
 * identity/provenance facts (`source`, `strategy_id`, `updated_at`) that have
 * no formatted counterpart of their own.
 */
export interface KellyInputRow {
  symbol: string;
  market: Market;
  win_rate: number;
  payoff_ratio: number;
  source: KellySource;
  backtest_win_rate: number | null;
  backtest_payoff_ratio: number | null;
  strategy_id: string | null;
  window_start: string | null;
  window_end: string | null;
  oos_start_date: string | null;
  oos_end_date: string | null;
  produced_at: string | null;
  rates_verified: boolean | null;
  dividend_reason_code: string | null;
  adjust_dividends: boolean | null;
  oos_round_trips: number | null;
  oos_win_trips: number | null;
  oos_loss_trips: number | null;
  oos_excluded_boundary_trips: number | null;
  oos_open_trip_at_end: number | null;
  oos_observations: number | null;
  p_ci_low: number | null;
  p_ci_high: number | null;
  f_star: number | null;
  f_star_ci_low: number | null;
  f_star_ci_high: number | null;
  bootstrap_seed: number | null;
  bootstrap_draws: number | null;
  bootstrap_degenerate_no_loss_draws: number | null;
  bootstrap_degenerate_no_win_draws: number | null;
  spec_hash: string | null;
  low_sample_warning: boolean | null;
  k_observed_at_write: number | null;
  updated_at: string;
}

/** Backend `KellyInputView` (`app/api/kelly.py`) — one row plus its ageing verdict. */
export interface KellyInputView {
  item: KellyInputRow;
  //: Plain `YYYY-MM-DD` (6-A) or `null` when the row has no anchor at all.
  anchored_at: string | null;
  age_days: number | null;
  freshness: KellyFreshness;
  as_of: string;
}

export interface KellyInputListView {
  items: KellyInputView[];
  as_of: string;
}

/** Backend `KellyManualInput` (`app/kelly/models.py`) — the `PUT` body. */
export interface KellyManualInput {
  win_rate: number;
  payoff_ratio: number;
}

/** Backend `KellyDetailRow` (`app/api/kelly.py`) — one FR-5 row: an approved label, a finished value. */
export interface KellyDetailRow {
  label: string;
  value: string | null;
  note: string | null;
}

/** Backend `KellyBacktestSampleDetail` (`app/api/kelly.py`) — 任務 3 (FR-5), `source == "backtest"` only (條件 42). */
export interface KellyBacktestSampleDetail {
  intro: string;
  rows: KellyDetailRow[];
}

/** Backend `KellyEffectiveCapView` (`app/api/kelly.py`) — 落地條件 6's partner to `f_star_interval`. */
export interface KellyEffectiveCapView {
  label: string;
  value: string;
}

/**
 * Backend `KellyOriginalValuesView` (`app/api/kelly.py`) — 任務 7: the imported
 * pair kept beside an overridden effective one. **Closed at five fields**
 * (第十三輪 required, tech-architect 附註二/條件 92 二擇一, landed `38c6207`):
 * two numbers, two labels, one sentence — no period, timestamp or ordering.
 * 任務 8's OOS-period label was drafted and then withdrawn in the same round
 * that closed this shape, so this type never carried it.
 */
export interface KellyOriginalValuesView {
  statement: string;
  win_rate_label: string;
  win_rate: string;
  payoff_ratio_label: string;
  payoff_ratio: string;
}

/**
 * Backend `KellyOverwriteNoticeView` (`app/api/kelly.py`) — 條件 53/68/71-83:
 * the before-overwrite dialog. `body` is three paragraphs **as separate list
 * items** in the approved order (條件 82/93) — never joined into one string,
 * so a caller cannot flatten 段二's visual weight by concatenating it with its
 * neighbours.
 */
export interface KellyOverwriteNoticeView {
  title: string;
  body: string[];
  confirm_label: string;
  cancel_label: string;
}

/**
 * Backend `KellyDeleteNoticeView` (`app/api/kelly.py`, landed `dada382`) —
 * 條件 109-115 (第十五輪): the before-delete dialog, shaped identically to
 * `KellyOverwriteNoticeView` (same four fields, same reason: every part is
 * approved copy, none of it assembled by a client). Three variants by source
 * (manual/backtest share a base; `backtest_overridden` names the kept
 * original pair explicitly, 條件 111) — `null` only when there is no row to
 * delete (`kelly_input === null`).
 *
 * **Alignment**: this app's `useState`/render code was written against this
 * shape while the backend half was in flight (coordinator instruction: "先以
 * 型別對接+測試 mock,dev push 後 rebase 對齊"). The two now agree — the
 * landed model carries these four field names exactly, compared field by
 * field when it landed.
 */
export interface KellyDeleteNoticeView {
  title: string;
  body: string[];
  confirm_label: string;
  cancel_label: string;
}

/**
 * Backend `KellyDisclosuresView` (`app/api/kelly.py`) — every slot of one
 * Kelly screen, already decided server-side (落地條件 3). `null` means "this
 * slot is not shown", never "the client picks something" — 約束 21 forbids a
 * caller from judging freshness, rewriting, truncating or composing any of
 * this text.
 *
 * `import_trigger_label` (條件 102/103, landed `38c6207`): the always-present
 * visible text/`aria-label` for the control that starts an import — present
 * in all four source cells (absent/manual/backtest/overridden) and not part
 * of `overwrite_notice`, which two of the four do not have.
 *
 * `delete_notice` (條件 109-115, 第十五輪, landed `dada382`): the
 * delete-confirmation dialog, `null` exactly when there is no row (mirrors
 * the old `current !== null` gate this app used to render a delete button on
 * directly).
 *
 * `original_values_entry_label` / `original_values_return_label` (條件
 * 116/117, 第十五輪, landed `dada382`): the Traditional-Chinese labels
 * for the original-values view's own entry ("查看原始回測值") and return
 * ("返回") controls — kept as siblings of `original_values` rather than
 * fields on `KellyOriginalValuesView` itself, because that view's own
 * contents are closed at five fields (第十三輪 required) and these two labels
 * are chrome about *navigating to* the view, not part of the view's own
 * disclosure content. 條件 117 requires both null exactly when
 * `original_values` is null ("同真值"); the backend asserts that coupling at
 * source in `test_the_original_values_controls_track_the_view_they_lead_to`
 * (`backend/tests/test_api_kelly_disclosures.py`), and
 * `kellyDisclosuresPanel.test.ts` covers this app's rendering of it.
 */
export interface KellyDisclosuresView {
  import_trigger_label: string;
  /**
   * Plan D (CEO #62, 2026-10-26): while new Kelly input is frozen, the label
   * both write controls show instead (import trigger, manual submit), each
   * disabled; `null` when writes are open. The refusal itself is the
   * server's (409 on `PUT` and `import-backtest`).
   */
  writes_paused_label: string | null;
  freshness_badge_label: string;
  source_statement: string | null;
  source_label: string | null;
  win_rate_disclosure: string | null;
  manual_input_disclosure: string | null;
  manual_input_tooltip: string | null;
  selection_bias: string | null;
  walk_forward: string | null;
  f_star_interval: string | null;
  effective_cap: KellyEffectiveCapView | null;
  /**
   * ADR-0032 (N-156, 風控 第 4 項): the line beside `effective_cap`'s value, at
   * the value's own size; `null` whenever `effective_cap` is, and when only
   * `net_worth` fell back. Verbatim.
   */
  settings_fallback_notice: string | null;
  boundary_exclusion: string | null;
  sample_detail: KellyBacktestSampleDetail | null;
  original_values: KellyOriginalValuesView | null;
  original_values_entry_label: string | null;
  original_values_return_label: string | null;
  overwrite_notice: KellyOverwriteNoticeView | null;
  delete_notice: KellyDeleteNoticeView | null;
  k_observed: number;
  k_distinct_specs: number;
}

/** Backend `KellyInputDisclosuresView` (`app/api/kelly.py`) — `GET /api/kelly-inputs/{symbol}/disclosures`. */
export interface KellyInputDisclosuresView {
  kelly_input: KellyInputView | null;
  disclosures: KellyDisclosuresView;
  as_of: string;
}

/**
 * Backend `KellyImportRefusal` (`app/api/kelly.py`) — the body of a refused
 * `POST .../import-backtest` (422). `frame` (d-1 元件 A) only for the three
 * sample-size reason codes (落地條件 13); `attempt_logged` (元件 B) and
 * `selection_bias` (3-A, same-screen requirement) travel with every refusal.
 */
export interface KellyImportRefusal {
  reason_code: KellyGateReasonCode;
  message: string;
  frame: string | null;
  attempt_logged: string;
  selection_bias: string | null;
  k_observed: number;
  k_distinct_specs: number;
}

/* ============================================================================
 * 族群動能排行 (backend `app/sectors/models.py` + `app/api/sectors.py`,
 * ADR-0012 D-10, verified field-for-field against source; D-10 is the single
 * naming authority — do not rename to match an earlier methodology draft).
 * `GET /api/sectors/momentum` — the homepage sector-momentum card (第四波,
 * `work/stock-desk-族群動能-派工單.md` §12/§13).
 * ==========================================================================*/

/** Backend `GateStatus` (app/sectors/models.py). */
export type SectorGateStatus = "passed" | "failed" | "not_evaluated";

/** Backend `NotEvaluatedReason` (app/sectors/models.py) — NE-1..NE-8 + `pending_review`. */
export type SectorNotEvaluatedReason =
  | "pit_history_missing" // NE-1
  | "accumulating" // NE-2
  | "fee_unverified" // NE-3
  | "stale_recompute" // NE-4
  | "version_mismatch" // NE-5
  | "data_quality" // NE-6
  | "lookahead_tests_failed" // NE-7
  | "demo_data" // NE-8
  | "pending_review";

/** Backend `ReasonCode` (app/sectors/models.py) — why one sector is excluded. */
export type SectorReasonCode =
  | "unranked_category"
  | "too_few_members"
  | "low_coverage"
  | "ex_dividend_exclusion";

/** Backend `PitGap` (app/sectors/models.py) — fixed output order (C-40). */
export type SectorPitGap = "pit_universe" | "pit_classification" | "pit_ex_dividend" | "de5_unverified";

/** Backend `InsufficientReason` (app/sectors/models.py) — fixed evaluation order (C-42). */
export type SectorInsufficientReason =
  | "as_of_unknown"
  | "ex_dividend_feed_gap"
  | "overall_completeness_low"
  | "computable_ratio_low"
  | "no_sector_computable";

/** Backend `GateName` (app/sectors/models.py). */
export type SectorGateName = "G1" | "G2" | "G3" | "G4" | "G5" | "G6";

/** Backend `Accumulation` (app/sectors/models.py) — always present. */
export interface SectorAccumulation {
  accumulated_samples: number;
  //: D0; `null` before D0 -> front end uses risk sentence 2' (派工單 §8-3).
  accumulation_start: string | null;
  required_samples: number;
}

/**
 * Backend `HistoricalStat` (app/sectors/models.py) — rank 1 only, forward_pit
 * only; `null` unless `gate_status` is `passed`/`failed` (A class, C-23).
 */
export interface SectorHistoricalStat {
  rank_scope: "rank_1";
  method_version: string;
  m_at_evaluation: number;
  sample_count: number;
  effective_sample_count: number;
  beat_count_net: number;
  beat_count_gross: number;
  //: q_net: the main-view comparator (risk §5-2, decided).
  base_rate_net: number;
  //: q_gross: enters the gate via `b`; detail view only.
  base_rate_gross: number;
  ci_low_net: number;
  ci_high_net: number;
  bootstrap_low_net: number;
  bootstrap_high_net: number;
  //: p_net - q_net, already in percentage points (risk §8-4 T8-2).
  delta_real: number;
  //: mean over label shuffles of (p_net - q_net), already in percentage points.
  delta_shuffle: number;
  benchmark: "equal_weight_market";
  sample_start: string;
  sample_end: string;
  stats_as_of: string;
  computed_at: string;
  run_id: string;
}

/** Backend `GateCheck` (app/sectors/models.py) — `detail` is always `null` in v1. */
export interface SectorGateCheck {
  gate: SectorGateName;
  passed: boolean;
  detail: string | null;
}

/**
 * Backend `Coverage` (app/sectors/models.py) — counts attribute each name
 * once: missing -> ex-date -> corporate action.
 */
export interface SectorCoverage {
  expected_count: number;
  calculation_count: number;
  missing_count: number;
  ex_date_excluded_count: number;
  corporate_action_excluded_count: number;
  suspended_count: number | null;
  coverage_ratio: number | null;
  completeness_ratio: number | null;
}

/**
 * Backend `ConstituentItem` (app/sectors/models.py). `held` is `null` when the
 * positions lookup failed — the front end renders no badge then (risk §6.3
 * H-2, C-34).
 */
export interface SectorConstituent {
  symbol: string;
  name: string;
  return_L: number | null;
  held: boolean | null;
}

/**
 * Backend `SectorItem` (app/sectors/models.py) — one ranked sector.
 * `constituents` is always length 3 for a ranked sector (top 2 then bottom 1,
 * C-17/C-35); `turnover_value_ratio_5_20` / `reference_taiex_return_L` are
 * detail-view only and never a ranking input (C-26).
 */
export interface SectorRankedItem {
  rank: number;
  sector_code: string;
  sector_name: string;
  sector_return_L: number | null;
  benchmark_return_L: number | null;
  rel_return_L: number | null;
  up_count: number;
  constituent_count: number;
  turnover_value_ratio_5_20: number | null;
  reference_taiex_return_L: number | null;
  coverage: SectorCoverage;
  top_contributor_share: number | null;
  single_stock_dominated: boolean;
  constituents: SectorConstituent[];
}

/** Backend `ExcludedSector` (app/sectors/models.py) — one non-ranked sector. */
export interface SectorExcludedItem {
  sector_code: string;
  sector_name: string;
  reason_code: SectorReasonCode;
  //: c = |C_g(t,L)|
  computable_count: number;
  //: e = |E_g(t)|
  expected_count: number;
  coverage: SectorCoverage;
}

/** Backend `ExcludedReasonCounts` (app/sectors/models.py) — {n1}/{n2}/{n3} of the ⑤ sentence. */
export interface SectorExcludedReasonCounts {
  too_few_members: number;
  low_coverage: number;
  ex_dividend_exclusion: number;
}

/**
 * Backend `SectorMomentumResponse[DataMeta]` (app/sectors/models.py, ADR-0012
 * D-10) — `GET /api/sectors/momentum`. Field names are D-10's, verbatim; this
 * is the single naming authority (qa re-review, dev-lead ruling 2026-09-24).
 *
 * Insufficient state (`status === "insufficient_data"`, C-43, IP-5): `sectors`
 * and `excluded_sectors` are `[]`, `historical_stat`/`gate_checks` are `null`;
 * `data_as_of`/`data_source`/`data` are still output (IP-6). The front end
 * must not render any ranking, sector name, constituent or historical
 * sentence in that state — only the `reason`, its detail sentence and the
 * standing IP-6 items (`SectorMomentumCard.tsx`, `T-27`).
 */
export interface SectorMomentumResponse {
  market: string;
  status: PayloadStatus;
  insufficient_reason: SectorInsufficientReason | null;
  reason: string | null;
  method_version: string | null;
  lookback_days: number | null;
  holding_days: number | null;
  data_as_of: string | null;
  //: Drives the standing 「僅上市」 tag (派工單 §12 核可第 2 項).
  market_scope: "twse_only";
  benchmark: "equal_weight_market";
  //: Drives the NE-8 card-level warning when `"demo_synthetic"` (C-29, IP-6).
  data_source: string;
  coverage: SectorCoverage | null;
  min_constituents: number;
  sector_coverage_threshold: number;
  overall_coverage_threshold: number;
  computable_ratio: number | null;
  computable_ratio_min: number;
  //: {x} of reason ④; already floored to one decimal (C-37) — never re-rounded.
  computable_ratio_pct_display: number | null;
  //: {x} of reason ③; already floored to one decimal (C-37) — never re-rounded.
  completeness_pct_display: number | null;
  market_expected_count: number | null;
  market_missing_count: number | null;
  market_ex_date_excluded_count: number | null;
  market_corporate_action_excluded_count: number | null;
  market_ex_date_excluded_ratio: number | null;
  ex_date_tag_ratio_min: number;
  ex_date_tag: boolean;
  //: Non-null iff `insufficient_reason === "no_sector_computable"` (C-44).
  excluded_reason_counts: SectorExcludedReasonCounts | null;
  //: Sectors shown collapsed (server constant; default 3, at most 5).
  headline_count: number;
  //: Full ranking incl. the tail; `[]` when insufficient (IP-5).
  sectors: SectorRankedItem[];
  excluded_sectors: SectorExcludedItem[];
  gate_status: SectorGateStatus;
  not_evaluated_reason: SectorNotEvaluatedReason | null;
  not_evaluated_reasons: SectorNotEvaluatedReason[];
  pit_gaps: SectorPitGap[];
  accumulation: SectorAccumulation;
  //: `null` whenever `gate_status !== "passed"/"failed"` or `status` is insufficient (C-23).
  historical_stat: SectorHistoricalStat | null;
  gate_checks: SectorGateCheck[] | null;
  fee_verified_on: string | null;
  //: Risk-approved, always rendered verbatim (never paraphrased) — the
  //: backend's own standing/insufficient-reason sentences (ADR-0012 D-8).
  disclosures: string[];
  data: DataMeta;
  as_of: string;
}
