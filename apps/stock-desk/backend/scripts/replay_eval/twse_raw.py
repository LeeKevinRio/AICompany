"""Parse the cached TWSE monthly JSON files (STOCK_DAY and the TAIEX index).

Rewritten from the research loader ``twse_load.py`` (spec 3.2), fixing its two
defects for individual stocks and ETFs (spec 2.3):

1. On ex-dividend days STOCK_DAY prints the change column as ``X0.00`` ("not
   compared"), so ``close - change`` is *not* the reference price there. This
   module keeps the ``X`` flag and the ``**`` split note as columns and derives
   no factor at all; ``factors.py`` does that, on the contiguous span only.
2. The longest contiguous span is selected *before* any factor is computed, so
   the first row of the span can never carry a cross-gap factor.

Prices are kept both as the exchange's literal strings (``open_s`` ...
``close_s``, for exact ``Decimal`` arithmetic) and as floats. Nothing is
interpolated: a day missing from the official pages is simply absent.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

#: Calendar-day gap that breaks the span (spec 1.3; mechanical, not hand-picked).
MAX_GAP_DAYS = 20

_CHANGE = re.compile(r"^\s*(X)?\s*([+-])?\s*([0-9,.]+)\s*$")
_PRICE = re.compile(r"[0-9.]+")
_HTML_FRAGMENTS = ("<p style= color:red>", "<p style= color:green>", "</p>")


def roc_date(text: str) -> date:
    """``"114/06/18"`` (ROC calendar) -> ``date(2025, 6, 18)``."""
    y, m, d = (int(x) for x in text.strip().split("/"))
    return date(y + 1911, m, d)


def _num(text: str) -> float:
    t = text.strip().replace(",", "")
    if t in {"", "--", "---", "X"}:
        return float("nan")
    return float(t)


def _clean(text: str) -> str:
    for fragment in _HTML_FRAGMENTS:
        text = text.replace(fragment, "")
    return text.strip()


def _pages(raw_dir: Path, kind: str, key: str) -> Iterator[tuple[Path, dict[str, Any]]]:
    for path in sorted((raw_dir / kind / key).glob("*.json")):
        doc = json.loads(path.read_bytes())
        if doc.get("stat") != "OK":
            continue  # listed by skipped_pages (manifest), never silently lost
        yield path, doc


def skipped_pages(raw_dir: Path, symbols: list[str]) -> list[list[str]]:
    """``[relative file, stat]`` of every cached page whose ``stat`` is not ``OK``.

    Such a page (a rate-limit or error response) is left out of the data, which
    can shorten the contiguous span; the manifest lists them so that is visible.
    """
    files = raw_files(raw_dir, symbols)
    out = []
    for path in files:
        doc = json.loads(path.read_bytes())
        if doc.get("stat") != "OK":
            out.append([str(path.relative_to(raw_dir)), str(doc.get("stat"))])
    return out


def raw_files(raw_dir: Path, symbols: list[str]) -> list[Path]:
    """Every raw file the run reads (for the manifest's sha256 list)."""
    files: list[Path] = []
    for symbol in symbols:
        if symbol != "TAIEX":
            files.extend(sorted((raw_dir / "stock" / symbol).glob("*.json")))
    files.extend(sorted((raw_dir / "taiex" / "taiex").glob("*.json")))
    return files


def parse_stock_row(row: list[str], source_file: str) -> dict[str, Any]:
    """One STOCK_DAY row; the ``X`` flag and ``**`` split note are kept."""
    change = _clean(row[7])
    match = _CHANGE.match(change)
    x_flag, change_s = False, None
    if match:
        x_flag = match.group(1) == "X"
        change_s = ("-" if match.group(2) == "-" else "") + match.group(3).replace(",", "")
    elif change:
        # An unrecognised change cell must not turn an ex-dividend day into an
        # ordinary down day: keep the X flag if it is there, otherwise stop.
        if "X" not in change:
            raise ValueError(f"{source_file} {row[0]}: unrecognised change column {row[7]!r}")
        x_flag = True
    px = [row[i].replace(",", "").strip() for i in (3, 4, 5, 6)]
    ok = all(_PRICE.fullmatch(p) for p in px)
    return {
        "date": pd.Timestamp(roc_date(row[0])),
        "open_s": px[0],
        "high_s": px[1],
        "low_s": px[2],
        "close_s": px[3],
        "open": float(px[0]) if ok else float("nan"),
        "high": float(px[1]) if ok else float("nan"),
        "low": float(px[2]) if ok else float("nan"),
        "close": float(px[3]) if ok else float("nan"),
        "volume": int(row[1].replace(",", "")),
        "change_s": change_s,
        "x_flag": x_flag,
        "split_flag": (row[9].strip() if len(row) > 9 else "") == "**",
        "source_file": source_file,
    }


def load_stock(raw_dir: Path, symbol: str) -> tuple[pd.DataFrame, int]:
    """STOCK_DAY rows for ``symbol``, sorted; returns ``(frame, duplicate_count)``."""
    rows = [
        parse_stock_row(r, path.name)
        for path, doc in _pages(raw_dir, "stock", symbol)
        for r in doc["data"]
    ]
    if not rows:
        raise ValueError(f"no STOCK_DAY rows for {symbol} under {raw_dir}")
    df = pd.DataFrame(rows)
    dups = int(df["date"].duplicated().sum())
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)
    return df, dups


