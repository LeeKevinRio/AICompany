"""Cap 1 states one share for one book, whichever screen states it (B-1, 2026-12-16).

The usability survey saw an alert say "2330 佔總資產 65.29%" while the
overview and the advice card both said 35.79%. The trace showed the same
definition on every path -- numerator and denominator both come from
``build_summary`` with the live valuator, the denominator is the valued book
without cash (:mod:`app.advice.book`, rule 2) -- and the gap came from the
demo seed: it writes a synthetic bar for *today* even before the session has
closed, which no live source may write (``MarketDataService`` drops bars
after the latest closed session), and records no fetch coverage. On the first
tick some holdings were then valued from live answers and one from layer 0,
whose latest row was still the synthetic one, all in a single summary.

These tests pin the half that is the product's own promise, on real-shaped
data only: an empty cache, the real ``MarketDataService`` over a real
``PriceBarCache`` on ``tmp_path``, and a live source that answers every
request -- the first ever evaluation, where every read is a live fetch and
the alert path runs its bar load *before* valuing the book while the overview
runs it *after*. The alert's figure, the overview's and the advice card's
must be the same number, on the first evaluation and the second.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, ClassVar

import pytest

from app.advice.limits import format_percent
from app.api.deps import get_cached_valuator, get_market_resolver, get_valuator
from app.data.interface import DataStatus, MarketDataProvider, PriceBar, ProviderResult
from app.main import app
from app.portfolio.valuation import PositionValuator
from tests.alerts_helpers import add_rule, limit_rule
from tests.api_helpers import position_payload
from tests.conftest import ApiHarness
from tests.market_service_helpers import equity_service

#: Flat closes a real source would publish; 2330 is the largest holding, so the
#: overview's worst cap-1 row is the same symbol the alert watches.
_CLOSES = {"2330": Decimal("2000"), "0050": Decimal("70"), "00631L": Decimal("46.15")}
_HOLDINGS = (("2330", "1000", "stock"), ("0050", "5000", "etf"), ("00631L", "3000", "etf"))


class _LiveSource(MarketDataProvider):
    """A TWSE-shaped source: one flat bar per weekday in the asked range.

    Bars after the latest closed session are dropped by the service itself,
    exactly as for the real adapters.
    """

    source_id: ClassVar[str] = "twse"

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        now = datetime.now(UTC)
        close = _CLOSES[symbol]
        bars: list[PriceBar] = []
        day = start
        while day <= end:
            if day.weekday() < 5:
                bars.append(
                    PriceBar(
                        symbol=symbol,
                        market="TW",
                        date=day,
                        open=close,
                        high=close,
                        low=close,
                        close=close,
                        volume=1000,
                        currency="TWD",
                        as_of=now,
                        source=self.source_id,
                    )
                )
            day += timedelta(days=1)
        return ProviderResult(bars=bars, status=DataStatus.FRESH, as_of=now, source=self.source_id)


@pytest.fixture
def live_ladder(api_harness: ApiHarness) -> ApiHarness:
    """The harness with the price fakes swapped for the real ladder over its own cache."""
    service = equity_service(primary=_LiveSource(), cache=api_harness.bar_cache, cache_first=True)
    live = PositionValuator(market_services={"TW": service}, fx_provider=api_harness.fx_provider)
    cached = PositionValuator(
        market_services={"TW": service},
        fx_provider=api_harness.fx_provider,
        price_mode="cache_only",
    )
    app.dependency_overrides[get_market_resolver] = lambda: {"TW": service}
    app.dependency_overrides[get_valuator] = lambda: live
    app.dependency_overrides[get_cached_valuator] = lambda: cached
    return api_harness


def _alert_share(harness: ApiHarness) -> str:
    """The cap-1 share the fired alert's message states, as printed."""
    body = harness.client.post("/api/alerts/evaluate").json()
    messages = [event["message"] for event in body["events"]]
    assert len(messages) == 1, body
    return _share_in(messages[0])


def _share_in(message: str) -> str:
    marker = "2330 佔總資產 "
    start = message.index(marker) + len(marker)
    return message[start : message.index("%", start) + 1]


def _evaluate_again(harness: ApiHarness) -> str:
    """The second evaluation's outcome for the one rule.

    The engine mutes a crossing it already sent for the same data date and the
    same figures; ``suppressed`` is therefore its own statement that the
    figures did not move between the two evaluations.
    """
    body = harness.client.post("/api/alerts/evaluate").json()
    assert body["events"] == [], body
    (outcome,) = body["outcomes"]
    status: str = outcome["status"]
    return status


def _overview_share(harness: ApiHarness) -> Any:
    body = harness.client.get("/api/portfolio/limits").json()
    check = next(c for c in body["limits"] if c["limit_id"] == "single_position_weight")
    assert check["worst_symbol"] == "2330"
    return check["observed"]


def _card_share(harness: ApiHarness) -> Any:
    card = harness.client.get("/api/advice/2330").json()["advice"]
    return next(c for c in card["limits_check"] if c["id"] == "single_position_weight")["observed"]


def test_alert_overview_and_card_state_one_cap1_share_on_real_shaped_data(
    live_ladder: ApiHarness,
) -> None:
    for symbol, quantity, instrument_type in _HOLDINGS:
        response = live_ladder.client.post(
            "/api/positions",
            json=position_payload(
                symbol=symbol,
                quantity=quantity,
                avg_cost=str(_CLOSES[symbol]),
                instrument_type=instrument_type,
            ),
        )
        assert response.status_code == 201, response.text
    add_rule(live_ladder.alerts, limit_rule(limit_id="single_position_weight", symbol="2330"))

    book = sum(_CLOSES[symbol] * Decimal(quantity) for symbol, quantity, _ in _HOLDINGS)
    expected = float(_CLOSES["2330"] * Decimal(1000) / book)

    # First ever evaluation: nothing cached yet, so each holding's first read
    # is a live fetch and later reads may already come from layer 0 -- the mix
    # the demo seed turned into two different answers.
    first_alert = _alert_share(live_ladder)
    first_overview = _overview_share(live_ladder)
    first_card = _card_share(live_ladder)
    # Second: layer 0 now answers from what the first one wrote.
    second_alert = _evaluate_again(live_ladder)
    second_overview = _overview_share(live_ladder)
    second_card = _card_share(live_ladder)

    assert first_overview == pytest.approx(expected)
    assert second_overview == pytest.approx(expected)
    assert first_card == pytest.approx(expected)
    assert second_card == pytest.approx(expected)
    assert first_alert == format_percent(expected)
    assert second_alert == "suppressed"
