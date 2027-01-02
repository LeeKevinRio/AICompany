"""Data model for the playbook engine: inputs, state, parameters, directives.

Money and price ratios are ``Decimal`` end to end (the project data convention);
only the annualised volatility of the index is a float, because it comes out of
a log-return computation where exactness has no meaning.

Three families live here:

* **Snapshots** -- what the market said on the 依據資料日 ``T`` (per symbol and
  for the index). They carry their own ``data_status`` / ``source`` so 鐵律⑤ and
  風控 R5/R6 can be decided from the input itself, not from a side channel.
* **State** -- everything that has to survive between schedule days: batches,
  deferral counters, pauses, blacklist, freeze and defense flags. The engine
  reads it and returns :class:`StateEffect` records; only the store writes.
* **Parameters** -- :class:`RuleParams`, versioned and dated. 鐵律④ means a
  submitted change is never the version used today (see
  :mod:`app.playbook.store`), so the parameter set is an input like any other.

Every threshold in :class:`RuleParams` restates a number from the user's own
rule set; none of them is a default the engine invented.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

#: The five actions the user's rule set names (買進/賣出/順延/跳過/無動作).
#: 凍結 is a *mode*, not a per-line action, so it is not in this list: a frozen
#: schedule produces no R-series line at all rather than a "凍結" line.
Action = Literal["buy", "sell", "defer", "skip", "none"]

#: 正常／防守（M1）／全凍結（S3）／緊急出清後凍結（EMERGENCY_EXIT）／待確認規則集.
#: ``unconfirmed`` is its own value rather than a reuse of ``normal`` (三輪定稿
#: 題 10): a book that produces no rule-driven line is not running normally, and
#: labelling it 正常 would make the one state the user has to act on invisible.
Mode = Literal["normal", "defense", "frozen", "emergency_frozen", "unconfirmed"]

#: Lifecycle of one batch. ``planned`` has never been filled, ``open`` holds
#: shares, ``closed`` was sold out, ``skipped`` was abandoned by R3.
BatchStatus = Literal["planned", "open", "closed", "skipped"]

#: T+1 execution outcome of one directive (CEO 裁決七).
DirectiveStatus = Literal["pending", "executed", "missed"]

#: The two outcomes a settlement can stamp on a line; ``pending`` is not one.
JUDGED_STATUSES: tuple[DirectiveStatus, ...] = ("executed", "missed")

#: Rule ids exactly as the user wrote them, plus ``REBALANCE`` -- the quarterly
#: recomputation of TOTAL_DEPLOY (CEO 裁決一), which is a dated capital decision
#: rather than a market rule, and so has no R/S/P number of its own.
RuleId = Literal[
    "R1",
    "R2",
    "R3",
    "R4",
    "S1",
    "S2",
    "S3",
    "P1",
    "P2",
    "P3",
    "M1",
    "IRON1",
    "EMERGENCY",
    "REBALANCE",
]


class RuleParams(BaseModel):
    """One dated version of the rule parameters (鐵律④: 次日生效).

    ``version`` is monotonic and ``effective_date`` is the first day the version
    may be used. The engine is handed the version that is already effective for
    the 依據資料日; it has no way to reach a pending one.
    """

    model_config = ConfigDict(frozen=True)

    version: int = 1
    effective_date: date

    # --- capital allocation (CEO 裁決一/二) ---
    #: 現金 30% 鐵律 -- the floor cash may not go below.
    cash_floor_ratio: Decimal = Decimal("0.30")
    #: TOTAL_DEPLOY = 總資產 × 70%, locked at the start of the quarter.
    deploy_ratio: Decimal = Decimal("0.70")
    n_targets: int = 5
    batches_per_target: int = 3

    # --- entry (R) ---
    r2_change_pct_limit: Decimal = Decimal("3")
    r2_bias_limit: Decimal = Decimal("10")
    r3_max_defers: int = 3

    # --- stop loss (S) ---
    s1_ratio: Decimal = Decimal("0.90")
    s1_defense_ratio: Decimal = Decimal("0.93")
    s2_ratio: Decimal = Decimal("0.85")
    s2_blacklist_trading_days: int = 60
    s3_unrealized_pct: Decimal = Decimal("-8")
    s3_freeze_trading_days: int = 10

    # --- take profit (P) ---
    p1_ratio: Decimal = Decimal("1.20")
    p2_ratio: Decimal = Decimal("1.35")
    p2_trailing_peak_ratio: Decimal = Decimal("0.88")
    p3_bias_limit: Decimal = Decimal("15")
    p3_bias_limit_high_vol: Decimal = Decimal("20")
    p3_cooldown_trading_days: int = 10

    # --- market master switch (M1) ---
    m1_consecutive_days: int = 3
    #: 月線 window in trading days. The Taiwan convention on a daily chart is the
    #: 20 日均線; it is a parameter so a different reading can be dated in
    #: rather than patched into code.
    index_monthly_line_window: int = 20

    # --- fast market (CEO 裁決六) ---
    fast_market_vol_threshold: float = 30.0
    fast_market_move_pct: Decimal = Decimal("2")
    fast_market_move_count: int = 2
    fast_market_lookback_days: int = 5
    emergency_freeze_trading_days: int = 20

    # --- T+1 execution (CEO 裁決七) ---
    #: 限價帶 = T 收盤 ±2%. Stop-loss (S 系列) lines carry no band at all.
    slippage_band_pct: Decimal = Decimal("2")


class RuleSetAuthorship(BaseModel):
    """Whether the rules in force are the user's own, and since which version.

    風控 R2/R3 and the 覆審 歸屬語 branches read this and nothing else. It is
    decided by an **explicit record** -- a confirmation flag or a submitted
    parameter version -- never by inferring authorship from a date: a system
    default carries an effective date too, and reading ownership out of one
    would put the user's name on rules they never wrote.
    """

    model_config = ConfigDict(frozen=True)

    #: ``False`` means 歸屬語情境 1: no user record, so no directive is produced.
    user_authored: bool
    #: The version the authorship record names; ``None`` only when unauthored.
    version: int | None = None
    #: 規則版本生效日 -- the only thing ``{RULE_SET_DATE}`` may be bound to.
    #: ``None`` on an authored rule set means 歸屬語情境 2 (date unreadable).
    rule_set_date: date | None = None


class MarketSnapshot(BaseModel):
    """One symbol's 依據資料日 close and the indicators the rules read."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    data_date: date
    close: Decimal
    #: 漲跌幅 in percent (``+3.5`` means +3.5%). ``None`` when there is no
    #: previous close to compare against.
    change_pct: Decimal | None
    ma25: Decimal | None
    #: BIAS25 = (close - MA25) / MA25 in percent.
    bias25: Decimal | None
    #: Ladder rung that answered (``fresh`` / ``backup`` / ``cached_stale`` /
    #: ``unavailable``) -- 風控 R5.
    data_status: str
    source: str
    #: The data layer's own sentence about the series (``ProviderResult.reason``):
    #: why it is the cache, or that it is spliced from more than one source
    #: (ADR-0009 D-7 / ADR-0005 D-5). ``None`` when there is nothing to say.
    data_reason: str | None = None
    #: 高波動清單 membership only changes the P3 threshold (15% -> 20%).
    high_volatility: bool = False
    #: ``ProviderResult.is_within_ttl`` of the load, passed on untouched (ADR-0040
    #: Decision 3): ``True`` only for a ``cached_stale`` answer the data layer judged
    #: to hold the latest session. Read together with ``data_status`` (ADR-0005 D-2).
    is_within_ttl: bool | None = None


