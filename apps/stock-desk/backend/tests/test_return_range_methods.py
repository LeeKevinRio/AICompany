"""``app.return_range.methods``: no look-ahead, the sample boundary, the score."""

from __future__ import annotations

import csv
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from app.return_range import methods
from app.return_range.methods import (
    CANDIDATE,
    EWMA_FHS,
    EXPANDING,
    HORIZON_SESSIONS,
    MIN_SAMPLES,
    ROLLING,
    WARMUP,
    WINDOW,
    Interval,
    ewma_sigma,
    horizon_targets,
    interval_score,
    intervals_at,
    log_returns,
)

H = HORIZON_SESSIONS
CSV = Path(__file__).parent / "fixtures/return_range/taiex_close_20170703_20261215.csv"
TOLERANCE = 1e-12
#: First origin with 250 usable z: targets 60..309 are the 250 known at t = 314.
FIRST_ORIGIN = WARMUP + MIN_SAMPLES - 1 + H

Compute = Callable[[np.ndarray, int], tuple[Interval, ...] | None]


@pytest.fixture(scope="module")
def closes() -> list[float]:
    with CSV.open(encoding="utf-8", newline="") as handle:
        return [float(row["close"]) for row in csv.DictReader(handle)]


def _origins(n: int) -> list[int]:
    """Both ends plus 60 drawn origins that still have at least h sessions after them."""
    drawn = np.random.default_rng(20261226).choice(
        np.arange(FIRST_ORIGIN + 1, n - H - 1), 60, replace=False
    )
    return sorted({FIRST_ORIGIN, n - H - 1, *(int(t) for t in drawn)})


def _synthetic(n: int) -> np.ndarray:
    logret = np.random.default_rng(7).normal(0, 0.01, n)
    logret[0] = np.nan
    return logret


def _honest(logret: np.ndarray, t: int) -> tuple[Interval, ...] | None:
    return intervals_at(logret, t, H)


def _peeking(logret: np.ndarray, t: int) -> tuple[Interval, ...] | None:
    """The same methods with the volatility of ``t + 5`` (or of the last one visible)."""
    ahead = np.minimum(np.arange(len(logret)) + 5, len(logret) - 1)
    leaked = ewma_sigma(logret)[ahead]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(methods, "ewma_sigma", lambda r: leaked[: len(r)])
        return intervals_at(logret, t, H)


def _numbers(intervals: tuple[Interval, ...] | None) -> np.ndarray:
    assert intervals is not None
    return np.array(
        [
            [i.lower_logret, i.upper_logret, i.q_low, i.q_high, i.sigma_daily or 0.0, i.sample_size]
            for i in intervals
        ]
    )


def _check_truncation(compute: Compute, closes: list[float], t: int) -> None:
    full = _numbers(compute(log_returns(closes), t))
    cut = _numbers(compute(log_returns(closes[: t + 1]), t))
    assert np.abs(full - cut).max() <= TOLERANCE


def _check_random_future(compute: Compute, closes: list[float], t: int) -> None:
    logret = log_returns(closes)
    noisy = logret.copy()
    noisy[t + 1 :] = np.random.default_rng(t).normal(0, 0.05, len(noisy) - t - 1)
    difference = np.abs(_numbers(compute(logret, t)) - _numbers(compute(noisy, t)))
    assert difference.max() <= TOLERANCE


CHECKS = [_check_truncation, _check_random_future]


@pytest.mark.parametrize("check", CHECKS)
def test_nothing_after_the_origin_is_read(
    check: Callable[[Compute, list[float], int], None], closes: list[float]
) -> None:
    origins = _origins(len(closes))
    assert len(origins) >= 60
    for t in origins:
        check(_honest, closes, t)


@pytest.mark.parametrize("check", CHECKS)
def test_the_look_ahead_checks_have_teeth(
    check: Callable[[Compute, list[float], int], None], closes: list[float]
) -> None:
    for t in _origins(len(closes)):
        with pytest.raises(AssertionError):
            check(_peeking, closes, t)


