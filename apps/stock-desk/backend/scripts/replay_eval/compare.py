"""Analysis layer: strategies, conditional returns, A/B comparison, verdict.

Input is only "daily cards + return series" (tech-architect review): this
module does not know which product version produced a card, and never imports
``app`` (constraint C2).

Everything is ported from the Phase 0 prototype with the arithmetic unchanged:

* follow-card strategy (spec 1.4.3), standard fields, Buy & Hold;
* conditional forward returns (1.4.2);
* P1 = paired circular block bootstrap of ``Delta(d) = r_B(d) - r_A(d)``
  annualised as ``252 * mean * 100`` percentage points / year (2.5), envelope
  of the block lengths (R1-2 item 1), divergence episodes (R1-3);
* S1 / S3 / S4 descriptions; endpoint readings (R2-1);
* the pre-registered verdict (2.6 as closed by R1-2, R1-3 and R2-3).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from scripts.replay_eval import stats
from scripts.replay_eval.factors import Event

DEFENSIVE = frozenset({"reduce", "stop_loss", "take_profit"})
ACTIONS = ("add", "hold", "reduce", "take_profit", "stop_loss", "insufficient_data")
#: 252 trading days x 100 (fraction -> percentage points).
PP_PER_YEAR = 25200
IMPROVE = frozenset({"improve", "improve_small"})
#: Spec 2.4: a symbol with less than this many calendar days of cards is
#: described only and stays out of the pooled verdict ("2 years of cards").
MIN_CARD_SPAN_DAYS = 730


@dataclass(frozen=True)
class Params:
    """Pre-registered parameters (spec 1.3 / 2.5 / 2.6 / R1-3 / R2-1 / R2-2)."""

    horizons: tuple[int, ...] = (5, 20, 60)
    lags: tuple[int, ...] = (1, 2)
    slippages_bps: tuple[float, ...] = (0.0, 10.0)
    blocks: tuple[int, ...] = (20, 60, 120)
    reps: int = 4000
    seed: int = 20261216
    delta_pp: float = 1.0
    min_episodes: int = 10
    episode_merge_gap: int = 20
    post_ex_window: int = 60
    post_freeze_n_min: int = 252
    fee: float = 0.001425
    tax: float = 0.001
    v2_samples: int = 60
    v3_cutoffs: int = 3
    v6_samples: int = 60
    #: Spec 2.4: symbols with fewer calendar days of cards are described only.
    min_card_span_days: int = MIN_CARD_SPAN_DAYS

    def manifest(self) -> dict[str, Any]:
        return {
            "seed": self.seed,
            "reps": self.reps,
            "blocks": list(self.blocks),
            "horizons": list(self.horizons),
            "lags": list(self.lags),
            "delta_pp": self.delta_pp,
            "min_episodes": self.min_episodes,
            "episode_merge_gap": self.episode_merge_gap,
            "post_ex_window": self.post_ex_window,
            "post_freeze_n_min": self.post_freeze_n_min,
            "v2_samples": self.v2_samples,
            "v3_cutoffs": self.v3_cutoffs,
            "v6_samples": self.v6_samples,
            "min_card_span_days": self.min_card_span_days,
            "annualisation_days": stats.TRADING_DAYS,
            "risk_free": 0.0,
            "cash_return": 0.0,
        }


# --------------------------------------------------------------------------- strategy
def follow_card(
    actions: pd.Series, ret: pd.Series, lag: int, slip_bps: float, fee: float, tax: float
) -> tuple[pd.Series, pd.Series]:
    """``add`` -> in, defensive -> out, ``hold`` / ``insufficient_data`` -> keep.

    Starts flat; ``lag`` 1 = trade at the signal day's close, 2 = next day's
    close, 0 = the V4 placebo. Returns ``(net daily return, exposure)``.
    """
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
    cost = (ch > 0) * (fee + slip) + (ch < 0) * (fee + tax + slip)
    return (exp * r - cost).iloc[1:], exp.iloc[1:]


def strat_block(s: pd.Series, exp: pd.Series, gross: pd.Series) -> dict[str, Any]:
    """Standard fields of one follow-card run (incl. time in market, turnover)."""
    m = stats.metrics(s)
    m.update(stats.round_trips(exp, gross.reindex(exp.index)))
    m["time_in_market"] = float(exp.mean())
    m["switches"] = int(exp.diff().abs().fillna(0).sum())
    m["turnover_per_year"] = m["switches"] / (len(s) / float(stats.TRADING_DAYS))
    return m


SeriesKey = tuple[str, int, float, str]


def strategies(
    cards: Mapping[str, pd.DataFrame],
    legs: Mapping[str, pd.Series],
    p: Params,
) -> tuple[dict[str, Any], dict[SeriesKey, tuple[pd.Series, pd.Series]]]:
    """Follow-card blocks per variant x lag x slippage x leg (plus placebo lag 0)."""
    strat: dict[str, Any] = {}
    series: dict[SeriesKey, tuple[pd.Series, pd.Series]] = {}
    for v, c in cards.items():
        strat[v] = {}
        for lag in (*p.lags, 0):
            lname = "PLACEBO_lag0" if lag == 0 else f"lag{lag}"
            strat[v][lname] = {}
            for slip in p.slippages_bps if lag else (0.0,):
                blk = {}
                for leg, r in legs.items():
                    s, e = follow_card(c["action"], r, lag, slip, p.fee, p.tax)
                    blk[leg] = strat_block(s, e, r)
                    series[(v, lag, slip, leg)] = (s, e)
                strat[v][lname][f"slip{int(slip)}"] = blk
    return strat, series


# --------------------------------------------------------------------------- conditional
def conditional(cards: pd.DataFrame, idx_series: pd.Series, p: Params) -> dict[str, Any]:
    """Conditional forward returns per action (spec 1.4.2)."""
    out: dict[str, Any] = {}
    for h in p.horizons:
        fwd = (idx_series.shift(-h) / idx_series - 1).reindex(cards.index)
        ok = fwd.notna()
        f = fwd[ok].to_numpy()
        acts = cards.loc[ok, "action"].to_numpy()
        per = {}
        for a in ACTIONS:
            m = acts == a
            if not m.any():
                continue
            kept = stats.nonoverlap(np.where(m)[0], h)
            k = int((f[kept] > 0).sum())
            per[a] = {
                "n_days": int(m.sum()),
                "mean": float(f[m].mean()),
                "median": float(np.median(f[m])),
                "up_rate": float((f[m] > 0).mean()),
                "nonoverlap_n": len(kept),
                "nonoverlap_up_rate": k / len(kept),
                "nonoverlap_wilson95": list(stats.wilson(k, len(kept))),
            }
        add_m, def_m = acts == "add", np.isin(acts, list(DEFENSIVE))
        up = (f > 0).astype(float)
        blocks = sorted({max(2 * h, 20), 60, 120})
        out[f"h{h}"] = {
            "note": "daily cards overlap heavily; n_days is not an independent sample size",
            "unconditional_mean": float(f.mean()),
            "unconditional_up_rate": float(up.mean()),
            "n": int(len(f)),
            "by_action": per,
            "add_minus_defensive_mean": {
                f"block{b}": stats.group_diff_boot(f, add_m, def_m, b, p.reps, p.seed)
                for b in blocks
            },
            "add_minus_defensive_up_rate": {
                f"block{b}": stats.group_diff_boot(up, add_m, def_m, b, p.reps, p.seed)
                for b in blocks
            },
        }
    return out


# --------------------------------------------------------------------------- P1
def episodes(expa: pd.Series, expb: pd.Series, merge_gap: int) -> list[list[str]]:
    """Divergence episodes: runs of ``exp_A != exp_B``, merged when < ``merge_gap`` apart."""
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
        if merged and r[0] - merged[-1][1] - 1 < merge_gap:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))
    return [[str(idx[a].date()), str(idx[b].date())] for a, b in merged]


def classify_lag(lo: float, hi: float, delta: float = 1.0) -> str:
    """One execution lag's class from its 95% interval (R1-2 item 2, in order)."""
    if lo > 0 and hi < delta:
        return "improve_small"
    if lo > 0:
        return "improve"
    if hi < 0:
        return "worse"
    if -delta <= lo and hi <= delta:
        return "equivalent"
    return "undetermined"


