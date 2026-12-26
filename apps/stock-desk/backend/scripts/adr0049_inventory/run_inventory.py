"""ADR-0049 D9 pre-deployment inventory of the in-flight buy lines (PR-0).

Run on the CEO's machine against a **copy** of the stock-desk DB, before the cash floor
starts reserving cash for in-flight buys (see ``README.md`` next to this file)::

    python scripts/adr0049_inventory/run_inventory.py <path to the DB copy>            # developers
    python scripts/adr0049_inventory/run_inventory.py <path to the DB copy> --result   # the CEO

The first form prints the raw items, the second only the text of ``result_text.py``.

Contract:

* standard library only; no app import, no network, no environment file;
* the production database is refused before anything is opened (:func:`refusal`);
* the copy is opened with ``mode=ro`` (plus ``immutable=1`` when it has no ``-wal``) and
  ``PRAGMA query_only``, and is read inside one transaction;
* prints aggregates only (raw form: one ``<key>\\t<value>`` per line): never a symbol, a
  batch number, a path, the cash balance, or any exception text;
* fails closed: a value the app itself could not read makes the whole run print one
  ``INVENTORY\\tERROR\\t<code>`` line (or the "did not complete" sentence) and exit non-zero.
  A partial inventory is never printed.

The rules are restated here on purpose, because the tool must not import the app: D1 is
:func:`classify`, D2 is :func:`worst_fill_price` and D3 is :func:`estimate_first_budget`.
``tests/test_adr0049_inventory.py`` pins them to the ADR's worked examples.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import Final

BACKEND_DIR: Final = Path(__file__).resolve().parents[2]
if not __package__:  # started by file path: the ``scripts`` package is not importable yet
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.adr0049_inventory.result_text import NOT_COMPLETED_TEXT, result_text  # noqa: E402

SCHEMA_TAG: Final = "adr0049-d9/1"

#: The app's default file name (``app.data.cache.DEFAULT_DB_PATH``) and its override.
PRODUCTION_DB_NAME: Final = "stock-desk.db"
DB_PATH_ENV_VAR: Final = "STOCK_DESK_DB_PATH"

#: ADR-0049 D2: a constant, never ``slippage_band_pct``, so a narrower band the user
#: confirms cannot loosen the reservation.
RESERVE_PRICE_FLOOR_RATIO: Final = Decimal("1.02")

#: ``RuleParams.cash_floor_ratio``: used when no parameter row is in force.
DEFAULT_CASH_FLOOR_RATIO: Final = Decimal("0.30")
#: ``app.playbook.service``: how far back, and in which market, the app looks for a close.
LOOKBACK_DAYS: Final = 180
PLAYBOOK_MARKET: Final = "TW"

BATCH_STATUSES: Final = frozenset({"planned", "open", "closed", "skipped"})
CLASSES: Final = ("A", "B", "C", "D")

EXIT_OK: Final = 0
EXIT_ERROR: Final = 1
EXIT_USAGE: Final = 2
EXIT_REFUSED: Final = 3

USAGE: Final = "usage: run_inventory.py <path to a COPY of the DB> [--as-of YYYY-MM-DD | --result]"
RESULT_FLAG: Final = "--result"
NOT_AVAILABLE: Final = "NA"

#: Enough digits for every product and sum here to be exact, whatever the stored prices
#: look like, so the add-up check never trips over a rounding of its own.
EXACT_PRECISION: Final = 200

#: What the B0 estimate takes for granted. Always printed with it.
ASSUMPTIONS: Final = (
    "B0 is an ESTIMATE from cached data, not what the first evaluation will report",
    "no due line is settled first; the app settles lines whose opening price is available",
    "holdings use the latest cached TW close of the last 180 days, then peak_close, then cost;"
    " newer closes fetched by the app will change B0",
    "the rule parameters in force on as_of are used; a missing cash entry counts as 0",
    "as_of is the UTC date unless --as-of is given, the same clock the app uses",
)


class InventoryError(Exception):
    """The inventory cannot be completed; ``code`` is the only detail ever printed."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


# --- pure rules (ADR-0049 D1, D2, D3) ---------------------------------------------------


@dataclass(frozen=True)
class BuyLine:
    """One candidate row of the reservation set P."""

    batch_no: int | None
    shares: int
    execution_date: date
    reference_price: Decimal | None
    limit_low: Decimal | None
    limit_high: Decimal | None
    settled: bool
    #: Status of the batch the line points at; ``None`` when there is no such batch row.
    batch_status: str | None


