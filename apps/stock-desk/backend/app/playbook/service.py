"""Wiring: load bars, build snapshots, run the engine, persist what it decided.

The engine is pure and the store only writes; this module is the one place that
does both, so there is exactly one path from "the market closed" to "these are
today's lines and this is the new state".

Order of a run:

1. Load daily bars for every target symbol and for 加權指數 ``^TWII`` through the
   existing degradation ladder (nothing new is fetched directly).
2. Build the trading calendar from the dates the market actually produced bars
   on, and take 依據資料日 ``T`` as the latest bar date seen.
3. Read the parameter version already effective on ``T`` (鐵律④), the batches,
   the symbol flags and the portfolio state.
4. Evaluate, then persist: schedule-state effects, then -- under one write
   lock -- the new decisions' directive log rows (風控 R16), schedule rows and
   line-bound effects (ADR-0035).

The peak close (波段最高收盤) is rolled forward before evaluation, because the
trailing stop reads it on the same day's close.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import NamedTuple

from app.data.calendar import TradingCalendar
from app.data.interface import PriceBar
from app.demo.series import DEMO_SOURCE
from app.playbook import indicators, wording
from app.playbook.engine import (
    _symbol_average_cost,
    allocate_cash_floor,
    emergency_mode_reason,
    evaluate,
    is_usable,
    new_buy_price,
    settle_directive,
)
from app.playbook.models import (
    BatchSnapshot,
    BatchState,
    BatchStatus,
    Directive,
    EmergencyExitResult,
    ExitConfirm,
    FastMarketState,
    IndexSnapshot,
    LabeledBatch,
    MarketSnapshot,
    PendingExitBlock,
    PendingExitCoverage,
    PendingExitRow,
    PendingExitSection,
    PlaybookEvaluation,
    PortfolioState,
    RebalanceResult,
    RecentSettlementsBlock,
    RuleChangeReceipt,
    RuleParams,
    RuleSetStatus,
    SettledLine,
    SettlementResult,
    UnsettledLine,
)
from app.playbook.recent_settlements import (
    build_recent_settlements,
    recent_window,
    unavailable_recent_settlements,
)
from app.playbook.store import (
    LINE_BOUND_EFFECTS,
    MARK_KIND_M1,
    MARK_KIND_SP,
    ORDER_ACTIONS,
    R_SERIES_RULE_IDS,
    SETTLED_SINCE_RULE_IDS,
    EmergencyExitState,
    EntryBeforeExitRead,
    EvaluationCommit,
    EvaluationMark,
    ExitEntryRead,
    PendingDirective,
    PendingExitRead,
    PlaybookStore,
    decision_key,
)
from app.positions.models import Market
from app.services.index import MARKET_BENCHMARK, IndexServiceResolver, load_market_benchmark
from app.services.market import MarketDataResolver, load_bars

logger = logging.getLogger(__name__)

#: Calendar days of history requested per symbol. Enough for a 25-day MA, a
#: 20-day monthly line and the 20-day volatility with holidays in between.
LOOKBACK_DAYS = 180

#: The market this rule set trades. The 加權指數 benchmark is TW's ``^TWII``.
PLAYBOOK_MARKET: Market = "TW"

#: The subject of an M1 mark (ADR-0040 Decision 9 第 3 點): the benchmark M1 reads.
M1_MARK_SUBJECT = MARKET_BENCHMARK[PLAYBOOK_MARKET].series_symbol

#: MA window for BIAS25 / S1 recovery -- the rule set's 25MA.
MA25_WINDOW = 25

#: ``total_deploy_source`` written by :meth:`PlaybookService.rebalance` (D-2).
REBALANCE_SOURCE = "quarterly_rebalance"

#: ``total_deploy_source`` written by :meth:`PlaybookService.confirm_rules` (D-2).
#: A capital figure that came from the user confirming a rule set is traceable to
#: that action and to nothing else, so it does not share ``REBALANCE_SOURCE``.
CONFIRMATION_SOURCE = "user_confirmation"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def build_calendar(*bar_groups: Sequence[PriceBar]) -> TradingCalendar:
    """A calendar of every date any loaded series produced a bar on."""
    days: set[date] = set()
    for bars in bar_groups:
        days.update(bar.date for bar in bars)
    return TradingCalendar(days)


def latest_bar_date(*bar_groups: Sequence[PriceBar]) -> date | None:
    """依據資料日 ``T``: the latest date any loaded series produced a bar on.

    ``None`` when nothing came back at all -- the caller decides what a day with
    no data is, rather than getting a date this function made up (鐵律⑤).
    """
    return max((bar.date for bars in bar_groups for bar in bars), default=None)


class LoadedSeries(NamedTuple):
    """One symbol's bars as the data ladder returned them, with its provenance."""

    bars: list[PriceBar]
    status: str
    source: str
    #: ``ProviderResult.reason`` -- carried into the snapshot and every
    #: directive issued from it (風控 2026-09-15 R3), never dropped here.
    reason: str | None = None
    #: ``ProviderResult.is_within_ttl``, carried into the snapshot untouched
    #: (ADR-0040 Decision 3): the second field a ``cached_stale`` status has to be
    #: read with (interface.py, ADR-0005 D-2).
    is_within_ttl: bool | None = None


#: What a symbol the ladder never answered for looks like.
NOTHING_LOADED = LoadedSeries([], "unavailable", "none", None)


def build_market_snapshot(
    symbol: str,
    bars: Sequence[PriceBar],
    *,
    status: str,
    source: str,
    reason: str | None = None,
    high_volatility: bool = False,
    is_within_ttl: bool | None = None,
) -> MarketSnapshot | None:
    """One symbol's snapshot, or ``None`` when no bar came back at all."""
    ordered = indicators.sorted_closes(bars)
    if not ordered:
        return None
    latest = ordered[-1]
    ma25 = indicators.moving_average(ordered, MA25_WINDOW)
    return MarketSnapshot(
        symbol=symbol,
        data_date=latest.date,
        close=latest.close,
        change_pct=indicators.change_pct(ordered),
        ma25=ma25,
        bias25=indicators.bias(latest.close, ma25),
        data_status=status,
        source=source,
        data_reason=reason,
        high_volatility=high_volatility,
        is_within_ttl=is_within_ttl,
    )


def build_index_snapshot(
    bars: Sequence[PriceBar],
    *,
    status: str,
    source: str,
    params: RuleParams,
    reason: str | None = None,
    is_within_ttl: bool | None = None,
) -> IndexSnapshot | None:
    """加權指數 snapshot: 月線, its run of closes below it, and the fast-market pair."""
    ordered = indicators.sorted_closes(bars)
    if not ordered:
        return None
    latest = ordered[-1]
    monthly = indicators.moving_average(ordered, params.index_monthly_line_window)
    return IndexSnapshot(
        data_date=latest.date,
        close=latest.close,
        monthly_line=monthly,
        days_below_monthly_line=indicators.consecutive_days_below(
            ordered, params.index_monthly_line_window
        ),
        annualized_vol_20d=indicators.annualized_volatility(ordered),
        large_move_days=indicators.large_move_days(
            ordered,
            lookback=params.fast_market_lookback_days,
            threshold=params.fast_market_move_pct,
        ),
        data_status=status,
        source=source,
        data_reason=reason,
        is_within_ttl=is_within_ttl,
    )


#: ADR-0048 Decision 1: the statuses a REBALANCE line can sum, by how pessimistic
#: their disclosure is (ADR-0005 I-3; ADR-0015 C1/C-4 put the cache above BACKUP).
#: ``is_usable`` admits nothing else; any other value raises, never maps.
REBALANCE_STATUS_ORDER: Mapping[str, int] = {"fresh": 0, "backup": 1, "cached_stale": 2}

#: Decision 5: the status of a REBALANCE line no holding's close was summed into.
REBALANCE_EMPTY_INPUT_STATUS = "unavailable"


class RebalanceProvenance(NamedTuple):
    """What a REBALANCE line states about the closes it summed (ADR-0048 Z-1)."""

    data_status: str
    data_date: date
    #: One entry per symbol, in symbol order -- what :func:`wording.rebalance_data_reason` reads.
    inputs: tuple[wording.RebalanceInput, ...]


class RebalanceBarAfterAsOfError(ValueError):
    """修訂一 M-3: a summed snapshot's bar is dated after ``as_of`` (Z-19 補充, RC-1881).

    Its own type so the log tells an M-3 stop apart from every other refusal of
    :func:`rebalance_provenance`; still a ``ValueError``, so nothing that already
    handles the refusal changes. ``late`` lists every offending symbol with its
    bar date, in symbol order -- what the same-day report has to carry.
    """

    def __init__(self, *, as_of: date, late: Sequence[tuple[str, date]]) -> None:
        self.as_of = as_of
        self.late: tuple[tuple[str, date], ...] = tuple(late)
        listed = ", ".join(f"{symbol} {day.isoformat()}" for symbol, day in self.late)
        super().__init__(
            f"rebalance_provenance: bar dated after as_of {as_of.isoformat()} (M-3): {listed}"
        )


def rebalance_provenance(
    snapshots: Sequence[MarketSnapshot], *, as_of: date
) -> RebalanceProvenance:
    """The REBALANCE line's status, 依據資料日 and per-symbol inputs (ADR-0048, 修訂一).

    ``snapshots`` are the ones actually summed into the deployed value, one per
    summed batch; a symbol held in several batches counts once. Its status is
    the most pessimistic input status (Decision 1), its date the earliest input
    bar date (Decision 3). With nothing summed: ``unavailable`` on ``as_of``
    (Decision 5), never an error -- an empty book is an ordinary quarter end
    (RC-1884).

    Raises ``ValueError`` -- before anything is written, since the caller runs
    this ahead of every store write (修訂一 M-2) -- on a status outside
    :data:`REBALANCE_STATUS_ORDER`, on a bar dated after ``as_of`` (M-3, as
    :class:`RebalanceBarAfterAsOfError` naming every late symbol), and on two
    snapshots of one symbol that disagree.

    Only :meth:`PlaybookService.rebalance` calls this (Z-1, Z-16): the rule is
    the REBALANCE line's own and is not shared with any other line (Decision 10).
    """
    late: set[tuple[str, date]] = set()
    for snapshot in snapshots:
        if snapshot.data_status not in REBALANCE_STATUS_ORDER:
            raise ValueError(
                f"rebalance_provenance: {snapshot.symbol} has status "
                f"{snapshot.data_status!r}, outside {sorted(REBALANCE_STATUS_ORDER)!r}"
            )
        if snapshot.data_date > as_of:
            late.add((snapshot.symbol, snapshot.data_date))
    if late:
        raise RebalanceBarAfterAsOfError(as_of=as_of, late=sorted(late))
    by_symbol: dict[str, wording.RebalanceInput] = {}
    for snapshot in snapshots:
        item = wording.RebalanceInput(
            symbol=snapshot.symbol,
            status=snapshot.data_status,
            reason=snapshot.data_reason,
            data_date=snapshot.data_date,
        )
        seen = by_symbol.setdefault(snapshot.symbol, item)
        if seen != item:
            raise ValueError(f"rebalance_provenance: two different snapshots of {snapshot.symbol}")
    if not by_symbol:
        return RebalanceProvenance(REBALANCE_EMPTY_INPUT_STATUS, as_of, ())
    inputs = tuple(by_symbol[symbol] for symbol in sorted(by_symbol))
    worst = max(inputs, key=lambda item: REBALANCE_STATUS_ORDER[item.status])
    earliest = min(item.data_date for item in inputs)
    return RebalanceProvenance(worst.status, earliest, inputs)


def effective_freeze_until(*, stored: date | None, computed: date) -> date:
    """The 恢復日 an exit leaves in force: the later of the two (CEO #77, C-5).

    ``computed`` is ``emergency_freeze_trading_days`` shifted from the
    submission day; ``stored`` is the 恢復日 already on the book. Taking the
    later one means an exit can extend a freeze but never shorten it -- which
    also closes the 「縮短凍結」 path a later change of the parameter would
    otherwise open (附錄 D F3). One function, so the confirmation screen and
    the exit cannot apply two different rules.
    """
    return computed if stored is None else max(stored, computed)


def build_exit_confirm(
    *,
    params: RuleParams,
    calendar: TradingCalendar,
    as_of: date,
    stored_until: date | None,
) -> ExitConfirm:
    """The EMERGENCY_EXIT confirmation facts, counted for ``as_of``.

    Computed the same way :meth:`PlaybookService.emergency_exit` computes the
    freeze it will actually apply -- ``params.emergency_freeze_trading_days``
    shifted from the *submission* day on the trading calendar, kept at the
    stored 恢復日 when that one is later (:func:`effective_freeze_until`) -- so
    a screen that renders this block states the freeze the user is about to
    get, not a mirrored default (覆審: 天數與日期皆為參數與日曆的函數，不得寫死;
    ADR-0033 C-5). When the stored date is the one kept, check 2 is 風控 S9.

    The prediction walks days after ``as_of``, which are past the last observed
    bar, so it resolves through the calendar's documented weekday fallback in
    both cases; that is the same answer the exit itself reaches on that day.
    """
    freeze_days = params.emergency_freeze_trading_days
    computed = calendar.shift(as_of, freeze_days)
    freeze_until = effective_freeze_until(stored=stored_until, computed=computed)
    return ExitConfirm(
        freeze_days=freeze_days,
        freeze_until=freeze_until,
        checks=list(
            wording.exit_confirm_checks(
                freeze_days=freeze_days,
                freeze_until=freeze_until,
                freeze_kept=freeze_until != computed,
            )
        ),
    )


def exit_line_still_covers(directive: Directive, bars: Sequence[PriceBar]) -> bool:
    """判準 Z (CEO #87／#89, 風控 2026-10-31): does this unsettled EMERGENCY sell cover its batch?

    It stops covering only when **both** hold on the symbol's loaded daily
    series: (1) a bar dated after its 預定執行日 E exists, and (2) no bar dated E
    exists (a window that does not reach E counts as "no bar"). Then the
    settlement can never stamp it -- E had no opening price while the market
    moved on -- so the exit may write a new line for the batch.

    Every other case still covers, by design:

    * E has a bar but the line is unsettled -- the exit does not settle first,
      so a user who skipped ``/today`` for a day would otherwise be sent to sell
      a second time (R10). Condition (2) is what keeps this case covered.
    * Nothing after E yet, or the load failed / came back empty -- a duplicate
      sell does more harm than an exit held back for a day; S3 says so.

    ``bars`` must be the series :meth:`PlaybookService.settle_pending` would
    use: the same loader (``_load_symbol_bars``), the same window, closed
    sessions only (the data layer drops an unfinished one). Never the weekday
    calendar, the index or another symbol. Pure, so it runs under the lock (C-3).
    """
    days = {bar.date for bar in bars}
    execution = directive.execution_date
    return execution in days or not any(day > execution for day in days)


