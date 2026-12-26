"""The index source comparison, run on synthetic series only (no network)."""

from __future__ import annotations

import json
import logging
import math
import random
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest

from app.data.interface import DataStatus, PriceBar, ProviderResult
from app.return_range.methods import intervals_at, log_returns
from scripts import compare_index_source as compare
from tests.return_range_helpers import bar, weekdays_after

SHORT = 420
FULL = 2306


@lru_cache(maxsize=2)
def synthetic(count: int) -> tuple[tuple[date, str], ...]:
    """A seeded walk on weekdays from the first day of the range."""
    days = [compare.START, *weekdays_after(compare.START, count - 1)]
    rng = random.Random(7)
    close = 31234.5678
    rows = []
    for day in days:
        close *= math.exp(rng.gauss(0, 0.01))
        rows.append((day, f"{close:.4f}"))
    return tuple(rows)


def bars_of(rows: Sequence[tuple[date, str]]) -> list[PriceBar]:
    fetched = datetime(2026, 12, 26, tzinfo=UTC)
    return [bar(day, close, as_of=fetched) for day, close in rows]


def answering(bars: list[PriceBar], calls: list[tuple[str, date, date]] | None = None) -> Any:
    def fetch(symbol: str, start: date, end: date) -> ProviderResult:
        if calls is not None:
            calls.append((symbol, start, end))
        return ProviderResult(
            bars=bars,
            status=DataStatus.BACKUP,
            as_of=datetime(2026, 12, 26, tzinfo=UTC),
            source="yfinance",
            staleness_minutes=0,
        )

    return fetch


class Run:
    def __init__(self, tmp_path: Path, count: int = SHORT) -> None:
        self.official = tmp_path / "official.csv"
        lines = [f"{day.isoformat()},{close}\n" for day, close in synthetic(count)]
        self.official.write_text("date,close\n" + "".join(lines), encoding="utf-8")
        self.out = tmp_path / "out" / "summary.json"

    def __call__(self, fetch: Any, *extra: str) -> int:
        return compare.main(
            ["--out", str(self.out), "--official", str(self.official), *extra],
            fetch=fetch,
            commit_reader=lambda: "c0ffee",
            clock=lambda: datetime(2026, 12, 26, 3, 4, 5, tzinfo=UTC),
        )

    def summary(self) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(self.out.read_text(encoding="utf-8"))
        return loaded


def numbers(node: object) -> Iterator[float]:
    if isinstance(node, dict):
        for value in node.values():
            yield from numbers(value)
    elif isinstance(node, list):
        for value in node:
            yield from numbers(value)
    elif isinstance(node, float):
        yield node


def assert_no_values(run: Run, text: str, bars: Sequence[PriceBar]) -> None:
    """Neither an index value nor a range bound or return of either series is shown."""
    everything = text + (run.out.read_text(encoding="utf-8"))
    closes = [float(c) for _, c in synthetic(SHORT)] + [float(b.close) for b in bars]
    for close in closes:
        assert str(int(close)) + "." not in everything
    forbidden: list[float] = []
    for series in ([float(c) for _, c in synthetic(SHORT)], [float(b.close) for b in bars]):
        logret = log_returns(series)
        for t in range(300, len(series), 7):
            for interval in intervals_at(logret, t, 5) or ():
                for bound in (interval.lower_logret, interval.upper_logret):
                    forbidden += [bound, bound * 100]
        forbidden += [float(x) for x in logret[1:]] + [float(x) * 100 for x in logret[1:]]
    for number in numbers(run.summary()):
        assert all(abs(number - value) > 1e-9 for value in forbidden if abs(value) > 1e-3)


