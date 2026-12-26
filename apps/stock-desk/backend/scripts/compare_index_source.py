"""Compare the product's ^TWII source (Yahoo) with the official TWSE closes, once.

Spec: RC-2267 point 7, tech-architect ruling section 6, risk review RC-2340,
RC-2342 and RC-2343. The only network call is
``YFinanceAdapter.get_index_daily_bars("^TWII", 2017-07-03, 2026-12-15)``: no
cache, no database, no ``.env``. The other side is the official fixture
``tests/fixtures/return_range/taiex_close_20170703_20261215.csv``.

Run from ``apps/stock-desk/backend``::

    uv run --frozen --no-env-file python scripts/compare_index_source.py \
        --out <repo>/work/research/<run date>-指數來源比對/summary.json

Discipline
----------
* Run it **once**, only after the judgement criteria and this program are
  committed and pushed. One successful fetch ends it.
* ``--out`` must not exist: an earlier result is never overwritten. A rerun
  after a code change goes to a new path and both results are kept.
* While the Yahoo host is reachable, do not start the backend, the scheduler or
  an end-to-end run.
* A failed fetch is not retried beyond ``--attempts`` (default 1) and no other
  source is used. Each attempt is one adapter call, inside which the shared
  client may retry a transport error or a 5xx once.
* The summary is all that is written. Yahoo's data and the per-day gaps are
  never stored.

Exit codes: 0 compared (read the JSON; a failed quality check still exits 0),
1 fetch failed, 2 precondition not met (nothing was fetched), 3 internal error.

What the output holds
---------------------
Counts, dates and **absolute** differences only: never an index value, a
return, a range bound, a coverage ratio, a direction or which source is higher.
Definitions are section 2 of
``work/research/2026-12-26-指數來源比對判讀標準-quant.md``. Numbers are not rounded.

* ``status``, ``conditions`` (symbol, start, end, attempts, max_attempts),
  ``provenance`` (commit, official_sha256, fetched_at_utc, source),
  ``limitation`` (fixed sentence). On failure only these plus ``failure``.
* ``dates``: official_rows, yahoo_rows, yahoo_distinct_dates, row_count_diff
  (distinct Yahoo dates minus official rows), common_dates, yahoo_first_date,
  yahoo_last_date, range_complete (both equal the official file's),
  official_only / yahoo_only (lists) with their counts, one_sided_total,
  recent_window (the last 250 official sessions, with the one-sided counts in
  it), yahoo_duplicate_date_rows, yahoo_weekend_rows (the exchange itself
  traded on three Saturdays, so 3 is normal), yahoo_unusable_close_dates,
  whole_series_shifted_one_day.
* ``close_gap_bp``: all_common (days, max, p99, over_1, over_10) and
  last_250_common (days, max, p99); ``top10`` of (date, abs_bp), zero gaps
  left out. A gap is ``abs(ln(yahoo / official)) * 10000``.
* ``quality_d6``: passed, session_count_diff, and pass / fail /
  not_evaluated for each check, using ``app.return_range.job``'s own rules.
* ``ranges``: status, comparable_days (origins where both sources give all
  three methods and a fifth following close), due_date_differs and, per
  method, bound_gap_pp (max, p99, over_0_01, over_0_05, over_0_1) and
  inside_verdict_differs. An origin's bound gap is the larger of the two
  absolute bound differences, in percentage points of log return.
* ``self_check``: passed, and the codes of any missing field or contradiction
  (H-5).

p99 is ``numpy.quantile`` with linear interpolation. When Yahoo repeats a date
the last bar is compared; the quality checks see every bar. "Shifted one day"
holds when pairing Yahoo's closes with the previous or the next official
session gives a larger share of gaps within 1 bp than the same date does, or
when at least half the common dates differ by more than 10 bp.

Limits: the two sources differ, so a small gap is not equivalence with the
research; the data already stored on the user's computer is not checked; this
says nothing about forecast accuracy, and it does not verify Yahoo's timestamp
or timezone fields (N-83).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import subprocess
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import numpy as np

from app.data.interface import DataStatus, PriceBar, ProviderResult
from app.data.providers.yfinance import YFinanceAdapter
from app.data.session_calendar import is_final
from app.return_range import job
from app.return_range.methods import (
    EWMA_FHS,
    EXPANDING,
    HORIZON_SESSIONS,
    ROLLING,
    intervals_at,
    log_returns,
)

SYMBOL: Final = "^TWII"
START: Final = job.HISTORY_START
END: Final = job.HISTORY_CHECK_END
RECENT_DAYS: Final = 250
MAX_ATTEMPTS: Final = 3
METHODS: Final = (EXPANDING, ROLLING, EWMA_FHS)
LIMITATION: Final = (
    "兩個來源不同，差距小不代表與研究結果等同；"
    "本結果未檢查使用者電腦內已存的資料，也不代表預測準確。"
)
BACKEND_ROOT: Final = Path(__file__).resolve().parents[1]
OFFICIAL_CSV: Final = (
    BACKEND_ROOT / "tests" / "fixtures" / "return_range" / "taiex_close_20170703_20261215.csv"
)

#: The adapter's fixed failure messages. Its other messages quote the remote
#: side, so they are never printed.
_FAILURE_CODES: Final = {
    "yfinance 連線逾時或發生錯誤，暫不可用。": "transport_error",
    "yfinance 回應非預期的 HTTP 狀態，暫不可用。": "http_status",
    "yfinance 回應格式無法解析，暫不可用。": "non_json",
    "yfinance 回應缺少預期的 chart 區塊，暫不可用。": "no_chart_block",
}

Fetch = Callable[[str, date, date], ProviderResult]


def fetch_from_yahoo(symbol: str, start: date, end: date) -> ProviderResult:
    with closing(YFinanceAdapter()) as adapter:
        return adapter.get_index_daily_bars(symbol, start, end)


def read_commit() -> str:
    """The commit this program runs from (read-only ``git rev-parse``)."""
    done = subprocess.run(
        ["git", "-C", str(BACKEND_ROOT), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def load_official(path: Path) -> tuple[dict[date, Decimal], str]:
    """``{date: close}`` of the official file within the range, and the file's sha256."""
    raw = path.read_bytes()
    closes: dict[date, Decimal] = {}
    for row in csv.DictReader(raw.decode("utf-8").splitlines()):
        day = date.fromisoformat(row["date"])
        if START <= day <= END:
            closes[day] = Decimal(row["close"])
    if not closes:
        raise ValueError("the official file holds no rows in the range")
    return closes, hashlib.sha256(raw).hexdigest()