def combine(c1: str, c2: str) -> str:
    """Combine the two lags' classes (R1-2 item 3, R2-3 item 1)."""
    if c1 in IMPROVE and c2 in IMPROVE:
        return "improve_small" if c1 == c2 == "improve_small" else "improve"
    if c1 == c2 and c1 in {"worse", "equivalent"}:
        return c1
    return "undetermined"


def p1_for_delta(delta: np.ndarray[Any, Any], p: Params) -> dict[str, Any]:
    """Point, per-block intervals, envelope and classes of one Delta series."""
    per_block = {}
    for b in p.blocks:
        _pt, lo, hi = stats.bootstrap_mean(delta, b, p.reps, p.seed)
        per_block[f"block{b}"] = [lo * PP_PER_YEAR, hi * PP_PER_YEAR]
    short = [k for k, x in per_block.items() if math.isnan(x[0]) or math.isnan(x[1])]
    if short:
        # qa M3: no envelope from a block too long for the sample.
        env = [float("nan"), float("nan")]
    else:
        env = [min(x[0] for x in per_block.values()), max(x[1] for x in per_block.values())]
    out: dict[str, Any] = {
        "point_pp_per_year": float(delta.mean() * PP_PER_YEAR),
        "ci95_by_block": per_block,
        "ci95_envelope": env,
        "class_by_block": {k: classify_lag(x[0], x[1], p.delta_pp) for k, x in per_block.items()},
        "class_envelope": classify_lag(env[0], env[1], p.delta_pp),
    }
    if short:
        out["insufficient_sample"] = {
            "days": int(len(delta)),
            "blocks_without_interval": short,
            "note": "block length >= n/2 (n < 2 x block): no interval is produced",
        }
    return out


