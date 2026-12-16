"""Replay tool statistics: T8 (Wilson, bootstrap, paired, non-overlap), T11 (metrics)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from scripts.replay_eval import compare, stats


def test_t8_wilson_known_values() -> None:
    lo, hi = stats.wilson(5, 10)
    assert lo == pytest.approx(0.236593, abs=1e-6)
    assert hi == pytest.approx(0.763407, abs=1e-6)
    lo0, hi0 = stats.wilson(0, 20)
    assert lo0 == pytest.approx(0.0, abs=1e-12) and hi0 == pytest.approx(0.161125, abs=1e-6)
    assert all(math.isnan(x) for x in stats.wilson(0, 0))


def test_t8_bootstrap_reproducible_with_seed() -> None:
    x = np.random.default_rng(1).normal(0, 1, 300)
    a = stats.bootstrap_mean(x, 20, 200, 20261216)
    b = stats.bootstrap_mean(x, 20, 200, 20261216)
    c = stats.bootstrap_mean(x, 20, 200, 7)
    assert a == b and a != c
    assert a[1] < a[0] < a[2]


def test_t8_index_generator_matches_research_consumption() -> None:
    """Same RNG draws as the research ``circular_block_bootstrap_mean_diff``."""
    n, block, reps, seed = 97, 20, 3, 5
    rng = np.random.default_rng(seed)
    expected = []
    for _ in range(reps):
        starts = rng.integers(0, n, size=math.ceil(n / block))
        expected.append(((starts[:, None] + np.arange(block)[None, :]) % n).ravel()[:n])
    got = list(stats.boot_indices(n, block, reps, seed))
    assert all((g == e).all() for g, e in zip(got, expected, strict=True))


def test_t8_paired_difference_of_identical_series_is_zero() -> None:
    a = np.random.default_rng(2).normal(0.001, 0.01, 250)
    assert stats.paired_stat(a, a.copy(), lambda x: float(x.mean()), 20, 100, 1) == [0.0, 0.0, 0.0]
    assert stats.bootstrap_mean(a - a, 60, 100, 1) == (0.0, 0.0, 0.0)
    f = np.random.default_rng(3).normal(0, 1, 100)
    g1 = np.arange(100) % 2 == 0
    g2 = ~g1
    assert stats.paired_group_diff_boot(f, g1, g2, g1, g2, 20, 50, 1) == [0.0, 0.0, 0.0]


def test_t8_group_diff_empty_group_is_nan() -> None:
    f = np.arange(5, dtype=float)
    none = np.zeros(5, dtype=bool)
    assert math.isnan(stats.group_diff(f, none, ~none))
    out = stats.group_diff_boot(f, ~none, none, 2, 10, 1)
    assert math.isnan(out[0])


def test_t8_nonoverlap_counts() -> None:
    idx = np.array([0, 1, 2, 5, 6, 10, 11, 30])
    assert stats.nonoverlap(idx, 5) == [0, 5, 10, 30]
    assert stats.nonoverlap(idx, 1) == idx.tolist()
    assert stats.nonoverlap(np.array([], dtype=np.int64), 20) == []


def _series(values: list[float]) -> pd.Series:
    return pd.Series(values, index=pd.bdate_range("2024-01-01", periods=len(values)))


def test_t11_metrics_on_hand_computed_series() -> None:
    r = _series([0.10, -0.20, 0.05, 0.10, -0.05])
    m = stats.metrics(r)
    eq = [1.1, 0.88, 0.924, 1.0164, 0.96558]
    assert m["total_return"] == pytest.approx(eq[-1] - 1)
    assert m["cagr"] == pytest.approx(eq[-1] ** (252 / 5) - 1)
    assert m["max_drawdown"] == pytest.approx(0.88 / 1.1 - 1)
    assert (m["mdd_peak"], m["mdd_trough"]) == ("2024-01-01", "2024-01-02")
    mean = sum([0.10, -0.20, 0.05, 0.10, -0.05]) / 5
    downside = math.sqrt((0.2**2 + 0.05**2) / 5)
    assert m["sortino_rf0"] == pytest.approx(mean / downside * math.sqrt(252))
    sd = float(np.std([0.10, -0.20, 0.05, 0.10, -0.05], ddof=1))
    assert m["sharpe_rf0"] == pytest.approx(mean / sd * math.sqrt(252))
    assert m["ann_vol"] == pytest.approx(sd * math.sqrt(252))


def test_t11_sharpe_and_mdd_helpers() -> None:
    x = np.array([0.1, -0.2, 0.05])
    assert stats.mdd(x) == pytest.approx(0.88 / 1.1 - 1)
    assert math.isnan(stats.sharpe(np.zeros(4)))


def test_round_trips_and_follow_card() -> None:
    days = pd.bdate_range("2024-01-01", periods=6)
    actions = pd.Series(["hold", "add", "hold", "reduce", "add", "insufficient_data"], index=days)
    ret = pd.Series([0.0, 0.01, 0.02, -0.03, 0.04, 0.05], index=days)
    net, exp = compare.follow_card(actions, ret, 1, 0.0, 0.001, 0.002)
    assert exp.tolist() == [0.0, 1.0, 1.0, 0.0, 1.0]
    # buy cost on entry day, sell cost (fee + tax) on exit day
    assert net.iloc[1] == pytest.approx(0.02 - 0.001)
    assert net.iloc[3] == pytest.approx(0.0 - 0.003)
    rt = stats.round_trips(exp, ret.reindex(exp.index))
    assert rt["round_trips"] == 2
    # trip 1 holds days 2-3: 1.02 * 0.97 - 1 < 0; trip 2 holds day 5: +5%
    assert rt["win_rate"] == pytest.approx(0.5)
    assert rt["payoff_ratio"] == pytest.approx(0.05 / (1 - 1.02 * 0.97))
    empty = stats.round_trips(pd.Series([0.0, 0.0], index=days[:2]), ret)
    assert empty["round_trips"] == 0 and math.isnan(empty["win_rate"])
    placebo, exp0 = compare.follow_card(actions, ret, 0, 10.0, 0.001, 0.002)
    assert exp0.tolist() == [1.0, 1.0, 0.0, 1.0, 1.0]
    assert placebo.iloc[0] == pytest.approx(0.01 - (0.001 + 0.001))  # same-day return, fee + 10 bps


def test_episodes_merge_gap() -> None:
    days = pd.bdate_range("2024-01-01", periods=60)
    a = pd.Series(0.0, index=days)
    b = a.copy()
    b.iloc[[2, 3, 10, 40]] = 1.0
    eps = compare.episodes(a, b, 20)
    assert eps == [
        [str(days[2].date()), str(days[10].date())],
        [str(days[40].date()), str(days[40].date())],
    ]
    assert len(compare.episodes(a, b, 5)) == 3
    assert compare.episodes(a, a, 20) == []


def test_pooled_p1_averages_common_dates_and_sums_episodes() -> None:
    p = compare.Params(reps=50)
    days = pd.bdate_range("2024-01-01", periods=200)
    rng = np.random.default_rng(8)
    d1 = pd.Series(rng.normal(0.0001, 0.002, 200), index=days)
    d2 = pd.Series(rng.normal(0.0, 0.002, 150), index=days[50:])
    per = {
        s: {f"lag{lag}": {"divergence_episodes": 4, "divergent_days": 30} for lag in p.lags}
        for s in ("0050", "2330")
    }
    out = compare.pooled_p1({"0050": {1: d1, 2: d1}, "2330": {1: d2, 2: d2}}, per, p)
    lag1 = out["P1"]["lag1"]
    assert lag1["common_days"] == 150 and lag1["divergence_episodes"] == 8
    assert lag1["divergent_days"] == 60
    expected = ((d1.iloc[50:] + d2) / 2).mean() * compare.PP_PER_YEAR
    assert lag1["point_pp_per_year"] == pytest.approx(expected)
    single = compare.pooled_p1({"0050": {1: d1, 2: d1}}, {"0050": {"lag1": 1}}, p)
    assert single["P1"] == {"lag1": 1}


def test_m3_short_sample_gives_nan_intervals() -> None:
    x = np.random.default_rng(3).normal(0, 1, 39)
    with pytest.raises(ValueError):
        next(stats.boot_indices(39, 20, 1, 1))
    pt, lo, hi = stats.bootstrap_mean(x, 20, 50, 1)
    assert pt == pytest.approx(float(x.mean())) and math.isnan(lo) and math.isnan(hi)
    assert not math.isnan(stats.bootstrap_mean(np.r_[x, 0.0], 20, 50, 1)[1])  # n == 2 x block
    out = stats.paired_stat(x, x + 0.1, lambda v: float(v.mean()), 20, 50, 1)
    assert out[0] == pytest.approx(0.1) and math.isnan(out[1]) and math.isnan(out[2])
    g = np.arange(39) % 2 == 0
    assert math.isnan(stats.group_diff_boot(x, g, ~g, 20, 50, 1)[1])
    assert math.isnan(stats.paired_group_diff_boot(x, g, ~g, g, ~g, 20, 50, 1)[2])


def test_m3_p1_marks_the_short_blocks() -> None:
    delta = np.random.default_rng(4).normal(0, 0.003, 150)
    out = compare.p1_for_delta(delta, compare.Params(reps=30))
    assert out["insufficient_sample"]["blocks_without_interval"] == ["block120"]
    assert all(math.isnan(v) for v in out["ci95_envelope"])
    assert out["class_envelope"] == "undetermined"
    assert not math.isnan(out["ci95_by_block"]["block60"][0])


def test_l5_round_trip_over_a_missing_return_raises() -> None:
    days = pd.bdate_range("2024-01-01", periods=3)
    with pytest.raises(ValueError, match="NaN"):
        stats.round_trips(
            pd.Series([1.0, 1.0, 0.0], index=days), pd.Series([0.01, float("nan"), 0.0], index=days)
        )
