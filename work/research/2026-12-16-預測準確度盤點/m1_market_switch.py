"""Evaluate the playbook's M1 market master switch on official TWSE data.

M1 (app/playbook/engine.py ``_defense_transition`` + indicators.py
``consecutive_days_below``; RuleParams m1_consecutive_days=3,
index_monthly_line_window=20): defense turns on at the close of a session whose
TAIEX close is below its own 20-day MA for >= 3 consecutive sessions; it turns
off at the first close not below the MA. Re-implemented here (no product code
is imported) and checked for look-ahead below.

The implicit prediction M1 makes: "while defense is on, the market's next
weeks are worse than otherwise". Two tests:

1. Conditional forward returns of the TAIEX total-return index (MFI94U) after
   defense-on vs normal sessions, h = 5 and 20 sessions.
2. A timing proxy: hold the total-return index while normal, cash (0%) while in
   defense, versus Buy & Hold of the same index, with costs. This is NOT the
   playbook (which trades 5 user-chosen stocks in batches); it isolates the
   only part of the playbook that is a market call.

No parameter is fitted. Usage:
  python -I m1_market_switch.py <raw_dir> <out_json> [tr|price|0050]

The return leg is the TWSE total-return index (MFI94U, "tr") or, when that
download is not available, 0050's dividend/split-adjusted series ("0050").
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats_lib import metrics, round_trips, wilson  # noqa: E402
from twse_load import load_stock, load_taiex, load_taiex_tr, longest_contiguous, quality_report  # noqa: E402

MA_WINDOW = 20
CONSECUTIVE = 3
# Product CostModel defaults (app/backtest/costs.py), unverified by data-engineer.
FEE = 0.001425
TAX_ETF = 0.001
SLIPPAGE_BPS = (0.0, 10.0)
SEED = 20261216


def defense_state(close: pd.Series) -> pd.Series:
    ma = close.rolling(MA_WINDOW, min_periods=MA_WINDOW).mean()
    below = (close < ma) & ma.notna()
    run = np.zeros(len(close), dtype=int)
    for i, b in enumerate(below.to_numpy()):
        run[i] = run[i - 1] + 1 if (b and i > 0) else (1 if b else 0)
    state = np.zeros(len(close), dtype=bool)
    for i in range(len(close)):
        prev = state[i - 1] if i > 0 else False
        if ma.iloc[i] != ma.iloc[i]:  # MA undefined: carry (product carries on missing line)
            state[i] = prev
        elif not prev and below.iloc[i] and run[i] >= CONSECUTIVE:
            state[i] = True
        elif prev and not below.iloc[i]:
            state[i] = False
        else:
            state[i] = prev
    return pd.Series(state, index=close.index)


def truncation_invariance(close: pd.Series, state: pd.Series, n_checks: int = 60) -> int:
    rng = np.random.default_rng(SEED)
    picks = rng.integers(MA_WINDOW + 5, len(close), size=n_checks)
    bad = 0
    for p in picks:
        if bool(defense_state(close.iloc[: p + 1]).iloc[-1]) != bool(state.iloc[p]):
            bad += 1
    return bad


def strategy(tr_ret: pd.Series, exposure: pd.Series, slippage_bps: float) -> pd.Series:
    exp = exposure.reindex(tr_ret.index).fillna(0.0)
    change = exp.diff().fillna(exp.iloc[0])
    buy_cost = (change > 0) * (FEE + slippage_bps / 1e4)
    sell_cost = (change < 0) * (FEE + TAX_ETF + slippage_bps / 1e4)
    return exp * tr_ret - buy_cost - sell_cost


def group_diff_bootstrap(fwd: pd.Series, flag: pd.Series, block: int, reps: int = 4000):
    """Circular block bootstrap of mean(fwd | flag) - mean(fwd | ~flag)."""
    f = fwd.to_numpy()
    g = flag.to_numpy()
    n = len(f)
    rng = np.random.default_rng(SEED)
    n_blocks = int(np.ceil(n / block))
    base = np.arange(block)
    out = np.empty(reps)
    for i in range(reps):
        idx = ((rng.integers(0, n, n_blocks)[:, None] + base[None, :]) % n).ravel()[:n]
        ff, gg = f[idx], g[idx]
        out[i] = ff[gg].mean() - ff[~gg].mean() if gg.any() and (~gg).any() else np.nan
    point = f[g].mean() - f[~g].mean()
    return float(point), float(np.nanquantile(out, 0.025)), float(np.nanquantile(out, 0.975))


def main() -> None:
    raw = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    leg = sys.argv[3] if len(sys.argv) > 3 else "tr"
    px = longest_contiguous(load_taiex(raw)).set_index("date")
    if leg == "tr":
        tr = longest_contiguous(load_taiex_tr(raw)).set_index("date")
        tax = TAX_ETF
    elif leg == "price":
        # Fallback: the price index itself (no dividends). Biased in M1's favour:
        # Buy & Hold loses every dividend, the switch only those paid while in.
        tr = px[["close"]].rename(columns={"close": "tr"})
        tax = TAX_ETF
    else:
        st0 = longest_contiguous(load_stock(raw, leg))
        tr = st0.set_index("date")[["adj_close"]].rename(columns={"adj_close": "tr"})
        tax = TAX_ETF
    report: dict[str, object] = {
        "return_leg": leg,
        "quality": {"taiex": quality_report(px.reset_index(), "close"), "return_leg": quality_report(tr.reset_index(), "tr")},
    }
    state = defense_state(px["close"])
    report["lookahead_truncation_mismatches_of_60"] = truncation_invariance(px["close"], state)

    common = tr.index.intersection(px.index)
    report["dates_in_tr_not_in_price"] = int(len(tr.index.difference(px.index)))
    tr_close = tr.loc[common, "tr"]
    st = state.loc[common]
    tr_ret = tr_close.pct_change().iloc[1:]
    del st

    # --- 1. conditional forward returns ------------------------------------
    cond = {}
    for h in (5, 20):
        fwd = (tr_close.shift(-h) / tr_close - 1).dropna()
        flag = state.reindex(fwd.index).astype(bool)
        d, lo, hi = group_diff_bootstrap(fwd, flag, block=max(2 * h, 20))
        grid = fwd.iloc[::h]
        gflag = flag.loc[grid.index]
        k_def, n_def = int((grid[gflag] > 0).sum()), int(gflag.sum())
        k_nor, n_nor = int((grid[~gflag] > 0).sum()), int((~gflag).sum())
        cond[f"h{h}"] = {
            "share_of_sessions_in_defense": float(flag.mean()),
            "mean_fwd_defense": float(fwd[flag].mean()),
            "mean_fwd_normal": float(fwd[~flag].mean()),
            "median_fwd_defense": float(fwd[flag].median()),
            "median_fwd_normal": float(fwd[~flag].median()),
            "diff_mean_defense_minus_normal": d,
            "diff_block_bootstrap_95": [lo, hi],
            "nonoverlap_up_rate_defense": [k_def, n_def, k_def / n_def if n_def else None, wilson(k_def, n_def)],
            "nonoverlap_up_rate_normal": [k_nor, n_nor, k_nor / n_nor if n_nor else None, wilson(k_nor, n_nor)],
            "sd_fwd_defense": float(fwd[flag].std()),
            "sd_fwd_normal": float(fwd[~flag].std()),
        }
    report["conditional_forward_returns"] = cond

    # --- 2. timing proxy vs Buy & Hold -------------------------------------
    full_state = state.reindex(tr_close.index).astype(bool)
    variants = {
        # exposure on day d decided at close d-1 (trade at that close: optimistic bound)
        "lag1_trade_at_signal_close": (~full_state).astype(float).shift(1),
        # trade at close of the next session (conservative bound; playbook uses T+1 open)
        "lag2_trade_next_close": (~full_state).astype(float).shift(2),
        # look-ahead placebo: uses the close of the same day it trades on
        "PLACEBO_lookahead_lag0": (~full_state).astype(float),
    }
    mid = tr_ret.index[len(tr_ret) // 2]
    periods = {
        "full": (None, None),
        "first_half": (None, mid),
        "second_half": (mid, None),
        "2003-2014": ("2003-01-01", "2014-12-31"),
        "2015-2026": ("2015-01-01", "2026-12-31"),
        "2023-2026": ("2023-01-01", "2026-12-31"),
    }
    strat_out = {}
    for pname, (a, b) in periods.items():
        rr = tr_ret.loc[a:b]
        if len(rr) < 250:
            continue
        block = {"buy_and_hold_tr_no_cost": metrics(rr)}
        for vname, exp in variants.items():
            for slip in SLIPPAGE_BPS:
                s = strategy(rr, exp.loc[rr.index], slip)
                m = metrics(s)
                e = exp.loc[rr.index].fillna(0)
                m["switches"] = int(e.diff().abs().sum())
                m["time_in_market"] = float(e.mean())
                m.update(round_trips(e, rr))
                block[f"{vname}_slip{int(slip)}bps"] = m
        strat_out[pname] = block
    report["timing_proxy"] = strat_out

    yearly = []
    exp = variants["lag2_trade_next_close"]
    s = strategy(tr_ret, exp.loc[tr_ret.index], 0.0)
    for y, grp in tr_ret.groupby(tr_ret.index.year):
        yearly.append(
            {
                "year": int(y),
                "bh": float((1 + grp).prod() - 1),
                "m1_lag2": float((1 + s.loc[grp.index]).prod() - 1),
            }
        )
    report["yearly_lag2_slip0"] = yearly
    report["years_m1_beats_bh"] = int(sum(1 for r in yearly if r["m1_lag2"] > r["bh"]))
    report["years_total"] = len(yearly)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
