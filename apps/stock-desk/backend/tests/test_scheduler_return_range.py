"""The ``return_range_record`` scheduler job (ADR-0050 D-4): wiring, points, containment.

No scheduler loop is started and no socket is opened.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler

from app import scheduler as scheduler_module
from app.data.cache import PriceBarCache
from app.return_range.store import TAIPEI, ReturnRangeStore, RunResult
from app.services.index import load_market_benchmark
from app.settings.store import SettingsStore
from tests.return_range_helpers import bar

JOB_ID = "return_range_record"


@pytest.fixture(autouse=True)
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = SettingsStore(db_path=tmp_path / "settings.db")
    monkeypatch.setattr(scheduler_module, "get_settings_store", lambda: store)


def test_the_three_points_are_weekday_taipei_times() -> None:
    trigger = scheduler_module.return_range_cron_trigger()
    fires: list[datetime] = []
    now = datetime(2026, 12, 18, 12, tzinfo=TAIPEI)  # a Friday
    while len(fires) < 6:
        fire = trigger.get_next_fire_time(fires[-1] if fires else None, now)
        assert fire is not None
        fires.append(fire)
        now = fire + timedelta(seconds=1)
    assert [f.astimezone(TAIPEI).strftime("%a %H:%M") for f in fires] == [
        f"{day} {point}" for day in ("Fri", "Mon") for point in ("17:10", "20:10", "22:20")
    ]


def test_the_job_also_runs_three_minutes_after_start_up() -> None:
    engine = scheduler_module.build_scheduler(BackgroundScheduler(timezone="UTC"))
    engine.start(paused=True)
    try:
        job = engine.get_job(JOB_ID)
        delay = job.next_run_time - datetime.now(UTC)
        assert abs(delay - timedelta(minutes=3)) < timedelta(seconds=30)
        assert job.max_instances == 1 and job.coalesce is True
    finally:
        engine.shutdown(wait=False)


def test_the_job_is_wired_to_the_main_database_and_the_index_loader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main_db = tmp_path / "main.db"
    monkeypatch.setenv("STOCK_DESK_DB_PATH", str(main_db))
    cache = PriceBarCache(main_db)
    traded, demo_only = date(2026, 12, 15), date(2026, 12, 16)
    cache.put([bar(traded)], source="finmind")
    cache.put([bar(demo_only)], source="demo_synthetic")
    resolver = object()
    monkeypatch.setattr(scheduler_module, "get_price_bar_cache", lambda: cache)
    monkeypatch.setattr(scheduler_module, "get_index_resolver", lambda: resolver)
    seen: dict[str, Any] = {}

    def spy(store: ReturnRangeStore, **kwargs: Any) -> RunResult:
        seen.update(kwargs, store=store)
        return RunResult("no_new_session")

    monkeypatch.setattr(scheduler_module, "record_return_ranges", spy)
    scheduler_module.run_return_range_record()

    assert seen["store"].db_path == main_db
    assert seen["load_index"] is load_market_benchmark
    assert seen["resolver"] is resolver
    assert seen["has_session"](traded) is True
    assert seen["has_session"](demo_only) is False


def test_a_failing_run_is_logged_and_leaves_the_other_jobs(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken() -> RunResult:
        raise RuntimeError("ledger trouble")

    ran: list[str] = []
    monkeypatch.setattr(scheduler_module, "run_return_range_record", broken)
    monkeypatch.setattr(scheduler_module, "evaluate_alerts_tick", lambda: ran.append("alerts"))
    engine = scheduler_module.build_scheduler(BlockingScheduler(timezone="UTC"))
    before = {job.id for job in engine.get_jobs()}
    with caplog.at_level(logging.ERROR, logger="scheduler"):
        engine.get_job(JOB_ID).func()  # must not raise
    engine.get_job("alert_evaluation").func()

    assert ran == ["alerts"]
    assert {job.id for job in engine.get_jobs()} == before
    [record] = [r for r in caplog.records if JOB_ID in r.getMessage()]
    assert record.exc_info is not None


def test_the_registration_line_names_the_job(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="scheduler"):
        scheduler_module.build_scheduler(BlockingScheduler(timezone="UTC"))
    assert f"{JOB_ID} at start-up + 3 min then weekdays at 17:10,20:10,22:20" in caplog.text