def p1(
    series: Mapping[SeriesKey, tuple[pd.Series, pd.Series]],
    p: Params,
    a: str = "A",
    b: str = "B",
) -> dict[str, Any]:
    """Primary metric P1 per execution lag (spec 2.5, R1-3 item 4, R1-4 item 1)."""
    out: dict[str, Any] = {}
    for lag in p.lags:
        s_a, e_a = series[(a, lag, 0.0, "tr")]
        s_b, e_b = series[(b, lag, 0.0, "tr")]
        delta = (s_b - s_a).to_numpy()
        eps = episodes(e_a, e_b, p.episode_merge_gap)
        a_arr, b_arr = s_a.to_numpy(), s_b.to_numpy()
        out[f"lag{lag}"] = {
            **p1_for_delta(delta, p),
            "divergent_days": int((e_a != e_b).sum()),
            "divergence_episodes": len(eps),
            "episodes": eps,
            "delta_identically_zero": bool(np.all(delta == 0)),
            "time_in_market": {
                "A": float(e_a.mean()),
                "B": float(e_b.mean()),
                "B_minus_A": float(e_b.mean() - e_a.mean()),
            },
            "sharpe_diff": {
                f"block{bl}": stats.paired_stat(a_arr, b_arr, stats.sharpe, bl, p.reps, p.seed)
                for bl in p.blocks
            },
            "mdd_diff": {
                f"block{bl}": stats.paired_stat(a_arr, b_arr, stats.mdd, bl, p.reps, p.seed)
                for bl in p.blocks
            },
            "point_excluding_last_60_days_pp": (
                float(delta[:-60].mean() * PP_PER_YEAR) if len(delta) > 60 else None
            ),
        }
    return out


