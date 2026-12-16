"""TWSE (Taiwan Stock Exchange, 上市) daily bar adapter.

Data source: TWSE "個股日成交資訊" (STOCK_DAY) query. One HTTP call returns
one calendar month of daily bars for a single stock, so a multi-month date
range is fetched with one request per month.

Endpoint (documented per TWSE's public exchangeReport API; queried against
project knowledge on 2026-07-23)::

    GET https://www.twse.com.tw/exchangeReport/STOCK_DAY
        ?response=json&date=YYYYMMDD&stockNo=<symbol>

VERIFICATION STATUS: **2026-08-16 經 CEO 本機真實驗證**
(``work/stock-desk-已知限制與後續.md`` 首輪/二輪記錄，
``work/research/驗證結果-2026-08-16.md``) -- ``scripts/verify_market_data.py``
against the live endpoint returned 7 fresh bars with 0% demo/synthetic data,
confirming both the endpoint shape and this adapter's parsing against a real
response. The two-round re-verification additionally cross-checked this
source against FinMind's independent ``TaiwanStockPrice`` feed for three
symbols across seven trading days (21/21 close price + volume pairs matched
exactly, zero tolerance) -- see ``app/data/providers/finmind.py`` for that
source's own header. This adapter is currently used for TW-listed (上市)
symbols only; TPEx (上櫃) is served elsewhere (``app/data/providers/tpex.py``)
and remains unverified per that file's own header.

Response shape (JSON)::

    {
      "stat": "OK",
      "date": "YYYYMMDD",
      "title": "...",
      "fields": ["日期", "成交股數", "成交金額", "開盤價", "最高價",
                 "最低價", "收盤價", "漲跌價差", "成交筆數"],
      "data": [["113/01/02", "41,393,088", "24,585,432,000",
                 "594.00", "598.00", "590.00", "594.00", "+2.00", "12,345"], ...]
    }

Notes:
  - The date column is on the ROC (Minguo) calendar: "113/01/02" ==
    2024-01-02 (year + 1911).
  - Numeric columns use thousands separators, and rows for days with no
    trades use "--" placeholders; such rows are skipped (never fabricated)
    -- they surface as gaps for ``app.data.quality`` to flag if a caller
    supplies a trading calendar.
  - ``stat != "OK"`` (e.g. no data for that month/symbol) is treated as "no
    bars this month", not a hard failure.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, ClassVar

import httpx

from app.data.http import RateLimitedClient
from app.data.interface import DataStatus, MarketDataProvider, PriceBar, ProviderResult
from app.data.providers._util import (
    UnparseableRowError,
    iter_month_starts,
    parse_decimal_cell,
    parse_int_cell,
    parse_roc_date,
)

logger = logging.getLogger(__name__)

TWSE_BASE_URL = "https://www.twse.com.tw"
STOCK_DAY_PATH = "/exchangeReport/STOCK_DAY"
CURRENCY = "TWD"

#: Months are walked newest first. While nothing has been found, this many
#: consecutive "no data" months end the walk: a symbol TWSE does not know (a
#: typo, a delisted code) otherwise costs one throttled request per month of
#: the whole range. The cost is that a stock with no trades at all in the
#: newest months is answered UNAVAILABLE instead of with its older bars.
EMPTY_MONTH_PROBE_LIMIT = 3
#: HTTP statuses read as "slow down" (TWSE answered 307 for some months in the
#: field, 2026-12-16 inventory B-2; the Location was not captured, so the
#: redirect is NOT followed -- it could lead anywhere). One retry after a pause;
#: a second refusal ends the walk rather than hammering a host that is pushing back.
_THROTTLE_STATUSES = frozenset({301, 302, 303, 307, 308, 429})
THROTTLE_PAUSE_SECONDS = 2.0


class TwseAdapter(MarketDataProvider):
    """Primary adapter for TWSE-listed (上市) stocks."""

    source_id: ClassVar[str] = "twse"

    def __init__(
        self,
        client: RateLimitedClient | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client or RateLimitedClient(base_url=TWSE_BASE_URL, min_interval_seconds=0.5)
        self._owns_client = client is None
        self._sleep_fn = sleep_fn

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        now = datetime.now(UTC)
        bars: list[PriceBar] = []
        # ADR-0009: a skipped month makes the answer partial; the service then
        # caches what came back but does not record the range as covered.
        skipped_months = 0
        empty_streak = 0
        try:
            for month_start in reversed(list(iter_month_starts(start, end))):
                response = self._get_month(symbol, month_start)
                if response.status_code in _THROTTLE_STATUSES:
                    logger.warning(
                        "TWSE STOCK_DAY still HTTP %d for %s %s after a pause; "
                        "stopping the walk, the answer is partial",
                        response.status_code,
                        symbol,
                        month_start.isoformat(),
                    )
                    skipped_months += 1
                    break
                if response.status_code != httpx.codes.OK:
                    logger.warning(
                        "TWSE STOCK_DAY returned HTTP %d for %s %s",
                        response.status_code,
                        symbol,
                        month_start.isoformat(),
                    )
                    skipped_months += 1
                    continue
                try:
                    payload = response.json()
                except ValueError:
                    logger.warning(
                        "TWSE STOCK_DAY returned non-JSON body for %s %s",
                        symbol,
                        month_start.isoformat(),
                    )
                    skipped_months += 1
                    continue
                month_bars = self._parse_month(payload, symbol, start, end, now)
                bars.extend(month_bars)
                if bars:
                    continue
                empty_streak = empty_streak + 1 if self._is_no_data(payload) else 0
                if empty_streak >= EMPTY_MONTH_PROBE_LIMIT:
                    logger.info(
                        "TWSE has no data for %s in the %d newest months; not walking further back",
                        symbol,
                        empty_streak,
                    )
                    break
        except httpx.TransportError as exc:
            logger.warning("TWSE STOCK_DAY request failed for %s: %s", symbol, exc)
            return ProviderResult(
                bars=[],
                status=DataStatus.UNAVAILABLE,
                as_of=now,
                source=self.source_id,
                staleness_minutes=None,
            )

        if not bars:
            return ProviderResult(
                bars=[],
                status=DataStatus.UNAVAILABLE,
                as_of=now,
                source=self.source_id,
                staleness_minutes=None,
            )
        bars.sort(key=lambda bar: bar.date)
        return ProviderResult(
            bars=bars,
            status=DataStatus.FRESH,
            as_of=now,
            source=self.source_id,
            staleness_minutes=0,
            complete=skipped_months == 0,
        )

    def _get_month(self, symbol: str, month_start: date) -> httpx.Response:
        """One month's request; a throttle-like status is retried once after a pause."""
        params = {
            "response": "json",
            "date": month_start.strftime("%Y%m%d"),
            "stockNo": symbol,
        }
        response = self._client.get(STOCK_DAY_PATH, params=params)
        if response.status_code in _THROTTLE_STATUSES:
            logger.warning(
                "TWSE STOCK_DAY returned HTTP %d for %s %s; pausing %.1fs before one retry",
                response.status_code,
                symbol,
                month_start.isoformat(),
                THROTTLE_PAUSE_SECONDS,
            )
            self._sleep_fn(THROTTLE_PAUSE_SECONDS)
            response = self._client.get(STOCK_DAY_PATH, params=params)
        return response

    @staticmethod
    def _is_no_data(payload: Any) -> bool:
        """True when TWSE answered the month with its own "no data" statement."""
        return isinstance(payload, dict) and (
            payload.get("stat") != "OK" or not payload.get("data")
        )

    def _parse_month(
        self, payload: Any, symbol: str, start: date, end: date, now: datetime
    ) -> list[PriceBar]:
        if not isinstance(payload, dict) or payload.get("stat") != "OK":
            return []
        rows = payload.get("data") or []
        parsed: list[PriceBar] = []
        for row in rows:
            try:
                bar = self._parse_row(row, symbol, now)
            except UnparseableRowError as exc:
                logger.debug("skipping unparseable TWSE row for %s: %s", symbol, exc)
                continue
            if start <= bar.date <= end:
                parsed.append(bar)
        return parsed

    def _parse_row(self, row: list[str], symbol: str, now: datetime) -> PriceBar:
        if len(row) < 7:
            raise UnparseableRowError(f"row too short: {row!r}")
        trade_date = parse_roc_date(row[0])
        volume = parse_int_cell(row[1])
        open_price = parse_decimal_cell(row[3])
        high_price = parse_decimal_cell(row[4])
        low_price = parse_decimal_cell(row[5])
        close_price = parse_decimal_cell(row[6])
        return PriceBar(
            symbol=symbol,
            market="TW",
            date=trade_date,
            open=open_price,
            high=high_price,
            low=low_price,
            close=close_price,
            volume=volume,
            currency=CURRENCY,
            as_of=now,
            source=self.source_id,
        )