@dataclass(frozen=True)
class Holding:
    """One open batch with shares left, and the three prices Q-2 (option 1) may value it at."""

    shares: int
    cached_close: Decimal | None
    peak_close: Decimal | None
    cost: Decimal | None


@dataclass(frozen=True)
class BudgetEstimate:
    """D3 for the first evaluation. ``b0`` is ``None`` when it cannot be computed."""

    b0: Decimal | None
    #: Every reason B would be 0, in the fixed order of RC-2006; empty when buys may go on.
    reasons: tuple[str, ...]


def classify(line: BuyLine, *, as_of: date) -> str | None:
    """D1: the class of a candidate row, or ``None`` when it is already on the book."""
    if line.settled:
        return None if line.batch_status in ("open", "closed") else "D"
    if line.batch_status in ("open", "closed", "skipped"):
        return "C"
    return "A" if line.execution_date > as_of else "B"


def worst_fill_price(
    *, limit_low: Decimal | None, limit_high: Decimal | None, reference_price: Decimal | None
) -> Decimal | None:
    """D2: the highest price a line can fill at; ``None`` means there is no upper bound.

    A line missing either end of its band is always judged executed, at any price.
    """
    if limit_low is None or limit_high is None:
        return None
    if reference_price is None:
        return limit_high
    return max(limit_high, reference_price * RESERVE_PRICE_FLOOR_RATIO)


def holding_price(holding: Holding) -> tuple[str, Decimal | None]:
    """D3 with the CEO's Q-2 answer: cached close, else ``peak_close``, else ``cost``."""
    if holding.cached_close is not None:
        return "cached_close", holding.cached_close
    if holding.peak_close is not None:
        return "peak_close", holding.peak_close
    if holding.cost is not None:
        return "cost", holding.cost
    return "unpriced", None


def estimate_first_budget(
    *,
    cash: Decimal,
    holdings: Sequence[Holding],
    lines: Sequence[BuyLine],
    cash_floor_ratio: Decimal,
) -> BudgetEstimate:
    """D3: ``B0 = C - f x T - R`` and every reason B would be 0. ``lines`` is the set P."""
    values = [(holding.shares, holding_price(holding)[1]) for holding in holdings]
    reserves = [reserve_of(line) for line in lines]
    total: Decimal | None = None
    if all(price is not None for _, price in values):
        total = cash + sum((shares * price for shares, price in values if price), Decimal(0))
    reserved: Decimal | None = None
    if all(amount is not None for amount in reserves):
        reserved = sum((amount for amount in reserves if amount), Decimal(0))

    b0 = None
    if total is not None and reserved is not None:
        b0 = cash - cash_floor_ratio * total - reserved
    reasons = []
    if cash < 0:
        reasons.append("cash_negative")
    if total is not None and total <= 0:
        reasons.append("total_assets_not_positive")
    if total is None:
        reasons.append("holding_unpriced")
    if reserved is None:
        reasons.append("reserve_unbounded")
    if b0 is not None and b0 <= 0 and total is not None and total > 0:
        reasons.append("nothing_left_after_reserve")
    return BudgetEstimate(b0=b0, reasons=tuple(reasons))


def reserve_of(line: BuyLine) -> Decimal | None:
    """``shares x u`` of one line; ``None`` when ``u`` has no upper bound."""
    price = worst_fill_price(
        limit_low=line.limit_low, limit_high=line.limit_high, reference_price=line.reference_price
    )
    return None if price is None else price * line.shares


# --- opening the copy --------------------------------------------------------------------


def _same_file(left: Path, right: Path) -> bool:
    try:
        return left.resolve() == right.resolve() or left.samefile(right)
    except OSError:  # one of the two does not exist
        return False


def refusal(db_path: Path, *, backend_dir: Path, cwd: Path, env: Mapping[str, str]) -> str | None:
    """Why ``db_path`` may not be opened, or ``None``. Opens nothing.

    Refused: any file still called ``stock-desk.db`` (wherever it is, so another checkout's
    database is covered too), anything inside a default ``data`` folder, and the file
    ``STOCK_DESK_DB_PATH`` names -- through symlinks and hard links as well. A relative
    value is also looked up from ``backend_dir``, where the app itself is started.
    """
    path = cwd / db_path
    resolved = path.resolve()
    if PRODUCTION_DB_NAME in (path.name.casefold(), resolved.name.casefold()):
        return "production_file_name"
    folders = (backend_dir / "data", cwd / "data")
    if any(resolved.is_relative_to(folder.resolve()) for folder in folders):
        return "production_folder"
    configured = env.get(DB_PATH_ENV_VAR)
    candidates = [folder / PRODUCTION_DB_NAME for folder in folders]
    if configured:
        candidates += [folder / configured for folder in (cwd, backend_dir)]
    if any(_same_file(path, candidate) for candidate in candidates):
        return "production_file"
    return None


