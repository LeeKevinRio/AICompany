"""Phase 0 of the dividend-adjustment trial (research prototype).

Pre-registered design: work/research/2026-12-16-回測量測工具規格-quant.md,
part 2 plus revision 1 (qa BLOCKING 1-3) and revision 2 (risk wording).
Results are PROVISIONAL and DESCRIPTIVE ONLY (approximate dividend factors,
one symbol, not reviewed).

Variants (same product code, same rules 1.1.0, same costs, same answers):
  A  -- raw prices, split-adjusted as of the decision day (product today,
        with the 2025-06-18 split removed so it does not swamp the effect).
  B  -- as A plus dividend back-adjustment anchored at the decision day t:
        TR(b) = P(b) * PROD{f_d : b < d <= t}, newest bar = raw close
        (ADR-epsilon definition, Decimal arithmetic identical to the
        product's ``app.dividends.adjust.back_adjust_bars``).
  A_nosplit -- descriptive appendix only (raw prices, no split adjustment).

Dividend factors: market-model approximation (spec 2.3 priority 2) pinned in
spec 2.3. This script does NOT use ``twse_load.load_stock`` (its adj_close is
wrong on ex-dividend days because STOCK_DAY prints ``X0.00`` there); stock
rows are parsed here keeping the X flag and the ``**`` split note, and the
factors are computed after the longest contiguous span is selected.

Usage (backend venv; -I isolates, -B keeps __pycache__ out of the product):
  python -I -B phase0_dividend_trial.py main <raw_dir> <backend_dir> <out_dir>
  python -I -B phase0_dividend_trial.py v5 <raw_dir> <backend_dir> <out_csv>
  python -I -B phase0_dividend_trial.py render <out_dir> none|reviewed <已|未> <n>
      (re-render summary.md from an existing result.json; no recomputation)
"""
from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
INVENTORY = REPO / "work/research/2026-12-16-預測準確度盤點"
sys.path.insert(0, str(INVENTORY))
from stats_lib import circular_block_bootstrap_mean_diff, metrics, round_trips, wilson  # noqa: E402
from twse_load import _roc_date, load_taiex, longest_contiguous  # noqa: E402  (index loader only)

SYMBOL = "0050"
LOOKBACK_DAYS = 540
HORIZONS = (5, 20, 60)
FEE = 0.001425  # product CostModel default, verified_on: null
TAX_ETF = 0.001  # product CostModel default, verified_on: null
SLIPPAGES_BPS = (0.0, 10.0)
SEED = 20261216
REPS = 4000
BLOCKS = (20, 60, 120)
DELTA_PP = 1.0
MIN_EPISODES = 10
EPISODE_MERGE_GAP = 20
POST_EX_WINDOW = 60  # trading days, offsets 0..59 from the ex-date
FREEZE_DATE = pd.Timestamp("2026-10-04")  # ef683c90, rules 1.1.0
POST_FREEZE_N_MIN = 252
V5_REF = "ad6eae4864b944c564026924b31c3a2be3275bff"
V5_EXPECTED_CARDS = 1935
TODAY = pd.Timestamp("2026-12-16")
DEFENSIVE = {"reduce", "stop_loss", "take_profit"}
ACTIONS = ("add", "hold", "reduce", "take_profit", "stop_loss", "insufficient_data")
PRICE_QUANTUM = Decimal("0.000001")
PREREG = "work/research/2026-12-16-回測量測工具規格-quant.md#2.6 (+ 修訂 1、修訂 2)"

# Spec 2.3 pinned approximate factor table (5 decimals) and split factor (6 decimals).
PINNED_DIV = {
    "2021-07-21": (1.00035, False), "2022-01-21": (0.97379, True), "2022-07-18": (0.97739, True),
    "2023-01-30": (0.98502, True), "2023-07-18": (0.98979, True), "2024-01-17": (0.97854, True),
    "2024-07-16": (0.99585, True), "2025-01-17": (0.98590, True), "2025-07-21": (0.99111, True),
    "2026-01-22": (0.98357, True), "2026-07-21": (0.99161, True),
}
PINNED_SPLIT = {"2025-06-18": 0.249987}


# --------------------------------------------------------------------------- guards
def install_guard() -> None:
    """Refuse to open .env*, *.db, and the 3/5-day direction rule files (RC-130)."""
    import builtins
    import io
    import os

    original_open = builtins.open
    original_io_open = io.open

    def check(file) -> None:  # type: ignore[no-untyped-def]
        name = os.path.basename(str(file))
        if name.startswith(".env") or name.endswith(".db") or name in {"h3.yaml", "h5.yaml"}:
            raise RuntimeError(f"blocked open of {file!r}")

    def guarded(file, *args, **kwargs):  # type: ignore[no-untyped-def]
        check(file)
        return original_open(file, *args, **kwargs)

    def guarded_io(file, *args, **kwargs):  # type: ignore[no-untyped-def]
        check(file)
        return original_io_open(file, *args, **kwargs)

    builtins.open = guarded
    io.open = guarded_io


# --------------------------------------------------------------------------- raw data
_CHANGE = re.compile(r"^\s*(X)?\s*([+-])?\s*([0-9,.]+)\s*$")


def _clean(text: str) -> str:
    return text.replace("<p style= color:red>", "").replace("<p style= color:green>", "").replace("</p>", "").strip()


def parse_stock_raw(raw_dir: Path, symbol: str) -> tuple[pd.DataFrame, int]:
    """Rows of STOCK_DAY with X flag and split note kept. Returns (df, duplicate_count)."""
    rows = []
    for path in sorted((raw_dir / "stock" / symbol).glob("*.json")):
        doc = json.loads(path.read_bytes())
        if doc.get("stat") != "OK":
            continue
        for r in doc["data"]:
            ch = _clean(r[7])
            m = _CHANGE.match(ch)
            x_flag, change_s = False, None
            if m:
                x_flag = m.group(1) == "X"
                change_s = ("-" if m.group(2) == "-" else "") + m.group(3).replace(",", "")
            px = [r[i].replace(",", "").strip() for i in (3, 4, 5, 6)]
            ok = all(re.fullmatch(r"[0-9.]+", p) for p in px)
            rows.append({
                "date": pd.Timestamp(_roc_date(r[0])),
                "open_s": px[0], "high_s": px[1], "low_s": px[2], "close_s": px[3],
                "open": float(px[0]) if ok else float("nan"), "high": float(px[1]) if ok else float("nan"),
                "low": float(px[2]) if ok else float("nan"), "close": float(px[3]) if ok else float("nan"),
                "volume": int(r[1].replace(",", "")),
                "change_s": change_s, "x_flag": x_flag,
                "split_flag": (r[9].strip() if len(r) > 9 else "") == "**",
                "source_file": path.name,
            })
    df = pd.DataFrame(rows)
    dups = int(df["date"].duplicated().sum())
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)
    return df, dups


def quality(df: pd.DataFrame, cols: tuple[str, ...], dups: int) -> dict:
    gaps = df["date"].diff().dt.days
    vals = df[list(cols)]
    lr = np.log(df["close"]).diff()
    big = df.loc[lr.abs() > 0.10, "date"]
    out = {
        "rows": int(len(df)), "first": str(df["date"].iloc[0].date()), "last": str(df["date"].iloc[-1].date()),
        "duplicates": dups, "nonpositive_or_nan": int((~(vals > 0)).sum().sum()),
        "future_dates": int((df["date"] > TODAY).sum()),
        "max_calendar_gap_days": int(gaps.max()) if len(df) > 1 else None,
        "abs_daily_logret_gt_10pct": [[str(d.date()), float(lr.loc[i])] for i, d in big.items()],
    }
    if {"open", "high", "low"} <= set(df.columns):
        bad = df[(df["high"] < df[["open", "close"]].max(axis=1)) | (df["low"] > df[["open", "close"]].min(axis=1))]
        out["ohlc_inconsistent"] = [str(d.date()) for d in bad["date"]]
    return out


# --------------------------------------------------------------------------- factors
def compute_factors(st: pd.DataFrame, tx_close: pd.Series, leaky_next_day: bool = False) -> list[dict]:
    """Corporate-action events on the (already contiguous) stock span.

    Dividend (X flag): ref_est = close_X / (1 + r_TAIEX,X), f = ref_est / close_{X-1}.
    Usable iff 0.5 < f <= 1 (spec 2.3). ``leaky_next_day`` is the deliberately
    look-ahead B' of V8: it prices the event off day X+1 instead of X.
    Split (note **): f = (close - change) / prev_close, usable iff 0 < f < 1.
    """
    events = []
    dates = st["date"].tolist()
    for i, row in enumerate(st.itertuples()):
        if not (row.x_flag or row.split_flag):
            continue
        ev = {"date": row.date, "kind": "split" if row.split_flag else "div", "usable": False, "reason": None,
              "input_dates": [], "f": None, "f_dec": None}
        if i == 0:
            ev["reason"] = "first_row_of_span"
            events.append(ev)
            continue
        prev = st.iloc[i - 1]
        ev["prev_date"], ev["prev_close"], ev["close"] = prev["date"], float(prev["close"]), float(row.close)
        if row.split_flag:
            ref_dec = Decimal(row.close_s) - Decimal(row.change_s)
            f_dec = ref_dec / Decimal(prev["close_s"])
            ev.update(f=float(f_dec), f_dec=f_dec, input_dates=[prev["date"], row.date], change=row.change_s)
            ev["usable"] = 0 < ev["f"] < 1
            ev["reason"] = None if ev["usable"] else "split_factor_out_of_range"
        else:
            j = i + 1 if leaky_next_day else i
            if j >= len(st):
                ev["reason"] = "no_next_day"
                events.append(ev)
                continue
            d_use, d_prev = dates[j], dates[j - 1]
            if d_use not in tx_close.index or d_prev not in tx_close.index:
                ev["reason"] = "taiex_missing"
                events.append(ev)
                continue
            r_tx = float(tx_close.loc[d_use] / tx_close.loc[d_prev] - 1.0)
            close_use = float(st.iloc[j]["close"])
            # leaky_next_day (V8 only): priced off X+1 -- deliberately uses the future
            ref_est = close_use / (1.0 + r_tx)
            f = ref_est / float(prev["close"])
            f_dec = Decimal(repr(ref_est)) / Decimal(prev["close_s"])
            ev.update(f=f, f_dec=f_dec, taiex_ret=r_tx, ref_est=ref_est,
                      implied_dividend=float(prev["close"]) - ref_est,
                      input_dates=[d_prev, d_use], raw_ret=float(row.close) / float(prev["close"]) - 1.0)
            ev["usable"] = 0.5 < f <= 1.0
            ev["reason"] = None if ev["usable"] else ("f_gt_1" if f > 1 else "f_le_0.5")
        events.append(ev)
    return events