class IndexSnapshot(BaseModel):
    """加權指數 for M1 and the fast-market test."""

    model_config = ConfigDict(frozen=True)

    data_date: date
    close: Decimal
    monthly_line: Decimal | None
    #: Consecutive trading days whose close sat below the monthly line, counted
    #: up to and including ``data_date``.
    days_below_monthly_line: int
    #: 20 日年化波動率 in percent; ``None`` when there is not enough history.
    annualized_vol_20d: float | None
    #: How many of the last N trading days moved |漲跌幅| ≥ 2%.
    large_move_days: int
    data_status: str
    source: str
    #: The data layer's sentence about the index series (cache, spliced sources
    #: -- ADR-0009 D-7), carried so the mode reason it feeds can be qualified
    #: (風控 2026-09-15 R1-b). ``None`` when there is nothing to say.
    data_reason: str | None = None
    #: ``ProviderResult.is_within_ttl`` of the index load, untouched (ADR-0040 Decision 3).
    is_within_ttl: bool | None = None


class BatchState(BaseModel):
    """One of the three batches of one symbol, plus its schedule counters."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int = Field(ge=1)
    status: BatchStatus = "planned"
    entry_date: date | None = None
    #: Per-share cost of this batch (never an average across batches).
    cost: Decimal | None = None
    #: Shares originally filled -- the denominator P1/P2 read (賣 1/3 of 本批).
    shares: int = 0
    remaining_shares: int = 0
    #: 波段最高收盤 since entry, rolled forward every trading day.
    peak_close: Decimal | None = None
    p1_done: bool = False
    p2_done: bool = False
    p3_last_date: date | None = None
    #: Set by P2 (餘轉移動停利) and by M1 defense on a profitable batch.
    trailing_active: bool = False
    #: R2 deferrals accumulated for this batch; R3 skips it at 3.
    defer_count: int = 0
    #: T+1 lines of this batch that came back MISSED. CEO 裁決 E-2 aligns the
    #: retry ceiling with R3, so this counter is read against ``r3_max_defers``.
    missed_count: int = 0
    #: The schedule day this batch is queued for, if any.
    scheduled_date: date | None = None
    #: ADR-0034 L4 (補充一 S-3 第 2 點): the EMERGENCY_EXIT ``as_of`` stamped on the
    #: buy that filled this batch, copied by :meth:`PlaybookStore.settle` when it
    #: filled (C-B6). ``None`` for every other batch; never back-filled, never
    #: cleared. The 落檔事實 W-B2／W-B2L are decided from (風控 D6).
    entry_before_exit_on: date | None = None


class SymbolState(BaseModel):
    """Per-symbol flags that outlive a single batch."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    #: S1 排程暫停 -- lifted when the close stands back above MA25.
    paused: bool = False
    paused_since: date | None = None
    #: S2 黑名單, 60 交易日 (CEO 裁決四). 名額不補.
    blacklisted: bool = False
    blacklist_until: date | None = None


