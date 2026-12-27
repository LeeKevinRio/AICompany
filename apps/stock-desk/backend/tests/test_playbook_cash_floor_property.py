"""ADR-0049 T-12: the cash floor holds at every single commit of a random history.

Each seed drives one file database through evaluations (refreshes and interleaved
commits included), settlements, late and missing bars, and the damaged rows an
older release may have left. After every commit the assertions of the ADR are
checked with this module's own arithmetic, over rows read back with plain SQL --
nothing here calls the code under test to know what it should have said. There is
no tolerance term.
"""

from __future__ import annotations

import random
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.data.interface import PriceBar
from app.playbook.engine import settle_directive
from app.playbook.models import BatchState, Directive, PlaybookEvaluation
from app.playbook.store import EvaluationCommit
from tests.api_helpers import recent_bars
from tests.cash_floor_helpers import insert_buy
from tests.same_day_helpers import (
    SERIES_END,
    Desk,
    buy_line,
    commit_of,
    evaluation_of,
    open_desk,
)

SEEDS = 320
CHUNKS = 8
SYMBOLS = ("1101", "2303", "2330")
START = date(2026, 7, 27)

#: Every class the ADR names; each must occur at least once over all the seeds.
REQUIRED = (
    "buys written",
    "buys written next to a reservation",
    "buy reduced",
    "refresh",
    "interleaved commit",
    "settlement",
    "late bars",
    "data gap",
    "only limit_low missing",
    "only limit_high missing",
    "both limits missing",
    "G1 refused row",
    "claimed but not booked row",
    "skipped batch with a row",
    "new buy without a reference price",
    "cash negative",
    "assets not positive",
    "holding unvalued",
    "rules changed",
    "insufficient after reserve",
)


@dataclass
class World:
    """One seed's desk, its series and what has happened to it so far."""

    rng: random.Random
    desk: Desk
    series: dict[str, list[PriceBar]]
    day: date = START
    seen: Counter[str] = field(default_factory=Counter)
    #: Runs once between an evaluation and its commit.
    between: Callable[[], None] | None = None

    @property
    def path(self) -> Path:
        return self.desk.store.db_path


def _ceiling(line: Directive) -> Decimal | None:
    """D2, written out again."""
    if line.limit_low is None or line.limit_high is None:
        return None
    if line.reference_price is None:
        return line.limit_high
    return max(line.limit_high, line.reference_price * Decimal("1.02"))


def _reserved_ids(path: Path) -> set[int]:
    """D1, written out again over plain SQL."""
    with closing(sqlite3.connect(path)) as conn:
        statuses = {
            (symbol, batch_no): status
            for symbol, batch_no, status in conn.execute(
                "SELECT symbol, batch_no, status FROM playbook_batches"
            )
        }
        rows = conn.execute(
            "SELECT id, symbol, batch_no, settled, status FROM playbook_directives "
            "WHERE action = 'buy'"
        ).fetchall()
    return {
        row_id
        for row_id, symbol, batch_no, settled, status in rows
        if not settled
        or (status == "executed" and statuses.get((symbol, batch_no)) not in ("open", "closed"))
    }


def _cash(path: Path) -> Decimal:
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT value FROM playbook_state WHERE key = 'cash'").fetchone()
    return Decimal(row[0])


def _check(
    world: World,
    evaluation: PlaybookEvaluation,
    commit: EvaluationCommit,
    *,
    cash: Decimal,
    reserved_ids: set[int],
) -> None:
    state = commit.cash_floor
    assert state is not None
    floor = evaluation.params.cash_floor_ratio
    new = [line for line in commit.written if line.action == "buy"]
    assert state.cash == cash
    assert {item.directive_id for item in state.reserved} == reserved_ids
    ceilings = [_ceiling(item.directive) for item in state.reserved]
    assert [item.worst_price for item in state.reserved] == ceilings

    # Assertion two: each of these stops every buy, and says so.
    stops = {
        "cash_negative": cash < 0,
        "total_assets_not_positive": state.total_assets is not None and state.total_assets <= 0,
        "holding_unvalued": bool(state.unvalued_symbols),
        "reserve_unbounded": None in ceilings,
    }
    for reason, holds in stops.items():
        assert (reason in state.reasons) is holds
    if state.reasons:
        assert new == []
    world.seen.update(
        {
            "cash negative": stops["cash_negative"],
            "assets not positive": stops["total_assets_not_positive"],
            "holding unvalued": stops["holding_unvalued"],
            "rules changed": "rules_changed" in state.reasons,
            "insufficient after reserve": "insufficient_after_reserve" in state.reasons,
            "buy reduced": any(item.outcome == "reduced" for item in state.allocations),
            "new buy without a reference price": any(
                item.outcome == "no_reference_price" for item in state.allocations
            ),
            "G1 refused row": any(item.reserve_class == "C" for item in state.reserved),
            "claimed but not booked row": any(item.reserve_class == "D" for item in state.reserved),
        }
    )
    if not new:
        return
    world.seen["buys written"] += 1
    world.seen["buys written next to a reservation"] += bool(state.reserved)
    assert state.total_assets is not None
    least = floor * state.total_assets

    # Assertion one.
    lines = [*(item.directive for item in state.reserved), *new]
    worst: list[tuple[Directive, Decimal]] = []
    for line in lines:
        ceiling = _ceiling(line)
        assert ceiling is not None
        worst.append((line, ceiling))
    assert cash - sum((price * line.shares for line, price in worst), Decimal(0)) >= least

    # Assertion three: simulated fills, on the book and at the broker.
    for draw in (lambda price, _: price, lambda _, around: _near(world.rng, around)):
        book, broker = cash, cash
        for line, price in worst:
            around = line.reference_price or line.limit_high
            assert around is not None and line.limit_high is not None
            opening = draw(price, around)
            if settle_directive(line, open_price=opening).status == "executed":
                book -= opening * line.shares
            if opening <= line.limit_high:
                broker -= opening * line.shares
        assert book >= least
        assert broker >= least