# --------------------------------------------------------------------------- replay
class Replayer:
    """Day-by-day replay of the product's advice card for A / B / A_nosplit."""

    def __init__(self) -> None:
        from app.advice.context import build_context
        from app.advice.engine import build_advice
        from app.advice.limits import PortfolioContext
        from app.data.interface import PriceBar
        from app.signals.service import compute_signals

        self.build_context, self.build_advice = build_context, build_advice
        self.PortfolioContext, self.PriceBar, self.compute_signals = PortfolioContext, PriceBar, compute_signals
        self.as_of = datetime(2026, 12, 16, tzinfo=timezone.utc)

    def _bar(self, row, cum: Decimal, vol_mult: float):  # type: ignore[no-untyped-def]
        vals = [Decimal(row[k]) for k in ("open_s", "high_s", "low_s", "close_s")]
        if cum != 1:
            vals = [(v * cum).quantize(PRICE_QUANTUM) for v in vals]
        vol = int(row["volume"]) if vol_mult == 1.0 else int(round(row["volume"] * vol_mult))
        return self.PriceBar(symbol=SYMBOL, market="TW", date=row["date"].date(), open=vals[0], high=vals[1],
                             low=vals[2], close=vals[3], volume=vol, currency="TWD", as_of=self.as_of,
                             source="twse_official_research")

    def run(self, st_raw: pd.DataFrame, tx: pd.DataFrame, *, only: set | None = None, until=None,
            variants=("A", "B"), leaky: bool = False, check_v1: bool = True) -> dict:
        st = st_raw if until is None else st_raw[st_raw["date"] <= until]
        st = longest_contiguous(st.reset_index(drop=True))
        txc = (tx if until is None else tx[tx["date"] <= until]).set_index("date")["close"]
        events = compute_factors(st, txc, leaky_next_day=leaky)
        use = {
            "A": [e for e in events if e["usable"] and e["kind"] == "split"],
            "B": [e for e in events if e["usable"]],
            "A_nosplit": [],
        }
        recs = st.to_dict("records")
        dates = st["date"]
        first_full = dates.iloc[0] + timedelta(days=LOOKBACK_DAYS)
        cache: dict = {v: {} for v in variants}
        ev_dates = {v: [e["date"] for e in use[v]] for v in variants}
        out: dict = {v: [] for v in variants}
        v1_checked = 0
        lo = 0
        for t in range(len(st)):
            d = dates.iloc[t]
            if d < first_full:
                continue
            while dates.iloc[lo] < d - timedelta(days=LOOKBACK_DAYS):
                lo += 1
            if only is not None and d not in only:
                continue
            close_raw = float(recs[t]["close"])
            atr_a = None
            for v in variants:
                evs = use[v]
                n_le = sum(1 for x in ev_dates[v] if x <= d)
                window = []
                for b in range(lo, t + 1):
                    key = (b, n_le)
                    bar = cache[v].get(key)
                    if bar is None:
                        k_b = sum(1 for x in ev_dates[v] if x <= recs[b]["date"])
                        cum, vol_mult = Decimal(1), 1.0
                        for e in reversed(evs[k_b:n_le]):  # same order as back_adjust_bars
                            cum *= e["f_dec"]
                            if e["kind"] == "split":
                                vol_mult /= e["f"]
                        bar = self._bar(recs[b], cum, vol_mult)
                        cache[v][key] = bar
                    window.append(bar)
                if check_v1:
                    used = evs[:n_le]
                    if not (window[-1].date == d.date() and all(b.date <= d.date() for b in window)):
                        raise AssertionError(f"V1 bar after t at {d}")
                    if any(e["date"] > d for e in used) or any(x > d for e in used for x in e["input_dates"]):
                        raise AssertionError(f"V1 event/factor input after t at {d}")
                    v1_checked += 1
                signals = self.compute_signals(SYMBOL, window)
                if v == "B":
                    pf = self.PortfolioContext(symbol=SYMBOL, close=close_raw, position_market_value_twd=0.0,
                                               quantity=0.0, atr=atr_a)
                else:
                    pf = self.PortfolioContext(symbol=SYMBOL, close=close_raw, position_market_value_twd=0.0,
                                               quantity=0.0)
                card = self.build_advice(symbol=SYMBOL, signals=signals, portfolio=pf, budget_from_default=False)
                ctx = self.build_context(signals, pf)
                eff_atr = pf.atr if pf.atr is not None else ctx["atr14.last"]
                if v == "A":
                    atr_a = ctx["atr14.last"]
                out[v].append({"date": d, "action": card["action"], "aggregated": card["aggregated_action"],
                               "confidence": card["confidence"],
                               "rules": ",".join(sorted(m["id"] for m in card["matched_rules"])),
                               "ctx": ctx, "cap_close": close_raw, "cap_atr": eff_atr})
        frames = {}
        for v in variants:
            df = pd.DataFrame(out[v])
            frames[v] = df.set_index("date") if len(df) else df
        return {"cards": frames, "events": events, "st": st, "v1_checked": v1_checked}


# --------------------------------------------------------------------------- series & strategy
def return_series(st: pd.DataFrame, events: list[dict], kinds: set[str]) -> pd.Series:
    """Daily gross return close_t / (close_{t-1} * f_t) with f_t from usable events of ``kinds``."""
    f = pd.Series(1.0, index=st["date"])
    for e in events:
        if e["usable"] and e["kind"] in kinds:
            f.loc[e["date"]] = e["f"]
    close = st.set_index("date")["close"]
    return close / (close.shift(1) * f) - 1.0


def index_from_returns(r: pd.Series) -> pd.Series:
    return (1.0 + r.fillna(0.0)).cumprod()


def follow_card(actions: pd.Series, ret: pd.Series, lag: int, slip_bps: float) -> tuple[pd.Series, pd.Series]:
    """add -> in, defensive -> out, hold / insufficient_data -> keep; start flat.
    Identical to advice_card_eval.follow_card plus slippage."""
    state, pos = 0.0, []
    for a in actions:
        if a == "add":
            state = 1.0
        elif a in DEFENSIVE:
            state = 0.0
        pos.append(state)
    sig = pd.Series(pos, index=actions.index)
    r = ret.reindex(actions.index)
    exp = sig.shift(lag).fillna(0.0) if lag > 0 else sig
    ch = exp.diff().fillna(exp.iloc[0])
    slip = slip_bps / 1e4
    cost = (ch > 0) * (FEE + slip) + (ch < 0) * (FEE + TAX_ETF + slip)
    return (exp * r - cost).iloc[1:], exp.iloc[1:]


def strat_block(s: pd.Series, exp: pd.Series, gross: pd.Series) -> dict:
    m = metrics(s)
    m.update(round_trips(exp, gross.reindex(exp.index)))
    m["time_in_market"] = float(exp.mean())
    m["switches"] = int(exp.diff().abs().fillna(0).sum())
    m["turnover_per_year"] = m["switches"] / (len(s) / 252.0)
    return m


def episodes(expa: pd.Series, expb: pd.Series) -> list[list[str]]:
    diff = (expa != expb).to_numpy()
    idx = expa.index
    runs, i = [], 0
    while i < len(diff):
        if diff[i]:
            j = i
            while j + 1 < len(diff) and diff[j + 1]:
                j += 1
            runs.append([i, j])
            i = j + 1
        else:
            i += 1
    merged: list[list[int]] = []
    for r in runs:
        if merged and r[0] - merged[-1][1] - 1 < EPISODE_MERGE_GAP:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))
    return [[str(idx[a].date()), str(idx[b].date())] for a, b in merged]


def boot_indices(n: int, block: int, reps: int, seed: int):
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(n / block))
    base = np.arange(block)
    for _ in range(reps):
        yield ((rng.integers(0, n, size=nb)[:, None] + base[None, :]) % n).ravel()[:n]


def _sharpe(x: np.ndarray) -> float:
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(252)) if sd > 0 else float("nan")


def _mdd(x: np.ndarray) -> float:
    eq = np.cumprod(1 + x)
    return float((eq / np.maximum.accumulate(eq) - 1).min())