def delta_series(series: Mapping[SeriesKey, tuple[pd.Series, pd.Series]], lag: int) -> pd.Series:
    s_a, _ = series[("A", lag, 0.0, "tr")]
    s_b, _ = series[("B", lag, 0.0, "tr")]
    return s_b - s_a


def pooled_p1(
    deltas: Mapping[str, Mapping[int, pd.Series]],
    per_symbol_p1: Mapping[str, Mapping[str, Any]],
    p: Params,
) -> dict[str, Any]:
    """Spec 1.6 item 5: equal-weight Delta over the common dates, paired by date."""
    symbols = list(deltas)
    if len(symbols) == 1:
        only = symbols[0]
        return {
            "symbols": symbols,
            # RC-2127: one symbol is not a pooled result; nothing is combined here
            "note": "single eligible symbol: P1 is that symbol's own P1 (nothing combined)",
            "P1": per_symbol_p1[only],
        }
    out: dict[str, Any] = {"symbols": symbols, "P1": {}}
    for lag in p.lags:
        frame = pd.concat({s: deltas[s][lag] for s in symbols}, axis=1).dropna()
        pooled = frame.mean(axis=1).to_numpy()
        out["P1"][f"lag{lag}"] = {
            **p1_for_delta(pooled, p),
            "common_days": int(len(frame)),
            "first_common_day": str(frame.index[0].date()) if len(frame) else None,
            "last_common_day": str(frame.index[-1].date()) if len(frame) else None,
            "divergence_episodes": sum(
                per_symbol_p1[s][f"lag{lag}"]["divergence_episodes"] for s in symbols
            ),
            # RC-2086 {D}: summed over the same symbols as {N} (spec revision 3 R3-2)
            "divergent_days": sum(per_symbol_p1[s][f"lag{lag}"]["divergent_days"] for s in symbols),
            "delta_identically_zero": bool(np.all(pooled == 0)),
        }
    return out


# --------------------------------------------------------------------------- S3 / S4 / S1
def disagreement(
    c_a: pd.DataFrame, c_b: pd.DataFrame, tr_idx: pd.Series, p: Params
) -> dict[str, Any]:
    """S3: days the two cards differ, classified and followed forward (1.6 item 3)."""
    diffmask = c_a["action"] != c_b["action"]
    d_a, d_b = c_a["action"].isin(DEFENSIVE), c_b["action"].isin(DEFENSIVE)
    classes = {
        "A_def_B_not": diffmask & d_a & ~d_b,
        "A_not_B_def": diffmask & ~d_a & d_b,
        "other": diffmask & ~((d_a & ~d_b) | (~d_a & d_b)),
    }
    pairs = c_a.loc[diffmask, "action"].str.cat(c_b.loc[diffmask, "action"], sep="->")
    s3: dict[str, Any] = {
        "days_differ": int(diffmask.sum()),
        "dates": [str(d.date()) for d in c_a.index[diffmask]],
        "pairs": pairs.value_counts().to_dict(),
    }
    for name, m in classes.items():
        s3[name] = {"days": int(m.sum())}
        for h in p.horizons:
            fwd = (tr_idx.shift(-h) / tr_idx - 1).reindex(c_a.index)
            ok = fwd.notna()
            uncond = fwd[ok]
            mm = (m & ok).to_numpy()
            f = fwd.to_numpy()
            kept = stats.nonoverlap(np.where(mm)[0], h)
            k = int((f[kept] > 0).sum())
            s3[name][f"h{h}"] = {
                "n_days": int(mm.sum()),
                "mean": float(np.nanmean(f[mm])) if mm.any() else None,
                "up_rate": float((f[mm] > 0).mean()) if mm.any() else None,
                "nonoverlap_n": len(kept),
                "nonoverlap_wilson95": list(stats.wilson(k, len(kept))) if kept else None,
                "unconditional_mean": float(uncond.mean()),
                "unconditional_up_rate": float((uncond > 0).mean()),
            }
    s3["nonoverlap_n_h20"] = len(stats.nonoverlap(np.where(diffmask.to_numpy())[0], 20))
    return s3


