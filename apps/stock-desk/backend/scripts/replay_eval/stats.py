"""Statistics: Wilson, circular block bootstrap (single and paired), metrics.

Ported from the research ``stats_lib.py`` and the Phase 0 prototype with the
arithmetic and the random-number consumption unchanged, so a run with the same
seed reproduces the research numbers to the last bit (spec 3.5 item 4).

There is a single index generator, :func:`boot_indices`: every bootstrap here
(the mean of one series, a paired A/B statistic, a group difference) draws its
resampled day indices from it, ``reps`` times ``rng.integers(0, n, n_blocks)``
from a fresh ``numpy.random.default_rng(seed)``. A *paired* bootstrap applies
the same index set to A and B, so the common market noise cancels (spec 1.6).

Minimum sample: a block of length ``>= n / 2`` (``n < 2 * block``) makes every
resample little more than a rotation of the whole series, so the interval
collapses towards the point estimate and looks deceptively narrow. Every
bootstrap here then returns a NaN interval (point estimate kept) instead of a
number; :func:`boot_indices` itself refuses such a request.

Pure numpy / pandas; never imports ``app`` (constraint C2).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

TRADING_DAYS = 252
Z95 = 1.959963984540054

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
Interval = list[float]
NAN = float("nan")


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for ``k`` successes out of ``n``."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (centre - half, centre + half)


def too_short(n: int, block: int) -> bool:
    """``True`` when ``n`` days cannot support blocks of ``block`` days (``n < 2 * block``)."""
    return n < 2 * block


def boot_indices(n: int, block: int, reps: int, seed: int) -> Iterator[npt.NDArray[np.int64]]:
    """Circular block bootstrap index sets (``reps`` of them, each length ``n``)."""
    if too_short(n, block):
        raise ValueError(f"block length {block} needs at least {2 * block} days, got {n}")
    rng = np.random.default_rng(seed)
    n_blocks = int(math.ceil(n / block))
    base = np.arange(block)
    for _ in range(reps):
        starts = rng.integers(0, n, size=n_blocks)
        yield ((starts[:, None] + base[None, :]) % n).ravel()[:n]


def bootstrap_mean(x: Any, block: int, reps: int, seed: int) -> tuple[float, float, float]:
    """``(mean, lo95, hi95)`` of ``x`` by circular block bootstrap."""
    arr = np.asarray(x, dtype=float)
    if too_short(len(arr), block):
        return float(arr.mean()) if len(arr) else NAN, NAN, NAN
    means = np.empty(reps)
    for i, idx in enumerate(boot_indices(len(arr), block, reps, seed)):
        means[i] = arr[idx].mean()
    return float(arr.mean()), float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def paired_stat(
    a: FloatArray,
    b: FloatArray,
    fn: Callable[[FloatArray], float],
    block: int,
    reps: int,
    seed: int,
) -> Interval:
    """``[fn(b) - fn(a), lo95, hi95]`` with A and B resampled on the same days."""
    if too_short(len(a), block):
        return [float(fn(b) - fn(a)), NAN, NAN]
    vals = np.array([fn(b[i]) - fn(a[i]) for i in boot_indices(len(a), block, reps, seed)])
    return [
        float(fn(b) - fn(a)),
        float(np.nanquantile(vals, 0.025)),
        float(np.nanquantile(vals, 0.975)),
    ]


def group_diff(f: FloatArray, g1: BoolArray, g2: BoolArray) -> float:
    """``mean(f[g1]) - mean(f[g2])``; NaN when either group is empty."""
    return float(f[g1].mean() - f[g2].mean()) if g1.any() and g2.any() else float("nan")


def group_diff_boot(
    f: FloatArray, g1: BoolArray, g2: BoolArray, block: int, reps: int, seed: int
) -> Interval:
    """``[group_diff, lo95, hi95]`` by circular block bootstrap."""
    if too_short(len(f), block):
        return [group_diff(f, g1, g2), NAN, NAN]
    vals = np.array(
        [group_diff(f[i], g1[i], g2[i]) for i in boot_indices(len(f), block, reps, seed)]
    )
    return [
        group_diff(f, g1, g2),
        float(np.nanquantile(vals, 0.025)),
        float(np.nanquantile(vals, 0.975)),
    ]


def paired_group_diff_boot(
    f: FloatArray,
    a1: BoolArray,
    a2: BoolArray,
    b1: BoolArray,
    b2: BoolArray,
    block: int,
    reps: int,
    seed: int,
) -> Interval:
    """Paired ``[group_diff_B - group_diff_A, lo95, hi95]`` (S1 discrimination)."""

    def stat(i: npt.NDArray[np.int64]) -> float:
        return group_diff(f[i], b1[i], b2[i]) - group_diff(f[i], a1[i], a2[i])

    if too_short(len(f), block):
        return [stat(np.arange(len(f))), NAN, NAN]
    vals = np.array([stat(i) for i in boot_indices(len(f), block, reps, seed)])
    return [
        stat(np.arange(len(f))),
        float(np.nanquantile(vals, 0.025)),
        float(np.nanquantile(vals, 0.975)),
    ]


def nonoverlap(mask_idx: npt.NDArray[np.int64], h: int) -> list[int]:
    """Greedy non-overlapping sample: keep an index only ``>= h`` after the last kept."""
    kept: list[int] = []
    last = -(10**9)
    for i in mask_idx:
        if i - last >= h:
            kept.append(int(i))
            last = int(i)
    return kept


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe with a zero risk-free rate (NaN when flat)."""
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(TRADING_DAYS)) if sd > 0 else float("nan")


