"""Contract tests for the TWSE adapter, driven entirely by offline fixtures."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from app.data.http import RateLimitedClient
from app.data.interface import DataStatus
from app.data.providers.twse import TwseAdapter

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _fixture_json(name: str) -> dict[str, object]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _adapter_with_handler(handler: httpx.MockTransport) -> TwseAdapter:
    client = RateLimitedClient(
        base_url="https://www.twse.com.tw",
        min_interval_seconds=0.0,
        transport=handler,
        sleep_fn=lambda _seconds: None,
    )
    return TwseAdapter(client=client)


def test_get_daily_bars_parses_fixture_and_skips_no_trade_rows() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["stockNo"] == "2330"
        return httpx.Response(200, json=payload)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    result = adapter.get_daily_bars("2330", date(2024, 1, 1), date(2024, 1, 31))

    assert result.status is DataStatus.FRESH
    assert result.source == "twse"
    assert result.as_of.tzinfo is not None
    # The 113/01/04 row is all "--" placeholders and must be skipped, not fabricated.
    expected_dates = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 5)]
    assert [bar.date for bar in result.bars] == expected_dates
    first = result.bars[0]
    assert first.symbol == "2330"
    assert first.market == "TW"
    assert first.currency == "TWD"
    assert first.volume == 41_393_088
    assert str(first.open) == "594.00"
    assert first.source == "twse"


def test_get_daily_bars_filters_to_requested_range() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    result = adapter.get_daily_bars("2330", date(2024, 1, 2), date(2024, 1, 2))
    assert [bar.date for bar in result.bars] == [date(2024, 1, 2)]


def test_returns_unavailable_on_transport_error_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    client = RateLimitedClient(
        base_url="https://www.twse.com.tw",
        max_retries=1,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _seconds: None,
    )
    adapter = TwseAdapter(client=client)
    result = adapter.get_daily_bars("2330", date(2024, 1, 1), date(2024, 1, 31))
    assert result.status is DataStatus.UNAVAILABLE
    assert result.bars == []
    assert result.source == "twse"


def test_returns_unavailable_when_stat_not_ok() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"stat": "很抱歉，沒有符合條件的資料！"})

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    result = adapter.get_daily_bars("9999", date(2024, 1, 1), date(2024, 1, 31))
    assert result.status is DataStatus.UNAVAILABLE
    assert result.bars == []


_NO_DATA = {"stat": "很抱歉，沒有符合條件的資料!", "total": 0}


def test_unknown_symbol_stops_after_probe_months_instead_of_walking_whole_range() -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["date"])
        return httpx.Response(200, json=_NO_DATA)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    result = adapter.get_daily_bars("9998", date(2023, 1, 1), date(2024, 12, 31))

    assert result.status is DataStatus.UNAVAILABLE
    assert result.bars == []
    # Newest month first, and only the probe window is asked (24 months in range).
    assert requested == ["20241201", "20241101", "20241001"]


def test_probe_window_does_not_cut_a_symbol_that_has_recent_data() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["date"])
        if request.url.params["date"] == "20240101":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, json=_NO_DATA)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    # Data in the newest month: the probe window never triggers, every month in
    # the range is still asked (newest first).
    result = adapter.get_daily_bars("2330", date(2023, 11, 1), date(2024, 1, 31))
    assert requested == ["20240101", "20231201", "20231101"]
    assert len(result.bars) == 3


def test_recent_empty_month_then_data_keeps_walking() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["date"])
        if request.url.params["date"] == "20240101":
            return httpx.Response(200, json=payload)
        return httpx.Response(200, json=_NO_DATA)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    # Two empty months at the head (below the probe limit), then data: all asked.
    result = adapter.get_daily_bars("2330", date(2024, 1, 1), date(2024, 3, 31))
    assert requested == ["20240301", "20240201", "20240101"]
    assert len(result.bars) == 3


def _throttle_adapter(handler: httpx.MockTransport, sleeps: list[float]) -> TwseAdapter:
    client = RateLimitedClient(
        base_url="https://www.twse.com.tw",
        min_interval_seconds=0.0,
        transport=handler,
        sleep_fn=lambda _seconds: None,
    )
    return TwseAdapter(client=client, sleep_fn=sleeps.append)


def test_http_307_is_retried_once_after_a_pause_and_recovers_complete() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")
    calls = 0
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(307, headers={"location": "https://www.twse.com.tw/x"})
        return httpx.Response(200, json=payload)

    adapter = _throttle_adapter(httpx.MockTransport(handler), sleeps)
    result = adapter.get_daily_bars("2330", date(2024, 1, 1), date(2024, 1, 31))

    assert calls == 2
    assert sleeps == [2.0]
    assert result.complete is True
    assert len(result.bars) == 3


def test_persistent_307_stops_walk_and_reports_partial_without_following() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")
    requested: list[str] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["date"])
        if request.url.params["date"] == "20240201":
            return httpx.Response(307, headers={"location": "https://elsewhere.invalid/"})
        return httpx.Response(200, json=payload)

    adapter = _throttle_adapter(httpx.MockTransport(handler), sleeps)
    result = adapter.get_daily_bars("2330", date(2023, 12, 1), date(2024, 3, 31))

    # March OK, February throttled twice -> walk stops; Jan/Dec never asked.
    assert requested == ["20240301", "20240201", "20240201"]
    assert result.complete is False
    assert result.status is DataStatus.FRESH
    assert all(bar.source == "twse" for bar in result.bars)


def test_non_throttle_http_error_still_skips_month_and_continues() -> None:
    payload = _fixture_json("twse_stock_day_2330_202401.json")
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["date"])
        if request.url.params["date"] == "20240201":
            return httpx.Response(404)
        return httpx.Response(200, json=payload)

    adapter = _adapter_with_handler(httpx.MockTransport(handler))
    result = adapter.get_daily_bars("2330", date(2023, 12, 1), date(2024, 3, 31))
    assert requested == ["20240301", "20240201", "20240101", "20231201"]
    assert result.complete is False
