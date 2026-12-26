"""Pass probability of gates G1-G6 on synthetic paths only (no market file is read).

Each path has the length of the real job (1999-2002 warm-up, 13 scored years).
Method B is computed as in ``range_lib``; its lower and upper bounds are then
multiplied by two constants, fixed on separate calibration paths, so that the
long-run miss rate on each side equals a chosen truth. C is left unscaled.
"""

from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import confirm_lib as cl  # noqa: E402

rl, base = cl.rl, cl.base
N_WARM, N_YEAR = 995, 248  # sessions before the first origin; sessions per year
N_SCORED = N_YEAR * 13
N = N_WARM + N_SCORED  # number of closes; the last H scored days cannot be origins
YEARS = list(range(2003, 2016))
PATHS, CAL_PATHS, CHUNK, SEED = 4000, 1000, 250, 20030102
# name -> true long-run miss rate below and above
TRUTH = {
    "cover80": (0.10, 0.10), "cover70": (0.15, 0.15), "cover75": (0.125, 0.125),
    "cover85": (0.075, 0.075), "cover90": (0.05, 0.05), "cover80_lopsided_4_16": (0.04, 0.16),
    "cover80_lopsided_16_4": (0.16, 0.04),
    "cover77": (0.115, 0.115), "cover78": (0.11, 0.11),
}
# 80% on average, but three scored years at 60% and the other ten at 86%
BAD_YEARS, BAD, REST = (2, 6, 10), (0.20, 0.20), (0.07, 0.07)
DGPS = ("iid", "garch", "gjr_t", "gjr_t_regime")


def paths(kind: str, k: int, rng: np.random.Generator) -> np.ndarray:
    """``k`` daily log-return paths; textbook parameters, not fitted to any series."""
    out = np.full((k, N), np.nan)
    if kind == "iid":
        out[:, 1:] = 0.0003 + 0.012 * rng.standard_normal((k, N - 1))
        return out
    a, g, b = (0.08, 0.0, 0.90) if kind == "garch" else (0.03, 0.10, 0.90)
    z = (rng.standard_normal((k, N)) if kind == "garch"
         else rng.standard_t(6, (k, N)) / math.sqrt(1.5))
    long_v = 0.012 ** 2
    level = np.ones(k)
    hot = rng.random(k) < 0.5
    v = np.full(k, long_v)
    for i in range(1, N):
        if kind == "gjr_t_regime":  # abrupt level switches, about one every 1.5 years
            hot ^= rng.random(k) < 1 / 375
            level = np.where(hot, 1.5, 0.7)
        e = np.sqrt(v) * z[:, i]
        out[:, i] = np.clip(0.0003 + level * e, -0.07, 0.07)
        v = long_v * (1 - a - g / 2 - b) + (a + g * (e < 0)) * e ** 2 + b * v
    return out


def quick(r: np.ndarray) -> dict[str, np.ndarray]:
    """Same numbers as ``base.evaluate`` for B and C, vectorised (tested for equality)."""
    y = rl.targets(r, cl.H)
    sig = rl.ewma_sigma(r)
    root = math.sqrt(cl.H)
    z = pd.Series(y / (sig * root)).shift(cl.H)
    hist = pd.Series(y).shift(cl.H)
    out = {"y": y, "hv": base.high_vol(r)}
    for side, p in (("lo", 0.1), ("hi", 0.9)):
        # y is finite from index 0, z from the warm-up on
        out[f"{side}_C"] = hist.expanding(rl.MIN_SAMPLES).quantile(p).to_numpy()
        q = z.rolling(rl.WINDOW, min_periods=rl.MIN_SAMPLES).quantile(p).to_numpy()
        out[f"{side}_B"] = sig * root * q
    return {k: v[N_WARM: N - cl.H] for k, v in out.items()}


def block_sums(x: np.ndarray, starts: np.ndarray, block: int) -> np.ndarray:
    """Bootstrap totals identical to ``x[rl.block_idx(...)].sum(axis=1)``."""
    n = len(x)
    c = np.concatenate([[0.0], np.cumsum(np.concatenate([x, x[:block]]))])
    full = (c[starts + block] - c[starts])[:, :-1].sum(axis=1)
    rest = n - block * (starts.shape[1] - 1)
    return full + c[starts[:, -1] + rest] - c[starts[:, -1]]


def starts(n: int) -> np.ndarray:
    rng = np.random.default_rng(base.SEED)
    return rng.integers(0, n, size=(base.REPS, math.ceil(n / cl.BLOCK_MAIN)))


