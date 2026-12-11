"""The US ladder as assembled: five layers, and the reason that comes back.

ADR-0005 決策四 defines the US chain as ``TTL 內快取 -> Alpha Vantage ->
yfinance -> 任何快取（含過期）-> unavailable``. Each rung is exercised here with
fake providers, plus the two properties the assembly exists to guarantee:

* ``cache_first`` is what makes layer 0 real; since ADR-0009 every ladder
  runs it under the session rule (TW included).
* whatever reason a rung gave for declining (quota spent, no API key, source
  unreachable) has to survive all the way to what the API layer shows. Losing
  it turns three very different situations into one opaque "no data".
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.data.cache import PriceBarCache
from app.data.interface import (
    DataStatus,
    MarketDataProvider,
    PriceBar,
    ProviderResult,
)
from app.data.service import (
    NO_CACHE_FETCH_FAILED_REASON,
    RECENT_ATTEMPT_FAILED_REASON,
    MarketDataService,
)
from app.services.market import load_bars
from tests.api_helpers import recent_bars, trending_closes
from tests.market_service_helpers import equity_service

_END = date(2026, 7, 26)
_START = _END - timedelta(days=100)
_NOW = datetime(2026, 7, 26, 6, 0, tzinfo=UTC)

QUOTA_SPENT = "Alpha Vantage 今日查詢額度已用罄，本次不呼叫主來源，請由備援來源接手。"
NO_API_KEY = "Alpha Vantage API key 尚未設定，暫不可用。"
YF_DOWN = "yfinance 連線逾時或發生錯誤，暫不可用。"


class FakeProvider(MarketDataProvider):
    """A provider that either answers or declines with a stated reason."""

    def __init__(
        self,
        source_id: str,
        *,
        bars: list[PriceBar] | None = None,
        reason: str | None = None,
        raises: bool = False,
    ) -> None:
        # ``source_id`` is a ClassVar on the ABC; per-instance ids are what
        # make a two-provider ladder legible in one test file.
        self.source_id = source_id  # type: ignore[misc]
        self._bars = bars or []
        self._reason = reason
        self._raises = raises
        self.calls = 0

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        self.calls += 1
        if self._raises:
            raise RuntimeError("boom")
        if not self._bars:
            return ProviderResult(
                bars=[],
                status=DataStatus.UNAVAILABLE,
                as_of=_NOW,
                source=self.source_id,
                staleness_minutes=None,
                reason=self._reason,
            )
        return ProviderResult(
            bars=[bar for bar in self._bars if start <= bar.date <= end],
            status=DataStatus.FRESH,
            as_of=_NOW,
            source=self.source_id,
            staleness_minutes=0,
        )


def _us_bars(count: int = 20) -> list[PriceBar]:
    return recent_bars(
        trending_closes(count), symbol="AAPL", market="US", source="fake_us", end=_END
    )


def _us_service(
    tmp_path: Path,
    *,
    primary: FakeProvider,
    backup: FakeProvider,
    cache: PriceBarCache | None = None,
    clock: datetime = _NOW,
) -> MarketDataService:
    """The US ladder exactly as ``app/api/deps.py`` composes it."""
    return equity_service(
        primary=primary,
        backups=[backup],
        cache=cache or PriceBarCache(db_path=tmp_path / "us.db"),
        clock=lambda: clock,
        cache_first=True,
    )


# --- The ladder, rung by rung ------------------------------------------------


def test_the_primary_answers_and_is_reported_fresh(tmp_path: Path) -> None:
    primary = FakeProvider("alpha_vantage", bars=_us_bars())
    backup = FakeProvider("yfinance", bars=_us_bars())
    result = _us_service(tmp_path, primary=primary, backup=backup).get_daily_bars(
        "AAPL", "US", _START, _END
    )
    assert result.status is DataStatus.FRESH
    assert result.source == "alpha_vantage"
    assert backup.calls == 0


def test_a_spent_quota_degrades_to_yfinance(tmp_path: Path) -> None:
    primary = FakeProvider("alpha_vantage", reason=QUOTA_SPENT)
    backup = FakeProvider("yfinance", bars=_us_bars())
    result = _us_service(tmp_path, primary=primary, backup=backup).get_daily_bars(
        "AAPL", "US", _START, _END
    )
    assert result.status is DataStatus.BACKUP
    assert result.source == "yfinance"
    # A rung that answered has nothing to explain.
    assert result.reason is None


def test_both_sources_down_falls_back_to_the_cache_with_the_reasons(
    tmp_path: Path,
) -> None:
    cache = PriceBarCache(db_path=tmp_path / "us.db")
    cache.put(_us_bars(), source="fake_us", fetched_at=_NOW - timedelta(days=3))
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", reason=NO_API_KEY),
        backup=FakeProvider("yfinance", reason=YF_DOWN),
        cache=cache,
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.status is DataStatus.CACHED_STALE
    assert result.is_within_ttl is False
    assert result.reason is not None
    # Both rungs' own wording, in ladder order: "served from cache" alone does
    # not say whether the key is missing or the vendor is down.
    assert NO_API_KEY.rstrip("。") in result.reason
    assert YF_DOWN.rstrip("。") in result.reason


def test_stated_reasons_on_a_cache_fallback_are_passed_on_verbatim(tmp_path: Path) -> None:
    """風控 F11-W-38(a): when a rung said why, the cached answer says exactly that.

    The failed-attempt sentence fills a silence only; it is never prepended to
    reasons the providers gave (those combined strings are already approved).
    """
    cache = PriceBarCache(db_path=tmp_path / "us.db")
    cache.put(_us_bars(), source="fake_us", fetched_at=_NOW - timedelta(days=3))
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", reason=NO_API_KEY),
        backup=FakeProvider("yfinance", reason=YF_DOWN),
        cache=cache,
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.status is DataStatus.CACHED_STALE
    assert result.reason == (
        "Alpha Vantage API key 尚未設定，暫不可用。 yfinance 連線逾時或發生錯誤，暫不可用。"
    )
    assert RECENT_ATTEMPT_FAILED_REASON.rstrip("。") not in result.reason


def test_nothing_anywhere_is_unavailable_carrying_every_reason(tmp_path: Path) -> None:
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", reason=NO_API_KEY),
        backup=FakeProvider("yfinance", reason=YF_DOWN),
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.status is DataStatus.UNAVAILABLE
    assert result.bars == []
    assert result.reason is not None
    assert NO_API_KEY.rstrip("。") in result.reason
    assert YF_DOWN.rstrip("。") in result.reason


def test_a_provider_that_raises_is_reported_not_hidden(tmp_path: Path) -> None:
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", raises=True),
        backup=FakeProvider("yfinance", reason=YF_DOWN),
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.reason is not None
    assert "alpha_vantage" in result.reason
    assert "非預期錯誤" in result.reason


def test_a_silent_provider_states_only_the_failed_attempt(tmp_path: Path) -> None:
    """A provider that degrades without a word is that provider's gap.

    The service must not fill the silence with a guess about why. Per RC-1640
    (風控 2026-12-11; assertion change accepted in RC-1695) it does state what it
    knows itself once the ladder has run with nothing cached -- no local series,
    and this attempt did not succeed -- the empty-answer counterpart of
    F11-W-38 below. It still names no cause (仍然不寫出原因): the reason is the
    approved sentence in full, so any added word, a guessed cause included,
    fails this test.
    """
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage"),
        backup=FakeProvider("yfinance"),
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.status is DataStatus.UNAVAILABLE
    assert result.rejection is None
    assert result.reason == NO_CACHE_FETCH_FAILED_REASON


def test_a_silent_ladder_falling_back_to_the_cache_states_the_failed_attempt(
    tmp_path: Path,
) -> None:
    """風控 F11-W-38(a)/(c): the first click after a silent failure says it failed.

    No cause is invented -- the providers gave none -- but the service itself
    knows the live ask just failed and the answer is the cache. Without this
    only the *next* click (inside the cooldown) said so. The age is still the
    rows' real fetch time, never the failed attempt's (風控 R-10).
    """
    fetched_at = _NOW - timedelta(days=3)
    cache = PriceBarCache(db_path=tmp_path / "us.db")
    cache.put(_us_bars(), source="fake_us", fetched_at=fetched_at)
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage"),
        backup=FakeProvider("yfinance"),
        cache=cache,
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert result.status is DataStatus.CACHED_STALE
    assert result.is_within_ttl is False
    assert result.reason == RECENT_ATTEMPT_FAILED_REASON
    assert result.as_of == fetched_at
    assert result.staleness_minutes == 3 * 24 * 60


# --- Layer 0, and the TW behaviour it must not touch -------------------------


def test_layer_zero_serves_a_fresh_cache_without_spending_quota(tmp_path: Path) -> None:
    primary = FakeProvider("alpha_vantage", bars=_us_bars())
    backup = FakeProvider("yfinance", bars=_us_bars())
    service = _us_service(tmp_path, primary=primary, backup=backup)

    service.get_daily_bars("AAPL", "US", _START, _END)
    assert primary.calls == 1
    result = service.get_daily_bars("AAPL", "US", _START, _END)

    # The second read never reaches Alpha Vantage: this is the whole reason
    # layer 0 exists (a page reload must not burn a day's budget).
    assert primary.calls == 1
    assert result.status is DataStatus.CACHED_STALE
    assert result.is_within_ttl is True


def test_a_cache_short_of_a_session_does_not_short_circuit_the_ladder(tmp_path: Path) -> None:
    """ADR-0009: age alone is not the test -- a missing published session is."""
    cache = PriceBarCache(db_path=tmp_path / "us.db")
    # Cached and last checked three days ago, and the series stops three
    # sessions before the latest one the market has published.
    stale_end = _END - timedelta(days=5)
    old_bars = recent_bars(trending_closes(20), symbol="AAPL", market="US", end=stale_end)
    cache.put(old_bars, source="fake_us", fetched_at=_NOW - timedelta(days=3))
    cache.record_fetch("AAPL", "US", start=_START, end=_END, fetched_at=_NOW - timedelta(days=3))
    primary = FakeProvider("alpha_vantage", bars=_us_bars())
    service = _us_service(
        tmp_path,
        primary=primary,
        backup=FakeProvider("yfinance"),
        cache=cache,
    )
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert primary.calls == 1
    assert result.status is DataStatus.FRESH


def test_an_old_cache_that_holds_the_latest_session_is_still_current(tmp_path: Path) -> None:
    """ADR-0009 supersedes the 24h TTL: a Friday fetch is current on Sunday."""
    cache = PriceBarCache(db_path=tmp_path / "us.db")
    cache.put(_us_bars(), source="fake_us", fetched_at=_NOW - timedelta(days=2))
    cache.record_fetch("AAPL", "US", start=_START, end=_END, fetched_at=_NOW - timedelta(days=2))
    primary = FakeProvider("alpha_vantage", bars=_us_bars())
    service = _us_service(tmp_path, primary=primary, backup=FakeProvider("yfinance"), cache=cache)
    result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert primary.calls == 0
    assert result.status is DataStatus.CACHED_STALE
    assert result.is_within_ttl is True


def test_a_ladder_without_layer_zero_still_calls_its_provider_every_time(tmp_path: Path) -> None:
    """``cache_first=False`` keeps the pre-layer-0 ladder (no market uses it now)."""
    primary = FakeProvider("twse", bars=_us_bars())
    service = equity_service(
        primary=primary,
        cache=PriceBarCache(db_path=tmp_path / "tw.db"),
        clock=lambda: _NOW,
    )
    for _ in range(3):
        result = service.get_daily_bars("AAPL", "US", _START, _END)
    assert primary.calls == 3
    assert result.status is DataStatus.FRESH


def test_a_tw_ladder_calls_twse_once_per_published_session(tmp_path: Path) -> None:
    """ADR-0009: the TW ladder runs layer 0 too -- the second click is local."""
    tw_bars = recent_bars(trending_closes(20), symbol="2330", market="TW", end=_END)
    primary = FakeProvider("twse", bars=tw_bars)
    service = equity_service(
        primary=primary,
        cache=PriceBarCache(db_path=tmp_path / "tw.db"),
        clock=lambda: _NOW,
        cache_first=True,
    )
    first = service.get_daily_bars("2330", "TW", _START, _END)
    second = service.get_daily_bars("2330", "TW", _START, _END)
    assert primary.calls == 1
    assert first.status is DataStatus.FRESH
    assert second.status is DataStatus.CACHED_STALE and second.is_within_ttl is True


# --- All the way out to the API's data envelope ------------------------------


def test_the_reason_reaches_the_data_envelope(tmp_path: Path) -> None:
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", reason=QUOTA_SPENT),
        backup=FakeProvider("yfinance", reason=YF_DOWN),
    )
    loaded = load_bars({"US": service}, symbol="AAPL", market="US", start=_START, end=_END)
    meta = loaded.meta()
    assert loaded.bars == []
    assert isinstance(meta["reason"], str)
    # The loader's own sentence stays (it is what every market says), and the
    # data layer's explanation is appended rather than replacing it.
    assert "沒有可用的日線資料" in meta["reason"]
    assert "額度已用罄" in meta["reason"]
    assert "yfinance" in meta["reason"]


def test_the_envelope_reports_ttl_freshness_for_a_layer_zero_hit(tmp_path: Path) -> None:
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", bars=_us_bars()),
        backup=FakeProvider("yfinance"),
    )
    service.get_daily_bars("AAPL", "US", _START, _END)
    meta = load_bars({"US": service}, symbol="AAPL", market="US", start=_START, end=_END).meta()
    # ADR-0005 D-2: both fields, or the reader cannot tell "cached but updated
    # today" from "cached and out of date".
    assert meta["status"] == DataStatus.CACHED_STALE.value
    assert meta["is_within_ttl"] is True


def test_a_live_rung_reports_no_ttl_answer(tmp_path: Path) -> None:
    service = _us_service(
        tmp_path,
        primary=FakeProvider("alpha_vantage", bars=_us_bars()),
        backup=FakeProvider("yfinance"),
    )
    meta = load_bars({"US": service}, symbol="AAPL", market="US", start=_START, end=_END).meta()
    assert meta["status"] == DataStatus.FRESH.value
    assert meta["is_within_ttl"] is None