def test_identical_series(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = Run(tmp_path)
    calls: list[tuple[str, date, date]] = []
    bars = bars_of(synthetic(SHORT))

    assert run(answering(bars, calls)) == 0

    assert calls == [("^TWII", date(2017, 7, 3), date(2026, 12, 15))]
    summary = run.summary()
    assert summary["status"] == "compared"
    assert summary["conditions"] == {
        "symbol": "^TWII",
        "start": "2017-07-03",
        "end": "2026-12-15",
        "attempts": 1,
        "max_attempts": 1,
    }
    assert summary["provenance"]["commit"] == "c0ffee"
    assert summary["provenance"]["fetched_at_utc"] == "2026-12-26T03:04:05+00:00"
    assert len(summary["provenance"]["official_sha256"]) == 64
    assert summary["limitation"] == (
        "兩個來源不同，差距小不代表與研究結果等同；"
        "本結果未檢查使用者電腦內已存的資料，也不代表預測準確。"
    )
    dates = summary["dates"]
    assert dates["official_rows"] == dates["yahoo_rows"] == dates["common_dates"] == SHORT
    assert dates["official_only"] == dates["yahoo_only"] == []
    assert dates["whole_series_shifted_one_day"] is False
    assert summary["close_gap_bp"]["all_common"]["max"] == 0
    assert summary["close_gap_bp"]["last_250_common"]["days"] == 250
    assert summary["close_gap_bp"]["top10"] == []
    assert dates["range_complete"] is True
    assert summary["self_check"] == {"passed": True, "problems": []}
    ranges = summary["ranges"]
    assert ranges["comparable_days"] > 0
    assert ranges["due_date_differs"] == 0
    assert set(ranges["methods"]) == set(compare.METHODS)
    for row in ranges["methods"].values():
        assert row["bound_gap_pp"]["max"] == 0
        assert row["inside_verdict_differs"] == 0
    assert_no_values(run, capsys.readouterr().out, bars)


def test_a_few_days_differ(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = Run(tmp_path)
    rows = list(synthetic(SHORT))
    # One higher, one lower: both are reported as the same kind of gap.
    for index, factor in ((100, 1.002), (400, 0.9995)):
        day, close = rows[index]
        rows[index] = (day, f"{float(close) * factor:.4f}")
    bars = bars_of(rows)

    assert run(answering(bars)) == 0

    closes = run.summary()["close_gap_bp"]
    assert closes["all_common"]["over_1"] == 2
    assert closes["all_common"]["over_10"] == 1
    assert closes["all_common"]["max"] == pytest.approx(19.98, abs=0.01)
    assert closes["last_250_common"]["max"] == pytest.approx(5, abs=0.01)
    assert [item["date"] for item in closes["top10"]] == [
        rows[100][0].isoformat(),
        rows[400][0].isoformat(),
    ]
    assert all(item["abs_bp"] > 0 for item in closes["top10"])
    for row in run.summary()["ranges"]["methods"].values():
        gap = row["bound_gap_pp"]
        assert gap["max"] >= gap["p99"] >= 0
        assert gap["over_0_01"] >= gap["over_0_05"] >= gap["over_0_1"] >= 0
        # A total only: nothing about above / below or which side was inside.
        assert set(row) == {"bound_gap_pp", "inside_verdict_differs"}
        assert isinstance(row["inside_verdict_differs"], int)
    volatility_scaled = run.summary()["ranges"]["methods"][compare.METHODS[-1]]
    assert volatility_scaled["bound_gap_pp"]["max"] > 0
    assert all(number >= 0 for number in numbers(run.summary()))
    assert_no_values(run, capsys.readouterr().out, bars)


def test_extra_missing_duplicate_and_weekend_days(tmp_path: Path) -> None:
    run = Run(tmp_path)
    rows = list(synthetic(SHORT))
    saturday = rows[4][0] + timedelta(days=1)
    assert saturday.weekday() == 5
    missing = rows.pop(380)[0]
    rows.insert(5, (saturday, rows[4][1]))
    rows.insert(11, rows[10])

    assert run(answering(bars_of(rows))) == 0

    dates = run.summary()["dates"]
    assert dates["official_only"] == [missing.isoformat()]
    assert dates["yahoo_only"] == [saturday.isoformat()]
    assert (dates["official_only_count"], dates["yahoo_only_count"]) == (1, 1)
    assert dates["one_sided_total"] == 2
    assert dates["row_count_diff"] == 0
    # Both sit in the last 250 official sessions except the early Saturday.
    assert dates["recent_window"]["official_only"] == 1
    assert dates["recent_window"]["yahoo_only"] == 0
    assert run.summary()["self_check"]["passed"] is True
    assert dates["yahoo_duplicate_date_rows"] == 1
    assert dates["yahoo_weekend_rows"] == 1
    assert dates["yahoo_rows"] == SHORT + 1
    assert dates["whole_series_shifted_one_day"] is False
    # The repeated date is a date_gap for the ledger job too.
    assert run.summary()["quality_d6"]["checks"]["date_gap"] == "fail"
    assert run.summary()["ranges"]["due_date_differs"] > 0


@pytest.mark.parametrize("step", [-1, 1])
def test_a_series_shifted_by_one_day(tmp_path: Path, step: int) -> None:
    run = Run(tmp_path)
    rows = [(day + timedelta(days=step), close) for day, close in synthetic(SHORT)]

    assert run(answering(bars_of(rows))) == 0

    assert run.summary()["dates"]["whole_series_shifted_one_day"] is True


def test_quality_checks_pass_on_a_full_history(tmp_path: Path) -> None:
    run = Run(tmp_path, FULL)

    assert run(answering(bars_of(synthetic(FULL)))) == 0

    quality = run.summary()["quality_d6"]
    assert quality["passed"] is True
    assert quality["session_count_diff"] == 0
    assert set(quality["checks"].values()) == {"pass"}


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("demo_data", lambda b: [b[0].model_copy(update={"source": "demo_synthetic"}), *b[1:]]),
        ("date_gap", lambda b: [*b[:100], *b[140:]]),
        (
            "large_return",
            lambda b: [*b[:100], b[100].model_copy(update={"close": b[99].close * 2}), *b[101:]],
        ),
        ("history_incomplete", lambda b: b),
    ],
)
def test_each_quality_check_is_reported_alone(tmp_path: Path, name: str, change: Any) -> None:
    run = Run(tmp_path)

    assert run(answering(change(bars_of(synthetic(SHORT))))) == 0

    quality = run.summary()["quality_d6"]
    assert quality["passed"] is False
    assert quality["checks"][name] == "fail"
    expected_failures = {name, "history_incomplete"}
    assert quality["checks"]["insufficient_samples"] == "pass"
    assert {k for k, v in quality["checks"].items() if v == "fail"} == expected_failures