def _usable(close: Decimal) -> bool:
    return close.is_finite() and close > 0


def _gap_bp(yahoo: Decimal, official: Decimal) -> float:
    return abs(math.log(float(yahoo) / float(official))) * 10_000


def _spread(values: Sequence[float]) -> dict[str, float | None]:
    if not values:
        return {"max": None, "p99": None}
    return {"max": float(max(values)), "p99": float(np.quantile(values, 0.99))}


def _shifted_one_day(official: dict[date, Decimal], yahoo: dict[date, Decimal]) -> bool | None:
    """Section 2: a neighbouring session fits better than the same date, or half are far off."""
    days = sorted(official)
    aligned: list[list[float]] = []
    for offset in (0, -1, 1):
        aligned.append(
            [
                _gap_bp(yahoo[day], official[days[i + offset]])
                for i, day in enumerate(days)
                if 0 <= i + offset < len(days) and day in yahoo and _usable(yahoo[day])
            ]
        )
    if not all(aligned):
        return None
    same, before, after = (sum(1 for gap in gaps if gap <= 1) / len(gaps) for gaps in aligned)
    far = sum(1 for gap in aligned[0] if gap > 10)
    return before > same or after > same or 2 * far >= len(aligned[0])


def compare_dates(official: dict[date, Decimal], bars: Sequence[PriceBar]) -> dict[str, Any]:
    yahoo = {bar.date: bar.close for bar in bars}
    official_only = sorted(official.keys() - yahoo.keys())
    yahoo_only = sorted(yahoo.keys() - official.keys())
    sessions = sorted(official)
    window_start = sessions[-RECENT_DAYS:][0]
    window_end = sessions[-1]
    recent_missing = sum(1 for d in official_only if window_start <= d <= window_end)
    recent_extra = sum(1 for d in yahoo_only if window_start <= d <= window_end)
    return {
        "official_rows": len(official),
        "yahoo_rows": len(bars),
        "yahoo_distinct_dates": len(yahoo),
        "row_count_diff": len(yahoo) - len(official),
        "common_dates": len(official.keys() & yahoo.keys()),
        "yahoo_first_date": min(yahoo).isoformat(),
        "yahoo_last_date": max(yahoo).isoformat(),
        "range_complete": min(yahoo) == sessions[0] and max(yahoo) == window_end,
        "official_only": [d.isoformat() for d in official_only],
        "official_only_count": len(official_only),
        "yahoo_only": [d.isoformat() for d in yahoo_only],
        "yahoo_only_count": len(yahoo_only),
        "one_sided_total": len(official_only) + len(yahoo_only),
        "recent_window": {
            "start": window_start.isoformat(),
            "end": window_end.isoformat(),
            "official_only": recent_missing,
            "yahoo_only": recent_extra,
            "one_sided_total": recent_missing + recent_extra,
        },
        "yahoo_duplicate_date_rows": len(bars) - len(yahoo),
        "yahoo_weekend_rows": sum(1 for bar in bars if bar.date.weekday() >= 5),
        "yahoo_unusable_close_dates": [
            d.isoformat() for d in sorted(yahoo) if not _usable(yahoo[d])
        ],
        "whole_series_shifted_one_day": _shifted_one_day(official, yahoo),
    }


