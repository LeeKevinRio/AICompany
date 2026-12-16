"""Validity gates Q1-Q2 and V1-V8 (spec 1.4.1 plus revision 1 R1-4).

Any failed gate voids the run (only the failure is reported). The sampling of
decision days uses one ``numpy.random.default_rng(seed)`` consumed in a fixed
order -- V2 (A, then B), V3, V6 -- exactly as the Phase 0 prototype, so the
same seed checks the same days.

* V2 truncation invariance: recompute a sampled day from data cut at that day
  and compare ``action``, ``matched_rules``, ``confidence`` and every
  ``build_context`` reading (relative 1e-9). :func:`truncation_mismatches` is
  generic and is what T3 feeds a deliberately leaky replay to.
* V3 future perturbation, V4 placebo threshold, V5 regression anchor,
  V6 parity with the product's ``back_adjust_bars``, V7 identical cap-4
  inputs, V8 detector self-test with a deliberately leaky B'.
"""

from __future__ import annotations

import io
import math
from collections.abc import Callable, Mapping, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.replay_eval import factors as factors_mod
from scripts.replay_eval.factors import Event
from scripts.replay_eval.replay_advice import Replayer, ReplayResult, ReplaySpec, V1Violation

Card = Mapping[str, Any]


def ctx_equal(c1: Mapping[str, Any], c2: Mapping[str, Any]) -> bool:
    """Every ``build_context`` reading equal (relative 1e-9; ``None`` only to ``None``)."""
    for k in c1:
        a, b = c1[k], c2.get(k)
        if a is None or b is None:
            if a is not b:
                return False
        elif not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15):
            return False
    return True


def card_equal(r1: Card, r2: Card, with_ctx: bool = True) -> bool:
    same = (
        r1["action"] == r2["action"]
        and r1["rules"] == r2["rules"]
        and r1["confidence"] == r2["confidence"]
    )
    return bool(same and (ctx_equal(r1["ctx"], r2["ctx"]) if with_ctx else True))


# --------------------------------------------------------------------------- Q1 / Q2
def gate_q1(stock_q: Mapping[str, Any], taiex_q: Mapping[str, Any]) -> dict[str, Any]:
    keys = ("duplicates", "future_dates", "nonpositive_or_nan")
    passed = all(q[k] == 0 for q in (stock_q, taiex_q) for k in keys)
    return {
        "stock_span": dict(stock_q),
        "taiex_span": dict(taiex_q),
        "passed": passed,
        "note": "duplicates counted before de-duplication; >10% log-return days and OHLC "
        "inconsistencies listed for manual check, not pass conditions",
    }