def paired_stat_boot(a: np.ndarray, b: np.ndarray, fn, block: int) -> list[float]:
    vals = np.array([fn(b[i]) - fn(a[i]) for i in boot_indices(len(a), block, REPS, SEED)])
    return [float(fn(b) - fn(a)), float(np.nanquantile(vals, 0.025)), float(np.nanquantile(vals, 0.975))]


def group_diff(f: np.ndarray, g1: np.ndarray, g2: np.ndarray) -> float:
    return float(f[g1].mean() - f[g2].mean()) if g1.any() and g2.any() else float("nan")


def group_diff_boot(f, g1, g2, block) -> list[float]:
    vals = np.array([group_diff(f[i], g1[i], g2[i]) for i in boot_indices(len(f), block, REPS, SEED)])
    return [group_diff(f, g1, g2), float(np.nanquantile(vals, 0.025)), float(np.nanquantile(vals, 0.975))]


def paired_group_diff_boot(f, a1, a2, b1, b2, block) -> list[float]:
    def stat(i):  # type: ignore[no-untyped-def]
        return group_diff(f[i], b1[i], b2[i]) - group_diff(f[i], a1[i], a2[i])
    allidx = np.arange(len(f))
    vals = np.array([stat(i) for i in boot_indices(len(f), block, REPS, SEED)])
    return [stat(allidx), float(np.nanquantile(vals, 0.025)), float(np.nanquantile(vals, 0.975))]


def nonoverlap(mask_idx: np.ndarray, h: int) -> list[int]:
    kept, last = [], -10**9
    for i in mask_idx:
        if i - last >= h:
            kept.append(int(i))
            last = i
    return kept


def conditional(cards: pd.DataFrame, idx_series: pd.Series) -> dict:
    out = {}
    for h in HORIZONS:
        fwd = (idx_series.shift(-h) / idx_series - 1).reindex(cards.index)
        ok = fwd.notna()
        f = fwd[ok].to_numpy()
        acts = cards.loc[ok, "action"].to_numpy()
        per = {}
        for a in ACTIONS:
            m = acts == a
            if not m.any():
                continue
            kept = nonoverlap(np.where(m)[0], h)
            k = int((f[kept] > 0).sum())
            per[a] = {"n_days": int(m.sum()), "mean": float(f[m].mean()), "median": float(np.median(f[m])),
                      "up_rate": float((f[m] > 0).mean()), "nonoverlap_n": len(kept),
                      "nonoverlap_up_rate": k / len(kept), "nonoverlap_wilson95": list(wilson(k, len(kept)))}
        add_m, def_m = acts == "add", np.isin(acts, list(DEFENSIVE))
        up = (f > 0).astype(float)
        blocks = sorted({max(2 * h, 20), 60, 120})
        out[f"h{h}"] = {
            "note": "daily cards overlap heavily; n_days is not an independent sample size",
            "unconditional_mean": float(f.mean()), "unconditional_up_rate": float(up.mean()), "n": int(len(f)),
            "by_action": per,
            "add_minus_defensive_mean": {f"block{b}": group_diff_boot(f, add_m, def_m, b) for b in blocks},
            "add_minus_defensive_up_rate": {f"block{b}": group_diff_boot(up, add_m, def_m, b) for b in blocks},
        }
    return out


# --------------------------------------------------------------------------- verdict
def classify_lag(lo: float, hi: float) -> str:
    if lo > 0 and hi < DELTA_PP:
        return "improve_small"
    if lo > 0:
        return "improve"
    if hi < 0:
        return "worse"
    if -DELTA_PP <= lo and hi <= DELTA_PP:
        return "equivalent"
    return "undetermined"


def combine(c1: str, c2: str) -> str:
    imp = {"improve", "improve_small"}
    if c1 in imp and c2 in imp:
        return "improve_small" if c1 == c2 == "improve_small" else "improve"
    if c1 == c2 and c1 in {"worse", "equivalent"}:
        return c1
    return "undetermined"


# --------------------------------------------------------------------------- formatting (risk 1.7 (C))
def fmt_interval(lo: float, hi: float) -> tuple[str, str]:
    def out2(x, up, nd):  # type: ignore[no-untyped-def]
        q = 10 ** nd
        v = math.ceil(x * q) / q if up else math.floor(x * q) / q
        return v
    for nd in (2, 3):
        l2, h2 = out2(lo, False, nd), out2(hi, True, nd)
        same = (classify_lag(l2, h2) == classify_lag(lo, hi)) and ((l2 <= 0 <= h2) == (lo <= 0 <= hi))
        if same or nd == 3:
            return f"{l2:+.{nd}f}", f"{h2:+.{nd}f}"
    raise AssertionError


def pct(x: float, nd: int = 1) -> str:
    return f"{x * 100:+.{nd}f}%"


# --------------------------------------------------------------------------- main
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True).stdout.strip()


def ctx_equal(c1: dict, c2: dict) -> bool:
    for k in c1:
        a, b = c1[k], c2.get(k)
        if a is None or b is None:
            if a is not b:
                return False
        elif not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15):
            return False
    return True


def card_equal(r1, r2, with_ctx: bool = True) -> bool:  # type: ignore[no-untyped-def]
    same = r1["action"] == r2["action"] and r1["rules"] == r2["rules"] and r1["confidence"] == r2["confidence"]
    return same and (ctx_equal(r1["ctx"], r2["ctx"]) if with_ctx else True)


def run_v5(raw: Path, backend: Path, out_csv: Path) -> None:
    """A version, no corporate actions, on TAIEX (product code at V5_REF)."""
    install_guard()
    sys.path.insert(0, str(backend))
    tx = longest_contiguous(load_taiex(raw))
    st = pd.DataFrame({"date": tx["date"], "open_s": tx["open"].map(str), "high_s": tx["high"].map(str),
                       "low_s": tx["low"].map(str), "close_s": tx["close"].map(str), "open": tx["open"],
                       "high": tx["high"], "low": tx["low"], "close": tx["close"], "volume": 0,
                       "change_s": None, "x_flag": False, "split_flag": False})
    st = st[st["close"] > 0].reset_index(drop=True)
    res = Replayer().run(st, tx, variants=("A_nosplit",))
    c = res["cards"]["A_nosplit"][["action", "aggregated", "confidence", "rules"]]
    c.index.name = "date"
    c.to_csv(out_csv)
    print("v5 cards", len(c), "backend", backend)