@dataclass(frozen=True)
class ExitPlan:
    """What one EMERGENCY_EXIT decided under the write lock (ADR-0033).

    Satisfies :class:`app.playbook.store.EmergencyExitWrite`: the store writes
    ``directives`` and ``emergency_until`` from it; the rest is what the
    response describes.
    """

    #: Lines for the held batches no unsettled EMERGENCY sell still covers.
    directives: list[Directive]
    #: One EMERGENCY_EXIT_NO_DATA_NOTE per new line whose symbol had no bar (R5, RC-1710-B).
    warnings: list[str]
    #: The batches that were covered already, as read under the lock.
    covered: list[BatchState]
    #: **Every** line that still covers a covered batch under 判準 Z, oldest
    #: first (C-4). A database written before N-166 may hold two for one batch,
    #: possibly with different 預定執行日; both stay listed (風控 第二次裁示
    #: 第 2 項). Counts come from ``covered``, never from here, so they do not
    #: double. Lines that no longer cover are in ``stale`` instead.
    pending: list[PendingDirective]
    #: Held batches with unsettled EMERGENCY lines that no longer cover them
    #: (S10), whether or not another line still does (風控: 第三次出清仍列).
    stale: list[wording.ExitStale]
    rules_version: int
    #: :func:`effective_freeze_until` of the stored and the computed 恢復日.
    emergency_until: date


def _is_exit_sell(directive: Directive) -> bool:
    """An EMERGENCY_EXIT sell line -- the only kind 判準 Z, N1 and N2 speak about."""
    return directive.rule_id == "EMERGENCY" and directive.action == "sell"


def settled_result_text(item: SettledLine) -> str:
    """ADR-0051 Decision 11's sentence for one settled line.

    The engine cannot judge an EMERGENCY sell missed; if it ever does, that is logged
    and said, never raised: this runs after the settlement, and an error here would
    take today's stop-loss lines off the page with it (RC-2616).
    """
    directive = item.directive
    is_exit_sell = _is_exit_sell(directive)
    if is_exit_sell and directive.status == "missed":
        logger.error("EMERGENCY sell judged missed: directive_id=%s", item.directive_id)
    return wording.settled_result_text(
        status=directive.status, is_exit_sell=is_exit_sell, open_price=item.open_price
    )


def recent_settlements_of(evaluation: PlaybookEvaluation) -> RecentSettlementsBlock:
    """The block ``/today`` sends, which is never ``None`` (ADR-0051 Decision 2).

    Both service paths fill it. An evaluation that never read the log -- the
    pure-engine path -- may not claim there is nothing in it, so it is ``unavailable``.
    """
    if evaluation.recent_settlements is not None:
        return evaluation.recent_settlements
    return unavailable_recent_settlements(
        window=recent_window((), now=_utc_now()),
        rule_set_confirmed=evaluation.mode != "unconfirmed",
    )


class ExitBatchClass(NamedTuple):
    """One open batch and its unsettled EMERGENCY sells, split under 判準 Z.

    ``live`` still cover the batch, ``stale`` no longer do; both keep the
    order of :attr:`EmergencyExitState.covering` (oldest first). A batch with
    neither is still listed -- the exit writes it a new line.
    """

    batch: BatchState
    live: list[PendingDirective]
    stale: list[PendingDirective]


def classify_exit_batches(
    state: EmergencyExitState, series_for: Callable[[str], Sequence[PriceBar]]
) -> list[ExitBatchClass]:
    """判準 Z for every open batch of ``state``, one entry each, in batch order. Pure.

    The single place EMERGENCY sells are told apart (ADR-0039 Decision 3,
    N171-C2″): :func:`plan_emergency_exit` decides from it under the write
    lock, and ``/today``'s pending-exit block classifies with it after the
    settlement. Each line is judged by :func:`exit_line_still_covers` alone,
    on ``series_for(symbol)`` -- the exit's preloaded series, or on ``/today``
    the very series the settlement judged N1 on (``SettlementRun.loaded``), so
    the two pages of one response cannot disagree (風控 P-1). A line without a
    ``batch_no`` belongs to no batch and is in no entry.
    """
    lines: dict[tuple[str, int], list[PendingDirective]] = {}
    for item in state.covering:
        if item.directive.batch_no is not None:
            lines.setdefault((item.directive.symbol, item.directive.batch_no), []).append(item)

    classes: list[ExitBatchClass] = []
    for batch in state.open_batches:
        bars = series_for(batch.symbol)
        live: list[PendingDirective] = []
        stale: list[PendingDirective] = []
        for item in lines.get((batch.symbol, batch.batch_no), []):
            (live if exit_line_still_covers(item.directive, bars) else stale).append(item)
        classes.append(ExitBatchClass(batch=batch, live=live, stale=stale))
    return classes


def settled_series_for(loaded: Mapping[str, LoadedSeries]) -> Callable[[str], Sequence[PriceBar]]:
    """``/today``'s ``series_for`` for :func:`classify_exit_batches`: the settlement's own series.

    ``loaded`` is ``SettlementRun.loaded``; a symbol the settlement did not load
    counts as nothing loaded, which keeps every line covering (AC-N171-9). The
    pending-exit block and :func:`exit_covered_holding_notes` both classify
    through it, so the two cannot disagree on a batch (風控 P-1, RC-1725 第 2 點).
    """
    return lambda symbol: loaded.get(symbol, NOTHING_LOADED).bars


def plan_emergency_exit(
    state: EmergencyExitState,
    *,
    loaded: Mapping[str, LoadedSeries],
    params: RuleParams,
    as_of: date,
    execution_date: date,
    computed_until: date,
) -> ExitPlan:
    """Decide an EMERGENCY_EXIT from the state read under the lock. Pure.

    Called by :meth:`PlaybookStore.commit_emergency_exit` with the write lock
    held, so it touches nothing but its arguments (C-3): prices, calendar and
    parameters were loaded before the lock was taken. A batch that only
    appeared under the lock -- its symbol never preloaded -- is liquidated all
    the same, through the :data:`NOTHING_LOADED` path with a
    :data:`wording.EMERGENCY_EXIT_NO_DATA_NOTE` (risk R5, RC-1710-B), exactly
    like a symbol whose load came back empty.

    Only uncovered batches get a line (C-4 as narrowed by CEO #87／#89): a batch
    with an unsettled EMERGENCY sell that still covers it under
    :func:`exit_line_still_covers` keeps it, and it is reported instead -- with
    every such line. Lines that no longer cover are reported as ``stale``
    (S10) and are not cancelled. Which line is which is
    :func:`classify_exit_batches`'s call.
    """
    directives: list[Directive] = []
    warnings: list[str] = []
    covered: list[BatchState] = []
    stale: list[wording.ExitStale] = []
    live_ids: set[int] = set()
    for entry in classify_exit_batches(
        state, lambda symbol: loaded.get(symbol, NOTHING_LOADED).bars
    ):
        batch = entry.batch
        series = loaded.get(batch.symbol, NOTHING_LOADED)
        if entry.stale:
            stale.append(
                wording.ExitStale(
                    symbol=batch.symbol,
                    batch_no=batch.batch_no,
                    shares=batch.remaining_shares,
                    dates=tuple(item.directive.execution_date for item in entry.stale),
                )
            )
        if entry.live:
            covered.append(batch)
            live_ids.update(item.directive_id for item in entry.live)
            continue
        snapshot = build_market_snapshot(
            batch.symbol,
            series.bars,
            status=series.status,
            source=series.source,
            reason=series.reason,
        )
        if snapshot is None:
            # RC-1710-B: the sell below is written all the same, and the note says
            # so; no source clause (RC-1711), the label from RC-1671 only.
            warnings.append(
                wording.EMERGENCY_EXIT_NO_DATA_NOTE.format(
                    symbol=batch.symbol,
                    batch_no=batch.batch_no,
                    shares=batch.remaining_shares,
                    status_label=wording.data_status_label(series.status),
                    execution_date=execution_date.isoformat(),
                )
            )
        directives.append(
            Directive(
                symbol=batch.symbol,
                batch_no=batch.batch_no,
                action="sell",
                shares=batch.remaining_shares,
                rule_id="EMERGENCY",
                rule_summary=(
                    f"{wording.rule_text('EMERGENCY', params)}｜出清 {batch.remaining_shares} 股"
                ),
                data_date=snapshot.data_date if snapshot else as_of,
                execution_date=execution_date,
                reference_price=snapshot.close if snapshot else None,
                limit_low=None,
                limit_high=None,
                limit_note=wording.EMERGENCY_EXIT_NO_BAND_NOTE,
                data_status=series.status,
                source=series.source,
                data_reason=series.reason,
            )
        )
    # A line of a batch that is no longer open (a pre-N-166 duplicate whose
    # twin already settled it) covers nothing held, so it is not reported.
    return ExitPlan(
        directives=directives,
        warnings=warnings,
        covered=covered,
        pending=[item for item in state.covering if item.directive_id in live_ids],
        stale=stale,
        rules_version=params.version,
        emergency_until=effective_freeze_until(
            stored=state.emergency_until, computed=computed_until
        ),
    )


#: 風控 2026-11-01 解讀點 (c): the logged actions SAME_DAY_EARLIER_DECISIONS_DATA_GAP_NOTE
#: counts -- decisions that place no order. 買賣 lines are ``ORDER_ACTIONS``; an
#: action in neither tuple is not counted by either sentence.
DECISION_RECORD_ACTIONS: tuple[str, ...] = ("defer", "skip")


def _is_r_series(directive: Directive) -> bool:
    return directive.rule_id in R_SERIES_RULE_IDS


def g1_blocked_entries(read: EntryBeforeExitRead) -> list[PendingDirective]:
    """The in-flight buys G1 refuses, one per K1 (the smallest id).

    「批次已非 planned」 is not decided here: :attr:`EntryBeforeExitRead.blocked`
    is read by the store with G1's own condition (``store.BATCH_LEFT_PLANNED_SQL``).
    A buy with no batch row or a NULL ``batch_no`` is never in it (風控
    2026-11-01 共用定義).
    """
    lines: dict[tuple[str, int | None, str, str, str], PendingDirective] = {}
    for item in read.blocked:  # oldest first, so the first per K1 is the smallest id
        lines.setdefault(decision_key(item.directive), item)
    return list(lines.values())


def _insert_after(warnings: list[str], anchor: str, note: str) -> None:
    """Put ``note`` right after ``anchor``; at the end if ``anchor`` is not there."""
    position = warnings.index(anchor) + 1 if anchor in warnings else len(warnings)
    warnings.insert(position, note)


def holds_shares(symbol_batches: Sequence[BatchState]) -> bool:
    """The engine's 「本檔目前持有部位」 (engine.py, DATA_GAP_HOLDING_NOTE's choice)."""
    return any(batch.status == "open" and batch.remaining_shares > 0 for batch in symbol_batches)


def sp_evaluated(symbol_batches: Sequence[BatchState], snapshot: MarketSnapshot | None) -> bool:
    """Did the engine evaluate this symbol's S/P series? (ADR-0040 Decision 9 第 2 點). Pure.

    True exactly when the snapshot is there and usable -- the engine's own
    :func:`is_usable` -- and at least one batch passes the S/P batch gate of
    ``_evaluate_batch_exits`` (open, ``cost`` set, ``remaining_shares > 0``),
    which is also the condition ``_symbol_average_cost`` counts S2's shares
    by. 暫停／黑名單 only stop the R series, so they do not enter here.
    ``symbol_batches`` is the very list handed to the engine.
    """
    if snapshot is None or not is_usable(
        snapshot.data_status, snapshot.source, is_within_ttl=snapshot.is_within_ttl
    ):
        return False
    return any(
        batch.status == "open" and batch.cost is not None and batch.remaining_shares > 0
        for batch in symbol_batches
    )


def m1_evaluated(index: IndexSnapshot | None) -> bool:
    """Did ``_defense_transition`` evaluate M1? (ADR-0040 Decision 9 第 3 點). Pure.

    Its three branches: index missing or unusable, no monthly line
    (``insufficient_data``), evaluated. Not inferred from
    ``fast_market_measured_on``: 快市 is measured without a monthly line, and
    its date is the evaluation's, not the index's.
    """
    return (
        index is not None
        and is_usable(index.data_status, index.source, is_within_ttl=index.is_within_ttl)
        and index.monthly_line is not None
    )


def evaluation_marks(
    evaluation: PlaybookEvaluation,
    *,
    batches: Sequence[BatchState],
    markets: Mapping[str, MarketSnapshot],
    index: IndexSnapshot | None,
) -> list[EvaluationMark]:
    """The (甲) marks one evaluation writes (ADR-0040 Decision 9 第 2、3 點). Pure.

    ``batches`` and ``markets`` are what the engine was handed. Computed before
    :meth:`PlaybookStore.commit_evaluation`, which writes them under its lock;
    no load and no store call here (Decision 14 第 1 點).
    """
    by_symbol: dict[str, list[BatchState]] = {}
    for batch in batches:
        by_symbol.setdefault(batch.symbol, []).append(batch)
    marks: list[EvaluationMark] = []
    for symbol in sorted(by_symbol):
        snapshot = markets.get(symbol)
        if snapshot is not None and sp_evaluated(by_symbol[symbol], snapshot):
            marks.append(
                EvaluationMark(MARK_KIND_SP, symbol, evaluation.execution_date, snapshot.data_date)
            )
    if index is not None and m1_evaluated(index):
        marks.append(
            EvaluationMark(
                MARK_KIND_M1, M1_MARK_SUBJECT, evaluation.execution_date, index.data_date
            )
        )
    return marks


