"""Builders for the corporate-action characterization tests of the playbook.

Offline. Two kinds of price data:

* **real** -- ``fixtures/playbook_corporate_actions/twse_extract.json``, an
  extract (date, open, close) of TWSE STOCK_DAY responses and of the official
  TWT49U dividend factors already stored under
  ``work/research/2026-12-16-*/data/raw`` (source sha256 inside the file);
* **synthetic** -- built here or in the tests, and said to be synthetic where
  it is used.

The holdings (cost, shares) are always synthetic: they are chosen so that a
threshold sits between the two price paths being compared.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.data.interface import PriceBar
from app.playbook.models import Directive, PlaybookEvaluation
from app.playbook.service import PlaybookService
from app.playbook.store import PlaybookStore
from tests.api_helpers import FakePriceService, recent_bars
from tests.playbook_helpers import confirm_rule_set
from tests.same_day_helpers import START_CASH, Desk, hold

EXTRACT = Path(__file__).parent / "fixtures" / "playbook_corporate_actions" / "twse_extract.json"
#: Early enough for the historical cases to count as the user's own rule set.
RULES_FROM = date(2015, 1, 1)


def _extract() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(EXTRACT.read_text(encoding="utf-8"))
    return loaded


def real_bars(symbol: str, first: date, last: date) -> list[PriceBar]:
    """Bars of ``symbol`` in ``[first, last]`` with the real unadjusted open and close.

    The fixture holds only those two prices: ``high`` and ``low`` are derived
    from them and ``volume`` is a placeholder. The rules read open and close.
    """
    template = recent_bars([1.0], symbol=symbol)[0]
    bars = []
    for day_text, open_text, close_text in _extract()["bars"][symbol]:
        day = date.fromisoformat(day_text)
        if not first <= day <= last:
            continue
        opening, close = Decimal(open_text), Decimal(close_text)
        bars.append(
            template.model_copy(
                update={
                    "date": day,
                    "open": opening,
                    "close": close,
                    "high": max(opening, close),
                    "low": min(opening, close),
                }
            )
        )
    return bars


def official_dividend(symbol: str, ex_date: date) -> Decimal:
    """``previous_close - reference_price`` of one official TWT49U event."""
    (event,) = [
        item
        for item in _extract()["ex_dividend_events"]
        if item["symbol"] == symbol and item["ex_date"] == ex_date.isoformat()
    ]
    return Decimal(event["previous_close"]) - Decimal(event["reference_price"])


def _repriced(bar: PriceBar, opening: Decimal, close: Decimal) -> PriceBar:
    return bar.model_copy(
        update={
            "open": opening,
            "close": close,
            "high": max(opening, close),
            "low": min(opening, close),
        }
    )


def add_back(bars: Sequence[PriceBar], *, since: date, amount: Decimal) -> list[PriceBar]:
    """Synthetic control path: ``amount`` added to every price from ``since`` on."""
    return [
        _repriced(bar, bar.open + amount, bar.close + amount) if bar.date >= since else bar
        for bar in bars
    ]


def multiplied(bars: Sequence[PriceBar], *, since: date, factor: Decimal) -> list[PriceBar]:
    """Synthetic control path: every price from ``since`` on multiplied by ``factor``."""
    return [
        _repriced(bar, bar.open * factor, bar.close * factor) if bar.date >= since else bar
        for bar in bars
    ]


def open_book(
    db_path: Path,
    bars: Sequence[PriceBar],
    *,
    symbol: str,
    cost: str | None = None,
    shares: int = 300,
    **changes: Any,
) -> Desk:
    """One symbol, three batches; batch 1 held at ``cost`` when one is given.

    The index is synthetic and flat on the same sessions as ``bars``, so M1,
    fast market and the data gates never interfere with the case under test.
    """
    store = PlaybookStore(db_path=db_path)
    confirm_rule_set(store, effective_date=RULES_FROM)
    store.ensure_batches([symbol], batches_per_target=3)
    store.set_capital(cash=START_CASH, total_deploy=START_CASH, source="initial")
    if cost is not None:
        changes.setdefault("entry_date", RULES_FROM)
        hold(store, symbol, 1, cost=cost, shares=shares, **changes)
    flat = recent_bars([20000.0], symbol="^TWII")[0]
    prices = FakePriceService({symbol: list(bars)})
    index = FakePriceService({"^TWII": [flat.model_copy(update={"date": b.date}) for b in bars]})
    service = PlaybookService(
        store=store, market_resolver={"TW": prices}, index_resolver={"TW": index, "US": index}
    )
    return Desk(service=service, store=store, prices=prices, index=index)  # type: ignore[arg-type]


def sells(evaluation: PlaybookEvaluation) -> list[Directive]:
    return [line for line in evaluation.directives if line.action == "sell"]


def buys(evaluation: PlaybookEvaluation) -> list[Directive]:
    return [line for line in evaluation.directives if line.action == "buy"]
