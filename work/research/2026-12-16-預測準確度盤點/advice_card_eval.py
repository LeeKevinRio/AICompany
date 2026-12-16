"""Replay the product's advice card (app/advice, rules/default.yaml 1.1.0) day by
day on official TWSE daily bars and measure what happened afterwards.

The card is produced by the product's own code -- ``compute_signals`` and
``build_advice`` -- on exactly the bars the advice API would load on that day
(``[t - 540 calendar days, t]``, raw unadjusted prices as the product uses;
ADR-0020 OBSERVATION_LOOKBACK_DAYS). Only bars dated <= t are ever handed to
the product code (asserted). Forward returns use a dividend/split-adjusted
series built from TWSE's own reference prices (see twse_load.py).

The rule set was never fitted to data (its weights and thresholds were set by
hand before this run), so every day here is out-of-sample in the sense of "no
fitting"; the authors did know the general market history. Nothing is tuned.

Usage: python -I advice_card_eval.py <raw_dir> <backend_dir> <out_json> SYM [SYM ...]
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from stats_lib import metrics, round_trips, wilson  # noqa: E402
from twse_load import load_stock, load_taiex, longest_contiguous, quality_report  # noqa: E402

LOOKBACK_DAYS = 540
HORIZONS = (5, 20, 60)
FEE = 0.001425
TAX = {"stock": 0.003, "etf": 0.001}
SEED = 20261216
DEFENSIVE = {"reduce", "stop_loss", "take_profit"}


def _guard_secrets_and_databases() -> None:
    """Fail loudly if anything in the product import chain tries to open an
    ``.env*`` file or a SQLite database (this study must touch neither)."""
    import builtins
    import os

    original = builtins.open

    def guarded(file, *args, **kwargs):  # type: ignore[no-untyped-def]
        name = os.path.basename(str(file))
        if name.startswith(".env") or name.endswith(".db"):
            raise RuntimeError(f"blocked open of {file!r}")
        return original(file, *args, **kwargs)

    builtins.open = guarded


def replay_cards(symbol: str, df: pd.DataFrame) -> pd.DataFrame:
    from app.advice.engine import build_advice
    from app.advice.limits import PortfolioContext
    from app.data.interface import PriceBar
    from app.signals.service import compute_signals

    df = df[df["close"] > 0].reset_index(drop=True)
    as_of = datetime(2026, 12, 16, tzinfo=timezone.utc)
    bars = [
        PriceBar(symbol=symbol, market="TW", date=row.date.date(), open=Decimal(str(row.open)),
                 high=Decimal(str(row.high)), low=Decimal(str(row.low)), close=Decimal(str(row.close)),
                 volume=int(row.volume) if row.volume == row.volume else 0, currency="TWD",
                 as_of=as_of, source="twse_official_research")
        for row in df.itertuples()
    ]
    dates = df["date"]
    first_full = dates.iloc[0] + timedelta(days=LOOKBACK_DAYS)
    out = []
    lo = 0
    for t in range(len(df)):
        d = dates.iloc[t]
        if d < first_full:
            continue
        while dates.iloc[lo] < d - timedelta(days=LOOKBACK_DAYS):
            lo += 1
        window = bars[lo : t + 1]
        assert window[-1].date == d.date() and all(b.date <= d.date() for b in window)
        signals = compute_signals(symbol, window)
        card = build_advice(symbol=symbol, signals=signals,
                            portfolio=PortfolioContext(symbol=symbol, close=float(df["close"].iloc[t]),
                                                      position_market_value_twd=0.0, quantity=0.0),
                            budget_from_default=False)
        out.append({"date": d, "action": card["action"], "aggregated": card["aggregated_action"],
                    "confidence": card["confidence"],
                    "rules": ",".join(sorted(m["id"] for m in card["matched_rules"]))})
    return pd.DataFrame(out).set_index("date")


def boot_diff(fwd: np.ndarray, a: np.ndarray, b: np.ndarray, block: int, reps: int = 3000):
    n = len(fwd)
    rng = np.random.default_rng(SEED)
    nb = int(np.ceil(n / block))
    base = np.arange(block)
    res = np.empty(reps)
    for i in range(reps):
        idx = ((rng.integers(0, n, nb)[:, None] + base[None, :]) % n).ravel()[:n]
        f, aa, bb = fwd[idx], a[idx], b[idx]
        res[i] = f[aa].mean() - f[bb].mean() if aa.any() and bb.any() else np.nan
    return float(fwd[a].mean() - fwd[b].mean()), float(np.nanquantile(res, 0.025)), float(np.nanquantile(res, 0.975))


def follow_card(cards: pd.DataFrame, adj: pd.Series, lag: int, tax: float) -> tuple[pd.Series, pd.Series]:
    """In the market from an 'add' card, out after a defensive card; 'hold' and
    'insufficient_data' keep the previous state. Starts flat."""
    state, pos = 0.0, []
    for a in cards["action"]:
        if a == "add":
            state = 1.0
        elif a in DEFENSIVE:
            state = 0.0
        pos.append(state)
    sig = pd.Series(pos, index=cards.index)
    ret = adj.pct_change().reindex(cards.index)
    exp = sig.shift(lag).fillna(0.0)
    ch = exp.diff().fillna(exp.iloc[0])
    cost = (ch > 0) * FEE + (ch < 0) * (FEE + tax)
    return (exp * ret - cost).iloc[1:], exp.iloc[1:]


def main() -> None:
    raw, backend, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    symbols = sys.argv[4:]
    _guard_secrets_and_databases()
    sys.path.insert(0, str(backend))
    report: dict[str, object] = {}
    pooled = []
    for sym in symbols:
        t0 = time.time()
        if sym == "TAIEX":
            # The index as an instrument (proxy for a broad-market ETF such as
            # 0050): price index, no volume (volume rules are skipped by the
            # engine), no dividends in the forward returns.
            df = longest_contiguous(load_taiex(raw))
            df["volume"] = 0
            df["adj_close"] = df["close"]
            df["event_factor"] = 1.0
            df["change"] = float("nan")
        else:
            df = longest_contiguous(load_stock(raw, sym))
        q = quality_report(df, "close")
        events = df.loc[df["event_factor"] != 1.0, ["date", "close", "change", "event_factor"]]
        cards = replay_cards(sym, df)
        cards.to_csv(out_path.parent / f"advice_cards_{sym}.csv")
        adj = df.set_index("date")["adj_close"]
        rec: dict[str, object] = {"quality": q, "corporate_action_days": int(len(events)),
                                  "corporate_action_sample": [
                                      [str(r.date.date()), round(r.event_factor, 5)] for r in events.tail(6).itertuples()],
                                  "cards": int(len(cards)), "first_card": str(cards.index[0].date()),
                                  "last_card": str(cards.index[-1].date()),
                                  "action_share": cards["action"].value_counts(normalize=True).round(4).to_dict()}
        tax = TAX["etf"] if (sym.startswith("00") or sym == "TAIEX") else TAX["stock"]
        cond = {}
        for h in HORIZONS:
            fwd = (adj.shift(-h) / adj - 1).reindex(cards.index)
            ok = fwd.notna()
            f = fwd[ok].to_numpy()
            acts = cards.loc[ok, "action"].to_numpy()
            uncond = float(f.mean())
            per = {}
            for a in ("add", "hold", "reduce", "stop_loss", "take_profit", "insufficient_data"):
                m = acts == a
                if m.sum() == 0:
                    continue
                grid_idx = np.where(m)[0]
                # non-overlapping: greedy, skip events within h sessions of the last kept one
                kept, last = [], -10**9
                for i in grid_idx:
                    if i - last >= h:
                        kept.append(i)
                        last = i
                k_up = int((f[kept] > 0).sum())
                per[a] = {"n_days": int(m.sum()), "mean": float(f[m].mean()), "median": float(np.median(f[m])),
                          "up_rate": float((f[m] > 0).mean()),
                          "nonoverlap_n": len(kept), "nonoverlap_up_rate": k_up / len(kept),
                          "nonoverlap_wilson95": wilson(k_up, len(kept))}
            add_m = acts == "add"
            def_m = np.isin(acts, list(DEFENSIVE))
            diff = boot_diff(f, add_m, def_m, block=max(2 * h, 20)) if add_m.any() and def_m.any() else None
            cond[f"h{h}"] = {"unconditional_mean": uncond, "unconditional_up_rate": float((f > 0).mean()),
                             "by_action": per, "add_minus_defensive_mean_diff_boot95": diff}
            for i, dt in enumerate(cards.index[ok]):
                pooled.append({"sym": sym, "h": h, "date": dt, "action": acts[i], "fwd": f[i], "excess": f[i] - uncond})
        rec["conditional"] = cond
        strat = {}
        mid = cards.index[len(cards) // 2]
        for lag in (1, 2, 0):
            s, exp = follow_card(cards, adj, lag, tax)
            bh = adj.pct_change().reindex(s.index)
            name = "PLACEBO_lookahead_lag0" if lag == 0 else f"lag{lag}"
            for seg, (a, b) in {"full": (None, None), "first_half": (None, mid), "second_half": (mid, None)}.items():
                ss, bb, ee = s.loc[a:b], bh.loc[a:b], exp.loc[a:b]
                m = metrics(ss)
                m.update(round_trips(ee, bb))
                m["time_in_market"] = float(ee.mean())
                m["switches"] = int(ee.diff().abs().sum())
                strat[f"{name}/{seg}"] = {"follow_card": m, "buy_and_hold_no_cost": metrics(bb)}
        rec["follow_card_strategy"] = strat
        rec["seconds"] = round(time.time() - t0, 1)
        report[sym] = rec
        print(sym, "done", rec["seconds"], "s", flush=True)
    pdf = pd.DataFrame(pooled)
    pooled_out = {}
    for h in HORIZONS:
        g = pdf[pdf["h"] == h]
        row = {}
        for a, grp in g.groupby("action"):
            row[a] = {"n_days": int(len(grp)), "mean_excess_vs_symbol_uncond": float(grp["excess"].mean()),
                      "up_rate": float((grp["fwd"] > 0).mean())}
        row["all_up_rate"] = float((g["fwd"] > 0).mean())
        pooled_out[f"h{h}"] = row
    report["pooled_across_symbols"] = pooled_out
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str)[:3000])


if __name__ == "__main__":
    main()