def _evaluated_earlier(
    kind: str,
    subject: str,
    snapshot: MarketSnapshot | IndexSnapshot | None,
    *,
    execution_date: date,
    marks: AbstractSet[EvaluationMark],
) -> bool:
    """(甲)'s rendering condition (ADR-0040 Decision 9 第 4 點), on structured fields only.

    This run's snapshot is there, ``cached_stale``, not within TTL (``is_within_ttl
    is not True``) and not demo, and a mark of
    the same kind, subject, 預定執行日 and the snapshot's own 依據資料日 existed
    before this run's commit.
    """
    return (
        snapshot is not None
        and snapshot.data_status == "cached_stale"
        and snapshot.is_within_ttl is not True
        and snapshot.source != DEMO_SOURCE
        and EvaluationMark(kind, subject, execution_date, snapshot.data_date) in marks
    )


def _replace(warnings: list[str], original: str, replacement: list[str]) -> None:
    """Put ``replacement`` where ``original`` is; at the end when it is not there."""
    if original in warnings:
        position = warnings.index(original)
        warnings[position : position + 1] = replacement
    else:
        warnings.extend(replacement)


def _gap_labels(snapshot: MarketSnapshot | None) -> tuple[str, str]:
    """``{status_label}`` and ``{source_clause}`` of a symbol's gap sentence.

    The engine's own inputs (engine.evaluate's per-symbol gap, RC-1663): the
    label of ``unavailable`` when the snapshot is absent, and no clause then.
    """
    status_label = wording.data_status_label(
        "unavailable" if snapshot is None else snapshot.data_status
    )
    source_clause = wording.data_source_clause(None if snapshot is None else snapshot.source)
    return status_label, source_clause


def _gap_sentence(template: str, symbol: str, snapshot: MarketSnapshot | None) -> str:
    """``template`` rendered for ``symbol`` with :func:`_gap_labels` of ``snapshot``.

    The one call that renders DATA_GAP_NOTE／DATA_GAP_HOLDING_NOTE in the service,
    so the anchor :func:`same_day_warnings` places A／B／B-4 by and the one
    :func:`exit_covered_holding_notes` replaces are the same text (RC-1725 第 4
    點); DATA_GAP_HOLDING_EXIT_COVERED_NOTE goes through it too, so the
    replacement takes the anchor's very values.
    """
    status_label, source_clause = _gap_labels(snapshot)
    return template.format(symbol=symbol, status_label=status_label, source_clause=source_clause)


def _with_locked_floor_notes(evaluation: PlaybookEvaluation, commit: EvaluationCommit) -> list[str]:
    """The engine's warnings with the locked 鐵律① sentences in place of the preview's.

    The preview's are the engine's last warnings, and are taken off by count from
    the field that lists them, never found by re-rendering them (C49-10).
    """
    warnings = list(evaluation.warnings)
    preview = list(evaluation.floor_preview_notes)
    keep = len(warnings) - len(preview)
    if warnings[keep:] != preview:
        raise ValueError("the preview's cash floor sentences are not the last warnings")
    warnings = warnings[:keep]
    if commit.cash_floor is not None:
        warnings.extend(
            wording.cash_floor_notes(
                commit.cash_floor, params=evaluation.params, data_date=evaluation.data_date
            )
        )
    return warnings


def _buys_decided_now(
    evaluation: PlaybookEvaluation, commit: EvaluationCommit
) -> set[tuple[str, int | None, str, str, str]]:
    """K1 of every buy this run decided, for choosing sentences only (ADR-0049 C49-8).

    The buys written now, plus each planned buy an earlier run logged that this
    run would still open: with that line's own reservation handed back, the
    budget pays for one share or more, and nothing but the reservation itself
    stops buying. Otherwise a refresh would find the budget taken by the very
    line it is about and say the rules changed their mind. No share count is
    changed and nothing is released.

    A commit built by hand carries no locked result; the preview stands in.
    """
    state = commit.cash_floor
    if state is None:
        return {decision_key(line) for line in evaluation.directives if line.action == "buy"}
    decided = {decision_key(line) for line in commit.written if line.action == "buy"}
    if state.budget is None or set(state.reasons) - {"insufficient_after_reserve"}:
        return decided
    logged = {decision_key(line) for line in commit.logged}
    for candidate in evaluation.buy_candidates:
        key = decision_key(candidate)
        price = new_buy_price(candidate)
        if key not in logged or price is None:
            continue
        own = next(
            (item.amount for item in state.reserved if decision_key(item.directive) == key), None
        )
        if state.budget + (own or Decimal("0")) >= price:
            decided.add(key)
    return decided


def same_day_warnings(
    evaluation: PlaybookEvaluation,
    commit: EvaluationCommit,
    *,
    markets: Mapping[str, MarketSnapshot],
    batches: Sequence[BatchState],
    portfolio: PortfolioState,
    blocked: Sequence[PendingDirective] = (),
    refused_ids: AbstractSet[int] = frozenset(),
    entries: Sequence[Directive] = (),
    index: IndexSnapshot | None = None,
) -> list[str]:
    """The evaluation's warnings, reconciled with the logged list the page shows.

    ADR-0035 Decision 4 lists the 預定執行日's logged lines, which an earlier
    run of the same day may have decided (S-α), so the sentences this run's
    engine wrote are checked against them (風控 CEO #87 回審 二-1、二-3). Every
    condition is read from structured data -- the lines, the mode, the
    snapshots -- never from another sentence (題 12 allowlist). Sentences are
    only located, to drop or to anchor one, by the exact text their own
    template renders for the same values.

    * **The 鐵律① sentences come from the locked result** (ADR-0049 C49-8): the
      preview's are taken out and ``commit.cash_floor``'s put in their place. An
      R decision an earlier run logged was not sized again, so no shrink is
      stated for it (二-3 第 2 點); its own ``rule_summary`` carries the one that
      applied to it. ``portfolio`` is no longer read for this.
    * **INDEX_DATA_GAP_DEFER_NOTE needs an M1 deferral on the list** (二-3
      第 3 點): without one, 「計入順延次數（逐批列示）」 is not true.
    * **SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE** (A, 二-3 第 4 點) and
      **SAME_DAY_EARLIER_DECISIONS_DATA_GAP_NOTE** (B, 風控 2026-11-01 (c))
      follow, in that order, the DATA_GAP_NOTE／DATA_GAP_HOLDING_NOTE of a
      symbol whose data is unusable now: A counts its listed 買賣 lines
      (``ORDER_ACTIONS``), B its 順延／跳過 records
      (:data:`DECISION_RECORD_ACTIONS`); each only when its count is one or
      more. Missing anchors put them at the end of the list.
    * **SAME_DAY_EARLIER_ENTRY_NOTE** (二-1) when the list has an R-series buy
      this run produced no buy of the same K1 for (:func:`_buys_decided_now`):
      right after FROZEN_NOTE when the mode is not ``normal`` (the condition
      FROZEN_NOTE is written on), otherwise first.
    * **PENDING_ENTRY_BLOCKED_NOTE** (W-B6b, 風控 2026-11-01 P2(d)／P4／P5, N-182)
      for ``blocked`` -- the in-flight buys G1 refuses, from the one in-flight
      read, K1-deduplicated (:func:`g1_blocked_entries`) -- in every mode, minus the
      lines G1 refused in this run's settlement (``refused_ids``), which
      ``unsettled`` already names. Those buys are not "judged as usual", so
      they are left out of ENTRY's lines and A's ``{line_count}`` (P5); a
      sentence whose count drops to zero is not rendered.
    * **PENDING_ENTRY_FROZEN_NOTE** (W-B6, ADR-0034; 風控 2026-11-01 P4／P5,
      N-168) in the ``emergency_frozen`` mode for ``entries`` -- the stamped
      buys of the same in-flight read that are not G1's
      (:func:`_entry_before_exit_lines`) -- followed by
      **PENDING_ENTRY_SAME_BATCH_NOTE** (W-B1d) when two of them share a
      batch. ENTRY leaves out what W-B6 lists (P4), matched by K1 on the same
      read (補充四釐清二 E-11 第 6 點), and is not rendered when nothing is left.

    The block is FROZEN_NOTE → W-B6 → W-B1d → ENTRY → W-B6b, or first when
    FROZEN_NOTE is not there (P4: the anchor missing never drops a sentence).

    **(甲)** (ADR-0040 Decision 9 第 4～6 點): for a held symbol whose snapshot
    meets :func:`_evaluated_earlier` against ``commit.earlier_marks``, the
    DATA_GAP_HOLDING_NOTE is replaced -- by B-4
    (:data:`wording.SAME_DAY_EARLIER_SP_EVALUATED_NOTE`) when the log has no S/P
    sell of the symbol (B-4 → A → B), by nothing when it has one (A → B; N190-C9,
    風控 C-1). ``if not orders and not decisions`` does not skip it. A symbol
    that does not hold keeps its DATA_GAP_NOTE. ``index`` gets B-2
    (:data:`wording.SAME_DAY_EARLIER_M1_EVALUATED_NOTE`) in place of the status
    branch of INDEX_DATA_GAP_NOTE on an M1 mark; the ``insufficient_data``
    branch is never replaced. Neither condition reads a sentence.

    Known limit -- two snapshots (ADR-0035 補充四 釐清一 E-2, accepted; 風控
    2026-11-04 第 11 點). ``blocked`` comes from the one in-flight read, taken
    before the evaluation (補充四 2.3(c)); ``commit.logged`` is read later,
    under the commit's write lock. The only trigger is a **concurrent
    settlement**: between this request's in-flight read and its commit,
    another request settles a different buy of the same batch, which moves
    the batch from ``planned`` to ``open``. Inside that concurrency window,
    ENTRY／A may state of a buy that G1 will refuse that the book will judge it
    as usual -- the known residue of 風控 2026-11-01 必改 5, assigned to
    F2／N-169. W-B6b does not list that buy in the same response; the next
    ``/today`` reads the batch as no longer ``planned`` and moves the buy from
    ENTRY／A to W-B6b. The reverse error cannot occur, because a batch never
    returns to ``planned``. A single request never reaches this window: the
    only batch change its commit can make is ``batch_skipped``, applied with an
    R-series line written in that same commit (N172-C5), and K2 writes no
    R-series line for a symbol that already has a logged R1 buy on the same
    預定執行日, so that symbol's batches do not change in the commit
    (``apply_effects`` applies neither ``batch_skipped`` nor a fill). A test
    pins this premise. Re-reading ``blocked`` under the lock is vetoed (R-4,
    and W-B6b and ENTRY／A would then come from two snapshots); removing the
    residue needs a new 補充 from tech-architect.
    """
    warnings = _with_locked_floor_notes(evaluation, commit)
    logged = commit.logged
    blocked_keys = {decision_key(item.directive) for item in blocked}

    stale: set[str] = set()
    if not any(line.rule_id == "M1" and line.action == "defer" for line in logged):
        stale.add(wording.INDEX_DATA_GAP_DEFER_NOTE)
    warnings = [warning for warning in warnings if warning not in stale]

    earlier_marks = commit.earlier_marks
    if index is not None and _evaluated_earlier(
        MARK_KIND_M1,
        M1_MARK_SUBJECT,
        index,
        execution_date=evaluation.execution_date,
        marks=earlier_marks,
    ):
        # B-2: only the status branch, rendered for this very index (風控 B-2).
        # The engine's own inputs for a present index (_defense_transition).
        status_label = wording.data_status_label(index.data_status)
        source_clause = wording.data_source_clause(index.source)
        status_branch = wording.INDEX_DATA_GAP_NOTE.format(
            status_label=status_label, source_clause=source_clause
        )
        if status_branch in warnings:
            _replace(
                warnings,
                status_branch,
                [
                    wording.SAME_DAY_EARLIER_M1_EVALUATED_NOTE.format(
                        status_label=status_label,
                        source_clause=source_clause,
                        data_date=index.data_date.isoformat(),
                    )
                ],
            )

    by_symbol: dict[str, list[BatchState]] = {}
    for batch in batches:
        by_symbol.setdefault(batch.symbol, []).append(batch)
    for symbol in sorted(by_symbol):
        snapshot = markets.get(symbol)
        if snapshot is not None and is_usable(
            snapshot.data_status, snapshot.source, is_within_ttl=snapshot.is_within_ttl
        ):
            continue
        lines = [line for line in logged if line.symbol == symbol]
        orders = sum(
            1
            for line in lines
            if line.action in ORDER_ACTIONS and decision_key(line) not in blocked_keys
        )
        decisions = sum(1 for line in lines if line.action in DECISION_RECORD_ACTIONS)
        holds = holds_shares(by_symbol[symbol])
        marked = holds and _evaluated_earlier(
            MARK_KIND_SP,
            symbol,
            snapshot,
            execution_date=evaluation.execution_date,
            marks=earlier_marks,
        )
        if not orders and not decisions and not marked:
            continue
        # The engine's own inputs (engine.evaluate's per-symbol gap, RC-1663).
        status_label, source_clause = _gap_labels(snapshot)
        gap = wording.DATA_GAP_HOLDING_NOTE if holds else wording.DATA_GAP_NOTE
        # DATA_GAP(_HOLDING)_NOTE -> A -> B; each falls back to the end of the
        # list when the sentence before it is not there (風控 必改 7).
        anchor = _gap_sentence(gap, symbol, snapshot)
        following: list[str] = []
        if orders:
            following.append(
                wording.SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE.format(
                    symbol=symbol, status_label=status_label, line_count=orders
                )
            )
        if decisions:
            following.append(
                wording.SAME_DAY_EARLIER_DECISIONS_DATA_GAP_NOTE.format(
                    symbol=symbol, decision_count=decisions
                )
            )
        if marked and snapshot is not None:
            # (甲): the HOLDING sentence goes; B-4 takes its place unless the log
            # already has an S/P sell of the symbol (風控 B-4; C-1, N190-C9).
            if not any(_is_sp_sell(line) for line in lines):
                following.insert(
                    0,
                    wording.SAME_DAY_EARLIER_SP_EVALUATED_NOTE.format(
                        symbol=symbol,
                        status_label=status_label,
                        source_clause=source_clause,
                        data_date=snapshot.data_date.isoformat(),
                    ),
                )
            _replace(warnings, anchor, following)
            continue
        for note in following:
            _insert_after(warnings, anchor, note)
            anchor = note

    frozen_entries = list(entries) if evaluation.mode == "emergency_frozen" else []
    listed_keys = {decision_key(line) for line in frozen_entries}
    produced = _buys_decided_now(evaluation, commit)
    earlier = sorted(
        (
            line
            for line in logged
            if _is_r_series(line)
            and line.action == "buy"
            and decision_key(line) not in produced
            and decision_key(line) not in blocked_keys
            and decision_key(line) not in listed_keys
        ),
        key=lambda line: (line.symbol, line.batch_no or 0, line.execution_date),
    )
    block: list[str] = _pending_entry_frozen_notes(frozen_entries)
    if earlier:
        block.append(
            wording.SAME_DAY_EARLIER_ENTRY_NOTE.format(
                entry_count=len(earlier),
                entry_items="、".join(_entry_item(line) for line in earlier),
            )
        )
    listed = sorted(
        (item.directive for item in blocked if item.directive_id not in refused_ids),
        key=lambda line: (line.execution_date, line.symbol, line.batch_no or 0),
    )
    if listed:
        block.append(
            wording.PENDING_ENTRY_BLOCKED_NOTE.format(
                blocked_count=len(listed),
                entry_items="、".join(_entry_item(line) for line in listed),
            )
        )
    frozen = wording.FROZEN_NOTE.format(mode=wording.MODE_LABELS[evaluation.mode])
    position = (
        warnings.index(frozen) + 1 if evaluation.mode != "normal" and frozen in warnings else 0
    )
    warnings[position:position] = block
    return warnings