class PortfolioState(BaseModel):
    """Portfolio-level money and the three freeze/defense flags."""

    model_config = ConfigDict(frozen=True)

    cash: Decimal
    #: 期初鎖定的 TOTAL_DEPLOY (CEO 裁決一). Realised gains do not raise it.
    total_deploy: Decimal
    #: When the locked value was written, and by which path (CEO 裁決 D-2:
    #: 鎖定值落檔含時間戳與輸入來源). ``None`` until capital is set once.
    total_deploy_set_at: datetime | None = None
    #: ``initial`` / ``rebalance`` / whatever the caller named as its input.
    total_deploy_source: str | None = None
    #: S3 全凍結 end date, inclusive. ``None`` when not frozen.
    freeze_until: date | None = None
    freeze_reason: str | None = None
    #: EMERGENCY_EXIT 凍結 end date, inclusive (20 交易日).
    emergency_until: date | None = None
    defense_active: bool = False
    defense_since: date | None = None


class RuleSetStatus(BaseModel):
    """The rule set in force, who authored it, and the capital recorded for it.

    The answer to both 「這份規則集現在長什麼樣」 and 「使用者確認過了沒」, so a
    confirmation screen states the thresholds it is about to adopt from the same
    parameter version :meth:`~app.playbook.service.PlaybookService.evaluate_today`
    would run, instead of from a copy the client holds.

    ``rules_effective_date`` is read from the stored row through
    :meth:`~app.playbook.store.PlaybookStore.in_force_effective_date`, so it is
    ``None`` while no row answers -- a system default carries an
    ``effective_date`` of its own and that derived date may never stand in for
    this one (裁決: 只取 in-force effective_date，禁推斷頂替).
    """

    model_config = ConfigDict(frozen=True)

    params: RuleParams
    authorship: RuleSetAuthorship
    portfolio: PortfolioState
    rules_effective_date: date | None = None


class StateEffect(BaseModel):
    """A state change the engine decided on and the store must persist.

    The engine stays pure: it never writes. Each effect names what changed, for
    whom, and carries the sentence that explains it, so the directive log
    (風控 R16) can be reconstructed from effects alone.
    """

    model_config = ConfigDict(frozen=True)

    kind: Literal[
        "pause_symbol",
        "resume_symbol",
        "blacklist",
        "freeze_portfolio",
        "defense_on",
        "defense_off",
        "defer_increment",
        "defer_reset",
        "batch_entered",
        "batch_reduced",
        "batch_closed",
        "batch_skipped",
        "p1_done",
        "p2_done",
        "p3_marked",
        "trailing_on",
        "emergency_exit",
    ]
    symbol: str | None = None
    batch_no: int | None = None
    #: Shares moved, or trading days of a freeze -- whichever the kind implies.
    value: int | None = None
    note: str


class Directive(BaseModel):
    """One line of the 今日指令表.

    Carries the full T/T+1 provenance CEO 裁決七 requires on *every* line:
    依據資料日 (``data_date``), 預定執行日 (``execution_date``) and 參考價
    (``reference_price``), plus the slippage band. Stop-loss lines carry no band
    (``limit_low``/``limit_high`` are ``None``): leaving is more important than
    the price it leaves at.
    """

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int | None
    action: Action
    shares: int
    rule_id: RuleId
    #: 最小事實陳述 of what the rule says and what was measured (風控 R1).
    rule_summary: str
    data_date: date
    execution_date: date
    reference_price: Decimal | None
    limit_low: Decimal | None
    limit_high: Decimal | None
    #: Why the band is what it is, including "停損無滑價帶" when it is absent.
    limit_note: str
    data_status: str
    source: str
    #: ``MarketSnapshot.data_reason`` as it was when the line was issued --
    #: persisted, not recomputed, so the ledger can show the data state the
    #: line was actually decided on (風控 2026-09-15 R3).
    data_reason: str | None = None
    status: DirectiveStatus = "pending"