def main(raw: Path, backend: Path, out_dir: Path) -> None:
    t_start = time.time()
    install_guard()
    sys.path.insert(0, str(backend))
    out_dir.mkdir(parents=True, exist_ok=True)
    rp = Replayer()

    st_raw, dups = parse_stock_raw(raw, SYMBOL)
    tx_all = load_taiex(raw)
    tx = longest_contiguous(tx_all)
    gates: dict = {}
    halted: list[str] = []

    # ---- full replay (A, B) and appendix (A_nosplit)
    full = rp.run(st_raw, tx, variants=("A", "B", "A_nosplit"))
    st, events = full["st"], full["events"]
    cA, cB, cN = (full["cards"][v] for v in ("A", "B", "A_nosplit"))
    print("replay done", len(cA), "cards", round(time.time() - t_start, 1), "s", flush=True)

    # ---- Q1
    q_st = quality(st, ("open", "high", "low", "close"), dups)
    q_tx = quality(tx, ("open", "high", "low", "close"), int(tx_all["date"].duplicated().sum()))
    q1_pass = all(q[k] == 0 for q in (q_st, q_tx) for k in ("duplicates", "future_dates", "nonpositive_or_nan"))
    gates["Q1"] = {"stock_span": q_st, "taiex_span": q_tx, "passed": q1_pass,
                   "note": "duplicates counted before de-duplication; >10% log-return days and OHLC "
                           "inconsistencies listed for manual check, not pass conditions"}

    # ---- Q2 (incl. match with the pinned spec 2.3 table)
    x_days = [e for e in events if e["kind"] == "div"]
    s_days = [e for e in events if e["kind"] == "split"]
    pin_mismatch = []
    for e in x_days:
        k = str(e["date"].date())
        if k not in PINNED_DIV:
            pin_mismatch.append([k, "not in pinned table"])
            continue
        pf, pu = PINNED_DIV[k]
        if e["f"] is None or abs(e["f"] - pf) > 5e-6 + 1e-12 or e["usable"] != pu:
            pin_mismatch.append([k, e["f"], e["usable"], pf, pu])
    for k in PINNED_DIV:
        if k not in {str(e["date"].date()) for e in x_days}:
            pin_mismatch.append([k, "pinned but no X day in data"])
    for e in s_days:
        k = str(e["date"].date())
        if k not in PINNED_SPLIT or abs(e["f"] - PINNED_SPLIT[k]) > 5e-7 + 1e-12:
            pin_mismatch.append([k, "split", e["f"]])
    split_ok = all(e["usable"] and 0 < e["f"] < 1 for e in s_days)
    split_only_on_flag = all(bool(st.loc[st["date"] == e["date"], "split_flag"].iloc[0]) for e in s_days)
    every_x_listed = all((e["usable"] and e["f"] is not None) or e["reason"] for e in x_days)
    gates["Q2"] = {"x_days": len(x_days), "split_days": len(s_days),
                   "x_usable": sum(e["usable"] for e in x_days),
                   "x_unusable": [[str(e["date"].date()), e["reason"], e["f"]] for e in x_days if not e["usable"]],
                   "pinned_table_mismatches": pin_mismatch,
                   "passed": bool(every_x_listed and split_ok and split_only_on_flag and not pin_mismatch)}

    # ---- V1 (assertions raise inside the replay; reaching here means 0 violations)
    gates["V1"] = {"window_checks": full["v1_checked"], "violations": 0, "passed": True}

    card_days = list(cA.index)
    rng = np.random.default_rng(SEED)
    # ---- V2 truncation invariance (60 per variant)
    v2 = {}
    for v in ("A", "B"):
        picks = sorted(rng.choice(len(card_days), size=60, replace=False))
        bad = []
        for p in picks:
            d = card_days[p]
            r = rp.run(st_raw, tx_all, only={d}, until=d, variants=("A", "B"))
            got = r["cards"][v].loc[d]
            ref = (cA if v == "A" else cB).loc[d]
            if not card_equal(got, ref):
                bad.append(str(d.date()))
        v2[v] = {"checked": 60, "mismatches": bad}
    gates["V2"] = {**v2, "compares": "action, matched_rules, confidence, build_context readings (rel 1e-9)",
                   "passed": all(not v2[v]["mismatches"] for v in v2)}
    print("V2 done", flush=True)

    # ---- V3 future perturbation (3 cut-offs, all cards <= t recomputed)
    v3 = []
    cut_picks = sorted(rng.choice(len(card_days) - 10, size=3, replace=False))
    for p in cut_picks:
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
        r = rp.run(sp, tp, variants=("A", "B"))
        bad = 0
        n = 0
        for v, ref in (("A", cA), ("B", cB)):
            got = r["cards"][v]
            for d in ref.index[ref.index <= t]:
                n += 1
                if not card_equal(got.loc[d], ref.loc[d]):
                    bad += 1
        v3.append({"cutoff": str(t.date()), "fake_ex_date": str(sp.loc[fake_i, "date"].date()),
                   "cards_compared": n, "changed": bad})
    gates["V3"] = {"runs": v3, "passed": all(x["changed"] == 0 for x in v3)}
    print("V3 done", flush=True)

    # ---- V6 parity with product back_adjust_bars (approximate factors; no official ones yet)
    from app.dividends.adjust import back_adjust_bars
    from app.dividends.models import DividendEvent
    b_events = [e for e in events if e["usable"]]
    dev = []
    for e in b_events:
        if e["kind"] == "split":
            dev.append(DividendEvent(symbol=SYMBOL, market="TW", ex_date=e["date"].date(),
                                     previous_close=Decimal(st.loc[st["date"] == e["prev_date"], "close_s"].iloc[0]),
                                     reference_price=Decimal(st.loc[st["date"] == e["date"], "close_s"].iloc[0])
                                     - Decimal(e["change"]), source="research", as_of=rp.as_of))
        else:
            dev.append(DividendEvent(symbol=SYMBOL, market="TW", ex_date=e["date"].date(),
                                     previous_close=Decimal(st.loc[st["date"] == e["prev_date"], "close_s"].iloc[0]),
                                     reference_price=Decimal(repr(e["ref_est"])), source="research", as_of=rp.as_of))
    v6_picks = set(card_days[i] for i in rng.choice(len(card_days), size=60, replace=False))
    for e in b_events:
        pos = st.index[st["date"] == e["date"]][0]
        for off in (0, 1):
            if pos + off < len(st) and st["date"].iloc[pos + off] in set(card_days):
                v6_picks.add(st["date"].iloc[pos + off])
    v6_picks.add(card_days[-1])
    max_rel, exact_mismatch, n_bars = 0.0, 0, 0
    recs = st.reset_index(drop=True)
    raw_bars = [rp._bar(r, Decimal(1), 1.0) for r in recs.to_dict("records")]
    date_pos = {d: i for i, d in enumerate(recs["date"])}
    for d in sorted(v6_picks):
        t = date_pos[d]
        lo_d = d - timedelta(days=LOOKBACK_DAYS)
        lo = int(np.searchsorted(recs["date"].to_numpy(), np.datetime64(lo_d)))
        window_raw = raw_bars[lo:t + 1]
        prod = back_adjust_bars(window_raw, [x for x in dev if x.ex_date <= d.date()]).bars
        # the tool's own construction (same Decimal arithmetic as Replayer.run)
        evs = [e for e in b_events if e["date"] <= d]
        mine = []
        for b in range(lo, t + 1):
            cum = Decimal(1)
            for e in reversed([x for x in evs if x["date"] > recs["date"].iloc[b]]):
                cum *= e["f_dec"]
            mine.append(rp._bar(recs.iloc[b], cum, 1.0))
        last_p, last_m = float(prod[-1].close), float(mine[-1].close)
        for bp, bm in zip(prod, mine, strict=True):
            n_bars += 1
            if (bp.open, bp.high, bp.low, bp.close) != (bm.open, bm.high, bm.low, bm.close):
                exact_mismatch += 1
            rel = abs((float(bm.close) / last_m) / (float(bp.close) / last_p) - 1.0)
            max_rel = max(max_rel, rel)
    gates["V6"] = {"anchors": len(v6_picks), "bars_compared": n_bars, "exact_ohlc_mismatches": exact_mismatch,
                   "max_rel_err_close_over_last": max_rel,
                   "note": "approximate factors used as the event set (no verified official factors yet)",
                   "passed": exact_mismatch == 0 and max_rel <= 1e-9}
    print("V6 done", flush=True)

    # ---- V7 cap-4 inputs identical in A and B
    v7_bad = [str(d.date()) for d in card_days
              if cA.loc[d, "cap_close"] != cB.loc[d, "cap_close"] or cA.loc[d, "cap_atr"] != cB.loc[d, "cap_atr"]]
    gates["V7"] = {"days": len(card_days), "differences": v7_bad, "passed": not v7_bad}

    # ---- V8 detector self-test with a deliberately leaky B'
    x_in_span = [e["date"] for e in events if e["kind"] == "div" and e["date"] in set(card_days)]
    leaky_full = rp.run(st_raw, tx_all, only=set(x_in_span), variants=("A", "B"), leaky=True, check_v1=False)
    detected = []
    for d in x_in_span:
        trunc = rp.run(st_raw, tx_all, only={d}, until=d, variants=("A", "B"), leaky=True, check_v1=False)
        if not card_equal(leaky_full["cards"]["B"].loc[d], trunc["cards"]["B"].loc[d]):
            detected.append(str(d.date()))
    # also confirm V1 itself would have stopped the leaky run
    # (post-hoc fix of this diagnostic only, not a gate: test on a day where the leak was
    # actually detected; the first X day's leaky factor was itself unusable, f > 1)
    v1_catches = None
    if detected:
        v1_catches = False
        try:
            rp.run(st_raw, tx_all, only={pd.Timestamp(detected[0])}, variants=("A", "B"), leaky=True,
                   check_v1=True)
        except AssertionError:
            v1_catches = True
    gates["V8"] = {"x_days_tested": [str(d.date()) for d in x_in_span], "detected_on": detected,
                   "v1_assertion_also_stops_leaky_run": v1_catches, "passed": len(detected) >= 1}
    print("V8 done", flush=True)

    # ---- answer series and follow-card strategies
    ret_tr = return_series(st, events, {"div", "split"})
    ret_px = return_series(st, events, {"split"})
    tr_idx, px_idx = index_from_returns(ret_tr), index_from_returns(ret_px)
    strat: dict = {}
    series: dict = {}
    for v, cards in (("A", cA), ("B", cB), ("A_nosplit", cN)):
        strat[v] = {}
        for lag in (1, 2, 0):
            lname = "PLACEBO_lag0" if lag == 0 else f"lag{lag}"
            strat[v][lname] = {}
            for slip in SLIPPAGES_BPS if lag else (0.0,):
                blk = {}
                for leg, r in (("tr", ret_tr), ("price", ret_px)):
                    s, e = follow_card(cards["action"], r, lag, slip)
                    blk[leg] = strat_block(s, e, r)
                    series[(v, lag, slip, leg)] = (s, e)
                strat[v][lname][f"slip{int(slip)}"] = blk

    # ---- V4 placebo threshold
    v4 = {v: {"placebo_cagr": strat[v]["PLACEBO_lag0"]["slip0"]["tr"]["cagr"],
              "lag1_cagr": strat[v]["lag1"]["slip0"]["tr"]["cagr"]} for v in ("A", "B")}
    gates["V4"] = {**v4, "rule": "placebo CAGR must exceed lag1 CAGR (tr, slip 0), each variant",
                   "passed": all(v4[v]["placebo_cagr"] > v4[v]["lag1_cagr"] for v in v4)}

    # ---- V5 regression anchor (cards produced by a subprocess at V5_REF)
    v5_csv = out_dir / "_v5_cards_TAIEX.csv"
    v5 = {"product_ref": V5_REF, "expected_cards": V5_EXPECTED_CARDS}
    if v5_csv.exists():
        mine = pd.read_csv(v5_csv, dtype=str).fillna("")
        ref = pd.read_csv(INVENTORY / "out/advice_cards_TAIEX.csv", dtype=str).fillna("")
        v5["cards"] = int(len(mine))
        mm = mine.merge(ref, on="date", how="outer", suffixes=("_new", "_ref"), indicator=True)
        diff_rows = mm[(mm["_merge"] != "both") | (mm["action_new"] != mm["action_ref"])
                       | (mm["aggregated_new"] != mm["aggregated_ref"]) | (mm["confidence_new"] != mm["confidence_ref"])
                       | (mm["rules_new"] != mm["rules_ref"])]
        v5["differences"] = int(len(diff_rows))
        v5["difference_dates_head"] = diff_rows["date"].head(20).tolist()
        v5["passed"] = len(mine) == V5_EXPECTED_CARDS and len(ref) == V5_EXPECTED_CARDS and len(diff_rows) == 0
    else:
        v5["passed"] = False
        v5["error"] = "V5 subprocess output missing"
    gates["V5"] = v5

    order = ("Q1", "Q2", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8")
    gates["all_passed"] = all(gates[k]["passed"] for k in order)
    failed = [k for k in order if not gates[k]["passed"]]

    result: dict = {"schema_version": "1", "prereg": PREREG, "status": "provisional_descriptive_phase0",
                    "gates": gates}
    manifest = build_manifest(raw, backend, events, t_start)
    result["manifest"] = manifest
    fac = pd.DataFrame([{"date": str(e["date"].date()), "kind": e["kind"], "prev_close": e.get("prev_close"),
                         "close": e.get("close"), "raw_ret": e.get("raw_ret"), "taiex_ret": e.get("taiex_ret"),
                         "factor": e["f"], "implied_dividend": e.get("implied_dividend"),
                         "source": "split: STOCK_DAY (close-change)/prev" if e["kind"] == "split"
                         else "mkt_approx (spec 2.3)", "usable": e["usable"], "reason": e["reason"]}
                        for e in events])
    fac.to_csv(out_dir / f"factors_{SYMBOL}.csv", index=False)

    if not gates["all_passed"]:
        result["verdict"] = {"category": None, "void": True, "failed_gates": failed}
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str))
        (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=str))
        write_summary_void(out_dir, failed)
        stamp_manifest(out_dir, None, "rendered at compute time")
        print("GATES FAILED", failed)
        sys.exit(2)

    for v, c in (("A", cA), ("B", cB)):
        c[["action", "aggregated", "confidence", "rules"]].rename_axis("date").to_csv(out_dir / f"cards_{SYMBOL}_{v}.csv")

    # ---- P1
    p1: dict = {}
    for lag in (1, 2):
        sA, eA = series[("A", lag, 0.0, "tr")]
        sB, eB = series[("B", lag, 0.0, "tr")]
        delta = (sB - sA).to_numpy()
        per_block = {}
        for b in BLOCKS:
            pt, lo, hi = circular_block_bootstrap_mean_diff(delta, b, REPS, SEED)
            per_block[f"block{b}"] = [lo * 25200, hi * 25200]
        env = [min(x[0] for x in per_block.values()), max(x[1] for x in per_block.values())]
        eps = episodes(eA, eB)
        a_arr, b_arr = sA.to_numpy(), sB.to_numpy()
        p1[f"lag{lag}"] = {
            "point_pp_per_year": float(delta.mean() * 25200), "ci95_by_block": per_block, "ci95_envelope": env,
            "class_by_block": {k: classify_lag(*x) for k, x in per_block.items()},
            "class_envelope": classify_lag(*env),
            "divergent_days": int((eA != eB).sum()), "divergence_episodes": len(eps), "episodes": eps,
            "delta_identically_zero": bool(np.all(delta == 0)),
            "time_in_market": {"A": float(eA.mean()), "B": float(eB.mean()), "B_minus_A": float(eB.mean() - eA.mean())},
            "sharpe_diff": {f"block{b}": paired_stat_boot(a_arr, b_arr, _sharpe, b) for b in BLOCKS},
            "mdd_diff": {f"block{b}": paired_stat_boot(a_arr, b_arr, _mdd, b) for b in BLOCKS},
            "point_excluding_last_60_days_pp": float(delta[:-60].mean() * 25200),
        }
    print("P1 done", flush=True)

    # ---- disagreement (S3) and mechanism (S4)
    diffmask = cA["action"] != cB["action"]
    dA, dB = cA["action"].isin(DEFENSIVE), cB["action"].isin(DEFENSIVE)
    classes = {"A_def_B_not": diffmask & dA & ~dB, "A_not_B_def": diffmask & ~dA & dB,
               "other": diffmask & ~((dA & ~dB) | (~dA & dB))}
    s3: dict = {"days_differ": int(diffmask.sum()),
                "dates": [str(d.date()) for d in cA.index[diffmask]],
                "pairs": cA.loc[diffmask, "action"].str.cat(cB.loc[diffmask, "action"], sep="->").value_counts().to_dict()}
    for name, m in classes.items():
        s3[name] = {"days": int(m.sum())}
        for h in HORIZONS:
            fwd = (tr_idx.shift(-h) / tr_idx - 1).reindex(cA.index)
            ok = fwd.notna()
            uncond = fwd[ok]
            mm = (m & ok).to_numpy()
            f = fwd.to_numpy()
            kept = nonoverlap(np.where(mm)[0], h)
            k = int((f[kept] > 0).sum())
            s3[name][f"h{h}"] = {"n_days": int(mm.sum()),
                                 "mean": float(np.nanmean(f[mm])) if mm.any() else None,
                                 "up_rate": float((f[mm] > 0).mean()) if mm.any() else None,
                                 "nonoverlap_n": len(kept),
                                 "nonoverlap_wilson95": list(wilson(k, len(kept))) if kept else None,
                                 "unconditional_mean": float(uncond.mean()),
                                 "unconditional_up_rate": float((uncond > 0).mean())}
    diff_idx = np.where(diffmask.to_numpy())[0]
    s3["nonoverlap_n_h20"] = len(nonoverlap(diff_idx, 20))

    st_pos = {d: i for i, d in enumerate(st["date"])}
    post_ex = pd.Series(False, index=cA.index)
    for e in events:
        if e["kind"] == "div" and e["usable"]:
            p0 = st_pos[e["date"]]
            win = set(st["date"].iloc[p0:p0 + POST_EX_WINDOW])
            post_ex |= cA.index.isin(list(win))
    s4 = {"post_ex_window_trading_days": POST_EX_WINDOW, "card_days_in_window": int(post_ex.sum()),
          "defensive_share": {
              "A_in": float(dA[post_ex].mean()), "B_in": float(dB[post_ex].mean()),
              "A_out": float(dA[~post_ex].mean()), "B_out": float(dB[~post_ex].mean())}}
    rule_flip = {}
    for v, c in (("A", cA), ("B", cB)):
        hits: dict = {}
        for rs in c["rules"].fillna(""):
            for r in filter(None, rs.split(",")):
                hits[r] = hits.get(r, 0) + 1
        s4[f"rule_hits_{v}"] = hits
    ra = cA["rules"].fillna("").str.split(",")
    rb = cB["rules"].fillna("").str.split(",")
    for d in cA.index:
        for r in set(filter(None, ra.loc[d])) ^ set(filter(None, rb.loc[d])):
            rule_flip[r] = rule_flip.get(r, 0) + 1
    s4["rule_flip_days"] = dict(sorted(rule_flip.items(), key=lambda kv: -kv[1]))
    reversed_dir = s4["defensive_share"]["B_in"] > s4["defensive_share"]["A_in"]
    s4["direction_reversed"] = bool(reversed_dir)

    # ---- S1 discrimination diff (paired)
    s1: dict = {}
    for h in HORIZONS:
        fwd = (tr_idx.shift(-h) / tr_idx - 1).reindex(cA.index)
        ok = fwd.notna().to_numpy()
        f = fwd.to_numpy()[ok]
        up = (f > 0).astype(float)
        aA, aB = cA["action"].to_numpy()[ok], cB["action"].to_numpy()[ok]
        masks = (aA == "add", np.isin(aA, list(DEFENSIVE)), aB == "add", np.isin(aB, list(DEFENSIVE)))
        s1[f"h{h}"] = {"mean_diff": {f"block{b}": paired_group_diff_boot(f, *masks, b) for b in BLOCKS},
                       "up_rate_diff": {f"block{b}": paired_group_diff_boot(up, *masks, b) for b in BLOCKS}}
    print("S1 done", flush=True)

    # ---- per-variant reports (S2, S5)
    per_v: dict = {}
    mid = cA.index[len(cA) // 2]
    bh_tr_ret = ret_tr.reindex(series[("A", 1, 0.0, "tr")][0].index)
    bh_px_ret = ret_px.reindex(bh_tr_ret.index)
    for v, c in (("A", cA), ("B", cB)):
        segs = {}
        for sname, (a, b) in {"pre_freeze": (None, FREEZE_DATE), "post_freeze": (FREEZE_DATE + pd.Timedelta(days=1), None),
                              "first_half": (None, mid), "second_half": (mid, None)}.items():
            segs[sname] = {}
            for lag in (1, 2):
                s, e = series[(v, lag, 0.0, "tr")]
                ss, ee = s.loc[a:b], e.loc[a:b]
                if len(ss) < 2:
                    continue
                m = metrics(ss)
                m["time_in_market"] = float(ee.mean())
                segs[sname][f"lag{lag}"] = m
            bb = bh_tr_ret.loc[a:b]
            segs[sname]["buy_and_hold_tr"] = metrics(bb) if len(bb) > 1 else None
            segs[sname]["trading_days"] = int(len(bb))
        yearly = []
        s1_, _ = series[(v, 1, 0.0, "tr")]
        s2_, _ = series[(v, 2, 0.0, "tr")]
        for y, g in bh_tr_ret.groupby(bh_tr_ret.index.year):
            yearly.append({"year": int(y), "days": int(len(g)), "bh_tr": float((1 + g).prod() - 1),
                           "lag1": float((1 + s1_.loc[g.index]).prod() - 1),
                           "lag2": float((1 + s2_.loc[g.index]).prod() - 1)})
        stop_rule = c[c["rules"].fillna("").str.contains("deep_drawdown_stop")]
        per_v[v] = {"cards": int(len(c)), "first_card": str(c.index[0].date()), "last_card": str(c.index[-1].date()),
                    "action_share": c["action"].value_counts(normalize=True).round(6).to_dict(),
                    "conditional_tr": conditional(c, tr_idx), "conditional_price": conditional(c, px_idx),
                    "follow_card": strat[v], "segments": segs, "yearly": yearly,
                    "years_beating_bh": {f"lag{lag}": sum(1 for r in yearly if r[f"lag{lag}"] > r["bh_tr"]) for lag in (1, 2)},
                    "years_total": len(yearly),
                    "deep_drawdown_stop_hit_days": int(len(stop_rule)),
                    "deep_drawdown_stop_final_actions": stop_rule["action"].value_counts().to_dict()}
    print("per-variant done", flush=True)
    bh = {"tr": metrics(bh_tr_ret.dropna()), "price": metrics(bh_px_ret.dropna()),
          "note": "Buy & Hold not charged costs"}

    # ---- split appendix (descriptive)
    app_ = {"days_differ_A_vs_A_nosplit": int((cA["action"] != cN["action"]).sum())}
    for lag in (1, 2):
        sA, _ = series[("A", lag, 0.0, "tr")]
        sN, _ = series[("A_nosplit", lag, 0.0, "tr")]
        app_[f"lag{lag}_point_pp_per_year_A_minus_A_nosplit"] = float((sA - sN).mean() * 25200)

    # ---- endpoint effect (R2-1) and post-freeze N (R2-2)
    tri = tr_idx
    r60 = float(tri.iloc[-1] / tri.iloc[-61] - 1)
    dd120 = float(tri.iloc[-1] / tri.iloc[-120:].max() - 1)
    end_state = "sharp_drop" if (dd120 <= -0.15 or r60 <= -0.10) else ("sharp_rise" if r60 >= 0.10 else None)
    post_n = per_v["A"]["segments"]["post_freeze"]["trading_days"]
    endpoint = {"r60": r60, "dd120": dd120, "triggered": end_state,
                "bh_tr_cagr_excluding_last_60": metrics(bh_tr_ret.dropna().iloc[:-60])["cagr"],
                "p1_point_excluding_last_60_pp": {k: p1[k]["point_excluding_last_60_days_pp"] for k in p1}}

    # ---- verdict (revision 1 R1-2 / R1-3, execution order item 6)
    v: dict = {"provisional": True, "descriptive_only": True, "phase": 0,
               "per_lag": {k: p1[k]["class_envelope"] for k in p1}, "reasons": []}
    identical = int(diffmask.sum()) == 0
    delta_zero = all(p1[k]["delta_identically_zero"] for k in p1)
    min_eps = min(p1[k]["divergence_episodes"] for k in p1)
    if identical:
        v["category"] = "identical_cards"
    elif reversed_dir:
        v["category"] = None
        v["withheld"] = "direction_reversed: check code before any category"
    elif delta_zero:
        v["category"] = "identical_positions"
    else:
        comb = combine(p1["lag1"]["class_envelope"], p1["lag2"]["class_envelope"])
        v["combined_before_guards"] = comb
        cat = comb
        pts = [p1[k]["point_pp_per_year"] for k in p1]
        if comb in {"improve", "improve_small"} and min(pts) < -DELTA_PP:
            cat = "undetermined"
            v["reasons"].append("reason3_symbol_guard_improve")
        if comb == "worse" and max(pts) > DELTA_PP:
            cat = "undetermined"
            v["reasons"].append("guard_worse_symmetric")
        if any(p1[k]["class_envelope"] == "undetermined" for k in p1):
            v["reasons"].append("reason1_interval_spans_0_and_beyond_delta")
        if p1["lag1"]["class_envelope"] != p1["lag2"]["class_envelope"] and comb == "undetermined":
            v["reasons"].append("reason2_lags_disagree")
        if min_eps < MIN_EPISODES:
            cat = "undetermined"
            v["reasons"].append(f"sparse_divergence_episodes_lt_{MIN_EPISODES}")
        v["category"] = cat
        s1_h20 = s1["h20"]["mean_diff"]["block20"][0]
        v["s1_h20_point_negative"] = bool(s1_h20 < 0)
    v["min_divergence_episodes"] = min_eps

    result.update({
        "variants": {
            "A": {"name": "advice_1.1.0_nodiv", "product_ref": manifest["product_ref"], "rules": "default.yaml 1.1.0",
                  "dividend_adjust": "none", "split_adjust": True, "volume": "split_adjusted"},
            "B": {"name": "advice_1.1.0_div_asof", "product_ref": manifest["product_ref"], "rules": "default.yaml 1.1.0",
                  "dividend_adjust": "asof (mkt_approx factors)", "split_adjust": True, "volume": "split_adjusted",
                  "cap4_atr": "taken from A (raw split-adjusted path)"}},
        "per_symbol": {SYMBOL: {
            "span": [str(st["date"].iloc[0].date()), str(st["date"].iloc[-1].date())], "span_rows": int(len(st)),
            "corporate_actions": fac.to_dict("records"),
            "A": per_v["A"], "B": per_v["B"], "buy_and_hold": bh,
            "diff_B_minus_A": {"P1": p1, "S1": s1},
            "disagreement": s3, "mechanism_S4": s4,
            "appendix_split_effect": app_, "endpoint": endpoint,
            "post_freeze_trading_days": post_n}},
        "pooled": {"diff_B_minus_A": "single symbol in Phase 0: pooled == 0050"},
        "verdict": v,
    })
    manifest["runtime_seconds"] = round(time.time() - t_start, 1)
    leaked = [m for m in sys.modules if m.startswith(("app.forecast", "app.outlook"))]
    manifest["rc130_forbidden_modules_loaded"] = leaked
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str))
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=str))
    write_summary(out_dir, result)
    stamp_manifest(out_dir, None, "rendered at compute time")
    print("DONE", v.get("category"), round(time.time() - t_start, 1), "s")
    if leaked:
        print("RC-130 module check FAILED", leaked)
        sys.exit(2)