def mechanism(
    c_a: pd.DataFrame, c_b: pd.DataFrame, events: Sequence[Event], st: pd.DataFrame, p: Params
) -> dict[str, Any]:
    """S4: defensive share within ``post_ex_window`` days after usable ex-dates."""
    d_a, d_b = c_a["action"].isin(DEFENSIVE), c_b["action"].isin(DEFENSIVE)
    st_pos = {d: i for i, d in enumerate(st["date"])}
    post_ex = pd.Series(False, index=c_a.index)
    for e in events:
        if e.kind == "div" and e.usable:
            p0 = st_pos[e.date]
            win = set(st["date"].iloc[p0 : p0 + p.post_ex_window])
            post_ex |= c_a.index.isin(list(win))
    s4: dict[str, Any] = {
        "post_ex_window_trading_days": p.post_ex_window,
        "card_days_in_window": int(post_ex.sum()),
        "defensive_share": {
            "A_in": float(d_a[post_ex].mean()),
            "B_in": float(d_b[post_ex].mean()),
            "A_out": float(d_a[~post_ex].mean()),
            "B_out": float(d_b[~post_ex].mean()),
        },
    }
    for v, c in (("A", c_a), ("B", c_b)):
        s4[f"rule_hits_{v}"] = rule_hits(c)
    rule_flip: dict[str, int] = {}
    ra = c_a["rules"].fillna("").str.split(",")
    rb = c_b["rules"].fillna("").str.split(",")
    for d in c_a.index:
        for r in set(filter(None, ra.loc[d])) ^ set(filter(None, rb.loc[d])):
            rule_flip[r] = rule_flip.get(r, 0) + 1
    s4["rule_flip_days"] = dict(sorted(rule_flip.items(), key=lambda kv: -kv[1]))
    s4["direction_reversed"] = bool(s4["defensive_share"]["B_in"] > s4["defensive_share"]["A_in"])
    return s4


def rule_hits(c: pd.DataFrame) -> dict[str, int]:
    hits: dict[str, int] = {}
    for rs in c["rules"].fillna(""):
        for r in filter(None, rs.split(",")):
            hits[r] = hits.get(r, 0) + 1
    return hits


def discrimination(
    c_a: pd.DataFrame, c_b: pd.DataFrame, tr_idx: pd.Series, p: Params
) -> dict[str, Any]:
    """S1: paired ``[add - defensive]_B - [add - defensive]_A`` (mean and up rate)."""
    s1: dict[str, Any] = {}
    for h in p.horizons:
        fwd = (tr_idx.shift(-h) / tr_idx - 1).reindex(c_a.index)
        ok = fwd.notna().to_numpy()
        f = fwd.to_numpy()[ok]
        up = (f > 0).astype(float)
        a_a, a_b = c_a["action"].to_numpy()[ok], c_b["action"].to_numpy()[ok]
        masks = (
            a_a == "add",
            np.isin(a_a, list(DEFENSIVE)),
            a_b == "add",
            np.isin(a_b, list(DEFENSIVE)),
        )
        s1[f"h{h}"] = {
            "mean_diff": {
                f"block{b}": stats.paired_group_diff_boot(f, *masks, b, p.reps, p.seed)
                for b in p.blocks
            },
            "up_rate_diff": {
                f"block{b}": stats.paired_group_diff_boot(up, *masks, b, p.reps, p.seed)
                for b in p.blocks
            },
        }
    return s1


