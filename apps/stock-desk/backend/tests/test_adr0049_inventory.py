"""ADR-0049 D9 (PR-0): the read-only in-flight buy inventory (``scripts/adr0049_inventory``).

Every database is built under ``tmp_path``; no real one is ever touched. The tables come
from the app itself, so the tool's SQL is pinned to the real schema, while the tool must
not import the app (:func:`test_tool_is_standard_library_only_without_app_or_network`).
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections.abc import Sequence
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import get_args

import pytest

from app.data import cache
from app.playbook import service
from app.playbook.models import BatchStatus, RuleParams
from app.playbook.store import PlaybookStore
from scripts.adr0049_inventory import run_inventory as tool

RUNNER_PATH = Path(tool.__file__)
AS_OF = date(2026, 12, 26)
TODAY = "2026-12-26"
TOMORROW = "2026-12-27"
YESTERDAY = "2026-12-25"


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "copy.db"
    PlaybookStore(path)
    _exec(path, cache._CREATE_TABLE_SQL)
    return path


def _exec(path: Path, sql: str, params: Sequence[object] = ()) -> None:
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(sql, params)


def add_batch(
    path: Path,
    symbol: str,
    status: str,
    *,
    batch_no: int = 1,
    remaining: object = 0,
    peak: str | None = None,
    cost: str | None = None,
) -> None:
    _exec(
        path,
        "INSERT INTO playbook_batches (symbol, batch_no, status, remaining_shares, peak_close, "
        "cost, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'x')",
        (symbol, batch_no, status, remaining, peak, cost),
    )


def add_line(
    path: Path,
    symbol: str = "2330",
    *,
    batch_no: int | None = 1,
    action: str = "buy",
    shares: object = 666,
    on: str = TODAY,
    reference: str | None = "100",
    low: str | None = "98",
    high: str | None = "102",
    status: str = "pending",
    settled: int = 0,
) -> None:
    _exec(
        path,
        "INSERT INTO playbook_directives (created_at, rules_version, symbol, batch_no, action, "
        "shares, rule_id, rule_summary, data_date, execution_date, reference_price, limit_low, "
        "limit_high, data_status, source, status, settled) "
        "VALUES ('x', 1, ?, ?, ?, ?, 'R1', 'x', '2026-12-24', ?, ?, ?, ?, 'x', 'x', ?, ?)",
        (symbol, batch_no, action, shares, on, reference, low, high, status, settled),
    )


def add_close(path: Path, symbol: str, day: str, close: str, *, market: str = "TW") -> None:
    _exec(
        path,
        "INSERT INTO price_bars_cache VALUES (?, ?, ?, '1', '1', '1', ?, 1, 'TWD', 'x', 'x', 'x')",
        (symbol, market, day, close),
    )


def set_cash(path: Path, cash: str) -> None:
    _exec(path, "INSERT OR REPLACE INTO playbook_state (key, value) VALUES ('cash', ?)", (cash,))


def add_params(path: Path, version: int, effective: str, payload: str) -> None:
    _exec(
        path,
        "INSERT INTO playbook_rule_params (version, payload, submitted_at, effective_date, status)"
        " VALUES (?, ?, 'x', ?, 'active')",
        (version, payload, effective),
    )


def inventory(path: Path) -> dict[str, str]:
    with closing(tool.connect_read_only(path)) as conn:
        items = tool.take_inventory(conn, as_of=AS_OF)
    return {key: value for key, value in items if key != "ASSUMPTION"}


# --- D2: worst fill price ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("low", "high", "reference", "expected"),
    [
        ("98", "102", "100", "102"),  # the ADR's worked example
        ("99", "101", "100", "102.00"),  # T-23: a 1% band does not loosen the reservation
        ("95", "105", "100", "105"),  # a wider band is reserved in full
        ("98", "102", None, "102"),  # no reference price: the band's top is a valid bound
        (None, "102", "100", None),
        ("98", None, "100", None),
        (None, None, "100", None),
    ],
)
def test_worst_fill_price(
    low: str | None, high: str | None, reference: str | None, expected: str | None
) -> None:
    def amount(value: str | None) -> Decimal | None:
        return None if value is None else Decimal(value)

    price = tool.worst_fill_price(
        limit_low=amount(low), limit_high=amount(high), reference_price=amount(reference)
    )
    assert price == amount(expected)


def test_reserve_floor_ratio_is_the_adr_constant() -> None:
    assert tool.RESERVE_PRICE_FLOOR_RATIO == Decimal("1.02")


# --- D1: the four classes ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("settled", "status", "batch_status", "on", "expected"),
    [
        (0, "pending", "planned", TOMORROW, "A"),
        (0, "pending", None, TOMORROW, "A"),
        (0, "pending", "planned", TODAY, "B"),
        (0, "pending", "planned", YESTERDAY, "B"),
        (0, "pending", None, YESTERDAY, "B"),
        (0, "pending", "open", TOMORROW, "C"),  # C wins over A
        (0, "pending", "open", YESTERDAY, "C"),
        (0, "pending", "closed", YESTERDAY, "C"),
        (0, "pending", "skipped", YESTERDAY, "C"),
        (1, "executed", "planned", YESTERDAY, "D"),
        (1, "executed", "skipped", YESTERDAY, "D"),
        (1, "executed", None, YESTERDAY, "D"),
        (1, "executed", "open", YESTERDAY, None),  # already on the book
        (1, "executed", "closed", YESTERDAY, None),
        (1, "missed", "planned", YESTERDAY, None),  # released by its outcome
    ],
)
def test_classes(
    db: Path, settled: int, status: str, batch_status: str | None, on: str, expected: str | None
) -> None:
    if batch_status is not None:
        add_batch(db, "2330", batch_status)
    add_line(db, settled=settled, status=status, on=on)
    result = inventory(db)
    counts = {label: result[f"class_{label}_count"] for label in tool.CLASSES}
    assert counts == {label: str(int(label == expected)) for label in tool.CLASSES}
    assert result["total_count"] == str(int(expected is not None))
    assert result["total_reserve_bounded_lines"] == ("0" if expected is None else "67932")


def test_only_buys_are_reserved_and_the_batch_must_match_exactly(db: Path) -> None:
    add_batch(db, "2330", "open", batch_no=2)
    add_line(db, action="sell")
    add_line(db, action="defer", settled=1)
    add_line(db, batch_no=1)  # batch 2 being open says nothing about batch 1
    result = inventory(db)
    assert (result["total_count"], result["class_B_count"]) == ("1", "1")


def test_every_repeated_line_of_a_batch_is_reserved_and_classes_add_up(db: Path) -> None:
    add_batch(db, "2330", "planned")
    add_batch(db, "2317", "open")
    for on in (YESTERDAY, TODAY, TOMORROW):
        add_line(db, on=on)
    add_line(db, "2317")
    add_line(db, "1101", settled=1, status="executed")
    result = inventory(db)
    assert [result[f"class_{label}_count"] for label in tool.CLASSES] == ["1", "2", "1", "1"]
    reserves = [int(result[f"class_{label}_reserve_bounded_lines"]) for label in tool.CLASSES]
    assert sum(reserves) == int(result["total_reserve_bounded_lines"]) == 5 * 67932


# --- the classes add up to the total ------------------------------------------------------


def test_separate_rounding_of_the_classes_is_not_a_mismatch(db: Path) -> None:
    """Each class holds 0.34 of a dollar: shown as 1 + 1 + 1 + 1 against a total of 2."""
    add_batch(db, "2317", "open")
    add_line(db, on=TOMORROW)
    add_line(db)
    add_line(db, "2317")
    add_line(db, "1101", settled=1, status="executed")
    _exec(db, "UPDATE playbook_directives SET shares = 1, reference_price = '0.33'")
    _exec(db, "UPDATE playbook_directives SET limit_low = '0.32', limit_high = '0.34'")
    result = inventory(db)
    amounts = [result[f"class_{label}_reserve_bounded_lines"] for label in tool.CLASSES]
    assert (amounts, result["total_reserve_bounded_lines"]) == (["1", "1", "1", "1"], "2")
    assert result["consistency_ok"] == "1"


def test_prices_with_many_digits_still_add_up(db: Path) -> None:
    """At the default 28 digits, 1 + s + s and 1 + (s + s) round to two different sums."""
    add_line(db, shares=1, low="0", high="1", reference=None, on=TOMORROW)
    for _ in range(2):
        add_line(db, shares=1, low="0", high="0." + "0" * 27 + "4", reference=None)
    assert inventory(db)["consistency_ok"] == "1"


def test_a_line_in_none_of_the_four_classes_is_a_mismatch(
    db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_line(db)
    monkeypatch.setattr(tool, "classify", lambda line, *, as_of: "E")
    assert inventory(db)["consistency_ok"] == "0"


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        (tool.Tally(count=3, reserve=Decimal("0.75"), unbounded=1), True),
        (tool.Tally(count=4, reserve=Decimal("0.75"), unbounded=1), False),
        (tool.Tally(count=3, reserve=Decimal("0.76"), unbounded=1), False),
        (tool.Tally(count=3, reserve=Decimal("0.75"), unbounded=0), False),
    ],
)
def test_count_amount_and_unbounded_lines_must_all_add_up(
    total: tool.Tally, expected: bool
) -> None:
    parts = [
        tool.Tally(count=1, reserve=Decimal("0.25"), unbounded=0),
        tool.Tally(count=2, reserve=Decimal("0.5"), unbounded=1),
    ]
    assert tool.adds_up(parts, total) is expected


# --- band gaps and NULL batch numbers ----------------------------------------------------


def test_band_gaps_are_counted_apart_and_leave_the_reserve_unbounded(db: Path) -> None:
    set_cash(db, "1000000")
    add_line(db, low=None)
    for _ in range(2):
        add_line(db, high=None)
    for _ in range(3):
        add_line(db, low=None, high=None)
    for _ in range(4):
        add_line(db, reference=None)
    add_line(db)
    result = inventory(db)
    assert result["band_only_limit_low_missing"] == "1"
    assert result["band_only_limit_high_missing"] == "2"
    assert result["band_both_missing"] == "3"
    assert result["band_complete_reference_missing"] == "4"
    assert (result["total_count"], result["total_unbounded_count"]) == ("11", "6")
    assert result["class_B_unbounded_count"] == "6"
    assert result["total_reserve_bounded_lines"] == str(5 * 67932)
    assert result["ESTIMATE_B0"] == "NA"
    assert result["ESTIMATE_pause_reasons"] == "reserve_unbounded"


def test_band_gaps_and_null_batch_numbers_ignore_lines_outside_the_set(db: Path) -> None:
    add_line(db, batch_no=None, low=None, settled=1, status="missed")
    add_line(db, batch_no=None, low=None, action="sell")
    result = inventory(db)
    assert result["band_only_limit_low_missing"] == "0"
    assert result["batch_no_null_count"] == "0"


def test_null_batch_numbers_are_reserved_and_counted(db: Path) -> None:
    add_line(db, batch_no=None, on=TOMORROW)
    add_line(db, batch_no=None)
    add_line(db, batch_no=None, settled=1, status="executed")
    add_line(db)
    result = inventory(db)
    assert result["batch_no_null_count"] == "3"
    assert [result[f"class_{label}_count"] for label in tool.CLASSES] == ["1", "2", "0", "1"]


# --- D3: the first budget ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("cash", "b0", "shares"),
    [("100000", "2068", 20), ("150000", "37068", 363)],  # T-1 / T-2, option 1 of Q-1
)
def test_estimate_matches_the_adr_same_day_examples(
    db: Path, cash: str, b0: str, shares: int
) -> None:
    """The next line of the examples has the same band, so its shares follow from the tool's
    budget and the tool's worst fill price."""
    add_batch(db, "2330", "planned")
    add_line(db)
    set_cash(db, cash)
    result = inventory(db)
    assert result["ESTIMATE_B0"] == b0
    assert result["ESTIMATE_buys_paused"] == "0"
    assert result["ESTIMATE_pause_reasons"] == "none"
    price = tool.worst_fill_price(
        limit_low=Decimal(98), limit_high=Decimal(102), reference_price=Decimal(100)
    )
    assert price is not None
    assert Decimal(result["ESTIMATE_B0"]) // price == shares