def build_manifest(raw: Path, backend: Path, events: list[dict], t_start: float) -> dict:
    raw_files = sorted([*(raw / "stock" / SYMBOL).glob("*.json"), *(raw / "taiex" / "taiex").glob("*.json")])
    return {
        "tool": str(Path(__file__).relative_to(REPO)), "tool_sha256": sha256(Path(__file__)),
        "repo_head": git("rev-parse", "HEAD"), "product_ref": git("rev-parse", "HEAD"),
        "product_app_dirty_vs_head": git("status", "--porcelain", "--", "apps/stock-desk/backend/app") != "",
        "product_app_files_changed_since_v5_ref": git("diff", "--name-only", V5_REF, "HEAD", "--",
                                                       "apps/stock-desk/backend/app").splitlines(),
        "v5_product_ref": V5_REF,
        "raw_files_sha256": {str(p.relative_to(raw)): sha256(p) for p in raw_files},
        "factor_table": [{"date": str(e["date"].date()), "kind": e["kind"], "f": e["f"], "usable": e["usable"],
                          "reason": e["reason"]} for e in events],
        "costs": {"fee": {"value": FEE, "source": "product CostModel default", "verified_on": None},
                  "tax_etf": {"value": TAX_ETF, "source": "product CostModel default", "verified_on": None},
                  "slippage_bps": list(SLIPPAGES_BPS)},
        "params": {"seed": SEED, "reps": REPS, "blocks": list(BLOCKS), "horizons": list(HORIZONS), "delta_pp": DELTA_PP,
                   "min_episodes": MIN_EPISODES, "episode_merge_gap": EPISODE_MERGE_GAP,
                   "lookback_days": LOOKBACK_DAYS, "freeze_date": str(FREEZE_DATE.date()),
                   "post_ex_window": POST_EX_WINDOW, "post_freeze_n_min": POST_FREEZE_N_MIN,
                   "annualisation_days": 252, "risk_free": 0.0, "cash_return": 0.0},
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__},
        "run_started_utc": datetime.fromtimestamp(t_start, timezone.utc).isoformat(),
        "prereg": PREREG,
    }


