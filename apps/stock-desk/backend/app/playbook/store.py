"""SQLite persistence for everything the playbook has to remember between days.

Nine tables in the same database file as the price cache and the position book
(``STOCK_DESK_DB_PATH``), following ``app/positions/store.py``: connections are
opened per operation and closed via ``contextlib.closing``, and every money
column is TEXT so ``Decimal`` round-trips exactly.

* ``playbook_batches`` -- one row per 標的 × 批次: entry date, per-share cost,
  shares, 波段最高收盤, the P1/P2/P3 execution marks and the deferral counter.
* ``playbook_schedule`` -- 批次／預定日／順延次數／狀態 of each queued line.
* ``playbook_rule_params`` -- versioned, dated parameter sets. 鐵律④ lives here:
  :meth:`PlaybookStore.submit_rule_change` can only write a version whose
  effective date is a later day, and :meth:`PlaybookStore.active_params` only
  ever returns one that is already effective.
* ``playbook_blacklist`` -- S2 黑名單 with its 60-trading-day expiry.
* ``playbook_symbols`` -- S1 排程暫停 and 高波動清單 membership.
* ``playbook_state`` -- the single-row portfolio flags: cash, the locked
  TOTAL_DEPLOY, S3 freeze, EMERGENCY_EXIT freeze, the M1 defense flag and the
  rule-set confirmation flag the 歸屬語 reads (風控 R2).
* ``playbook_directives`` -- every line ever produced, with its rules version,
  input provenance and T+1 outcome (風控 required R16).
* ``playbook_evaluation_marks`` -- ADR-0040 (甲): which S/P and M1 evaluations
  ran on usable data, per 預定執行日 and 依據資料日; written only by
  :meth:`PlaybookStore.commit_evaluation`.
* ``playbook_fill_moves`` -- ADR-0041 (N-177a): which batch an S2 judged
  executed moved and by how many shares, one row per batch, or one zero-move
  row when it moved none. Append only; nothing back-fills older S2 lines.

The split between "decided" and "filled" is deliberate. Rule *state* (pause,
blacklist, freeze, deferral, skip) is applied the moment the rule fires, because
those are decisions about the schedule. Anything that depends on an order
actually filling -- shares, cost, cash, the P1/P2/P3 marks -- is applied only by
:meth:`PlaybookStore.settle`, so a MISSED line (CEO 裁決七) leaves the book
untouched and is re-evaluated the next day.

Settlement is replay-safe. ``playbook_directives`` carries a ``settled`` flag and
:meth:`PlaybookStore.claim_directive` flips it with a conditional ``UPDATE``
before anything reaches the book, so re-running a settlement (the ``/today``
endpoint does it on every call) cannot deduct the same shares or the same cash
twice.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from app.data.cache import BUSY_TIMEOUT_MS, resolve_db_path
from app.data.calendar import TradingCalendar
from app.data.sqlite_util import add_missing_columns, enable_wal
from app.playbook.models import (
    JUDGED_STATUSES,
    BatchState,
    BatchStatus,
    CashFloorAllocation,
    CashFloorInputs,
    CashFloorState,
    Directive,
    FastMarketState,
    PendingBuy,
    PlaybookEvaluation,
    PortfolioState,
    ReserveClass,
    RuleParams,
    RuleSetAuthorship,
    StateEffect,
    SymbolState,
)

#: N177-C8 / ADR-0041: the S2 fill audit table and the two writers allowed in
#: its ``source`` column. Defined ahead of ``_SCHEMA`` because its DDL is built
#: from them; the rest of the S2 constants sit next to
#: :data:`BATCH_LEFT_PLANNED_SQL`. ``repair`` is the offline tool's only (第 6.9 節).
FILL_MOVES_TABLE = "playbook_fill_moves"
FILL_MOVE_SOURCE_SETTLE = "settle"
FILL_MOVE_SOURCE_REPAIR = "repair"

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS playbook_batches (
        symbol TEXT NOT NULL,
        batch_no INTEGER NOT NULL,
        status TEXT NOT NULL,
        entry_date TEXT,
        cost TEXT,
        shares INTEGER NOT NULL DEFAULT 0,
        remaining_shares INTEGER NOT NULL DEFAULT 0,
        peak_close TEXT,
        p1_done INTEGER NOT NULL DEFAULT 0,
        p2_done INTEGER NOT NULL DEFAULT 0,
        p3_last_date TEXT,
        trailing_active INTEGER NOT NULL DEFAULT 0,
        defer_count INTEGER NOT NULL DEFAULT 0,
        missed_count INTEGER NOT NULL DEFAULT 0,
        scheduled_date TEXT,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (symbol, batch_no)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_schedule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        scheduled_date TEXT NOT NULL,
        defer_count INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL,
        rule_id TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_rule_params (
        version INTEGER PRIMARY KEY,
        payload TEXT NOT NULL,
        submitted_at TEXT NOT NULL,
        effective_date TEXT NOT NULL,
        status TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_blacklist (
        symbol TEXT PRIMARY KEY,
        triggered_on TEXT NOT NULL,
        until TEXT NOT NULL,
        rule_id TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_symbols (
        symbol TEXT PRIMARY KEY,
        paused INTEGER NOT NULL DEFAULT 0,
        paused_since TEXT,
        high_volatility INTEGER NOT NULL DEFAULT 0
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_state (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playbook_directives (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        rules_version INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        action TEXT NOT NULL,
        shares INTEGER NOT NULL,
        rule_id TEXT NOT NULL,
        rule_summary TEXT NOT NULL,
        data_date TEXT NOT NULL,
        execution_date TEXT NOT NULL,
        reference_price TEXT,
        limit_low TEXT,
        limit_high TEXT,
        limit_note TEXT NOT NULL DEFAULT '',
        data_status TEXT NOT NULL,
        source TEXT NOT NULL,
        data_reason TEXT,
        status TEXT NOT NULL,
        settled INTEGER NOT NULL DEFAULT 0,
        settled_at TEXT,
        settled_open_price TEXT
    )
    """,
    # ADR-0040 Decision 9 第 1 點: 「稍早已用可用資料評估」 marks of (甲). No UNIQUE and
    # no primary key (N172-C9): "not there yet" is decided by the INSERT itself,
    # under :meth:`PlaybookStore.commit_evaluation`'s write lock. Never deleted.
    """
    CREATE TABLE IF NOT EXISTS playbook_evaluation_marks (
        kind TEXT NOT NULL,
        subject TEXT NOT NULL,
        execution_date TEXT NOT NULL,
        data_date TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS {FILL_MOVES_TABLE} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        directive_id INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        batch_no INTEGER,
        shares_moved INTEGER NOT NULL,
        price TEXT NOT NULL,
        source TEXT NOT NULL
            CHECK (source IN ('{FILL_MOVE_SOURCE_SETTLE}', '{FILL_MOVE_SOURCE_REPAIR}')),
        created_at TEXT NOT NULL,
        CHECK ((batch_no IS NULL AND shares_moved = 0)
            OR (batch_no IS NOT NULL AND shares_moved > 0))
    )
    """,
)

#: Columns added after the first release. Every playbook table is created by
#: ``CREATE TABLE IF NOT EXISTS``, so an existing database file keeps its old
#: shape until these run. :func:`add_missing_columns` adds whichever a table
#: lacks, under the write lock, so the backend and the scheduler process can
#: open the same legacy file at once (N-154).
_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    ("playbook_batches", "missed_count", "INTEGER NOT NULL DEFAULT 0"),
    ("playbook_directives", "limit_note", "TEXT NOT NULL DEFAULT ''"),
    ("playbook_directives", "settled", "INTEGER NOT NULL DEFAULT 0"),
    ("playbook_directives", "settled_at", "TEXT"),
    ("playbook_directives", "settled_open_price", "TEXT"),
    # 風控 2026-09-15 R3: the data layer's reason (spliced sources, served from
    # cache) travels with the line it was decided on; older rows read back NULL.
    ("playbook_directives", "data_reason", "TEXT"),
    # ADR-0034 L4 (補充一 S-3 第 2 點): the EMERGENCY_EXIT ``as_of`` stamped on a buy
    # that was pending when the exit ran, and the copy :meth:`PlaybookStore.settle`
    # puts on the batch it fills (C-B6). Nullable, never back-filled (C-B7): an
    # older database holds no freeze history to stamp from.
    ("playbook_directives", "exit_stamped_on", "TEXT"),
    ("playbook_batches", "entry_before_exit_on", "TEXT"),
)

_BATCH_COLUMNS = (
    "symbol",
    "batch_no",
    "status",
    "entry_date",
    "cost",
    "shares",
    "remaining_shares",
    "peak_close",
    "p1_done",
    "p2_done",
    "p3_last_date",
    "trailing_active",
    "defer_count",
    "missed_count",
    "scheduled_date",
    # ADR-0034 C-B7: through BatchState, _row_to_batch and save_batch as well, or
    # the wholesale INSERT OR REPLACE would wash the label back to NULL.
    "entry_before_exit_on",
)

_BATCH_SELECT = ", ".join(_BATCH_COLUMNS)

#: ``playbook_state`` keys. Kept as constants so a typo cannot invent a flag
#: that silently reads back as "off".
STATE_CASH = "cash"
STATE_TOTAL_DEPLOY = "total_deploy"
STATE_FREEZE_UNTIL = "freeze_until"
STATE_FREEZE_REASON = "freeze_reason"
STATE_EMERGENCY_UNTIL = "emergency_until"
STATE_DEFENSE_ACTIVE = "defense_active"
STATE_DEFENSE_SINCE = "defense_since"
#: D-2: when the locked TOTAL_DEPLOY was written and what wrote it.
STATE_TOTAL_DEPLOY_SET_AT = "total_deploy_set_at"
STATE_TOTAL_DEPLOY_SOURCE = "total_deploy_source"
#: 風控 R2/R3 歸屬語: the explicit record that the user adopted a rule set as
#: their own. Only :meth:`PlaybookStore.confirm_rule_set` writes it, and nothing
#: in the engine may. Authorship is never inferred from a date.
STATE_RULE_SET_CONFIRMED_AT = "rule_set_confirmed_at"
STATE_RULE_SET_VERSION = "rule_set_confirmed_version"
#: FM-1: the fast-market verdict, persisted so a day with unusable index data
#: can carry it forward instead of re-deciding from nothing.
STATE_FAST_MARKET_ACTIVE = "fast_market_active"
STATE_FAST_MARKET_VOL = "fast_market_vol"
STATE_FAST_MARKET_MOVES = "fast_market_moves"
STATE_FAST_MARKET_REASON = "fast_market_reason"
STATE_FAST_MARKET_MEASURED_ON = "fast_market_measured_on"

#: The two actions that actually place an order, and so are the only ones with a
#: T+1 outcome to settle. 順延／跳過／無動作 lines are decisions, not orders.
ORDER_ACTIONS: tuple[str, ...] = ("buy", "sell")
_ORDER_ACTION_PLACEHOLDERS = ", ".join("?" for _ in ORDER_ACTIONS)

#: Effects that only make sense once an order filled; :meth:`settle` applies
#: them, never :meth:`apply_effects`.
FILL_DEPENDENT_EFFECTS = frozenset(
    {"batch_entered", "batch_reduced", "batch_closed", "p1_done", "p2_done", "p3_marked"}
)

