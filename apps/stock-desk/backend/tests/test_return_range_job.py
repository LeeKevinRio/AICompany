"""One run of the return range ledger: recording, settling, refusing (ADR-0050 D-4 to D-6)."""

from __future__ import annotations

import hashlib
import inspect
import logging
import math
import sqlite3
from collections.abc import Callable, Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.data.interface import DataStatus, PriceBar
from app.return_range import job as job_module
from app.return_range.job import record_return_ranges
from app.return_range.methods import CANDIDATE, Interval, intervals_at, log_returns
from app.return_range.schema import BackupError
from app.return_range.store import TAIPEI, InputFacts, ReturnRangeStore, RunResult, StoredRecord
from tests.return_range_helpers import (
    LAST,
    Loaded,
    World,
    at,
    bar,
    official_bars,
    utc,
    weekdays_after,
)

RUNS = "SELECT outcome, candidate_as_of, records_written, missed_sessions, reason FROM {}"
RECORDS = "return_range_record"
OUTCOMES = "return_range_outcome"
D1, D2, D3, D4, D5, D6 = weekdays_after(LAST, 6)  # Dec 16 (Wed) .. Dec 23
SATURDAY, SUNDAY = date(2026, 12, 19), date(2026, 12, 20)  # between D3 and D4


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path / "stock-desk.db")


# --- recording ------------------------------------------------------------------


def test_one_run_records_the_three_methods_of_the_newest_final_session(world: World) -> None:
    result = world.run()

    assert (result.outcome, result.candidate_as_of, result.records_written) == ("ok", LAST, 3)
    assert world.calls == [("resolver", "TW", date(2017, 7, 3), LAST)]
    bars = official_bars()
    expected = intervals_at(log_returns([float(b.close) for b in bars]), len(bars) - 1, 5)
    assert expected is not None
    assert world.rows(
        "SELECT method_version, lower_logret, upper_logret, sigma_daily, q_low, q_high, "
        "sample_size FROM return_range_record ORDER BY id"
    ) == [
        (
            i.method_version,
            i.lower_logret,
            i.upper_logret,
            i.sigma_daily,
            i.q_low,
            i.q_high,
            i.sample_size,
        )
        for i in expected
    ]
    digest = hashlib.sha256(
        "".join(f"{b.date.isoformat()},{b.close}\n" for b in bars).encode()
    ).hexdigest()
    assert set(
        world.rows(
            "SELECT run_id, symbol, as_of, horizon_sessions, nominal_coverage, return_basis, "
            "as_of_close, price_source, input_first_date, input_last_date, input_count, "
            "history_session_diff, input_sha256, created_at, late FROM return_range_record"
        )
    ) == {
        (
            1,
            "TAIEX",
            "2026-12-15",
            5,
            0.8,
            "price_return",
            "36102.06",
            "yfinance",
            "2017-07-03",
            "2026-12-15",
            2306,
            0,
            digest,
            utc(world.now),
            0,
        )
    }
    assert world.rows(RUNS.format("return_range_run")) == [("ok", "2026-12-15", 3, 0, None)]


def test_every_source_of_a_spliced_series_is_named(world: World) -> None:
    world.bars[-1] = bar(LAST, "36102.06", source="other_feed")
    world.run()
    assert set(world.rows("SELECT price_source FROM return_range_record")) == {
        ("other_feed+yfinance",)
    }


def test_there_is_no_way_to_name_a_date_or_a_time() -> None:
    assert list(inspect.signature(record_return_ranges).parameters) == [
        "store",
        "load_index",
        "resolver",
        "has_session",
    ]


def test_a_second_run_and_a_restart_add_nothing(world: World) -> None:
    world.run()
    for hour in (20, 22):  # a new store object each time, like a restart
        assert world.run(at(LAST, hour, 30)).outcome == "no_new_session"
    assert world.count(RECORDS) == 3
    assert world.count("return_range_run") == 3