def compare_closes(official: dict[date, Decimal], bars: Sequence[PriceBar]) -> dict[str, Any]:
    yahoo = {bar.date: bar.close for bar in bars}
    gaps = [
        (day, _gap_bp(yahoo[day], official[day]))
        for day in sorted(official.keys() & yahoo.keys())
        if _usable(yahoo[day])
    ]
    values = [gap for _, gap in gaps]
    recent = values[-RECENT_DAYS:]
    largest = sorted(gaps, key=lambda item: (-item[1], item[0]))[:10]
    return {
        "all_common": {
            "days": len(values),
            **_spread(values),
            "over_1": sum(1 for gap in values if gap > 1),
            "over_10": sum(1 for gap in values if gap > 10),
        },
        "last_250_common": {"days": len(recent), **_spread(recent)},
        "top10": [{"date": day.isoformat(), "abs_bp": gap} for day, gap in largest if gap > 0],
    }


def _final_bars(bars: Sequence[PriceBar]) -> list[PriceBar]:
    return [bar for bar in bars if is_final(job.MARKET, bar.date, bar.as_of)]


def check_quality(bars: Sequence[PriceBar]) -> dict[str, Any]:
    """Each D-6 rule on its own, through the ledger job's own predicates."""
    final = _final_bars(bars)
    pairs = list(zip(final, final[1:], strict=False))
    usable_pairs = [p for p in pairs if not any(job._unusable_close(bar) for bar in p)]
    diff = job._history_diff(final)
    failed = {
        "demo_data": any(bar.source == job.DEMO_SOURCE for bar in bars),
        "nonpositive_close": any(job._unusable_close(bar) for bar in final),
        "date_gap": any(job._gap_too_long(*pair) for pair in pairs),
        "large_return": any(job._move_too_large(*pair) for pair in usable_pairs),
        "history_incomplete": abs(diff) > job.HISTORY_CHECK_TOLERANCE,
    }
    unusable = failed["nonpositive_close"]
    # The job's other way of recording nothing: a method has too few samples.
    failed["insufficient_samples"] = not unusable and (
        not final
        or intervals_at(
            log_returns([float(bar.close) for bar in final]), len(final) - 1, HORIZON_SESSIONS
        )
        is None
    )
    checks = {name: "fail" if bad else "pass" for name, bad in failed.items()}
    if unusable:
        checks["insufficient_samples"] = "not_evaluated"
    # A move across an unusable close cannot be judged, so "pass" would overstate it.
    if len(usable_pairs) < len(pairs) and not failed["large_return"]:
        checks["large_return"] = "not_evaluated"
    return {
        "passed": (
            bool(final)
            and job.quality_problem(bars, final) is None
            and checks["insufficient_samples"] == "pass"
        ),
        "session_count_diff": diff,
        "checks": checks,
    }


