"""Run the pre-declared interval-forecast evaluation (spec 2026-12-26, section A).

Usage (from apps/stock-desk/backend):
  PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=<venv> \
  uv run --frozen python <this file>
No network, no product imports beyond the read-only replay_eval loaders.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "apps/stock-desk/backend"), str(HERE)]

import range_lib as rl  # noqa: E402

from scripts.replay_eval import factors as fx  # noqa: E402
from scripts.replay_eval import twse_raw as tw  # noqa: E402

RAW = ROOT / "work/research/2026-12-16-預測準確度盤點/data/raw"
SPEC = HERE.parent / "2026-12-26-區間預測規格-quant.md"
OUT = HERE / "out"
SYMS = ("TAIEX", "0050", "2330")
TODAY = pd.Timestamp("2026-12-26")
END = pd.Timestamp("2026-12-15")
IS_END = pd.Timestamp("2020-12-31")
SEED, REPS = 20261226, 5000
GRID = [round(0.1 * k, 1) for k in range(1, 10)]


def stock_logret(st: pd.DataFrame, tx_close: pd.Series, off: list, symbol: str) -> np.ndarray:
    """Daily total log returns; raises when any corporate action is unusable."""
    ev = fx.compute_factors(st, tx_close, source="official", official=off, symbol=symbol)
    assert all(e.usable for e in ev), [e.date for e in ev if not e.usable]
    f = pd.Series(1.0, index=st["date"])
    for e in ev:
        f.loc[e.date] = e.f
    c = st["close"].to_numpy(float)
    r = np.full(len(c), np.nan)
    r[1:] = np.log(c[1:] / (c[:-1] * f.to_numpy()[1:]))
    return r


def load() -> tuple[dict, dict, pd.Series, list]:
    tx, dup = tw.load_taiex(RAW)
    old = tw.restrict(tx, None, pd.Timestamp("2002-12-31"))
    tx = tw.restrict(tw.longest_contiguous(tx), None, END)
    off = fx.load_official_events(RAW / "official/official_factors.csv")
    cols = ("open", "high", "low", "close")
    frames, q = {"TAIEX": tx, "TAIEX_1999_2002": old}, {"TAIEX": tw.quality(tx, cols, dup, TODAY)}
    for s in ("0050", "2330"):
        st, dup = tw.load_stock(RAW, s)
        st = tw.restrict(tw.longest_contiguous(st), None, END)
        frames[s] = st
        q[s] = tw.quality(st, cols, dup, TODAY)
        ev = fx.compute_factors(
            st, tx.set_index("date")["close"], source="official", official=off, symbol=s
        )
        q[s]["official_factors"] = fx.verify_official(st, ev, off, s)
    rows = [
        (tw.roc_date(r[0]), float(r[1].replace(",", "")))
        for p in sorted((RAW / "taiex_tr/taiex_tr").glob("*.json"))
        for doc in [json.loads(p.read_bytes())]
        if doc.get("stat") == "OK"
        for r in doc["data"]
    ]
    tr = pd.DataFrame(rows, columns=["date", "close"]).drop_duplicates("date")
    tr["date"] = pd.to_datetime(tr["date"])
    frames["TAIEX_TR"] = tw.restrict(tr.sort_values("date").reset_index(drop=True), None, END)
    return frames, q, tx.set_index("date")["close"], off


def index_logret(df: pd.DataFrame) -> np.ndarray:
    return np.concatenate([[np.nan], np.diff(np.log(df["close"].to_numpy(float)))])


def shift_sigma(sig: np.ndarray, k: int) -> np.ndarray:
    """``out[t] = sig[t + k]`` (k > 0 peeks ahead: look-ahead placebo only)."""
    return pd.Series(sig).shift(-k).to_numpy()


def high_vol(r: np.ndarray) -> np.ndarray:
    rv = pd.Series(r).rolling(20).std(ddof=1)
    thr = rv.rolling(500, min_periods=250).quantile(0.8)
    return (rv >= thr).to_numpy() & thr.notna().to_numpy()


def evaluate(dates: pd.Series, r: np.ndarray, h: int, nominal: float, sigma=None) -> pd.DataFrame:
    """One row per origin where all three methods are computable and y is realised."""
    y = rl.targets(r, h)
    sig = rl.ewma_sigma(r) if sigma is None else sigma
    a = round((1 - nominal) / 2, 10)
    probs = np.array([a, 1 - a])
    hv = high_vol(r)
    rows = []
    for t in range(len(r) - h):
        q = rl.forecast_at(r, t, h, probs, sig)
        if any(v is None for v in q.values()):
            continue
        row = {"t": t, "date": dates[t], "due": dates[t + h], "y": 100 * y[t], "hv": hv[t]}
        for m, v in q.items():
            row[f"lo_{m}"], row[f"hi_{m}"] = 100 * v[0], 100 * v[1]
        rows.append(row)
    d = pd.DataFrame(rows)
    for m in rl.METHODS:
        lo, hi, yy = d[f"lo_{m}"].to_numpy(), d[f"hi_{m}"].to_numpy(), d["y"].to_numpy()
        d[f"hit_{m}"] = (lo <= yy) & (yy <= hi)
        d[f"w_{m}"] = rl.winkler(lo, hi, yy, nominal)
        d[f"pb_{m}"] = (rl.pinball(lo, yy, a) + rl.pinball(hi, yy, 1 - a)) / 2
    d["seg"] = np.where(d["due"] <= IS_END, "IS", np.where(d["date"] > IS_END, "OOS", "embargo"))
    return d


def summarise(d: pd.DataFrame, h: int, nominal: float, blocks: tuple[int, int]) -> dict:
    out = {"n_daily": len(d), "first": str(d["date"].iloc[0].date()),
           "last": str(d["date"].iloc[-1].date()), "n_nonoverlap": len(d.iloc[::h])}
    idx = {b: rl.block_idx(len(d), b, REPS, SEED) for b in blocks}
    wc = d["w_C"].to_numpy()
    for m in rl.METHODS:
        hit, w = d[f"hit_{m}"].to_numpy(), d[f"w_{m}"].to_numpy()
        ph = []
        for p in range(h):
            hp = d[f"hit_{m}"].iloc[p::h].to_numpy()
            ph.append({"n": len(hp), "coverage": float(hp.mean()),
                       "kupiec_p": rl.kupiec(hp, nominal)[1],
                       "christoffersen_p": rl.christoffersen(hp)[1]})
        res = {
            "coverage": float(hit.mean()),
            "miss_low": float((d["y"] < d[f"lo_{m}"]).mean()),
            "miss_high": float((d["y"] > d[f"hi_{m}"]).mean()),
            "mean_width": float((d[f"hi_{m}"] - d[f"lo_{m}"]).mean()),
            "winkler": float(w.mean()), "pinball": float(d[f"pb_{m}"].mean()),
            "winkler_rel_C": float(w.mean() / wc.mean() - 1),
            "phase0": ph[0],
            "phase_coverage": [x["coverage"] for x in ph],
            "phase_kupiec_p": [x["kupiec_p"] for x in ph],
            "phase_christoffersen_p": [x["christoffersen_p"] for x in ph],
            "coverage_high_vol": float(d.loc[d["hv"], f"hit_{m}"].mean()),
            "coverage_other": float(d.loc[~d["hv"], f"hit_{m}"].mean()),
            "n_high_vol": int(d["hv"].sum()),
            "coverage_by_year": {int(k): float(v) for k, v in
                                 d.groupby(d["date"].dt.year)[f"hit_{m}"].mean().items()},
        }
        for b in blocks:
            res[f"coverage_ci_b{b}"] = rl.ci(hit[idx[b]].mean(axis=1))
            res[f"winkler_rel_C_ci_b{b}"] = rl.ci(
                w[idx[b]].mean(axis=1) / wc[idx[b]].mean(axis=1) - 1)
        out[m] = res
    return out


def gates(s: dict, m: str) -> dict:
    x = s[m]
    lo, hi = x["coverage_ci_b20"]
    g = {
        "G1": 0.75 <= x["coverage"] <= 0.85,
        "G2": x["phase0"]["kupiec_p"] >= 0.05 and lo <= 0.80 <= hi,
        "G3": None if m == "C" else x["winkler_rel_C"] <= 0,
        "G4": 0.70 <= x["coverage_high_vol"] <= 0.90,
        "G5": all(0.65 <= v <= 0.95 for v in x["coverage_by_year"].values()),
    }
    g["pass"] = all(v for v in g.values() if v is not None)
    return g


def select(is_sum: dict) -> dict:
    """Spec A.5, in-sample only."""
    score = {m: float(np.mean([math.log(is_sum[s][m]["winkler"] / is_sum[s]["C"]["winkler"])
                               for s in SYMS])) for m in rl.METHODS}
    cov = {m: float(np.mean([is_sum[s][m]["coverage"] for s in SYMS])) for m in rl.METHODS}
    ok = [m for m in rl.METHODS if 0.72 <= cov[m] <= 0.88]
    pool = ok or list(rl.METHODS)
    best = min(pool, key=lambda m: score[m])
    chosen = next(m for m in pool if score[m] - score[best] < 0.01)
    return {"mean_log_winkler_ratio_vs_C": score, "mean_coverage": cov, "eligible": ok,
            "chosen": chosen}


def instrument_stats(d: pd.Series, r: np.ndarray, lo: str, hi: str) -> dict:
    x = pd.Series(r, index=d)[lo:hi].dropna()
    eq = np.exp(x.cumsum())
    full = np.concatenate([[1.0], eq.to_numpy()])
    dd = full / np.maximum.accumulate(full) - 1
    j = int(dd.argmin())
    i = int(full[: j + 1].argmax())
    simple = np.expm1(x)
    lab = [None, *x.index]
    return {"cagr": float(eq.iloc[-1] ** (252 / len(x)) - 1),
            "ann_vol": float(simple.std(ddof=1) * math.sqrt(252)), "mdd": float(dd[j]),
            "mdd_peak": str(lab[i])[:10], "mdd_trough": str(lab[j])[:10]}


def lookahead(frames, rets, tx_close, off, full5) -> dict:
    rng = np.random.default_rng(SEED)
    probs = np.array([0.1, 0.9])
    out = {}
    for s in SYMS:
        d = full5[s][full5[s]["seg"] == "OOS"]
        pick = d.iloc[np.sort(rng.choice(len(d), 60, replace=False))]
        m1 = m2 = 0.0
        for row in pick.itertuples():
            t = row.t
            cut = frames[s].iloc[: t + 1].reset_index(drop=True)
            if s == "TAIEX":
                rc = index_logret(cut)
            else:
                known = [e for e in off if e.ex_date <= row.date]
                rc = stock_logret(cut, tx_close[: row.date], known, s)
            noisy = rets[s].copy()
            noisy[t + 1:] = rng.normal(0, 0.05, len(noisy) - t - 1)
            a = rl.forecast_at(rc, t, 5, probs)
            b = rl.forecast_at(noisy, t, 5, probs, rl.ewma_sigma(noisy))
            for m in rl.METHODS:
                ref = np.array([getattr(row, f"lo_{m}"), getattr(row, f"hi_{m}")]) / 100
                m1 = max(m1, float(np.abs(a[m] - ref).max()))
                m2 = max(m2, float(np.abs(b[m] - ref).max()))
        out[s] = {"L1_max_abs_diff": m1, "L2_max_abs_diff": m2, "n": 60}
    out["L1_pass"] = all(out[s]["L1_max_abs_diff"] <= 1e-12 for s in SYMS)
    out["L2_pass"] = all(out[s]["L2_max_abs_diff"] <= 1e-12 for s in SYMS)
    shifts = {}
    for k in (5, 1, -1, -5):
        rel = {}
        for s in SYMS:
            sig = shift_sigma(rl.ewma_sigma(rets[s]), k)
            e = evaluate(frames[s]["date"], rets[s], 5, 0.8, sig)
            j = e.merge(full5[s], on="t", suffixes=("_x", ""))
            j = j[j["seg"] == "OOS"]
            rel[s] = float(j["w_B_x"].mean() / j["w_B"].mean() - 1)
        rel["mean"] = float(np.mean([rel[s] for s in SYMS]))
        shifts[f"sigma_t{k:+d}"] = rel
    out["shift_winkler_change"] = shifts
    out["L4_pass"] = shifts["sigma_t+5"]["mean"] <= -0.03
    out["L5_pass"] = shifts["sigma_t-5"]["mean"] >= -0.01
    return out


def main() -> None:
    OUT.mkdir(exist_ok=True)
    text = SPEC.read_text(encoding="utf-8")
    prereg = text[text.index("<!-- PREREG-BEGIN -->"): text.index("<!-- PREREG-END -->")]
    frames, quality, tx_close, off = load()
    rets = {s: index_logret(frames[s]) if s.startswith("TAIEX")
            else stock_logret(frames[s], tx_close, off, s) for s in frames}
    configs = {"h5_80": (5, 0.8, (20, 60)), "h1_80": (1, 0.8, (20, 60)),
               "h20_80": (20, 0.8, (60, 120)), "h5_50": (5, 0.5, (20, 60))}
    res: dict = {}
    full = {}
    for name, (h, nom, blocks) in configs.items():
        full[name] = {s: evaluate(frames[s]["date"], rets[s], h, nom) for s in SYMS}
        res[name] = {seg: {s: summarise(d[d["seg"] == seg].reset_index(drop=True), h, nom, blocks)
                           for s, d in full[name].items()} for seg in ("IS", "OOS")}
    sel = select(res["h5_80"]["IS"])
    chosen = sel["chosen"]
    verdict = {s: gates(res["h5_80"]["OOS"][s], chosen) for s in SYMS}
    ref = {m: {s: gates(res["h5_80"]["OOS"][s], m) for s in SYMS} for m in rl.METHODS}

    rel = []
    for nom in GRID:
        for s in SYMS:
            d = evaluate(frames[s]["date"], rets[s], 5, nom)
            for seg in ("IS", "OOS"):
                x = d[d["seg"] == seg]
                for m in rl.METHODS:
                    rel.append({"symbol": s, "segment": seg, "method": m, "nominal": nom,
                                "coverage": x[f"hit_{m}"].mean(), "n_daily": len(x)})
    pd.DataFrame(rel).round(4).to_csv(OUT / "reliability_h5.csv", index=False)

    desc = {}
    for s in ("TAIEX_1999_2002", "TAIEX_TR"):
        d = evaluate(frames[s]["date"], rets[s], 5, 0.8)
        desc[s] = summarise(d, 5, 0.8, (20, 60))
    trail = {}
    for s in SYMS:
        d = full["h5_80"][s]
        d = d[d["seg"] == "OOS"]
        c = d[f"hit_{chosen}"].astype(float).rolling(252).mean().dropna()
        trail[s] = {"min": float(c.min()), "max": float(c.max()), "last": float(c.iloc[-1]),
                    "share_below_70": float((c < 0.70).mean()),
                    "share_outside_75_85": float(((c < 0.75) | (c > 0.85)).mean())}
    stats = {s: {"IS": instrument_stats(frames[s]["date"], rets[s], "2016-01-01", "2020-12-31"),
                 "OOS": instrument_stats(frames[s]["date"], rets[s], "2021-01-01", "2026-12-15")}
             for s in SYMS}
    la = lookahead(frames, rets, tx_close, off, full["h5_80"])

    files = tw.raw_files(RAW, list(SYMS)) + sorted((RAW / "taiex_tr/taiex_tr").glob("*.json"))
    files.append(RAW / "official/official_factors.csv")
    dig = hashlib.sha256()
    for p in files:
        dig.update(hashlib.sha256(p.read_bytes()).digest())
    doc = {
        "prereg_sha256": hashlib.sha256(prereg.encode()).hexdigest(),
        "code_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (HERE / "range_lib.py", Path(__file__).resolve())},
        "raw_files": len(files), "raw_combined_sha256": dig.hexdigest(),
        "quality": quality, "selection_in_sample": sel, "verdict_oos": verdict,
        "gates_all_methods_oos_reference_only": ref, "results": res, "descriptive": desc,
        "trailing_252_coverage_oos": trail, "instrument_stats": stats, "lookahead": la,
    }
    (OUT / "results.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1, default=lambda o: o.item()), "utf-8")
    rows = []
    for name, segs in res.items():
        for seg, by in segs.items():
            for s, x in by.items():
                for m in rl.METHODS:
                    y = x[m]
                    b0 = configs[name][2][0]
                    rows.append({
                        "target": name, "segment": seg, "symbol": s, "method": m,
                        "first": x["first"], "last": x["last"], "n_daily": x["n_daily"],
                        "n_nonoverlap": x["n_nonoverlap"], "coverage": y["coverage"],
                        "cov_lo": y[f"coverage_ci_b{b0}"][0], "cov_hi": y[f"coverage_ci_b{b0}"][1],
                        "miss_low": y["miss_low"], "miss_high": y["miss_high"],
                        "kupiec_p_phase0": y["phase0"]["kupiec_p"],
                        "christoffersen_p_phase0": y["phase0"]["christoffersen_p"],
                        "mean_width_pct": y["mean_width"], "winkler": y["winkler"],
                        "pinball": y["pinball"], "winkler_rel_C": y["winkler_rel_C"],
                        "rel_lo": y[f"winkler_rel_C_ci_b{b0}"][0],
                        "rel_hi": y[f"winkler_rel_C_ci_b{b0}"][1],
                        "coverage_high_vol": y["coverage_high_vol"], "n_high_vol": y["n_high_vol"],
                        "coverage_other": y["coverage_other"],
                        **{f"y{k}": v for k, v in y["coverage_by_year"].items()}})
    pd.DataFrame(rows).round(4).to_csv(OUT / "summary.csv", index=False)
    parts = []
    for s, d in full["h5_80"].items():
        keep = [c for c in d.columns if c != "t" and not c.startswith(("w_", "pb_"))]
        x = d[keep].assign(symbol=s)
        x[["date", "due"]] = x[["date", "due"]].apply(lambda c: c.dt.strftime("%Y-%m-%d"))
        parts.append(x)
    pd.concat(parts).round(3).to_csv(OUT / "daily_h5_80.csv", index=False)


if __name__ == "__main__":
    main()
