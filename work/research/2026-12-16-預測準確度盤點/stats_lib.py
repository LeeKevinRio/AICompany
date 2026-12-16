"""Shared statistics: Wilson interval, block bootstrap, strategy metrics.

Pure numpy / pandas. No product code, no I/O.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def circular_block_bootstrap_mean_diff(
    x: np.ndarray, block: int, reps: int, seed: int
) -> tuple[float, float, float]:
    """CI of mean(x) by circular block bootstrap. ``x`` is a per-day series
    (e.g. hit_model - hit_baseline), so autocorrelation from overlapping
    windows is respected. Returns (point, lo95, hi95)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    rng = np.random.default_rng(seed)
    n_blocks = int(math.ceil(n / block))
    means = np.empty(reps)
    idx_base = np.arange(block)
    for i in range(reps):
        starts = rng.integers(0, n, size=n_blocks)
        idx = ((starts[:, None] + idx_base[None, :]) % n).ravel()[:n]
        means[i] = x[idx].mean()
    return float(x.mean()), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def max_drawdown(equity: pd.Series) -> tuple[float, str, str]:
    peak = equity.cummax()
    dd = equity / peak - 1.0
    trough = dd.idxmin()
    start = equity.loc[:trough].idxmax()
    return float(dd.min()), str(pd.Timestamp(start).date()), str(pd.Timestamp(trough).date())


def metrics(daily_ret: pd.Series) -> dict[str, float | str]:
    r = daily_ret.dropna()
    eq = (1 + r).cumprod()
    years = len(r) / TRADING_DAYS
    cagr = eq.iloc[-1] ** (1 / years) - 1 if years > 0 else float("nan")
    vol = r.std(ddof=1) * math.sqrt(TRADING_DAYS)
    sharpe = r.mean() / r.std(ddof=1) * math.sqrt(TRADING_DAYS) if r.std(ddof=1) > 0 else float("nan")
    downside = r[r < 0]
    dd_std = math.sqrt((downside**2).sum() / len(r)) if len(r) else float("nan")
    sortino = r.mean() / dd_std * math.sqrt(TRADING_DAYS) if dd_std > 0 else float("nan")
    mdd, s, t = max_drawdown(eq)
    return {
        "start": str(r.index[0].date()),
        "end": str(r.index[-1].date()),
        "days": int(len(r)),
        "total_return": float(eq.iloc[-1] - 1),
        "cagr": float(cagr),
        "ann_vol": float(vol),
        "sharpe_rf0": float(sharpe),
        "sortino_rf0": float(sortino),
        "max_drawdown": mdd,
        "mdd_peak": s,
        "mdd_trough": t,
    }


def round_trips(position: pd.Series, gross_ret: pd.Series) -> dict[str, float]:
    """Trade-level stats for a 0/1 exposure series applied to ``gross_ret``."""
    pos = position.fillna(0).astype(int)
    trips = []
    cur = None
    for dt, p in pos.items():
        if p == 1 and cur is None:
            cur = 1.0
        if p == 1:
            cur *= 1 + gross_ret.loc[dt]
        if p == 0 and cur is not None:
            trips.append(cur - 1)
            cur = None
    if cur is not None:
        trips.append(cur - 1)
    trips_arr = np.array(trips)
    wins = trips_arr[trips_arr > 0]
    losses = trips_arr[trips_arr <= 0]
    return {
        "round_trips": int(len(trips_arr)),
        "win_rate": float(len(wins) / len(trips_arr)) if len(trips_arr) else float("nan"),
        "win_rate_wilson": wilson(len(wins), len(trips_arr)) if len(trips_arr) else (float("nan"),) * 2,
        "payoff_ratio": float(wins.mean() / -losses.mean()) if len(wins) and len(losses) and losses.mean() < 0 else float("nan"),
    }
