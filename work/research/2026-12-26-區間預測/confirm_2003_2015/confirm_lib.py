"""Pre-declared confirmation of method B (EWMA + empirical quantiles), TAIEX 2003-2015.

Pure functions: strict monthly-file reader, scoring window, gates G1-G6, verdict.
Forecasts and scores are reused unchanged from ``range_lib.py`` and
``run_range_eval.py``; their digests are pinned below. Nothing is ever filled in:
every data defect ends in ``undecidable`` and no score is computed.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import range_lib as rl  # noqa: E402
import run_range_eval as base  # noqa: E402

PINNED = {
    "range_lib.py": "13020f98a13f6a1a6acd2f8b31d3b7cea4d994ba1a6fec42216529d54155ee52",
    "run_range_eval.py": "6bdd1f9d35c4fbd6a42c592fbb9ad58bb59cdcf6e02e4990158eb2f4c0a846db",
}
H, NOMINAL = 5, 0.80
BLOCK_MAIN, BLOCK_SENS = 20, 60  # sensitivity block is reported, never gated
MAX_GAP_DAYS = 20
MIN_ROWS_PER_MONTH, MIN_ROWS_PER_YEAR = 10, 235
FIELDS = ["日期", "開盤指數", "最高指數", "最低指數", "收盤指數"]
_DATE = re.compile(r"\s*(\d{2,3})/(\d{2})/(\d{2})\s*")
_PRICE = re.compile(r"\d{1,3}(,\d{3})*(\.\d+)?|\d+(\.\d+)?")


@dataclass(frozen=True)
class Window:
    first_month: str = "199901"
    last_month: str = "201512"
    first_origin: str = "2003-01-01"
    last_due: str = "2015-12-31"
    latest_last_row: str = "2015-12-28"  # the last row must not be older than this

    @property
    def months(self) -> list[str]:
        return [p.strftime("%Y%m") for p in pd.period_range(
            pd.Period(self.first_month, "M"), pd.Period(self.last_month, "M"), freq="M")]

    @property
    def years(self) -> list[int]:
        return list(range(int(self.first_origin[:4]), int(self.last_due[:4]) + 1))


CONFIRM = Window()


def pinned_ok() -> bool:
    return all(hashlib.sha256((HERE.parent / n).read_bytes()).hexdigest() == d
               for n, d in PINNED.items())


def limit(day: pd.Timestamp) -> float:
    """Largest believable |daily log return|: 7% price limit, 10% from 2015-06-01."""
    return 0.075 if day < pd.Timestamp("2015-06-01") else 0.110


def load(raw: Path, w: Window = CONFIRM) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Closes from the monthly files of ``w`` and a report WITHOUT any return figure.

    ``report["problems"]`` non-empty means the confirmation is undecidable.
    """
    problems: list[str] = []
    identical_dups: list[str] = []
    rows: dict[pd.Timestamp, tuple[str, ...]] = {}
    digest = hashlib.sha256()
    found = 0
    for ym in w.months:
        path = raw / f"{ym}.json"
        if not path.is_file():
            problems.append(f"{ym}: file missing")
            continue
        found += 1
        blob = path.read_bytes()
        digest.update(hashlib.sha256(blob).digest())
        try:
            doc = json.loads(blob)
            if doc["stat"] != "OK":
                raise ValueError("stat is not OK")
            if doc["date"] != f"{ym}01" or doc["fields"] != FIELDS:
                raise ValueError("date or fields header differs from the known format")
            if doc["total"] != len(doc["data"]) or len(doc["data"]) < MIN_ROWS_PER_MONTH:
                raise ValueError("row count differs from total, or too few rows")
            for r in doc["data"]:
                m = _DATE.fullmatch(r[0])
                px = tuple(x.strip() for x in r[1:])
                if m is None or len(px) != 4 or not all(_PRICE.fullmatch(x) for x in px):
                    raise ValueError(f"unreadable row {r[0]!r}")
                day = pd.Timestamp(int(m[1]) + 1911, int(m[2]), int(m[3]))
                if day.strftime("%Y%m") != ym:
                    raise ValueError(f"row {r[0]!r} belongs to another month")
                if day in rows:
                    if rows[day] != px:
                        raise ValueError(f"conflicting duplicate {day.date()}")
                    identical_dups.append(str(day.date()))
                rows[day] = px
        except (KeyError, ValueError, TypeError, AttributeError, IndexError) as e:
            problems.append(f"{ym}: {type(e).__name__}: {e}")
    lo, hi = f"{w.first_month}.json", f"{w.last_month}.json"
    odd = [p.name for p in sorted(raw.iterdir())
           if not re.fullmatch(r"\d{6}\.json", p.name) and p.name[:1].isdigit()
           and lo[:4] <= p.name[:4] <= hi[:4]] if raw.is_dir() else ["directory missing"]
    problems += [f"unexpected file name {n}" for n in odd]

    df = pd.DataFrame({"date": pd.DatetimeIndex(sorted(rows))})
    df["close"] = [float(rows[d][3].replace(",", "")) for d in df["date"]]
    df = df[df["date"] <= pd.Timestamp(w.last_due)].reset_index(drop=True)
    max_gap = None
    if len(df) > 1:
        gap = df["date"].diff().dt.days
        max_gap = int(gap.max())
        problems += [f"calendar gap above {MAX_GAP_DAYS} days before {d.date()}"
                     for d in df.loc[gap > MAX_GAP_DAYS, "date"]]
        if (df["close"] > 0).all():
            jump = np.log(df["close"]).diff().abs()
            problems += [f"daily move beyond the price limit on {d.date()}"
                         for d, x in zip(df["date"], jump, strict=True) if x > limit(d)]
        else:
            problems.append("non-positive close")
        if df["date"].iloc[-1] < pd.Timestamp(w.latest_last_row):
            problems.append("last row is too early")
        per_year = df["date"].dt.year.value_counts()
        problems += [f"{y}: only {int(per_year.get(y, 0))} trading days" for y in w.years
                     if per_year.get(y, 0) < MIN_ROWS_PER_YEAR]
    report = {
        "months_expected": len(w.months), "months_found": found, "rows": len(df),
        "first": str(df["date"].iloc[0].date()) if len(df) else None,
        "last": str(df["date"].iloc[-1].date()) if len(df) else None,
        "rows_by_year": {int(k): int(v) for k, v in
                         df["date"].dt.year.value_counts().sort_index().items()} if len(df) else {},
        "max_calendar_gap_days": max_gap, "identical_duplicates": identical_dups,
        "combined_sha256": digest.hexdigest(), "problems": problems,
    }
    return df, report