#: ADR-0035 K2: the R series decides once per ``(symbol, 預定執行日)``.
R_SERIES_RULE_IDS: tuple[str, ...] = ("R1", "R2", "R3", "M1")
_R_SERIES_PLACEHOLDERS = ", ".join("?" for _ in R_SERIES_RULE_IDS)

#: The S/P series sell lines (ADR-0035 補充五 X-1 第 1 點): what N190-I's earlier
#: and later sell lines (風控 2026-11-05 B-3) and ADR-0040's 「S/P sell 列」
#: (Decision 9 第 5 點) are. EMERGENCY is not one; S3 writes no line. The one
#: definition -- nothing else may spell these ids out again.
SETTLED_SINCE_RULE_IDS: tuple[str, ...] = ("S1", "S2", "P1", "P2", "P3")

#: ADR-0035 Decision 2 / N172-C4: lines outside K1 and K2. They are the
#: covering set of ADR-0033 C-4 and the quarterly recomputation, which have
#: idempotency rules of their own; the evaluation never produces either.
UNKEYED_RULE_IDS: tuple[str, ...] = ("EMERGENCY", "REBALANCE")
_UNKEYED_PLACEHOLDERS = ", ".join("?" for _ in UNKEYED_RULE_IDS)

#: 「批次已非 planned」 (ADR-0035 補充一 S-1; ADR-0034 補充一 S-1 第 3 點; 補充四
#: S-5 第 4 點): a batch row with the line's ``(symbol, batch_no)`` exists and
#: has left ``planned``. A SQL condition over the ``playbook_directives`` row in
#: scope, and the one definition of it: G1's refusal in
#: :meth:`PlaybookStore.claim_directive`, the reason pick in
#: :meth:`PlaybookStore.batch_blocking_claim` and the in-flight G1 擋下類 in
#: :func:`_read_entry_before_exit` all splice this constant, so they cannot
#: drift apart; N-168 splices it too. A missing batch row or a NULL ``batch_no``
#: matches no row (``=`` is never true for NULL), so neither is G1's.
BATCH_LEFT_PLANNED_SQL = (
    "EXISTS (SELECT 1 FROM playbook_batches AS b "
    "WHERE b.symbol = playbook_directives.symbol "
    "AND b.batch_no = playbook_directives.batch_no AND b.status <> 'planned')"
)


class S2FillEntry(NamedTuple):
    """The column values of a log row that :meth:`PlaybookStore.settle` books as an S2 fill."""

    status: str
    action: str
    rule_id: str


#: N177-C4 / ADR-0035 補充五修正一 M1-2: the one definition of "an S2 judged
#: executed", which moves the book across batches in PlaybookStore.settle.
#: ``batch_no IS NULL`` is part of the entry. Both is_s2_fill and
#: s2_fill_entry_sql derive from it; no other literal may restate it.
S2_FILL_ENTRY = S2FillEntry(status="executed", action="sell", rule_id="S2")


def s2_fill_entry_sql(alias: str) -> str:
    """:data:`S2_FILL_ENTRY` as a SQL condition over the ``playbook_directives`` alias."""
    if not alias.isidentifier():
        raise ValueError(f"s2_fill_entry_sql needs an SQL identifier alias, got {alias!r}")
    return (
        f"{alias}.status = '{S2_FILL_ENTRY.status}' AND "
        f"{alias}.action = '{S2_FILL_ENTRY.action}' AND "
        f"{alias}.rule_id = '{S2_FILL_ENTRY.rule_id}' AND {alias}.batch_no IS NULL"
    )


def is_s2_fill(directive: Directive) -> bool:
    """Whether :meth:`PlaybookStore.settle` books ``directive`` as an S2 fill (N177-C4)."""
    return (
        directive.status == S2_FILL_ENTRY.status
        and directive.action == S2_FILL_ENTRY.action
        and directive.rule_id == S2_FILL_ENTRY.rule_id
        and directive.batch_no is None
    )


#: N177-C5: same predicate as engine._symbol_average_cost (engine.py:213), alias b.
S2_ELIGIBLE_BATCH_SQL = "b.status = 'open' AND b.remaining_shares > 0 AND b.cost IS NOT NULL"

#: ADR-0034 Decision 1 (C-B1): a 待成交 R 買單. No ``execution_date`` bound (a
#: past-due one still counts), no ``rule_id LIKE 'R%'`` (that would take in
#: ``REBALANCE``), never through :meth:`PlaybookStore.pending_directives` (VETO-2).
_PENDING_ENTRY_WHERE = "action = 'buy' AND settled = 0 AND status = 'pending'"

#: N172-C5: effects that belong to the R-series line they came with. They are
#: applied with that line, in the same transaction, and never without it: a
#: repeated evaluation whose line is not written may not count a deferral (V2)
#: or skip a batch a second time.
LINE_BOUND_EFFECTS = frozenset({"defer_increment", "batch_skipped"})


class PendingDirective(NamedTuple):
    """One logged line still awaiting its T+1 outcome, with its log row id.

    The id is what :meth:`PlaybookStore.claim_directive` locks on, so a caller
    can never settle "the same line" by value and hit a different row.
    """

    directive_id: int
    directive: Directive


#: ADR-0033 C-4: the candidates that may cover a batch are the lines with these
#: values and ``settled = 0`` for its ``(symbol, batch_no)``. Whether each one
#: still covers is decided by the service under 判準 Z (CEO #87／#89,
#: :func:`app.playbook.service.exit_line_still_covers`) from bars loaded before
#: the lock; this store only reads the rows.
EMERGENCY_RULE_ID = "EMERGENCY"
EMERGENCY_ACTION = "sell"


class JudgedDirectiveRow(NamedTuple):
    """One judged log row with the book facts next to it, raw (ADR-0051 Decision 3).

    The values are what SQLite holds, unparsed: which bad value costs one row its
    price or date and which costs the whole block is decided by
    :mod:`app.playbook.recent_settlements`, so nothing is dropped or repaired here.
    """

    directive_id: Any
    symbol: Any
    batch_no: Any
    action: Any
    rule_id: Any
    shares: Any
    execution_date: Any
    status: Any
    settled_at: Any
    settled_open_price: Any
    #: ``None`` means no such batch: the column itself is ``NOT NULL``.
    batch_status: Any
    #: Buys of the same ``(symbol, batch_no)`` judged executed, over the whole log.
    executed_buys: Any
    #: Rows of this line in :data:`FILL_MOVES_TABLE`; 0 is "no record".
    move_count: Any
    #: Their share total; ``None`` when there is no row, never a made-up 0.
    shares_moved: Any


#: ADR-0051 Decision 3, 4 (B1, B5, B7). One statement: the counts and the sum are
#: scalar subqueries, never a JOIN, which would repeat an S2 once per batch. Judged
#: lines only -- a 順延／跳過／``REBALANCE`` row is ``settled`` yet ``pending`` -- and
#: every buy, or every sell that is not EMERGENCY's, unknown rule ids included. The
#: window is not applied here: ``settled_at`` may be unreadable (Decision 7).
_JUDGED_SELECT = (
    "SELECT line.id, line.symbol, line.batch_no, line.action, line.rule_id, line.shares, "
    "line.execution_date, line.status, line.settled_at, line.settled_open_price, "
    "(SELECT b.status FROM playbook_batches AS b "
    "WHERE b.symbol = line.symbol AND b.batch_no = line.batch_no), "
    "(SELECT COUNT(*) FROM playbook_directives AS twin WHERE twin.symbol = line.symbol "
    "AND twin.batch_no = line.batch_no AND twin.action = ? AND twin.status = ?), "
    f"(SELECT COUNT(*) FROM {FILL_MOVES_TABLE} AS move WHERE move.directive_id = line.id), "
    f"(SELECT SUM(move.shares_moved) FROM {FILL_MOVES_TABLE} AS move "
    "WHERE move.directive_id = line.id) "
    "FROM playbook_directives AS line WHERE line.settled = 1 AND line.status IN (?, ?) "
    "AND (line.action = ? OR (line.action = ? AND line.rule_id <> ?)) ORDER BY line.id DESC"
)


class EmergencyExitState(NamedTuple):
    """What an EMERGENCY_EXIT may decide on, read under its write lock (C-2).

    The three values are read inside the ``BEGIN IMMEDIATE`` that also writes,
    so no other exit can change them between the read and the write.
    """

    #: Batches with ``status = 'open'`` and ``remaining_shares > 0``.
    open_batches: list[BatchState]
    #: Every unsettled EMERGENCY sell (the C-4 candidates), oldest first,
    #: duplicates included: a database written before N-166 may hold more than
    #: one per batch. Which of them still cover is the service's call (判準 Z).
    covering: list[PendingDirective]
    #: ``emergency_until`` as stored, ``None`` when no exit ever froze the book.
    emergency_until: date | None


class PendingExitRead(NamedTuple):
    """N-171's part of :class:`InFlightRead` (ADR-0039 Decision 2).

    The EMERGENCY_EXIT state itself -- the open batches and every unsettled
    EMERGENCY sell -- read by :meth:`PlaybookStore._read_exit_state`, the very
    query the exit decides from under its lock, so ``/today`` has no candidate
    SQL of its own (N171-C2″). Which lines still cover is the service's call.
    """

    state: EmergencyExitState


class EntryBeforeExitRead(NamedTuple):
    """N-168's part of :class:`InFlightRead` (ADR-0034 補充一 S-3).

    ``blocked`` is N-182's (補充四 S-5 第 4 點): the G1 擋下類 source N-168
    builds on. N-168 adds its own fields next to it.
    """

    #: Every unsettled pending buy G1 refuses -- its batch has left ``planned``
    #: (:data:`BATCH_LEFT_PLANNED_SQL`) -- due or not, oldest first, duplicates
    #: kept (風控 2026-11-01 P2(d), W-B6b).
    blocked: tuple[PendingDirective, ...] = ()
    #: N-168 (ADR-0034 C-B9, 補充一 S-3 第 6 點): every unsettled pending buy an
    #: EMERGENCY_EXIT stamped (``exit_stamped_on IS NOT NULL``), due or not, oldest
    #: first, duplicates kept. Not classified here: a stamped row is G1 擋下類
    #: exactly when it is also in ``blocked`` (補充一 S-1 第 5 點, 釐清一 E-1 第 3 點),
    #: so both come from this one snapshot and one condition.
    stamped: tuple[PendingDirective, ...] = ()


class InFlightRead(NamedTuple):
    """What :meth:`PlaybookStore.read_in_flight` read, in one read transaction.

    ADR-0035 補充四 2.3 (切面): the two parts are fixed; what each holds is its
    owner's (S-3).
    """

    #: Owner N-171.
    exits: PendingExitRead
    #: Owner N-168.
    entries: EntryBeforeExitRead


def _read_pending_exits(conn: sqlite3.Connection) -> PendingExitRead:
    """N-171's in-flight read on ``conn``: SELECTs only, through ``_read_exit_state``."""
    return PendingExitRead(state=PlaybookStore._read_exit_state(conn))