def _wal_of(path: Path) -> Path:
    return path.with_name(f"{path.name}-wal")


def read_only_uri(db_path: Path) -> str:
    """The read-only URI of the copy: ``mode=ro``, plus ``immutable=1`` without a ``-wal``.

    A plain ``mode=ro`` connection to a WAL database creates side files when they are
    absent; ``immutable=1`` avoids that but ignores a WAL, so it is used only without one.
    """
    path = db_path.resolve()
    immutable = "" if _wal_of(path).exists() else "&immutable=1"
    return f"{path.as_uri()}?mode=ro{immutable}"


def connect_read_only(db_path: Path) -> sqlite3.Connection:
    """Open the copy so that every write fails and a missing file is never created."""
    path = db_path.resolve()
    if not path.is_file():
        raise InventoryError("copy_not_found")
    if not _wal_of(path).exists() and _wal_of(path.with_name(PRODUCTION_DB_NAME)).exists():
        # The copy was renamed but its WAL was not: rows only in the WAL would be missed.
        raise InventoryError("wal_not_renamed")
    # Autocommit, so the one BEGIN in ``take_inventory`` is the only transaction control.
    conn = sqlite3.connect(read_only_uri(path), uri=True, isolation_level=None)
    try:
        conn.execute("PRAGMA query_only=ON")
    except sqlite3.Error:
        conn.close()
        raise
    return conn


# --- reading -----------------------------------------------------------------------------


def _bad_value() -> InventoryError:
    return InventoryError("unexpected_value")


def _money(value: object) -> Decimal | None:
    """A stored amount; ``None`` stays ``None``, anything not a finite number is an error."""
    if value is None:
        return None
    if type(value) not in (str, int, float):
        raise _bad_value()
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise _bad_value() from None
    if not amount.is_finite():
        raise _bad_value()
    return amount


def _price(value: object) -> Decimal | None:
    price = _money(value)
    if price is not None and price < 0:
        raise _bad_value()
    return price


def _integer(value: object) -> int:
    if type(value) is not int:
        raise _bad_value()
    return value


def _day(value: object) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise _bad_value() from None


def _batch_status(value: object) -> str:
    if value not in BATCH_STATUSES:
        raise _bad_value()
    return str(value)


def _read_lines(conn: sqlite3.Connection) -> list[BuyLine]:
    """D1's candidate rows. No condition on dates, ids, rule ids or versions, by design."""
    rows = conn.execute(
        "SELECT d.batch_no, d.shares, d.execution_date, d.reference_price, d.limit_low, "
        "d.limit_high, d.settled, b.symbol IS NOT NULL, b.status "
        "FROM playbook_directives AS d LEFT JOIN playbook_batches AS b "
        "ON b.symbol = d.symbol AND b.batch_no = d.batch_no "
        "WHERE d.action = 'buy' AND (d.settled = 0 OR d.status = 'executed')"
    ).fetchall()
    lines = []
    for batch_no, shares, on, reference, low, high, settled, has_batch, status in rows:
        if _integer(shares) < 0 or _integer(settled) not in (0, 1):
            raise _bad_value()
        lines.append(
            BuyLine(
                batch_no=None if batch_no is None else _integer(batch_no),
                shares=shares,
                execution_date=_day(on),
                reference_price=_price(reference),
                limit_low=_price(low),
                limit_high=_price(high),
                settled=settled == 1,
                batch_status=_batch_status(status) if has_batch else None,
            )
        )
    return lines


def _read_holdings(conn: sqlite3.Connection, *, as_of: date) -> list[Holding]:
    rows = conn.execute(
        "SELECT symbol, status, remaining_shares, peak_close, cost FROM playbook_batches"
    ).fetchall()
    holdings = []
    for symbol, status, remaining, peak_close, cost in rows:
        if _batch_status(status) != "open" or _integer(remaining) <= 0:
            continue
        close = conn.execute(
            "SELECT close FROM price_bars_cache WHERE symbol = ? AND market = ? "
            "AND trade_date BETWEEN ? AND ? ORDER BY trade_date DESC LIMIT 1",
            (
                symbol,
                PLAYBOOK_MARKET,
                (as_of - timedelta(days=LOOKBACK_DAYS)).isoformat(),
                as_of.isoformat(),
            ),
        ).fetchone()
        holdings.append(
            Holding(
                shares=remaining,
                cached_close=None if close is None else _price(close[0]),
                peak_close=_price(peak_close),
                cost=_price(cost),
            )
        )
    return holdings