def test_estimate_matches_the_adr_reissued_batch_example(db: Path) -> None:
    """T-4 on Friday: one line filled at 100, the other refused by G1 and still reserved."""
    add_batch(db, "2330", "open", remaining=666, peak="100", cost="100")
    add_line(db, settled=1, status="executed", on=YESTERDAY)
    add_line(db, on=YESTERDAY)
    add_close(db, "2330", YESTERDAY, "100")
    set_cash(db, "933400")
    result = inventory(db)
    assert (result["class_C_count"], result["total_count"]) == ("1", "1")
    assert result["ESTIMATE_B0"] == "565468"


def test_holdings_fall_back_from_cached_close_to_peak_to_cost(db: Path) -> None:
    set_cash(db, "10000")
    add_batch(db, "1101", "open", remaining=10, peak="500", cost="400")
    add_close(db, "1101", "2026-12-20", "999")
    add_close(db, "1101", YESTERDAY, "100")  # the latest one is used
    add_close(db, "1101", TOMORROW, "999")  # not known on as_of
    add_batch(db, "1102", "open", remaining=10, peak="200", cost="150")
    add_close(db, "1102", TODAY, "999", market="US")  # another market's bar
    add_close(db, "1102", "2026-06-28", "999")  # older than the app's 180-day window
    add_batch(db, "1103", "open", remaining=10, cost="300")
    add_batch(db, "1104", "closed", peak="999")
    add_batch(db, "1105", "open", remaining=0, peak="999")
    result = inventory(db)
    assert [
        result[f"ESTIMATE_holdings_by_{name}"]
        for name in ("cached_close", "peak_close", "cost", "unpriced")
    ] == ["1", "1", "1", "0"]
    # T = 10,000 + 1,000 + 2,000 + 3,000; B0 = 10,000 - 0.3 x 16,000
    assert result["ESTIMATE_B0"] == "5200"


