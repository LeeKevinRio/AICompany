"""Replay tool look-ahead protection and restoration: T1-T5 plus gates V1-V8.

* T1 future data appended after ``t`` leaves every card ``<= t`` unchanged.
* T2 full-series replay equals day-by-day truncated replay.
* T3 the truncation detector *does* catch a replay that reads ``close_{t+1}``.
* T4 a 5% ex-dividend gap trips ``price_below_ma60`` in A but not in B.
* T5 the replay's restoration equals the tool's own construction and the
  product's ``back_adjust_bars`` (relative error <= 1e-9, in fact exact).
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from app.advice.context import build_context
from app.advice.engine import build_advice
from app.advice.limits import PortfolioContext
from app.dividends import adjust as product_adjust
from app.signals.service import compute_signals
from scripts.replay_eval import checks, compare, paths
from scripts.replay_eval import replay_advice as ra
from scripts.replay_eval.factors import Event
from tests import replay_eval_helpers as h


@pytest.fixture(scope="module")
def synthetic(tmp_path_factory: pytest.TempPathFactory) -> tuple[pd.DataFrame, pd.DataFrame]:
    root = h.write_raw_dir(tmp_path_factory.mktemp("raw"), h.make_synthetic())
    return h.load(root)


@pytest.fixture(scope="module")
def full(synthetic: tuple[pd.DataFrame, pd.DataFrame]) -> ra.ReplayResult:
    st, tx = synthetic
    return h.replayer().run(st, tx, h.SPECS)


def test_replay_produces_cards_and_v1_checks(full: ra.ReplayResult) -> None:
    a, b = full.cards["A"], full.cards["B"]
    assert len(a) == len(b) > 30
    assert full.v1_checked == 2 * len(a)
    first = a.index[0]
    assert first - full.st["date"].iloc[0] >= timedelta(days=ra.lookback_days())
    assert {e.kind for e in full.events} == {"div"}
    assert set(a.columns) >= {"action", "aggregated", "confidence", "rules", "ctx", "cap_atr"}


def test_t1_appended_future_does_not_change_past_cards(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], full: ra.ReplayResult
) -> None:
    st, tx = synthetic
    t = full.cards["A"].index[10]
    st2, tx2 = st.copy(), tx.copy()
    after = st2.index[st2["date"] > t]
    for col in ("open", "high", "low", "close"):
        st2.loc[after[:3], col] = st2.loc[after[:3], col] * 1.6  # new highs
        st2.loc[after[3:], col] = st2.loc[after[3:], col] * 0.4  # crash
        st2.loc[after, col + "_s"] = [f"{x:.2f}" for x in st2.loc[after, col]]
    st2.loc[after[5], "x_flag"] = True  # a future ex-dividend event
    tx2.loc[tx2["date"] > t, "close"] *= 0.5
    again = h.replayer().run(st2, tx2, h.SPECS)
    for v in ("A", "B"):
        ref, got = full.cards[v], again.cards[v]
        past = ref.index[ref.index <= t]
        assert len(past) == 11
        assert all(checks.card_equal(got.loc[d], ref.loc[d]) for d in past)


def test_t2_truncated_replay_equals_full_replay(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], full: ra.ReplayResult
) -> None:
    st, tx = synthetic
    rp = h.replayer()
    days = list(full.cards["A"].index)

    def recompute_both(d: pd.Timestamp) -> dict[str, Any]:
        r = rp.run(st, tx, h.SPECS, only={d}, until=d)
        return {"A": dict(r.cards["A"].loc[d]), "B": dict(r.cards["B"].loc[d])}

    cache = {d: recompute_both(d) for d in days}
    for v in ("A", "B"):
        ref = {d: dict(full.cards[v].loc[d]) for d in days}

        def cached(d: pd.Timestamp, v: str = v) -> dict[str, Any]:
            return dict(cache[d][v])

        assert checks.truncation_mismatches(days, ref, cached) == []


class _LeakyWindow(paths.WindowBuilder):
    """Deliberately reads one bar past ``t`` (the T3 'peeking' replay)."""

    def window(self, lo: int, t: int) -> list[Any]:
        nxt = min(t + 1, len(self._records) - 1)
        bars = super().window(lo, nxt)
        if nxt == t:
            return bars
        last = bars[-1]
        prev = bars[-2]
        # judge day t with tomorrow's close
        return [*bars[:-2], prev.model_copy(update={"close": last.close})]


@pytest.fixture
def leaky(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(paths, "WindowBuilder", _LeakyWindow)
    yield


def test_t3_detector_catches_a_replay_reading_tomorrow(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], leaky: None
) -> None:
    st, tx = synthetic
    rp = h.replayer()
    leaky_full = rp.run(st, tx, h.SPECS, check_v1=False)
    days = list(leaky_full.cards["A"].index)[:-1]
    ref = {d: dict(leaky_full.cards["A"].loc[d]) for d in days}

    def recompute(d: pd.Timestamp) -> dict[str, Any]:
        return dict(rp.run(st, tx, h.SPECS, only={d}, until=d, check_v1=False).cards["A"].loc[d])

    sample = days[::6]
    assert checks.truncation_mismatches(sample, ref, recompute) != []


def test_t3_v8_detects_leaky_factor_and_v1_stops_it(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], full: ra.ReplayResult
) -> None:
    st, tx = synthetic
    v8 = checks.gate_v8(h.replayer(), st, tx, h.SPECS, full.events, list(full.cards["A"].index))
    assert v8["x_days_tested"] and v8["detected_on"]
    assert v8["passed"] is True and v8["v1_assertion_also_stops_leaky_run"] is True


def test_v1_violation_raises_on_future_bar() -> None:
    bars = [h.DatedBar(date(2024, 1, 2)), h.DatedBar(date(2024, 1, 3))]
    with pytest.raises(ra.V1Violation):
        ra.Replayer._check_v1(bars, [], pd.Timestamp("2024-01-02"))
    ev = Event(
        date=pd.Timestamp("2024-01-02"), kind="div", input_dates=[pd.Timestamp("2024-01-05")]
    )
    with pytest.raises(ra.V1Violation):
        ra.Replayer._check_v1(bars, [ev], pd.Timestamp("2024-01-03"))


def test_gates_v2_v3_v6_v7_pass_on_honest_replay(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], full: ra.ReplayResult
) -> None:
    st, tx = synthetic
    rp = h.replayer()
    rng = np.random.default_rng(1)
    v2 = checks.gate_v2(rp, st, tx, h.SPECS, full, rng, 3)
    assert v2["passed"] and v2["A"]["checked"] == 3
    v3 = checks.gate_v3(rp, st, tx, h.SPECS, full, rng, 1)
    assert v3["passed"] and v3["runs"][0]["cards_compared"] > 0
    days = list(full.cards["A"].index)
    v6 = checks.gate_v6(rp, full.st, full.events, days, rng, 4, "synthetic")
    assert v6["passed"] and v6["exact_ohlc_mismatches"] == 0 and v6["bars_compared"] > 0
    v7 = checks.gate_v7(full.cards["A"], full.cards["B"])
    assert v7["passed"] and v7["days"] == len(days)
    assert checks.product_constants_match()


def test_v7_flags_a_different_atr(full: ra.ReplayResult) -> None:
    b = full.cards["B"].copy()
    b.loc[b.index[0], "cap_atr"] = 123.0
    assert not checks.gate_v7(full.cards["A"], b)["passed"]


def test_v4_threshold() -> None:
    blk = {
        "PLACEBO_lag0": {"slip0": {"tr": {"cagr": 0.1}}},
        "lag1": {"slip0": {"tr": {"cagr": 0.2}}},
    }
    assert not checks.gate_v4({"A": blk, "B": blk})["passed"]
    good = {
        "PLACEBO_lag0": {"slip0": {"tr": {"cagr": 0.3}}},
        "lag1": {"slip0": {"tr": {"cagr": 0.2}}},
    }
    assert checks.gate_v4({"A": good, "B": good})["passed"] is True  # qa N6
    assert not checks.gate_v4({"A": good, "B": blk})["passed"]


def test_v5_compares_with_reference_csv(tmp_path: Path, full: ra.ReplayResult) -> None:
    cards = full.cards["A"]
    ref = tmp_path / "ref.csv"
    cards[["action", "aggregated", "confidence", "rules"]].rename_axis("date").to_csv(ref)
    ok = checks.gate_v5(cards, ref, len(cards), "sha", "old", ["app/x.py"])
    assert ok["passed"] and ok["differences"] == 0 and ok["app_files_changed_since_spec_ref"]
    bad = pd.read_csv(ref, dtype=str)
    bad.loc[0, "action"] = "stop_loss"
    bad.to_csv(ref, index=False)
    out = checks.gate_v5(cards, ref, None, "sha", None, None)
    assert not out["passed"] and out["differences"] == 1
    assert not checks.gate_v5(None, None, None, "sha", None, None)["passed"]


# --------------------------------------------------------------------------- T4 / T5
def _records(closes: list[Decimal], start: date = date(2023, 1, 2)) -> list[dict[str, Any]]:
    days = pd.bdate_range(start, periods=len(closes))
    return [
        {
            "date": d,
            "open_s": str(c),
            "high_s": str(c),
            "low_s": str(c),
            "close_s": str(c),
            "volume": 1000,
        }
        for d, c in zip(days, closes, strict=True)
    ]


def _card(window: list[Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    signals = compute_signals("T4", window)
    pf = PortfolioContext(
        symbol="T4", close=float(window[-1].close), position_market_value_twd=0.0, quantity=0.0
    )
    card = build_advice(symbol="T4", signals=signals, portfolio=pf, budget_from_default=False)
    return card, build_context(signals, pf)


def test_t4_dividend_gap_trips_a_but_not_b() -> None:
    q = Decimal("0.000001")
    base = [Decimal(repr(100 * (1 + 0.002 * math.sin(2 * math.pi * k / 10)))) for k in range(300)]
    raw = [c if k < 250 else (c * Decimal("0.95")).quantize(q) for k, c in enumerate(base)]
    nogap = [(c * Decimal("0.95")).quantize(q) for c in base]
    recs, recs_nogap = _records(raw), _records(nogap)
    ev = Event(
        date=recs[250]["date"],
        kind="div",
        usable=True,
        f=0.95,
        f_dec=Decimal("0.95"),
        ref_dec=base[249] * Decimal("0.95"),
        prev_close_s=str(base[249]),
        input_dates=[recs[249]["date"]],
    )
    a = paths.WindowBuilder(recs, [], symbol="T4", as_of=h.AS_OF, split_volume=True)
    b = paths.WindowBuilder(recs, [ev], symbol="T4", as_of=h.AS_OF, split_volume=True)
    ref = paths.WindowBuilder(recs_nogap, [], symbol="T4", as_of=h.AS_OF, split_volume=True)
    card_a, _ = _card(a.window(0, 250))
    card_b, _ = _card(b.window(0, 250))
    assert "price_below_ma60" in {m["id"] for m in card_a["matched_rules"]}
    assert "price_below_ma60" not in {m["id"] for m in card_b["matched_rules"]}
    for t in range(250, 261):
        _, ctx_b = _card(b.window(0, t))
        _, ctx_ref = _card(ref.window(0, t))
        assert checks.ctx_equal(ctx_b, ctx_ref), t


def test_t5_parity_with_back_adjust_bars() -> None:
    rng = np.random.default_rng(4)
    closes = [Decimal(f"{50 + 10 * x:.2f}") for x in rng.random(260)]
    recs = _records(closes)
    events = []
    for k, ratio in ((40, "0.97"), (120, "0.985"), (200, "0.25")):
        prev = closes[k - 1]
        events.append(
            Event(
                date=recs[k]["date"],
                kind="split" if ratio == "0.25" else "div",
                usable=True,
                f=float(prev * Decimal(ratio) / prev),
                f_dec=(prev * Decimal(ratio)) / prev,
                ref_dec=prev * Decimal(ratio),
                prev_close_s=str(prev),
                input_dates=[recs[k - 1]["date"]],
            )
        )
    builder = paths.WindowBuilder(recs, events, symbol="T5", as_of=h.AS_OF, split_volume=False)
    for t in (10, 39, 40, 41, 150, 200, 259):
        lo = max(0, t - 120)
        mine = paths.tool_back_adjust(recs, lo, t, events, symbol="T5", as_of=h.AS_OF)
        prod = builder.window(lo, t)
        assert [(b.open, b.close) for b in prod] == [(b.open, b.close) for b in mine]
        last_p, last_m = float(prod[-1].close), float(mine[-1].close)
        for bp, bm in zip(prod, mine, strict=True):
            rel = abs((float(bm.close) / last_m) / (float(bp.close) / last_p) - 1.0)
            assert rel <= 1e-9
    assert paths.PRICE_QUANTUM == product_adjust._PRICE_QUANTUM


def test_split_volume_is_scaled_before_the_split_only() -> None:
    closes = [Decimal("200")] * 5 + [Decimal("50")] * 5
    recs = _records(closes)
    ev = Event(
        date=recs[5]["date"],
        kind="split",
        usable=True,
        f=0.25,
        f_dec=Decimal("0.25"),
        ref_dec=Decimal("50"),
        prev_close_s="200",
    )
    wb = paths.WindowBuilder(recs, [ev], symbol="S", as_of=h.AS_OF, split_volume=True)
    bars = wb.window(0, 9)
    assert [b.volume for b in bars] == [4000] * 5 + [1000] * 5
    assert {b.close for b in bars} == {Decimal("50")}
    before = wb.window(0, 4)  # day before the split: nothing applied yet
    assert [b.volume for b in before] == [1000] * 5


def test_to_dividend_event_refuses_unusable_or_disagreeing_factor() -> None:
    ev = Event(date=pd.Timestamp("2024-01-05"), kind="div")
    with pytest.raises(ValueError):
        paths.to_dividend_event(ev, "X", h.AS_OF)
    bad = Event(
        date=pd.Timestamp("2024-01-05"),
        kind="div",
        usable=True,
        f=0.9,
        f_dec=Decimal("0.9"),
        ref_dec=Decimal("95"),
        prev_close_s="100",
    )
    with pytest.raises(ValueError):
        paths.to_dividend_event(bad, "X", h.AS_OF)


def test_return_series_uses_usable_factors_only() -> None:
    days = pd.bdate_range("2024-01-01", periods=3)
    st = pd.DataFrame({"date": days, "close": [100.0, 97.0, 98.0]})
    ev = Event(date=days[1], kind="div", usable=True, f=0.97)
    tr = paths.return_series(st, [ev], {"div", "split"})
    px = paths.return_series(st, [ev], {"split"})
    assert tr.iloc[1] == pytest.approx(0.0) and px.iloc[1] == pytest.approx(-0.03)
    assert paths.index_from_returns(tr).iloc[-1] == pytest.approx(98 / 97)


def test_lookback_is_the_product_constant() -> None:
    from app.signals.window import OBSERVATION_LOOKBACK_DAYS

    assert ra.lookback_days() == OBSERVATION_LOOKBACK_DAYS
    assert ra.assert_app_is_local().name == "app"
    assert ra.ruleset_version(None) == ra.ruleset_version(ra.load_ruleset(ra.default_rules_path()))


def test_conditional_reports_both_return_legs(full: ra.ReplayResult) -> None:
    st, events = full.st, full.events
    tr = paths.index_from_returns(paths.return_series(st, events, {"div", "split"}))
    out = compare.conditional(full.cards["A"], tr, h.FAST)
    assert set(out) == {"h5", "h20", "h60"}
    assert out["h5"]["n"] > 0 and "by_action" in out["h5"]


def test_qa1_gates_v2_v3_fail_on_a_leaky_replay(
    synthetic: tuple[pd.DataFrame, pd.DataFrame], leaky: None
) -> None:
    st, tx = synthetic
    rp = h.replayer()
    leaky_full = rp.run(st, tx, h.SPECS)
    rng = np.random.default_rng(2)
    v2 = checks.gate_v2(rp, st, tx, h.SPECS, leaky_full, rng, 12)
    assert v2["passed"] is False and (v2["A"]["mismatches"] or v2["B"]["mismatches"])
    v3 = checks.gate_v3(rp, st, tx, h.SPECS, leaky_full, rng, 1)
    assert v3["passed"] is False and v3["runs"][0]["changed"] > 0


def test_qa1_v8_fails_when_nothing_is_detected(tmp_path: Path) -> None:
    # every ex-dividend day falls before the first card: nothing can be tested
    root = h.write_raw_dir(tmp_path / "raw", h.make_synthetic(x_days=(150,)))
    st, tx = h.load(root)
    full = h.replayer().run(st, tx, h.SPECS, only=set(list(st["date"])[-3:]))
    v8 = checks.gate_v8(h.replayer(), st, tx, h.SPECS, full.events, list(full.cards["A"].index))
    assert v8["x_days_tested"] == [] and v8["detected_on"] == []
    assert v8["passed"] is False and v8["v1_assertion_also_stops_leaky_run"] is None


def test_official_event_uses_its_own_previous_close() -> None:
    """Check (c) may fail (official 前收 != STOCK_DAY close); the factor still uses the former."""
    ev = Event(
        date=pd.Timestamp("2024-01-05"),
        kind="div",
        usable=True,
        f=0.97,
        f_dec=Decimal("0.97") / Decimal("1.00"),
        ref_dec=Decimal("0.97"),
        prev_close_s="120.50",
        factor_previous_close="1.00",
    )
    dividend = paths.to_dividend_event(ev, "X", h.AS_OF)
    assert dividend.previous_close == Decimal("1.00")
    assert dividend.adjustment_factor == ev.f_dec
