"""Supplement to advice_card_eval.py (qa non-blocking items): block-bootstrap
interval of the *up-rate* difference "add" minus defensive cards, and which
days the stop-loss rule fired although the card's final action was not
stop_loss. Reads the saved per-day cards; prices from the same TWSE cache.

Usage: python -I advice_uprate_diff.py <raw_dir> <cards_csv> <out_json>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from advice_card_eval import DEFENSIVE, boot_diff  # noqa: E402
from twse_load import load_taiex, longest_contiguous  # noqa: E402


def main() -> None:
    raw, cards_csv, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    px = longest_contiguous(load_taiex(raw)).set_index("date")["close"]
    cards = pd.read_csv(cards_csv, parse_dates=["date"]).set_index("date")
    out: dict[str, object] = {"n_daily_cards": int(len(cards))}
    for h in (5, 20, 60):
        fwd = (px.shift(-h) / px - 1).reindex(cards.index)
        ok = fwd.notna()
        up = (fwd[ok] > 0).astype(float).to_numpy()
        acts = cards.loc[ok, "action"].to_numpy()
        a, d = acts == "add", np.isin(acts, list(DEFENSIVE))
        pt, lo, hi = boot_diff(up, a, d, block=max(2 * h, 20))
        out[f"h{h}"] = {"up_rate_add": float(up[a].mean()), "up_rate_defensive": float(up[d].mean()),
                        "diff": pt, "block_bootstrap_95": [lo, hi]}
    rules = cards["rules"].fillna("")
    stop = cards[rules.str.contains("deep_drawdown_stop")]
    out["deep_drawdown_stop_hit_days"] = int(len(stop))
    out["deep_drawdown_stop_dates"] = [str(x.date()) for x in stop.index]
    out["deep_drawdown_stop_final_actions"] = stop["action"].value_counts().to_dict()
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
