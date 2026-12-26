"""Post-hoc description, written AFTER the out-of-sample results were seen.

Nothing here feeds the selection or the verdict. Reads only out/*.csv.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "out"
d = pd.read_csv(OUT / "daily_h5_80.csv", dtype={"symbol": str})
doc: dict = {"note": "post hoc; method B was NOT the pre-declared pick"}
for s, x in d[d["seg"] == "OOS"].groupby("symbol"):
    for m in "CAB":
        c = x[f"hit_{m}"].astype(float).rolling(252).mean().dropna()
        w = x[f"hi_{m}"] - x[f"lo_{m}"]
        doc[f"{s}_{m}"] = {
            "trailing252_min": c.min(), "trailing252_max": c.max(), "trailing252_last": c.iloc[-1],
            "trailing252_share_outside_70_90": ((c < 0.70) | (c > 0.90)).mean(),
            "width_pp_median": w.median(), "width_pp_p05": w.quantile(0.05),
            "width_pp_p95": w.quantile(0.95),
            "share_interval_all_one_side": ((x[f"lo_{m}"] > 0) | (x[f"hi_{m}"] < 0)).mean(),
        }
# joint misses across symbols on the same origin (dependence, not independent evidence)
p = d[d["seg"] == "OOS"].pivot(index="date", columns="symbol", values="hit_B").dropna()
doc["B_miss_correlation"] = (1 - p.astype(float)).corr().round(3).to_dict()
(OUT / "posthoc.json").write_text(
    json.dumps(doc, ensure_ascii=False, indent=1, default=float), "utf-8")

r = pd.read_csv(OUT / "reliability_h5.csv", dtype={"symbol": str})
r = r[r["segment"] == "OOS"]
col = {"C": "#888888", "A": "#c77700", "B": "#1f5fa8"}
name = {"C": "C baseline", "A": "A rolling", "B": "B EWMA (not the declared pick)"}
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="370" '
       'font-family="sans-serif" font-size="12"><rect width="960" height="370" fill="#fff"/>']
for i, s in enumerate(("TAIEX", "0050", "2330")):
    x0, y0, z = 45 + 310 * i, 300, 250
    svg.append(f'<rect x="{x0}" y="{y0 - z}" width="{z}" height="{z}" fill="none" stroke="#999"/>'
               f'<line x1="{x0}" y1="{y0}" x2="{x0 + z}" y2="{y0 - z}" stroke="#ccc"/>'
               f'<text x="{x0}" y="{y0 - z - 8}">{s}: actual vs nominal coverage, 5d, OOS</text>')
    for v in (0, 0.5, 1):
        svg.append(f'<text x="{x0 + z * v - 6}" y="{y0 + 16}">{v:g}</text>'
                   f'<text x="{x0 - 24}" y="{y0 - z * v + 4}">{v:g}</text>')
    for m in "CAB":
        q = r[(r["symbol"] == s) & (r["method"] == m)].sort_values("nominal")
        pts = " ".join(f"{x0 + z * a:.1f},{y0 - z * b:.1f}"
                       for a, b in zip(q["nominal"], q["coverage"], strict=True))
        svg.append(f'<polyline points="{pts}" fill="none" stroke="{col[m]}" stroke-width="2"/>')
for j, m in enumerate("CAB"):
    svg.append(f'<text x="{45 + 200 * j}" y="350" fill="{col[m]}">{name[m]}</text>')
(OUT / "reliability_h5_oos.svg").write_text("\n".join([*svg, "</svg>"]), "utf-8")
print(json.dumps(doc, indent=0, default=lambda v: round(float(v), 3)).replace("\n", " "))