def load_taiex(raw_dir: Path) -> tuple[pd.DataFrame, int]:
    """The TAIEX price index (OHLC); returns ``(frame, duplicate_count)``."""
    rows = []
    for _path, doc in _pages(raw_dir, "taiex", "taiex"):
        for r in doc["data"]:
            rows.append((roc_date(r[0]), _num(r[1]), _num(r[2]), _num(r[3]), _num(r[4])))
    if not rows:
        raise ValueError(f"no TAIEX rows under {raw_dir}")
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close"])
    dups = int(df["date"].duplicated().sum())
    df = df.drop_duplicates("date").sort_values("date").reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])
    return df, dups


def taiex_as_stock(tx: pd.DataFrame) -> pd.DataFrame:
    """The index as an instrument (V5): no volume, no corporate actions."""
    st = pd.DataFrame(
        {
            "date": tx["date"],
            "open_s": tx["open"].map(str),
            "high_s": tx["high"].map(str),
            "low_s": tx["low"].map(str),
            "close_s": tx["close"].map(str),
            "open": tx["open"],
            "high": tx["high"],
            "low": tx["low"],
            "close": tx["close"],
            "volume": 0,
            "change_s": None,
            "x_flag": False,
            "split_flag": False,
        }
    )
    return st[st["close"] > 0].reset_index(drop=True)


def longest_contiguous(df: pd.DataFrame, max_gap_days: int = MAX_GAP_DAYS) -> pd.DataFrame:
    """The longest run of rows with no calendar gap above ``max_gap_days``."""
    if df.empty:
        return df
    breaks = df["date"].diff().dt.days.fillna(0) > max_gap_days
    run_id = breaks.cumsum()
    best = run_id.value_counts().sort_index().idxmax()  # ties: the earliest run
    kept: pd.DataFrame = df[run_id == best].reset_index(drop=True)
    return kept


def restrict(
    df: pd.DataFrame, start: pd.Timestamp | None, end: pd.Timestamp | None
) -> pd.DataFrame:
    """Rows inside ``[start, end]`` (either bound optional)."""
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df["date"] >= start
    if end is not None:
        mask &= df["date"] <= end
    return df[mask].reset_index(drop=True)


def quality(
    df: pd.DataFrame, cols: tuple[str, ...], dups: int, today: pd.Timestamp
) -> dict[str, Any]:
    """Gate Q1 readings for one contiguous span (spec 1.4.1)."""
    gaps = df["date"].diff().dt.days
    vals = df[list(cols)]
    lr = np.log(df["close"]).diff()
    big = df.loc[lr.abs() > 0.10, "date"]
    out: dict[str, Any] = {
        "rows": int(len(df)),
        "first": str(df["date"].iloc[0].date()),
        "last": str(df["date"].iloc[-1].date()),
        "duplicates": dups,
        "nonpositive_or_nan": int((~(vals > 0)).sum().sum()),
        "future_dates": int((df["date"] > today).sum()),
        "max_calendar_gap_days": int(gaps.max()) if len(df) > 1 else None,
        "abs_daily_logret_gt_10pct": [[str(d.date()), float(lr.loc[i])] for i, d in big.items()],
    }
    if {"open", "high", "low"} <= set(df.columns):
        hi_bad = df["high"] < df[["open", "close"]].max(axis=1)
        lo_bad = df["low"] > df[["open", "close"]].min(axis=1)
        out["ohlc_inconsistent"] = [str(d.date()) for d in df.loc[hi_bad | lo_bad, "date"]]
    return out
