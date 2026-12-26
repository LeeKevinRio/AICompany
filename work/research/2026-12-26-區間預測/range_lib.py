"""Interval forecasts of h-day returns: three pre-declared methods and scores.

Pure numpy / pandas, no I/O. Convention: ``r[i]`` is the log return from close
i-1 to close i (``r[0]`` is NaN); an origin ``t`` is an index into closes; the
target is ``r[t+1] + ... + r[t+h]``. A forecast at ``t`` reads ``r[:t+1]`` only.
"""

from __future__ import annotations

import math

import numpy as np

LAMBDA = 0.94
WINDOW = 500
MIN_SAMPLES = 250
WARMUP = 60
METHODS = ("C", "A", "B")  # simplest first


def targets(r: np.ndarray, h: int) -> np.ndarray:
    """``out[t]`` = sum of r[t+1..t+h]; NaN where not realised inside ``r``."""
    out = np.full(len(r), np.nan)
    c = np.cumsum(np.nan_to_num(r))
    out[: len(r) - h] = c[h:] - c[: len(r) - h]
    return out


def ewma_sigma(r: np.ndarray) -> np.ndarray:
    """EWMA daily volatility; ``out[t]`` uses r[1..t]. NaN before the warm-up."""
    out = np.full(len(r), np.nan)
    if len(r) <= WARMUP:
        return out
    v = float(np.mean(r[1 : WARMUP + 1] ** 2))
    out[WARMUP] = math.sqrt(v)
    for i in range(WARMUP + 1, len(r)):
        v = LAMBDA * v + (1 - LAMBDA) * r[i] ** 2
        out[i] = math.sqrt(v)
    return out


def forecast_at(
    r: np.ndarray, t: int, h: int, probs: np.ndarray, sigma: np.ndarray | None = None
) -> dict[str, np.ndarray | None]:
    """Quantiles at origin ``t`` for each method (``None`` = not enough data).

    ``sigma`` may be passed to avoid recomputation (or to inject a shifted one).
    """
    sig = ewma_sigma(r[: t + 1]) if sigma is None else sigma
    last = t - h  # newest origin whose target is already realised
    assert last + h <= t  # L3: nothing realised after t is read
    out: dict[str, np.ndarray | None] = dict.fromkeys(METHODS)
    if last < 0:
        return out
    hist = targets(r[: t + 1], h)[: last + 1]
    assert np.isfinite(hist).all()
    if len(hist) >= MIN_SAMPLES:
        out["C"] = np.quantile(hist, probs)
        out["A"] = np.quantile(hist[-WINDOW:], probs)
    z = hist / (sig[: last + 1] * math.sqrt(h))
    z = z[np.isfinite(z)][-WINDOW:]
    if len(z) >= MIN_SAMPLES and np.isfinite(sig[t]) and sig[t] > 0:
        out["B"] = sig[t] * math.sqrt(h) * np.quantile(z, probs)
    return out


def winkler(lo: np.ndarray, hi: np.ndarray, y: np.ndarray, nominal: float) -> np.ndarray:
    a = 1 - nominal
    return (hi - lo) + 2 / a * np.maximum(lo - y, 0) + 2 / a * np.maximum(y - hi, 0)


def pinball(q: np.ndarray, y: np.ndarray, p: float) -> np.ndarray:
    return np.maximum(p * (y - q), (p - 1) * (y - q))


def _xlogy(x: float, y: float) -> float:
    return 0.0 if x == 0 else x * math.log(y)


def chi2_sf_1(x: float) -> float:
    return math.erfc(math.sqrt(max(x, 0.0) / 2))


def kupiec(hit: np.ndarray, nominal: float) -> tuple[float, float]:
    """Unconditional coverage LR test: ``(LR, p)``."""
    n, k = len(hit), int(hit.sum())
    ph = k / n
    ll0 = _xlogy(k, nominal) + _xlogy(n - k, 1 - nominal)
    ll1 = _xlogy(k, ph) + _xlogy(n - k, 1 - ph)
    lr = -2 * (ll0 - ll1)
    return lr, chi2_sf_1(lr)


def christoffersen(hit: np.ndarray) -> tuple[float, float]:
    """First-order independence of misses: ``(LR, p)``."""
    m = (~hit.astype(bool)).astype(int)
    a, b = m[:-1], m[1:]
    n00, n01 = int(((a == 0) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
    n10, n11 = int(((a == 1) & (b == 0)).sum()), int(((a == 1) & (b == 1)).sum())
    if n00 + n01 == 0 or n10 + n11 == 0:
        return float("nan"), float("nan")
    p01, p11 = n01 / (n00 + n01), n11 / (n10 + n11)
    p = (n01 + n11) / (n00 + n01 + n10 + n11)
    ll0 = _xlogy(n00 + n10, 1 - p) + _xlogy(n01 + n11, p)
    ll1 = _xlogy(n00, 1 - p01) + _xlogy(n01, p01) + _xlogy(n10, 1 - p11) + _xlogy(n11, p11)
    lr = -2 * (ll0 - ll1)
    return lr, chi2_sf_1(lr)


def block_idx(n: int, block: int, reps: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(reps, math.ceil(n / block)))
    return ((starts[:, :, None] + np.arange(block)) % n).reshape(reps, -1)[:, :n]


def ci(x: np.ndarray) -> tuple[float, float]:
    return float(np.quantile(x, 0.025)), float(np.quantile(x, 0.975))
