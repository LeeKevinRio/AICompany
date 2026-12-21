"""Corporate-action factors on an already contiguous STOCK_DAY span (spec 2.3).

* Split (note ``**``): ``f = (close - change) / prev_close``. On a split day the
  exchange prints the change against the *adjusted* reference price, so this
  is exact. Usable iff ``0 < f < 1``.
* Dividend (flag ``X``), three sources:

  - ``mkt_approx`` (priority 2): ``ref_est = close_X / (1 + r_TAIEX,X)``,
    ``f = ref_est / close_{X-1}``. Usable iff ``0.5 < f <= 1``; otherwise the
    event is treated as ``f = 1`` (the product's "do not guess" rule) and
    listed. Point-in-time: only closes dated <= X are read.
  - ``official``: ``f = 參考價 / 前收`` from an events CSV (``--official-events``),
    usable iff ``0.5 < f`` and inside the product's ``(0.01, 1 + 1e-4]`` band.

``--factor-source both`` is handled by the caller: official factors drive B and
a second pass with ``mkt_approx`` feeds the S6 sensitivity.

Revision 1 R1-1 item 2 (b)-(d) checks of the official table are computed by
:func:`verify_official`; items (a) and (e) are checked by ``provenance.py``
from the RC-2128 record and folded in by ``run.py``.

This module never imports ``app``; ``paths.py`` wraps the factors into the
product's ``DividendEvent`` so the B path is restored by ``back_adjust_bars``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import pandas as pd

FactorSource = Literal["mkt_approx", "official"]

#: Product band for a usable factor (``app.dividends.models``), restated here so
#: this module stays free of ``app`` imports; ``checks.py`` asserts they match.
PRODUCT_MIN_FACTOR = Decimal("0.01")
PRODUCT_ROUNDING_TOLERANCE = Decimal("0.0001")
#: Spec 2.3 / R1-1 (d): below this a dividend factor is implausible.
MIN_DIVIDEND_FACTOR = 0.5

SPLIT_SOURCE = "split: STOCK_DAY (close-change)/prev"
APPROX_SOURCE = "mkt_approx (spec 2.3)"
OFFICIAL_SOURCE = "official (TWSE TWT49U)"


@dataclass
class Event:
    """One corporate-action day of the span (usable or not, always listed)."""

    date: pd.Timestamp
    kind: Literal["div", "split"]
    usable: bool = False
    reason: str | None = None
    input_dates: list[pd.Timestamp] = field(default_factory=list)
    f: float | None = None
    f_dec: Decimal | None = None
    prev_date: pd.Timestamp | None = None
    prev_close: float | None = None
    prev_close_s: str | None = None
    close: float | None = None
    close_s: str | None = None
    change: str | None = None
    taiex_ret: float | None = None
    ref_est: float | None = None
    ref_dec: Decimal | None = None
    implied_dividend: float | None = None
    raw_ret: float | None = None
    source: str = APPROX_SOURCE
    #: The 前收 the factor was computed against: the exchange's own figure for
    #: official events (it may differ from STOCK_DAY, check (c)), else ``None``.
    factor_previous_close: str | None = None

    def table_row(self) -> dict[str, Any]:
        """The ``factors_<sym>.csv`` row (spec 1.5 item 4)."""
        return {
            "date": str(self.date.date()),
            "kind": self.kind,
            "prev_close": self.prev_close,
            "close": self.close,
            "raw_ret": self.raw_ret,
            "taiex_ret": self.taiex_ret,
            "factor": self.f,
            "implied_dividend": self.implied_dividend,
            "source": SPLIT_SOURCE if self.kind == "split" else self.source,
            "usable": self.usable,
            "reason": self.reason,
        }

    def manifest_row(self) -> dict[str, Any]:
        return {
            "date": str(self.date.date()),
            "kind": self.kind,
            "f": self.f,
            "usable": self.usable,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class OfficialEvent:
    """One row of the ``--official-events`` CSV."""

    symbol: str
    ex_date: pd.Timestamp
    previous_close: str
    reference_price: str


def load_official_events(path: Path) -> list[OfficialEvent]:
    """Read ``symbol,ex_date,previous_close,reference_price`` rows."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    required = {"symbol", "ex_date", "previous_close", "reference_price"}
    if rows and not required <= set(rows[0]):
        raise ValueError(f"{path.name}: columns must include {sorted(required)}")
    return [
        OfficialEvent(
            symbol=r["symbol"].strip(),
            ex_date=pd.Timestamp(r["ex_date"].strip()),
            previous_close=r["previous_close"].replace(",", "").strip(),
            reference_price=r["reference_price"].replace(",", "").strip(),
        )
        for r in rows
    ]