def test_a_failure_on_the_second_row_rolls_all_three_back(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = ReturnRangeStore._insert_record
    calls: list[str] = []

    def failing(
        self: ReturnRangeStore,
        conn: sqlite3.Connection,
        run_id: int,
        interval: Interval,
        facts: InputFacts,
        created_at: datetime,
    ) -> None:
        calls.append(interval.method_version)
        if len(calls) == 2:
            raise RuntimeError("disk trouble")
        original(self, conn, run_id, interval, facts, created_at)

    monkeypatch.setattr(ReturnRangeStore, "_insert_record", failing)
    with pytest.raises(RuntimeError, match="disk trouble"):
        world.run()
    assert len(calls) == 2
    assert world.count(RECORDS) == 0
    assert world.rows(RUNS.format("return_range_run")) == [
        ("error", "2026-12-15", 0, 0, "exception")
    ]

    monkeypatch.undo()
    assert world.run().outcome == "ok"
    assert world.count(RECORDS) == 3


def test_an_unfinished_bar_changes_nothing_in_the_record(world: World, tmp_path: Path) -> None:
    columns = "as_of, method_version, lower_logret, upper_logret, input_count, input_sha256"
    world.run(at(D1, 8))
    plain = world.rows(f"SELECT {columns} FROM {RECORDS}")

    other = World(tmp_path / "other.db")
    other.bars.append(bar(D1, "1.00", as_of=at(D1, 13, 40)))
    other.run(at(D1, 16))
    assert other.rows(f"SELECT {columns} FROM {RECORDS}") == plain


# --- closed days, delays, missed days ---------------------------------------------


def test_a_closed_weekday_and_a_weekend_record_nothing(world: World) -> None:
    world.run()
    saturday = date(2026, 12, 19)
    for now in (at(D1, 17, 10), at(saturday, 17, 10), at(saturday + timedelta(days=1), 12)):
        result = world.run(now)
        assert (result.outcome, result.candidate_as_of) == ("no_new_session", LAST)
    assert world.count(RECORDS) == 3


def test_a_long_closure_records_nothing(world: World) -> None:
    world.run()
    for day in weekdays_after(LAST, 8):
        assert world.run(at(day, 17, 10)).outcome == "no_new_session"
    assert world.count(RECORDS) == 3


@pytest.mark.parametrize("evidence", ["unfinished bar", "another series"])
def test_todays_session_not_final_waits_for_the_next_point(world: World, evidence: str) -> None:
    world.run()
    if evidence == "unfinished bar":
        world.bars.append(bar(D1, "36200.00", as_of=at(D1, 14)))
    else:
        world.sessions.add(D1)
    waiting = world.run(at(D1, 17, 10))
    assert (waiting.outcome, waiting.reason) == ("inputs_not_ready", "session_not_final")
    assert waiting.records_written == 0

    world.bars = [*official_bars(), bar(D1, "36200.00")]
    result = world.run(at(D1, 20, 10))
    assert (result.outcome, result.candidate_as_of) == ("ok", D1)


@pytest.mark.parametrize("second", ["13:30:00", "14:59:59"])
def test_between_the_close_and_the_publish_cutoff_nothing_is_fetched(
    world: World, caplog: pytest.LogCaptureFixture, second: str
) -> None:
    world.run()
    # Due and settleable, with a new origin: this run must leave all of it alone.
    world.extend("36200", "36300", "36400", "36500", "36600", "36700")
    calls = list(world.calls)
    now = datetime.combine(weekdays_after(D6, 1)[0], time.fromisoformat(second), tzinfo=TAIPEI)
    with caplog.at_level(logging.INFO, logger=job_module.logger.name):
        result = world.run(now)
    assert (result.outcome, result.reason) == ("inputs_not_ready", "before_publish_cutoff")
    assert world.calls == calls
    assert (world.count(RECORDS), world.count(OUTCOMES)) == (3, 0)
    assert world.rows(RUNS.format("return_range_run"))[1:] == [
        ("inputs_not_ready", None, 0, 0, "before_publish_cutoff")
    ]
    [line] = [r for r in caplog.records if "return range run" in r.getMessage()]
    assert line.levelno == logging.WARNING


def test_the_first_run_before_the_publish_cutoff_still_creates_the_tables(world: World) -> None:
    assert world.run(at(LAST, 14)).reason == "before_publish_cutoff"
    assert world.calls == []
    assert world.count("return_range_run") == 1
    assert world.count(RECORDS) == 0


@pytest.mark.parametrize(
    ("now", "outcome", "reason"),
    [
        (at(D1, 13, 30) - timedelta(seconds=1), "no_new_session", None),
        (at(D1, 15), "inputs_not_ready", "session_not_final"),
        (at(date(2026, 12, 19), 14), "no_new_session", None),  # a Saturday
    ],
)
def test_outside_that_window_the_run_fetches_as_usual(
    world: World, now: datetime, outcome: str, reason: str | None
) -> None:
    world.run()
    world.bars.append(bar(D1, "36200.00", as_of=at(D1, 13, 40)))
    result = world.run(now)
    assert (result.outcome, result.reason) == (outcome, reason)
    assert len(world.calls) == 2


CACHED = DataStatus.CACHED_STALE


@pytest.mark.parametrize(
    "state",
    [
        Loaded(()),  # just fetched
        Loaded((), CACHED, is_within_ttl=True, reason="stated for another cause"),
        Loaded((), CACHED, is_within_ttl=False),  # just asked, nothing newer
    ],
)
def test_a_source_that_answered_is_normal(world: World, state: Loaded) -> None:
    world.load_state = state
    assert world.run().outcome == "ok"
    result = world.run(at(D1, 17, 10))
    assert (result.outcome, result.reason) == ("no_new_session", None)


@pytest.mark.parametrize("today_expected", [False, True])
def test_a_failed_source_is_never_read_as_normal(
    world: World, caplog: pytest.LogCaptureFixture, today_expected: bool
) -> None:
    world.run()
    world.load_state = Loaded((), CACHED, is_within_ttl=False, reason="WORDING-OF-THE-SOURCE")
    if today_expected:  # the failure is named before the missing session
        world.sessions.add(D1)
    with caplog.at_level(logging.DEBUG):
        result = world.run(at(D1, 17, 10))
    assert (result.outcome, result.reason) == ("inputs_not_ready", "source_failed")
    assert world.count(RECORDS) == 3
    [line] = [r for r in caplog.records if "return range run" in r.getMessage()]
    assert line.levelno == logging.WARNING
    assert "WORDING-OF-THE-SOURCE" not in caplog.text


@pytest.mark.parametrize(("now", "late"), [(at(LAST, 17, 10), 0), (at(D1, 17, 10), 1)])
def test_an_unrecorded_session_is_written_but_not_ok_when_the_source_failed(
    world: World, now: datetime, late: int
) -> None:
    world.load_state = Loaded((), CACHED, is_within_ttl=False, reason="any")
    result = world.run(now)
    assert (result.outcome, result.reason) == ("inputs_not_ready", "source_failed")
    assert (result.candidate_as_of, result.records_written) == (LAST, 3)
    assert set(world.rows(f"SELECT as_of, late FROM {RECORDS}")) == {("2026-12-15", late)}


def test_settling_goes_on_when_the_source_failed(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600", "36700")
    world.load_state = Loaded((), CACHED, is_within_ttl=False, reason="any")
    assert world.run(at(D6, 17, 10)).outcomes_written == 3


def test_no_bars_and_bad_data_are_named_before_a_failed_source(world: World) -> None:
    world.load_state = Loaded((), CACHED, is_within_ttl=False, reason="any")
    _short_cache(world.bars)
    assert world.run().reason == "history_incomplete"
    world.bars.clear()
    assert world.run().reason == "no_bars"


def test_yesterdays_session_is_still_recorded_while_today_is_not_ready(world: World) -> None:
    world.sessions.add(D1)
    result = world.run(at(D1, 17, 10))
    assert (result.outcome, result.candidate_as_of) == ("inputs_not_ready", LAST)
    assert result.records_written == 3
    assert set(world.rows(f"SELECT as_of, late FROM {RECORDS}")) == {("2026-12-15", 1)}


def test_missed_days_are_counted_and_never_written(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500")
    result = world.run(at(D4, 17, 10))
    assert (result.outcome, result.candidate_as_of, result.missed_sessions) == ("ok", D4, 3)
    assert set(world.rows(f"SELECT as_of FROM {RECORDS}")) == {("2026-12-15",), (D4.isoformat(),)}
    assert world.rows("SELECT missed_sessions FROM return_range_run") == [(0,), (3,)]


@pytest.mark.parametrize(
    ("d2", "missed"), [("another series", 2), ("unfinished bar", 2), ("closed", 1)]
)
def test_a_missed_day_without_a_final_bar_counts_when_it_traded(
    world: World, monkeypatch: pytest.MonkeyPatch, d2: str, missed: int
) -> None:
    world.run()
    world.bars.append(bar(D1, "36200"))
    if d2 == "another series":
        world.sessions.add(D2)
    elif d2 == "unfinished bar":
        world.bars.append(bar(D2, "36300", as_of=at(D2, 14)))
        monkeypatch.setattr(world, "has_session", lambda _day: False)
    world.bars.append(bar(D3, "36400"))
    result = world.run(at(D3, 17, 10))
    assert (result.outcome, result.missed_sessions) == ("ok", missed)


@pytest.mark.parametrize(
    ("traded", "missed"), [(set(), 3), ({SATURDAY}, 4), ({SUNDAY}, 4)], ids=["none", "sat", "sun"]
)
def test_a_missed_weekend_day_counts_only_when_another_series_traded(
    world: World, traded: set[date], missed: int
) -> None:
    world.run()
    world.sessions |= traded
    world.extend("36200", "36300", "36400", "36500")
    result = world.run(at(D4, 17, 10))
    assert (result.outcome, result.candidate_as_of, result.missed_sessions) == ("ok", D4, missed)


def test_the_first_record_misses_nothing(world: World) -> None:
    world.sessions.update(weekdays_after(date(2017, 7, 3), 30))
    assert world.run().missed_sessions == 0


@pytest.mark.parametrize(
    ("last", "after"),
    [(LAST, D1), (date(2026, 12, 11), date(2026, 12, 14))],  # Tue -> Wed, Fri -> Mon
)
def test_the_late_mark_starts_at_nine_on_the_next_weekday(
    tmp_path: Path, last: date, after: date
) -> None:
    for name, now, late in (
        ("before", at(after, 9) - timedelta(microseconds=1), 0),
        ("at", at(after, 9), 1),
    ):
        world = World(tmp_path / f"{name}.db")
        world.bars = [b for b in world.bars if b.date <= last]
        assert world.run(now).outcome == "ok"
        assert set(world.rows(f"SELECT as_of, late FROM {RECORDS}")) == {(last.isoformat(), late)}
        candidate = world.store.latest_candidate()
        if late:
            assert candidate is None
        else:
            assert candidate is not None
            assert candidate.method_version == CANDIDATE
            assert candidate.validation_status == "unconfirmed"


# --- refusals ---------------------------------------------------------------------


def _set_close(index: int, close: str) -> Callable[[list[PriceBar]], None]:
    def change(bars: list[PriceBar]) -> None:
        bars[index] = bar(bars[index].date, close)

    return change


def _demo_bar(bars: list[PriceBar]) -> None:
    bars[100] = bar(bars[100].date, str(bars[100].close), source="demo_synthetic")


def _gap_over_twenty_days(bars: list[PriceBar]) -> None:
    del bars[1000:1016]


def _twenty_four_missing(bars: list[PriceBar]) -> None:
    del bars[50:1250:50]


def _short_cache(bars: list[PriceBar]) -> None:
    del bars[:-400]


def _jump(factor: str) -> Callable[[list[PriceBar]], None]:
    def change(bars: list[PriceBar]) -> None:
        bars[-1] = bar(bars[-1].date, str(bars[-2].close * Decimal(factor)))

    return change


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_set_close(200, "0"), "nonpositive_close"),
        (_set_close(200, "-5"), "nonpositive_close"),
        (_gap_over_twenty_days, "date_gap"),
        (_jump("1.12"), "large_return"),
        (_jump("0.89"), "large_return"),
        (_twenty_four_missing, "history_incomplete"),
        (_short_cache, "history_incomplete"),
    ],
)
def test_bad_input_outside_the_window_records_nothing_but_still_settles(
    world: World,
    caplog: pytest.LogCaptureFixture,
    change: Callable[[list[PriceBar]], None],
    reason: str,
) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600", "36700")  # due and settleable
    change(world.bars)
    with caplog.at_level(logging.INFO, logger=job_module.logger.name):
        result = world.run(at(D6, 17, 10))
    assert (result.outcome, result.reason) == ("data_quality_failed", reason)
    assert world.count(RECORDS) == 3
    assert (
        world.rows(f"SELECT due_date, void_reason FROM {OUTCOMES}") == [(D5.isoformat(), None)] * 3
    )
    assert world.rows(
        "SELECT records_written, outcomes_written FROM return_range_run ORDER BY run_id"
    ) == [(3, 0), (0, 3)]
    [line] = [r for r in caplog.records if "return range run" in r.getMessage()]
    assert line.levelno == logging.WARNING