def _read_cash(conn: sqlite3.Connection) -> Decimal:
    row = conn.execute("SELECT value FROM playbook_state WHERE key = 'cash'").fetchone()
    cash = Decimal(0) if row is None else _money(row[0])
    if cash is None:
        raise _bad_value()
    return cash


def _read_cash_floor_ratio(conn: sqlite3.Connection, *, as_of: date) -> Decimal:
    """``cash_floor_ratio`` of the row ``PlaybookStore.active_params`` would pick."""
    row = conn.execute(
        "SELECT payload FROM playbook_rule_params WHERE effective_date <= ? "
        "ORDER BY effective_date DESC, version DESC LIMIT 1",
        (as_of.isoformat(),),
    ).fetchone()
    if row is None:
        return DEFAULT_CASH_FLOOR_RATIO
    try:
        payload = json.loads(str(row[0]))
    except ValueError:
        raise _bad_value() from None
    if not isinstance(payload, dict):
        raise _bad_value()
    if "cash_floor_ratio" not in payload:
        return DEFAULT_CASH_FLOOR_RATIO
    ratio = _money(payload["cash_floor_ratio"])
    if ratio is None:
        raise _bad_value()
    return ratio


# --- output ------------------------------------------------------------------------------


def _up(amount: Decimal) -> str:
    """A reservation in whole dollars, rounded up (RC-2007 point 4)."""
    return str(int(amount.to_integral_value(rounding=ROUND_CEILING)))


def _down(amount: Decimal) -> str:
    """An amount still available in whole dollars, rounded towards minus infinity."""
    return str(int(amount.to_integral_value(rounding=ROUND_FLOOR)))


@dataclass(frozen=True)
class Tally:
    """One group of lines, before any rounding."""

    count: int
    #: Lines with an upper bound only.
    reserve: Decimal
    unbounded: int


def tally(lines: Sequence[BuyLine]) -> Tally:
    amounts = [reserve_of(line) for line in lines]
    bounded = [amount for amount in amounts if amount is not None]
    return Tally(
        count=len(lines),
        reserve=sum(bounded, Decimal(0)),
        unbounded=len(amounts) - len(bounded),
    )


def adds_up(parts: Sequence[Tally], total: Tally) -> bool:
    """Whether the parts are exactly the total. Printed amounts may still differ by up to
    3 dollars, because each one is rounded up on its own."""
    return total == Tally(
        count=sum(part.count for part in parts),
        reserve=sum((part.reserve for part in parts), Decimal(0)),
        unbounded=sum(part.unbounded for part in parts),
    )


def _line_items(classified: Sequence[tuple[str, BuyLine]]) -> list[tuple[str, str]]:
    """Counts and reservations per class, then the band gaps (RC-1982, RC-2010)."""
    lines = [line for _, line in classified]
    classes = [tally([line for cls, line in classified if cls == label]) for label in CLASSES]
    total = tally(lines)
    items: list[tuple[str, str]] = []
    names = [*(f"class_{label}" for label in CLASSES), "total"]
    for name, group in zip(names, [*classes, total], strict=True):
        items += [
            (f"{name}_count", str(group.count)),
            (f"{name}_reserve_bounded_lines", _up(group.reserve)),
            (f"{name}_unbounded_count", str(group.unbounded)),
        ]
    low_missing = [line.limit_low is None for line in lines]
    high_missing = [line.limit_high is None for line in lines]
    gaps = list(zip(low_missing, high_missing, strict=True))
    no_reference = sum(
        gap == (False, False) and line.reference_price is None
        for gap, line in zip(gaps, lines, strict=True)
    )
    return [
        *items,
        ("consistency_ok", str(int(adds_up(classes, total)))),
        ("band_only_limit_low_missing", str(gaps.count((True, False)))),
        ("band_only_limit_high_missing", str(gaps.count((False, True)))),
        ("band_both_missing", str(gaps.count((True, True)))),
        ("band_complete_reference_missing", str(no_reference)),
        ("batch_no_null_count", str(sum(line.batch_no is None for line in lines))),
    ]