def test_249_usable_samples_give_nothing_and_250_give_all_three() -> None:
    logret = _synthetic(FIRST_ORIGIN + 1)
    assert intervals_at(logret, FIRST_ORIGIN - 1, H) is None

    intervals = intervals_at(logret, FIRST_ORIGIN, H)
    assert intervals is not None
    # The warm-up makes the candidate the binding method: the others have 60 more.
    assert {i.method_version: i.sample_size for i in intervals} == {
        EXPANDING: MIN_SAMPLES + WARMUP,
        ROLLING: MIN_SAMPLES + WARMUP,
        EWMA_FHS: MIN_SAMPLES,
    }


def test_the_rolling_methods_stop_at_the_window() -> None:
    t = 700
    intervals = intervals_at(_synthetic(t + 1), t, H)
    assert intervals is not None
    assert [i.sample_size for i in intervals] == [t - H + 1, WINDOW, WINDOW]


def test_only_the_candidate_carries_a_volatility() -> None:
    intervals = intervals_at(_synthetic(400), 399, H)
    assert intervals is not None
    assert CANDIDATE == EWMA_FHS
    for i in intervals:
        assert i.lower_logret <= i.upper_logret
        if i.method_version == CANDIDATE:
            assert i.sigma_daily is not None
            scale = i.sigma_daily * math.sqrt(H)
            assert (i.lower_logret, i.upper_logret) == (scale * i.q_low, scale * i.q_high)
        else:
            assert i.sigma_daily is None
            assert (i.lower_logret, i.upper_logret) == (i.q_low, i.q_high)


@pytest.mark.filterwarnings("error")
def test_a_series_that_never_moves_has_no_interval() -> None:
    assert intervals_at(log_returns([100.0] * 400), 399, H) is None


def test_the_helpers_on_hand_computed_values() -> None:
    logret = log_returns([1.0, math.e, math.e**3, math.e**2])
    assert math.isnan(logret[0])
    assert logret[1:] == pytest.approx([1.0, 2.0, -1.0])
    targets = horizon_targets(logret, 2)
    assert targets[:2] == pytest.approx([3.0, 1.0])
    assert np.isnan(targets[2:]).all()
    assert np.isnan(horizon_targets(logret, 4)).all()

    # 60 returns of 1% seed the variance; one 2% return then moves it by 1 - 0.94.
    sigma = ewma_sigma(np.array([np.nan, *[0.01] * WARMUP, 0.02]))
    assert np.isnan(sigma[:WARMUP]).all()
    assert sigma[WARMUP] == pytest.approx(0.01)
    assert sigma[WARMUP + 1] == pytest.approx(math.sqrt(0.94 * 1e-4 + 0.06 * 4e-4))
    assert np.isnan(ewma_sigma(np.full(WARMUP, 0.01))).all()


@pytest.mark.parametrize("bad", [0.0, -1.0, math.nan, math.inf])
def test_an_unusable_close_is_refused(bad: float) -> None:
    with pytest.raises(ValueError, match="closes"):
        log_returns([100.0, bad, 101.0])


def test_unusable_arguments_are_refused() -> None:
    logret = _synthetic(400)
    for t in (-1, 400):
        with pytest.raises(ValueError, match="outside"):
            intervals_at(logret, t, H)
    with pytest.raises(ValueError, match="h must"):
        intervals_at(logret, 399, 0)
    logret[200] = np.nan
    with pytest.raises(ValueError, match="finite"):
        intervals_at(logret, 399, H)
    # A gap after the origin is the future: not read, so not an error.
    assert intervals_at(logret, 199, H) is None


@pytest.mark.parametrize(
    ("y", "expected"),
    [
        (0.0, 0.05),  # inside: the width alone
        (-0.02, 0.05),  # on either bound still counts as inside
        (0.03, 0.05),
        (-0.03, 0.05 + 10 * 0.01),  # a miss costs 2 / alpha = 10 times the distance
        (0.05, 0.05 + 10 * 0.02),
    ],
)
def test_the_interval_score(y: float, expected: float) -> None:
    assert interval_score(-0.02, 0.03, y) == pytest.approx(expected)