def test_an_unpriced_holding_makes_the_estimate_unavailable(db: Path) -> None:
    set_cash(db, "10000")
    add_batch(db, "1101", "open", remaining=10)
    result = inventory(db)
    assert result["ESTIMATE_holdings_by_unpriced"] == "1"
    assert result["ESTIMATE_B0"] == "NA"
    assert result["ESTIMATE_pause_reasons"] == "holding_unpriced"


@pytest.mark.parametrize(
    ("cash", "holding", "band_low", "reasons"),
    [
        ("0", None, "98", "total_assets_not_positive"),
        ("-1", None, "98", "cash_negative,total_assets_not_positive"),
        ("-1", "100", "98", "cash_negative,nothing_left_after_reserve"),
        ("-1", "100", None, "cash_negative,reserve_unbounded"),
        ("97045", None, "98", "nothing_left_after_reserve"),
        ("97047", None, "98", "none"),
    ],
)
def test_every_pause_reason_that_holds_is_listed(
    db: Path, cash: str, holding: str | None, band_low: str | None, reasons: str
) -> None:
    set_cash(db, cash)
    add_line(db, low=band_low)
    if holding is not None:
        add_batch(db, "1101", "open", remaining=10, cost=holding)
    result = inventory(db)
    assert result["ESTIMATE_pause_reasons"] == reasons
    assert result["ESTIMATE_buys_paused"] == str(int(reasons != "none"))