def score(df: pd.DataFrame, w: Window = CONFIRM) -> pd.DataFrame:
    """Rows from the first origin on; phase 0 starts at row 0. Raises if any is missing."""
    r = base.index_logret(df)
    d = base.evaluate(df["date"], r, H, NOMINAL)
    first = int((df["date"] >= pd.Timestamp(w.first_origin)).to_numpy().argmax())
    expected = list(range(first, len(df) - H))
    d = d[d["t"] >= first].reset_index(drop=True)
    if d["t"].tolist() != expected:
        raise RuntimeError("some origins could not be scored")
    if d["due"].max() > pd.Timestamp(w.last_due):
        raise RuntimeError("an outcome falls after the end of the window")
    return d


def lookahead_ok(df: pd.DataFrame, d: pd.DataFrame, n: int = 60) -> dict[str, Any]:
    """L1 truncate-and-recompute and L2 scramble-the-future; carries no score."""
    rng = np.random.default_rng(base.SEED)
    probs = np.array([0.1, 0.9])
    r = base.index_logret(df)
    m1 = m2 = 0.0
    for i in np.sort(rng.choice(len(d), min(n, len(d)), replace=False)):
        t = int(d["t"].iloc[i])
        cut = base.index_logret(df.iloc[: t + 1].reset_index(drop=True))
        noisy = r.copy()
        noisy[t + 1:] = rng.normal(0, 0.05, len(r) - t - 1)
        a = rl.forecast_at(cut, t, H, probs)
        b = rl.forecast_at(noisy, t, H, probs, rl.ewma_sigma(noisy))
        for m in rl.METHODS:
            ref = d.loc[i, [f"lo_{m}", f"hi_{m}"]].to_numpy(float) / 100
            m1 = max(m1, float(np.abs(a[m] - ref).max()))
            m2 = max(m2, float(np.abs(b[m] - ref).max()))
    return {"n": n, "L1_max_abs_diff": m1, "L2_max_abs_diff": m2,
            "pass": m1 <= 1e-12 and m2 <= 1e-12}


def gates(s: dict[str, Any], years: list[int]) -> dict[str, bool]:
    """G1-G6 for B only. Bounds are inclusive and values are not rounded first."""
    b = s["B"]
    lo, hi = b[f"coverage_ci_b{BLOCK_MAIN}"]
    by = b["coverage_by_year"]
    return {
        "G1": 0.75 <= b["coverage"] <= 0.85,
        "G2": b["phase0"]["kupiec_p"] >= 0.05 and lo <= NOMINAL <= hi,
        "G3": b["winkler_rel_C"] <= 0,
        "G4": 0.70 <= b["coverage_high_vol"] <= 0.90,
        "G5": sorted(by) == years and all(0.65 <= v <= 0.95 for v in by.values()),
        "G6": 0.05 <= b["miss_low"] <= 0.15 and 0.05 <= b["miss_high"] <= 0.15,
    }


def verdict(g: dict[str, bool]) -> str:
    return "history_not_rejected" if all(g.values()) else "failed"


def run(df: pd.DataFrame, w: Window = CONFIRM) -> tuple[dict[str, Any], pd.DataFrame]:
    """Everything after the data check. The caller must have an empty problem list."""
    d = score(df, w)
    la = lookahead_ok(df, d)
    if not la["pass"]:
        raise RuntimeError(f"look-ahead check failed: {la}")
    s = base.summarise(d, H, NOMINAL, (BLOCK_MAIN, BLOCK_SENS))
    g = gates(s, w.years)
    for m in rl.METHODS:
        s[m]["share_interval_all_one_side"] = float(
            ((d[f"lo_{m}"] > 0) | (d[f"hi_{m}"] < 0)).mean())
    ci = s["B"][f"winkler_rel_C_ci_b{BLOCK_MAIN}"]
    doc = {
        "verdict": verdict(g), "gates_B": g,
        "score_clearly_better_than_C": bool(ci[1] < 0),
        "lookahead": la, "results": s,
        "index_background_price_only": base.instrument_stats(
            df["date"], base.index_logret(df), w.first_origin, w.last_due),
    }
    assert math.isfinite(s["B"]["winkler"])
    return doc, d