def _near(rng: random.Random, around: Decimal) -> Decimal:
    return (around * Decimal(rng.randint(500, 1500)) / 1000).quantize(Decimal("0.01"))


def _watch(world: World, desk: Desk) -> None:
    """Check every commit of ``desk`` against the rows as they were just before it."""
    real = desk.store.commit_evaluation

    def checked(evaluation: PlaybookEvaluation, **kwargs: Any) -> EvaluationCommit:
        between, world.between = world.between, None
        if between is not None:
            between()
        cash, reserved = _cash(world.path), _reserved_ids(world.path)
        commit = real(evaluation, **kwargs)
        _check(world, evaluation, commit, cash=cash, reserved_ids=reserved)
        return commit

    desk.store.commit_evaluation = checked  # type: ignore[method-assign]


def _publish(world: World, desk: Desk) -> None:
    """This run's data: some symbols have no bar at all, some miss their last ones."""
    for symbol in SYMBOLS:
        roll = world.rng.random()
        full = world.series[symbol]
        if roll < 0.15:
            desk.prices.seed(symbol, [])
            world.seen["data gap"] += 1
        elif roll < 0.35:
            last = world.day - timedelta(days=world.rng.randint(1, 3))
            desk.prices.seed(symbol, [bar for bar in full if bar.date <= last])
            world.seen["late bars"] += 1
        else:
            desk.prices.seed(symbol, full)


def _evaluate(world: World) -> None:
    _publish(world, world.desk)
    world.desk.service.evaluate_today(today=world.day)


def _refresh(world: World) -> None:
    _evaluate(world)
    _evaluate(world)
    world.seen["refresh"] += 1


def _interleave(world: World) -> None:
    """A second desk evaluates and commits between this one's evaluation and commit."""
    other = open_desk(world.path, symbols=SYMBOLS, seed=False)
    other.index.seed("^TWII", world.desk.index.bars["^TWII"])
    _watch(world, other)

    def commit_first() -> None:
        _publish(world, other)
        other.service.evaluate_today(today=world.day)
        world.seen["interleaved commit"] += 1

    world.between = commit_first
    _evaluate(world)


def _next_day(world: World) -> None:
    world.day += timedelta(days=world.rng.choice((1, 1, 2, 3)))


def _settle(world: World) -> None:
    _publish(world, world.desk)
    if world.desk.service.settle_pending(today=world.day).settled:
        world.seen["settlement"] += 1


def _change_rules(world: World) -> None:
    store = world.desk.store

    def change() -> None:
        ratio = Decimal(world.rng.choice(("0.10", "0.25", "0.40")))
        current = store.active_params(START)
        store.submit_rule_change(current.model_copy(update={"cash_floor_ratio": ratio}))

    world.between = change
    _evaluate(world)


def _move_cash(world: World) -> None:
    low, high = world.rng.choice(((-60_000, 0), (0, 5_000), (30_000, 200_000), (0, 1_500_000)))
    world.desk.store.set_cash(Decimal(world.rng.randint(low * 100, high * 100)) / 100)