def _usable_official(f_dec: Decimal) -> bool:
    return (
        f_dec > PRODUCT_MIN_FACTOR
        and f_dec <= Decimal(1) + PRODUCT_ROUNDING_TOLERANCE
        and float(f_dec) > MIN_DIVIDEND_FACTOR
    )


def _approx(
    ev: Event, st: pd.DataFrame, i: int, dates: list[pd.Timestamp], tx_close: pd.Series, j: int
) -> None:
    """Fill ``ev`` with the market-model approximation priced off row ``j``."""
    prev: Any = st.iloc[i - 1]
    if j >= len(st):
        ev.reason = "no_next_day"
        return
    d_use, d_prev = dates[j], dates[j - 1]
    if d_use not in tx_close.index or d_prev not in tx_close.index:
        ev.reason = "taiex_missing"
        return
    r_tx = float(tx_close.loc[d_use] / tx_close.loc[d_prev] - 1.0)
    close_use = float(st.iloc[j]["close"])
    ref_est = close_use / (1.0 + r_tx)
    f = ref_est / float(prev["close"])
    ev.f = f
    ev.ref_est = ref_est
    ev.ref_dec = Decimal(repr(ref_est))
    ev.f_dec = ev.ref_dec / Decimal(prev["close_s"])
    ev.taiex_ret = r_tx
    ev.implied_dividend = float(prev["close"]) - ref_est
    ev.input_dates = [d_prev, d_use]
    ev.usable = 0.5 < f <= 1.0
    ev.reason = None if ev.usable else ("f_gt_1" if f > 1 else "f_le_0.5")


def _official(ev: Event, off: OfficialEvent | None, prev_date: pd.Timestamp) -> None:
    """Fill ``ev`` from the exchange's own 前收 / 參考價 (R1-1 item 2)."""
    ev.source = OFFICIAL_SOURCE
    if off is None:
        ev.reason = "no_official_event"
        return
    ev.ref_dec = Decimal(off.reference_price)
    ev.factor_previous_close = off.previous_close
    ev.f_dec = ev.ref_dec / Decimal(off.previous_close)
    ev.f = float(ev.f_dec)
    ev.ref_est = float(ev.ref_dec)
    ev.implied_dividend = float(Decimal(off.previous_close) - ev.ref_dec)
    ev.input_dates = [prev_date]
    ev.usable = _usable_official(ev.f_dec)
    ev.reason = None if ev.usable else "official_factor_out_of_range"
    if ev.usable and ev.f_dec > 1:
        ev.f_dec = Decimal(1)  # product rule: min(raw, 1)
        ev.f = 1.0


def compute_factors(
    st: pd.DataFrame,
    tx_close: pd.Series,
    *,
    source: FactorSource = "mkt_approx",
    official: list[OfficialEvent] | None = None,
    symbol: str = "",
    leaky_next_day: bool = False,
) -> list[Event]:
    """Corporate-action events of the contiguous span ``st`` (chronological).

    ``leaky_next_day`` is the deliberately look-ahead B' of gate V8: the
    approximation is priced off day X+1 instead of X. Never use it otherwise.
    """
    official_by_date = {e.ex_date: e for e in (official or []) if not symbol or e.symbol == symbol}
    events: list[Event] = []
    dates = list(st["date"])
    rows: list[Any] = list(st.itertuples())
    for i, row in enumerate(rows):
        if not (row.x_flag or row.split_flag):
            continue
        ev = Event(date=row.date, kind="split" if row.split_flag else "div")
        if i == 0:
            ev.reason = "first_row_of_span"
            events.append(ev)
            continue
        prev: Any = st.iloc[i - 1]
        ev.prev_date = prev["date"]
        ev.prev_close = float(prev["close"])
        ev.prev_close_s = str(prev["close_s"])
        ev.close = float(row.close)
        ev.close_s = str(row.close_s)
        if row.split_flag:
            ev.ref_dec = Decimal(row.close_s) - Decimal(row.change_s)
            ev.f_dec = ev.ref_dec / Decimal(prev["close_s"])
            ev.f = float(ev.f_dec)
            ev.input_dates = [prev["date"], row.date]
            ev.change = row.change_s
            ev.usable = 0 < ev.f < 1
            ev.reason = None if ev.usable else "split_factor_out_of_range"
            events.append(ev)
            continue
        ev.raw_ret = float(row.close) / float(prev["close"]) - 1.0
        if source == "mkt_approx":
            _approx(ev, st, i, dates, tx_close, i + 1 if leaky_next_day else i)
        else:
            _official(ev, official_by_date.get(row.date), prev["date"])
        events.append(ev)
    return events


