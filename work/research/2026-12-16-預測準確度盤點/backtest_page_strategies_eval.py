"""Run the four built-in strategies of the /backtest page on official TWSE bars
with the product's own engine (run_backtest + walk_forward_splits(252, 63) +
walk_forward_report), i.e. what the page would print if the user ran it with
dividends synced. Prices are back-adjusted for dividends/splits from TWSE
reference prices (twse_load.py); strategy parameters are the product's fixed
module constants -- nothing is tuned here.

Usage: python -I backtest_page_strategies_eval.py <raw_dir> <backend_dir> <out_json> SYM [SYM ...]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from advice_card_eval import _guard_secrets_and_databases  # noqa: E402
from twse_load import load_stock, load_taiex, longest_contiguous  # noqa: E402

STRATEGIES = ("ma_cross", "rsi_reversal", "breakout", "five_conditions")
KEEP = ("start_date", "end_date", "observations", "total_return", "cagr", "annualized_volatility", "sharpe",
        "sortino", "max_drawdown", "max_drawdown_peak_date", "max_drawdown_trough_date", "win_rate",
        "profit_factor", "num_trades", "turnover", "round_trip_win_rate", "round_trip_payoff_ratio")


def main() -> None:
    raw, backend, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    _guard_secrets_and_databases()
    sys.path.insert(0, str(backend))
    from app.backtest.engine import run_backtest
    from app.backtest.report import walk_forward_report
    from app.backtest.splits import WalkForwardFold, walk_forward_splits
    from app.backtest.strategies import build_strategy
    from app.data.interface import PriceBar
    from app.signals.frame import bars_to_frame

    as_of = datetime(2026, 12, 16, tzinfo=timezone.utc)
    report: dict[str, object] = {}
    for sym in sys.argv[4:]:
        if sym == "TAIEX":
            # Price index as a proxy instrument (no dividends, no volume).
            df = longest_contiguous(load_taiex(raw))
            df["volume"] = 0
            df["adj_close"] = df["close"]
        else:
            df = longest_contiguous(load_stock(raw, sym))
        df = df[df["close"] > 0].reset_index(drop=True)
        scale = df["adj_close"] / df["close"]
        bars = [
            PriceBar(symbol=sym, market="TW", date=r.date.date(), open=Decimal(str(round(r.open * s, 6))),
                     high=Decimal(str(round(r.high * s, 6))), low=Decimal(str(round(r.low * s, 6))),
                     close=Decimal(str(round(r.close * s, 6))), volume=int(r.volume) if r.volume == r.volume else 0,
                     currency="TWD", as_of=as_of, source="twse_official_research_adjusted")
            for r, s in zip(df.itertuples(), scale)
        ]
        frame = bars_to_frame(bars)
        folds = walk_forward_splits(len(frame), train_size=252, test_size=63)
        # qa BLOCKING 1: walk_forward_splits drops the last partial test window,
        # so the product's report stops before the final < 63 sessions. Without
        # touching product code, the same rolling rule is extended by one more
        # fold whose test window is the remaining tail ([last stop, n)); the
        # report functions are the product's own, unchanged.
        last = folds[-1]
        tail_folds = folds + [WalkForwardFold(fold=last.fold + 1, train_start=last.train_start + 63,
                                              train_stop=last.test_stop, test_start=last.test_stop,
                                              test_stop=len(frame))] if last.test_stop < len(frame) else folds
        itype = "etf" if (sym.startswith("00") or sym == "TAIEX") else "stock"
        rec = {}
        for name in STRATEGIES:
            result = run_backtest(frame, build_strategy(name), instrument_type=itype)
            rec[name] = {}
            for label, fl in (("product_default_folds", folds), ("with_tail_to_last_bar", tail_folds)):
                wf = walk_forward_report(result, fl)
                rec[name][label] = {
                    seg: {
                        "strategy": {k: getattr(getattr(wf, seg).strategy, k) for k in KEEP},
                        "buy_and_hold": {k: getattr(getattr(wf, seg).buy_and_hold, k) for k in KEEP},
                    }
                    for seg in ("in_sample", "out_of_sample")
                }
                o = rec[name][label]["out_of_sample"]
                print(sym, name, label, o["strategy"]["end_date"], "OOS total", round(o["strategy"]["total_return"], 4),
                      "B&H", round(o["buy_and_hold"]["total_return"], 4), flush=True)
        report[sym] = {"bars": len(frame), "folds": len(folds), "tail_bars": len(frame) - folds[-1].test_stop,
                       "execution": "product engine rebalances at day t's close (optimistic bound); "
                                    "Buy & Hold is gross of cost",
                       "strategies": rec}
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