def _read_entry_before_exit(conn: sqlite3.Connection) -> EntryBeforeExitRead:
    """N-168's in-flight read on ``conn``, inside :meth:`PlaybookStore.read_in_flight`.

    N-182: the G1 擋下類, by G1's own condition. N-168 adds the stamped buys
    (ADR-0034 C-B9), read in the same transaction so the two agree on a row.
    """
    rows = conn.execute(
        f"SELECT {_PENDING_SELECT} FROM playbook_directives "
        "WHERE action = 'buy' AND settled = 0 AND status = 'pending' "
        f"AND {BATCH_LEFT_PLANNED_SQL} ORDER BY id ASC"
    ).fetchall()
    stamped = conn.execute(
        f"SELECT {_PENDING_SELECT} FROM playbook_directives "
        f"WHERE {_PENDING_ENTRY_WHERE} AND exit_stamped_on IS NOT NULL ORDER BY id ASC"
    ).fetchall()
    return EntryBeforeExitRead(
        blocked=tuple(_row_to_pending(row) for row in rows),
        stamped=tuple(_row_to_pending(row) for row in stamped),
    )


class ExitEntryRead(NamedTuple):
    """The 待成交買單 one EMERGENCY_EXIT read under its write lock (ADR-0034 Decision 2).

    The fourth read of C-2, kept out of :class:`EmergencyExitState` (補充四釐清二
    E-11 第 1 點): it decides no branch and joins no covering set (C-B2), and
    ``/today``'s exit read must not carry buys. Both are oldest first,
    duplicates kept; the split is G1's condition (補充一 S-1 第 2 點).
    """

    #: W-B1 類: the book may still fill them -- a planned batch, no batch row or a
    #: NULL ``batch_no``.
    entries: tuple[PendingDirective, ...] = ()
    #: G1 擋下類: the batch row exists and has left ``planned``
    #: (:data:`BATCH_LEFT_PLANNED_SQL`); the book will not fill them (W-B1b).
    blocked: tuple[PendingDirective, ...] = ()


def _read_and_stamp_exit_entries(conn: sqlite3.Connection, *, stamped_on: date) -> ExitEntryRead:
    """Read the 待成交買單 and stamp them, on the exit's own ``conn`` (ADR-0034 C-B1, C-B3).

    Called inside :meth:`PlaybookStore.commit_emergency_exit`'s ``BEGIN IMMEDIATE``,
    never in a transaction of its own (VETO-5). L4 stamps both classes
    (補充一 S-1 第 4 點): the stamp records 「出清當時尚未結算、不在該次出清範圍」,
    true of either; G1 keeps the blocked ones from ever filling, so their stamp
    never reaches a batch. A row is stamped once -- the UPDATE runs only for rows
    still ``NULL`` and only when there is one, so a repeated exit writes nothing at
    all (ADR-0033 F-T1, T-3).
    """
    rows = conn.execute(
        f"SELECT {_PENDING_SELECT}, exit_stamped_on IS NULL, {BATCH_LEFT_PLANNED_SQL} "
        f"FROM playbook_directives WHERE {_PENDING_ENTRY_WHERE} ORDER BY id ASC"
    ).fetchall()
    unstamped = [int(row[0]) for row in rows if row[-2]]
    if unstamped:
        placeholders = ", ".join("?" for _ in unstamped)
        conn.execute(
            "UPDATE playbook_directives SET exit_stamped_on = ? "
            f"WHERE id IN ({placeholders}) AND exit_stamped_on IS NULL",
            (stamped_on.isoformat(), *unstamped),
        )
    return ExitEntryRead(
        entries=tuple(_row_to_pending(row[:-2]) for row in rows if not row[-1]),
        blocked=tuple(_row_to_pending(row[:-2]) for row in rows if row[-1]),
    )


#: ADR-0040 Decision 9 第 2 點: engine evaluated this symbol's S/P on usable data.
MARK_KIND_SP = "SP"
#: ADR-0040 Decision 9 第 3 點: engine evaluated M1 on usable index data.
MARK_KIND_M1 = "M1"


class EvaluationMark(NamedTuple):
    """One (甲) mark: ``kind`` was evaluated for ``subject`` on usable data (ADR-0040).

    Keyed by the 預定執行日 of the evaluation that wrote it and the 依據資料日 of
    the series it was evaluated on -- the symbol's own snapshot for
    :data:`MARK_KIND_SP`, the index's for :data:`MARK_KIND_M1`.
    """

    kind: str
    subject: str
    execution_date: date
    data_date: date


class EvaluationCommit(NamedTuple):
    """What :meth:`PlaybookStore.commit_evaluation` did under its write lock.

    ADR-0035 (N-172a). Both lists are read under the same lock that wrote, so
    the response built from them states exactly what is in the log (R16).
    """

    #: The evaluation's lines that were new under K1／K2 and were written now.
    written: list[Directive]
    #: Every logged line of the 預定執行日 outside :data:`UNKEYED_RULE_IDS`,
    #: oldest first, one per K1 (the smallest id) -- what ``/today`` lists
    #: (Decision 4, N172-C6). Older duplicates stay in the log (C11).
    logged: list[Directive]
    #: ADR-0040 Decision 9 第 1 點: the marks of the 預定執行日 that existed
    #: **before** this commit wrote its own, read under the same lock. Additive.
    earlier_marks: frozenset[EvaluationMark] = frozenset()
    #: ADR-0049 D4: 鐵律①'s figures as computed under this commit's lock.
    #: ``commit_evaluation`` always fills it; ``None`` is a commit built by hand.
    cash_floor: CashFloorState | None = None


#: ADR-0049 D4 第 6 點: sizes the buys of one evaluation, called with the write lock
#: held. It must be pure -- no resolver, no network, no store call.
CashFloorPlan = Callable[[CashFloorInputs, Sequence[Directive]], CashFloorAllocation]


def decision_key(directive: Directive) -> tuple[str, int | None, str, str, str]:
    """K1 (ADR-0035 Decision 1); ``None == None`` is ``batch_no IS batch_no``."""
    return (
        directive.symbol,
        directive.batch_no,
        directive.rule_id,
        directive.action,
        directive.execution_date.isoformat(),
    )


def _is_logged(conn: sqlite3.Connection, directive: Directive) -> bool:
    """Whether K1 -- or, for the R series, K2 -- already has a line on ``conn``."""
    if directive.rule_id in R_SERIES_RULE_IDS:
        row = conn.execute(
            "SELECT 1 FROM playbook_directives WHERE symbol = ? AND execution_date = ? "
            f"AND rule_id IN ({_R_SERIES_PLACEHOLDERS}) LIMIT 1",
            (directive.symbol, directive.execution_date.isoformat(), *R_SERIES_RULE_IDS),
        ).fetchone()
        return row is not None
    row = conn.execute(
        "SELECT 1 FROM playbook_directives WHERE symbol = ? AND batch_no IS ? "
        "AND rule_id = ? AND action = ? AND execution_date = ? LIMIT 1",
        (
            directive.symbol,
            directive.batch_no,
            directive.rule_id,
            directive.action,
            directive.execution_date.isoformat(),
        ),
    ).fetchone()
    return row is not None


def _new_decisions(conn: sqlite3.Connection, directives: Iterable[Directive]) -> list[Directive]:
    """The lines of one evaluation that no earlier one logged (K1, K2), read on ``conn``.

    A K2 hit covers the whole R series of the symbol, so a first evaluation that
    skipped batch 1 cannot be followed by a second one entering batch 2
    (N172-T9). The lines of this same call are checked against each other too.
    """
    fresh: list[Directive] = []
    taken: set[tuple[str, int | None, str, str, str]] = set()
    taken_r: set[tuple[str, str]] = set()
    for directive in directives:
        if directive.rule_id in UNKEYED_RULE_IDS:
            fresh.append(directive)
            continue
        key = decision_key(directive)
        r_key = (directive.symbol, directive.execution_date.isoformat())
        is_r = directive.rule_id in R_SERIES_RULE_IDS
        if key in taken or (is_r and r_key in taken_r) or _is_logged(conn, directive):
            continue
        fresh.append(directive)
        taken.add(key)
        if is_r:
            taken_r.add(r_key)
    return fresh


def _merge_buy_candidates(evaluation: PlaybookEvaluation) -> list[Directive]:
    """The evaluation's lines with its previewed buys swapped for the planned ones.

    The engine's order is kept (ADR-0049 D4 第 2 點): each candidate goes before the
    first R-series line of a later symbol, so buys are not all moved to the end.
    A previewed buy with no candidate raises: dropping it silently would lose it,
    and writing it would bypass the cash floor.
    """
    candidates = evaluation.buy_candidates
    if any(line.action != "buy" for line in candidates):
        raise ValueError("buy_candidates may hold buys only")
    planned = {decision_key(line) for line in candidates}
    lines: list[Directive] = []
    for line in evaluation.directives:
        if line.action != "buy":
            lines.append(line)
        elif decision_key(line) not in planned:
            raise ValueError(f"buy without a candidate: {decision_key(line)}")
    for candidate in candidates:
        position = next(
            (
                place
                for place, line in enumerate(lines)
                if line.rule_id in R_SERIES_RULE_IDS and line.symbol > candidate.symbol
            ),
            len(lines),
        )
        lines.insert(position, candidate)
    return lines


def _sized_lines(
    fresh: Sequence[Directive], buys: Sequence[Directive], sized: Sequence[Directive]
) -> list[Directive]:
    """``fresh`` with every buy replaced by its ``sized`` version, or left out.

    ``buys`` is what the plan was handed. A plan that returns anything else, or
    more shares than planned, raises instead of being written.
    """
    limits = {decision_key(line): line.shares for line in buys}
    by_key = {decision_key(line): line for line in sized}
    for key, line in by_key.items():
        if line.action != "buy" or not 1 <= line.shares <= limits.get(key, 0):
            raise ValueError(f"the cash floor plan returned a line it was not given: {key}")
    lines: list[Directive] = []
    for line in fresh:
        if line.action != "buy":
            lines.append(line)
        elif decision_key(line) in by_key:
            lines.append(by_key[decision_key(line)])
    return lines


def _apply_bound_effects(
    conn: sqlite3.Connection,
    effects: Iterable[StateEffect],
    written: Sequence[Directive],
    *,
    moment: str,
) -> None:
    """Apply :data:`LINE_BOUND_EFFECTS` of the R-series lines written now, on ``conn``.

    Same writes as :meth:`PlaybookStore.apply_effects` makes for these kinds
    (``defer_count`` set to the engine's value, ``status`` set to skipped), so
    a line that is written behaves exactly as before; one that is not leaves
    its batch untouched (N172-C5).
    """
    owners = {
        (directive.symbol, directive.batch_no)
        for directive in written
        if directive.rule_id in R_SERIES_RULE_IDS and directive.batch_no is not None
    }
    for effect in effects:
        if effect.kind not in LINE_BOUND_EFFECTS or (effect.symbol, effect.batch_no) not in owners:
            continue
        if effect.kind == "defer_increment":
            conn.execute(
                "UPDATE playbook_batches SET defer_count = ?, updated_at = ? "
                "WHERE symbol = ? AND batch_no = ?",
                (effect.value or 0, moment, effect.symbol, effect.batch_no),
            )
        else:
            conn.execute(
                "UPDATE playbook_batches SET status = 'skipped', updated_at = ? "
                "WHERE symbol = ? AND batch_no = ?",
                (moment, effect.symbol, effect.batch_no),
            )


def _insert_schedule(
    conn: sqlite3.Connection, directives: Iterable[Directive], *, moment: str
) -> None:
    """The queued line of each directive, read and written on ``conn``.

    Same row :meth:`PlaybookStore.record_schedule` writes, with the batch's
    ``defer_count`` read after the bound effects of this transaction.
    """
    for directive in directives:
        row = (
            None
            if directive.batch_no is None
            else conn.execute(
                "SELECT defer_count FROM playbook_batches WHERE symbol = ? AND batch_no = ?",
                (directive.symbol, directive.batch_no),
            ).fetchone()
        )
        conn.execute(
            "INSERT INTO playbook_schedule "
            "(symbol, batch_no, scheduled_date, defer_count, status, rule_id, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                directive.symbol,
                directive.batch_no,
                directive.execution_date.isoformat(),
                0 if row is None else int(row[0]),
                directive.status,
                directive.rule_id,
                moment,
            ),
        )