def summary(q: dict[str, np.ndarray], k: tuple, st: np.ndarray) -> dict:
    y, lo, hi = q["y"], q["lo_B"] * k[0], q["hi_B"] * k[1]
    hit = (lo <= y) & (y <= hi)
    n = len(y)
    year = np.arange(n) // N_YEAR
    w_b = rl.winkler(lo, hi, y, cl.NOMINAL).mean()
    w_c = rl.winkler(q["lo_C"], q["hi_C"], y, cl.NOMINAL).mean()
    return {"B": {
        "coverage": hit.mean(), "miss_low": (y < lo).mean(), "miss_high": (y > hi).mean(),
        "winkler_rel_C": w_b / w_c - 1,
        "phase0": {"kupiec_p": rl.kupiec(hit[::cl.H], cl.NOMINAL)[1]},
        "coverage_ci_b20": rl.ci(block_sums(hit.astype(float), st, cl.BLOCK_MAIN) / n),
        "coverage_high_vol": hit[q["hv"]].mean() if q["hv"].any() else float("nan"),
        "coverage_by_year": {YEARS[j]: hit[year == j].mean() for j in range(13)},
    }}


def calibrate(job: tuple[str, int, int]) -> tuple[np.ndarray, np.ndarray]:
    kind, k, seed = job
    a, b = [], []
    for r in paths(kind, k, np.random.default_rng([SEED, 1, seed])):
        q = quick(r)
        a.append(q["y"] / q["lo_B"])  # miss below when this exceeds the multiplier
        b.append(q["y"] / q["hi_B"])
        assert (q["lo_B"] < 0).all() and (q["hi_B"] > 0).all()
    return np.concatenate(a), np.concatenate(b)


def trial(job: tuple[str, int, int, dict]) -> list[dict]:
    kind, k, seed, mult = job
    st = starts(N_SCORED - cl.H)
    out = []
    for r in paths(kind, k, np.random.default_rng([SEED, 2, seed])):
        q = quick(r)
        for name, m in mult.items():
            s = summary(q, m, st)
            g = cl.gates(s, YEARS)
            out.append({"truth": name, "pass": all(g.values()), **g,
                        "pass_without_G6": all(v for x, v in g.items() if x != "G6"),
                        "coverage": s["B"]["coverage"], "rel": s["B"]["winkler_rel_C"]})
    return out


def main() -> None:
    doc: dict = {"paths_per_model": PATHS, "calibration_paths": CAL_PATHS, "seed": SEED,
                 "sessions": {"warm_up": N_WARM, "per_year": N_YEAR, "years": 13}, "models": {}}
    with ProcessPoolExecutor(4) as ex:
        for i, kind in enumerate(DGPS):
            cal = list(ex.map(calibrate, [(kind, 125, 100 * i + j)
                                          for j in range(CAL_PATHS // 125)]))
            a, b = (np.concatenate([c[j] for c in cal]) for j in (0, 1))
            mult = {n: (float(np.quantile(a, 1 - lo)), float(np.quantile(b, 1 - hi)))
                    for n, (lo, hi) in TRUTH.items()}
            mult["B_as_is"] = (1.0, 1.0)
            bad = np.isin(np.arange(N_SCORED - cl.H) // N_YEAR, BAD_YEARS)
            mult["mean80_three_years_at_60"] = tuple(
                np.where(bad, np.quantile(x, 1 - m), np.quantile(x, 1 - n))
                for x, m, n in zip((a, b), BAD, REST, strict=True))
            jobs = [(kind, CHUNK, 100 * i + j, mult) for j in range(PATHS // CHUNK)]
            d = pd.DataFrame([x for part in ex.map(trial, jobs) for x in part])
            t = d.groupby("truth").mean().round(4)
            t["coverage_sd"] = d.groupby("truth")["coverage"].std().round(4)
            t["multipliers"] = [[sorted({round(float(v), 4) for v in np.ravel(x)})
                                 for x in mult[n]] for n in t.index]
            doc["models"][kind] = t.to_dict("index")
            print(kind, "\n", t.drop(columns="multipliers").to_string(), flush=True)
    out = HERE / "simulation"
    out.mkdir(exist_ok=True)
    (out / "error_rates.json").write_text(json.dumps(doc, indent=1, default=float), "utf-8")


if __name__ == "__main__":
    main()