def take_inventory(conn: sqlite3.Connection, *, as_of: date) -> list[tuple[str, str]]:
    """Every output item, read in one transaction so all of them describe one state."""
    conn.execute("BEGIN")
    candidates = _read_lines(conn)
    holdings = _read_holdings(conn, as_of=as_of)
    cash = _read_cash(conn)
    ratio = _read_cash_floor_ratio(conn, as_of=as_of)
    conn.execute("ROLLBACK")

    classified = [
        (label, line) for line in candidates if (label := classify(line, as_of=as_of)) is not None
    ]
    with localcontext(prec=EXACT_PRECISION):
        line_items = _line_items(classified)
        estimate = estimate_first_budget(
            cash=cash,
            holdings=holdings,
            lines=[line for _, line in classified],
            cash_floor_ratio=ratio,
        )
        first_budget = NOT_AVAILABLE if estimate.b0 is None else _down(estimate.b0)
    priced_by = [holding_price(holding)[0] for holding in holdings]
    return [
        ("INVENTORY", SCHEMA_TAG),
        ("as_of", as_of.isoformat()),
        *line_items,
        ("ESTIMATE_cash_floor_ratio", format(ratio, "f")),
        ("ESTIMATE_B0", first_budget),
        ("ESTIMATE_buys_paused", str(int(bool(estimate.reasons)))),
        ("ESTIMATE_pause_reasons", ",".join(estimate.reasons) or "none"),
        *(
            (f"ESTIMATE_holdings_by_{name}", str(priced_by.count(name)))
            for name in ("cached_close", "peak_close", "cost", "unpriced")
        ),
        *(("ASSUMPTION", text) for text in ASSUMPTIONS),
    ]


def _parse_args(args: Sequence[str]) -> tuple[Path, date] | None:
    """By hand rather than argparse, whose error messages echo the arguments (a path)."""
    if len(args) == 1 and args[0] and not args[0].startswith("-"):
        return Path(args[0]), datetime.now(UTC).date()
    if len(args) == 3 and args[1] == "--as-of" and args[0] and not args[0].startswith("-"):
        try:
            return Path(args[0]), date.fromisoformat(args[2])
        except ValueError:
            return None
    return None


def _inspect(db_path: Path, *, as_of: date) -> list[tuple[str, str]] | tuple[int, str]:
    """The inventory items, or the exit code and the one line that says why there are none."""
    try:
        refused = refusal(db_path, backend_dir=BACKEND_DIR, cwd=Path.cwd(), env=os.environ)
        if refused is not None:
            return EXIT_REFUSED, f"INVENTORY\tREFUSED\t{refused}"
        with closing(connect_read_only(db_path)) as conn:
            return take_inventory(conn, as_of=as_of)
    except InventoryError as exc:
        return EXIT_ERROR, f"INVENTORY\tERROR\t{exc.code}"
    except sqlite3.Error:
        return EXIT_ERROR, "INVENTORY\tERROR\tdatabase_unreadable"
    except Exception:  # deliberate catch-all: never echo a detail, a path or a traceback
        return EXIT_ERROR, "INVENTORY\tERROR\tunexpected"


def _local_today() -> date:
    return datetime.now().astimezone().date()


def _main_result(args: Sequence[str]) -> int:
    """Print the CEO's text and nothing else; every failure is the same single sentence."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        # A redirected Windows stdout may not be able to encode Chinese.
        sys.stdout.reconfigure(encoding="utf-8")
    parsed = _parse_args(args) if len(args) == 1 else None
    if parsed is None:
        print(NOT_COMPLETED_TEXT)
        return EXIT_USAGE
    outcome = _inspect(parsed[0], as_of=parsed[1])
    if isinstance(outcome, tuple):
        print(NOT_COMPLETED_TEXT)
        return outcome[0]
    text = result_text(outcome, inventory_date=_local_today())
    print(text)
    return EXIT_ERROR if text == NOT_COMPLETED_TEXT else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if RESULT_FLAG in args:
        args.remove(RESULT_FLAG)
        return _main_result(args)
    parsed = _parse_args(args)
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return EXIT_USAGE
    outcome = _inspect(parsed[0], as_of=parsed[1])
    if isinstance(outcome, tuple):
        print(outcome[1])
        return outcome[0]
    for key, value in outcome:
        print(f"{key}\t{value}")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