# --------------------------------------------------------------------------- per variant
def per_variant(
    v: str,
    c: pd.DataFrame,
    series: Mapping[SeriesKey, tuple[pd.Series, pd.Series]],
    strat: Mapping[str, Any],
    tr_idx: pd.Series,
    px_idx: pd.Series,
    bh_tr_ret: pd.Series,
    freeze_date: pd.Timestamp,
    mid: pd.Timestamp,
    p: Params,
) -> dict[str, Any]:
    """S2 / S5: one variant's full report (segments, yearly table, conditional)."""
    segs: dict[str, Any] = {}
    bounds = {
        "pre_freeze": (None, freeze_date),
        "post_freeze": (freeze_date + pd.Timedelta(days=1), None),
        "first_half": (None, mid),
        "second_half": (mid, None),
    }
    for sname, (a, b) in bounds.items():
        segs[sname] = {}
        for lag in p.lags:
            s, e = series[(v, lag, 0.0, "tr")]
            ss, ee = s.loc[a:b], e.loc[a:b]
            if len(ss) < 2:
                continue
            m = stats.metrics(ss)
            m["time_in_market"] = float(ee.mean())
            segs[sname][f"lag{lag}"] = m
        bb = bh_tr_ret.loc[a:b]
        segs[sname]["buy_and_hold_tr"] = stats.metrics(bb) if len(bb) > 1 else None
        segs[sname]["trading_days"] = int(len(bb))
    yearly = []
    lag_series = {lag: series[(v, lag, 0.0, "tr")][0] for lag in p.lags}
    years: Any = pd.DatetimeIndex(bh_tr_ret.index).year
    for y, g in bh_tr_ret.groupby(years):
        row: dict[str, Any] = {
            "year": int(y),
            "days": int(len(g)),
            "bh_tr": float((1 + g).prod() - 1),  # type: ignore[operator, arg-type]
        }
        for lag, s in lag_series.items():
            row[f"lag{lag}"] = float((1 + s.loc[g.index]).prod() - 1)  # type: ignore[operator, arg-type]
        yearly.append(row)
    stop_rule = c[c["rules"].fillna("").str.contains("deep_drawdown_stop")]
    return {
        "cards": int(len(c)),
        "first_card": str(c.index[0].date()),
        "last_card": str(c.index[-1].date()),
        "action_share": c["action"].value_counts(normalize=True).round(6).to_dict(),
        "conditional_tr": conditional(c, tr_idx, p),
        "conditional_price": conditional(c, px_idx, p),
        "follow_card": strat[v],
        "segments": segs,
        "yearly": yearly,
        "years_beating_bh": {
            f"lag{lag}": sum(1 for r in yearly if r[f"lag{lag}"] > r["bh_tr"]) for lag in p.lags
        },
        "years_total": len(yearly),
        "deep_drawdown_stop_hit_days": int(len(stop_rule)),
        "deep_drawdown_stop_final_actions": stop_rule["action"].value_counts().to_dict(),
    }


def endpoint(
    tr_idx: pd.Series, bh_tr_ret: pd.Series, p1_block: Mapping[str, Any]
) -> dict[str, Any]:
    """R2-1: endpoint readings and the mechanical sharp-drop / sharp-rise trigger."""
    r60 = float(tr_idx.iloc[-1] / tr_idx.iloc[-61] - 1)
    dd120 = float(tr_idx.iloc[-1] / tr_idx.iloc[-120:].max() - 1)
    if dd120 <= -0.15 or r60 <= -0.10:
        state: str | None = "sharp_drop"
    elif r60 >= 0.10:
        state = "sharp_rise"
    else:
        state = None
    return {
        "r60": r60,
        "dd120": dd120,
        "triggered": state,
        "bh_tr_cagr_excluding_last_60": (
            stats.metrics(bh_tr_ret.dropna().iloc[:-60])["cagr"]
            if len(bh_tr_ret.dropna()) > 61
            else None
        ),
        "p1_point_excluding_last_60_pp": {
            k: v["point_excluding_last_60_days_pp"] for k, v in p1_block.items()
        },
    }


def card_span_days(first_card: str, last_card: str) -> int:
    return int((pd.Timestamp(last_card) - pd.Timestamp(first_card)).days)