# --------------------------------------------------------------------------- summary rendering
# Risk-approved wording lives in summary_templates.json (risk final text 3 + RC-2070/2071/2072);
# this code only fills numbers taken from result.json. Rendering never recomputes anything.
TEMPLATE_FILE = HERE / "summary_templates.json"
BANNED = ["接近隨機", "隨機分不出來", "方向是對的", "方向大致對", "方向對", "預測得到", "證明", "比較準", "更準", "變準",
          "準確度提高了", "提高了準確度", "比較好", "能避開", "能預測", "被高估", "被低估", "保證", "一定會", "穩賺",
          "必漲", "必跌", "顯著", "有效", "無效", "推薦", "建議改用", "建議採用", "可以上線", "應該上線", "Recommended"]
PENDING = "此分支的摘要句型尚待風控核定，暫不提供摘要。"
MINUS = "−"


def load_templates() -> dict:
    return json.loads(TEMPLATE_FILE.read_text(encoding="utf-8"))


def sgn(s: str) -> str:
    """Typeset a leading ASCII minus as U+2212 (the glyph used in the risk-approved text)."""
    return MINUS + s[1:] if s.startswith("-") else s


def num2(x: float) -> str:
    return sgn(f"{x:+.2f}")


def pct_m(x: float) -> str:
    return sgn(pct(x))


def interval_m(lo: float, hi: float) -> tuple[str, str]:
    a, b = fmt_interval(lo, hi)
    return sgn(a), sgn(b)