def test_a_budget_of_exactly_zero_pauses_buys() -> None:
    estimate = tool.estimate_first_budget(
        cash=Decimal(30),
        holdings=[tool.Holding(shares=1, cached_close=Decimal(70), peak_close=None, cost=None)],
        lines=[],
        cash_floor_ratio=Decimal("0.3"),
    )
    assert estimate.b0 == 0
    assert estimate.reasons == ("nothing_left_after_reserve",)


def test_amounts_are_rounded_to_the_cautious_side(db: Path) -> None:
    set_cash(db, "1000.9")
    add_line(db, shares=1, reference="10.01", low="9.81", high="10.21")  # u = 10.2102
    result = inventory(db)
    assert result["total_reserve_bounded_lines"] == "11"
    assert result["ESTIMATE_B0"] == "690"  # 700.63 - 10.2102 = 690.4198


def test_empty_book_is_a_clean_inventory(db: Path) -> None:
    result = inventory(db)
    assert result["total_count"] == "0"
    assert result["ESTIMATE_cash_floor_ratio"] == "0.30"
    assert result["ESTIMATE_pause_reasons"] == "total_assets_not_positive"


# --- the restated app facts --------------------------------------------------------------


def test_restated_constants_equal_the_app() -> None:
    assert RuleParams(effective_date=AS_OF).cash_floor_ratio == tool.DEFAULT_CASH_FLOOR_RATIO
    assert tool.LOOKBACK_DAYS == service.LOOKBACK_DAYS
    assert tool.PLAYBOOK_MARKET == service.PLAYBOOK_MARKET
    assert tool.BATCH_STATUSES == set(get_args(BatchStatus))
    assert Path(cache.DEFAULT_DB_PATH).name == tool.PRODUCTION_DB_NAME