def mdd(x: FloatArray) -> float:
    """Maximum drawdown of the equity curve compounded from daily returns ``x``.

    The running peak starts at the first day's equity, not at the starting 1.0,
    so a loss on the very first day is not counted (ported unchanged from the
    research prototype to stay bit-identical with Phase 0; qa L1).
    """
    eq = np.cumprod(1 + x)
    return float((eq / np.maximum.accumulate(eq) - 1).min())


def max_drawdown(equity: pd.Series) -> tuple[float, str, str]:
    """``(max drawdown, peak date, trough date)`` of an equity curve.

    The peak is taken from the first return day on (the curve has no 1.0
    starting point); see :func:`mdd` (qa L1).
    """
    peak = equity.cummax()
    dd = equity / peak - 1.0
    trough = dd.idxmin()
    start = equity.loc[:trough].idxmax()
    return float(dd.min()), str(pd.Timestamp(start).date()), str(pd.Timestamp(trough).date())


def metrics(daily_ret: pd.Series) -> dict[str, Any]:
    """backtest-protocol standard fields of a daily return series."""
    r = daily_ret.dropna()
    eq = (1 + r).cumprod()
    years = len(r) / TRADING_DAYS
    cagr = eq.iloc[-1] ** (1 / years) - 1 if years > 0 else float("nan")
    sd = r.std(ddof=1)
    vol = sd * math.sqrt(TRADING_DAYS)
    shp = r.mean() / sd * math.sqrt(TRADING_DAYS) if sd > 0 else float("nan")
    downside = r[r < 0]
    dd_std = math.sqrt((downside**2).sum() / len(r)) if len(r) else float("nan")
    sortino = r.mean() / dd_std * math.sqrt(TRADING_DAYS) if dd_std > 0 else float("nan")
    mdd_value, peak, trough = max_drawdown(eq)
    return {
        "start": str(r.index[0].date()),
        "end": str(r.index[-1].date()),
        "days": int(len(r)),
        "total_return": float(eq.iloc[-1] - 1),
        "cagr": float(cagr),
        "ann_vol": float(vol),
        "sharpe_rf0": float(shp),
        "sortino_rf0": float(sortino),
        "max_drawdown": mdd_value,
        "mdd_peak": peak,
        "mdd_trough": trough,
    }


def round_trips(position: pd.Series, gross_ret: pd.Series) -> dict[str, Any]:
    """Trade-level stats for a 0/1 exposure series applied to ``gross_ret``."""
    pos = position.fillna(0).astype(int)
    trips: list[float] = []
    cur: float | None = None
    ret: Any = gross_ret
    for dt, p in pos.items():
        if p == 1 and cur is None:
            cur = 1.0
        if p == 1 and cur is not None:
            cur *= 1 + ret.loc[dt]
        if p == 0 and cur is not None:
            trips.append(cur - 1)
            cur = None
    if cur is not None:
        trips.append(cur - 1)
    if any(math.isnan(t) for t in trips):
        raise ValueError("a round trip spans a missing return (NaN)")
    arr = np.array(trips)
    wins = arr[arr > 0]
    losses = arr[arr <= 0]
    n = len(arr)
    has_payoff = len(wins) and len(losses) and losses.mean() < 0
    return {
        "round_trips": int(n),
        "win_rate": float(len(wins) / n) if n else float("nan"),
        "win_rate_wilson": wilson(len(wins), n) if n else (float("nan"),) * 2,
        "payoff_ratio": float(wins.mean() / -losses.mean()) if has_payoff else float("nan"),
    }