def outward_pp(lo: float, hi: float) -> tuple[str, str]:
    """Fractions -> percentage points, rounded outward (risk 1.7 (C)); 3 decimals if 2 would
    change whether the interval contains 0."""
    lo, hi = lo * 100, hi * 100
    for nd in (2, 3):
        q = 10 ** nd
        lo_r, hi_r = math.floor(lo * q) / q, math.ceil(hi * q) / q
        if (lo_r <= 0 <= hi_r) == (lo <= 0 <= hi) or nd == 3:
            return sgn(f"{lo_r:+.{nd}f}"), sgn(f"{hi_r:+.{nd}f}")
    raise AssertionError


def qa_text(T: dict, qa: dict | None) -> str:
    return T["qa_not_reviewed"] if qa is None else T["qa_reviewed"].format(rerun=qa["rerun"], n=qa["n"])


def render_void(T: dict, failed: list[str]) -> str:
    names = list(dict.fromkeys(T["gate_names"][k] for k in T["gate_order"] if k in failed))
    return T["gate_void"].format(prefix=T["provisional_prefix"], failed=T["gate_name_sep"].join(names))


def render_plain(res: dict, T: dict, qa: dict | None) -> str | None:
    """Plain-language part (head, category sentence, tail). None = no approved sentence."""
    ps = res["per_symbol"][SYMBOL]
    v = res["verdict"]
    p1 = ps["diff_B_minus_A"]["P1"]
    A, B, bh = ps["A"], ps["B"], ps["buy_and_hold"]
    cat = v.get("category")
    if cat is None and v.get("withheld", "").startswith("direction_reversed"):
        return T["direction_reversed_checking"]
    if "guard_worse_symmetric" in v["reasons"]:
        return None  # no approved reason sentence for the symmetric (worse-side) guard yet
    unusable = [x for x in ps["corporate_actions"] if x["kind"] == "div" and not x["usable"]]
    head = T["head"].format(
        prefix=T["provisional_prefix"] if v.get("provisional") else "",
        symbols_periods=T["symbol_period"].format(symbol=SYMBOL, start=A["first_card"], end=A["last_card"]),
        multi_clause="", qa_status=qa_text(T, qa), fee_status=T["fee_unverified"],
        factor_source=T["factor_approx"],
        unusable_clause=T["unusable_clause"].format(k=len(unusable)) if unusable else "")
    lo1, hi1 = interval_m(*p1["lag1"]["ci95_envelope"])
    lo2, hi2 = interval_m(*p1["lag2"]["ci95_envelope"])
    pt1, pt2 = p1["lag1"]["point_pp_per_year"], p1["lag2"]["point_pp_per_year"]
    nums = {"pt1": num2(pt1), "pt2": num2(pt2), "lo1": lo1, "hi1": hi1, "lo2": lo2, "hi2": hi2,
            "apt1": f"{abs(pt1):.2f}", "apt2": f"{abs(pt2):.2f}", "symbols": SYMBOL,
            "period": f"{A['first_card']}～{A['last_card']}"}
    if cat == "identical_cards":
        body = T["cat_identical_cards"]
    elif cat == "identical_positions":
        body = T["cat_identical_positions"].format(d=ps["disagreement"]["days_differ"])
    elif cat == "equivalent":
        body = T["cat_equivalent"].format(**nums)
    elif cat == "undetermined":
        rs = []
        if any(r.startswith("sparse_divergence_episodes") for r in v["reasons"]):
            rs.append(T["reason4"].format(n1=p1["lag1"]["divergence_episodes"], n2=p1["lag2"]["divergence_episodes"],
                                          multi=""))
        if "reason1_interval_spans_0_and_beyond_delta" in v["reasons"]:
            rs.append(T["reason1"])
        if "reason2_lags_disagree" in v["reasons"]:
            rs.append(T["reason2"])
        if "reason3_symbol_guard_improve" in v["reasons"]:
            rs.append(T["reason3"].format(symbol=SYMBOL))
        body = T["cat_undetermined"].format(reasons=T["reason_sep"].join(rs), **nums)
    elif cat in {"improve", "improve_small"}:
        body = T["cat_improve"].format(
            small_clause=T["improve_small_clause"] if cat == "improve_small" else "",
            s1_clause=T["improve_s1_clause"] if v.get("s1_h20_point_negative") else "", **nums)
    elif cat == "worse":
        body = T["cat_worse"].format(**nums)
    else:
        return None

    def cagr(blk):  # type: ignore[no-untyped-def]
        return pct_m(blk["cagr"])

    def mdd(blk):  # type: ignore[no-untyped-def]
        return pct_m(blk["max_drawdown"])
    fA, fB = A["follow_card"], B["follow_card"]
    blocks = [fA["lag1"]["slip0"]["tr"], fA["lag2"]["slip0"]["tr"], fB["lag1"]["slip0"]["tr"],
              fB["lag2"]["slip0"]["tr"], bh["tr"], bh["price"]]
    tail = T["tail_compare"].format(**{f"a{i + 1}": cagr(b) for i, b in enumerate(blocks)},
                                    **{f"b{i + 1}": mdd(b) for i, b in enumerate(blocks)})
    dir_diff = any(
        (fv["lag1"]["slip0"]["tr"]["cagr"] > bh["tr"]["cagr"]) != (fv["lag2"]["slip0"]["tr"]["cagr"] > bh["tr"]["cagr"])
        for fv in (fA, fB))
    if dir_diff:
        tail += T["tail_bh_direction"]
    tail += T["tail_slip"].format(x1=cagr(fA["lag1"]["slip10"]["tr"]), y1=cagr(fA["lag2"]["slip10"]["tr"]),
                                  x2=cagr(fB["lag1"]["slip10"]["tr"]), y2=cagr(fB["lag2"]["slip10"]["tr"]))
    tail += T["tail_cards"].format(d=ps["disagreement"]["days_differ"], n=ps["disagreement"]["nonoverlap_n_h20"],
                                   end=ps["span"][1])
    ep = ps["endpoint"]
    if ep["triggered"]:
        tail += T["tail_end_triggered"].format(
            state=T["end_state_drop"] if ep["triggered"] == "sharp_drop" else T["end_state_rise"],
            reading=T["end_reading"].format(r60=pct_m(ep["r60"]), dd120=pct_m(ep["dd120"])))
    else:
        tail += T["tail_end_generic"]
    if ps["post_freeze_trading_days"] < POST_FREEZE_N_MIN:
        tail += T["tail_post_freeze"].format(n=ps["post_freeze_trading_days"])
    if v.get("phase") == 0:
        years = (pd.Timestamp(A["last_card"]) - pd.Timestamp(A["first_card"])).days / 365.25
        tail += T["tail_phase0"].format(y=f"{round(years, 1):g}")
    tail += T["tail_closing"]
    return "\n\n".join([head, body, tail])


def _status_line(qa: dict | None) -> str:
    review = "未經 qa 審查" if qa is None else f"qa 已審查（{qa['rerun']}重跑程式，{qa['n']} 位審查者）"
    return (f"> 狀態：暫定（Phase 0，近似因子，單一標的）；{review}。白話段落由 `summary_templates.json`"
            "（風控定稿三＋RC-2070～RC-2072）只從 `result.json` 渲染；轉送 CEO 依 RC-2073／RC-2074 由 coordinator 處理。")


def _check_and_write(out_dir: Path, lines: list[str]) -> None:
    text = "\n".join(lines) + "\n"
    hits = [w for w in BANNED if w in text]
    if hits:
        raise AssertionError(f"banned wording in summary: {hits}")
    (out_dir / "summary.md").write_text(text, encoding="utf-8")


def write_summary_void(out_dir: Path, failed: list[str], qa: dict | None = None) -> None:
    T = load_templates()
    _check_and_write(out_dir, ["# 含息試驗 Phase 0 摘要（暫定、描述）", "", _status_line(qa), "",
                               "## 白話摘要（範本渲染）", "", render_void(T, failed)])


def write_summary(out_dir: Path, res: dict, qa: dict | None = None) -> None:
    T = load_templates()
    plain = render_plain(res, T, qa)
    v = res["verdict"]
    lines = ["# 含息試驗 Phase 0 摘要（暫定、描述）", "", _status_line(qa), "", "## 白話摘要（範本渲染）", ""]
    if plain is None:
        lines += [PENDING, "", f"（分支：category={v.get('category')}，reasons={v['reasons']}。）"]
    else:
        lines += [plain]
    lines += ["", "## 研究部門技術附註（非白話摘要，不轉 CEO；數字全文見 result.json）", ""]
    lines += technical_notes(res)
    _check_and_write(out_dir, lines)