def test_cash_floor_ratio_comes_from_the_row_active_params_picks(db: Path) -> None:
    base = RuleParams(effective_date=AS_OF)
    rows = [("2026-12-01", "0.25"), ("2026-12-20", "0.35"), ("2026-12-20", "0.40")]
    for version, (effective, ratio) in enumerate([*rows, (TOMORROW, "0.99")], start=1):
        params = base.model_copy(
            update={
                "version": version,
                "effective_date": date.fromisoformat(effective),
                "cash_floor_ratio": Decimal(ratio),
            }
        )
        add_params(db, version, effective, params.model_dump_json())
    picked = PlaybookStore(db).active_params(AS_OF).cash_floor_ratio
    assert inventory(db)["ESTIMATE_cash_floor_ratio"] == str(picked) == "0.40"


# --- refusing the production database ----------------------------------------------------


def _refusal(path: Path, tmp_path: Path, env: dict[str, str] | None = None) -> str | None:
    return tool.refusal(path, backend_dir=tmp_path / "backend", cwd=tmp_path / "cwd", env=env or {})


@pytest.mark.parametrize(
    "relative",
    ["backend/data/stock-desk.db", "elsewhere/stock-desk.db", "elsewhere/STOCK-DESK.DB"],
)
def test_the_production_file_name_is_refused_anywhere(tmp_path: Path, relative: str) -> None:
    assert _refusal(tmp_path / relative, tmp_path) == "production_file_name"


@pytest.mark.parametrize("folder", ["backend/data", "cwd/data"])
def test_anything_in_a_default_data_folder_is_refused(tmp_path: Path, folder: str) -> None:
    assert _refusal(tmp_path / folder / "copy.db", tmp_path) == "production_folder"
    assert _refusal(tmp_path / folder / "x" / ".." / "copy.db", tmp_path) == "production_folder"


def test_relative_default_path_is_refused(tmp_path: Path) -> None:
    assert _refusal(Path("data/stock-desk.db"), tmp_path) == "production_file_name"
    assert _refusal(Path("data/copy.db"), tmp_path) == "production_folder"