def exit_covered_holding_notes(
    warnings: Sequence[str],
    *,
    exits: EmergencyExitState,
    series_for: Callable[[str], Sequence[PriceBar]],
    markets: Mapping[str, MarketSnapshot],
    batches: Sequence[BatchState],
) -> list[str]:
    """``warnings`` with RC-1712's exit-covered sentence in place of DATA_GAP_HOLDING_NOTE. Pure.

    A held symbol's DATA_GAP_HOLDING_NOTE becomes
    :data:`wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE` when **every** batch the
    book still holds of it has an unsettled EMERGENCY sell that covers it under
    判準 Z (風控 RC-1724 (a)(b), RC-1725). Called after :func:`same_day_warnings`,
    so a symbol (甲) gave B-4 or nothing has no DATA_GAP_HOLDING_NOTE left and
    stays as it is (RC-1724 (c)). The condition is read from structured data
    only, never from another sentence or from the pending-exit block:

    * ``exits`` is the one in-flight read's EMERGENCY state and ``series_for``
      :func:`settled_series_for` of the settlement's series -- the very
      classification the block shows (RC-1725 第 2 點). No other read.
    * The held batches are ``batches`` -- the book handed to the engine -- open
      with ``remaining_shares > 0`` (:func:`holds_shares`'s condition), matched
      by ``(symbol, batch_no)``. Each needs a :func:`classify_exit_batches`
      entry with a ``live`` line; one that is missing (it changed after the
      in-flight read) or only ``stale`` keeps the original sentence, and so
      does a read with no EMERGENCY sell at all (RC-1725 第 3 點).

    The anchor is the text :func:`_gap_sentence` renders -- the very render
    :func:`same_day_warnings` anchors by -- and it is replaced where it stands
    when it is there exactly once; otherwise nothing changes and nothing is
    added (RC-1725 第 5 點: never :func:`_replace`'s fallback). DATA_GAP_NOTE,
    B-4 and UNAUTHORED_HOLDING_NOTE are never touched.
    """
    out = list(warnings)
    if not exits.covering:
        return out
    covered = {
        (entry.batch.symbol, entry.batch.batch_no)
        for entry in classify_exit_batches(exits, series_for)
        if entry.live
    }
    held: dict[str, list[int]] = {}
    for batch in batches:
        if batch.status == "open" and batch.remaining_shares > 0:
            held.setdefault(batch.symbol, []).append(batch.batch_no)
    for symbol in sorted(held):
        if not all((symbol, batch_no) in covered for batch_no in held[symbol]):
            continue
        snapshot = markets.get(symbol)
        anchor = _gap_sentence(wording.DATA_GAP_HOLDING_NOTE, symbol, snapshot)
        if out.count(anchor) != 1:
            continue
        out[out.index(anchor)] = _gap_sentence(
            wording.DATA_GAP_HOLDING_EXIT_COVERED_NOTE, symbol, snapshot
        )
    return out


def _pending_entry_frozen_notes(entries: Sequence[Directive]) -> list[str]:
    """［W-B6］＋［W-B1d］ for ``entries``, already K1-deduplicated and in item order.

    Empty when there is no line: W-B6 is rendered for one line or more, and
    W-B1d only describes W-B6's lines (「上述買進指令中」).
    """
    if not entries:
        return []
    notes = [
        wording.PENDING_ENTRY_FROZEN_NOTE.format(
            entry_count=len(entries), entry_items="、".join(_entry_item(line) for line in entries)
        )
    ]
    same_batch = wording.same_batch_note(_same_batches(entries))
    if same_batch is not None:
        notes.append(same_batch)
    return notes


def _same_batches(lines: Sequence[Directive]) -> list[wording.SameBatch]:
    """W-B1d's batches: a ``(symbol, batch_no)`` two or more of ``lines`` name.

    ``lines`` are one per K1 already, so two of them on one batch are two
    K1-distinct buys (風控 2026-11-01 必改 6). A line with no ``batch_no`` names
    no batch, and 「第 {batch_no} 批」 could not state it.
    """
    dates: dict[tuple[str, int], list[date]] = {}
    for line in lines:
        if line.batch_no is not None:
            dates.setdefault((line.symbol, line.batch_no), []).append(line.execution_date)
    return [
        wording.SameBatch(symbol=symbol, batch_no=batch_no, dates=tuple(days))
        for (symbol, batch_no), days in dates.items()
        if len(days) > 1
    ]


def _one_per_k1(items: Sequence[PendingDirective]) -> list[PendingDirective]:
    """``items`` (oldest first) with one per K1 kept, the smallest id (風控 2026-11-01 共用定義)."""
    lines: dict[tuple[str, int | None, str, str, str], PendingDirective] = {}
    for item in items:
        lines.setdefault(decision_key(item.directive), item)
    return list(lines.values())


def _in_item_order(items: Sequence[PendingDirective]) -> list[Directive]:
    """By 預定執行日, symbol, batch_no -- the ``{entry_items}`` order -- then log id."""
    return [
        item.directive
        for item in sorted(
            items,
            key=lambda item: (
                item.directive.execution_date,
                item.directive.symbol,
                item.directive.batch_no or 0,
                item.directive_id,
            ),
        )
    ]


def labeled_batches_of(batches: Sequence[BatchState]) -> tuple[LabeledBatch, ...]:
    """The batches W-B2／W-B2L label: open, with an L4 stamp copied onto them (風控 D6).

    Decided from the stored fact (:attr:`BatchState.entry_before_exit_on`), never
    from ``emergency_until`` or a date comparison (VETO-1). It lasts while the
    batch is open -- through the end of the freeze too -- and stops when it
    closes. A labeled batch always has an ``entry_date``: both are written by
    the same fill.

    Both share counts are read from ``batches`` itself, the list the caller's
    lines were computed on (補充四釐清七 E-29): the batch's ``remaining_shares``,
    and its symbol's open shares through the engine's own
    ``_symbol_average_cost`` -- the very count an S2 line on this list carries
    -- so no second open／cost／shares predicate exists.
    """
    open_shares = {
        symbol: _symbol_average_cost([batch for batch in batches if batch.symbol == symbol])[1]
        for symbol in {batch.symbol for batch in batches}
    }
    return tuple(
        LabeledBatch(
            symbol=batch.symbol,
            batch_no=batch.batch_no,
            entry_date=batch.entry_date,
            remaining_shares=batch.remaining_shares,
            symbol_open_shares=open_shares[batch.symbol],
        )
        for batch in batches
        if batch.status == "open"
        and batch.entry_before_exit_on is not None
        and batch.entry_date is not None
    )


def _listed_on_an_s2_line(batch: LabeledBatch) -> bool:
    """Whether a labeled batch is an item of W-B2LS／W-B2LSf (補充四釐清七 E-30 第 2 點).

    風控 2026-11-04 E-30 裁示第二節之 2: a labeled batch with no ``remaining_shares``
    adds nothing to an S2 line and is left out of both sentences; the batch row
    keeps its W-B2／W-B2L.
    """
    return batch.remaining_shares > 0


def entry_before_exit_note(
    symbol: str,
    batch_no: int | None,
    *,
    labeled_batches: Sequence[LabeledBatch],
    shares: int | None = None,
) -> str | None:
    """W-B2L, or W-B2LS［＋W-B2LSr］, for one row; ``None`` when nothing it names is labeled.

    ADR-0034 補充一 S-3 第 3、4 點; 補充四釐清六 E-26, 釐清七 E-30、E-31. The one place
    the W-B2L family is rendered. Its two callers get the same
    ``labeled_batches`` of one response: :func:`app.api.playbook._lines` for
    every sell line and :func:`_labeled_snapshot` for the batch row right after
    W-B2, so a line and its batch never disagree.

    * A row with a ``batch_no`` -- a batch row, an S/P/EMERGENCY line -- gets
      :data:`wording.ENTRY_BEFORE_EXIT_NOTE` when that batch is labeled.
    * A sell line with none -- S2, the whole symbol; only ``_lines`` passes it,
      with the line's ``shares`` -- never gets W-B2L (風控 2026-11-04 第 5 點).
      Its items are the symbol's labeled batches (:func:`_listed_on_an_s2_line`)
      by batch_no. W-B2LS is rendered only under premise P (E-30 第 3 點): the
      line's ``shares`` equal the symbol's open shares in the labels' own book,
      the same value on every item, and the items' ``remaining_shares`` add up
      to no more than ``shares``. That is what tells an S2 line computed on this
      book from one an earlier evaluation of the day logged on another
      (E-28). W-B2LSr follows in the same field while ``shares`` exceed that
      sum. When P fails the line gets
      :data:`wording.ENTRY_BEFORE_EXIT_SYMBOL_UNMATCHED_NOTE` (W-B2LSf, 風控
      2026-11-04 E-30 裁示 (δ)) with the same items and never W-B2LSr -- no
      exception, no fallback to W-B2LS. No item left after the filter: ``None``.

    Known residue (風控 E-30 裁示第二節之 3, accepted): when a settlement between
    two evaluations of the day fills a labeled batch and shrinks another by
    exactly as many shares, P holds and W-B2LS is rendered although the logged
    line was computed without that batch -- an S2 line records no make-up.
    """
    if batch_no is not None:
        dates = [
            batch.entry_date
            for batch in labeled_batches
            if (batch.symbol, batch.batch_no) == (symbol, batch_no)
        ]
        if not dates:
            return None
        return wording.ENTRY_BEFORE_EXIT_NOTE.format(entry_date=wording.date_list(dates))
    items = sorted(
        (
            batch
            for batch in labeled_batches
            if batch.symbol == symbol and _listed_on_an_s2_line(batch)
        ),
        key=lambda batch: batch.batch_no,
    )
    if not items:
        return None
    listed = sum(batch.remaining_shares for batch in items)
    values = {
        "labeled_count": len(items),
        "labeled_items": wording.labeled_items(
            wording.ExitLabeled(
                symbol=batch.symbol, batch_no=batch.batch_no, shares=batch.remaining_shares
            )
            for batch in items
        ),
        "entry_dates": wording.date_list(batch.entry_date for batch in items),
    }
    held = {batch.symbol_open_shares for batch in items}
    if shares is None or held != {shares} or listed > shares:
        return wording.ENTRY_BEFORE_EXIT_SYMBOL_UNMATCHED_NOTE.format(**values)
    note = wording.ENTRY_BEFORE_EXIT_SYMBOL_NOTE.format(**values)
    if shares > listed:
        note += wording.ENTRY_BEFORE_EXIT_SYMBOL_REST_NOTE
    return note


def _labeled_snapshot(
    rows: Sequence[BatchSnapshot], labeled_batches: Sequence[LabeledBatch]
) -> list[BatchSnapshot]:
    """The 部位快照 with W-B2 and W-B2L on each labeled batch row (C-B8; 補充一 S-3 第 3 點)."""
    labeled = {(batch.symbol, batch.batch_no) for batch in labeled_batches}
    return [
        row.model_copy(
            update={
                "entry_before_exit_label": wording.ENTRY_BEFORE_EXIT_LABEL,
                "entry_before_exit_note": entry_before_exit_note(
                    row.symbol, row.batch_no, labeled_batches=labeled_batches
                ),
            }
        )
        if (row.symbol, row.batch_no) in labeled
        else row
        for row in rows
    ]


def _entry_item(line: Directive) -> str:
    """One ``{entry_items}`` entry, for every sentence that lists buys.

    The N-168 item format, or 風控 RC-2448's for a line without a 批次號, which says
    what that sentence does not hold for. The choice is made here and nowhere else.
    """
    template = (
        wording.SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH
        if line.batch_no is None
        else wording.SAME_DAY_EARLIER_ENTRY_ITEM
    )
    return template.format(
        symbol=line.symbol,
        batch_no=line.batch_no,
        shares=line.shares,
        rule_id=line.rule_id,
        execution_date=line.execution_date.isoformat(),
    )


class SettlementRun(NamedTuple):
    """One settlement and the series it loaded (ADR-0035 補充四 2.4).

    ``loaded`` is what the settlement itself judged opening prices and N1 on,
    so a later reader classifying exit lines under 判準 Z (ADR-0039 Decision 3)
    uses the very same series. Empty when nothing was due, because then nothing
    was loaded.
    """

    result: SettlementResult
    loaded: Mapping[str, LoadedSeries]


def _is_sp_sell(directive: Directive) -> bool:
    return directive.action == "sell" and directive.rule_id in SETTLED_SINCE_RULE_IDS


def _later_sells(earlier: Directive, logged: Sequence[Directive]) -> list[Directive]:
    """N190-I's later lines: S/P sells after ``earlier`` on its batch, or its symbol with S2.

    EMERGENCY is never one (風控 2026-11-05 B-3): it is not on ``logged``, and
    :func:`_is_sp_sell` would not take it either.
    """
    return sorted(
        (
            line
            for line in logged
            if _is_sp_sell(line)
            and line.symbol == earlier.symbol
            and line.execution_date > earlier.execution_date
            and ("S2" in (earlier.rule_id, line.rule_id) or line.batch_no == earlier.batch_no)
        ),
        key=lambda line: (line.execution_date, line.batch_no or 0),
    )


