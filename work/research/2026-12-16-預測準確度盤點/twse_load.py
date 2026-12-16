"""Parse the raw TWSE monthly JSON cache into tidy daily frames.

WARNING (2026-12-16, see work/research/2026-12-16-回測量測工具規格-quant.md
section 2.3): ``load_stock``'s ``adj_close`` / ``event_factor`` are WRONG for
individual stocks and ETFs and must not be used for them.
1. On ex-dividend days TWSE STOCK_DAY publishes the change column as ``X0.00``
   ("not compared"), so ``close - change`` is NOT the reference price: the
   derived factor equals close/prev_close, wiping out the whole market move of
   the ex-date (total return forced to 0 that day), can exceed 1, or is dropped
   as noise when |f - 1| < 1e-3.
2. Factors are computed before ``longest_contiguous`` is applied, so the first
   row of the kept span can carry a spurious cross-gap factor.
Split days (note ``**``) are fine: there the change is relative to the
adjusted reference price. Index loaders (``load_taiex``, ``load_taiex_tr``)
are unaffected. The rest of this docstring describes the original intent.

Only official TWSE pages are read (see fetch_twse.py). Nothing is interpolated:
a day missing from the official pages is simply absent.

Stock prices: TWSE STOCK_DAY gives raw (unadjusted) prices plus the change
versus the exchange's own reference price. On ex-dividend / ex-rights / split
days the reference price is not the previous close, so the back-adjustment
factor for day t is ``reference_t / close_{t-1}`` with
``reference_t = close_t - change_t``. This uses only information published on
day t (the reference price is announced before day t's open), so building a
total-return series this way is point-in-time for any decision taken at or
after day t's close.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd


def _roc_date(text: str) -> date:
    y, m, d = (int(x) for x in text.strip().split("/"))
    return date(y + 1911, m, d)


def _num(text: str) -> float:
    t = text.strip().replace(",", "")
    if t in {"", "--", "---", "X"}:
        return float("nan")
    return float(t)


def _pages(raw_dir: Path, kind: str, key: str):
    for path in sorted((raw_dir / kind / key).glob("*.json")):
        doc = json.loads(path.read_bytes())
        if doc.get("stat") != "OK":
            continue
        yield doc


def load_taiex(raw_dir: Path) -> pd.DataFrame:
    rows = []
    for doc in _pages(raw_dir, "taiex", "taiex"):
        for r in doc["data"]:
            rows.append((_roc_date(r[0]), _num(r[1]), _num(r[2]), _num(r[3]), _num(r[4])))
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"])
    return _finish(df)


def load_taiex_tr(raw_dir: Path) -> pd.DataFrame:
    rows = []
    for doc in _pages(raw_dir, "taiex_tr", "taiex_tr"):
        for r in doc["data"]:
            rows.append((_roc_date(r[0]), _num(r[1])))
    df = pd.DataFrame(rows, columns=["date", "tr"])
    return _finish(df)


_CHANGE = re.compile(r"^\s*(X)?\s*([+-])?\s*([0-9,.]+)\s*$")


def load_stock(raw_dir: Path, symbol: str) -> pd.DataFrame:
    """Raw OHLCV plus ``adj_close`` (dividends, rights and splits folded in)."""
    rows = []
    for doc in _pages(raw_dir, "stock", symbol):
        for r in doc["data"]:
            raw_change = r[7]
            m = _CHANGE.match(raw_change.replace("<p style= color:red>", "").replace("</p>", ""))
            change = float("nan")
            flagged = False
            if m:
                flagged = m.group(1) == "X"
                sign = -1.0 if m.group(2) == "-" else 1.0
                change = sign * float(m.group(3).replace(",", ""))
            rows.append(
                (
                    _roc_date(r[0]),
                    _num(r[3]),
                    _num(r[4]),
                    _num(r[5]),
                    _num(r[6]),
                    _num(r[1]),
                    change,
                    flagged,
                    r[9].strip() if len(r) > 9 else "",
                )
            )
    df = pd.DataFrame(
        rows,
        columns=["date", "open", "high", "low", "close", "volume", "change", "x_flag", "note"],
    )
    df = _finish(df)
    prev_close = df["close"].shift(1)
    reference = df["close"] - df["change"]
    factor = reference / prev_close
    # Only treat a day as a corporate-action day when the reference price
    # differs from the previous close by more than rounding (tick) noise.
    is_event = (factor - 1.0).abs() > 1e-3
    factor = factor.where(is_event & factor.notna() & (factor > 0), 1.0)
    df["event_factor"] = factor
    # Total-return index: r_t = close_t / reference_t on event days, else close_t / close_{t-1}.
    gross = (df["close"] / (prev_close * df["event_factor"])).fillna(1.0)
    df["adj_close"] = df["close"].iloc[0] * gross.cumprod()
    return df


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])
    return df


def quality_report(df: pd.DataFrame, value_col: str) -> dict[str, object]:
    """Data-quality summary: span, gaps, duplicates, non-positive values."""
    gaps = df["date"].diff().dt.days
    return {
        "rows": int(len(df)),
        "first": str(df["date"].iloc[0].date()) if len(df) else None,
        "last": str(df["date"].iloc[-1].date()) if len(df) else None,
        "duplicates": int(df["date"].duplicated().sum()),
        "nonpositive_or_nan": int((~(df[value_col] > 0)).sum()),
        "max_calendar_gap_days": int(gaps.max()) if len(df) > 1 else None,
        "future_dates": int((df["date"] > pd.Timestamp(date.today())).sum()),
        "abs_daily_logret_gt_10pct": int((np.log(df[value_col]).diff().abs() > 0.10).sum()),
    }


def longest_contiguous(df: pd.DataFrame, max_gap_days: int = 20) -> pd.DataFrame:
    """Keep the longest run of rows with no calendar gap above ``max_gap_days``
    (the cache may hold separate download ranges; windows must not span a hole)."""
    if df.empty:
        return df
    breaks = df["date"].diff().dt.days.fillna(0) > max_gap_days
    run_id = breaks.cumsum()
    best = run_id.value_counts().idxmax()
    return df[run_id == best].reset_index(drop=True)
