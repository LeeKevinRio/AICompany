"""Self-test on synthetic data only: run before any real series is scored."""

from __future__ import annotations

import numpy as np
import range_lib as rl

rng = np.random.default_rng(1)
P = np.array([0.1, 0.9])

# exact target alignment
r = np.concatenate([[np.nan], np.arange(1.0, 11.0)])
assert rl.targets(r, 3)[0] == 6 and rl.targets(r, 3)[7] == 27 and np.isnan(rl.targets(r, 3)[8])

# scores: hand-computed
assert np.isclose(rl.winkler(np.array([-1.0]), np.array([1.0]), np.array([1.5]), 0.8)[0], 7.0)
lo, hi, y = np.array([-1.0]), np.array([1.0]), np.array([1.5])
assert np.isclose((rl.pinball(lo, y, 0.1) + rl.pinball(hi, y, 0.9))[0] * 10, 7.0)
assert np.isclose(rl.kupiec(np.array([1] * 80 + [0] * 20), 0.8)[0], 0)
assert np.isclose(rl.chi2_sf_1(3.841458820694124), 0.05)


def cover(r: np.ndarray, h: int = 5) -> dict[str, tuple[float, float]]:
    y, sig = rl.targets(r, h), rl.ewma_sigma(r)
    acc: dict[str, list] = {m: [] for m in rl.METHODS}
    for t in range(700, len(r) - h):
        for m, q in rl.forecast_at(r, t, h, P, sig).items():
            acc[m].append((q[0] <= y[t] <= q[1], rl.winkler(q[0], q[1], y[t], 0.8)))
    return {m: tuple(np.round(np.mean(v, axis=0), 4)) for m, v in acc.items()}


iid = np.concatenate([[np.nan], rng.normal(0, 0.01, 12000)])
print("iid normal   (coverage, winkler):", cover(iid))
g = np.empty(12001)
g[0], v = np.nan, 1e-4
for i in range(1, len(g)):
    g[i] = rng.normal() * np.sqrt(v)
    v = 1e-6 + 0.09 * g[i] ** 2 + 0.90 * v
print("GARCH(1,1)   (coverage, winkler):", cover(g))

# recursion truncation invariance on synthetic data
full = rl.ewma_sigma(g)
for t in (100, 777, 5000):
    assert abs(full[t] - rl.ewma_sigma(g[: t + 1])[t]) < 1e-15
print("selftest ok")