def _symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):  # e.g. Windows without the privilege
        pytest.skip("this platform does not allow symlinks")


@pytest.fixture
def production(tmp_path: Path) -> Path:
    path = tmp_path / "backend" / "data" / "stock-desk.db"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    (tmp_path / "cwd").mkdir()
    return path


def test_a_hard_link_to_the_production_file_is_refused(tmp_path: Path, production: Path) -> None:
    hardlink = tmp_path / "hard.db"
    os.link(production, hardlink)
    assert _refusal(hardlink, tmp_path) == "production_file"


def test_symlinks_to_the_production_file_or_folder_are_refused(
    tmp_path: Path, production: Path
) -> None:
    _symlink(tmp_path / "sym.db", production)
    _symlink(tmp_path / "folder", production.parent)
    (production.parent / "renamed.db").write_bytes(b"x")
    assert _refusal(tmp_path / "sym.db", tmp_path) == "production_file_name"
    assert _refusal(tmp_path / "folder" / "renamed.db", tmp_path) == "production_folder"


@pytest.mark.parametrize("base", ["cwd", "backend"])
def test_a_relative_configured_path_is_refused_from_either_folder(
    tmp_path: Path, base: str
) -> None:
    for name in ("cwd", "backend"):
        (tmp_path / name / "data2").mkdir(parents=True)
    env = {tool.DB_PATH_ENV_VAR: "data2/mine.db"}
    configured = tmp_path / base / "data2" / "mine.db"
    assert _refusal(configured, tmp_path, env) == "production_file"
    assert _refusal(configured.with_name("copy.db"), tmp_path, env) is None


def test_the_configured_database_is_refused_and_a_copy_is_not(tmp_path: Path) -> None:
    (tmp_path / "cwd").mkdir()
    configured = tmp_path / "mine.db"
    env = {tool.DB_PATH_ENV_VAR: str(configured)}
    assert _refusal(configured, tmp_path, env) == "production_file"
    assert _refusal(tmp_path / "copy.db", tmp_path, env) is None


def test_main_refuses_without_opening_anything(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_connect(*_: object, **__: object) -> None:
        raise AssertionError("the database was opened")

    monkeypatch.setattr(sqlite3, "connect", no_connect)
    path = tmp_path / "stock-desk.db"
    path.write_bytes(b"x")
    assert tool.main([str(path)]) == tool.EXIT_REFUSED
    assert capsys.readouterr().out == "INVENTORY\tREFUSED\tproduction_file_name\n"


# --- read-only opening -------------------------------------------------------------------


def _files(folder: Path) -> dict[str, str]:
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir()}


@pytest.mark.parametrize("sql", ["DELETE FROM playbook_state", "CREATE TABLE t (x INTEGER)"])
@pytest.mark.parametrize("query_only", ["ON", "OFF"])
def test_every_write_fails(db: Path, sql: str, query_only: str) -> None:
    """``mode=ro`` alone must hold, even with ``query_only`` switched off."""
    with closing(tool.connect_read_only(db)) as conn:
        conn.execute(f"PRAGMA query_only={query_only}")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute(sql)