def verify_official(
    st: pd.DataFrame, events: list[Event], official: list[OfficialEvent], symbol: str
) -> dict[str, Any]:
    """Revision 1 R1-1 item 2 (b)-(d): is the official table usable for ``symbol``?"""
    first, last = st["date"].iloc[0], st["date"].iloc[-1]
    rows = [e for e in official if e.symbol == symbol and first <= e.ex_date <= last]
    x_dates = {e.date for e in events if e.kind == "div"}
    off_dates = [e.ex_date for e in rows]
    close_by_date = dict(zip(st["date"], st["close_s"], strict=True))
    dates = list(st["date"])
    missing = sorted(str(d.date()) for d in x_dates - set(off_dates))
    extra = sorted(str(d.date()) for d in set(off_dates) - x_dates)
    duplicated = sorted({str(d.date()) for d in off_dates if off_dates.count(d) > 1})
    prev_mismatch = []
    for e in rows:
        pos = dates.index(e.ex_date) if e.ex_date in close_by_date else -1
        if pos <= 0:
            continue
        if Decimal(close_by_date[dates[pos - 1]]) != Decimal(e.previous_close):
            prev_mismatch.append([str(e.ex_date.date()), e.previous_close])
    unusable = [str(e.date.date()) for e in events if e.kind == "div" and not e.usable]
    return {
        "x_days_without_official_event": missing,
        "official_events_without_x_day": extra,
        "official_events_duplicated": duplicated,
        "previous_close_mismatches": prev_mismatch,
        "unusable_factors": unusable,
        "usable": not (missing or extra or duplicated or prev_mismatch or unusable),
        "checked_elsewhere": {
            "(a) raw response archived with sha256, fetch date and URL": "raw_files_a",
            "(e) parser reviewed by qa": "gate RC2128",
        },
    }


def load_pinned(path: Path) -> dict[str, tuple[str, float, bool]]:
    """A pre-registered factor table: ``date,kind,factor,usable`` (Q2 cross-check)."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {
        r["date"].strip(): (
            r["kind"].strip(),
            float(r["factor"]),
            r["usable"].strip().lower() in {"true", "1", "yes"},
        )
        for r in rows
    }


def pinned_mismatches(
    events: list[Event], pinned: dict[str, tuple[str, float, bool]]
) -> list[list[Any]]:
    """Differences between computed events and the pinned table.

    Dividend factors are pinned to 5 decimals (tolerance 5e-6), split factors
    to 6 decimals (5e-7), exactly as printed in spec 2.3.
    """
    out: list[list[Any]] = []
    div_pins = {k: v for k, v in pinned.items() if v[0] == "div"}
    split_pins = {k: v for k, v in pinned.items() if v[0] == "split"}
    x_days = [e for e in events if e.kind == "div"]
    for e in x_days:
        k = str(e.date.date())
        if k not in div_pins:
            out.append([k, "not in pinned table"])
            continue
        _, pf, pu = div_pins[k]
        if e.f is None or abs(e.f - pf) > 5e-6 + 1e-12 or e.usable != pu:
            out.append([k, e.f, e.usable, pf, pu])
    seen = {str(e.date.date()) for e in x_days}
    for k in div_pins:
        if k not in seen:
            out.append([k, "pinned but no X day in data"])
    for e in events:
        if e.kind != "split":
            continue
        k = str(e.date.date())
        if k not in split_pins or e.f is None or abs(e.f - split_pins[k][1]) > 5e-7 + 1e-12:
            out.append([k, "split", e.f])
    return out