def _damage(world: World) -> None:
    """A row or a batch no evaluation of today would leave behind."""
    rng, store = world.rng, world.desk.store
    symbol, batch_no = rng.choice(SYMBOLS), rng.randint(1, 3)
    kind = rng.choice(("low", "high", "both", "skipped", "opened", "claimed", "unvalued"))
    row: dict[str, Any] = {
        "symbol": symbol,
        "batch_no": rng.choice((batch_no, None)),
        "shares": rng.randint(1, 400),
        "execution_date": world.day + timedelta(days=rng.randint(-3, 1)),
    }
    if kind in ("low", "both"):
        row["low"] = None
    if kind in ("high", "both"):
        row["high"] = None
    if kind in ("low", "high", "both"):
        insert_buy(world.path, **row)
        world.seen[
            {
                "low": "only limit_low missing",
                "high": "only limit_high missing",
                "both": "both limits missing",
            }[kind]
        ] += 1
        return
    row["batch_no"] = batch_no
    if kind == "claimed":
        store.save_batch(BatchState(symbol=symbol, batch_no=batch_no, status="planned"))
        insert_buy(world.path, status="executed", settled=1, **row)
        return
    if kind == "skipped":
        store.save_batch(BatchState(symbol=symbol, batch_no=batch_no, status="skipped"))
        insert_buy(world.path, **row)
        world.seen["skipped batch with a row"] += 1
        return
    shares = rng.randint(1, 500)
    cost = None if kind == "unvalued" else Decimal(rng.randint(20, 300))
    store.save_batch(
        BatchState(
            # A symbol that never has a bar, so that only the cost can value it.
            symbol=symbol if kind == "opened" else "9999",
            batch_no=batch_no,
            status="open",
            cost=cost,
            peak_close=None,
            shares=shares,
            remaining_shares=shares,
        )
    )
    if kind == "opened":
        insert_buy(world.path, **row)


def _unpriced_candidate(world: World) -> None:
    """A commit whose planned buys include one without a 參考價."""
    store = world.desk.store
    lines = [
        buy_line(symbol="1101", data_date=world.day, execution_date=world.day),
        buy_line(symbol="2330", data_date=world.day, execution_date=world.day),
    ]
    lines[0] = lines[0].model_copy(update={"reference_price": None})
    evaluation = evaluation_of(
        store,
        lines,
        data_date=world.day,
        execution_date=world.day,
        params=store.active_params(world.day),
    )
    commit = commit_of(store, evaluation, as_of=world.day)
    assert not [line for line in commit.written if line.reference_price is None]


def _one_history(seed: int, tmp_path: Path) -> Counter[str]:
    rng = random.Random(seed)
    cash = Decimal(rng.choice((60_000, 100_000, 150_000, 400_000, 1_000_000)))
    desk = open_desk(tmp_path / f"{seed}.db", symbols=SYMBOLS, cash=cash)
    # The rule set must cover the whole range the histories walk through.
    series: dict[str, list[PriceBar]] = {}
    for symbol in SYMBOLS:
        price = rng.uniform(20, 300)
        closes: list[float] = []
        for _ in range(60):
            price *= rng.uniform(0.975, 1.03)
            closes.append(round(price, 2))
        series[symbol] = recent_bars(closes, symbol=symbol, end=SERIES_END + timedelta(days=14))
    desk.index.seed(
        "^TWII", recent_bars([20000.0] * 60, symbol="^TWII", end=SERIES_END + timedelta(days=14))
    )
    world = World(rng=rng, desk=desk, series=series)
    _watch(world, desk)
    steps: list[tuple[Callable[[World], None], int]] = [
        (_evaluate, 5),
        (_refresh, 3),
        (_interleave, 3),
        (_next_day, 6),
        (_settle, 2),
        (_move_cash, 1),
        (_unpriced_candidate, 1),
        # These end most of a history's buying, so they stay rare.
        (_damage, 1),
        (_change_rules, 1),
    ]
    for step in rng.choices([s for s, _ in steps], [w for _, w in steps], k=12):
        step(world)
    return world.seen


_COVERED: Counter[str] = Counter()
_DONE: set[int] = set()


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_t12_the_floor_holds_at_every_commit(tmp_path: Path, chunk: int) -> None:
    for seed in range(chunk, SEEDS, CHUNKS):
        _COVERED.update(_one_history(seed, tmp_path))
    _DONE.add(chunk)


def test_t12_every_class_the_adr_names_occurred(tmp_path: Path) -> None:
    """Runs the chunks this process has not run, so it also stands alone."""
    for chunk in sorted(set(range(CHUNKS)) - _DONE):
        for seed in range(chunk, SEEDS, CHUNKS):
            _COVERED.update(_one_history(seed, tmp_path))
        _DONE.add(chunk)
    assert {name: _COVERED[name] for name in REQUIRED if _COVERED[name] < 1} == {}