class LabeledBatch(BaseModel):
    """A batch carrying the W-B2 label (ADR-0034 補充一 S-3; ADR-0035 補充四 2.2(c)).

    ``entry_date`` is what W-B2L's ``{entry_date}`` states. Built by the service
    (:func:`app.playbook.service.labeled_batches_of`) from one list of batches --
    ``book`` on ``/today``, the exit's C-2 open batches, ``list_batches`` while
    unauthored -- and read only through the W-B2L rule
    :func:`app.playbook.service.entry_before_exit_note`, which ``_lines`` and the
    batch rows call. The two share counts come from that same list (補充四釐清七
    E-29): W-B2LS states ``remaining_shares`` and checks an S2 line against
    ``symbol_open_shares``.
    """

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int
    entry_date: date
    #: E-29: this batch's ``remaining_shares`` in that list.
    remaining_shares: int
    #: E-29: ``engine._symbol_average_cost(...)[1]`` of the symbol in that list --
    #: the share count an S2 line computed on it carries.
    symbol_open_shares: int


class BatchSnapshot(BaseModel):
    """One open batch as shown in the 部位快照."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int
    status: BatchStatus
    entry_date: date | None
    cost: Decimal | None
    close: Decimal | None
    remaining_shares: int
    peak_close: Decimal | None
    #: (close - cost) / cost in percent; ``None`` when either side is unknown.
    unrealized_pct: Decimal | None
    #: ADR-0034 補充一 S-3 第 3 點 (C-B8): :attr:`BatchState.entry_before_exit_on`
    #: as stored, copied by the engine and nothing else.
    entry_before_exit_on: date | None = None
    #: W-B2 ``ENTRY_BEFORE_EXIT_LABEL`` while the batch is open and labeled;
    #: rendered by the service, never by the engine.
    entry_before_exit_label: str | None = None
    #: W-B2L ``ENTRY_BEFORE_EXIT_NOTE``, same condition, right after W-B2 on the
    #: batch row (same row, never folded, never a tooltip). Rendered by the service
    #: through the one W-B2L rule :func:`app.playbook.service.entry_before_exit_note`.
    entry_before_exit_note: str | None = None


class FastMarketState(BaseModel):
    """Whether the fast-market test fired, and on which measurement.

    CEO 裁決六: a fast market *raises* the refusal strength, never lowers it, so
    this state is reported alongside every refusal rather than being used to
    relax a rule.

    The state is persisted between days (風控 FM-1). When the index snapshot is
    missing or stale the previous verdict is carried forward untouched --
    ``carried_forward`` says so on the response -- and the test can never fire
    for the *first* time on data that is not usable: entering 快市 is a judgement
    about the market, and unusable data is not a measurement of the market.
    """

    model_config = ConfigDict(frozen=True)

    active: bool
    annualized_vol_20d: float | None
    large_move_days: int
    reason: str | None
    #: ``True`` when this verdict was carried over from an earlier day because
    #: today's index data was not usable.
    carried_forward: bool = False
    #: 依據資料日 the verdict was actually measured on.
    measured_on: date | None = None
    #: The rendered 沿用／無前次判定 sentence for a carried verdict
    #: (:data:`~app.playbook.wording.FAST_MARKET_CARRIED_NOTE` or
    #: ``FAST_MARKET_NO_HISTORY_NOTE``), ``None`` on a measured one. The same
    #: sentence is also in ``warnings``; it is repeated on the state itself so a
    #: 快市 badge with no ``reason`` can render its explanation next to the badge
    #: (排程台頁面審查 required) without pattern-matching the warnings list.
    carried_note: str | None = None


class SettledLine(BaseModel):
    """One directive whose T+1 outcome has been stamped onto the book."""

    model_config = ConfigDict(frozen=True)

    directive_id: int
    directive: Directive
    #: The 開盤價 the outcome was decided against.
    open_price: Decimal


class UnsettledLine(BaseModel):
    """One directive that could **not** be settled, and why (風控 R5).

    A line with no opening price is reported as unsettled rather than being
    guessed at, closed at the reference price, or silently dropped.
    """

    model_config = ConfigDict(frozen=True)

    directive_id: int
    directive: Directive
    reason: str
    #: G1 refused this line's claim in this run (ADR-0035 Decision 6′): its
    #: batch is no longer ``planned``. Structured, so a reader that must not
    #: list the line twice (風控 2026-11-01 P2(d), W-B6b) never reads ``reason``.
    refused_by_g1: bool = False


class SettlementResult(BaseModel):
    """What one settlement run did (CEO 裁決七 T+1 結算).

    Replay-safe: a line is claimed in the log before the book is touched, so
    running this twice over the same day settles nothing the second time and
    ``settled`` comes back empty rather than deducting the same shares again.
    """

    model_config = ConfigDict(frozen=True)

    settled_on: date
    settled: list[SettledLine]
    unsettled: list[UnsettledLine]
    warnings: list[str]

    @property
    def executed(self) -> int:
        return sum(1 for line in self.settled if line.directive.status == "executed")

    @property
    def missed(self) -> int:
        return sum(1 for line in self.settled if line.directive.status == "missed")


class RebalanceResult(BaseModel):
    """季末 REBALANCE: TOTAL_DEPLOY recomputed from the assets of the day.

    Two-way by construction (CEO 裁決 D-1): the new value is 總資產 × 70%
    whether that is above or below the locked one. When the book already holds
    more than the new TOTAL_DEPLOY the overshoot is stated in ``warnings`` *and*
    written to the directive log as a ``REBALANCE`` line -- 超額不得靜默. The
    rule set has no rule that trims an overshoot, so the line carries 無動作 and
    says what was measured rather than inventing a sell instruction.
    """

    model_config = ConfigDict(frozen=True)

    executed_at: date
    status: Literal["ok", "insufficient_data"]
    total_assets: Decimal | None
    previous_total_deploy: Decimal
    new_total_deploy: Decimal | None
    deployed_value: Decimal | None
    #: ``deployed_value - new_total_deploy`` when positive, else ``None``.
    overshoot: Decimal | None
    directives: list[Directive]
    message: str
    warnings: list[str]


class ExitConfirm(BaseModel):
    """What the EMERGENCY_EXIT confirmation screen has to state *before* submit.

    The freeze length is a rule parameter and the recovery date is counted on
    the trading calendar, so neither may be written down anywhere but here: a
    client that mirrors 「20 交易日」 is wrong the day the parameter moves, and a
    stored date is wrong the day after it was computed. Both are recomputed on
    every response, exactly like the 「第 N/20 交易日」 counter in
    :data:`app.playbook.wording.MODE_REASON_EMERGENCY`.

    ``checks`` is the rendered output of
    :func:`app.playbook.wording.exit_confirm_checks` -- the four approved
    sentences with this run's numbers already in them, so the confirmation
    screen renders them verbatim and cannot compose its own.
    """

    model_config = ConfigDict(frozen=True)

    #: ``RuleParams.emergency_freeze_trading_days`` of the version in force.
    freeze_days: int
    #: 預計恢復日: ``freeze_days`` trading days after the day this was computed.
    freeze_until: date
    checks: list[str]


#: ADR-0039 Decision 1: which kind of row / section of the pending-exit block --
#: still covering its batch under 判準 Z, no longer covering it, or not
#: classified at all (the unauthored path loads no bars, so it never judges).
PendingExitCoverage = Literal["covering", "stale", "unclassified"]


class PendingExitRow(BaseModel):
    """One row of the pending-exit block: one batch, in one kind (ADR-0039 Decision 4).

    One ``(symbol, batch_no)`` per kind (風控 F-8(1)); ``shares`` is the batch's
    ``remaining_shares`` as read, never a sum of its lines (C4″, P-6). ``text``
    and ``notes`` are already rendered sentences in their fixed order (補充一
    S-1 第 4 點). ``directives`` are the row's own lines -- the EMERGENCY sells
    of this batch in this kind, oldest first -- kept so the response can derive
    the row's W-B2L through ``_lines`` (Decision 9); they are not sent.
    """

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int
    shares: int
    coverage: PendingExitCoverage
    #: 風控 P-2: whether the batch has a line that still covers it. ``True`` on
    #: a covering row, decides A-11／A-12 on a stale row, ``None`` when
    #: unclassified -- the unauthored path cannot know (P-3).
    batch_has_covering: bool | None
    #: The row's lines' 預定執行日, de-duplicated and ascending.
    execution_dates: list[date]
    text: str
    notes: list[str]
    directives: list[Directive]


class PendingExitSection(BaseModel):
    """One section of the pending-exit block: label, lead, rows (ADR-0039 Decision 1)."""

    model_config = ConfigDict(frozen=True)

    kind: PendingExitCoverage
    #: A-7 or A-8; ``None`` when the section is rendered without a label.
    label: str | None
    #: A-3, A-9 or A-4.
    lead: str
    rows: list[PendingExitRow]


class PendingExitBlock(BaseModel):
    """The pending-exit block (A-1 its title), composed by the service (ADR-0039 Decision 1, 5).

    Never empty: with no row at all there is no block (``None``, C14).
    """

    model_config = ConfigDict(frozen=True)

    #: A-1.
    title: str
    #: A-2 with ``{read_at}`` left in place for the client (Decision 16 P-8, C19).
    lead_template: str
    #: covering then stale on the authored path; unclassified alone otherwise.
    sections: list[PendingExitSection]
    #: [A-14] authored; [A-13, A-14] unauthored.
    closing_notes: list[str]


#: ADR-0049 D1: why a buy is still in the reservation set P. ``A`` not due yet,
#: ``B`` due without an opening price, ``C`` refused by G1, ``D`` claimed but not
#: booked (its batch is neither open nor closed).
ReserveClass = Literal["A", "B", "C", "D"]

#: ADR-0049 D3: why no new buy may be opened, in the fixed order the reason
#: sentences are shown in (RC-2006 第 1～6 號). Several may hold at once.
CashFloorReason = Literal[
    "cash_negative",
    "total_assets_not_positive",
    "holding_unvalued",
    "reserve_unbounded",
    "rules_changed",
    "insufficient_after_reserve",
]

#: What the cash floor did to one new buy. ``paused`` is the whole-run stop
#: (:attr:`CashFloorState.reasons`); the other zero-share outcomes are the line's own.
BuyOutcome = Literal[
    "full", "reduced", "exhausted", "no_reference_price", "no_worst_price", "paused"
]


class PendingBuy(BaseModel):
    """One row of the reservation set P as the store read and classified it (ADR-0049 D1)."""

    model_config = ConfigDict(frozen=True)

    directive_id: int
    directive: Directive
    reserve_class: ReserveClass


class ReservedBuy(BaseModel):
    """A :class:`PendingBuy` with the highest price it can still fill at (ADR-0049 D2)."""

    model_config = ConfigDict(frozen=True)

    directive_id: int
    directive: Directive
    reserve_class: ReserveClass
    #: ``None`` when the price has no upper bound: either end of the band is missing.
    worst_price: Decimal | None

    @property
    def amount(self) -> Decimal | None:
        """Cash this buy holds back, ``shares x worst_price``; ``None`` when unbounded."""
        if self.worst_price is None:
            return None
        return self.worst_price * Decimal(self.directive.shares)


class CashFloorInputs(BaseModel):
    """What the cash floor is computed from, read in one transaction (ADR-0049 D4)."""

    model_config = ConfigDict(frozen=True)

    batches: tuple[BatchState, ...]
    portfolio: PortfolioState
    #: The reservation set P, oldest first.
    pending_buys: tuple[PendingBuy, ...]
    #: Version of the parameter row in force when the write lock was held; ``None``
    #: on the preview, which runs before the lock.
    rules_version_in_force: int | None = None
    #: That row differs from the parameters the evaluation ran with (RC-1984).
    rules_changed: bool = False


class BuyAllocation(BaseModel):
    """How many shares the cash floor left one new buy, and why."""

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int | None
    planned: int
    shares: int
    outcome: BuyOutcome


class CashFloorState(BaseModel):
    """鐵律①'s figures for one decision (ADR-0049 D3, D4).

    A figure that cannot be computed is ``None``, never a stand-in number.
    """

    model_config = ConfigDict(frozen=True)

    #: C, the cash on the book.
    cash: Decimal
    #: R, what P holds back; ``None`` when one of its buys has no price bound.
    reserved_total: Decimal | None
    #: H, the open batches' value; ``None`` when one of them cannot be valued.
    holdings_value: Decimal | None
    #: T = C + H.
    total_assets: Decimal | None
    #: B0 = C - f x T - R, before any new buy.
    budget: Decimal | None
    #: (C - R) / T; ``None`` as well when T is not positive.
    ratio_after_reserve: Decimal | None
    #: Every reason that holds, in :data:`CashFloorReason` order; empty when buys may go on.
    reasons: tuple[CashFloorReason, ...]
    #: Held symbols valued at ``peak_close`` or ``cost`` for want of a close.
    estimated_symbols: tuple[str, ...]
    #: Held symbols with none of the three prices.
    unvalued_symbols: tuple[str, ...]
    #: The parameter version compared under the lock; the evaluation's own on the preview.
    rules_version: int
    reserved: tuple[ReservedBuy, ...]
    allocations: tuple[BuyAllocation, ...]

    @property
    def buys_paused(self) -> bool:
        return bool(self.reasons)

    @property
    def cut_nothing(self) -> bool:
        """Buys were allowed and none was reduced or refused (C49-8 完整性旗標)."""
        return not self.reasons and all(item.outcome == "full" for item in self.allocations)


class CashFloorAllocation(BaseModel):
    """The buys that may be written, and the state they were decided from."""

    model_config = ConfigDict(frozen=True)

    #: In the order they were handed in; a buy left with no share is absent.
    directives: tuple[Directive, ...]
    state: CashFloorState


#: What one judged line turned into, as read back from the log and the book
#: (ADR-0051 Decision 8a). Decided by
#: :func:`app.playbook.recent_settlements.classify` only.
RecentSettlementKind = Literal[
    "buy_missed_no_batch",
    "buy_missed",
    "buy_no_batch_number",
    "buy_batch_not_found",
    "buy_not_opened",
    "buy_multiple_fills",
    "buy_recorded",
    "s2_no_move_record",
    "s2_nothing_moved",
    "s2_moved",
    "stop_sell_executed",
    "profit_sell_executed",
    "profit_sell_missed",
    "unclassified",
]


class RecentSettlementRow(BaseModel):
    """One judged buy, or stop-loss／take-profit sell, of the recent list (ADR-0051)."""

    model_config = ConfigDict(frozen=True)

    directive_id: int
    symbol: str
    batch_no: int | None
    action: Literal["buy", "sell"]
    #: ``str``, not :data:`RuleId`: an unknown id is listed, never dropped.
    rule_id: str
    #: Ordered shares, never the shares the book moved.
    shares: int
    execution_date: str
    status: Literal["executed", "missed"]
    #: ``None`` when missing or unreadable.
    open_price: str | None
    #: Asia/Taipei date; ``None`` when missing or unreadable.
    settled_on: str | None
    kind: RecentSettlementKind
    #: The client renders ``text`` and ``notes`` verbatim and nothing else.
    text: str
    notes: list[str]


class RecentSettlementsBlock(BaseModel):
    """The standing list of recently judged lines on ``/today`` (ADR-0051 Decision 2)."""

    model_config = ConfigDict(frozen=True)

    state: Literal["listed", "empty", "unavailable"]
    rule_set_confirmed: bool
    #: Asia/Taipei dates, inclusive; ``window_end`` is today and filters nothing.
    window_start: str
    window_end: str
    #: The calendar-day floor decided ``window_start``, not the trading days.
    window_degraded: bool
    heading: str
    notes: list[str]
    rows: list[RecentSettlementRow]
    #: Set only when ``undated_rows`` is not empty.
    undated_note: str | None
    undated_rows: list[RecentSettlementRow]


class PlaybookEvaluation(BaseModel):
    """Everything one schedule-day evaluation produced."""

    model_config = ConfigDict(frozen=True)

    data_date: date
    execution_date: date
    mode: Mode
    mode_reason: str
    is_schedule_day: bool
    fast_market: FastMarketState
    rules_version: int
    #: The parameter version this evaluation actually ran with -- the one the
    #: engine was handed, or on the 待確認規則集 path the version in force that
    #: a confirmation would adopt. Carried out so a response that restates any of
    #: its figures (ADR-0031 C-5) reads them from here instead of from a second
    #: store read that could answer with another version.
    params: RuleParams
    #: ``effective_date`` of the :class:`RuleParams` row actually in force, or
    #: ``None`` when no stored row answers (§6 ② branch (b)). Filled by the
    #: service from the store; the engine is handed parameters, not their
    #: provenance, and a default parameter set's ``effective_date`` is a derived
    #: value that may never stand in for this one (裁決: 禁推斷頂替).
    rules_effective_date: date | None = None
    #: 題 12 完整性旗標: every R/S/P input was available **and** every one of the
    #: three series was actually evaluated today. Only then does an empty
    #: ``directives`` list mean 「無任何規則命中」 rather than 「今天有東西沒評估」.
    #: Decided by the engine from an allowlist of conditions (see
    #: :func:`app.playbook.engine.evaluate`), never by scanning warnings text.
    rules_fully_evaluated: bool = False
    #: §6 頁面免責句, rendered by :func:`app.playbook.wording.page_summary`.
    #: Empty on the pure-engine path, which knows neither authorship nor the
    #: in-force effective date -- the same reason ``attribution`` is ``None``.
    page_summary: list[str] = Field(default_factory=list)
    directives: list[Directive]
    effects: list[StateEffect]
    #: 資料缺漏 and 凍結 notices, already written as user-facing sentences.
    warnings: list[str]
    snapshot: list[BatchSnapshot]
    #: The T+1 settlement run that preceded this evaluation, when one ran.
    settlement: SettlementResult | None = None
    #: 風控 R2 常駐歸屬語, filled by the service from the persisted authorship
    #: record. ``None`` only on the pure-engine path, which no response reads:
    #: the engine has no store and may not guess who wrote the rules.
    attribution: str | None = None
    #: The EMERGENCY_EXIT confirmation facts for the day this ran, filled by the
    #: service. ``None`` only on the pure-engine path (same reason as
    #: ``attribution``): the engine has no parameter store to read the freeze
    #: length from. Present on both service paths, including 歸屬語情境 1 --
    #: the exit is never gated (EX-2 出口零摩擦).
    exit_confirm: ExitConfirm | None = None
    #: ADR-0035 補充四 2.2(a) (切面): the three in-flight lists ``/today`` carries
    #: in fields of their own, never mixed into ``directives`` (ADR-0034 補充一
    #: S-3 第 6 點). All come from the one :meth:`PlaybookStore.read_in_flight`.
    #: Owner N-171 (ADR-0039 Decision 1): every unsettled EMERGENCY sell on an open
    #: batch -- covering, stale and unclassified alike -- by symbol, batch_no,
    #: execution_date, id. Raw data: no view renders text from it (補充一 S-1 第 4 點).
    pending_exit_directives: list[Directive] = Field(default_factory=list)
    #: Owner N-168: stamped, unsettled buys the book may still fill (W-B1 類).
    entry_before_exit_directives: list[Directive] = Field(default_factory=list)
    #: Owner N-168: stamped, unsettled buys G1 refuses (G1 擋下類).
    entry_before_exit_blocked_directives: list[Directive] = Field(default_factory=list)
    #: ADR-0035 補充四 2.2(c): the batches W-B2／W-B2L label; N-168 fills it.
    labeled_batches: tuple[LabeledBatch, ...] = ()
    #: ADR-0039 Decision 1 (N-171, additive): the pending-exit block built from
    #: the same in-flight read as ``pending_exit_directives``, which holds every
    #: line of it in all three kinds; ``None`` when it has no row.
    pending_exit_block: PendingExitBlock | None = None
    #: ADR-0051: the recently judged lines. ``None`` only on the pure-engine path
    #: (same reason as ``attribution``); both service paths always fill it.
    recent_settlements: RecentSettlementsBlock | None = None
    #: ADR-0049 C49-10, never serialized: the R1 buys as planned, before the cash
    #: floor. :meth:`PlaybookStore.commit_evaluation` sizes them under its lock;
    #: ``directives`` above holds the engine's preview only.
    buy_candidates: tuple[Directive, ...] = Field(default=(), exclude=True, repr=False)
    #: Same: the cash-floor sentences of the preview, which are the last entries of
    #: the engine's ``warnings``. The service swaps them for the locked result's.
    floor_preview_notes: tuple[str, ...] = Field(default=(), exclude=True, repr=False)
    #: Same: ``rules_fully_evaluated`` before the cash floor was applied.
    complete_before_floor: bool = Field(default=False, exclude=True, repr=False)


class EmergencyExitResult(BaseModel):
    """What EMERGENCY_EXIT did (CEO 裁決六).

    All-or-nothing by construction: the caller cannot name a symbol, so
    between them ``directives`` and ``pending_directives`` cover every batch
    that still holds shares. The freeze that follows is the price of the escape
    hatch -- 逃生門不是後悔藥.

    Repeat-safe (ADR-0033, N-166): a batch that already has an unsettled
    EMERGENCY sell gets no second one, so a repeated submission adds only what
    the earlier one did not cover.
    """

    model_config = ConfigDict(frozen=True)

    executed_at: date
    execution_date: date
    #: Only the lines **this** call wrote (C-7).
    directives: list[Directive]
    #: The earlier, still unsettled EMERGENCY lines that still cover the other
    #: held batches under 判準 Z -- all of them, a batch logged twice before
    #: N-166 included (C-7, 風控 第二次裁示 第 2 項). Lines that no longer cover
    #: are disclosed by S10 in ``message`` instead. Additive: nothing has to
    #: render it.
    pending_directives: list[Directive]
    #: Shares of ``directives`` only -- the figure EMERGENCY_EXIT_RESULT states.
    total_shares: int
    #: The 恢復日 actually in force after this call: the later of the stored one
    #: and this submission's own count (CEO #77), never shortened.
    freeze_until: date
    message: str
    warnings: list[str]
    #: EMERGENCY_EXIT 專用歸屬語 (三輪定稿 題 7), independent of authorship:
    #: ``EXIT_ATTRIBUTION``, or 風控 N-166 S5／S4 when earlier lines are
    #: described too. ``None`` only when the message describes no line at all
    #: (EMPTY) -- the sentence is about a 指令 that, there, does not exist.
    attribution: str | None
    #: The mode line for the day the exit was submitted on, rendered now rather
    #: than stored: the 「第 N/20 交易日」 counter is only true for one day.
    mode_reason: str
    #: ADR-0035 補充四 2.2(c): the batches W-B2／W-B2L label; N-168 fills it.
    labeled_batches: tuple[LabeledBatch, ...] = ()
    #: ADR-0034 C-B4 (補充一 S-3 第 6 點), additive: the unsettled pending buys read
    #: under this exit's write lock, one per K1, by 預定執行日, symbol, batch_no --
    #: W-B1 類 (the book may still fill them). Never mixed into ``directives`` or
    #: ``pending_directives`` (VETO-2).
    entry_before_exit_directives: list[Directive] = Field(default_factory=list)
    #: The same, G1 擋下類 (their batch has left ``planned``; W-B1b).
    entry_before_exit_blocked_directives: list[Directive] = Field(default_factory=list)


class RuleChangeReceipt(BaseModel):
    """The answer to a request to change the rules (鐵律④ / T5).

    There is no branch in which ``accepted_immediately`` is ``True``: the
    request is always recorded as pending with an effective date of the next
    trading day. 風控 R14 keeps the door open (a change is never refused
    outright, only delayed), and CEO 裁決六 attaches the current volatility to
    the sentence when the market is fast.
    """

    model_config = ConfigDict(frozen=True)

    accepted_immediately: bool = False
    status: Literal["pending"] = "pending"
    version: int
    submitted_at: date
    effective_date: date
    message: str
