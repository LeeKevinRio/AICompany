"""排程台 endpoints: today's directive table and the emergency exit.

``GET /api/playbook/today`` returns the three blocks the MVP promises -- 模式,
今日指令表, 部位快照 -- each line carrying its rule id, the measurement that
fired it, and the 依據資料日 / 預定執行日 / 參考價 stamp CEO 裁決七 requires.

``POST /api/playbook/settle`` closes the loop CEO 裁決七 opened: yesterday's
lines are stamped against the 預定執行日 opening price and the book moves. It is
idempotent, and ``GET /today`` runs it first so the table is never computed from
a book that is a day behind.

``GET /api/playbook/rule-set`` and ``POST /api/playbook/confirm-rules`` are the
two halves of the one action that lifts the 歸屬語情境 1 block (風控 R2): the GET
states the thresholds of the parameter version in force and whether the user has
adopted them, and the POST records the adoption together with the opening
capital. The POST body carries a capital figure and nothing else -- the rule set
it confirms is the one already in force, so confirmation can never smuggle a
threshold change past 鐵律④.

``POST /api/playbook/rebalance`` is the quarterly TOTAL_DEPLOY recomputation
(CEO 裁決一), triggered by hand because the user decides which day ends the
quarter. It writes the new locked value and reports an overshoot rather than
trading it away.

``POST /api/playbook/emergency-exit`` is the escape hatch (CEO 裁決六): it takes
no body at all, because it is all-or-nothing by design -- naming a symbol would
turn it into a discretionary trade, which is precisely what the rule set exists
to prevent. It works in every mode, and the 20-trading-day freeze that follows
is part of the same response rather than a surprise the next day.

Neither endpoint places an order anywhere: this product does not connect to a
broker (風控 R10, R15).

``/today``, ``/rule-set`` and ``/confirm-rules`` also carry ``cap1_disclosure``,
the 排程台 × 第 1 條 disclosure (N-155, ADR-0031 accepted by CEO #69). This module
is the one place it is assembled, and the only exception to 修訂 D-2 (2) (CEO
#68/#70): it receives the cap-1 reading (the value and whether it is the
default, ADR-0032 K-9) through ``Depends`` and hands it to
:func:`app.api.playbook_cap1_wording.compose` unchanged. Neither enters any
branch, comparison, arithmetic, log, share count, state or stored record here
(風控 2026-10-28 #68 裁決補充 R4-1), and no other risk cap is read at all;
``tests/test_playbook_boundary.py`` pins both the imports and every use of the
name. The rule-set figures in the disclosure come from the ``RuleParams`` the
same response used. Settings are never imported here (C-6) -- the value only
arrives through the cap-1 dependency in :mod:`app.api.deps`.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.common import now_iso
from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook_cap1_wording import Cap1Reading, PlaybookCap1Disclosure, compose
from app.playbook import wording
from app.playbook.models import (
    BatchSnapshot,
    Directive,
    ExitConfirm,
    FastMarketState,
    LabeledBatch,
    PendingExitBlock,
    PendingExitCoverage,
    PlaybookEvaluation,
    RecentSettlementsBlock,
    RuleParams,
    RuleSetStatus,
    SettlementResult,
)
from app.playbook.service import (
    PlaybookService,
    entry_before_exit_note,
    recent_settlements_of,
    settled_result_text,
)

router = APIRouter(prefix="/api/playbook", tags=["playbook"])

ServiceDep = Annotated[PlaybookService, Depends(get_playbook_service)]
#: The cap-1 setting in force and whether it is the default (ADR-0031 C-4 as
#: amended by ADR-0032 K-9). Only ever passed straight to :func:`compose` (R4-1).
Cap1ReadingDep = Annotated[Cap1Reading, Depends(get_cap1_reading)]


class DirectiveLine(BaseModel):
    """A directive plus its rendered one-line form, so the UI cannot re-word it."""

    model_config = ConfigDict(frozen=True)

    line: str
    directive: Directive
    #: W-B2L for a sell line of a labeled batch (ADR-0034 補充一 S-3 第 4 點), in a
    #: field of its own -- never appended to ``line`` (VETO). Set only by
    #: :func:`_lines` (ADR-0035 補充四 2.2(b)); ``None`` on every other line.
    entry_before_exit_note: str | None = None


class PendingExitRowResponse(BaseModel):
    """One row of ``pending_exit_block`` (ADR-0039 Decision 1, 4; 補充一 S-1).

    The client renders ``text``, then ``notes`` in list order, then
    ``entry_before_exit_note`` -- nothing else, in no other order, and it never
    renders ``pending_exit_directives`` as text (C22, T27).
    """

    model_config = ConfigDict(frozen=True)

    symbol: str
    batch_no: int
    #: The batch's ``remaining_shares`` as read (P-6), never a sum of lines.
    shares: int
    coverage: PendingExitCoverage
    #: 風控 P-2; ``None`` on an unclassified row.
    batch_has_covering: bool | None
    #: ISO dates of the row's own lines, de-duplicated, ascending.
    execution_dates: list[str]
    #: A-5, or ``EMERGENCY_EXIT_STALE_ITEM`` on a stale row.
    text: str
    #: [A-6]／[A-15] on covering and unclassified rows; A-11 or A-12, [A-15] on stale ones.
    notes: list[str]
    #: W-B2L, copied from the ``DirectiveLine`` :func:`_lines` builds for the
    #: row's lines (Decision 9; 釐清二 E-11 第 3 點). ``None`` until N-168.
    entry_before_exit_note: str | None


class PendingExitSectionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: PendingExitCoverage
    label: str | None
    lead: str
    rows: list[PendingExitRowResponse]


class PendingExitBlockResponse(BaseModel):
    """The pending-exit block (A-1 its title), as composed server-side (ADR-0039 Decision 1, 5).

    Render order: ``title``, ``lead_template`` with ``{read_at}`` replaced once
    by ``formatDateTime(as_of)`` of this response (C19), then each section's
    ``label`` (when not ``None``), ``lead`` and rows, then ``closing_notes``.
    """

    model_config = ConfigDict(frozen=True)

    title: str
    lead_template: str
    sections: list[PendingExitSectionResponse]
    closing_notes: list[str]


class SettledLineResponse(BaseModel):
    """One settled line: what it was, what happened to it, at which open."""

    model_config = ConfigDict(frozen=True)

    directive_id: int
    line: str
    status: str
    open_price: str
    directive: Directive
    #: The outcome in words (ADR-0051 Decision 11), shown verbatim after ``line``.
    result_text: str


class UnsettledLineResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    directive_id: int
    line: str
    reason: str
    directive: Directive


class SettlementResponse(BaseModel):
    """``POST /api/playbook/settle`` and the ``settlement`` block of ``/today``."""

    model_config = ConfigDict(frozen=True)

    settled_on: str
    executed: int
    missed: int
    settled: list[SettledLineResponse]
    unsettled: list[UnsettledLineResponse]
    warnings: list[str]
    as_of: str


class RebalanceResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    executed_at: str
    status: str
    total_assets: str | None
    previous_total_deploy: str
    new_total_deploy: str | None
    deployed_value: str | None
    overshoot: str | None
    message: str
    directives: list[DirectiveLine]
    warnings: list[str]
    as_of: str


class RuleTextItem(BaseModel):
    """One rule's restatement, rendered with the thresholds in force.

    The text is :func:`app.playbook.wording.rule_text` output, so the client
    shows the risk-compliance-approved sentence with this version's numbers
    already in it and never composes a summary of its own.
    """

    model_config = ConfigDict(frozen=True)

    rule_id: str
    text: str


class RuleParamItem(BaseModel):
    """One threshold of the parameter version in force.

    ``field`` is the :class:`RuleParams` field name verbatim -- an identifier,
    not a label. Naming each threshold in prose would invent user-facing wording
    nobody approved, and an identifier keeps every row traceable to the field the
    engine actually reads.
    """

    model_config = ConfigDict(frozen=True)

    field: str
    value: str


class RuleSetResponse(BaseModel):
    """``GET /rule-set`` and ``POST /confirm-rules``: the same picture either way.

    Both endpoints answer with the state *after* they ran, so a client never has
    to guess what a confirmation changed.
    """

    model_config = ConfigDict(frozen=True)

    #: 風控 R2 authorship record. ``False`` is the 歸屬語情境 1 block.
    user_authored: bool
    #: The version the authorship record names; ``None`` while unauthored -- a
    #: system default's version number is not the user's rule set version.
    rules_version: int | None
    #: 生效日 of the stored row in force; ``None`` when no row answers.
    rules_effective_date: str | None
    #: 風控 R2 常駐歸屬語, or the 情境 1 blocking sentence, rendered server-side.
    attribution: str
    rules: list[RuleTextItem]
    params: list[RuleParamItem]
    #: ``deploy_ratio`` of the version in force, written the way the approved
    #: 資金用途句 shows it: the percentage **with its ``%`` sign** (``"70%"``),
    #: rendered here so the confirmation screen substitutes one backend string
    #: and never scales a ratio or appends a unit of its own (五輪定稿 ④).
    deploy_ratio_pct: str
    #: 排程台 × 第 1 條 disclosure (N-155), from ``params`` of this same version.
    cap1_disclosure: PlaybookCap1Disclosure
    #: The recorded capital and its provenance (CEO 裁決 D-2).
    cash: str
    total_deploy: str
    total_deploy_set_at: str | None
    total_deploy_source: str | None
    as_of: str


class ConfirmRulesRequest(BaseModel):
    """The one figure a confirmation carries.

    No threshold may be sent: the set being confirmed is the one already in
    force (see the endpoint). ``source`` is not accepted either -- the provenance
    of this write is 「使用者確認」 by construction, and a client-supplied source
    could claim to be anything.
    """

    model_config = ConfigDict(frozen=True)

    #: 資本額 in TWD, the cash pool the rule set starts from. Must be positive:
    #: a zero or negative capital is not a book this rule set can act on.
    capital: Decimal = Field(gt=0)


class CashFloorGapNoticeResponse(BaseModel):
    """The 現金下限缺口 disclosure (風控 RC-2284～RC-2287), approved text verbatim.

    Render order: ``lead``, ``steps``, ``footnotes``, one paragraph per string,
    always expanded. Each step already starts with its number (「1. 」).
    """

    model_config = ConfigDict(frozen=True)

    lead: str
    steps: list[str]
    footnotes: list[str]


class TodayResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_date: str
    execution_date: str
    mode: str
    mode_label: str
    mode_reason: str
    is_schedule_day: bool
    fast_market: FastMarketState
    rules_version: int
    #: 生效日 of the rule version in force; ``None`` when no stored row answers,
    #: which is what makes ``page_summary`` take its 讀取失敗 branch.
    rules_effective_date: str | None
    #: §6 頁面免責句, three sentences in a fixed order (四輪收斂裁決 題 11),
    #: rendered server-side so the page cannot compose or shorten them.
    page_summary: list[str]
    #: The 預定執行日's lines as logged, one per decision (ADR-0035 Decision 4):
    #: an earlier call of the same day may have decided them, and every call
    #: shows the same table. ``no_directive_note`` below reads this list too.
    directives: list[DirectiveLine]
    snapshot: list[BatchSnapshot]
    warnings: list[str]
    #: 題 12 完整性旗標 -- see :attr:`PlaybookEvaluation.rules_fully_evaluated`.
    rules_fully_evaluated: bool
    #: The sentence an empty ledger gets **only** when the flag above is true:
    #: 「今日規則已全數評估，無任何規則命中，未產生指令。」 ``None`` on every
    #: other day, so a client that renders it whenever it is present cannot
    #: claim a completeness the evaluation did not have.
    no_directive_note: str | None
    #: 風控 R2 常駐歸屬語, or the 情境 1 sentence saying no rule set is confirmed.
    attribution: str | None
    #: The T+1 settlement that ran before this evaluation (CEO 裁決七).
    settlement: SettlementResponse | None
    #: The four EMERGENCY_EXIT confirmation sentences with this day's freeze
    #: length and 預計恢復日 already rendered, so the confirmation screen shows
    #: the freeze the user would actually get instead of a mirrored default.
    #: Filled on every service path, including 待確認規則集 (EX-2 出口零摩擦);
    #: ``None`` only on the pure-engine path, which no response reads.
    exit_confirm: ExitConfirm | None
    #: 排程台 × 第 1 條 disclosure (N-155), from the ``RuleParams`` this
    #: evaluation ran with (:attr:`PlaybookEvaluation.params`). Its own field,
    #: never part of ``page_summary`` or ``warnings`` (風控 #68 裁決 2.2).
    cap1_disclosure: PlaybookCap1Disclosure
    #: 現金下限缺口 disclosure (RC-2287 第 5 點), rendered from the same
    #: :attr:`PlaybookEvaluation.params`. Never ``None``: every mode and an empty
    #: ledger carry it. Not part of ``page_summary`` nor of ``exit_confirm``.
    cash_floor_gap_notice: CashFloorGapNoticeResponse
    as_of: str
    #: ADR-0035 補充四 2.2(a) (切面): three in-flight lists, each in its own field
    #: and never mixed into ``directives`` or each other (ADR-0034 補充一 S-3 第 6
    #: 點). ``[]`` until their owners fill them, all from one ``read_in_flight``.
    #: Owner N-171 (ADR-0039 Decision 1).
    pending_exit_directives: list[DirectiveLine] = Field(default_factory=list)
    #: Owner N-168 (W-B1 類).
    entry_before_exit_directives: list[DirectiveLine] = Field(default_factory=list)
    #: Owner N-168 (G1 擋下類).
    entry_before_exit_blocked_directives: list[DirectiveLine] = Field(default_factory=list)
    #: ADR-0039 Decision 1 (N-171, additive): the pending-exit block, or ``None``
    #: when it has no row -- then the page shows nothing for it at all (C14).
    #: ``pending_exit_directives`` above holds the same lines as raw data.
    pending_exit_block: PendingExitBlockResponse | None = None
    #: ADR-0051: the recently judged buys and S/P sells, on every ``/today``. Never
    #: ``None``; a failed read is its own ``state``, not an empty list.
    recent_settlements: RecentSettlementsBlock


class EmergencyExitResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    executed_at: str
    execution_date: str
    total_shares: int
    freeze_until: str
    message: str
    #: The mode line for today, recomputed on every response.
    mode_reason: str
    #: EMERGENCY_EXIT 專用歸屬語; ``None`` when the message describes no line.
    attribution: str | None
    #: Only the lines this call wrote (ADR-0033 C-7).
    directives: list[DirectiveLine]
    #: Earlier, still unsettled EMERGENCY lines that still cover the other held
    #: batches under 判準 Z (CEO #87／#89) -- every one of them, so a batch
    #: logged twice before N-166 shows both, as the message's date list does
    #: (C-7, 風控 第二次裁示 第 2 項). A line that no longer covers is not here;
    #: the message discloses it (S10). Additive; the client need not render it,
    #: and any view that does must list them all.
    pending_directives: list[DirectiveLine]
    warnings: list[str]
    as_of: str
    #: ADR-0034 C-B4 (補充一 S-3 第 6 點), additive: the pending R buys this exit
    #: read under its lock and stamped, one per K1 -- W-B1 類, then G1 擋下類. In
    #: fields of their own, never in ``directives`` or ``pending_directives``
    #: (VETO-2); ``message`` already states them (W-B1, W-B1b).
    entry_before_exit_directives: list[DirectiveLine] = Field(default_factory=list)
    entry_before_exit_blocked_directives: list[DirectiveLine] = Field(default_factory=list)


def _lines(
    directives: Sequence[Directive], *, labeled_batches: Sequence[LabeledBatch]
) -> list[DirectiveLine]:
    """Every :class:`DirectiveLine` of every response is built here and nowhere else.

    ADR-0035 補充四 2.5 / ADR-0034 補充一 S-3 第 4 點: ``line`` is
    :func:`wording.directive_line` verbatim, because the client splits it on
    「｜」 and renders fixed positions -- nothing is ever appended to it (VETO).
    ``labeled_batches`` is required and keyword-only so no call site can forget
    the labels.

    The W-B2L rule (N-168): only a sell line -- S, P or EMERGENCY -- carries
    ``entry_before_exit_note``: W-B2L when its ``(symbol, batch_no)`` is one of
    ``labeled_batches``; with no ``batch_no`` (S2), W-B2LS［＋W-B2LSr］ or W-B2LSf
    when a batch of its symbol is, decided with the line's ``shares``
    (:func:`entry_before_exit_note`). A buy, a 順延／跳過／無動作 line and every
    line of an unlabeled batch get ``None``.
    """
    return [
        DirectiveLine(
            line=wording.directive_line(directive),
            directive=directive,
            entry_before_exit_note=(
                entry_before_exit_note(
                    directive.symbol,
                    directive.batch_no,
                    labeled_batches=labeled_batches,
                    shares=directive.shares,
                )
                if directive.action == "sell"
                else None
            ),
        )
        for directive in directives
    ]


def _pending_exit_block(
    block: PendingExitBlock | None, *, labeled_batches: Sequence[LabeledBatch]
) -> PendingExitBlockResponse | None:
    """The block as sent; each row's W-B2L is its first line's, as :func:`_lines` built it.

    Every line of a row is one batch's, so they all carry the same note
    (ADR-0039 Decision 9); nothing here reads ``labeled_batches`` itself.
    """
    if block is None:
        return None
    return PendingExitBlockResponse(
        title=block.title,
        lead_template=block.lead_template,
        sections=[
            PendingExitSectionResponse(
                kind=section.kind,
                label=section.label,
                lead=section.lead,
                rows=[
                    PendingExitRowResponse(
                        symbol=row.symbol,
                        batch_no=row.batch_no,
                        shares=row.shares,
                        coverage=row.coverage,
                        batch_has_covering=row.batch_has_covering,
                        execution_dates=[day.isoformat() for day in row.execution_dates],
                        text=row.text,
                        notes=list(row.notes),
                        entry_before_exit_note=_lines(
                            row.directives, labeled_batches=labeled_batches
                        )[0].entry_before_exit_note,
                    )
                    for row in section.rows
                ],
            )
            for section in block.sections
        ],
        closing_notes=list(block.closing_notes),
    )


def _settlement_response(result: SettlementResult) -> SettlementResponse:
    return SettlementResponse(
        settled_on=result.settled_on.isoformat(),
        executed=result.executed,
        missed=result.missed,
        settled=[
            SettledLineResponse(
                directive_id=item.directive_id,
                line=wording.directive_line(item.directive),
                status=item.directive.status,
                open_price=str(item.open_price),
                directive=item.directive,
                result_text=settled_result_text(item),
            )
            for item in result.settled
        ],
        unsettled=[
            UnsettledLineResponse(
                directive_id=item.directive_id,
                line=wording.directive_line(item.directive),
                reason=item.reason,
                directive=item.directive,
            )
            for item in result.unsettled
        ],
        warnings=result.warnings,
        as_of=now_iso(),
    )


#: ``RuleParams`` fields that are provenance rather than thresholds. Both have
#: their own response field, where an unreadable or unauthored value is stated as
#: missing; repeating them in the threshold list would put a system default's
#: derived date back on screen as if it were the rule set's own.
_RULE_PARAM_PROVENANCE_FIELDS = frozenset({"version", "effective_date"})


def _rule_param_items(params: RuleParams) -> list[RuleParamItem]:
    """Every threshold of ``params``, in the order the model declares them."""
    return [
        RuleParamItem(field=name, value=str(getattr(params, name)))
        for name in RuleParams.model_fields
        if name not in _RULE_PARAM_PROVENANCE_FIELDS
    ]


def _deploy_ratio_pct(params: RuleParams) -> str:
    """``deploy_ratio`` written with its ``%`` sign (``"70%"``), as 五輪定稿 ④ shows it."""
    return wording.ratio_pct(params.deploy_ratio) + "%"


def _rule_set_response(
    status: RuleSetStatus, *, cap1_disclosure: PlaybookCap1Disclosure
) -> RuleSetResponse:
    authorship = status.authorship
    portfolio = status.portfolio
    return RuleSetResponse(
        user_authored=authorship.user_authored,
        rules_version=authorship.version if authorship.user_authored else None,
        rules_effective_date=(
            None if status.rules_effective_date is None else status.rules_effective_date.isoformat()
        ),
        attribution=wording.attribution_note(authorship),
        rules=[
            RuleTextItem(rule_id=rule_id, text=wording.rule_text(rule_id, status.params))
            for rule_id in wording.RULE_TEXT
        ],
        params=_rule_param_items(status.params),
        deploy_ratio_pct=_deploy_ratio_pct(status.params),
        cap1_disclosure=cap1_disclosure,
        cash=str(portfolio.cash),
        total_deploy=str(portfolio.total_deploy),
        total_deploy_set_at=(
            None
            if portfolio.total_deploy_set_at is None
            else portfolio.total_deploy_set_at.isoformat()
        ),
        total_deploy_source=portfolio.total_deploy_source,
        as_of=now_iso(),
    )


def _cash_floor_gap_notice(params: RuleParams) -> CashFloorGapNoticeResponse:
    notice = wording.cash_floor_gap_notice(params)
    return CashFloorGapNoticeResponse(
        lead=notice.lead, steps=list(notice.steps), footnotes=list(notice.footnotes)
    )


def _to_response(
    evaluation: PlaybookEvaluation, *, cap1_disclosure: PlaybookCap1Disclosure
) -> TodayResponse:
    return TodayResponse(
        data_date=evaluation.data_date.isoformat(),
        execution_date=evaluation.execution_date.isoformat(),
        mode=evaluation.mode,
        mode_label=wording.MODE_LABELS[evaluation.mode],
        mode_reason=evaluation.mode_reason,
        is_schedule_day=evaluation.is_schedule_day,
        fast_market=evaluation.fast_market,
        rules_version=evaluation.rules_version,
        rules_effective_date=(
            None
            if evaluation.rules_effective_date is None
            else evaluation.rules_effective_date.isoformat()
        ),
        page_summary=evaluation.page_summary,
        directives=_lines(evaluation.directives, labeled_batches=evaluation.labeled_batches),
        snapshot=evaluation.snapshot,
        warnings=evaluation.warnings,
        rules_fully_evaluated=evaluation.rules_fully_evaluated,
        no_directive_note=(
            wording.NO_RULE_HIT_NOTE
            if evaluation.rules_fully_evaluated and not evaluation.directives
            else None
        ),
        attribution=evaluation.attribution,
        settlement=(
            None if evaluation.settlement is None else _settlement_response(evaluation.settlement)
        ),
        exit_confirm=evaluation.exit_confirm,
        cap1_disclosure=cap1_disclosure,
        cash_floor_gap_notice=_cash_floor_gap_notice(evaluation.params),
        as_of=now_iso(),
        pending_exit_directives=_lines(
            evaluation.pending_exit_directives, labeled_batches=evaluation.labeled_batches
        ),
        entry_before_exit_directives=_lines(
            evaluation.entry_before_exit_directives, labeled_batches=evaluation.labeled_batches
        ),
        entry_before_exit_blocked_directives=_lines(
            evaluation.entry_before_exit_blocked_directives,
            labeled_batches=evaluation.labeled_batches,
        ),
        pending_exit_block=_pending_exit_block(
            evaluation.pending_exit_block, labeled_batches=evaluation.labeled_batches
        ),
        recent_settlements=recent_settlements_of(evaluation),
    )


@router.get("/today", response_model=TodayResponse)
def today(service: ServiceDep, cap1_reading: Cap1ReadingDep) -> TodayResponse:
    """Evaluate the latest closing data and return today's directive table.

    Settles yesterday's due lines first (idempotently), so the book the table is
    computed from is the book after T+1 execution rather than the one before it.

    Also carries ``exit_confirm``: the EMERGENCY_EXIT confirmation sentences a
    client needs *before* it can submit the exit. They are here rather than on
    ``POST /emergency-exit`` because that endpoint renders them by executing the
    exit, which is one step too late for a confirmation screen, and because a
    client that mirrors the freeze length states a number that a dated rule
    change has already moved.

    ``cap1_disclosure`` is filled from the parameters the evaluation itself ran
    with, not from a second read of the rule set (ADR-0031 C-5).
    """
    evaluation = service.evaluate_today()
    params = evaluation.params
    return _to_response(
        evaluation,
        cap1_disclosure=compose(
            rules_version=params.version,
            deploy_ratio=params.deploy_ratio,
            n_targets=params.n_targets,
            batches_per_target=params.batches_per_target,
            deploy_ratio_pct=_deploy_ratio_pct(params),
            cap1_reading=cap1_reading,
        ),
    )


@router.post("/settle", response_model=SettlementResponse)
def settle(service: ServiceDep) -> SettlementResponse:
    """Settle every due T+1 line against its 預定執行日 opening price.

    Takes no body: the lines to settle are the ones already in the log, and the
    price is the market's, not the caller's. Safe to call repeatedly -- a line
    that was already settled is not settled again.

    Gated on authorship (N171-C17′, ADR-0039 補充一 S-3): with no user rule set
    it settles, loads and writes nothing and answers 200 with
    ``SETTLEMENT_UNAUTHORED_NOTE`` alone. Always through
    :meth:`PlaybookService.settle_on_request`; nothing under ``app/api/`` calls
    ``settle_pending`` directly.
    """
    return _settlement_response(service.settle_on_request())


@router.get("/rule-set", response_model=RuleSetResponse)
def rule_set(service: ServiceDep, cap1_reading: Cap1ReadingDep) -> RuleSetResponse:
    """The rule set in force, its thresholds and whether the user adopted it.

    Read-only: reading the rules is not adopting them (風控 R2). This is what a
    confirmation screen renders *before* it asks, so the thresholds on screen are
    the ones ``GET /today`` would evaluate rather than a client-side copy.
    """
    status = service.rule_set_status()
    params = status.params
    return _rule_set_response(
        status,
        cap1_disclosure=compose(
            rules_version=params.version,
            deploy_ratio=params.deploy_ratio,
            n_targets=params.n_targets,
            batches_per_target=params.batches_per_target,
            deploy_ratio_pct=_deploy_ratio_pct(params),
            cap1_reading=cap1_reading,
        ),
    )


@router.post("/confirm-rules", response_model=RuleSetResponse)
def confirm_rules(
    payload: ConfirmRulesRequest, service: ServiceDep, cap1_reading: Cap1ReadingDep
) -> RuleSetResponse:
    """Adopt the rule set in force as the user's own and record the capital.

    The one action that lifts the 歸屬語情境 1 block: until it runs, ``GET
    /today`` produces no rule-driven directive and says so on the response.

    Idempotent, in the two senses that matter. Confirming twice does not add a
    rule version -- the authorship record is written once -- so re-submitting
    cannot walk the rule set forward one version per click. The capital is
    written on every call, because this is also the capital entry point, and each
    write carries its timestamp and ``user_confirmation`` source (CEO 裁決 D-2)
    rather than replacing the previous figure silently.

    Confirms thresholds, never changes them: the body carries a capital figure
    only, so 鐵律④ (a rule change takes effect on the next trading day) cannot be
    routed around by re-confirming with different numbers.

    The confirmation runs before the disclosure is composed and never sees the
    cap-1 value, so that value can neither refuse a confirmation nor alter what
    it writes (R4-5).
    """
    status = service.confirm_rules(capital=payload.capital)
    params = status.params
    return _rule_set_response(
        status,
        cap1_disclosure=compose(
            rules_version=params.version,
            deploy_ratio=params.deploy_ratio,
            n_targets=params.n_targets,
            batches_per_target=params.batches_per_target,
            deploy_ratio_pct=_deploy_ratio_pct(params),
            cap1_reading=cap1_reading,
        ),
    )


@router.post("/rebalance", response_model=RebalanceResponse)
def rebalance(service: ServiceDep) -> RebalanceResponse:
    """季末 REBALANCE: recompute TOTAL_DEPLOY from the assets of the day.

    Manual on purpose (CEO 裁決一): the user decides which day closes the
    quarter. An overshoot is reported and logged, never silently absorbed, and
    no order is issued by this endpoint.
    """
    result = service.rebalance()
    return RebalanceResponse(
        executed_at=result.executed_at.isoformat(),
        status=result.status,
        total_assets=None if result.total_assets is None else str(result.total_assets),
        previous_total_deploy=str(result.previous_total_deploy),
        new_total_deploy=(
            None if result.new_total_deploy is None else str(result.new_total_deploy)
        ),
        deployed_value=None if result.deployed_value is None else str(result.deployed_value),
        overshoot=None if result.overshoot is None else str(result.overshoot),
        message=result.message,
        directives=_lines(result.directives, labeled_batches=()),
        warnings=result.warnings,
        as_of=now_iso(),
    )


@router.post("/emergency-exit", response_model=EmergencyExitResponse)
def emergency_exit(service: ServiceDep) -> EmergencyExitResponse:
    """Liquidate every batch and freeze the schedule for 20 trading days.

    Always 200, with no body and no required header, however often it is
    called (ADR-0033 C-6, 風控 EX-2/EX-3): a repeat writes lines only for held
    batches nothing covers yet, and its message says which branch it took.
    """
    result = service.emergency_exit()
    return EmergencyExitResponse(
        executed_at=result.executed_at.isoformat(),
        execution_date=result.execution_date.isoformat(),
        total_shares=result.total_shares,
        freeze_until=result.freeze_until.isoformat(),
        message=result.message,
        mode_reason=result.mode_reason,
        attribution=result.attribution,
        directives=_lines(result.directives, labeled_batches=result.labeled_batches),
        pending_directives=_lines(
            result.pending_directives, labeled_batches=result.labeled_batches
        ),
        warnings=result.warnings,
        as_of=now_iso(),
        entry_before_exit_directives=_lines(
            result.entry_before_exit_directives, labeled_batches=result.labeled_batches
        ),
        entry_before_exit_blocked_directives=_lines(
            result.entry_before_exit_blocked_directives, labeled_batches=result.labeled_batches
        ),
    )
