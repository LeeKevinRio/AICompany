"""Three interval methods for h-session log returns, and their score. Pure numpy, no IO.

A statement-by-statement port of the research script ``range_lib.py`` (sha256
``13020f98a13f6a1a6acd2f8b31d3b7cea4d994ba1a6fec42216529d54155ee52``). The order
of the floating point operations is part of the method: do not vectorise the
EWMA recursion or move it to pandas. Changing any constant is a new
``method_version``, never an edit of an existing one.

Convention: ``logret[i]`` is the log return from close ``i-1`` to close ``i``
(``logret[0]`` is NaN). An origin ``t`` indexes closes, its target is
``logret[t+1] + ... + logret[t+h]``, and a range at ``t`` reads ``logret[:t+1]``
only.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np

LAMBDA: Final = 0.94
WINDOW: Final = 500
MIN_SAMPLES: Final = 250
WARMUP: Final = 60
HORIZON_SESSIONS: Final = 5
NOMINAL_COVERAGE: Final = 0.80
PROBS: Final = (0.1, 0.9)

#: C in the research: quantiles of the whole realised history.
EXPANDING: Final = "expanding-quantile-1.0"
#: A in the research: quantiles of the last ``WINDOW`` realised targets.
ROLLING: Final = "rolling500-quantile-1.0"
#: B in the research: volatility-scaled quantiles (filtered historical simulation).
EWMA_FHS: Final = "ewma-fhs-1.0"
#: The only candidate; the other two are recorded as references.
CANDIDATE: Final = EWMA_FHS


@dataclass(frozen=True)
class Interval:
    """One method's range at one origin, in log-return units."""

    method_version: str
    lower_logret: float
    upper_logret: float
    sigma_daily: float | None  # EWMA_FHS only
    q_low: float  # EWMA_FHS: quantiles of z; otherwise the same as lower / upper
    q_high: float
    sample_size: int


def log_returns(closes: Sequence[float]) -> np.ndarray:
    """``[nan, diff(log(close))]``; raises on a close that is not finite and positive."""
    c = np.asarray(closes, dtype=float)
    if not (np.isfinite(c) & (c > 0)).all():
        raise ValueError("closes must be finite and positive")
    if len(c) == 0:
        return np.empty(0)
    return np.concatenate([[np.nan], np.diff(np.log(c))])


def horizon_targets(logret: np.ndarray, h: int) -> np.ndarray:
    """``out[t]`` = sum of ``logret[t+1..t+h]``; NaN where not realised inside ``logret``."""
    if h < 1:
        raise ValueError("h must be at least 1")
    out = np.full(len(logret), np.nan)
    if len(logret) <= h:
        return out
    c = np.cumsum(np.nan_to_num(logret))
    out[: len(logret) - h] = c[h:] - c[: len(logret) - h]
    return out


def ewma_sigma(logret: np.ndarray) -> np.ndarray:
    """EWMA daily volatility; ``out[t]`` uses ``logret[1..t]``. NaN before the warm-up."""
    out = np.full(len(logret), np.nan)
    if len(logret) <= WARMUP:
        return out
    v = float(np.mean(logret[1 : WARMUP + 1] ** 2))
    out[WARMUP] = math.sqrt(v)
    for i in range(WARMUP + 1, len(logret)):
        v = LAMBDA * v + (1 - LAMBDA) * logret[i] ** 2
        out[i] = math.sqrt(v)
    return out


def intervals_at(logret: np.ndarray, t: int, h: int) -> tuple[Interval, ...] | None:
    """The three ranges at origin ``t`` (C, A, B order), or ``None`` when any lacks data."""
    r = logret[: t + 1]  # nothing below may touch ``logret`` again
    if t < 0 or len(r) != t + 1:
        raise ValueError("t is outside the series")
    if h < 1:
        raise ValueError("h must be at least 1")
    if not np.isfinite(r[1:]).all():
        # horizon_targets would silently count a missing return as zero.
        raise ValueError("log returns up to t must be finite")
    last = t - h  # newest origin whose target is already realised
    if last + h > t:
        raise RuntimeError("look-ahead: a target realised after t would be read")
    if last < 0:
        return None

    hist = horizon_targets(r, h)[: last + 1]
    if not np.isfinite(hist).all():
        raise RuntimeError("a realised target is not finite")
    if len(hist) < MIN_SAMPLES:
        return None
    recent = hist[-WINDOW:]
    c_low, c_high = (float(q) for q in np.quantile(hist, PROBS))
    a_low, a_high = (float(q) for q in np.quantile(recent, PROBS))

    sigma = ewma_sigma(r)
    with np.errstate(divide="ignore", invalid="ignore"):  # zero volatility: dropped below
        z = hist / (sigma[: last + 1] * math.sqrt(h))
    z = z[np.isfinite(z)][-WINDOW:]
    sigma_t = float(sigma[t])
    if len(z) < MIN_SAMPLES or not math.isfinite(sigma_t) or sigma_t <= 0:
        return None
    z_low, z_high = (float(q) for q in np.quantile(z, PROBS))
    scale = sigma_t * math.sqrt(h)

    return (
        Interval(EXPANDING, c_low, c_high, None, c_low, c_high, len(hist)),
        Interval(ROLLING, a_low, a_high, None, a_low, a_high, len(recent)),
        Interval(EWMA_FHS, scale * z_low, scale * z_high, sigma_t, z_low, z_high, len(z)),
    )


def interval_score(lower: float, upper: float, y: float) -> float:
    """Winkler score of one range against the realised ``y``; smaller is better."""
    a = 1 - NOMINAL_COVERAGE
    return (upper - lower) + 2 / a * max(lower - y, 0.0) + 2 / a * max(y - upper, 0.0)