def gate_q2(
    events: list[Event],
    st: pd.DataFrame,
    pinned: dict[str, tuple[str, float, bool]] | None,
    official_check: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    x_days = [e for e in events if e.kind == "div"]
    s_days = [e for e in events if e.kind == "split"]
    pin_mismatch = factors_mod.pinned_mismatches(events, pinned) if pinned is not None else []
    split_ok = all(e.usable and e.f is not None and 0 < e.f < 1 for e in s_days)
    split_flag = dict(zip(st["date"], st["split_flag"], strict=True))
    split_only_on_flag = all(bool(split_flag.get(e.date, False)) for e in s_days)
    every_x_listed = all((e.usable and e.f is not None) or e.reason for e in x_days)
    out: dict[str, Any] = {
        "x_days": len(x_days),
        "split_days": len(s_days),
        "x_usable": sum(e.usable for e in x_days),
        "x_unusable": [[str(e.date.date()), e.reason, e.f] for e in x_days if not e.usable],
        "pinned_table_mismatches": pin_mismatch,
    }
    if pinned is None:
        out["pinned_table"] = "not given"
    if official_check is not None:
        out["official_check"] = dict(official_check)
    out["passed"] = bool(every_x_listed and split_ok and split_only_on_flag and not pin_mismatch)
    return out


# --------------------------------------------------------------------------- V2 / V3
def truncation_mismatches(
    days: Sequence[pd.Timestamp],
    reference: Mapping[pd.Timestamp, Card],
    recompute: Callable[[pd.Timestamp], Card],
) -> list[str]:
    """Days whose card recomputed from truncated data differs from ``reference``."""
    bad = []
    for d in days:
        if not card_equal(recompute(d), reference[d]):
            bad.append(str(d.date()))
    return bad


def _sample(rng: np.random.Generator, n: int, size: int) -> list[int]:
    return sorted(int(i) for i in rng.choice(n, size=min(size, n), replace=False))


def gate_v2(
    rp: Replayer,
    st_raw: pd.DataFrame,
    tx_all: pd.DataFrame,
    specs: tuple[ReplaySpec, ...],
    full: ReplayResult,
    rng: np.random.Generator,
    samples: int,
    names: Sequence[str] = ("A", "B"),
) -> dict[str, Any]:
    card_days = list(full.cards[names[0]].index)
    out: dict[str, Any] = {}
    for v in names:
        picks = _sample(rng, len(card_days), samples)
        ref = full.cards[v]

        def recompute(d: pd.Timestamp, v: str = v) -> Card:
            r = rp.run(st_raw, tx_all, specs, only={d}, until=d)
            return dict(r.cards[v].loc[d])

        bad = truncation_mismatches(
            [card_days[p] for p in picks], {d: dict(ref.loc[d]) for d in ref.index}, recompute
        )
        out[v] = {"checked": len(picks), "mismatches": bad}
    return {
        **out,
        "compares": "action, matched_rules, confidence, build_context readings (rel 1e-9)",
        "passed": all(not out[v]["mismatches"] for v in names),
    }


def gate_v3(
    rp: Replayer,
    st_raw: pd.DataFrame,
    tx_all: pd.DataFrame,
    specs: tuple[ReplaySpec, ...],
    full: ReplayResult,
    rng: np.random.Generator,
    cutoffs: int,
    names: Sequence[str] = ("A", "B"),
) -> dict[str, Any]:
    """After cut-off ``t``: prices x0.5, a fake ex-dividend day, TAIEX x0.7."""
    card_days = list(full.cards[names[0]].index)
    runs = []
    for p in _sample(rng, max(len(card_days) - 10, 1), cutoffs):
        t = card_days[p]
        sp = st_raw.copy()
        after = sp["date"] > t
        for col in ("open", "high", "low", "close"):
            sp.loc[after, col] = sp.loc[after, col] * 0.5
            sp.loc[after, col + "_s"] = sp.loc[after, col].map(lambda x: f"{x:.4f}")
        fake_i = sp.index[after][3]
        sp.loc[fake_i, "x_flag"] = True
        tp = tx_all.copy()
        tp.loc[tp["date"] > t, "close"] *= 0.7
        r = rp.run(sp, tp, specs)
        bad = n = 0
        for v in names:
            ref, got = full.cards[v], r.cards[v]
            for d in ref.index[ref.index <= t]:
                n += 1
                if not card_equal(got.loc[d], ref.loc[d]):
                    bad += 1
        runs.append(
            {
                "cutoff": str(t.date()),
                "fake_ex_date": str(sp.loc[fake_i, "date"].date()),
                "cards_compared": n,
                "changed": bad,
            }
        )
    return {"runs": runs, "passed": all(x["changed"] == 0 for x in runs)}


# --------------------------------------------------------------------------- V4 / V7
def gate_v4(strat: Mapping[str, Any], names: Sequence[str] = ("A", "B")) -> dict[str, Any]:
    """R1-4 item 3: placebo (lag 0) CAGR must exceed lag 1 (tr, slippage 0)."""
    v4 = {
        v: {
            "placebo_cagr": strat[v]["PLACEBO_lag0"]["slip0"]["tr"]["cagr"],
            "lag1_cagr": strat[v]["lag1"]["slip0"]["tr"]["cagr"],
        }
        for v in names
    }
    return {
        **v4,
        "rule": "placebo CAGR must exceed lag1 CAGR (tr, slip 0), each variant",
        "passed": all(v4[v]["placebo_cagr"] > v4[v]["lag1_cagr"] for v in v4),
    }


def gate_v7(c_a: pd.DataFrame, c_b: pd.DataFrame) -> dict[str, Any]:
    """R1-4 item 4: cap-4 close and ATR identical in A and B on every card day."""
    days = list(c_a.index)
    bad = [
        str(d.date())
        for d in days
        if c_a.loc[d, "cap_close"] != c_b.loc[d, "cap_close"]
        or c_a.loc[d, "cap_atr"] != c_b.loc[d, "cap_atr"]
    ]
    return {"days": len(days), "differences": bad, "passed": not bad}


# --------------------------------------------------------------------------- V5
def gate_v5(
    cards: pd.DataFrame | None,
    reference_csv: Path | None,
    expected: int | None,
    product_ref: str,
    spec_ref: str | None,
    files_changed: list[str] | None,
) -> dict[str, Any]:
    """Regression anchor: the A replay on TAIEX vs the inventory's card file."""
    v5: dict[str, Any] = {"product_ref": product_ref}
    if spec_ref is not None:
        v5["spec_product_ref"] = spec_ref
        v5["app_files_changed_since_spec_ref"] = files_changed or []
        v5["note"] = (
            "first version runs a clean HEAD only; the spec's ref is not executed. "
            "Identical cards at HEAD, with the listed app/ changes, stand in for it."
        )
    if cards is None or reference_csv is None:
        v5.update({"passed": False, "error": "V5 not run: --v5-reference not given"})
        return v5
    # Both sides go through CSV text, exactly as the reference file was made.
    buf = io.StringIO()
    cards[["action", "aggregated", "confidence", "rules"]].rename_axis("date").to_csv(buf)
    buf.seek(0)
    mine = pd.read_csv(buf, dtype=str).fillna("")
    ref = pd.read_csv(reference_csv, dtype=str).fillna("")
    exp_n = expected if expected is not None else len(ref)
    v5["expected_cards"] = exp_n
    v5["cards"] = int(len(mine))
    mm = mine.merge(ref, on="date", how="outer", suffixes=("_new", "_ref"), indicator=True)
    cols = ("action", "aggregated", "confidence", "rules")
    differs = mm["_merge"] != "both"
    for col in cols:
        differs |= mm[f"{col}_new"] != mm[f"{col}_ref"]
    diff_rows = mm[differs]
    v5["differences"] = int(len(diff_rows))
    v5["difference_dates_head"] = diff_rows["date"].head(20).tolist()
    v5["passed"] = len(mine) == exp_n and len(ref) == exp_n and len(diff_rows) == 0
    return v5


# --------------------------------------------------------------------------- V6
def gate_v6(
    rp: Replayer,
    st: pd.DataFrame,
    events: Sequence[Event],
    card_days: Sequence[pd.Timestamp],
    rng: np.random.Generator,
    samples: int,
    note: str,
) -> dict[str, Any]:
    """Tool restoration vs ``back_adjust_bars`` on sampled anchors (rel 1e-9)."""
    from app.dividends.adjust import back_adjust_bars
    from scripts.replay_eval.paths import raw_bar, to_dividend_event, tool_back_adjust

    b_events = [e for e in events if e.usable]
    dev = [to_dividend_event(e, rp.symbol, rp.as_of) for e in b_events]
    picks = {
        card_days[i]
        for i in rng.choice(len(card_days), size=min(samples, len(card_days)), replace=False)
    }
    card_set = set(card_days)
    pos_of = {d: i for i, d in enumerate(st["date"])}
    for e in b_events:
        pos = pos_of[e.date]
        for off in (0, 1):
            if pos + off < len(st) and st["date"].iloc[pos + off] in card_set:
                picks.add(st["date"].iloc[pos + off])
    picks.add(card_days[-1])
    recs: list[Any] = st.reset_index(drop=True).to_dict("records")
    raw = [raw_bar(r, rp.symbol, rp.as_of) for r in recs]
    dates_np = st["date"].to_numpy()
    max_rel, exact_mismatch, n_bars = 0.0, 0, 0
    for d in sorted(picks):
        t = pos_of[d]
        lo = int(np.searchsorted(dates_np, np.datetime64(d - timedelta(days=rp.lookback))))
        prod = back_adjust_bars(raw[lo : t + 1], [x for x in dev if x.ex_date <= d.date()]).bars
        mine = tool_back_adjust(recs, lo, t, b_events, symbol=rp.symbol, as_of=rp.as_of)
        last_p, last_m = float(prod[-1].close), float(mine[-1].close)
        for bp, bm in zip(prod, mine, strict=True):
            n_bars += 1
            if (bp.open, bp.high, bp.low, bp.close) != (bm.open, bm.high, bm.low, bm.close):
                exact_mismatch += 1
            rel = abs((float(bm.close) / last_m) / (float(bp.close) / last_p) - 1.0)
            max_rel = max(max_rel, rel)
    return {
        "anchors": len(picks),
        "bars_compared": n_bars,
        "exact_ohlc_mismatches": exact_mismatch,
        "max_rel_err_close_over_last": max_rel,
        "note": note,
        "passed": exact_mismatch == 0 and max_rel <= 1e-9,
    }


def product_constants_match() -> bool:
    """The factor band restated in ``factors.py`` equals the product's."""
    from app.dividends import models

    return bool(
        models.MIN_PLAUSIBLE_FACTOR == factors_mod.PRODUCT_MIN_FACTOR
        and models.FACTOR_ROUNDING_TOLERANCE == factors_mod.PRODUCT_ROUNDING_TOLERANCE
    )


# --------------------------------------------------------------------------- V8
def gate_v8(
    rp: Replayer,
    st_raw: pd.DataFrame,
    tx_all: pd.DataFrame,
    specs: tuple[ReplaySpec, ...],
    events: Sequence[Event],
    card_days: Sequence[pd.Timestamp],
    leaky_name: str = "B",
) -> dict[str, Any]:
    """Self-test: a B' priced off X+1 must be caught by the truncation check."""
    card_set = set(card_days)
    x_in_span = [e.date for e in events if e.kind == "div" and e.date in card_set]
    leaky_full = rp.run(st_raw, tx_all, specs, only=set(x_in_span), leaky=True, check_v1=False)
    ref = leaky_full.cards[leaky_name]

    def recompute(d: pd.Timestamp) -> Card:
        r = rp.run(st_raw, tx_all, specs, only={d}, until=d, leaky=True, check_v1=False)
        return dict(r.cards[leaky_name].loc[d])

    detected = truncation_mismatches(
        x_in_span, {d: dict(ref.loc[d]) for d in ref.index} if len(ref) else {}, recompute
    )
    v1_catches: bool | None = None
    if detected:
        v1_catches = False
        try:
            rp.run(st_raw, tx_all, specs, only={pd.Timestamp(detected[0])}, leaky=True)
        except V1Violation:
            v1_catches = True
    # qa non-blocking item 1: every leaky factor's value and usability, so an
    # undetected day can be checked by hand (e.g. the leaky factor was unusable).
    leaky_by_date = {e.date: e for e in leaky_full.approx_events if e.kind == "div"}
    leaky_factors = [
        [str(d.date()), leaky_by_date[d].f, leaky_by_date[d].usable, leaky_by_date[d].reason]
        for d in x_in_span
        if d in leaky_by_date
    ]
    return {
        "x_days_tested": [str(d.date()) for d in x_in_span],
        "detected_on": detected,
        "leaky_factors": leaky_factors,
        "v1_assertion_also_stops_leaky_run": v1_catches,
        "passed": len(detected) >= 1,
    }


def gate_v1(v1_checked: int) -> dict[str, Any]:
    """Reaching this point means the in-loop assertions found 0 violations."""
    return {"window_checks": v1_checked, "violations": 0, "passed": True}