# --------------------------------------------------------------------------- verdict
@dataclass
class VerdictInputs:
    """Everything the pre-registered decision needs, already reduced."""

    gates_passed: bool
    failed_gates: list[str]
    provisional: bool
    phase: int | None
    lag_classes: dict[str, str]
    identical_cards: bool
    direction_reversed: bool
    direction_reversed_checked: bool
    delta_identically_zero: bool
    min_episodes_found: int
    points_by_symbol: dict[str, dict[str, float]]
    s1_point: float | None
    eligible_symbols: list[str] = field(default_factory=list)
    #: qa M3: some block was too long for the sample, so no envelope exists.
    insufficient_sample: bool = False


def decide(vi: VerdictInputs, p: Params) -> dict[str, Any]:
    """Spec 2.6 closed by R1-2 item 6: gates -> premises -> classify -> combine -> guards."""
    v: dict[str, Any] = {
        "provisional": vi.provisional,
        "descriptive_only": vi.provisional,
    }
    if vi.phase is not None:
        v["phase"] = vi.phase
    if not vi.gates_passed:
        v.update({"category": None, "void": True, "failed_gates": vi.failed_gates})
        return v
    v["per_lag"] = dict(vi.lag_classes)
    v["reasons"] = []
    if not vi.eligible_symbols:
        v["category"] = None
        # RC-2127: the reason may be the card span or the official factors;
        # pooled.exclusion_reasons lists it per symbol.
        v["withheld"] = (
            "no symbol is eligible for the pooled verdict (see pooled.exclusion_reasons)"
        )
    elif vi.identical_cards:
        v["category"] = "identical_cards"
    elif vi.direction_reversed and not vi.direction_reversed_checked:
        v["category"] = None
        v["withheld"] = "direction_reversed: check code before any category"
    elif vi.delta_identically_zero:
        v["category"] = "identical_positions"
    elif vi.insufficient_sample:
        v["category"] = None
        v["withheld"] = "insufficient_sample: a block length is >= n/2, no interval"
    else:
        lag_keys = list(vi.lag_classes)
        classes = [vi.lag_classes[k] for k in lag_keys]
        comb = classes[0]
        for c in classes[1:]:
            comb = combine(comb, c)
        v["combined_before_guards"] = comb
        cat = comb
        pts = [pt for by_lag in vi.points_by_symbol.values() for pt in by_lag.values()]
        if comb in IMPROVE and pts and min(pts) < -p.delta_pp:
            cat = "undetermined"
            v["reasons"].append("reason3_symbol_guard_improve")
            v["guard_symbols"] = sorted(
                s for s, by in vi.points_by_symbol.items() if min(by.values()) < -p.delta_pp
            )
        if comb == "worse" and pts and max(pts) > p.delta_pp:
            cat = "undetermined"
            v["reasons"].append("guard_worse_symmetric")
            v["guard_symbols"] = sorted(
                s for s, by in vi.points_by_symbol.items() if max(by.values()) > p.delta_pp
            )
        if any(c == "undetermined" for c in classes):
            v["reasons"].append("reason1_interval_spans_0_and_beyond_delta")
        if len(set(classes)) > 1 and comb == "undetermined":
            v["reasons"].append("reason2_lags_disagree")
        if vi.min_episodes_found < p.min_episodes:
            cat = "undetermined"
            v["reasons"].append(f"sparse_divergence_episodes_lt_{p.min_episodes}")
        v["category"] = cat
        if vi.s1_point is not None:
            v["s1_h20_point_negative"] = bool(vi.s1_point < 0)
    # Spec revision 4 R4-1 (RC-2103): once the gates pass and some symbol is
    # eligible, a reversed direction that was checked is disclosed whatever the
    # category (identical positions and insufficient sample included).
    if vi.eligible_symbols and vi.direction_reversed and vi.direction_reversed_checked:
        v["direction_reversed_checked_no_error"] = True
    v["min_divergence_episodes"] = vi.min_episodes_found
    return v