def test_demo_data_neither_records_nor_settles(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600", "36700")
    _demo_bar(world.bars)
    result = world.run(at(D6, 17, 10))
    assert (result.outcome, result.reason) == ("data_quality_failed", "demo_data")
    assert world.count(RECORDS) == 3
    assert world.count(OUTCOMES) == 0


def test_twenty_three_missing_sessions_are_allowed_and_recorded(world: World) -> None:
    del world.bars[50:1200:50]
    assert len(world.bars) == 2306 - 23
    assert world.run().outcome == "ok"
    assert set(world.rows(f"SELECT history_session_diff, input_count FROM {RECORDS}")) == {
        (-23, 2283)
    }


def test_no_bars_at_all_is_not_ready(world: World) -> None:
    world.bars = []
    result = world.run()
    assert (result.outcome, result.reason) == ("inputs_not_ready", "no_bars")


def test_a_series_that_lost_its_newest_origin_is_refused(world: World) -> None:
    world.run()
    del world.bars[-1]
    result = world.run(at(D1, 12))
    assert (result.outcome, result.reason) == ("data_quality_failed", "as_of_regressed")
    assert world.count(RECORDS) == 3


@pytest.mark.parametrize(("bars", "outcome"), [(314, "insufficient_history"), (315, "ok")])
def test_the_sample_boundary(
    world: World, monkeypatch: pytest.MonkeyPatch, bars: int, outcome: str
) -> None:
    # 315 bars is t = 314, where the candidate has exactly 250 samples.
    monkeypatch.setattr(job_module, "HISTORY_CHECK_SESSIONS", bars)
    world.bars = world.bars[-bars:]
    assert world.run().outcome == outcome
    assert world.count(RECORDS) == (3 if outcome == "ok" else 0)
    if outcome == "ok":
        assert world.rows(
            f"SELECT sample_size FROM {RECORDS} WHERE method_version = ?", CANDIDATE
        ) == [(250,)]


# --- settling ---------------------------------------------------------------------


def test_a_record_settles_on_the_sixth_session_and_only_once(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600")
    assert world.run(at(D5, 17, 10)).outcomes_written == 0

    [day] = world.extend("36700")
    assert day == D6
    assert world.run(at(D6, 17, 10)).outcomes_written == 3
    realised = math.log(36600 / 36102.06)
    for lower, upper, outcome in zip(
        *zip(
            *world.rows(
                f"SELECT lower_logret, upper_logret FROM {RECORDS} WHERE as_of = ?",
                LAST.isoformat(),
            ),
            strict=True,
        ),
        world.rows(
            "SELECT due_date, origin_close, due_close, realised_logret, inside, miss_side, "
            f"interval_score, void_reason, settled_at FROM {OUTCOMES} ORDER BY record_id"
        ),
        strict=True,
    ):
        assert isinstance(lower, float) and isinstance(upper, float)
        assert lower <= realised <= upper
        assert outcome == (
            D5.isoformat(),
            "36102.06",
            "36600",
            realised,
            1,
            None,
            upper - lower,
            None,
            utc(world.now),
        )

    before = world.rows(f"SELECT * FROM {OUTCOMES}")
    assert world.run(at(D6, 20, 10)).outcomes_written == 0
    assert world.rows(f"SELECT * FROM {OUTCOMES}") == before


def test_a_closure_counts_sessions_not_days(world: World) -> None:
    world.run()
    # D2 and D3 are closed: no index bar and no other series either.
    days = [D1, *weekdays_after(D3, 5)]
    world.bars += [bar(day, "36200") for day in days]
    world.run(at(days[-1], 17, 10))
    assert set(world.rows(f"SELECT due_date FROM {OUTCOMES}")) == {(days[4].isoformat(),)}


def _series(closes: Sequence[str]) -> tuple[StoredRecord, Any]:
    days = [LAST, *weekdays_after(LAST, len(closes) - 1)]
    final = [bar(day, close) for day, close in zip(days, closes, strict=True)]
    realised = math.log(float(closes[5]) / float(closes[0]))
    record = StoredRecord(1, LAST, 5, CANDIDATE, realised, realised, "yfinance", False)
    return record, job_module._Series(final, frozenset())


@pytest.mark.parametrize(
    ("low", "high", "inside", "side"),
    [
        (0.0, 0.01, True, None),  # exactly on the lower bound
        (-0.01, 0.0, True, None),  # exactly on the upper bound
        (1e-12, 0.01, False, "below"),
        (-0.01, -1e-12, False, "above"),
    ],
)
def test_the_bounds_are_inside(low: float, high: float, inside: bool, side: str | None) -> None:
    record, series = _series(["100", "101", "102", "103", "104", "103", "102"])
    y = record.lower_logret
    shifted = StoredRecord(1, LAST, 5, CANDIDATE, y + low, y + high, "yfinance", False)
    outcome = job_module.settle(shifted, series, has_session=lambda day: False, today=D6)
    assert outcome is not None
    assert (outcome.inside, outcome.miss_side) == (inside, side)


@pytest.mark.parametrize(
    ("kind", "reason"),
    [("other series traded", "data_gap"), ("bar never final", "bad_bar")],
)
def test_a_hole_in_the_window_waits_then_voids_on_day_thirty(
    world: World, kind: str, reason: str
) -> None:
    world.run()
    days = weekdays_after(LAST, 25)
    world.bars += [bar(day, "36200") for day in days if day != D3]
    if kind == "bar never final":
        world.bars.append(bar(D3, "36200", as_of=at(D3, 14)))
        world.bars.sort(key=lambda b: b.date)
    else:
        world.sessions.add(D3)

    day_29 = LAST + timedelta(days=29)
    world.run(at(day_29, 17, 10))
    first = "record_id IN (SELECT id FROM return_range_record WHERE as_of = '2026-12-15')"
    assert world.rows(f"SELECT * FROM {OUTCOMES} WHERE {first}") == []

    world.run(at(day_29 + timedelta(days=1), 17, 10))
    assert (
        world.rows(
            "SELECT void_reason, due_date, realised_logret, inside, miss_side, interval_score "
            f"FROM {OUTCOMES} WHERE {first}"
        )
        == [(reason, None, None, None, None, None)] * 3
    )


def test_a_vanished_origin_is_void_on_day_thirty(world: World) -> None:
    world.run()
    del world.bars[-1]
    world.bars += [bar(day, "36200") for day in weekdays_after(LAST, 25)]
    world.run(at(LAST + timedelta(days=29), 17, 10))
    assert world.count(OUTCOMES) == 0
    world.run(at(LAST + timedelta(days=30), 17, 10))
    assert world.rows(f"SELECT void_reason FROM {OUTCOMES}") == [("origin_missing",)] * 3


def test_an_origin_that_is_no_longer_final_is_a_bad_bar(world: World) -> None:
    world.run()
    world.bars[-1] = bar(LAST, "36102.06", as_of=at(LAST, 14))
    world.bars += [bar(day, "36200") for day in weekdays_after(LAST, 25)]
    world.run(at(LAST + timedelta(days=30), 17, 10))
    assert world.rows(f"SELECT void_reason FROM {OUTCOMES}") == [("bad_bar",)] * 3


def test_a_series_that_stopped_is_never_void_and_settles_once_it_resumes(world: World) -> None:
    world.run()
    for days in (29, 30, 40):  # off for weeks, then the source fails and an old cache is used
        assert world.run(at(LAST + timedelta(days=days), 17, 10)).outcomes_written == 0
    world.bars += [bar(day, "36200") for day in weekdays_after(LAST, 30)]
    assert world.run(at(LAST + timedelta(days=41), 17, 10)).outcomes_written == 3
    assert (
        world.rows(f"SELECT due_date, void_reason FROM {OUTCOMES}") == [(D5.isoformat(), None)] * 3
    )


def test_a_void_needs_bars_that_reach_day_thirty(world: World) -> None:
    world.run()
    world.sessions.add(D3)
    days = [day for day in weekdays_after(LAST, 30) if day != D3]
    day_30 = LAST + timedelta(days=30)
    world.bars += [bar(day, "36200") for day in days if day < day_30]
    assert world.run(at(day_30 + timedelta(days=10), 17, 10)).outcomes_written == 0
    assert day_30 in days
    world.bars.append(bar(day_30, "36200"))
    world.run(at(day_30 + timedelta(days=10), 20, 10))
    assert (
        world.rows(f"SELECT void_reason FROM {OUTCOMES} WHERE record_id <= 3")
        == [("data_gap",)] * 3
    )


def test_a_cache_that_starts_after_the_origin_voids_nothing(world: World) -> None:
    world.run()
    late = [bar(day, "36200") for day in weekdays_after(LAST, 25)]
    world.bars = late
    result = world.run(at(LAST + timedelta(days=30), 17, 10))
    assert (result.outcome, result.outcomes_written) == ("data_quality_failed", 0)
    world.bars = [*official_bars(), *late]
    assert world.run(at(LAST + timedelta(days=30), 20, 10)).outcomes_written == 3
    assert world.rows(f"SELECT void_reason FROM {OUTCOMES}") == [(None,)] * 3


@pytest.mark.parametrize(
    ("day", "close"),
    [
        (LAST, "0"),  # the origin itself
        (D3, "0"),
        (D3, "-5"),
        (D3, "NaN"),
        (D3, "Infinity"),
        (D3, "41000"),  # up more than 0.11 in log terms
        (D3, "32000"),  # down more than 0.11
        (D5, "0"),  # the due close
    ],
)
def test_a_bad_close_in_the_window_waits_then_voids_on_day_thirty(
    world: World, day: date, close: str
) -> None:
    world.run()
    world.bars += [bar(d, "36200") for d in weekdays_after(LAST, 25)]
    [index] = [i for i, b in enumerate(world.bars) if b.date == day]
    # The model refuses a non-finite close, so set it past the validation.
    world.bars[index] = world.bars[index].model_copy(update={"close": Decimal(close)})

    for days, written in ((29, 0), (30, 3)):
        result = world.run(at(LAST + timedelta(days=days), 17, 10))
        assert result.outcome == "data_quality_failed"
        assert (result.records_written, result.outcomes_written) == (0, written)
    assert (
        world.rows(f"SELECT void_reason, due_date, realised_logret FROM {OUTCOMES}")
        == [("bad_bar", None, None)] * 3
    )


def test_a_bad_close_that_is_corrected_in_time_settles(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "0", "36500", "36600", "36700")
    assert world.run(at(D6, 17, 10)).outcomes_written == 0
    world.bars[-4] = bar(D3, "36400")
    assert world.run(at(D6, 20, 10)).outcomes_written == 3
    assert world.rows(f"SELECT void_reason FROM {OUTCOMES}") == [(None,)] * 3


def test_a_bad_close_right_after_the_due_day_does_not_stop_settling(world: World) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600", "0")
    result = world.run(at(D6, 17, 10))
    assert (result.outcome, result.records_written, result.outcomes_written) == (
        "data_quality_failed",
        0,
        3,
    )
    assert (
        world.rows(f"SELECT due_date, void_reason FROM {OUTCOMES}") == [(D5.isoformat(), None)] * 3
    )


@pytest.mark.parametrize(("gap", "void"), [(20, None), (21, "data_gap")])
def test_a_long_gap_in_the_window_is_void_on_day_thirty(
    world: World, gap: int, void: str | None
) -> None:
    world.run()
    first = LAST + timedelta(days=gap)
    world.bars += [bar(day, "36200") for day in (first, *weekdays_after(first, 10))]
    before = world.run(at(LAST + timedelta(days=29), 17, 10))
    assert before.outcomes_written == (3 if void is None else 0)
    world.run(at(LAST + timedelta(days=30), 17, 10))
    assert world.rows(f"SELECT void_reason FROM {OUTCOMES}") == [(void,)] * 3


def test_settling_stands_when_recording_fails(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.run()
    world.extend("36200", "36300", "36400", "36500", "36600", "36700")

    def broken(*_args: object) -> None:
        raise RuntimeError("broken")

    monkeypatch.setattr(job_module, "intervals_at", broken)
    with pytest.raises(RuntimeError):
        world.run(at(D6, 17, 10))
    assert world.count(OUTCOMES) == 3
    assert world.count(RECORDS) == 3
    assert world.rows("SELECT outcome, outcomes_written FROM return_range_run") == [
        ("ok", 0),
        ("error", 3),
    ]


# --- weekend days in the window (ADR-0050 supplement 4) -------------------------------

SIX = ("36200", "36300", "36400", "36500", "36600", "36700")
FIRST = f"record_id IN (SELECT id FROM {RECORDS} WHERE as_of = '2026-12-15')"
SETTLED = f"SELECT due_date, void_reason FROM {OUTCOMES} WHERE {FIRST}"


def _add_saturday_bar(world: World) -> None:
    world.bars.append(bar(SATURDAY, "36450"))
    world.bars.sort(key=lambda b: b.date)


@pytest.mark.parametrize("day", [SATURDAY, SUNDAY], ids=["saturday", "sunday"])
def test_a_weekend_day_only_another_series_traded_holds_the_settlement(
    world: World, day: date
) -> None:
    world.run()
    world.sessions.add(day)
    world.extend(*SIX)
    assert world.run(at(D6, 17, 10)).outcomes_written == 0
    assert world.count(OUTCOMES) == 0


def test_a_weekend_hole_is_void_on_day_thirty(world: World) -> None:
    world.run()
    world.sessions.add(SATURDAY)
    world.bars += [bar(day, "36200") for day in weekdays_after(LAST, 25)]
    world.run(at(LAST + timedelta(days=29), 17, 10))
    assert world.rows(SETTLED) == []
    world.run(at(LAST + timedelta(days=30), 17, 10))
    assert world.rows(SETTLED) == [(None, "data_gap")] * 3


def test_an_ordinary_weekend_does_not_hold_the_settlement(world: World) -> None:
    world.run()
    world.extend(*SIX)
    assert not {SATURDAY, SUNDAY} & (world.sessions | {b.date for b in world.bars})
    assert world.run(at(D6, 17, 10)).outcomes_written == 3
    assert world.rows(SETTLED) == [(D5.isoformat(), None)] * 3


def test_a_saturday_the_index_traded_counts_as_a_session(world: World) -> None:
    world.run()
    world.extend(*SIX)
    _add_saturday_bar(world)
    assert world.run(at(D6, 17, 10)).outcomes_written == 3
    assert world.rows(SETTLED) == [(D4.isoformat(), None)] * 3


def test_a_weekend_hole_after_the_due_day_does_not_hold_the_settlement(world: World) -> None:
    world.run()
    after = SATURDAY + timedelta(days=7)
    world.sessions.add(after)
    world.extend(*SIX, "36800", "36900", "37000")
    assert world.bars[-1].date > after
    world.run(at(world.bars[-1].date, 17, 10))
    assert world.rows(SETTLED) == [(D5.isoformat(), None)] * 3


def test_a_weekend_hole_filled_later_settles(world: World) -> None:
    world.run()
    world.sessions.add(SATURDAY)
    world.extend(*SIX)
    assert world.run(at(D6, 17, 10)).outcomes_written == 0
    _add_saturday_bar(world)
    assert world.run(at(D6, 20, 10)).outcomes_written == 3
    assert world.rows(SETTLED) == [(D4.isoformat(), None)] * 3


def test_weekend_evidence_after_settling_changes_nothing(world: World) -> None:
    """The known limit of supplement 4 point 1: pinned, not wanted."""
    world.run()
    world.extend(*SIX)
    assert world.run(at(D6, 17, 10)).outcomes_written == 3
    query = f"SELECT * FROM {OUTCOMES} WHERE {FIRST} ORDER BY record_id"
    before = world.rows(query)
    world.sessions.add(SATURDAY)
    assert world.run(at(D6, 20, 10)).outcomes_written == 0
    world.bars += [bar(day, "36700") for day in weekdays_after(D6, 20)]
    world.run(at(LAST + timedelta(days=30), 17, 10))
    assert world.rows(query) == before


# --- failures and log lines ---------------------------------------------------------


def test_a_loader_failure_is_recorded_and_raised(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(resolver: str, /, **_kwargs: object) -> Any:
        raise ConnectionError("no route")

    with (
        caplog.at_level(logging.INFO, logger=job_module.logger.name),
        pytest.raises(ConnectionError),
    ):
        record_return_ranges(
            world.store, load_index=broken, resolver="r", has_session=world.has_session
        )
    assert world.rows(RUNS.format("return_range_run")) == [("error", None, 0, 0, "exception")]
    assert [r.levelno for r in caplog.records if "return range run" in r.getMessage()] == [
        logging.ERROR
    ]


def test_the_original_error_survives_a_ledger_that_cannot_be_written(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(ReturnRangeStore, "write_run", refuse)
    monkeypatch.setattr(world, "load", _raise_connection_error)
    with pytest.raises(ConnectionError):
        world.run()


def _raise_connection_error(*_args: object, **_kwargs: object) -> Any:
    raise ConnectionError("no route")


def test_a_failed_backup_stops_the_run_before_any_fetch(world: World, tmp_path: Path) -> None:
    (tmp_path / "backups").write_text("in the way", encoding="utf-8")
    with pytest.raises(BackupError):
        world.run()
    assert world.calls == []
    assert world.rows("SELECT name FROM sqlite_master") == []


def test_the_log_carries_no_range(world: World, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        world.run()
        world.extend("36200", "36300", "36400", "36500", "36600", "36700")
        world.run(at(D6, 17, 10))
    numbers = [
        value
        for row in world.rows(
            f"SELECT lower_logret, upper_logret, q_low, q_high, sigma_daily, as_of_close "
            f"FROM {RECORDS}"
        )
        for value in row
        if value is not None
    ]
    assert numbers and "return range run: outcome=ok as_of=2026-12-23" in caplog.text
    for value in numbers:
        assert str(value)[:7] not in caplog.text


def test_the_store_refuses_a_partial_or_older_origin(world: World) -> None:
    world.run()
    interval = Interval(CANDIDATE, -0.1, 0.1, 0.01, -1.0, 1.0, 500)
    facts = InputFacts(LAST, "1", "s", LAST, LAST, 1, 0, "0" * 64)
    full = RunResult("ok", candidate_as_of=LAST, records_written=3)
    with pytest.raises(ValueError, match="all three methods"):
        world.store.write_records(full, [interval], facts, started_at=world.now)
    with pytest.raises(ValueError, match="later than the last"):
        world.store.write_records(full, [interval] * 3, facts, started_at=world.now)
    with pytest.raises(ValueError, match="write_records"):
        world.store.write_run(full, started_at=world.now)