@dataclass(frozen=True)
class _Origin:
    bounds: dict[str, tuple[float, float]]
    due: date | None
    inside: dict[str, bool]


def _origins(series: Sequence[tuple[date, float]]) -> dict[date, _Origin]:
    """The product's ranges at every origin of one source, and how each settled."""
    days = [day for day, _ in series]
    logret = log_returns([close for _, close in series])
    found: dict[date, _Origin] = {}
    for t, day in enumerate(days):
        intervals = intervals_at(logret, t, HORIZON_SESSIONS)
        if intervals is None:
            continue
        bounds = {i.method_version: (i.lower_logret, i.upper_logret) for i in intervals}
        due: date | None = None
        inside: dict[str, bool] = {}
        due_index = t + HORIZON_SESSIONS
        if due_index < len(days):
            due = days[due_index]
            realised = float(np.log(series[due_index][1] / series[t][1]))
            inside = {m: low <= realised <= high for m, (low, high) in bounds.items()}
        found[day] = _Origin(bounds, due, inside)
    return found


def compare_ranges(official: dict[date, Decimal], bars: Sequence[PriceBar]) -> dict[str, Any]:
    yahoo = {bar.date: bar.close for bar in _final_bars(bars)}
    if not all(_usable(close) for close in yahoo.values()):
        return {"status": "not_computed_unusable_close"}
    ours = _origins([(day, float(yahoo[day])) for day in sorted(yahoo)])
    theirs = _origins([(day, float(official[day])) for day in sorted(official)])
    comparable = sorted(
        d for d in ours.keys() & theirs.keys() if ours[d].due is not None and theirs[d].due
    )
    methods: dict[str, Any] = {}
    for method in METHODS:
        gaps = [
            max(
                abs(a - b)
                for a, b in zip(ours[d].bounds[method], theirs[d].bounds[method], strict=True)
            )
            * 100
            for d in comparable
        ]
        methods[method] = {
            "bound_gap_pp": {
                **_spread(gaps),
                "over_0_01": sum(1 for gap in gaps if gap > 0.01),
                "over_0_05": sum(1 for gap in gaps if gap > 0.05),
                "over_0_1": sum(1 for gap in gaps if gap > 0.1),
            },
            "inside_verdict_differs": sum(
                1 for d in comparable if ours[d].inside[method] != theirs[d].inside[method]
            ),
        }
    return {
        "status": "computed",
        "comparable_days": len(comparable),
        "due_date_differs": sum(1 for d in comparable if ours[d].due != theirs[d].due),
        "methods": methods,
    }


def _number(node: Any, path: str) -> float | None:
    for key in path.split("/"):  # method names hold dots
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, int | float) else None


