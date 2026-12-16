"""Price paths: raw bars, split / dividend back-adjustment, answer series.

The restoration the replay feeds to the advice engine goes through the
product's own ``app.dividends.adjust.back_adjust_bars`` (tech-architect review:
one definition, so ADR-epsilon cannot end up with two). Approximate factors
are wrapped into ``DividendEvent`` (``reference_price = ref_est``) for that.

For decision day ``t`` the window ``[t - lookback, t]`` is restored with only
the events dated ``<= t`` (``TR(b) = P(b) * PROD{f_d : b < d <= t}``; spec 2.2,
anchored at ``t``: the newest bar keeps its raw close).

:func:`tool_back_adjust` is the tool's own Decimal construction of the same
quantity. It exists only for the V6 / T5 parity check against the product.

Split volume: before a split the share count is multiplied by ``1 / f`` (both
variants; spec 2.2). ``back_adjust_bars`` leaves volume raw by design, so the
volume adjustment is applied to the raw bars first.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

import pandas as pd

from app.data.interface import PriceBar
from app.dividends.adjust import back_adjust_bars
from app.dividends.models import DividendEvent
from scripts.replay_eval.factors import Event

#: Same quantum as ``app.dividends.adjust`` (asserted equal by the tests).
PRICE_QUANTUM = Decimal("0.000001")
BAR_SOURCE = "twse_official_research"
EVENT_SOURCE = "replay_eval"


def raw_bar(
    row: Mapping[str, Any],
    symbol: str,
    as_of: datetime,
    *,
    cum: Decimal = Decimal(1),
    vol_mult: float = 1.0,
) -> PriceBar:
    """A ``PriceBar`` from a parsed STOCK_DAY row (optionally scaled by ``cum``)."""
    vals = [Decimal(row[k]) for k in ("open_s", "high_s", "low_s", "close_s")]
    if cum != 1:
        vals = [(v * cum).quantize(PRICE_QUANTUM) for v in vals]
    volume = int(row["volume"]) if vol_mult == 1.0 else int(round(row["volume"] * vol_mult))
    return PriceBar(
        symbol=symbol,
        market="TW",
        date=row["date"].date(),
        open=vals[0],
        high=vals[1],
        low=vals[2],
        close=vals[3],
        volume=volume,
        currency="TWD",
        as_of=as_of,
        source=BAR_SOURCE,
    )


def to_dividend_event(ev: Event, symbol: str, as_of: datetime) -> DividendEvent:
    """Wrap a usable tool event into the product's ``DividendEvent``."""
    if not ev.usable or ev.ref_dec is None or ev.prev_close_s is None:
        raise ValueError(f"event {ev.date.date()} is not usable")
    dividend = DividendEvent(
        symbol=symbol,
        market="TW",
        ex_date=ev.date.date(),
        # official events carry the exchange's own 前收 (it is what the factor used)
        previous_close=Decimal(ev.factor_previous_close or ev.prev_close_s),
        reference_price=ev.ref_dec,
        source=EVENT_SOURCE,
        as_of=as_of,
    )
    factor = dividend.adjustment_factor
    if factor is None or factor != ev.f_dec:
        # The tool and the product must agree on every factor they both apply.
        raise ValueError(
            f"product factor {factor} differs from tool factor {ev.f_dec} at {ev.date.date()}"
        )
    return dividend


class WindowBuilder:
    """Point-in-time windows for one variant: raw, split-adjusted or total return."""

    def __init__(
        self,
        records: Sequence[Mapping[str, Any]],
        events: Sequence[Event],
        *,
        symbol: str,
        as_of: datetime,
        split_volume: bool,
    ) -> None:
        self._records = records
        self._events = list(events)
        self._dividend_events = [to_dividend_event(e, symbol, as_of) for e in self._events]
        self._dates = [e.date for e in self._events]
        self._symbol = symbol
        self._as_of = as_of
        self._split_volume = split_volume
        self._raw_cache: dict[tuple[int, int], PriceBar] = {}

    def events_up_to(self, d: pd.Timestamp) -> list[Event]:
        """The events this variant applies on decision day ``d`` (``ex_date <= d``)."""
        return [e for e in self._events if e.date <= d]

    def _raw(self, b: int, n_le: int) -> PriceBar:
        key = (b, n_le)
        bar = self._raw_cache.get(key)
        if bar is None:
            row = self._records[b]
            vol_mult = 1.0
            if self._split_volume:
                k_b = sum(1 for x in self._dates if x <= row["date"])
                for e in reversed(self._events[k_b:n_le]):
                    if e.kind == "split" and e.f is not None:
                        vol_mult /= e.f
            bar = raw_bar(row, self._symbol, self._as_of, vol_mult=vol_mult)
            self._raw_cache[key] = bar
        return bar

    def window(self, lo: int, t: int) -> list[PriceBar]:
        """Bars ``lo..t`` as the advice engine sees them on day ``t``."""
        d = self._records[t]["date"]
        n_le = sum(1 for x in self._dates if x <= d)
        raw = [self._raw(b, n_le) for b in range(lo, t + 1)]
        if n_le == 0:
            return raw
        return back_adjust_bars(raw, self._dividend_events[:n_le]).bars


def tool_back_adjust(
    records: Sequence[Mapping[str, Any]],
    lo: int,
    t: int,
    events: Sequence[Event],
    *,
    symbol: str,
    as_of: datetime,
) -> list[PriceBar]:
    """The tool's own restoration of bars ``lo..t`` (V6 / T5 parity only)."""
    d = records[t]["date"]
    usable = [e for e in events if e.date <= d]
    out = []
    for b in range(lo, t + 1):
        cum = Decimal(1)
        for e in reversed([x for x in usable if x.date > records[b]["date"]]):
            if e.f_dec is not None:
                cum *= e.f_dec
        out.append(raw_bar(records[b], symbol, as_of, cum=cum))
    return out


def return_series(st: pd.DataFrame, events: Sequence[Event], kinds: set[str]) -> pd.Series:
    """Daily return ``close_t / (close_{t-1} * f_t) - 1`` (usable events of ``kinds``)."""
    f: Any = pd.Series(1.0, index=st["date"])
    for e in events:
        if e.usable and e.kind in kinds and e.f is not None:
            f.loc[e.date] = e.f
    close = st.set_index("date")["close"]
    out: pd.Series = close / (close.shift(1) * f) - 1.0
    return out


def index_from_returns(r: pd.Series) -> pd.Series:
    """Compounded index from daily returns (first NaN treated as 0)."""
    return (1.0 + r.fillna(0.0)).cumprod()
