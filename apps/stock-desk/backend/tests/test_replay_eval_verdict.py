"""T13: the pre-registered verdict table (spec 2.6, closed by R1-2 / R1-3 / R2-3).

Hand-built intervals are fed to the decision functions: the five per-lag
classes and their exact boundaries (0 and +/-1.0), envelope vs per-block
classes, all 5 x 5 lag combinations, both symbol guards, the episode floor
(9 vs 10), identical cards and identical positions.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import pytest

from scripts.replay_eval import compare
from scripts.replay_eval.compare import Params, VerdictInputs, classify_lag, combine, decide

P = Params()
CLASSES = ("improve_small", "improve", "worse", "equivalent", "undetermined")
#: One interval per class.
EXAMPLE = {
    "improve_small": (0.2, 0.8),
    "improve": (0.2, 2.0),
    "worse": (-2.0, -0.2),
    "equivalent": (-0.5, 0.5),
    "undetermined": (-0.5, 2.0),
}


@pytest.mark.parametrize(
    ("lo", "hi", "expected"),
    [
        (0.2, 0.8, "improve_small"),
        (0.2, 1.0, "improve"),  # hi == +1.0 is not "< 1": not small
        (0.0, 0.5, "equivalent"),  # lo == 0 is not "> 0"
        (1e-12, 0.5, "improve_small"),
        (-2.0, 0.0, "undetermined"),  # hi == 0 is not "< 0", and lo < -1
        (-0.5, 0.0, "equivalent"),
        (-1.0, 1.0, "equivalent"),  # both ends exactly on the band
        (-1.0000001, 1.0, "undetermined"),
        (-1.0, 1.0000001, "undetermined"),
        (-0.3, -1e-12, "worse"),
        (-3.0, -2.0, "worse"),
        (0.5, 5.0, "improve"),
    ],
)
def test_t13_classify_lag_boundaries(lo: float, hi: float, expected: str) -> None:
    assert classify_lag(lo, hi) == expected


@pytest.mark.parametrize(("c1", "c2"), list(itertools.product(CLASSES, CLASSES)))
def test_t13_all_lag_combinations(c1: str, c2: str) -> None:
    got = combine(c1, c2)
    imp = {"improve", "improve_small"}
    if c1 in imp and c2 in imp:
        want = "improve_small" if c1 == c2 == "improve_small" else "improve"
    elif c1 == c2 and c1 in {"worse", "equivalent"}:
        want = c1
    else:
        want = "undetermined"
    assert got == want
    assert classify_lag(*EXAMPLE[c1]) == c1


def test_t13_rc2060_small_plus_improve_is_improve() -> None:
    assert combine("improve_small", "improve") == "improve"
    assert combine("equivalent", "improve_small") == "undetermined"


def test_t13_envelope_is_widest_and_can_differ_from_blocks() -> None:
    delta = np.random.default_rng(9).normal(0.0002, 0.004, 600)
    p1 = compare.p1_for_delta(delta, Params(reps=200))
    env = p1["ci95_envelope"]
    blocks = p1["ci95_by_block"]
    assert env[0] == min(b[0] for b in blocks.values())
    assert env[1] == max(b[1] for b in blocks.values())
    # hand-built: each block alone "improve", envelope crosses zero
    per_block = {"block20": [0.1, 2.0], "block60": [0.05, 2.2], "block120": [-0.01, 1.9]}
    classes = {k: classify_lag(*v) for k, v in per_block.items()}
    env2 = [min(v[0] for v in per_block.values()), max(v[1] for v in per_block.values())]
    assert classes["block20"] == "improve" and classify_lag(*env2) == "undetermined"


def _vi(**kw: Any) -> VerdictInputs:
    base: dict[str, Any] = {
        "gates_passed": True,
        "failed_gates": [],
        "provisional": False,
        "phase": 1,
        "lag_classes": {"lag1": "equivalent", "lag2": "equivalent"},
        "identical_cards": False,
        "direction_reversed": False,
        "direction_reversed_checked": False,
        "delta_identically_zero": False,
        "min_episodes_found": 12,
        "points_by_symbol": {"0050": {"lag1": 0.1, "lag2": 0.2}},
        "s1_point": 0.01,
        "eligible_symbols": ["0050"],
    }
    base.update(kw)
    return VerdictInputs(**base)


@pytest.mark.parametrize(("c1", "c2"), list(itertools.product(CLASSES, CLASSES)))
def test_t13_decide_follows_combine(c1: str, c2: str) -> None:
    v = decide(_vi(lag_classes={"lag1": c1, "lag2": c2}), P)
    assert v["combined_before_guards"] == combine(c1, c2)
    assert v["category"] == combine(c1, c2)
    if "undetermined" in (c1, c2):
        assert "reason1_interval_spans_0_and_beyond_delta" in v["reasons"]
    if c1 != c2 and combine(c1, c2) == "undetermined":
        assert "reason2_lags_disagree" in v["reasons"]


def test_t13_improve_guard_triggers_and_not() -> None:
    lags = {"lag1": "improve", "lag2": "improve"}
    hit = decide(
        _vi(
            lag_classes=lags,
            points_by_symbol={
                "0050": {"lag1": 2.0, "lag2": 1.5},
                "2330": {"lag1": -1.01, "lag2": 0.5},
            },
        ),
        P,
    )
    assert hit["category"] == "undetermined"
    assert hit["reasons"] == ["reason3_symbol_guard_improve"] and hit["guard_symbols"] == ["2330"]
    edge = decide(_vi(lag_classes=lags, points_by_symbol={"2330": {"lag1": -1.0, "lag2": 0.5}}), P)
    assert edge["category"] == "improve"


def test_t13_worse_guard_triggers_and_not() -> None:
    lags = {"lag1": "worse", "lag2": "worse"}
    hit = decide(_vi(lag_classes=lags, points_by_symbol={"2882": {"lag1": 1.01, "lag2": -2.0}}), P)
    assert hit["category"] == "undetermined" and hit["reasons"] == ["guard_worse_symmetric"]
    edge = decide(_vi(lag_classes=lags, points_by_symbol={"2882": {"lag1": 1.0, "lag2": -2.0}}), P)
    assert edge["category"] == "worse"


@pytest.mark.parametrize(("episodes", "sparse"), [(9, True), (10, False)])
def test_t13_episode_floor(episodes: int, sparse: bool) -> None:
    v = decide(
        _vi(lag_classes={"lag1": "improve", "lag2": "improve"}, min_episodes_found=episodes), P
    )
    assert (v["category"] == "undetermined") is sparse
    assert ("sparse_divergence_episodes_lt_10" in v["reasons"]) is sparse
    assert v["min_divergence_episodes"] == episodes


def test_t13_identical_cards_and_positions_premises() -> None:
    same = decide(_vi(identical_cards=True, min_episodes_found=0), P)
    assert same["category"] == "identical_cards" and "combined_before_guards" not in same
    pos = decide(_vi(delta_identically_zero=True, min_episodes_found=0), P)
    assert pos["category"] == "identical_positions"
    # identical cards wins over every later step
    both = decide(
        _vi(identical_cards=True, delta_identically_zero=True, direction_reversed=True), P
    )
    assert both["category"] == "identical_cards"


def test_t13_direction_reversed_withholds_until_checked() -> None:
    held = decide(_vi(direction_reversed=True), P)
    assert held["category"] is None and held["withheld"].startswith("direction_reversed")
    checked = decide(_vi(direction_reversed=True, direction_reversed_checked=True), P)
    assert checked["category"] == "equivalent"
    assert checked["direction_reversed_checked_no_error"] is True


def test_t13_gate_failure_and_no_eligible_symbol() -> None:
    void = decide(_vi(gates_passed=False, failed_gates=["V2"]), P)
    assert void["category"] is None and void["void"] is True and void["failed_gates"] == ["V2"]
    none = decide(_vi(eligible_symbols=[]), P)
    assert none["category"] is None and "withheld" in none


def test_t13_s1_flag() -> None:
    v = decide(_vi(lag_classes={"lag1": "improve", "lag2": "improve"}, s1_point=-0.01), P)
    assert v["s1_h20_point_negative"] is True


def test_m3_insufficient_sample_withholds_the_category() -> None:
    v = decide(_vi(insufficient_sample=True), P)
    assert v["category"] is None and v["withheld"].startswith("insufficient_sample")
    # premises that need no interval still come first
    assert decide(_vi(insufficient_sample=True, identical_cards=True), P)["category"] == (
        "identical_cards"
    )


def test_rc2103_identical_positions_carries_the_reversed_flag() -> None:
    v = decide(
        _vi(delta_identically_zero=True, direction_reversed=True, direction_reversed_checked=True),
        P,
    )
    assert v["category"] == "identical_positions"
    assert v["direction_reversed_checked_no_error"] is True
    plain = decide(_vi(delta_identically_zero=True), P)
    assert "direction_reversed_checked_no_error" not in plain