_DATE_COUNTS: Final = (
    "official_rows",
    "yahoo_rows",
    "yahoo_distinct_dates",
    "row_count_diff",
    "common_dates",
    "official_only_count",
    "yahoo_only_count",
    "one_sided_total",
    "recent_window/official_only",
    "recent_window/yahoo_only",
    "recent_window/one_sided_total",
    "yahoo_duplicate_date_rows",
    "yahoo_weekend_rows",
)
_REQUIRED_NUMBERS: Final = (
    *(f"dates/{name}" for name in _DATE_COUNTS),
    *(f"close_gap_bp/all_common/{name}" for name in ("days", "max", "p99", "over_1", "over_10")),
    *(f"close_gap_bp/last_250_common/{name}" for name in ("days", "max", "p99")),
    "quality_d6/session_count_diff",
    "ranges/comparable_days",
    "ranges/due_date_differs",
    *(
        f"ranges/methods/{method}/{name}"
        for method in METHODS
        for name in (
            "bound_gap_pp/max",
            "bound_gap_pp/p99",
            "bound_gap_pp/over_0_01",
            "bound_gap_pp/over_0_05",
            "bound_gap_pp/over_0_1",
            "inside_verdict_differs",
        )
    ),
)
_D6_CHECKS: Final = (
    "demo_data",
    "nonpositive_close",
    "date_gap",
    "large_return",
    "history_incomplete",
    "insufficient_samples",
)


def _counts_fit(row: Any, levels: Sequence[tuple[str, float]]) -> bool:
    """Counts do not grow with the threshold, and each is positive exactly when max exceeds it."""
    counts = [row[name] for name, _ in levels]
    return counts == sorted(counts, reverse=True) and all(
        (row[name] > 0) == (row["max"] > level) for name, level in levels
    )


def self_check(summary: dict[str, Any]) -> list[str]:
    """Missing fields and contradictions in a comparison (quant standard H-5), as codes."""
    problems = [f"missing:{p}" for p in _REQUIRED_NUMBERS if _number(summary, p) is None]
    checks = summary.get("quality_d6", {}).get("checks", {})
    problems += [f"missing:quality_d6/checks/{n}" for n in _D6_CHECKS if n not in checks]
    for path in ("dates/range_complete", "dates/whole_series_shifted_one_day"):
        if _number(summary, path) is None:
            problems.append(f"missing:{path}")
    if not isinstance(summary.get("quality_d6", {}).get("passed"), bool):
        problems.append("missing:quality_d6/passed")
    if problems:
        return problems
    dates, ranges = summary["dates"], summary["ranges"]
    if dates["row_count_diff"] != dates["yahoo_only_count"] - dates["official_only_count"]:
        problems.append("row_count_diff")
    if ranges["due_date_differs"] > HORIZON_SESSIONS * dates["one_sided_total"]:
        problems.append("due_date_differs")
    if not _counts_fit(summary["close_gap_bp"]["all_common"], (("over_1", 1), ("over_10", 10))):
        problems.append("close_gap_counts")
    levels = (("over_0_01", 0.01), ("over_0_05", 0.05), ("over_0_1", 0.1))
    for method, row in ranges["methods"].items():
        if not _counts_fit(row["bound_gap_pp"], levels):
            problems.append(f"bound_gap_counts:{method}")
    return problems


def _fetch_bars(fetch: Fetch, attempts: int) -> tuple[list[PriceBar], int, str | None]:
    """``(bars, attempts used, failure code)``."""
    failure = "source_unavailable"
    for used in range(1, attempts + 1):
        try:
            result = fetch(SYMBOL, START, END)
        except Exception as exc:  # the message may quote data: keep the class name only
            failure = f"exception:{type(exc).__name__}"
            continue
        if result.status is not DataStatus.UNAVAILABLE and result.bars:
            return sorted(result.bars, key=lambda bar: bar.date), used, None
        failure = _FAILURE_CODES.get(result.reason or "", "source_unavailable")
    return [], attempts, failure