def _read_logged(conn: sqlite3.Connection, execution_date: date) -> list[Directive]:
    """Logged lines of ``execution_date`` outside :data:`UNKEYED_RULE_IDS`, one per K1."""
    rows = conn.execute(
        f"SELECT {_PENDING_SELECT} FROM playbook_directives "
        f"WHERE execution_date = ? AND rule_id NOT IN ({_UNKEYED_PLACEHOLDERS}) ORDER BY id ASC",
        (execution_date.isoformat(), *UNKEYED_RULE_IDS),
    ).fetchall()
    lines: dict[tuple[str, int | None, str, str, str], Directive] = {}
    for row in rows:
        directive = _row_to_pending(row).directive
        lines.setdefault(decision_key(directive), directive)
    return list(lines.values())


def _read_marks(conn: sqlite3.Connection, execution_date: date) -> frozenset[EvaluationMark]:
    """Every (甲) mark of ``execution_date`` on ``conn``. SELECT only."""
    rows = conn.execute(
        "SELECT kind, subject, execution_date, data_date FROM playbook_evaluation_marks "
        "WHERE execution_date = ?",
        (execution_date.isoformat(),),
    ).fetchall()
    return frozenset(
        EvaluationMark(
            kind=str(kind),
            subject=str(subject),
            execution_date=date.fromisoformat(str(on)),
            data_date=date.fromisoformat(str(data_date)),
        )
        for kind, subject, on, data_date in rows
    )


def _insert_marks(
    conn: sqlite3.Connection,
    marks: Iterable[EvaluationMark],
    *,
    existing: AbstractSet[EvaluationMark],
    moment: str,
) -> None:
    """Write each mark of ``marks`` that is not there yet ("不存在才 INSERT"), on ``conn``.

    ``existing`` is what the same lock just read, so a repeated evaluation issues
    no write at all (N172-T11); the ``NOT EXISTS`` guard covers any other date.
    """
    for mark in dict.fromkeys(marks):
        if mark in existing:
            continue
        key = (mark.kind, mark.subject, mark.execution_date.isoformat(), mark.data_date.isoformat())
        conn.execute(
            "INSERT INTO playbook_evaluation_marks "
            "(kind, subject, execution_date, data_date, created_at) "
            "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM playbook_evaluation_marks "
            "WHERE kind = ? AND subject = ? AND execution_date = ? AND data_date = ?)",
            (*key, moment, *key),
        )


class EmergencyExitWrite(Protocol):
    """What :meth:`PlaybookStore.commit_emergency_exit` writes for a plan.

    Read-only properties so a frozen dataclass or a ``NamedTuple`` satisfies it.
    """

    @property
    def directives(self) -> Sequence[Directive]: ...

    @property
    def rules_version(self) -> int: ...

    @property
    def emergency_until(self) -> date: ...