def _later_sell_item(line: Directive) -> str:
    if line.batch_no is None:
        return wording.SETTLEMENT_EARLIER_SELL_SYMBOL_ITEM.format(
            symbol=line.symbol,
            rule_id=line.rule_id,
            shares=line.shares,
            execution_date=line.execution_date.isoformat(),
        )
    return wording.SETTLEMENT_EARLIER_SELL_BATCH_ITEM.format(
        symbol=line.symbol,
        batch_no=line.batch_no,
        rule_id=line.rule_id,
        shares=line.shares,
        execution_date=line.execution_date.isoformat(),
    )


def with_earlier_sell_notes(
    settlement: SettlementResult,
    *,
    logged: Sequence[Directive],
    loaded: Mapping[str, LoadedSeries],
) -> SettlementResult:
    """N190-I on ``/today``'s settlement (風控 2026-11-04 第二節之 2; N190-C4～C7). Pure.

    An unsettled S/P sell whose reason is its own :data:`wording.SETTLEMENT_NO_OPEN_PRICE`
    -- rendered from ``loaded``, the series that very settlement judged it on --
    gets :data:`wording.SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE` appended when
    ``logged`` (this response's ``directives``) holds a later sell of the same
    batch, or of the same symbol when either line is S2 (:func:`_later_sells`).

    Everything is read from the response itself: no store, no in-flight read, no
    ``_lines``. The reason and its mirror in ``warnings`` -- the first
    ``len(unsettled)`` entries are the reasons, in order (``_settle_pending``)
    -- are replaced together; nothing is inserted or reordered (N190-C7).
    ``POST /settle`` never comes here: it has no ``directives``.
    """
    unsettled = list(settlement.unsettled)
    warnings = list(settlement.warnings)
    for position, line in enumerate(unsettled):
        earlier = line.directive
        if not _is_sp_sell(earlier):
            continue
        no_open_price = wording.settlement_no_open_price(
            symbol=earlier.symbol,
            execution_date=earlier.execution_date,
            series=loaded.get(earlier.symbol, NOTHING_LOADED),
        )
        later = _later_sells(earlier, logged)
        if not later or not line.reason.startswith(no_open_price):
            continue
        reason = line.reason + wording.SETTLEMENT_EARLIER_SELL_NOT_DEDUCTED_NOTE.format(
            later_items="、".join(_later_sell_item(item) for item in later)
        )
        unsettled[position] = line.model_copy(update={"reason": reason})
        warnings[position] = reason
    return settlement.model_copy(update={"unsettled": unsettled, "warnings": warnings})


def exit_row_past_due(execution_dates: Sequence[date], *, as_of: date) -> bool:
    """A-6's predicate (ADR-0039 補充一 S-2, N171-C23): is any 預定執行日 before ``as_of``?

    A plain date comparison and nothing else -- 風控 2026-11-04 第 1 點 accepts
    A-6 as "not a classification" on exactly that condition. ``as_of`` is the
    UTC day :meth:`PlaybookService.evaluate_today` runs for (``today or
    datetime.now(UTC).date()``), the basis S3 uses too, never the 依據資料日.
    It takes no trading-day table and no bars, and reaches no data source, so
    it answers the same on the unauthored path, which loads nothing. Pure; the
    only place the pending-exit block decides whether a row carries A-6.
    """
    return any(day < as_of for day in execution_dates)


def exit_row_shares_reduced(line_shares: Sequence[int], *, remaining_shares: int) -> bool:
    """A-15's predicate (ADR-0039 補充一 S-1, N171-C22): does a line ask for more than is held?

    ``line_shares`` are the ``shares`` of the row's own EMERGENCY sells and
    ``remaining_shares`` the batch's, both from the same in-flight read. True
    when a later S/P settlement left the batch smaller than the exit line that
    still names its old size (風控 P-6). Reads the book only -- no
    classification, no bars -- so every kind of row, unauthored included, uses
    it. Pure.
    """
    return any(shares > remaining_shares for shares in line_shares)


class PendingExitView(NamedTuple):
    """What N-171 adds to ``/today`` from one in-flight read (ADR-0039 Decision 1)."""

    #: Every line of the block, all three kinds, by symbol, batch_no,
    #: 預定執行日 and log id: the raw data, never what the client renders.
    directives: list[Directive]
    #: ``None`` when the block has no row (C14).
    block: PendingExitBlock | None


def _exit_row(
    batch: BatchState,
    items: Sequence[PendingDirective],
    *,
    coverage: PendingExitCoverage,
    batch_has_covering: bool | None,
    as_of: date,
) -> PendingExitRow:
    """One row, its sentences in the fixed same-row order (補充一 S-1 第 4 點).

    covering／unclassified: A-5 →［A-6］→［A-15］; stale: STALE_ITEM → A-11 or
    A-12 →［A-15］. W-B2L is not here: the response derives it per row through
    ``_lines`` and never puts it in ``text`` or ``notes`` (Decision 9, C15).
    """
    dates = sorted({item.directive.execution_date for item in items})
    notes: list[str] = []
    if coverage == "stale":
        text = wording.EMERGENCY_EXIT_STALE_ITEM.format(
            symbol=batch.symbol,
            batch_no=batch.batch_no,
            shares=batch.remaining_shares,
            stale_dates=wording.date_list(dates),
        )
        notes.append(
            wording.PENDING_EXIT_STALE_ALSO_COVERED_NOTE
            if batch_has_covering
            else wording.PENDING_EXIT_STALE_UNCOVERED_NOTE
        )
    else:
        text = wording.PENDING_EXIT_ITEM.format(
            symbol=batch.symbol,
            batch_no=batch.batch_no,
            shares=batch.remaining_shares,
            execution_dates=wording.date_list(dates),
        )
        if exit_row_past_due(dates, as_of=as_of):
            # {past_due_dates}: the row's dates that are past, S3's definition.
            notes.append(
                wording.PENDING_EXIT_PAST_DUE_NOTE.format(
                    past_due_dates=wording.date_list(day for day in dates if day < as_of)
                )
            )
    if exit_row_shares_reduced(
        [item.directive.shares for item in items], remaining_shares=batch.remaining_shares
    ):
        notes.append(wording.PENDING_EXIT_SHARES_REDUCED_NOTE)
    return PendingExitRow(
        symbol=batch.symbol,
        batch_no=batch.batch_no,
        shares=batch.remaining_shares,
        coverage=coverage,
        batch_has_covering=batch_has_covering,
        execution_dates=dates,
        text=text,
        notes=notes,
        directives=[item.directive for item in items],
    )


def _by_batch(rows: list[PendingExitRow]) -> list[PendingExitRow]:
    return sorted(rows, key=lambda row: (row.symbol, row.batch_no))


def _pending_exit_lines(
    read: PendingExitRead, *, loaded: Mapping[str, LoadedSeries] | None, as_of: date
) -> PendingExitView:
    """``pending_exit_directives`` and ``pending_exit_block`` from the in-flight read.

    Owner N-171 (ADR-0039 Decision 1～8; 補充一 S-1, S-2). Candidates are
    exactly what ``_read_exit_state`` read: unsettled EMERGENCY sells of
    batches that are open with ``remaining_shares > 0`` -- 帳冊仍記為持有, the
    definition A-2 and NB-6 paragraph 2 share (補充一 S-4) -- and no buy line.
    Nothing here reads the store, loads bars or writes (C9).

    * ``loaded`` is the settlement's own series on the authored path
      (``SettlementRun.loaded``): rows are split by :func:`classify_exit_batches`
      on it, so a stale row here is a line the same response's settlement
      gives N1 (風控 P-1). A symbol the settlement did not load counts as
      nothing loaded, which keeps every line covering -- the exit's own
      degradation (AC-N171-9).
    * ``None`` on the unauthored path, which loads nothing: no classification
      at all, one unclassified row per batch with every line (P-3, C10).

    ``as_of`` is :meth:`PlaybookService.evaluate_today`'s, for A-6 only.
    """
    state = read.state
    sections: list[PendingExitSection] = []
    placed: list[PendingDirective] = []
    if loaded is None:
        lines: dict[tuple[str, int], list[PendingDirective]] = {}
        for item in state.covering:
            if item.directive.batch_no is not None:
                key = (item.directive.symbol, item.directive.batch_no)
                lines.setdefault(key, []).append(item)
        rows: list[PendingExitRow] = []
        for batch in state.open_batches:
            items = lines.get((batch.symbol, batch.batch_no), [])
            if items:
                placed.extend(items)
                rows.append(
                    _exit_row(
                        batch,
                        items,
                        coverage="unclassified",
                        batch_has_covering=None,
                        as_of=as_of,
                    )
                )
        if rows:
            sections.append(
                PendingExitSection(
                    kind="unclassified",
                    label=None,
                    lead=wording.PENDING_EXIT_UNCLASSIFIED_LEAD,
                    rows=_by_batch(rows),
                )
            )
        closing = [wording.PENDING_EXIT_UNAUTHORED_NOTE, wording.PENDING_EXIT_RECEIPT_OVERLAP_NOTE]
    else:
        classes = classify_exit_batches(state, settled_series_for(loaded))
        covering: list[PendingExitRow] = []
        stale: list[PendingExitRow] = []
        for entry in classes:
            placed.extend((*entry.live, *entry.stale))
            if entry.live:
                covering.append(
                    _exit_row(
                        entry.batch,
                        entry.live,
                        coverage="covering",
                        batch_has_covering=True,
                        as_of=as_of,
                    )
                )
            if entry.stale:
                stale.append(
                    _exit_row(
                        entry.batch,
                        entry.stale,
                        coverage="stale",
                        batch_has_covering=bool(entry.live),
                        as_of=as_of,
                    )
                )
        if covering:
            sections.append(
                PendingExitSection(
                    kind="covering",
                    # A-7 only when the stale section is on the page too.
                    label=wording.PENDING_EXIT_COVERED_LABEL if stale else None,
                    lead=wording.PENDING_EXIT_COVERED_LEAD,
                    rows=_by_batch(covering),
                )
            )
        if stale:
            sections.append(
                PendingExitSection(
                    kind="stale",
                    label=wording.PENDING_EXIT_STALE_LABEL,
                    lead=wording.PENDING_EXIT_STALE_LEAD,
                    rows=_by_batch(stale),
                )
            )
        closing = [wording.PENDING_EXIT_RECEIPT_OVERLAP_NOTE]

    directives = [
        item.directive
        for item in sorted(
            placed,
            key=lambda item: (
                item.directive.symbol,
                item.directive.batch_no or 0,
                item.directive.execution_date,
                item.directive_id,
            ),
        )
    ]
    if not sections:
        return PendingExitView(directives=directives, block=None)
    return PendingExitView(
        directives=directives,
        block=PendingExitBlock(
            title=wording.PENDING_EXIT_BLOCK_TITLE,
            lead_template=wording.PENDING_EXIT_BLOCK_LEAD,
            sections=sections,
            closing_notes=closing,
        ),
    )


def _entry_before_exit_lines(
    read: EntryBeforeExitRead,
) -> tuple[list[Directive], list[Directive]]:
    """``(entry_before_exit_directives, entry_before_exit_blocked_directives)``.

    Owner N-168 (ADR-0034 C-B9, 補充一 S-3 第 6 點). Both from the one in-flight
    read, so after the settlement: the stamped, still unsettled buys, one per
    K1, in ``{entry_items}`` order. They are split again now, not by the stamp
    (補充一 S-1 第 5 點): a stamped line is G1 擋下類 exactly when it is in
    :attr:`EntryBeforeExitRead.blocked` -- G1's own condition, the same
    snapshot (釐清一 E-1 第 3 點) -- so a line that was W-B1 類 at the exit and
    whose batch another line filled since is listed as blocked.
    """
    blocked_ids = {item.directive_id for item in read.blocked}
    stamped = _one_per_k1(read.stamped)
    return (
        _in_item_order([item for item in stamped if item.directive_id not in blocked_ids]),
        _in_item_order([item for item in stamped if item.directive_id in blocked_ids]),
    )


def _exit_entries(
    read: ExitEntryRead,
    *,
    open_batches: Sequence[BatchState],
    named: Sequence[Directive],
    as_of: date,
) -> tuple[wording.ExitEntries, list[Directive], list[Directive]]:
    """The N-168 part of one exit response, from what its write lock read (ADR-0034).

    ``named`` are the sells the message describes -- written now or still
    covering (W-B7's 「上述賣出指令」); ``open_batches`` is C-2's first read,
    which carries the labels (補充一 S-3 第 7 點). Returns the sentences' inputs
    and the two lists of C-B4: W-B1 類 and G1 擋下類, one per K1, in item order.
    """
    labeled = {(batch.symbol, batch.batch_no) for batch in labeled_batches_of(open_batches)}
    described = {(line.symbol, line.batch_no) for line in named}
    entries = _in_item_order(_one_per_k1(read.entries))
    blocked = _in_item_order(_one_per_k1(read.blocked))
    notes = wording.ExitEntries(
        labeled=tuple(
            wording.ExitLabeled(
                symbol=batch.symbol, batch_no=batch.batch_no, shares=batch.remaining_shares
            )
            for batch in open_batches
            if (batch.symbol, batch.batch_no) in labeled & described
        ),
        entry_items=tuple(_entry_item(line) for line in entries),
        past_due_dates=tuple(
            line.execution_date for line in entries if line.execution_date < as_of
        ),
        same_batch=tuple(_same_batches(entries)),
        blocked_items=tuple(_entry_item(line) for line in blocked),
    )
    return notes, entries, blocked


