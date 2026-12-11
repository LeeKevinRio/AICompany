"""RC-1692 (G-12a to G-12d): how the RC-1640 sentence reaches the API and the loaders.

risk-compliance-officer RC-1691 accepted the existing layering: on an empty
answer without a ``rejection`` the endpoint's own sentence comes first, then
``PROVIDER_REASON_PREFIX``, then the data layer's sentence -- verbatim, once,
untruncated. Every assertion here is whole-string equality, so a word slipped
in anywhere (or a second copy) fails. The W-d branch is the control: a refused
answer is never wrapped and never carries the sentence.

``market.py`` and ``index.py`` are pinned as they are (RC-1697); offline only.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.api.deps import get_market_resolver
from app.data.cache import PriceBarCache
from app.data.http import RateLimitedClient
from app.data.interface import DataStatus, MarketDataProvider, PriceBar, ProviderResult
from app.data.providers.finmind import TOKEN_ENV_VAR, FinMindAdapter
from app.data.providers.tpex import TpexAdapter
from app.data.providers.twse import TwseAdapter
from app.data.service import NO_CACHE_FETCH_FAILED_REASON
from app.leverage.index_mapping import lookup_index_ref
from app.main import app
from app.services import index as index_loader
from app.services import market as market_loader
from app.services.index import IndexSeriesService, load_index_series, load_market_benchmark
from app.services.market import PROVIDER_REASON_PREFIX, load_bars
from tests.conftest import ApiHarness
from tests.market_service_helpers import equity_service, index_service

NEW = NO_CACHE_FETCH_FAILED_REASON
START = date(2024, 1, 1)
END = date(2024, 1, 31)
#: Wed 2024-01-03 16:00 Taipei: after the TW close and the publish cutoff.
AFTER_CLOSE = datetime(2024, 1, 3, 8, 0, tzinfo=UTC)


class _SilentRung(MarketDataProvider):
    """A rung that declines without a word."""

    source_id = "silent"

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        return ProviderResult(
            bars=[], status=DataStatus.UNAVAILABLE, as_of=AFTER_CLOSE, source="none"
        )


class _NamelessRung(MarketDataProvider):
    """No ``source_id``: a W-c' refusal of it carries no sentence (C-14)."""

    def __init__(self, bars: list[PriceBar]) -> None:
        self._bars = bars

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        return ProviderResult(
            bars=self._bars, status=DataStatus.FRESH, as_of=AFTER_CLOSE, source="nameless"
        )


def _blank_currency_bar() -> PriceBar:
    bar = PriceBar(
        symbol="2330",
        market="TW",
        date=date(2024, 1, 2),
        open=Decimal("594"),
        high=Decimal("598"),
        low=Decimal("590"),
        close=Decimal("594"),
        volume=1000,
        currency="TWD",
        as_of=datetime(2024, 1, 2, tzinfo=UTC),
        source="nameless",
    )
    # ``PriceBar`` refuses a blank currency; a source can still declare one.
    return bar.model_copy(update={"currency": ""})


def _silent_index(tmp_path: Path) -> IndexSeriesService:
    return IndexSeriesService(
        index_service(
            primary=_SilentRung(),
            cache=PriceBarCache(db_path=tmp_path / "index.db"),
            clock=lambda: AFTER_CLOSE,
            cache_first=True,
        )
    )


# --- G-12a: /api/bars, the real TW ladder offline -----------------------------------------


def _client(base_url: str, handler: Callable[[httpx.Request], httpx.Response]) -> RateLimitedClient:
    return RateLimitedClient(
        base_url=base_url,
        min_interval_seconds=0.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _seconds: None,
    )


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("offline", request=request)


def test_g12a_api_bars_carries_the_endpoint_sentence_then_the_new_one(
    api_harness: ApiHarness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "fake-test-token")
    service = equity_service(
        primary=TwseAdapter(client=_client("https://www.twse.com.tw", _unreachable)),
        backups=[
            TpexAdapter(client=_client("https://www.tpex.org.tw", _unreachable)),
            FinMindAdapter(client=_client("https://api.finmindtrade.com", _unreachable)),
        ],
        cache=PriceBarCache(db_path=tmp_path / "ladder.db"),
        cache_first=True,
    )
    app.dependency_overrides[get_market_resolver] = lambda: {"TW": service}

    body = api_harness.client.get("/api/bars/2330", params={"market": "TW"}).json()

    assert body["reason"] == (
        market_loader.NO_BARS_REASON.format(market="TW", symbol="2330")
        + PROVIDER_REASON_PREFIX
        + NEW
    )
    assert body["data"]["reason"] == body["reason"]
    assert body["reason"].count(NEW) == 1
    assert body["status"] == "insufficient_data"
    assert body["data"]["source"] == "none"


# --- G-12b / G-12c: the index loaders -------------------------------------------------------


def test_g12b_an_index_series_carries_the_index_sentence_then_the_new_one(
    tmp_path: Path,
) -> None:
    ref = lookup_index_ref("00675L")
    assert ref is not None and ref.basis == "official_index"
    assert ref.series_symbol is not None

    loaded = load_index_series(
        {ref.series_market: _silent_index(tmp_path)}, ref, start=START, end=END
    )

    assert loaded.reason == (
        index_loader.NO_BARS_REASON.format(series_symbol=ref.series_symbol)
        + PROVIDER_REASON_PREFIX
        + NEW
    )
    assert loaded.reason is not None and loaded.reason.count(NEW) == 1


def test_g12c_the_tw_benchmark_carries_the_index_sentence_then_the_new_one(
    tmp_path: Path,
) -> None:
    loaded = load_market_benchmark(
        {"TW": _silent_index(tmp_path)}, market="TW", start=START, end=END
    )

    assert loaded.reason == (
        index_loader.NO_BARS_REASON.format(series_symbol="^TWII") + PROVIDER_REASON_PREFIX + NEW
    )


# --- G-12d: the W-d control -----------------------------------------------------------------


def test_g12d_a_w_c_prime_without_a_sentence_is_neither_wrapped_nor_given_the_sentence(
    tmp_path: Path,
) -> None:
    service = equity_service(
        primary=_NamelessRung([_blank_currency_bar()]),
        cache=PriceBarCache(db_path=tmp_path / "cache.db"),
        clock=lambda: AFTER_CLOSE,
        cache_first=True,
    )

    loaded = load_bars({"TW": service}, symbol="2330", market="TW", start=START, end=END)

    # Measured: the W-d branch passes the service's ``None`` through unchanged.
    assert loaded.reason is None
    assert loaded.status is DataStatus.UNAVAILABLE and loaded.bars == []
    head = market_loader.NO_BARS_REASON.split("{symbol}")[1].strip()
    for absent in (NEW, head, PROVIDER_REASON_PREFIX):
        assert absent not in (loaded.reason or "")
