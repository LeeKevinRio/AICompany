"""Synthetic TWSE caches and shortcuts for the ``scripts.replay_eval`` tests.

Everything is generated offline: a seeded random walk for one stock and for
the TAIEX index, written as the same monthly JSON pages TWSE serves
(``stock/<sym>/<yyyymm>.json``, ``taiex/taiex/<yyyymm>.json``), so the tests go
through the real parser. Ex-dividend days print ``X0.00`` in the change
column exactly like STOCK_DAY.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.replay_eval import compare, twse_raw
from scripts.replay_eval import replay_advice as ra

AS_OF = datetime(2026, 12, 16, tzinfo=UTC)
SPEC_A = ra.ReplaySpec("A", frozenset({"split"}), True)
SPEC_B = ra.ReplaySpec("B", frozenset({"split", "div"}), True, "A")
SPECS = (SPEC_A, SPEC_B)
#: Small but complete parameters for the tests (spec C5: keep bootstraps tiny).
FAST = compare.Params(reps=40, v2_samples=4, v3_cutoffs=1, v6_samples=5, min_card_span_days=30)


@dataclass(frozen=True)
class DatedBar:
    """Just a dated stand-in for ``PriceBar`` (V1 assertion tests)."""

    date: date


@dataclass
class Synthetic:
    """A generated cache: business days, stock closes, index closes, events."""

    dates: list[pd.Timestamp]
    close: list[float]
    taiex: list[float]
    x_days: list[int] = field(default_factory=list)
    split_day: int | None = None


def _roc(d: pd.Timestamp) -> str:
    return f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"


def _fmt(x: float) -> str:
    return f"{x:,.2f}"


def make_synthetic(
    n: int = 440,
    seed: int = 11,
    x_days: Sequence[int] = (150, 400, 415),
    dividend: float = 0.04,
    split_day: int | None = None,
    start: str = "2020-01-01",
) -> Synthetic:
    """A trending random walk with dividends dropping the close on ``x_days``."""
    rng = np.random.default_rng(seed)
    dates = list(pd.bdate_range(start, periods=n))
    market = rng.normal(0.0006, 0.010, n)
    own = market + rng.normal(0.0, 0.004, n)
    taiex = list(10000.0 * np.cumprod(1.0 + market))
    close = []
    level = 100.0
    for i in range(n):
        level *= 1.0 + own[i]
        if i in x_days:
            level *= 1.0 - dividend
        if split_day is not None and i == split_day:
            level /= 4.0
        close.append(round(level, 2))
    return Synthetic(dates, close, taiex, list(x_days), split_day)


def stock_rows(s: Synthetic) -> list[tuple[pd.Timestamp, list[str]]]:
    rows = []
    rng = np.random.default_rng(5)
    for i, d in enumerate(s.dates):
        c = s.close[i]
        prev = s.close[i - 1] if i else c
        o = round(prev * (1 + rng.normal(0, 0.002)), 2) if i else c
        if s.split_day is not None and i == s.split_day:
            o = c
        h = round(max(o, c) * 1.004, 2)
        lo = round(min(o, c) * 0.996, 2)
        if i in s.x_days:
            change = "X0.00"
        elif s.split_day is not None and i == s.split_day:
            ref = round(prev / 4.0, 2)
            change = f"{c - ref:+.2f}"
        else:
            diff = c - prev
            change = " 0.00" if abs(diff) < 0.005 else f"{diff:+.2f}"
        vol = int(1_000_000 + rng.integers(0, 500_000))
        note = "**" if s.split_day is not None and i == s.split_day else ""
        row = [
            _roc(d),
            f"{vol:,}",
            f"{vol * 100:,}",
            _fmt(o),
            _fmt(h),
            _fmt(lo),
            _fmt(c),
            change,
            "1,000",
            note,
        ]
        rows.append((d, row))
    return rows


def taiex_rows(s: Synthetic) -> list[tuple[pd.Timestamp, list[str]]]:
    rows = []
    for i, d in enumerate(s.dates):
        c = s.taiex[i]
        o = s.taiex[i - 1] if i else c
        rows.append(
            (d, [_roc(d), _fmt(o), _fmt(max(o, c) * 1.002), _fmt(min(o, c) * 0.998), _fmt(c)])
        )
    return rows


def _write_pages(base: Path, rows: list[tuple[pd.Timestamp, list[str]]]) -> None:
    base.mkdir(parents=True, exist_ok=True)
    by_month: dict[str, list[list[str]]] = {}
    for d, row in rows:
        by_month.setdefault(f"{d.year}{d.month:02d}", []).append(row)
    for month, data in by_month.items():
        doc = {"stat": "OK", "date": f"{month}01", "data": data, "total": len(data)}
        (base / f"{month}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def write_raw_dir(root: Path, s: Synthetic, symbol: str = "0050") -> Path:
    """Write ``s`` as a TWSE cache under ``root``; returns ``root``."""
    _write_pages(root / "stock" / symbol, stock_rows(s))
    _write_pages(root / "taiex" / "taiex", taiex_rows(s))
    return root


def load(root: Path, symbol: str = "0050") -> tuple[pd.DataFrame, pd.DataFrame]:
    st, _ = twse_raw.load_stock(root, symbol)
    tx, _ = twse_raw.load_taiex(root)
    return st, tx


def replayer(symbol: str = "0050") -> ra.Replayer:
    return ra.Replayer(symbol, as_of=AS_OF)


def card_dict(frame: pd.DataFrame, d: pd.Timestamp) -> dict[str, Any]:
    return dict(frame.loc[d])