class PlaybookService:
    """Loads data, runs one evaluation and persists its consequences."""

    def __init__(
        self,
        *,
        store: PlaybookStore,
        market_resolver: MarketDataResolver,
        index_resolver: IndexServiceResolver,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._store = store
        #: Read by :meth:`_recent_settlements` only (ADR-0051).
        self._clock = clock
        self._markets = market_resolver
        self._indices = index_resolver

    @property
    def store(self) -> PlaybookStore:
        return self._store

    def _load_symbol_bars(self, symbols: Sequence[str], *, today: date) -> dict[str, LoadedSeries]:
        start = today - timedelta(days=LOOKBACK_DAYS)
        loaded: dict[str, LoadedSeries] = {}
        for symbol in symbols:
            result = load_bars(
                self._markets, symbol=symbol, market=PLAYBOOK_MARKET, start=start, end=today
            )
            loaded[symbol] = LoadedSeries(
                list(result.bars),
                result.status.value,
                result.source,
                result.reason,
                result.is_within_ttl,
            )
        return loaded

    def _evaluation_series(
        self, symbols: Sequence[str], *, settled: Mapping[str, LoadedSeries], today: date
    ) -> dict[str, LoadedSeries]:
        """The series ``/today`` evaluates ``symbols`` on (ADR-0040 Decision 7 (i), N190-C2).

        A symbol the same request's settlement already loaded is evaluated on
        that very series, whatever its status: a second load moments later can
        only land inside the data layer's cooldown, so it never learns anything
        new, and the S/P pass would then see a different answer for the same
        bars than the settlement did (path (a′)). Only the symbols the
        settlement did not load reach the ladder, so each symbol is asked for
        at most once per request. Order follows ``symbols``.
        """
        missing = [symbol for symbol in symbols if symbol not in settled]
        fetched = self._load_symbol_bars(missing, today=today)
        return {
            symbol: settled[symbol] if symbol in settled else fetched[symbol] for symbol in symbols
        }

    def _load_index_bars(self, *, today: date) -> LoadedSeries:
        start = today - timedelta(days=LOOKBACK_DAYS)
        benchmark = load_market_benchmark(
            self._indices, market=PLAYBOOK_MARKET, start=start, end=today
        )
        return LoadedSeries(
            list(benchmark.bars),
            benchmark.status.value,
            benchmark.source,
            benchmark.reason,
            benchmark.is_within_ttl,
        )

    def settle_pending(self, *, today: date | None = None) -> SettlementResult:
        """Stamp every due T+1 line against its 預定執行日 opening price.

        See :meth:`_settle_pending`, which this returns the result of; the
        signature and the answer are unchanged (ADR-0035 補充四 2.4).
        """
        return self._settle_pending(today or datetime.now(UTC).date()).result

    def settle_on_request(self, *, today: date | None = None) -> SettlementResult:
        """``POST /api/playbook/settle``: :meth:`settle_pending`, gated on authorship.

        N171-C17′ (ADR-0039 補充一 S-3; 風控 2026-11-04 第 2 點). A-13 tells the
        user that, until they confirm a rule set, the book will not judge their
        exit lines against the opening price -- so no request path may settle
        while ``rule_set_authorship(as_of).user_authored`` is false (風控 P-4).
        The authorship read is the same one :meth:`evaluate_today` makes and the
        first thing done here: before any ``pending_directives``, any load and
        any claim. Unauthored, nothing is read beyond it, nothing is loaded and
        nothing is written; the answer is an empty settlement whose only warning
        is :data:`wording.SETTLEMENT_UNAUTHORED_NOTE` (``executed`` and
        ``missed`` are its properties, both 0).

        Authored, this is :meth:`settle_pending` unchanged. The gate lives here
        rather than in :meth:`settle_pending` or :meth:`_settle_pending` so
        neither moves (ADR-0035 補充四 2.4, SEAM-T6) and the authored ``/today``
        does not read authorship twice; :meth:`evaluate_today` never calls this.
        """
        as_of = today or datetime.now(UTC).date()
        if not self._store.rule_set_authorship(as_of).user_authored:
            return SettlementResult(
                settled_on=as_of,
                settled=[],
                unsettled=[],
                warnings=[wording.SETTLEMENT_UNAUTHORED_NOTE],
            )
        return self.settle_pending(today=as_of)

    def _settle_pending(self, as_of: date) -> SettlementRun:
        """Stamp every due T+1 line, and hand back the series it loaded.

        This is the other half of CEO 裁決七 and the reason the book moves at
        all. A line is due once its 預定執行日 has arrived; the outcome is decided
        by :func:`app.playbook.engine.settle_directive` against the *open* of
        that day's daily bar, which is the price the rule set names.

        Three properties this method has to keep:

        * **Idempotent.** The log row is claimed
          (:meth:`PlaybookStore.claim_directive`) before the book is touched, so
          calling this twice -- which ``GET /today`` does by design -- settles
          nothing the second time and deducts nothing twice.
        * **Honest about gaps.** A symbol with no bar on its 預定執行日 is listed
          in ``unsettled`` with the status that was seen, as its label, and the
          source when bars came back (RC-1700-S1). It is never settled at the
          reference price, and never quietly dropped (風控 R5).
        * **Silent about opinions.** Nothing here re-decides an outcome; the
          engine function does that from the band the line already carries.

        Two EMERGENCY disclosures (風控 CEO #87 回審, N-166): an unsettled exit
        line that meets 判準 Z gets N1 (or N1b) after its reason, and an exit
        line judged executed while its batch already held nothing gets N2 after
        the summary. Both are read around :meth:`PlaybookStore.settle`.

        ADR-0034 (N-168): ``settle`` is handed the log row id, so a fill copies
        the row's L4 stamp onto its batch (C-B6) -- no mode is read for it. A
        buy judged executed whose batch then carries the label is listed in
        W-B3, right after the summary.

        G1 (ADR-0035 Decision 6′, CEO #88): a buy whose batch is no longer
        ``planned`` is refused by the claim itself, so it neither fills nor
        reaches the book; it stays pending and is listed in ``unsettled`` with
        :data:`wording.SETTLEMENT_BATCH_ALREADY_FILLED_NOTE` instead of being
        dropped like a row another run claimed (N172-T21). This is the one
        change N-172a makes here (N172-C8); ``settle`` is untouched. Moving the
        body under :meth:`settle_pending` into this method is a structural move
        with no difference in behaviour (ADR-0035 補充四 2.4).
        """
        pending = self._store.pending_directives(on_or_before=as_of)
        if not pending:
            return SettlementRun(
                result=SettlementResult(
                    settled_on=as_of,
                    settled=[],
                    unsettled=[],
                    warnings=[wording.SETTLEMENT_NOTHING_PENDING],
                ),
                loaded={},
            )

        symbols = sorted({item.directive.symbol for item in pending})
        loaded = self._load_symbol_bars(symbols, today=as_of)
        settled: list[SettledLine] = []
        unsettled: list[UnsettledLine] = []
        moved_nothing: list[Directive] = []
        labeled_fills: list[PendingDirective] = []
        blocked: dict[int, BatchStatus] = {}
        for item in pending:
            directive = item.directive
            series = loaded.get(directive.symbol, NOTHING_LOADED)
            opening = next(
                (bar.open for bar in series.bars if bar.date == directive.execution_date), None
            )
            if opening is None:
                unsettled.append(
                    UnsettledLine(
                        directive_id=item.directive_id,
                        directive=directive,
                        reason=wording.settlement_no_open_price(
                            symbol=directive.symbol,
                            execution_date=directive.execution_date,
                            series=series,
                        ),
                    )
                )
                continue
            outcome = settle_directive(directive, open_price=opening)
            if not self._store.claim_directive(
                item.directive_id, status=outcome.status, open_price=opening
            ):
                refused = self._store.batch_blocking_claim(item.directive_id)
                if refused is not None:
                    # G1: a buy for a batch that is no longer planned. Not
                    # claimed, nothing moved; listed with its own reason.
                    blocked[item.directive_id] = refused
                    unsettled.append(
                        UnsettledLine(
                            directive_id=item.directive_id,
                            directive=directive,
                            reason="",
                            refused_by_g1=True,
                        )
                    )
                # Otherwise someone else settled this row between the read and the claim.
                continue
            if _is_exit_sell(outcome) and outcome.status == "executed":
                # N2: ``settle`` moves ``min(remaining, shares)``; with nothing
                # held that is zero shares and zero cash, read here beforehand.
                held = self._batch_of(outcome)
                if held is None or held.remaining_shares <= 0:
                    moved_nothing.append(outcome)
            self._store.settle(outcome, fill_price=opening, directive_id=item.directive_id)
            if outcome.action == "buy" and outcome.status == "executed":
                # W-B3: the fill copied an L4 stamp onto its batch (C-B6), read
                # back from the book it just wrote.
                filled = self._batch_of(outcome)
                if filled is not None and filled.entry_before_exit_on is not None:
                    labeled_fills.append(PendingDirective(item.directive_id, outcome))
            settled.append(
                SettledLine(directive_id=item.directive_id, directive=outcome, open_price=opening)
            )

        # N1／N1b and the G1 reason are decided after every line of the run has
        # reached the book, so the batch state they state is the one this
        # settlement leaves.
        unsettled = self._with_batch_filled_reasons(unsettled, blocked)
        unsettled = self._with_stale_exit_notes(unsettled, loaded)
        result = SettlementResult(
            settled_on=as_of, settled=settled, unsettled=unsettled, warnings=[]
        )
        warnings = [line.reason for line in unsettled]
        # RC-1721／RC-1730: branch on ``settled`` itself, never on executed + missed;
        # ``pending`` is the post-pass ``unsettled`` (RC-1734 I3).
        if settled:
            summary = wording.SETTLEMENT_SUMMARY.format(
                executed=result.executed, missed=result.missed, pending=len(unsettled)
            )
        else:
            summary = wording.SETTLEMENT_SUMMARY_NONE_JUDGED.format(pending=len(unsettled))
        warnings.append(summary)
        if labeled_fills:
            # ADR-0034 W-B3: right after SETTLEMENT_SUMMARY, before N2 (風控
            # 2026-11-04 第 1 點: N2 follows W-B3 when both are in one settlement).
            fills = _in_item_order(labeled_fills)
            warnings.append(
                wording.SETTLEMENT_ENTRY_BEFORE_EXIT_NOTE.format(
                    count=len(fills), entry_items="、".join(_entry_item(line) for line in fills)
                )
            )
        if moved_nothing:
            warnings.append(
                wording.SETTLEMENT_EXIT_NOTHING_MOVED_NOTE.format(
                    count=len(moved_nothing),
                    exit_items="、".join(
                        wording.SETTLEMENT_EXIT_ITEM.format(
                            symbol=line.symbol,
                            batch_no=line.batch_no,
                            execution_date=line.execution_date.isoformat(),
                        )
                        for line in moved_nothing
                    ),
                )
            )
        return SettlementRun(result=result.model_copy(update={"warnings": warnings}), loaded=loaded)

    def _batch_of(self, directive: Directive) -> BatchState | None:
        if directive.batch_no is None:
            return None
        return self._store.get_batch(directive.symbol, directive.batch_no)

    def _with_batch_filled_reasons(
        self, unsettled: list[UnsettledLine], blocked: Mapping[int, BatchStatus]
    ) -> list[UnsettledLine]:
        """Give each line G1 refused its :data:`wording.SETTLEMENT_BATCH_ALREADY_FILLED_NOTE`.

        ``{batch_state}`` is the batch as this settlement leaves it, which can
        only have moved on from the status the refusal saw (a batch never
        returns to ``planned``); that status stands in if the batch row is gone.
        """
        if not blocked:
            return unsettled
        noted: list[UnsettledLine] = []
        for line in unsettled:
            refused = blocked.get(line.directive_id)
            if refused is None:
                noted.append(line)
                continue
            directive = line.directive
            current = self._batch_of(directive)
            state = (
                current.status if current is not None and current.status != "planned" else refused
            )
            reason = wording.SETTLEMENT_BATCH_ALREADY_FILLED_NOTE.format(
                symbol=directive.symbol,
                batch_no=directive.batch_no,
                shares=directive.shares,
                rule_id=directive.rule_id,
                execution_date=directive.execution_date.isoformat(),
                batch_state=wording.SETTLEMENT_BATCH_STATES[state],
            )
            noted.append(line.model_copy(update={"reason": reason}))
        return noted

    def _with_stale_exit_notes(
        self, unsettled: list[UnsettledLine], loaded: Mapping[str, LoadedSeries]
    ) -> list[UnsettledLine]:
        """Append N1 or N1b to each unsettled EMERGENCY sell that meets 判準 Z.

        判準 Z is :func:`exit_line_still_covers` on the very series this
        settlement loaded, so "the exit no longer counts it" and "the
        settlement cannot stamp it" are judged from the same data. Then:

        * batch closed -> N1, 「已無持股」;
        * batch open with a later unsettled EMERGENCY sell -> N1, naming its
          預定執行日;
        * batch open, holding shares, no later one -> N1b: re-submitting the
          exit would write a new line for it (EX-3).

        Anything else (a planned or skipped batch, no batch) gets nothing added.
        """
        stale = [
            index
            for index, line in enumerate(unsettled)
            if _is_exit_sell(line.directive)
            and not exit_line_still_covers(
                line.directive, loaded.get(line.directive.symbol, NOTHING_LOADED).bars
            )
        ]
        if not stale:
            return unsettled
        outstanding = [
            item.directive
            for item in self._store.pending_directives()
            if _is_exit_sell(item.directive)
        ]
        noted = list(unsettled)
        for index in stale:
            line = unsettled[index]
            directive = line.directive
            batch = self._batch_of(directive)
            if batch is None:
                continue
            later = [
                other.execution_date
                for other in outstanding
                if (other.symbol, other.batch_no) == (directive.symbol, directive.batch_no)
                and other.execution_date > directive.execution_date
            ]
            if batch.status == "closed":
                note = wording.SETTLEMENT_EXIT_STALE_NOTE.format(
                    batch_clause=wording.SETTLEMENT_EXIT_STALE_CLOSED
                )
            elif batch.status == "open" and later:
                note = wording.SETTLEMENT_EXIT_STALE_NOTE.format(
                    batch_clause=wording.SETTLEMENT_EXIT_STALE_LATER.format(
                        later_dates=wording.date_list(later)
                    )
                )
            elif batch.status == "open" and batch.remaining_shares > 0:
                note = wording.SETTLEMENT_EXIT_STALE_REOPEN_NOTE
            else:
                continue
            noted[index] = line.model_copy(update={"reason": line.reason + note})
        return noted

    def rebalance(self, *, today: date | None = None) -> RebalanceResult:
        """季末 REBALANCE: recompute TOTAL_DEPLOY from the assets of the day.

        CEO 裁決一 locks TOTAL_DEPLOY for the quarter and recomputes it at the
        quarter end; 風控 D-1 adds that the recomputation is **two-way** -- a
        smaller book lowers it, not only a larger one raises it -- and that an
        overshoot may not be silent.

        Manual by design: the caller decides that today is the quarter end. The
        engine has no calendar of quarters and inventing one would make the
        locked value move on a day the user did not choose.

        Refuses rather than guesses (鐵律⑤): if any held symbol has no usable
        price, 總資產 cannot be stated, so nothing is written and the symbols are
        named. The overshoot case does not sell anything -- the rule set has no
        rule that trims one -- it states the number and logs a ``REBALANCE``
        line, which is what 「不得靜默」 asks for.
        """
        as_of = today or datetime.now(UTC).date()
        listed = self._store.list_batches()
        symbols = sorted({batch.symbol for batch in listed})
        loaded = self._load_symbol_bars(symbols, today=as_of)
        # N-196: value the book from one read taken after the bars are loaded.
        book = self._store.read_rebalance_inputs()
        batches = book.batches
        portfolio = book.portfolio
        params = self._store.active_params(as_of)

        deployed = Decimal("0")
        missing: list[str] = []
        summed: list[MarketSnapshot] = []
        for batch in batches:
            if batch.status != "open" or batch.remaining_shares <= 0:
                continue
            series = loaded.get(batch.symbol, NOTHING_LOADED)
            snapshot = build_market_snapshot(
                batch.symbol,
                series.bars,
                status=series.status,
                source=series.source,
                reason=series.reason,
                is_within_ttl=series.is_within_ttl,
            )
            if snapshot is None or not is_usable(
                snapshot.data_status, snapshot.source, is_within_ttl=snapshot.is_within_ttl
            ):
                missing.append(batch.symbol)
                continue
            deployed += snapshot.close * Decimal(batch.remaining_shares)
            summed.append(snapshot)

        if missing:
            message = wording.REBALANCE_BLOCKED.format(symbols="、".join(sorted(set(missing))))
            return RebalanceResult(
                executed_at=as_of,
                status="insufficient_data",
                total_assets=None,
                previous_total_deploy=portfolio.total_deploy,
                new_total_deploy=None,
                deployed_value=None,
                overshoot=None,
                directives=[],
                message=message,
                warnings=[message],
            )

        # ADR-0048 修訂一 M-2: the line's provenance and its data_reason are
        # worked out on every run, overshoot or not, and before any store write,
        # so an error here leaves TOTAL_DEPLOY and the directive log untouched.
        provenance = rebalance_provenance(summed, as_of=as_of)
        data_reason = wording.rebalance_data_reason(provenance.inputs)

        total_assets = portfolio.cash + deployed
        new_total_deploy = total_assets * params.deploy_ratio
        message = wording.REBALANCE_RESULT.format(
            assets=f"{total_assets:.2f}",
            previous=f"{portfolio.total_deploy:.2f}",
            new=f"{new_total_deploy:.2f}",
            ratio=wording.ratio_pct(params.deploy_ratio),
        )
        warnings: list[str] = []
        directives: list[Directive] = []
        overshoot: Decimal | None = None
        if deployed > new_total_deploy:
            overshoot = deployed - new_total_deploy
            warning = wording.REBALANCE_OVERSHOOT_WARNING.format(
                deployed=f"{deployed:.2f}",
                new=f"{new_total_deploy:.2f}",
                overshoot=f"{overshoot:.2f}",
            )
            warnings.append(warning)
            directives.append(
                Directive(
                    symbol="—",
                    batch_no=None,
                    action="none",
                    shares=0,
                    rule_id="REBALANCE",
                    rule_summary=f"{wording.rule_text('REBALANCE', params)}｜{warning}",
                    data_date=provenance.data_date,
                    execution_date=as_of,
                    reference_price=None,
                    limit_low=None,
                    limit_high=None,
                    limit_note=wording.REBALANCE_NO_ORDER_NOTE,
                    data_status=provenance.data_status,
                    source="playbook_rebalance",
                    data_reason=data_reason,
                )
            )

        self._store.set_total_deploy(total_deploy=new_total_deploy, source=REBALANCE_SOURCE)
        result = RebalanceResult(
            executed_at=as_of,
            status="ok",
            total_assets=total_assets,
            previous_total_deploy=portfolio.total_deploy,
            new_total_deploy=new_total_deploy,
            deployed_value=deployed,
            overshoot=overshoot,
            directives=directives,
            message=message,
            warnings=warnings,
        )
        if directives:
            self._store.record_directives(
                PlaybookEvaluation(
                    data_date=as_of,
                    execution_date=as_of,
                    mode="normal",
                    mode_reason=message,
                    is_schedule_day=False,
                    fast_market=FastMarketState(
                        active=False,
                        annualized_vol_20d=None,
                        large_move_days=0,
                        reason=None,
                    ),
                    rules_version=params.version,
                    params=params,
                    directives=directives,
                    effects=[],
                    warnings=warnings,
                    snapshot=[],
                )
            )
        return result

    def _evaluation_data_date(self, as_of: date) -> date:
        """The 依據資料日 an evaluation started now would run on.

        Read the same way :meth:`evaluate_today` reads it -- the latest bar date
        across the held symbols and the index -- and ``as_of`` when nothing came
        back at all, which is the fallback that method takes too. Never later
        than ``as_of``: a bar dated ahead of the day may not date a rule set into
        the future.

        This is the one place the confirmation flow touches market data, and it
        only reads: the date is needed because the row this dates has to be in
        force on the day the user confirmed it (see :meth:`confirm_rules`).
        """
        symbols = sorted({batch.symbol for batch in self._store.list_batches()})
        loaded = self._load_symbol_bars(symbols, today=as_of)
        index_bars = self._load_index_bars(today=as_of).bars
        latest = latest_bar_date(*(series.bars for series in loaded.values()), index_bars)
        return as_of if latest is None else min(latest, as_of)

    def _rule_set_status(self, as_of: date) -> RuleSetStatus:
        return RuleSetStatus(
            params=self._store.active_params(as_of),
            authorship=self._store.rule_set_authorship(as_of),
            portfolio=self._store.portfolio_state(),
            rules_effective_date=self._store.in_force_effective_date(as_of),
        )

    def rule_set_status(self, *, today: date | None = None) -> RuleSetStatus:
        """The rule set in force and its authorship record. Writes nothing.

        The read half of the confirmation flow: the screen that asks the user to
        adopt a rule set has to show the thresholds it is asking about, and they
        are the ones :meth:`evaluate_today` would run -- not a copy the client
        keeps. Reading this never counts as adopting anything (風控 R2: only
        :meth:`confirm_rules` writes the record).
        """
        return self._rule_set_status(today or datetime.now(UTC).date())

    def confirm_rules(self, *, capital: Decimal, today: date | None = None) -> RuleSetStatus:
        """Adopt the rule set in force as the user's own and record the capital.

        This is the one action that lifts the 歸屬語情境 1 block: before it the
        module holds a system default and says so, and produces no rule-driven
        directive at all (:meth:`_unauthored_evaluation`).

        It takes **no thresholds**. The set adopted is the one already in force,
        so a confirmation can never smuggle a parameter change past 鐵律④ -- a
        later change goes through :func:`request_rule_change` and takes effect on
        the next trading day. A first adoption is dated at the 依據資料日 the
        evaluation runs on (:meth:`_evaluation_data_date`), not at ``as_of``:
        鐵律④ delays *changes* and there is nothing here to delay away from,
        while a row dated a day ahead of the data is a row
        :meth:`PlaybookStore.in_force_effective_date` cannot see on the very day
        it was written -- which left the confirmation day stating 「生效日期讀取
        失敗」 about the set the user had just confirmed (五輪定稿 生效日對齊
        路線 (a)). The thresholds are identical to the ones already in force, so
        dating the row at the data date changes no threshold retroactively.

        Idempotent. A second call finds an authorship record already there and
        writes no new version, so re-submitting cannot walk the rule set forward
        one version per click. The capital *is* written again -- this is also the
        capital entry point, and every write carries its timestamp and source
        (CEO 裁決 D-2), so the later figure is auditable rather than silent.

        TOTAL_DEPLOY is ``capital × deploy_ratio`` of the version in force
        (CEO 裁決一), computed from the submitted figure alone: this is the
        opening capital, and recomputing it from what the book holds is the
        季末 REBALANCE's job (:meth:`rebalance`), on the day the user names.
        """
        as_of = today or datetime.now(UTC).date()
        if not self._store.rule_set_authorship(as_of).user_authored:
            current = self._store.active_params(as_of)
            self._store.confirm_rule_set(
                current.model_copy(
                    update={
                        "version": self._store.next_version(),
                        "effective_date": self._evaluation_data_date(as_of),
                    }
                )
            )
        params = self._store.active_params(as_of)
        self._store.set_capital(
            cash=capital,
            total_deploy=capital * params.deploy_ratio,
            source=CONFIRMATION_SOURCE,
        )
        return self._rule_set_status(as_of)

    def _recent_settlements(
        self, bar_days: Iterable[date], *, rule_set_confirmed: bool
    ) -> RecentSettlementsBlock:
        """ADR-0051: the recently judged lines, read back from the log.

        One ``SELECT`` and no write, on both paths of ``/today``. Only this read and
        its assembly are guarded: a failure is logged and the block says it could not
        be read, while the rest of the page -- the stop-loss lines -- still answers.
        """
        window = recent_window(bar_days, now=self._clock())
        try:
            return build_recent_settlements(
                self._store.read_judged_directives(),
                window=window,
                rule_set_confirmed=rule_set_confirmed,
            )
        except Exception:
            logger.exception("recent settlements could not be read")
            return unavailable_recent_settlements(
                window=window, rule_set_confirmed=rule_set_confirmed
            )

    def _unauthored_evaluation(self, as_of: date) -> PlaybookEvaluation:
        """The answer when no user rule set exists (歸屬語情境 1).

        風控 覆審: with no submission record the module may not produce a
        rule-driven directive (進場／停損／停利), and the 歸屬語 is replaced by the
        blocking sentence rather than shortened. Nothing is loaded, evaluated or
        written -- an evaluation the user never authorised leaves no trace
        either. EMERGENCY_EXIT is outside this gate entirely and the blocking
        sentence says so itself (題 8, third clause).

        Held shares are the one thing that has to be said out loud (三輪定稿
        題 9): the block also stops the S/P series, so a position that is still
        open goes a day without its stop loss being evaluated. The disclosure is
        an **existence check on the batch book only** -- no bar is loaded, no
        indicator computed and nothing written -- because the day still has to
        leave no trace, and every held symbol is listed in full.

        The exit confirmation block is filled here too (EX-2 出口零摩擦): the
        exit is reachable on this path, so its confirmation screen may not be
        left without the freeze it is about to impose. It is counted on an empty
        calendar because this path loads no bars by design; that costs nothing,
        since every day the count walks is after the last bar either way and
        resolves through the calendar's weekday fallback (see
        :func:`build_exit_confirm`).
        """
        book = self._store.list_batches()
        held = sorted(
            {
                batch.symbol
                for batch in book
                if batch.status == "open" and batch.remaining_shares > 0
            }
        )
        warnings = [wording.UNAUTHORED_HOLDING_NOTE.format(symbols="、".join(held))] if held else []
        # The one in-flight read of this path (ADR-0035 補充四 2.3(c)): SELECT
        # only, so the day still leaves no trace; nothing is loaded for it.
        in_flight = self._store.read_in_flight()
        entries, blocked_entries = _entry_before_exit_lines(in_flight.entries)
        # Unclassified: this path loads no bars to judge 判準 Z on (ADR-0039 Decision 7).
        exits = _pending_exit_lines(in_flight.exits, loaded=None, as_of=as_of)
        # The version in force -- what ``rule_set_status`` states and a
        # confirmation would adopt. Nothing is evaluated with it here; it is
        # carried for the figures a response restates (ADR-0031 C-5) and read
        # once for both that and the exit confirmation.
        params = self._store.active_params(as_of)
        return PlaybookEvaluation(
            data_date=as_of,
            execution_date=as_of,
            # 題 10: its own mode value, never 「正常」.
            mode="unconfirmed",
            mode_reason=wording.ATTRIBUTION_NO_USER_RULES,
            is_schedule_day=False,
            fast_market=FastMarketState(
                active=False, annualized_vol_20d=None, large_move_days=0, reason=None
            ),
            rules_version=0,
            params=params,
            directives=[],
            effects=[],
            warnings=warnings,
            snapshot=[],
            attribution=wording.ATTRIBUTION_NO_USER_RULES,
            # No rule set was evaluated at all today, so the ledger's 「無。」 may
            # not be explained away as 「無任何規則命中」 (題 12 fail-closed).
            rules_effective_date=None,
            rules_fully_evaluated=False,
            page_summary=wording.page_summary(
                data_date=as_of,
                rules_version=0,
                rules_effective_date=None,
                user_authored=False,
            ),
            exit_confirm=build_exit_confirm(
                params=params,
                calendar=TradingCalendar(()),
                as_of=as_of,
                stored_until=self._store.portfolio_state().emergency_until,
            ),
            pending_exit_directives=exits.directives,
            entry_before_exit_directives=entries,
            entry_before_exit_blocked_directives=blocked_entries,
            # W-B2L on the pending-exit rows of a labeled batch (ADR-0039 Decision 9).
            labeled_batches=labeled_batches_of(book),
            pending_exit_block=exits.block,
            # No bars on this path, so the 60-day floor (ADR-0051 Decision 8b).
            recent_settlements=self._recent_settlements((), rule_set_confirmed=False),
        )

    def evaluate_today(self, *, today: date | None = None) -> PlaybookEvaluation:
        """Run one evaluation off the latest closing data and persist the result.

        Settlement runs first: yesterday's lines have to reach the book before
        today's lines are decided, or the same batch would be re-issued every day
        (the T+1 half of CEO 裁決七). Settlement claims each row before the book
        moves, so running it again settles nothing twice.

        The evaluation itself writes, and before ADR-0035 every call wrote its
        lines again (N172-C10). It is now idempotent per 預定執行日 and decision
        (K1, K2), under one write lock (:meth:`PlaybookStore.commit_evaluation`):
        a repeated call logs only decisions no earlier call of the same
        預定執行日 made -- a new S1 once the data is back, say -- and applies a
        deferral or skip only with the line it belongs to. The effects left
        outside that transaction (pause, blacklist, freeze, defense, trailing,
        deferral reset) resolve to the same state for the same 依據資料日. The
        response lists the 預定執行日's **logged** lines (Decision 4), so every
        refresh shows the same table, and says so when an earlier R1 buy is on
        it that this run did not produce (Decision 5, S-α) -- see
        :func:`same_day_warnings`.

        Gated on authorship (風控 R2 / 覆審 歸屬語情境 1): a rule-driven directive
        may only be produced from rules the user submitted, so a book with no
        submission record gets the blocking sentence and no lines. The gate reads
        the explicit record, never a date.
        """
        as_of = today or datetime.now(UTC).date()
        authorship = self._store.rule_set_authorship(as_of)
        if not authorship.user_authored:
            return self._unauthored_evaluation(as_of)
        run = self._settle_pending(as_of)
        settlement = run.result
        # The one in-flight read after the settlement (ADR-0035 補充四 2.3(c)):
        # every in-flight list of this response derives from it.
        in_flight = self._store.read_in_flight()
        batches = self._store.list_batches()
        symbols = sorted({batch.symbol for batch in batches})
        loaded = self._evaluation_series(symbols, settled=run.loaded, today=as_of)
        index_series = self._load_index_bars(today=as_of)
        index_bars = index_series.bars

        calendar = build_calendar(
            *(series.bars for series in loaded.values()),
            index_bars,
        )
        data_date = latest_bar_date(*(series.bars for series in loaded.values()), index_bars)
        if data_date is None:
            # Nothing came back at all: still a 200-shaped answer, with the
            # gap stated, never a fabricated evaluation (鐵律⑤).
            data_date = as_of

        params = self._store.active_params(data_date)
        index = build_index_snapshot(
            index_bars,
            status=index_series.status,
            source=index_series.source,
            params=params,
            reason=index_series.reason,
            is_within_ttl=index_series.is_within_ttl,
        )
        markets: dict[str, MarketSnapshot] = {}
        for symbol, series in loaded.items():
            snapshot = build_market_snapshot(
                symbol,
                series.bars,
                status=series.status,
                source=series.source,
                reason=series.reason,
                is_within_ttl=series.is_within_ttl,
            )
            if snapshot is not None:
                markets[symbol] = snapshot

        self._store.roll_peak_closes(
            {symbol: snapshot.close for symbol, snapshot in markets.items()}
        )
        # One read transaction for the book, the cash and the buys in flight
        # (ADR-0049 D4), after the peaks moved: 總資產 may fall back on them.
        floor_inputs = self._store.read_cash_floor_inputs(as_of)
        book = list(floor_inputs.batches)
        portfolio = floor_inputs.portfolio
        evaluation = evaluate(
            data_date=data_date,
            calendar=calendar,
            params=params,
            index=index,
            markets=markets,
            batches=book,
            symbols=self._store.symbol_states(data_date),
            portfolio=portfolio,
            pending_buys=floor_inputs.pending_buys,
            previous_fast_market=self._store.fast_market_state(),
        )
        # The line-bound effects go with their lines, under the lock (C5).
        self._store.apply_effects(
            [effect for effect in evaluation.effects if effect.kind not in LINE_BOUND_EFFECTS],
            data_date=data_date,
            calendar=calendar,
        )
        self._store.save_fast_market(evaluation.fast_market, measured_on=data_date)
        # (甲) marks: a pure reading of what the engine was handed, written under
        # the commit's lock (ADR-0040 Decision 9, Decision 14 第 1 點).
        marks = evaluation_marks(evaluation, batches=book, markets=markets, index=index)
        closes = {symbol: snapshot.close for symbol, snapshot in markets.items()}
        # Pure: it runs with the write lock held (ADR-0049 C49-4).
        commit = self._store.commit_evaluation(
            evaluation,
            marks=marks,
            plan=lambda inputs, buys: allocate_cash_floor(
                inputs=inputs, buys=buys, closes=closes, params=params
            ),
            as_of=as_of,
        )
        if commit.cash_floor is None:
            raise RuntimeError("commit_evaluation returned no cash floor result")
        # ADR-0051 B1: after the commit, on the days ``calendar`` was built from.
        recent = self._recent_settlements(
            (bar.date for series in (*loaded.values(), index_series) for bar in series.bars),
            rule_set_confirmed=True,
        )
        # N190-I: an earlier S/P sell still unsettled next to a later one on this
        # page, from the settlement and the logged lines of this response only.
        settlement = with_earlier_sell_notes(settlement, logged=commit.logged, loaded=run.loaded)
        # §6 ②: the effective date of the row actually in force on the 依據資料日,
        # read from the store rather than from ``params`` -- a parameter set that
        # fell back to the system default carries a derived date, and the page
        # states this one as the rule set's own (裁決: 禁推斷頂替).
        rules_effective_date = self._store.in_force_effective_date(data_date)
        # 風控 2026-09-15 R1-b: what the data layer said about the index series
        # (cache, spliced sources) is shown with the evaluation it fed, verbatim.
        # Read from the loaded series, not the snapshot: when no bar came back
        # at all the snapshot is ``None`` and the loader's own sentence (which
        # source reported what) is exactly what the reader needs (風控 R4-a).
        entries, blocked_entries = _entry_before_exit_lines(in_flight.entries)
        warnings = same_day_warnings(
            evaluation,
            commit,
            markets=markets,
            batches=book,
            portfolio=portfolio,
            blocked=g1_blocked_entries(in_flight.entries),
            refused_ids={line.directive_id for line in settlement.unsettled if line.refused_by_g1},
            entries=entries,
            index=index,
        )
        # RC-1712: after (甲), on the same in-flight read and the settlement's own
        # series the pending-exit block below classifies on (RC-1725 第 1、2 點).
        warnings = exit_covered_holding_notes(
            warnings,
            exits=in_flight.exits.state,
            series_for=settled_series_for(run.loaded),
            markets=markets,
            batches=book,
        )
        if index_series.reason:
            warnings.append(wording.index_data_reason_note(index_series.reason))
        # W-B2／W-B2L: the book this evaluation ran on (C-B8, 補充一 S-3 第 3、4 點).
        labeled = labeled_batches_of(book)
        # Classified on the settlement's own series (ADR-0039 Decision 3, 風控 P-1).
        exits = _pending_exit_lines(in_flight.exits, loaded=run.loaded, as_of=as_of)
        return evaluation.model_copy(
            update={
                # Decision 4: what the log holds for this 預定執行日, so 「無」
                # statements derived from it (``no_directive_note``) read the
                # same list the page shows (風控 二-3 第 1 點).
                "directives": commit.logged,
                # Decided on the locked result, not on the preview (ADR-0049 C49-8).
                "rules_fully_evaluated": (
                    evaluation.complete_before_floor and commit.cash_floor.cut_nothing
                ),
                # Its sentences are no longer in ``warnings``.
                "floor_preview_notes": (),
                "snapshot": _labeled_snapshot(evaluation.snapshot, labeled),
                "labeled_batches": labeled,
                "warnings": warnings,
                "settlement": settlement,
                "attribution": wording.attribution_note(authorship),
                "rules_effective_date": rules_effective_date,
                "page_summary": wording.page_summary(
                    data_date=evaluation.data_date,
                    rules_version=evaluation.rules_version,
                    rules_effective_date=rules_effective_date,
                    user_authored=authorship.user_authored,
                ),
                # Counted for today, not for 依據資料日: the confirmation screen
                # predicts what submitting *now* costs, which is what
                # :meth:`emergency_exit` reads (``active_params(as_of)``).
                "exit_confirm": build_exit_confirm(
                    params=self._store.active_params(as_of),
                    calendar=calendar,
                    as_of=as_of,
                    stored_until=self._store.portfolio_state().emergency_until,
                ),
                "pending_exit_directives": exits.directives,
                "entry_before_exit_directives": entries,
                "entry_before_exit_blocked_directives": blocked_entries,
                "pending_exit_block": exits.block,
                "recent_settlements": recent,
            }
        )

    def emergency_exit(self, *, today: date | None = None) -> EmergencyExitResult:
        """Liquidate every batch and freeze the schedule for 20 trading days.

        Available in every mode and at any time (風控 R11): it is the user's own
        escape hatch, so it is never gated on a schedule day, a data status or a
        freeze. A symbol whose price could not be loaded is still liquidated --
        the line simply carries no reference price, because there is none to
        state (風控 R5: say what is missing, do not invent it).

        The 歸屬語情境 1 gate on :meth:`evaluate_today` deliberately does **not**
        apply here (CEO EX-2/EX-4, 出口零摩擦): these lines come from an action
        the user just submitted, not from rules the system holds on their behalf,
        and adding a precondition to the exit is the one thing the exit may not
        have. The authorship record is therefore not read at all here (三輪定稿
        題 7): the response carries an EXIT 歸屬語 (:data:`wording.EXIT_ATTRIBUTION`
        or, when earlier lines are described, 風控 N-166 S5／S4), which attributes
        the lines to the submitted action, and never the blocking sentence --
        printing 「在你確認規則集之前不會產生指令」 next to lines the exit just
        produced would contradict the lines themselves.

        **Repeat-safe (ADR-0033, CEO #76 方案 (d)).** A second submission -- a
        double click, a second tab, a retried request -- writes a line only for
        a held batch no unsettled EMERGENCY sell covers yet, and always answers
        200 with no new precondition (EX-2, EX-3, C-6). Everything that reaches
        a resolver happens first; the decision and both writes happen inside one
        write-locked transaction (:meth:`PlaybookStore.commit_emergency_exit`),
        so concurrent exits cannot both write and a failure leaves nothing
        half-written. The 恢復日 is the later of the stored one and this
        submission's own count (CEO #77): a repeat on a later day extends the
        freeze and the message says so (風控 S6); a stored later date is kept and
        stated as kept (風控 S7).
        """
        as_of = today or datetime.now(UTC).date()
        # Read outside the lock only to know which symbols to load; every
        # decision below is taken from what the lock re-reads (C-2).
        symbols = sorted({batch.symbol for batch in self._store.list_batches()})
        loaded = self._load_symbol_bars(symbols, today=as_of)
        index_bars = self._load_index_bars(today=as_of).bars
        calendar = build_calendar(*(series.bars for series in loaded.values()), index_bars)
        params = self._store.active_params(as_of)
        freeze_days = params.emergency_freeze_trading_days
        execution_date = calendar.next_trading_day(as_of)
        computed_until = calendar.shift(as_of, freeze_days)

        state, plan, read = self._store.commit_emergency_exit(
            lambda locked: plan_emergency_exit(
                locked,
                loaded=loaded,
                params=params,
                as_of=as_of,
                execution_date=execution_date,
                computed_until=computed_until,
            ),
            stamped_on=as_of,
        )
        entries, entry_lines, blocked_lines = _exit_entries(
            read,
            open_batches=state.open_batches,
            named=[*plan.directives, *(item.directive for item in plan.pending)],
            as_of=as_of,
        )

        until = plan.emergency_until
        previous = state.emergency_until
        pending_dates = tuple(item.directive.execution_date for item in plan.pending)
        pending = wording.ExitPending(
            batches=len(plan.covered),
            shares=sum(batch.remaining_shares for batch in plan.covered),
            execution_dates=pending_dates,
            past_due_dates=tuple(day for day in pending_dates if day < as_of),
            stale=tuple(plan.stale),
        )
        new_shares = sum(directive.shares for directive in plan.directives)
        # 風控 S6: only a freeze that was running and is now later was extended.
        extended = previous is not None and as_of <= previous and until > previous
        message = wording.emergency_exit_message(
            new_batches=len(plan.directives),
            new_shares=new_shares,
            execution_date=execution_date,
            executed_at=as_of,
            freeze_days=freeze_days,
            until=until,
            pending=pending,
            extended_from=previous if extended else None,
            freeze_kept=until != computed_until,
            entries=entries,
        )
        # The mode line is rendered for today, not lifted from ``message``: the
        # 「第 N/20 交易日」 counter is only true on the day it was computed, so
        # nothing may store it (覆審: mode_reason 禁存快照字串). It is counted
        # from the same 依據資料日 :meth:`evaluate_today` uses -- the latest bar
        # of the same loads, ``as_of`` when none came back -- through the same
        # function, so the exit's answer and the same day's ``/today`` state the
        # same line (風控 2026-10-31 第二次裁示 V-16, suggested).
        data_date = (
            latest_bar_date(*(series.bars for series in loaded.values()), index_bars) or as_of
        )
        mode_reason = emergency_mode_reason(
            calendar=calendar, data_date=data_date, until=until, freeze_days=freeze_days
        )
        return EmergencyExitResult(
            executed_at=as_of,
            execution_date=execution_date,
            directives=plan.directives,
            pending_directives=[item.directive for item in plan.pending],
            total_shares=new_shares,
            freeze_until=until,
            message=message,
            warnings=plan.warnings,
            # W-B1／W-B1b describe earlier R lines, so they never pick the 歸屬語.
            attribution=wording.emergency_exit_attribution(
                new_batches=len(plan.directives),
                pending_batches=pending.batches,
                stale_batches=len(pending.stale),
            ),
            mode_reason=mode_reason,
            labeled_batches=labeled_batches_of(state.open_batches),
            entry_before_exit_directives=entry_lines,
            entry_before_exit_blocked_directives=blocked_lines,
        )


def request_rule_change(
    *,
    store: PlaybookStore,
    calendar: TradingCalendar,
    changes: Mapping[str, object],
    submitted_at: date,
    fast_market_vol: float | None = None,
    fast_market_moves: int = 0,
) -> RuleChangeReceipt:
    """鐵律④: record a rule change for the next trading day, never for today.

    There is no argument that makes this take effect immediately, which is the
    entire point of the rule: the request is accepted, dated and stored. 風控 R14
    is satisfied because nothing is refused outright -- only delayed -- and
    CEO 裁決六 is satisfied because a fast market appends the current volatility
    to the sentence instead of relaxing the cooling period.
    """
    current = store.active_params(submitted_at)
    effective = calendar.next_trading_day(submitted_at)
    version = store.next_version()
    updated = current.model_copy(
        update={**dict(changes), "version": version, "effective_date": effective}
    )
    store.submit_rule_change(updated)
    message = wording.RULE_CHANGE_PENDING.format(
        effective_date=effective.isoformat(), version=version
    )
    fast = (
        fast_market_vol is not None and fast_market_vol > current.fast_market_vol_threshold
    ) or fast_market_moves >= current.fast_market_move_count
    if fast:
        # 覆審: an absent volatility is stated as absent, never rendered as 「—%」.
        message += wording.fast_market_note(
            vol=fast_market_vol,
            lookback=current.fast_market_lookback_days,
            moves=fast_market_moves,
            move_pct=current.fast_market_move_pct,
        )
    return RuleChangeReceipt(
        version=version,
        submitted_at=submitted_at,
        effective_date=effective,
        message=message,
    )


def settle_open_price(directive: Directive, open_price: Decimal) -> Directive:
    """Stamp a line's T+1 outcome; re-exported for service-layer callers."""
    return settle_directive(directive, open_price=open_price)