def _summary_lines(summary: dict[str, Any]) -> list[str]:
    """The short terminal form: counts, verdicts and maxima."""
    conditions = summary["conditions"]
    lines = [f"status={summary['status']} attempts={conditions['attempts']}"]
    if summary["status"] == "fetch_failed":
        lines.append(f"failure={summary['failure']}")
    elif summary["status"] == "compared":
        dates, closes = summary["dates"], summary["close_gap_bp"]
        quality, ranges = summary["quality_d6"], summary["ranges"]
        lines.append(
            f"rows official={dates['official_rows']} yahoo={dates['yahoo_rows']} "
            f"official_only={dates['official_only_count']} "
            f"yahoo_only={dates['yahoo_only_count']} "
            f"recent_one_sided={dates['recent_window']['one_sided_total']} "
            f"range_complete={dates['range_complete']} "
            f"duplicates={dates['yahoo_duplicate_date_rows']} "
            f"weekend={dates['yahoo_weekend_rows']} "
            f"shifted={dates['whole_series_shifted_one_day']}"
        )
        for name in ("all_common", "last_250_common"):
            lines.append(f"close_gap_bp {name} max={closes[name]['max']} p99={closes[name]['p99']}")
        checks = " ".join(f"{name}={verdict}" for name, verdict in quality["checks"].items())
        lines.append(f"d6 passed={quality['passed']} {checks}")
        lines.append(
            f"ranges {ranges['status']} comparable_days={ranges.get('comparable_days')} "
            f"due_date_differs={ranges.get('due_date_differs')}"
        )
        for method, row in ranges.get("methods", {}).items():
            lines.append(
                f"  {method} bound_gap_pp_max={row['bound_gap_pp']['max']} "
                f"inside_verdict_differs={row['inside_verdict_differs']}"
            )
    if "self_check" in summary:
        lines.append(f"self_check passed={summary['self_check']['passed']}")
    lines.append(LIMITATION)
    return lines


def main(
    argv: Sequence[str] | None = None,
    *,
    fetch: Fetch = fetch_from_yahoo,
    commit_reader: Callable[[], str] = read_commit,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(description="Compare Yahoo ^TWII with the official closes.")
    parser.add_argument("--out", type=Path, required=True, help="summary JSON; must not exist")
    parser.add_argument("--official", type=Path, default=OFFICIAL_CSV)
    parser.add_argument("--commit", help="commit of this program (default: git rev-parse HEAD)")
    parser.add_argument("--attempts", type=int, default=1, choices=range(1, MAX_ATTEMPTS + 1))
    args = parser.parse_args(argv)

    # Everything that can fail without the network fails before the one fetch.
    try:
        official, official_sha256 = load_official(args.official)
        commit = args.commit or commit_reader()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        handle = args.out.open("x", encoding="utf-8")
    except FileExistsError:
        print("precondition failed: --out already exists; results are never overwritten")
        return 2
    except Exception as exc:
        print(f"precondition failed: {type(exc).__name__}")
        return 2

    # Library log lines and tracebacks may quote rows, so none are let through.
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with handle:
            bars, used, failure = _fetch_bars(fetch, args.attempts)
            summary: dict[str, Any] = {
                "status": "fetch_failed" if failure else "compared",
                "conditions": {
                    "symbol": SYMBOL,
                    "start": START.isoformat(),
                    "end": END.isoformat(),
                    "attempts": used,
                    "max_attempts": args.attempts,
                },
                "provenance": {
                    "commit": commit,
                    "official_sha256": official_sha256,
                    "fetched_at_utc": clock().astimezone(UTC).isoformat(timespec="seconds"),
                    "source": YFinanceAdapter.source_id,
                },
                "limitation": LIMITATION,
            }
            code = 0
            if failure:
                summary["failure"] = failure
                code = 1
            else:
                try:
                    summary.update(
                        dates=compare_dates(official, bars),
                        close_gap_bp=compare_closes(official, bars),
                        quality_d6=check_quality(bars),
                        ranges=compare_ranges(official, bars),
                    )
                    problems = self_check(summary)
                    summary["self_check"] = {"passed": not problems, "problems": problems}
                except Exception as exc:
                    summary["status"] = "internal_error"
                    summary["failure"] = f"exception:{type(exc).__name__}"
                    code = 3
            json.dump(summary, handle, ensure_ascii=False, indent=2, allow_nan=False)
            handle.write("\n")
    finally:
        logging.disable(previous)
    if summary["status"] == "internal_error":
        print(f"status=internal_error failure={summary['failure']}")
    else:
        print("\n".join(_summary_lines(summary)))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