def _write_state(conn: sqlite3.Connection, values: Mapping[str, str | None]) -> None:
    """Upsert (or, for ``None``, delete) ``playbook_state`` keys on ``conn``."""
    for key, value in values.items():
        if value is None:
            conn.execute("DELETE FROM playbook_state WHERE key = ?", (key,))
            continue
        conn.execute(
            "INSERT INTO playbook_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def _read_batch(conn: sqlite3.Connection, symbol: str, batch_no: int) -> BatchState | None:
    """One batch row read on ``conn``; the only SELECT :meth:`PlaybookStore.get_batch` runs."""
    row = conn.execute(
        f"SELECT {_BATCH_SELECT} FROM playbook_batches WHERE symbol = ? AND batch_no = ?",
        (symbol, batch_no),
    ).fetchone()
    return None if row is None else PlaybookStore._row_to_batch(row)


def _read_exit_stamp(conn: sqlite3.Connection, directive_id: int) -> date | None:
    """The L4 stamp of one log row read on ``conn``, ``None`` when it has none (C-B6)."""
    row = conn.execute(
        "SELECT exit_stamped_on FROM playbook_directives WHERE id = ?", (directive_id,)
    ).fetchone()
    return None if row is None else _day(row[0])


def _add_cash(conn: sqlite3.Connection, delta: Decimal) -> None:
    """Read ``cash`` on ``conn`` and write it back moved by ``delta`` (N-177 修訂一 1.3(3)).

    Called only inside a settlement's ``BEGIN IMMEDIATE``, so the read and the
    write see no other writer in between. A missing key reads as zero, as in
    :meth:`PlaybookStore.portfolio_state`; the key is written even when
    ``delta`` is zero, as ``set_cash`` always did.
    """
    row = conn.execute("SELECT value FROM playbook_state WHERE key = ?", (STATE_CASH,)).fetchone()
    cash = Decimal("0") if row is None else Decimal(str(row[0]))
    _write_state(conn, {STATE_CASH: str(cash + delta)})


def _settle_price(directive: Directive, fill_price: Decimal | None) -> Decimal:
    """The price a settled line moves cash at: the 開盤價, else the 參考價, else zero."""
    price = fill_price if fill_price is not None else directive.reference_price
    return price or Decimal("0")


def _insert_directives(
    conn: sqlite3.Connection,
    directives: Iterable[Directive],
    *,
    rules_version: int,
    moment: str,
) -> None:
    """Append ``directives`` to the audit log on ``conn`` (風控 R16).

    The one INSERT both :meth:`PlaybookStore.record_directives` and
    :meth:`PlaybookStore.commit_emergency_exit` write through (ADR-0033 C-10),
    so a line logged by either path has the same shape. A line that places no
    order is written already ``settled`` -- see ``record_directives``.
    """
    for directive in directives:
        conn.execute(
            """
            INSERT INTO playbook_directives
                (created_at, rules_version, symbol, batch_no, action, shares, rule_id,
                 rule_summary, data_date, execution_date, reference_price, limit_low,
                 limit_high, limit_note, data_status, source, data_reason, status,
                 settled)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                moment,
                rules_version,
                directive.symbol,
                directive.batch_no,
                directive.action,
                directive.shares,
                directive.rule_id,
                directive.rule_summary,
                directive.data_date.isoformat(),
                directive.execution_date.isoformat(),
                _text(directive.reference_price),
                _text(directive.limit_low),
                _text(directive.limit_high),
                directive.limit_note,
                directive.data_status,
                directive.source,
                directive.data_reason,
                directive.status,
                int(directive.action not in ORDER_ACTIONS),
            ),
        )


#: Columns :func:`_row_to_pending` reads, in its order.
_PENDING_SELECT = (
    "id, symbol, batch_no, action, shares, rule_id, rule_summary, data_date, "
    "execution_date, reference_price, limit_low, limit_high, limit_note, data_status, "
    "source, status, data_reason"
)


def _row_to_pending(row: tuple[Any, ...]) -> PendingDirective:
    return PendingDirective(
        directive_id=int(row[0]),
        directive=Directive(
            symbol=str(row[1]),
            batch_no=None if row[2] is None else int(row[2]),
            action=row[3],
            shares=int(row[4]),
            rule_id=row[5],
            rule_summary=str(row[6]),
            data_date=date.fromisoformat(str(row[7])),
            execution_date=date.fromisoformat(str(row[8])),
            reference_price=_decimal(row[9]),
            limit_low=_decimal(row[10]),
            limit_high=_decimal(row[11]),
            limit_note=str(row[12] or ""),
            data_status=str(row[13]),
            source=str(row[14]),
            status=row[15],
            data_reason=None if row[16] is None else str(row[16]),
        ),
    )


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _day(value: Any) -> date | None:
    return None if value is None else date.fromisoformat(str(value))


def _day_or_none(value: Any) -> date | None:
    """``_day`` for a column that may be unreadable rather than absent.

    A stored date that cannot be parsed is a gap, not a date: it comes back as
    ``None`` so the caller states the gap (歸屬語情境 2) instead of crashing or
    substituting today.
    """
    try:
        return _day(value)
    except ValueError:
        return None


def _total_deploy_state(total_deploy: Decimal, source: str, at: datetime | None) -> dict[str, str]:
    """The three TOTAL_DEPLOY keys, in the one format every writer of them uses.

    Shared by :meth:`PlaybookStore.set_capital` and
    :meth:`PlaybookStore.set_total_deploy` so the value, its timestamp and its
    source (CEO 裁決 D-2) cannot drift apart between the two. ``at`` defaults
    to now in UTC.
    """
    return {
        STATE_TOTAL_DEPLOY: str(total_deploy),
        STATE_TOTAL_DEPLOY_SET_AT: (at or datetime.now(UTC)).isoformat(),
        STATE_TOTAL_DEPLOY_SOURCE: source,
    }


class RebalanceRead(NamedTuple):
    """What :meth:`PlaybookStore.read_rebalance_inputs` read, in one read transaction (N-196)."""

    #: Every batch row, exactly as :meth:`PlaybookStore.list_batches` returns them.
    batches: list[BatchState]
    #: The portfolio flags, exactly as :meth:`PlaybookStore.portfolio_state` returns them.
    portfolio: PortfolioState


def _read_all_batches(conn: sqlite3.Connection) -> list[BatchState]:
    rows = conn.execute(
        f"SELECT {_BATCH_SELECT} FROM playbook_batches ORDER BY symbol, batch_no"
    ).fetchall()
    return [PlaybookStore._row_to_batch(row) for row in rows]


def _read_state_map(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM playbook_state").fetchall()
    return {str(key): str(value) for key, value in rows}


def _portfolio_from_state(state: Mapping[str, str]) -> PortfolioState:
    """The portfolio flags held in ``state``; zero cash / zero deploy until set."""
    set_at = state.get(STATE_TOTAL_DEPLOY_SET_AT)
    return PortfolioState(
        cash=Decimal(state.get(STATE_CASH, "0")),
        total_deploy=Decimal(state.get(STATE_TOTAL_DEPLOY, "0")),
        total_deploy_set_at=None if set_at is None else datetime.fromisoformat(set_at),
        total_deploy_source=state.get(STATE_TOTAL_DEPLOY_SOURCE),
        freeze_until=_day(state.get(STATE_FREEZE_UNTIL)),
        freeze_reason=state.get(STATE_FREEZE_REASON),
        emergency_until=_day(state.get(STATE_EMERGENCY_UNTIL)),
        defense_active=state.get(STATE_DEFENSE_ACTIVE) == "1",
        defense_since=_day(state.get(STATE_DEFENSE_SINCE)),
    )


#: ADR-0049 D1: every row that may be in the reservation set P -- a buy not settled
#: yet, or judged executed. Nothing about age, 規則版本, rule or 預定執行日 may be
#: added: rows older than this feature count from the first evaluation on. Which
#: of them are booked already is decided in Python (:func:`_reserve_class`).
_RESERVE_CANDIDATE_SQL = (
    f"SELECT {_PENDING_SELECT}, settled FROM playbook_directives "
    "WHERE action = 'buy' AND (settled = 0 OR status = 'executed') ORDER BY id ASC"
)


def _reserve_class(
    directive: Directive, *, settled: bool, batch_status: BatchStatus | None, as_of: date
) -> ReserveClass | None:
    """ADR-0049 D1's class of a candidate row; ``None`` when it is on the book already.

    ``batch_status`` is ``None`` when the row's batch does not exist, which is
    also how a row without a 批次號 is classified.
    """
    if settled:
        return None if batch_status in ("open", "closed") else "D"
    if batch_status in ("open", "closed", "skipped"):
        return "C"
    return "A" if directive.execution_date > as_of else "B"


def _read_cash_floor_inputs(conn: sqlite3.Connection, as_of: date) -> CashFloorInputs:
    """The book, the cash and the reservation set P on ``conn`` (ADR-0049 D4). SELECT only.

    The one reader of the three, before the lock and under it, so both sides
    count the same rows by the same rule.
    """
    batches = _read_all_batches(conn)
    portfolio = _portfolio_from_state(_read_state_map(conn))
    statuses = {(batch.symbol, batch.batch_no): batch.status for batch in batches}
    pending: list[PendingBuy] = []
    for row in conn.execute(_RESERVE_CANDIDATE_SQL).fetchall():
        item = _row_to_pending(row[:-1])
        line = item.directive
        kind = _reserve_class(
            line,
            settled=bool(row[-1]),
            batch_status=(
                None if line.batch_no is None else statuses.get((line.symbol, line.batch_no))
            ),
            as_of=as_of,
        )
        if kind is not None:
            pending.append(
                PendingBuy(directive_id=item.directive_id, directive=line, reserve_class=kind)
            )
    return CashFloorInputs(batches=tuple(batches), portfolio=portfolio, pending_buys=tuple(pending))


def _params_in_force(conn: sqlite3.Connection, on_date: date) -> RuleParams:
    """The parameter row in force on ``on_date``, read on ``conn``; else the default."""
    row = conn.execute(
        "SELECT payload FROM playbook_rule_params WHERE effective_date <= ? "
        "ORDER BY effective_date DESC, version DESC LIMIT 1",
        (on_date.isoformat(),),
    ).fetchone()
    if row is None:
        return system_default_params(on_date)
    return RuleParams.model_validate(json.loads(str(row[0])))


def system_default_params(on_date: date) -> RuleParams:
    """The parameter set used before the user has submitted one of their own.

    Isolated behind a name so no caller can mistake it for the user's rules:
    it is an input to the arithmetic, never evidence of authorship (風控 R2,
    覆審 store 預設 fallback 須隔離). :meth:`PlaybookStore.rule_set_authorship`
    is the only answer to "did the user write these".
    """
    return RuleParams(effective_date=on_date)


class PlaybookStore:
    """Read/write access to the playbook's persistent state."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path is not None else resolve_db_path()
        if str(self._db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def _connect(self) -> sqlite3.Connection:
        # Callers wrap this in contextlib.closing; see app/positions/store.py.
        return sqlite3.connect(self._db_path, timeout=BUSY_TIMEOUT_MS / 1000)

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            enable_wal(conn)
            for statement in _SCHEMA:
                conn.execute(statement)
            for table in dict.fromkeys(table for table, _, _ in _MIGRATIONS):
                add_missing_columns(
                    conn,
                    table,
                    {
                        column: definition
                        for name, column, definition in _MIGRATIONS
                        if name == table
                    },
                )

    # --- batches ---------------------------------------------------------

    def ensure_batches(self, symbols: Sequence[str], *, batches_per_target: int) -> None:
        """Create the planned batch rows of every target that has none yet."""
        moment = datetime.now(UTC).isoformat()
        with closing(self._connect()) as conn, conn:
            for symbol in symbols:
                for batch_no in range(1, batches_per_target + 1):
                    conn.execute(
                        "INSERT OR IGNORE INTO playbook_batches "
                        "(symbol, batch_no, status, updated_at) VALUES (?, ?, 'planned', ?)",
                        (symbol, batch_no, moment),
                    )

    def list_batches(self) -> list[BatchState]:
        with closing(self._connect()) as conn:
            return _read_all_batches(conn)

    @staticmethod
    def _row_to_batch(row: tuple[Any, ...]) -> BatchState:
        (
            symbol,
            batch_no,
            status,
            entry_date,
            cost,
            shares,
            remaining,
            peak,
            p1_done,
            p2_done,
            p3_last,
            trailing,
            defer_count,
            missed_count,
            scheduled,
            entry_before_exit_on,
        ) = row
        return BatchState(
            symbol=str(symbol),
            batch_no=int(batch_no),
            status=status,
            entry_date=_day(entry_date),
            cost=_decimal(cost),
            shares=int(shares),
            remaining_shares=int(remaining),
            peak_close=_decimal(peak),
            p1_done=bool(p1_done),
            p2_done=bool(p2_done),
            p3_last_date=_day(p3_last),
            trailing_active=bool(trailing),
            defer_count=int(defer_count),
            missed_count=int(missed_count),
            scheduled_date=_day(scheduled),
            entry_before_exit_on=_day(entry_before_exit_on),
        )

    def save_batch(self, batch: BatchState) -> None:
        """Write one batch row wholesale (insert or replace)."""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO playbook_batches
                    (symbol, batch_no, status, entry_date, cost, shares, remaining_shares,
                     peak_close, p1_done, p2_done, p3_last_date, trailing_active,
                     defer_count, missed_count, scheduled_date, entry_before_exit_on,
                     updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch.symbol,
                    batch.batch_no,
                    batch.status,
                    _iso(batch.entry_date),
                    _text(batch.cost),
                    batch.shares,
                    batch.remaining_shares,
                    _text(batch.peak_close),
                    int(batch.p1_done),
                    int(batch.p2_done),
                    _iso(batch.p3_last_date),
                    int(batch.trailing_active),
                    batch.defer_count,
                    batch.missed_count,
                    _iso(batch.scheduled_date),
                    _iso(batch.entry_before_exit_on),
                    datetime.now(UTC).isoformat(),
                ),
            )

    def get_batch(self, symbol: str, batch_no: int) -> BatchState | None:
        with closing(self._connect()) as conn:
            return _read_batch(conn, symbol, batch_no)

    def roll_peak_closes(self, closes: Mapping[str, Decimal]) -> None:
        """Advance 波段最高收盤 of every open batch with today's close.

        N-177 修訂一 C17: only ``peak_close`` is written, and only while the batch
        is still open, so a stale list cannot reopen a batch a settlement closed.
        """
        moment = datetime.now(UTC).isoformat()
        raised: list[tuple[str, str, str, int]] = []
        for batch in self.list_batches():
            close = closes.get(batch.symbol)
            if batch.status != "open" or close is None:
                continue
            if batch.peak_close is None or close > batch.peak_close:
                raised.append((str(close), moment, batch.symbol, batch.batch_no))
        if not raised:
            return
        with closing(self._connect()) as conn, conn:
            for values in raised:
                conn.execute(
                    "UPDATE playbook_batches SET peak_close = ?, updated_at = ? "
                    "WHERE symbol = ? AND batch_no = ? AND status = 'open'",
                    values,
                )

    # --- symbol / blacklist state ---------------------------------------

    def symbol_states(self, on_date: date) -> dict[str, SymbolState]:
        with closing(self._connect()) as conn:
            paused_rows = conn.execute(
                "SELECT symbol, paused, paused_since FROM playbook_symbols"
            ).fetchall()
            black_rows = conn.execute(
                "SELECT symbol, until FROM playbook_blacklist WHERE until >= ?",
                (on_date.isoformat(),),
            ).fetchall()
        states: dict[str, SymbolState] = {}
        for symbol, paused, since in paused_rows:
            states[str(symbol)] = SymbolState(
                symbol=str(symbol), paused=bool(paused), paused_since=_day(since)
            )
        for symbol, until in black_rows:
            current = states.get(str(symbol), SymbolState(symbol=str(symbol)))
            states[str(symbol)] = current.model_copy(
                update={"blacklisted": True, "blacklist_until": _day(until)}
            )
        return states

    def set_paused(self, symbol: str, *, paused: bool, on_date: date | None = None) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO playbook_symbols (symbol, paused, paused_since) VALUES (?, ?, ?) "
                "ON CONFLICT(symbol) DO UPDATE SET paused = excluded.paused, "
                "paused_since = excluded.paused_since",
                (symbol, int(paused), _iso(on_date) if paused else None),
            )

    def blacklist(self, symbol: str, *, triggered_on: date, until: date, rule_id: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO playbook_blacklist "
                "(symbol, triggered_on, until, rule_id) VALUES (?, ?, ?, ?)",
                (symbol, triggered_on.isoformat(), until.isoformat(), rule_id),
            )

    # --- portfolio state -------------------------------------------------

    def _state_map(self) -> dict[str, str]:
        with closing(self._connect()) as conn:
            return _read_state_map(conn)

    def _set_state(self, values: Mapping[str, str | None]) -> None:
        with closing(self._connect()) as conn, conn:
            _write_state(conn, values)

    def portfolio_state(self) -> PortfolioState:
        """The stored portfolio flags; zero cash / zero deploy until set."""
        return _portfolio_from_state(self._state_map())

    def read_rebalance_inputs(self) -> RebalanceRead:
        """The batches and the portfolio REBALANCE values, from one snapshot (N-196).

        One connection, one ``BEGIN`` (DEFERRED: no write lock is taken), the
        batch read, then the state read, ``COMMIT`` -- the pattern of
        :meth:`read_in_flight`. Both reads come from the same read transaction,
        so 總資產 never counts shares a settlement already turned into cash.
        SELECT only; nothing else runs while the transaction is open.

        Errors follow :meth:`commit_emergency_exit` (C-11): roll back if SQLite
        has not already, then raise unchanged.
        """
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            try:
                batches = _read_all_batches(conn)
                portfolio = _portfolio_from_state(_read_state_map(conn))
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return RebalanceRead(batches=batches, portfolio=portfolio)

    def read_cash_floor_inputs(self, as_of: date) -> CashFloorInputs:
        """The book, the cash and the buys still in flight, from one snapshot (ADR-0049 D4).

        One connection, one ``BEGIN`` (DEFERRED: no write lock is taken), ``COMMIT``
        -- the pattern of :meth:`read_rebalance_inputs`. ``as_of`` only tells a buy
        that is not due yet from one that is. What the engine previews on;
        :meth:`commit_evaluation` reads the same again under its lock.
        """
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            try:
                inputs = _read_cash_floor_inputs(conn, as_of)
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return inputs

    def set_capital(
        self,
        *,
        cash: Decimal,
        total_deploy: Decimal,
        source: str,
        at: datetime | None = None,
    ) -> None:
        """Record the cash pool and the TOTAL_DEPLOY locked for this quarter.

        ``source`` and the timestamp are not optional (CEO 裁決 D-2): a locked
        capital number nobody can date, or trace to the run that wrote it, is not
        auditable. ``at`` defaults to now in UTC, the convention of every other
        timestamp in this file.
        """
        self._set_state({STATE_CASH: str(cash), **_total_deploy_state(total_deploy, source, at)})

    def set_total_deploy(
        self,
        *,
        total_deploy: Decimal,
        source: str,
        at: datetime | None = None,
    ) -> None:
        """Record a recomputed TOTAL_DEPLOY without touching the cash pool.

        Writes the same three keys :meth:`set_capital` writes for TOTAL_DEPLOY,
        stamped and sourced the same way (CEO 裁決 D-2), in one transaction --
        and never ``STATE_CASH``. N-195: the 季末 REBALANCE recomputes the lock
        but moves no money, so writing back the cash it read earlier could only
        erase a settlement committed in between.
        """
        self._set_state(_total_deploy_state(total_deploy, source, at))

    def fast_market_state(self) -> FastMarketState | None:
        """The last persisted 快市 verdict, or ``None`` before the first one.

        風控 FM-1: read back so a day whose index data is unusable can carry the
        previous verdict forward instead of deciding 快市 from missing data.
        """
        state = self._state_map()
        if STATE_FAST_MARKET_ACTIVE not in state:
            return None
        vol = state.get(STATE_FAST_MARKET_VOL)
        return FastMarketState(
            active=state[STATE_FAST_MARKET_ACTIVE] == "1",
            annualized_vol_20d=None if vol is None else float(vol),
            large_move_days=int(state.get(STATE_FAST_MARKET_MOVES, "0")),
            reason=state.get(STATE_FAST_MARKET_REASON),
            measured_on=_day(state.get(STATE_FAST_MARKET_MEASURED_ON)),
        )

    def save_fast_market(self, state: FastMarketState, *, measured_on: date) -> None:
        """Persist a verdict that was actually measured; carried ones are skipped.

        A carried-forward verdict is not a new measurement, so writing it back
        would keep moving ``measured_on`` forward and hide how old the last real
        reading is.
        """
        if state.carried_forward:
            return
        self._set_state(
            {
                STATE_FAST_MARKET_ACTIVE: "1" if state.active else "0",
                STATE_FAST_MARKET_VOL: (
                    None if state.annualized_vol_20d is None else str(state.annualized_vol_20d)
                ),
                STATE_FAST_MARKET_MOVES: str(state.large_move_days),
                STATE_FAST_MARKET_REASON: state.reason,
                STATE_FAST_MARKET_MEASURED_ON: measured_on.isoformat(),
            }
        )

    def set_cash(self, cash: Decimal) -> None:
        self._set_state({STATE_CASH: str(cash)})

    def freeze(self, *, until: date, reason: str) -> None:
        self._set_state({STATE_FREEZE_UNTIL: until.isoformat(), STATE_FREEZE_REASON: reason})

    def freeze_emergency(self, *, until: date) -> None:
        self._set_state({STATE_EMERGENCY_UNTIL: until.isoformat()})

    def set_defense(self, *, active: bool, since: date | None) -> None:
        self._set_state(
            {
                STATE_DEFENSE_ACTIVE: "1" if active else "0",
                STATE_DEFENSE_SINCE: _iso(since) if active else None,
            }
        )

    # --- rule parameters (鐵律④) ----------------------------------------

    def active_params(self, on_date: date) -> RuleParams:
        """The newest version whose effective date has arrived.

        Falls back to :func:`system_default_params` when the user has never
        submitted one. The fallback is a *calculation* input only: it says
        nothing about who wrote the rules, and callers that speak to the user
        must ask :meth:`rule_set_authorship` instead of reading ownership out of
        this value (覆審: 預設 fallback 須隔離).
        """
        with closing(self._connect()) as conn:
            return _params_in_force(conn, on_date)

    def in_force_effective_date(self, on_date: date) -> date | None:
        """``effective_date`` of the stored parameter row in force on ``on_date``.

        Reads the same row :meth:`active_params` reads and returns **only** what
        that row holds. ``None`` when no row answers or its date cannot be
        parsed: :func:`system_default_params` stamps ``on_date`` onto the
        fallback it builds, and handing that date out here would present a value
        the page then attributes to the user's rule set (四輪收斂裁決: 只取
        in-force effective_date，禁推斷頂替).
        """
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT effective_date FROM playbook_rule_params WHERE effective_date <= ? "
                "ORDER BY effective_date DESC, version DESC LIMIT 1",
                (on_date.isoformat(),),
            ).fetchone()
        return None if row is None else _day_or_none(row[0])

    def rule_set_authorship(self, on_date: date) -> RuleSetAuthorship:
        """Who authored the rules in force on ``on_date`` (風控 R2 歸屬語).

        Two explicit records count, and only these two: the confirmation flag
        written by :meth:`confirm_rule_set`, and a parameter version the user
        submitted (a 修改紀錄 is an authorship record too). Neither is a date
        inference -- :meth:`active_params` returning a default is not evidence of
        anything, which is exactly why that fallback is isolated.

        An authored rule set whose 生效日 cannot be read comes back with
        ``rule_set_date=None`` (歸屬語情境 2) rather than with a guessed date.
        """
        state = self._state_map()
        confirmed_version = state.get(STATE_RULE_SET_VERSION)
        confirmed = STATE_RULE_SET_CONFIRMED_AT in state
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT version, effective_date FROM playbook_rule_params "
                "WHERE effective_date <= ? ORDER BY effective_date DESC, version DESC LIMIT 1",
                (on_date.isoformat(),),
            ).fetchone()
            total = conn.execute("SELECT COUNT(*) FROM playbook_rule_params").fetchone()
        submitted = total is not None and int(total[0]) > 0
        if not confirmed and not submitted:
            return RuleSetAuthorship(user_authored=False)
        version = int(row[0]) if row is not None else None
        if version is None and confirmed_version is not None:
            version = int(confirmed_version)
        return RuleSetAuthorship(
            user_authored=True,
            version=version,
            rule_set_date=None if row is None else _day_or_none(row[1]),
        )

    def confirm_rule_set(self, params: RuleParams, *, confirmed_at: datetime | None = None) -> None:
        """Record that the user adopted ``params`` as their own rule set.

        This is the one write that makes the playbook produce directives at all
        (歸屬語情境 1): before it, the module holds a system default and says so.
        It is a user action by definition, so no engine path calls it.
        """
        moment = (confirmed_at or datetime.now(UTC)).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO playbook_rule_params "
                "(version, payload, submitted_at, effective_date, status) VALUES (?, ?, ?, ?, ?)",
                (
                    params.version,
                    params.model_dump_json(),
                    moment,
                    params.effective_date.isoformat(),
                    "confirmed",
                ),
            )
        self._set_state(
            {
                STATE_RULE_SET_CONFIRMED_AT: moment,
                STATE_RULE_SET_VERSION: str(params.version),
            }
        )

    def next_version(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT MAX(version) FROM playbook_rule_params").fetchone()
        current = row[0] if row is not None else None
        return 1 if current is None else int(current) + 1

    def submit_rule_change(self, params: RuleParams) -> None:
        """Record a parameter version as pending until its effective date.

        The effective date is decided by the caller
        (:func:`app.playbook.service.request_rule_change`), which is the only
        place allowed to compute it, and is always a later trading day.
        """
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR REPLACE INTO playbook_rule_params "
                "(version, payload, submitted_at, effective_date, status) VALUES (?, ?, ?, ?, ?)",
                (
                    params.version,
                    params.model_dump_json(),
                    datetime.now(UTC).isoformat(),
                    params.effective_date.isoformat(),
                    "pending",
                ),
            )

    def pending_rule_changes(self, on_date: date) -> list[RuleParams]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT payload FROM playbook_rule_params WHERE effective_date > ? "
                "ORDER BY version ASC",
                (on_date.isoformat(),),
            ).fetchall()
        return [RuleParams.model_validate(json.loads(str(row[0]))) for row in rows]

    # --- effects, schedule and the directive log -------------------------

    def apply_effects(
        self, effects: Iterable[StateEffect], *, data_date: date, calendar: TradingCalendar
    ) -> None:
        """Persist every schedule-state effect; fills are left to :meth:`settle`."""
        for effect in effects:
            if effect.kind in FILL_DEPENDENT_EFFECTS:
                continue
            if effect.kind == "pause_symbol" and effect.symbol is not None:
                self.set_paused(effect.symbol, paused=True, on_date=data_date)
            elif effect.kind == "resume_symbol" and effect.symbol is not None:
                self.set_paused(effect.symbol, paused=False)
            elif effect.kind == "blacklist" and effect.symbol is not None:
                days = effect.value or 0
                self.blacklist(
                    effect.symbol,
                    triggered_on=data_date,
                    until=calendar.shift(data_date, days),
                    rule_id="S2",
                )
            elif effect.kind == "freeze_portfolio":
                self.freeze(until=calendar.shift(data_date, effect.value or 0), reason=effect.note)
            elif effect.kind == "defense_on":
                self.set_defense(active=True, since=data_date)
            elif effect.kind == "defense_off":
                self.set_defense(active=False, since=None)
            elif effect.kind == "emergency_exit":
                self.freeze_emergency(until=calendar.shift(data_date, effect.value or 0))
            elif effect.kind == "defer_increment" and effect.symbol is not None:
                self._update_batch(
                    effect.symbol, effect.batch_no, {"defer_count": effect.value or 0}
                )
            elif effect.kind == "defer_reset" and effect.symbol is not None:
                # N-177 修訂一 C17: the one column, never the whole row.
                with closing(self._connect()) as conn, conn:
                    conn.execute(
                        "UPDATE playbook_batches SET defer_count = 0, updated_at = ? "
                        "WHERE symbol = ? AND defer_count <> 0",
                        (datetime.now(UTC).isoformat(), effect.symbol),
                    )
            elif effect.kind == "batch_skipped" and effect.symbol is not None:
                self._update_batch(effect.symbol, effect.batch_no, {"status": "skipped"})
            elif effect.kind == "trailing_on" and effect.symbol is not None:
                self._update_batch(effect.symbol, effect.batch_no, {"trailing_active": True})

    def _update_batch(self, symbol: str, batch_no: int | None, changes: Mapping[str, Any]) -> None:
        """Write ``changes`` to one batch row, column by column (N-177 修訂一 C17).

        No read first and no wholesale rewrite, so a stale value cannot reach
        ``shares``, ``remaining_shares`` or open／closed. Only the columns the
        three callers use are accepted, and ``status`` only as ``skipped``.
        """
        allowed = frozenset({"defer_count", "status", "trailing_active"})
        unknown = sorted(set(changes) - allowed)
        if unknown:
            raise ValueError(f"_update_batch cannot write {unknown}")
        if "status" in changes and changes["status"] != "skipped":
            raise ValueError(f"_update_batch cannot set status {changes['status']!r}")
        if batch_no is None or not changes:
            return
        assignments = ", ".join(f"{column} = ?" for column in changes)
        values = [int(value) if isinstance(value, bool) else value for value in changes.values()]
        with closing(self._connect()) as conn, conn:
            conn.execute(
                f"UPDATE playbook_batches SET {assignments}, updated_at = ? "
                "WHERE symbol = ? AND batch_no = ?",
                (*values, datetime.now(UTC).isoformat(), symbol, batch_no),
            )

    def record_schedule(self, evaluation: PlaybookEvaluation) -> None:
        """Log the queued line of every directive (批次／預定日／順延次數／狀態)."""
        moment = datetime.now(UTC).isoformat()
        with closing(self._connect()) as conn, conn:
            for directive in evaluation.directives:
                batch = (
                    None
                    if directive.batch_no is None
                    else self.get_batch(directive.symbol, directive.batch_no)
                )
                conn.execute(
                    "INSERT INTO playbook_schedule "
                    "(symbol, batch_no, scheduled_date, defer_count, status, rule_id, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        directive.symbol,
                        directive.batch_no,
                        directive.execution_date.isoformat(),
                        0 if batch is None else batch.defer_count,
                        directive.status,
                        directive.rule_id,
                        moment,
                    ),
                )

    def record_directives(self, evaluation: PlaybookEvaluation) -> None:
        """Append every line to the audit log (風控 required R16).

        A line that places no order (順延／跳過／無動作) is written already
        ``settled``: there is no T+1 outcome coming for it, so leaving it in the
        settlement queue would make the queue lie about what is outstanding.
        """
        with closing(self._connect()) as conn, conn:
            _insert_directives(
                conn,
                evaluation.directives,
                rules_version=evaluation.rules_version,
                moment=datetime.now(UTC).isoformat(),
            )

    def commit_evaluation(
        self,
        evaluation: PlaybookEvaluation,
        *,
        marks: Iterable[EvaluationMark] = (),
        plan: CashFloorPlan,
        as_of: date,
    ) -> EvaluationCommit:
        """Log one evaluation's new decisions under a single write lock (ADR-0035).

        ``GET /today`` evaluates on every call, and before N-172a each call
        logged every line again: two calls on a 排程日 queued two R1 buys for
        one batch and the book paid twice (V1), an R2 day counted one deferral
        per call (V2), a P1 day sold twice (V3). An evaluation is now idempotent
        per 預定執行日 and decision, and the check is only sound under the
        lock, so on one connection (N172-C1):

        1. ``BEGIN IMMEDIATE`` takes the write lock up front.
        2. K1 ``(symbol, batch_no, rule_id, action, execution_date)`` and, for
           the R series, K2 ``(symbol, execution_date)`` are re-read for every
           line (Decisions 1, 2). :data:`UNKEYED_RULE_IDS` are not keyed.
        3. Only the new lines are inserted, with their schedule rows and their
           :data:`LINE_BOUND_EFFECTS` (Decision 3, N172-C5); nothing that was
           logged before is deleted or updated (N172-C11).
        4. The 預定執行日's logged lines are read back for the response
           (Decision 4, N172-C6), then everything commits together.
        5. ADR-0040 Decision 9 第 1 點 (甲): the 預定執行日's marks that exist
           before this commit are read, then each of ``marks`` not there yet
           is inserted -- the same lock, still nothing but this connection.

        ADR-0049 D4: the buys are sized here and not by the engine. Step 2 runs on
        ``evaluation.buy_candidates`` in place of the previewed buys; then the book,
        the cash and the buys in flight are read again on this connection, with the
        parameter row in force, and ``plan`` sizes the new buys from them. A buy an
        earlier run logged costs nothing here: it is already reserved. When the
        parameters are no longer the ones the evaluation ran with, no buy is written
        and nothing is recomputed under the new ones (RC-1984); the buys are then not
        sized one by one, so no sentence about a single buy is stated (RC-2449). A buy
        left with no share is not written, so a later run may still decide it.

        ``plan`` has no default: a caller that forgot it would write unsized buys.
        ``as_of`` is the day the run is for, not the 依據資料日.

        No resolver, network or other store call runs while the lock is held
        (N172-C2): ``evaluation`` was computed before this method was called.
        Errors follow :meth:`commit_emergency_exit` (C-11): roll back if SQLite
        has not already, then raise unchanged; a lock still held past
        ``busy_timeout`` is raised as ``database is locked``.

        :meth:`record_directives` and :meth:`record_schedule` stay plain appends
        for the callers that are not an evaluation (REBALANCE, tests).
        """
        moment = datetime.now(UTC).isoformat()
        lines = _merge_buy_candidates(evaluation)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                fresh = _new_decisions(conn, lines)
                inputs = _read_cash_floor_inputs(conn, as_of)
                in_force = _params_in_force(conn, evaluation.data_date)
                changed = in_force != evaluation.params
                buys = [] if changed else [line for line in fresh if line.action == "buy"]
                allocation = plan(
                    inputs.model_copy(
                        update={
                            "rules_version_in_force": in_force.version,
                            "rules_changed": changed,
                        }
                    ),
                    buys,
                )
                written = _sized_lines(fresh, buys, allocation.directives)
                _apply_bound_effects(conn, evaluation.effects, written, moment=moment)
                _insert_directives(
                    conn, written, rules_version=evaluation.rules_version, moment=moment
                )
                _insert_schedule(conn, written, moment=moment)
                logged = _read_logged(conn, evaluation.execution_date)
                earlier_marks = _read_marks(conn, evaluation.execution_date)
                _insert_marks(conn, marks, existing=earlier_marks, moment=moment)
                conn.execute("COMMIT")
            except BaseException:
                # SQLite may already have rolled back on its own (a full disk,
                # say); a second ROLLBACK would then replace the real error.
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return EvaluationCommit(
            written=written,
            logged=logged,
            earlier_marks=earlier_marks,
            cash_floor=allocation.state,
        )

    def commit_emergency_exit[PlanT: EmergencyExitWrite](
        self, plan: Callable[[EmergencyExitState], PlanT], *, stamped_on: date
    ) -> tuple[EmergencyExitState, PlanT, ExitEntryRead]:
        """Read, decide and write one EMERGENCY_EXIT under a single write lock.

        ADR-0033 (N-166). A repeated exit -- a double click, a second tab, a
        retried request -- must not log a second sell for a batch that already
        has one outstanding, and the check that prevents it is only sound under
        the lock: two exits that both checked first and wrote later would both
        find nothing and both write. So, on one connection (C-1):

        1. ``BEGIN IMMEDIATE`` takes the write lock up front, waiting out the
           connection's ``busy_timeout`` like every other writer here.
        2. The open batches, the covering EMERGENCY lines and
           ``emergency_until`` are read under it (C-2, C-4).
        3. ``plan`` decides from those values alone. It is called with the lock
           held, so it must be pure -- no resolver, no network, no other store
           call (C-3): everything it needs was loaded before this method ran.
        4. The 恢復日 is written only when ``plan`` changed it (C-5), then the
           new lines; both commit together or not at all, so a failure can no
           longer leave a freeze with no sell lines behind it (附錄 C (ii)).
        5. ADR-0034 (N-168): the 待成交買單 are read on the same connection and
           stamped with ``stamped_on`` -- the exit's ``as_of`` -- in the same
           transaction (C-B1, C-B3, VETO-5), by
           :func:`_read_and_stamp_exit_entries`. That fourth read decides no
           branch: ``plan`` never sees it (C-B2), and it stays out of
           :class:`EmergencyExitState` (補充四釐清二 E-11 第 1 點).

        Errors follow :func:`app.data.sqlite_util.add_missing_columns` (C-11):
        roll back if SQLite has not already, then raise unchanged. A lock still
        held past ``busy_timeout`` is raised as ``database is locked`` -- an
        exit that silently did nothing would be worse than a loud failure.

        Returns the state read under the lock with the plan that was written and
        the buys read and stamped with it, so the caller can describe exactly what
        this call found and did.
        """
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                state = self._read_exit_state(conn)
                decided = plan(state)
                if decided.emergency_until != state.emergency_until:
                    _write_state(conn, {STATE_EMERGENCY_UNTIL: decided.emergency_until.isoformat()})
                _insert_directives(
                    conn,
                    decided.directives,
                    rules_version=decided.rules_version,
                    moment=datetime.now(UTC).isoformat(),
                )
                entries = _read_and_stamp_exit_entries(conn, stamped_on=stamped_on)
                conn.execute("COMMIT")
            except BaseException:
                # SQLite may already have rolled back on its own (a full disk,
                # say); a second ROLLBACK would then replace the real error.
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return state, decided, entries

    @staticmethod
    def _read_exit_state(conn: sqlite3.Connection) -> EmergencyExitState:
        batches = conn.execute(
            f"SELECT {_BATCH_SELECT} FROM playbook_batches "
            "WHERE status = 'open' AND remaining_shares > 0 ORDER BY symbol, batch_no"
        ).fetchall()
        covering = conn.execute(
            f"SELECT {_PENDING_SELECT} FROM playbook_directives "
            "WHERE rule_id = ? AND action = ? AND settled = 0 ORDER BY id ASC",
            (EMERGENCY_RULE_ID, EMERGENCY_ACTION),
        ).fetchall()
        until = conn.execute(
            "SELECT value FROM playbook_state WHERE key = ?", (STATE_EMERGENCY_UNTIL,)
        ).fetchone()
        return EmergencyExitState(
            open_batches=[PlaybookStore._row_to_batch(row) for row in batches],
            covering=[_row_to_pending(row) for row in covering],
            emergency_until=None if until is None else _day(until[0]),
        )

    def read_in_flight(self) -> InFlightRead:
        """The one in-flight read of ``/today`` (ADR-0035 補充四 2.3).

        One connection, one ``BEGIN`` (DEFERRED: no write lock is taken), the
        two reads, ``COMMIT``. Both parts are read inside the same read
        transaction, so they describe one snapshot -- the lists N-171 and N-168
        derive from them cannot disagree about a row. SELECT only; the caller
        reads once per ``evaluate_today``, on either path.

        Errors follow :meth:`commit_emergency_exit` (C-11): roll back if SQLite
        has not already, then raise unchanged.
        """
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            try:
                read = InFlightRead(
                    exits=_read_pending_exits(conn), entries=_read_entry_before_exit(conn)
                )
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return read

    def directive_log(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM playbook_directives ORDER BY id ASC").fetchall()
        return [dict(row) for row in rows]

    def pending_directives(self, *, on_or_before: date | None = None) -> list[PendingDirective]:
        """Every logged line still waiting for its T+1 outcome, oldest first.

        ``on_or_before`` limits the result to lines whose 預定執行日 has arrived,
        which is what a settlement run on a given day should look at: a line
        scheduled for tomorrow has no opening price yet and is not "pending
        settlement", it is simply not due.

        Only 買進／賣出 lines are returned. 順延, 跳過 and 無動作 lines place no
        order, so they have no T+1 outcome to stamp; treating them as settleable
        would let a 順延 line count as a MISSED retry (CEO 裁決 E-2) it never
        made. :meth:`record_directives` marks them settled on the way in.
        """
        query = (
            f"SELECT {_PENDING_SELECT} FROM playbook_directives "
            "WHERE settled = 0 AND status = 'pending' "
            f"AND action IN ({_ORDER_ACTION_PLACEHOLDERS})"
        )
        params: tuple[str, ...] = ORDER_ACTIONS
        if on_or_before is not None:
            query += " AND execution_date <= ?"
            params = (*ORDER_ACTIONS, on_or_before.isoformat())
        with closing(self._connect()) as conn:
            rows = conn.execute(query + " ORDER BY id ASC", params).fetchall()
        return [_row_to_pending(row) for row in rows]

    def read_judged_directives(self) -> list[JudgedDirectiveRow]:
        """Every judged buy and every judged sell but EMERGENCY's, newest id first.

        Read-only, one ``SELECT`` on a connection of its own (ADR-0051 B1); see
        :data:`_JUDGED_SELECT`.
        """
        buy, sell = ORDER_ACTIONS
        params = (buy, S2_FILL_ENTRY.status, *JUDGED_STATUSES, buy, sell, EMERGENCY_RULE_ID)
        with closing(self._connect()) as conn:
            rows = conn.execute(_JUDGED_SELECT, params).fetchall()
        return [JudgedDirectiveRow(*row) for row in rows]

    def claim_directive(self, directive_id: int, *, status: str, open_price: Decimal) -> bool:
        """Claim one log row for settlement; ``False`` when it was already taken.

        This is the replay guard. The claim is a single conditional ``UPDATE``
        (``settled = 0`` in the ``WHERE``), so two settlement runs over the same
        day cannot both reach the book: the second one changes no rows, gets
        ``False`` back and leaves the shares alone. The book is only touched
        after a successful claim, never before it.

        G1 (ADR-0035 Decision 6′, CEO #88): a buy may only fill a ``planned``
        batch. A batch is bought once in its life -- :meth:`ensure_batches`
        never resets one -- so a buy whose batch already left ``planned`` is
        not claimed at all, in the same ``UPDATE``, and nothing reaches the
        book. The condition is :data:`BATCH_LEFT_PLANNED_SQL`. That row stays
        unsettled; :meth:`batch_blocking_claim` tells it apart from a row
        someone else claimed (N172-T21).
        """
        with closing(self._connect()) as conn, conn:
            cursor = conn.execute(
                "UPDATE playbook_directives SET settled = 1, settled_at = ?, "
                "settled_open_price = ?, status = ? WHERE id = ? AND settled = 0 "
                f"AND (action <> 'buy' OR NOT {BATCH_LEFT_PLANNED_SQL})",
                (datetime.now(UTC).isoformat(), str(open_price), status, directive_id),
            )
            return cursor.rowcount == 1

    def batch_blocking_claim(self, directive_id: int) -> BatchStatus | None:
        """The batch status G1 refused a claim for, or ``None`` (N172-T21).

        Asked after :meth:`claim_directive` returned ``False``. A row is G1's
        when it is still unsettled, is a buy and its batch is no longer
        ``planned``; anything else -- ``settled = 1`` -- is a row another
        settlement claimed first. Neither can change afterwards: a claimed row
        is never unclaimed and a batch never returns to ``planned``.
        """
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT (SELECT batch.status FROM playbook_batches AS batch "
                "WHERE batch.symbol = playbook_directives.symbol "
                "AND batch.batch_no = playbook_directives.batch_no) "
                "FROM playbook_directives WHERE id = ? AND settled = 0 AND action = 'buy' "
                f"AND {BATCH_LEFT_PLANNED_SQL}",
                (directive_id,),
            ).fetchone()
        if row is None:
            return None
        status: BatchStatus = row[0]
        return status

    def settle(
        self,
        directive: Directive,
        *,
        fill_price: Decimal | None = None,
        directive_id: int | None = None,
    ) -> None:
        """Apply a settled line to the book: fills move shares, MISSED moves nothing.

        Called with the directive **after** :func:`app.playbook.engine.settle_directive`
        has stamped its status, so this method never re-decides the outcome.

        ``fill_price`` is the 開盤價 the line actually filled at; the batch cost
        and the cash movement are both taken from it, because that is the number
        the money moved at. Without one (a caller replaying a line by hand) the
        參考價 stands in, which is the only other price the line carries
        (:func:`_settle_price`).

        Cash moves here and nowhere else: a buy takes ``price × shares`` out of
        the pool and a sell puts it back, so 鐵律① reads a cash balance that has
        actually advanced rather than the opening figure forever.

        ADR-0034 C-B6: a buy that fills copies its log row's L4 stamp
        (``exit_stamped_on``, read by ``directive_id``) onto the batch as
        ``entry_before_exit_on``. Only a fill does: MISSED moves nothing and labels
        nothing, and a caller with no log row id (a line replayed by hand) has no
        stamp to copy. No mode is read here.

        ADR-0041 (N-177a): an S2 judged executed (:func:`is_s2_fill`) sells the
        whole symbol across its batches in :meth:`_settle_s2_fill` and leaves an
        audit row per batch in ``playbook_fill_moves``; it needs its log row id,
        so one without is refused before anything is written. Every line that
        moves shares or cash reads the book and writes it inside one
        ``BEGIN IMMEDIATE`` (N-177 修訂一 R-α), so two settlements running at once
        leave the shares, open／closed and cash of some serial order of the two.
        """
        if is_s2_fill(directive):
            if directive_id is None:
                raise ValueError("an S2 fill is booked against its log row; directive_id is None")
            self._settle_s2_fill(
                directive, price=_settle_price(directive, fill_price), directive_id=directive_id
            )
            self._mark_schedule(directive)
            return
        if directive.status == "missed" and directive.batch_no is not None:
            # CEO 裁決 E-2: a MISSED line moves no shares, but it is not free --
            # the retry counter is what the R3-aligned ceiling reads.
            self._count_missed(directive)
        if directive.status != "executed" or directive.batch_no is None:
            self._mark_schedule(directive)
            return
        self._settle_batch_line(
            directive, price=_settle_price(directive, fill_price), directive_id=directive_id
        )
        self._mark_schedule(directive)

    def _count_missed(self, directive: Directive) -> None:
        """Count one MISSED retry on the line's batch; no batch row, no write (E-2, C-B6)."""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "UPDATE playbook_batches SET missed_count = missed_count + 1, updated_at = ? "
                "WHERE symbol = ? AND batch_no = ?",
                (datetime.now(UTC).isoformat(), directive.symbol, directive.batch_no),
            )

    def _settle_batch_line(
        self, directive: Directive, *, price: Decimal, directive_id: int | None
    ) -> None:
        """Book one executed per-batch buy or sell under a single write lock (修訂一 1.3(2)).

        On one connection: ``BEGIN IMMEDIATE``, the batch read, for a buy the L4
        stamp read, the batch UPDATE of this branch's columns only, the cash
        read-modify-write, ``COMMIT``. The values written are the ones the
        wholesale rewrite wrote before, computed from what was read under the
        lock. No batch row: nothing is written. No other connection is opened
        while the lock is held; errors follow :meth:`commit_evaluation` (C-11).
        """
        assert directive.batch_no is not None
        moment = datetime.now(UTC).isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                batch = _read_batch(conn, directive.symbol, directive.batch_no)
                if batch is not None and directive.action == "buy":
                    stamp = None if directive_id is None else _read_exit_stamp(conn, directive_id)
                    conn.execute(
                        "UPDATE playbook_batches SET status = ?, entry_date = ?, cost = ?, "
                        "shares = ?, remaining_shares = ?, peak_close = ?, "
                        "entry_before_exit_on = ?, updated_at = ? "
                        "WHERE symbol = ? AND batch_no = ?",
                        (
                            "open",
                            _iso(directive.execution_date),
                            _text(price),
                            directive.shares,
                            directive.shares,
                            _text(price),
                            _iso(batch.entry_before_exit_on if stamp is None else stamp),
                            moment,
                            directive.symbol,
                            directive.batch_no,
                        ),
                    )
                    _add_cash(conn, -(price * Decimal(directive.shares)))
                elif batch is not None and directive.action == "sell":
                    moved = min(batch.remaining_shares, directive.shares)
                    remaining = max(0, batch.remaining_shares - directive.shares)
                    p1_done, p2_done = batch.p1_done, batch.p2_done
                    trailing_active, p3_last_date = batch.trailing_active, batch.p3_last_date
                    if directive.rule_id == "P1":
                        p1_done = True
                    elif directive.rule_id == "P2":
                        p2_done = True
                        trailing_active = True
                    elif directive.rule_id == "P3":
                        p3_last_date = directive.data_date
                    conn.execute(
                        "UPDATE playbook_batches SET remaining_shares = ?, status = ?, "
                        "p1_done = ?, p2_done = ?, trailing_active = ?, p3_last_date = ?, "
                        "updated_at = ? WHERE symbol = ? AND batch_no = ?",
                        (
                            remaining,
                            "closed" if remaining == 0 else "open",
                            int(p1_done),
                            int(p2_done),
                            int(trailing_active),
                            _iso(p3_last_date),
                            moment,
                            directive.symbol,
                            directive.batch_no,
                        ),
                    )
                    _add_cash(conn, price * Decimal(moved))
                conn.execute("COMMIT")
            except BaseException:
                # SQLite may already have rolled back on its own (a full disk,
                # say); a second ROLLBACK would then replace the real error.
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def _settle_s2_fill(self, directive: Directive, *, price: Decimal, directive_id: int) -> None:
        """Book one S2 fill across the symbol's batches under a single write lock.

        ADR-0041 / N177-C5～C8, on one connection like :meth:`commit_evaluation`:

        1. ``BEGIN IMMEDIATE``.
        2. The eligible batches (:data:`S2_ELIGIBLE_BATCH_SQL`, the engine's
           均成本 set), oldest ``batch_no`` first.
        3. ``directive.shares`` is taken from them in that order, each batch
           losing ``min(remaining, left)``; one left with none is closed. Only
           ``remaining_shares``, ``status`` and ``updated_at`` are written.
        4. Cash rises by ``price × Σmoved``, only when Σmoved > 0.
        5. One ``playbook_fill_moves`` row per batch moved, or exactly one
           zero-move row (``batch_no`` NULL) when none was.
        6. ``COMMIT``; on any error roll back if SQLite has not already and
           raise unchanged (C-11). Nothing else runs while the lock is held.
        """
        moment = datetime.now(UTC).isoformat()
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                eligible = conn.execute(
                    "SELECT b.batch_no, b.remaining_shares FROM playbook_batches AS b "
                    f"WHERE b.symbol = ? AND {S2_ELIGIBLE_BATCH_SQL} ORDER BY b.batch_no ASC",
                    (directive.symbol,),
                ).fetchall()
                left = directive.shares
                moves: list[tuple[int | None, int]] = []
                for batch_no, remaining in eligible:
                    if left <= 0:
                        break
                    moved = min(int(remaining), left)
                    left -= moved
                    after = int(remaining) - moved
                    conn.execute(
                        "UPDATE playbook_batches SET remaining_shares = ?, status = ?, "
                        "updated_at = ? WHERE symbol = ? AND batch_no = ?",
                        (
                            after,
                            "closed" if after == 0 else "open",
                            moment,
                            directive.symbol,
                            int(batch_no),
                        ),
                    )
                    moves.append((int(batch_no), moved))
                total = sum(moved for _, moved in moves)
                if total > 0:
                    _add_cash(conn, price * Decimal(total))
                for batch_no, moved in moves or [(None, 0)]:
                    conn.execute(
                        f"INSERT INTO {FILL_MOVES_TABLE} "
                        "(directive_id, symbol, batch_no, shares_moved, price, source, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            directive_id,
                            directive.symbol,
                            batch_no,
                            moved,
                            str(price),
                            FILL_MOVE_SOURCE_SETTLE,
                            moment,
                        ),
                    )
                conn.execute("COMMIT")
            except BaseException:
                # SQLite may already have rolled back on its own (a full disk,
                # say); a second ROLLBACK would then replace the real error.
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def _exit_stamp(self, directive_id: int) -> date | None:
        """The L4 stamp of one log row, ``None`` when it has none (ADR-0034 C-B6)."""
        with closing(self._connect()) as conn:
            return _read_exit_stamp(conn, directive_id)

    def _mark_schedule(self, directive: Directive) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "UPDATE playbook_schedule SET status = ?, updated_at = ? "
                "WHERE symbol = ? AND scheduled_date = ? AND rule_id = ? "
                "AND (batch_no IS ? OR batch_no = ?)",
                (
                    directive.status,
                    datetime.now(UTC).isoformat(),
                    directive.symbol,
                    directive.execution_date.isoformat(),
                    directive.rule_id,
                    directive.batch_no,
                    directive.batch_no,
                ),
            )

    def list_schedule(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM playbook_schedule ORDER BY id ASC").fetchall()
        return [dict(row) for row in rows]