def stamp_manifest(out_dir: Path, qa: dict | None, mode: str) -> None:
    """Add template provenance to manifest.json; existing keys are kept untouched."""
    path = out_dir / "manifest.json"
    man = json.loads(path.read_text(encoding="utf-8"))
    man.update({
        "summary_template_file": str(TEMPLATE_FILE.relative_to(REPO)),
        "summary_template_sha256": sha256(TEMPLATE_FILE),
        "summary_rendered_utc": datetime.now(timezone.utc).isoformat(),
        "summary_render_mode": mode,
        "summary_render_tool_sha256": sha256(Path(__file__)),
        "summary_qa_status": qa,
        "tool_sha256_note": "tool_sha256 is the script version that computed result.json; "
                            "summary_render_tool_sha256 is the version that rendered summary.md",
    })
    path.write_text(json.dumps(man, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def technical_notes(res: dict) -> list[str]:
    ps = res["per_symbol"][SYMBOL]
    v = res["verdict"]
    g = res["gates"]
    p1 = ps["diff_B_minus_A"]["P1"]
    A, B, bh = ps["A"], ps["B"], ps["buy_and_hold"]
    years = (pd.Timestamp(A["last_card"]) - pd.Timestamp(A["first_card"])).days / 365.25
    names = {"improve": "改後報酬較高", "improve_small": "改後報酬較高（幅度小）", "worse": "改後報酬較低",
             "equivalent": "實務上無差異", "undetermined": "無法判定", "identical_cards": "卡片完全相同",
             "identical_positions": "跟卡進出完全相同", None: "不給類別"}
    reason_txt = {"reason1_interval_spans_0_and_beyond_delta": "理由一：至少一端區間同時含 0 與超出 ±1.0",
                  "reason2_lags_disagree": "理由二：兩種成交時點結論不一致",
                  "reason3_symbol_guard_improve": "理由三：單一標的守門（改善側）",
                  "guard_worse_symmetric": "單一標的守門（變差側）",
                  f"sparse_divergence_episodes_lt_{MIN_EPISODES}": f"理由四：分歧區段少於 {MIN_EPISODES} 段"}
    order = [f"sparse_divergence_episodes_lt_{MIN_EPISODES}", "reason1_interval_spans_0_and_beyond_delta",
             "reason2_lags_disagree", "reason3_symbol_guard_improve", "guard_worse_symmetric"]
    rs = [r for r in order if r in v["reasons"]]
    out = [f"- 暫定類別（Phase 0，近似因子，單一標的；只作描述）：**{names[v.get('category')]}**；"
           f"成立的理由：{'；'.join(reason_txt[r] for r in rs) or '無'}。",
           f"- 閘門：{'、'.join(k + ('通過' if g[k]['passed'] else '失敗') for k in ('Q1', 'Q2', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6', 'V7', 'V8'))}。",
           "", "| 成交時點 | P1 點估計（個百分點／年） | 區塊 20 | 區塊 60 | 區塊 120 | 包絡（判定用） | 該端類別 | 分歧區段 | 分歧天數 | 在場比例 A → B |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for k, lab in (("lag1", "訊號日收盤成交"), ("lag2", "次一交易日收盤成交")):
        p = p1[k]
        cells = ["～".join(interval_m(*p["ci95_by_block"][f"block{b}"])) for b in BLOCKS]
        tim = p["time_in_market"]
        out.append(f"| {lab} | {num2(p['point_pp_per_year'])} | {' | '.join(cells)} | {'～'.join(interval_m(*p['ci95_envelope']))} | "
                   f"{names[p['class_envelope']]} | {p['divergence_episodes']} | {p['divergent_days']} | "
                   f"{tim['A'] * 100:.1f}% → {tim['B'] * 100:.1f}%（{sgn(f'{tim['B_minus_A'] * 100:+.1f}')} 個百分點） |")
    s4 = ps["mechanism_S4"]
    out += ["", f"- 分歧區段（訊號日收盤成交）：{'、'.join(a + '～' + b for a, b in p1['lag1']['episodes'])}。",
            f"- 卡片不同的交易日 {ps['disagreement']['days_differ']} 天（互不重疊、間隔 20 個交易日計 {ps['disagreement']['nonoverlap_n_h20']} 筆）；"
            f"A → B 動作組合：{ps['disagreement']['pairs']}。",
            f"- 機制檢查（S4，除息日起 60 個交易日內的防禦類比例）：A {s4['defensive_share']['A_in'] * 100:.1f}%、"
            f"B {s4['defensive_share']['B_in'] * 100:.1f}%（其他日子 A {s4['defensive_share']['A_out'] * 100:.1f}%、"
            f"B {s4['defensive_share']['B_out'] * 100:.1f}%）；"
            + ("與事先預期的方向一致。" if not s4["direction_reversed"] else "與事先預期的方向相反。")
            + f"兩版觸發與否不同的規則天數：{s4['rule_flip_days']}。"]
    m20 = ps["diff_B_minus_A"]["S1"]["h20"]["mean_diff"]
    out.append(f"- S1（只描述）：h = 20 的「加碼 − 防禦類」平均含息報酬差，B − A 點估計 {num2(m20['block20'][0] * 100)} 個百分點"
               "（區塊 20／60／120 的 95% 區間，向外捨入："
               + "、".join("～".join(outward_pp(m20[f"block{b}"][1], m20[f"block{b}"][2])) for b in BLOCKS)
               + "）；跟卡報酬差的點估計為正，但加碼與防禦類卡片之後的漲跌分辨力在這段資料上沒有變好。")

    def cm(blk):  # type: ignore[no-untyped-def]
        return f"{pct_m(blk['cagr'])}／{pct_m(blk['max_drawdown'])}"
    fA, fB = A["follow_card"], B["follow_card"]
    ep = ps["endpoint"]
    out += [f"- 對照（換算每年報酬／最大跌幅，含息，滑價 0）：A 訊號日 {cm(fA['lag1']['slip0']['tr'])}、次一日 {cm(fA['lag2']['slip0']['tr'])}；"
            f"B 訊號日 {cm(fB['lag1']['slip0']['tr'])}、次一日 {cm(fB['lag2']['slip0']['tr'])}；"
            f"一直抱著含息 {cm(bh['tr'])}、不含息 {cm(bh['price'])}（不扣成本，只是對照基準）。"
            f"滑價 10 bps：A {pct_m(fA['lag1']['slip10']['tr']['cagr'])}／{pct_m(fA['lag2']['slip10']['tr']['cagr'])}，"
            f"B {pct_m(fB['lag1']['slip10']['tr']['cagr'])}／{pct_m(fB['lag2']['slip10']['tr']['cagr'])}。",
            f"- 終點效應（R2-1）：最後 60 個交易日含息 {pct_m(ep['r60'])}，距最後 120 個交易日內最高點 {pct_m(ep['dd120'])}"
            f"，判定為{'急跌' if ep['triggered'] == 'sharp_drop' else ('急漲' if ep['triggered'] else '未觸發')}；"
            f"去掉最後 60 個交易日的 P1 點估計：訊號日 {num2(ep['p1_point_excluding_last_60_pp']['lag1'])}、"
            f"次一日 {num2(ep['p1_point_excluding_last_60_pp']['lag2'])} 個百分點／年（描述，不進白話摘要）。",
            f"- 規則定版後（2026-10-04 之後）只有 {ps['post_freeze_trading_days']} 個交易日，低於 {POST_FREEZE_N_MIN}，單看沒有統計意義。",
            "- 因子：近似法（規格 2.3），與事先釘住的表逐筆相符；2021-07-21 因 f > 1 當作沒有除息（截斷偏誤方向：保留事件的隱含股息偏高，偏向 B 較高，見修訂 1 R1-1 第 4 點）。"
            "本程式沒有使用 `twse_load.load_stock`（除息日 `X0.00` 缺陷），自行解析原始檔並保留 `X`／`**` 旗標，先取最長連續區段再算因子。",
            f"- 分割附錄（只描述，不進判定）：A 不做分割還原時有 {ps['appendix_split_effect']['days_differ_A_vs_A_nosplit']} 天卡片不同，"
            f"跟卡報酬差（A − 不還原）點估計 {num2(ps['appendix_split_effect']['lag1_point_pp_per_year_A_minus_A_nosplit'])}／"
            f"{num2(ps['appendix_split_effect']['lag2_point_pp_per_year_A_minus_A_nosplit'])} 個百分點／年。",
            f"- 卡片 {A['cards']} 張（{A['first_card']}～{A['last_card']}，約 {years:.1f} 年）；成本為產品預設、尚未查證；現金報酬 0%。",
            "- `manifest.json` 的 `product_app_files_changed_since_v5_ref` 列出的 `app/data/providers/twse.py` 異動與 V5 無關："
            "V5 以 `git archive` 取 `ad6eae48` 版本的 `app/` 執行，沒有用到 HEAD 的這個檔案。",
            "- 事後修改紀錄：(1) 第一次執行後只修了 V8 的附屬診斷欄位（`v1_assertion_also_stops_leaky_run` 原本選到洩漏因子本身不可用的日子，等於沒測到）並加上本附註；"
            "閘門條件、P1、判定程式都沒有改，兩次的 `result.json` 逐欄比對只差該診斷欄位、時間戳、腳本雜湊與執行秒數。"
            "(2) 依 RC-2075 把範本抽成 `summary_templates.json`、補 RC-2070～RC-2072 句型，並只從既有 `result.json` 重新渲染本檔（沒有重新計算）；"
            "依 RC-2076 把本附註的 S1 區間改為向外捨入。"]
    return out


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "main":
        main(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    elif mode == "v5":
        run_v5(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    elif mode == "render":
        # render <out_dir> none | render <out_dir> reviewed <已|未> <n>
        install_guard()
        od = Path(sys.argv[2])
        qa_arg = None if sys.argv[3] == "none" else {"rerun": sys.argv[4], "n": int(sys.argv[5])}
        res_ = json.loads((od / "result.json").read_text(encoding="utf-8"))
        if res_["gates"]["all_passed"]:
            write_summary(od, res_, qa_arg)
        else:
            write_summary_void(od, res_["verdict"]["failed_gates"], qa_arg)
        stamp_manifest(od, qa_arg, "render-only from existing result.json (no recomputation)")
        print("rendered", od / "summary.md")
    else:
        raise SystemExit("mode must be main, v5 or render")