def test_an_unusable_close(tmp_path: Path) -> None:
    run = Run(tmp_path)
    bars = bars_of(synthetic(SHORT))
    bars[100] = bars[100].model_copy(update={"close": bars[100].close * 0})

    assert run(answering(bars)) == 0

    summary = run.summary()
    assert summary["quality_d6"]["checks"]["nonpositive_close"] == "fail"
    assert summary["quality_d6"]["checks"]["large_return"] == "not_evaluated"
    assert summary["dates"]["yahoo_unusable_close_dates"] == [bars[100].date.isoformat()]
    assert summary["ranges"] == {"status": "not_computed_unusable_close"}
    assert summary["quality_d6"]["checks"]["insufficient_samples"] == "not_evaluated"
    assert summary["self_check"]["passed"] is False
    assert "missing:ranges/comparable_days" in summary["self_check"]["problems"]


def unavailable(symbol: str, start: date, end: date) -> ProviderResult:
    return ProviderResult(
        bars=[],
        status=DataStatus.UNAVAILABLE,
        as_of=datetime(2026, 12, 26, tzinfo=UTC),
        source="yfinance",
        staleness_minutes=None,
        reason="yfinance 回報錯誤：31234.5678",
    )


def raising(symbol: str, start: date, end: date) -> ProviderResult:
    logging.getLogger("app.data.providers.yfinance").error("row 31234.5678")
    raise RuntimeError("close 31234.5678")


@pytest.mark.parametrize(
    ("fetch", "failure"),
    [(unavailable, "source_unavailable"), (raising, "exception:RuntimeError")],
)
@pytest.mark.parametrize("attempts", [1, 2])
def test_a_failed_fetch(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    fetch: Any,
    failure: str,
    attempts: int,
) -> None:
    run = Run(tmp_path)
    calls: list[str] = []

    def counted(symbol: str, start: date, end: date) -> ProviderResult:
        calls.append(symbol)
        result: ProviderResult = fetch(symbol, start, end)
        return result

    assert run(counted, "--attempts", str(attempts)) == 1

    assert len(calls) == attempts
    summary = run.summary()
    assert summary["status"] == "fetch_failed"
    assert summary["failure"] == failure
    assert summary["conditions"]["attempts"] == attempts
    assert not {"dates", "close_gap_bp", "quality_d6", "ranges"} & set(summary)
    shown = capsys.readouterr().out + run.out.read_text(encoding="utf-8") + caplog.text
    assert "31234" not in shown