def _copy_with_wal(db: Path, folder: Path) -> Path:
    """A copy whose cash balance of -5 is only in the ``-wal``, as after an unclean stop."""
    folder.mkdir()
    with closing(sqlite3.connect(db)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO playbook_state (key, value) VALUES ('cash', '-5')")
        writer.commit()
        for suffix in ("", "-wal", "-shm"):
            (folder / f"c.db{suffix}").write_bytes(Path(f"{db}{suffix}").read_bytes())
    return folder / "c.db"


@pytest.mark.parametrize("sql", ["DELETE FROM playbook_state", "CREATE TABLE t (x INTEGER)"])
def test_every_write_fails_on_a_copy_with_a_wal(db: Path, tmp_path: Path, sql: str) -> None:
    """No ``immutable=1`` here, so only ``mode=ro`` is left once ``query_only`` is off."""
    copy = _copy_with_wal(db, tmp_path / "wal")
    assert "immutable" not in tool.read_only_uri(copy)
    with closing(tool.connect_read_only(copy)) as conn:
        conn.execute("PRAGMA query_only=OFF")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute(sql)


def test_a_run_leaves_the_copy_and_its_folder_unchanged(db: Path) -> None:
    add_line(db)
    before = _files(db.parent)
    assert set(before) == {"copy.db"}
    inventory(db)
    assert _files(db.parent) == before


def test_rows_still_in_a_copied_wal_are_read(db: Path, tmp_path: Path) -> None:
    folder = tmp_path / "wal"
    copy = _copy_with_wal(db, folder)
    before = _files(folder)
    assert "cash_negative" in inventory(copy)["ESTIMATE_pause_reasons"]
    after = _files(folder)
    assert {name: after[name] for name in ("c.db", "c.db-wal")} == {
        name: before[name] for name in ("c.db", "c.db-wal")
    }


def test_a_wal_left_under_its_old_name_stops_the_run(
    db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (db.parent / "stock-desk.db-wal").write_bytes(b"x")
    assert tool.main([str(db)]) == tool.EXIT_ERROR
    assert capsys.readouterr().out == "INVENTORY\tERROR\twal_not_renamed\n"


def test_a_missing_copy_is_an_error_and_is_not_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "typo.db"
    assert tool.main([str(path)]) == tool.EXIT_ERROR
    assert capsys.readouterr().out == "INVENTORY\tERROR\tcopy_not_found\n"
    assert not path.exists()


# --- failing closed ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "column_value",
    [
        ("reference_price", "abc"),
        ("limit_high", "NaN"),
        ("limit_high", "-1"),
        ("shares", "many"),
        ("shares", -1),
        ("execution_date", "soon"),
        ("settled", 2),
    ],
)
def test_an_unreadable_line_stops_the_run(
    db: Path, capsys: pytest.CaptureFixture[str], column_value: tuple[str, object]
) -> None:
    column, value = column_value
    add_line(db, status="executed")
    _exec(db, f"UPDATE playbook_directives SET {column} = ?", (value,))
    assert tool.main([str(db)]) == tool.EXIT_ERROR
    assert capsys.readouterr().out == "INVENTORY\tERROR\tunexpected_value\n"


@pytest.mark.parametrize("payload", ["{", "[]", '{"cash_floor_ratio": null}'])
def test_an_unreadable_parameter_row_is_not_replaced_by_the_default(
    db: Path, capsys: pytest.CaptureFixture[str], payload: str
) -> None:
    add_params(db, 1, "2026-01-01", payload)
    assert tool.main([str(db)]) == tool.EXIT_ERROR
    assert capsys.readouterr().out == "INVENTORY\tERROR\tunexpected_value\n"


def test_other_unreadable_values_stop_the_run(db: Path) -> None:
    add_batch(db, "2330", "unheard-of")
    with pytest.raises(tool.InventoryError, match="unexpected_value"):
        inventory(db)
    _exec(db, "DELETE FROM playbook_batches")
    set_cash(db, "lots")
    with pytest.raises(tool.InventoryError, match="unexpected_value"):
        inventory(db)


def test_missing_tables_and_foreign_files_stop_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty, text = tmp_path / "empty.db", tmp_path / "text.db"
    _exec(empty, "CREATE TABLE t (x INTEGER)")
    text.write_text("not a database " * 100, encoding="utf-8")
    for path in (empty, text):
        assert tool.main([str(path)]) == tool.EXIT_ERROR
        assert capsys.readouterr().out == "INVENTORY\tERROR\tdatabase_unreadable\n"


def test_an_unforeseen_exception_prints_no_detail(
    db: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(tool, "take_inventory", boom)
    assert tool.main([str(db)]) == tool.EXIT_ERROR
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("INVENTORY\tERROR\tunexpected\n", "")


# --- output and command line -------------------------------------------------------------


def test_cli_prints_aggregates_only(db: Path) -> None:
    add_batch(db, "2330", "open", batch_no=7, remaining=10, cost="55.5")
    add_line(db, "2330", batch_no=7)
    add_line(db, "00631L", batch_no=None, low=None)
    set_cash(db, "123456789")
    result = subprocess.run(
        [sys.executable, "-I", str(RUNNER_PATH), str(db), "--as-of", TODAY],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode, result.stderr) == (0, "")
    lines = [line.split("\t") for line in result.stdout.splitlines()]
    assert all(len(cells) == 2 for cells in lines)
    assert lines[:2] == [["INVENTORY", tool.SCHEMA_TAG], ["as_of", TODAY]]
    assert [text for key, text in lines if key == "ASSUMPTION"] == list(tool.ASSUMPTIONS)
    assert any("ESTIMATE" in text for text in tool.ASSUMPTIONS)
    for private in ("2330", "00631L", "123456789", str(db.parent), db.name, "55.5"):
        assert private not in result.stdout


def test_as_of_moves_a_line_between_not_due_and_due(
    db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_line(db, on=TODAY)
    for as_of, counts in ((YESTERDAY, ("1", "0")), (TODAY, ("0", "1"))):
        assert tool.main([str(db), "--as-of", as_of]) == tool.EXIT_OK
        lines = capsys.readouterr().out.splitlines()
        assert f"class_A_count\t{counts[0]}" in lines
        assert f"class_B_count\t{counts[1]}" in lines


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["a.db", "b.db"],
        ["--as-of", TODAY],
        ["a.db", "--as-of"],
        ["a.db", "--as-of", "private"],
        ["a.db", "--other", TODAY],
        [""],
    ],
)
def test_bad_usage_prints_only_the_usage_line(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert tool.main(args) == tool.EXIT_USAGE
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == ("", f"{tool.USAGE}\n")


def test_readme_documents_every_output_key(db: Path) -> None:
    readme = RUNNER_PATH.with_name("README.md").read_text(encoding="utf-8")
    documented = [
        re.escape(name).replace(r"\*", ".+") for name in re.findall(r"^\| `([^`]+)`", readme, re.M)
    ]
    keys = [key for key in inventory(db) if key not in ("INVENTORY", "as_of")]
    assert [key for key in keys if not any(re.fullmatch(p, key) for p in documented)] == []


RUNNER_IMPORTS = {
    "__future__", "collections", "contextlib", "dataclasses", "datetime", "decimal",
    "io", "json", "os", "pathlib", "scripts.adr0049_inventory.result_text", "sqlite3",
    "sys", "typing",
}  # fmt: skip


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("run_inventory.py", RUNNER_IMPORTS),
        ("result_text.py", {"__future__", "collections", "datetime", "typing"}),
    ],
)
def test_tool_is_standard_library_only_without_app_or_network(name: str, allowed: set[str]) -> None:
    tree = ast.parse(RUNNER_PATH.with_name(name).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            module = node.module or ""
            imported.add(module if module.startswith("scripts") else module.split(".")[0])
    assert imported == allowed
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {"__import__", "eval", "exec", "open"}


def test_no_sql_statement_can_write() -> None:
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    arguments = [
        node.args[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr.startswith("execute")
    ]
    statements = [node.value for node in arguments if isinstance(node, ast.Constant)]
    assert len(statements) == len(arguments)  # no SQL is ever built at run time
    first_words = {str(statement).split()[0] for statement in statements}
    assert first_words == {"SELECT", "BEGIN", "ROLLBACK", "PRAGMA"}


def test_payload_number_is_read_like_a_string(db: Path) -> None:
    add_params(db, 1, "2026-01-01", json.dumps({"cash_floor_ratio": 0.35}))
    assert inventory(db)["ESTIMATE_cash_floor_ratio"] == "0.35"
