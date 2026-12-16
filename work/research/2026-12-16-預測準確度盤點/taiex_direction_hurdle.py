"""How hard is the 3-/5-day TAIEX direction task? Baselines only.

This script computes the *realised* 3-class labels of the pre-registered
direction definition (dirdef-v1.0 draft v0.32 section 2.1: z = ln(P(T+h)/P(T))
/ (sigma_d(T) * sqrt(h)), sigma_d = ddof-1 std of the 60 daily log returns
ending at T, K_h = 0.43, EPS = 1e-12) on the official TWSE TAIEX price index,
and the hit rates of the *baselines* B0, B1, B2, B6, B7, B8 (section 3).

It deliberately does NOT evaluate the frozen market rules
(app/outlook/rules/h3.yaml, h5.yaml). Producing the registered rules' labels
on a real ^TWII-equivalent series outside an approved replay is ruled out by
risk RC-130 (ADR-0030 D-8 point 7, pre-registration section 4.7). The output
of this script is therefore the bar any direction call has to clear, not the
product's accuracy.

Usage: python -I taiex_direction_hurdle.py <raw_dir> <out_json>
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats_lib import wilson  # noqa: E402
from twse_load import load_taiex, longest_contiguous  # noqa: E402

K = 0.43
EPS = 1e-12
SIGMA_WINDOW = 60
SIGMA_FLOOR = 0.001
B2_N = 250
B2_MIN = 120
TIE_ORDER = ("range", "bullish", "bearish")


def label(z: float) -> str:
    if z > K + EPS:
        return "bullish"
    if z < -K - EPS:
        return "bearish"
    return "range"


def main() -> None:
    raw, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    px = longest_contiguous(load_taiex(raw))
    c = px["close"].to_numpy(dtype=float)
    dates = px["date"].dt.date.to_numpy()
    n = len(c)
    lr = np.full(n, np.nan)
    lr[1:] = np.log(c[1:] / c[:-1])
    sigma = np.full(n, np.nan)
    for t in range(SIGMA_WINDOW, n):
        s = float(np.std(lr[t - SIGMA_WINDOW + 1 : t + 1], ddof=1))
        sigma[t] = s if s >= SIGMA_FLOOR else np.nan

    report: dict[str, object] = {"source": "TWSE MI_5MINS_HIST (official TAIEX price index)", "n_bars": n,
                                 "first": str(dates[0]), "last": str(dates[-1])}
    for h in (3, 5):
        realised = [None] * n  # label of the window (t, t+h], known at t+h
        for t in range(n - h):
            if not math.isnan(sigma[t]):
                realised[t] = label(math.log(c[t + h] / c[t]) / (sigma[t] * math.sqrt(h)))
        first_t = SIGMA_WINDOW + h + B2_N + h  # enough history for every baseline
        rows = []
        for t in range(first_t, n - h):
            y = realised[t]
            if y is None or math.isnan(sigma[t - h]):
                continue
            b1 = label(math.log(c[t] / c[t - h]) / (sigma[t - h] * math.sqrt(h)))
            past = math.log(c[t] / c[t - h])
            b8 = "bullish" if past > 0 else ("bearish" if past < 0 else "range")
            votes = [realised[tp] for tp in range(t - h, t - h - B2_N, -1) if realised[tp] is not None]
            if len(votes) >= B2_MIN:
                cnt = Counter(votes)
                top = max(cnt.values())
                b2 = next(lab for lab in TIE_ORDER if cnt.get(lab, 0) == top)
            else:
                b2 = None
            rows.append({"t": t, "date": dates[t], "y": y, "B1": b1, "B2": b2, "B6": "range", "B8": b8,
                         "up": c[t + h] > c[t]})
        df = pd.DataFrame(rows)
        # phase-0 non-overlapping grid (section 4.1)
        grid = df.iloc[::h].copy()
        out: dict[str, object] = {}
        for name, sample in (("nonoverlap_phase0", grid), ("all_days_overlapping", df)):
            res: dict[str, object] = {"n": int(len(sample)), "first_T": str(sample["date"].iloc[0]),
                                      "last_T": str(sample["date"].iloc[-1])}
            shares = sample["y"].value_counts(normalize=True).to_dict()
            res["class_shares"] = {k: round(v, 4) for k, v in shares.items()}
            b7_class = sample["y"].value_counts().idxmax()
            res["B7_class"] = b7_class
            for b in ("B1", "B2", "B6", "B8"):
                s = sample[sample[b].notna()]
                k = int((s[b] == s["y"]).sum())
                res[b] = {"hits": k, "n": int(len(s)), "rate": round(k / len(s), 4),
                          "wilson95": [round(x, 4) for x in wilson(k, len(s))]}
            k7 = int((sample["y"] == b7_class).sum())
            res["B7"] = {"hits": k7, "n": int(len(sample)), "rate": round(k7 / len(sample), 4)}
            res["B7r_expected"] = round(sum(v * v for v in shares.values()), 4)
            res["B0"] = 1 / 3
            k_up = int(sample["up"].sum())
            res["two_class_up_share"] = {"k": k_up, "n": int(len(sample)), "rate": round(k_up / len(sample), 4),
                                         "wilson95": [round(x, 4) for x in wilson(k_up, len(sample))]}
            out[name] = res
        # season and period splits on the main (non-overlapping) sample
        g = grid.copy()
        g["month"] = [d.month for d in g["date"]]
        g["year"] = [d.year for d in g["date"]]
        splits = {
            "ex_div_season_6_9": g[g["month"].between(6, 9)],
            "other_months": g[~g["month"].between(6, 9)],
            "first_half": g.iloc[: len(g) // 2],
            "second_half": g.iloc[len(g) // 2 :],
        }
        split_out = {}
        for sname, s in splits.items():
            row = {"n": int(len(s))}
            if len(s) == 0:
                split_out[sname] = row
                continue
            for b in ("B1", "B6", "B8"):
                k = int((s[b] == s["y"]).sum())
                row[b] = [k, round(k / len(s), 4), [round(x, 4) for x in wilson(k, len(s))]]
            row["class_shares"] = {k: round(v, 4) for k, v in s["y"].value_counts(normalize=True).to_dict().items()}
            split_out[sname] = row
        out["splits_nonoverlap"] = split_out
        report[f"h{h}"] = out
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(report, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
