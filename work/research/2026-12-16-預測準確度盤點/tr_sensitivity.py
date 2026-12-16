"""Dividend sensitivity on the span where the TWSE total-return index (MFI94U)
was downloaded: Buy & Hold on the return index vs the price index, and the
follow-the-card strategy (cards from advice_card_eval.py) on both legs.

Usage: python -I tr_sensitivity.py <raw_dir> <cards_csv> <out_json>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from advice_card_eval import follow_card  # noqa: E402
from stats_lib import metrics  # noqa: E402
from twse_load import load_taiex, load_taiex_tr, longest_contiguous  # noqa: E402


def main() -> None:
    raw, cards_csv, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    px = longest_contiguous(load_taiex(raw)).set_index("date")["close"]
    tr = longest_contiguous(load_taiex_tr(raw)).set_index("date")["tr"]
    common = tr.index.intersection(px.index)
    tr, pxc = tr.loc[common], px.loc[common]
    cards = pd.read_csv(cards_csv, parse_dates=["date"]).set_index("date")
    cards = cards.loc[cards.index.intersection(common)]
    out = {
        "span": [str(common[0].date()), str(common[-1].date())],
        "days": int(len(common)),
        "dates_missing_in_price": int(len(load_taiex_tr(raw).set_index("date").index.difference(px.index))),
        "bh_price": metrics(pxc.pct_change().iloc[1:]),
        "bh_total_return": metrics(tr.pct_change().iloc[1:]),
    }
    out["implied_dividend_drag_cagr"] = out["bh_total_return"]["cagr"] - out["bh_price"]["cagr"]
    for leg, series in (("price", pxc), ("total_return", tr)):
        for lag in (1, 2):
            s, exp = follow_card(cards, series, lag, 0.001)
            m = metrics(s)
            m["time_in_market"] = float(exp.mean())
            out[f"follow_card_{leg}_lag{lag}"] = m
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