def test_an_analysis_error_shows_only_its_class(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise ValueError("close 31234.5678")

    monkeypatch.setattr(compare, "compare_closes", broken)
    run = Run(tmp_path)

    assert run(answering(bars_of(synthetic(SHORT)))) == 3

    assert run.summary()["failure"] == "exception:ValueError"
    assert "31234" not in capsys.readouterr().out + run.out.read_text(encoding="utf-8")


def test_an_existing_result_is_kept_and_nothing_is_fetched(tmp_path: Path) -> None:
    run = Run(tmp_path)
    run.out.parent.mkdir()
    run.out.write_text("earlier", encoding="utf-8")
    calls: list[tuple[str, date, date]] = []

    assert run(answering(bars_of(synthetic(SHORT)), calls)) == 2

    assert calls == []
    assert run.out.read_text(encoding="utf-8") == "earlier"


def test_an_unknown_commit_stops_before_the_fetch(tmp_path: Path) -> None:
    run = Run(tmp_path)

    def no_git() -> str:
        raise OSError("no git")

    code = compare.main(
        ["--out", str(run.out), "--official", str(run.official)],
        fetch=raising,
        commit_reader=no_git,
    )

    assert code == 2
    assert not run.out.exists()


def test_too_few_samples_is_a_d6_failure() -> None:
    quality = compare.check_quality(bars_of(synthetic(200)))

    assert quality["passed"] is False
    assert quality["checks"]["insufficient_samples"] == "fail"


def test_the_official_closes_against_themselves_give_the_baseline(tmp_path: Path) -> None:
    """The quant standard's baselines: 1,987 origins, three Saturdays, the recent window."""
    closes, _ = compare.load_official(compare.OFFICIAL_CSV)
    bars = bars_of([(day, str(close)) for day, close in closes.items()])
    out = tmp_path / "summary.json"

    code = compare.main(["--out", str(out)], fetch=answering(bars), commit_reader=lambda: "c0ffee")

    summary = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0
    assert summary["ranges"]["comparable_days"] == 1987
    assert summary["dates"]["yahoo_weekend_rows"] == 3
    assert summary["dates"]["recent_window"]["start"] == "2025-12-03"
    assert summary["quality_d6"]["passed"] is True
    assert summary["self_check"]["passed"] is True


def test_the_output_keys_are_locked(tmp_path: Path) -> None:
    run = Run(tmp_path)
    assert run(answering(bars_of(synthetic(SHORT)))) == 0
    summary = run.summary()

    assert set(summary) == {
        "status",
        "conditions",
        "provenance",
        "limitation",
        "dates",
        "close_gap_bp",
        "quality_d6",
        "ranges",
        "self_check",
    }
    assert set(summary["dates"]) == {
        "official_rows",
        "yahoo_rows",
        "yahoo_distinct_dates",
        "row_count_diff",
        "common_dates",
        "yahoo_first_date",
        "yahoo_last_date",
        "range_complete",
        "official_only",
        "official_only_count",
        "yahoo_only",
        "yahoo_only_count",
        "one_sided_total",
        "recent_window",
        "yahoo_duplicate_date_rows",
        "yahoo_weekend_rows",
        "yahoo_unusable_close_dates",
        "whole_series_shifted_one_day",
    }
    assert set(summary["ranges"]) == {
        "status",
        "comparable_days",
        "due_date_differs",
        "methods",
    }
    assert set(summary["quality_d6"]["checks"]) == set(compare._D6_CHECKS)


@pytest.mark.parametrize(
    ("path", "value", "problem"),
    [
        ("dates/yahoo_weekend_rows", None, "missing:dates/yahoo_weekend_rows"),
        ("dates/row_count_diff", 1, "row_count_diff"),
        ("ranges/due_date_differs", 1, "due_date_differs"),
        ("close_gap_bp/all_common/over_10", 1, "close_gap_counts"),
        (
            "ranges/methods/ewma-fhs-1.0/bound_gap_pp/over_0_1",
            1,
            "bound_gap_counts:ewma-fhs-1.0",
        ),
    ],
)
def test_the_self_check_names_a_contradiction(
    tmp_path: Path, path: str, value: int | None, problem: str
) -> None:
    run = Run(tmp_path)
    assert run(answering(bars_of(synthetic(SHORT)))) == 0
    summary = run.summary()
    *parents, last = path.split("/")
    node = summary
    for key in parents:
        node = node[key]
    node[last] = value

    assert problem in compare.self_check(summary)


@pytest.mark.parametrize("off", [209, 210])
def test_half_the_days_far_off_counts_as_shifted(off: int) -> None:
    official = {day: Decimal(close) for day, close in synthetic(SHORT)}
    days = sorted(official)
    yahoo = {
        d: official[d] * Decimal("1.002") if i < off else official[d] for i, d in enumerate(days)
    }

    assert compare._shifted_one_day(official, yahoo) is (off == 210)


def test_the_default_official_file_is_the_research_closes() -> None:
    closes, sha256 = compare.load_official(compare.OFFICIAL_CSV)
    assert len(closes) == 2306
    assert len(sha256) == 64


def test_only_the_summary_is_written(tmp_path: Path) -> None:
    run = Run(tmp_path)

    assert run(answering(bars_of(synthetic(SHORT)))) == 0

    written = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert written == {"official.csv", "out/summary.json"}
