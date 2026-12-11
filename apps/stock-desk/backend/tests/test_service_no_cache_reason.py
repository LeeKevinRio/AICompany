"""RC-1636 (1): the reason an empty answer states when every rung was silent.

risk-compliance-officer RC-1640 approved the sentence verbatim; RC-1643 fixed
where and when it is set (only the empty return of ``_fall_back_to_cache``,
only with ``combined is None and refusal is None``) and RC-1644 listed the
guards G-1 to G-11 kept here. Every test is offline: ``tmp_path`` caches and
``httpx.MockTransport`` for the real TW adapters.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.data.cache import PriceBarCache
from app.data.gate_wording import UNIT_MISSING_REASON_TW
from app.data.http import RateLimitedClient
from app.data.interface import DataStatus, MarketDataProvider, PriceBar, ProviderResult
from app.data.providers.finmind import TOKEN_ENV_VAR, FinMindAdapter
from app.data.providers.tpex import TpexAdapter
from app.data.providers.twse import TwseAdapter
from app.data.service import (
    CACHE_ONLY_MISS_REASON,
    COOLDOWN_NO_CACHE_REASON,
    NO_CACHE_FETCH_FAILED_REASON,
    RECENT_ATTEMPT_FAILED_REASON,
    UNEXPECTED_ERROR_REASON,
    MarketDataService,
    _combine_reasons,
)
from tests.market_service_helpers import equity_service, index_service

NEW = NO_CACHE_FETCH_FAILED_REASON
NEW_NAME = "NO_CACHE_FETCH_FAILED_REASON"
APP_DIR = Path(__file__).resolve().parents[1] / "app"
SERVICE_PY = APP_DIR / "data" / "service.py"

START = date(2024, 1, 1)
END = date(2024, 1, 31)
#: Wed 2024-01-03 16:00 Taipei: after the TW close and the publish cutoff.
AFTER_CLOSE = datetime(2024, 1, 3, 8, 0, tzinfo=UTC)
SHARED_PREFIX = "本機尚無此標的的日線資料"


def _bar(day: date, *, source: str = "twse", currency: str = "TWD") -> PriceBar:
    bar = PriceBar(
        symbol="2330",
        market="TW",
        date=day,
        open=Decimal("594"),
        high=Decimal("598"),
        low=Decimal("590"),
        close=Decimal("594"),
        volume=1000,
        currency="TWD",
        as_of=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
        source=source,
    )
    # ``PriceBar`` refuses a blank currency; a source can still declare one.
    return bar.model_copy(update={"currency": currency})


class _Rung(MarketDataProvider):
    """A rung with a fixed answer: ``bars`` when given, else empty with ``reason``."""

    def __init__(
        self,
        source_id: str,
        *,
        bars: list[PriceBar] | None = None,
        reason: str | None = None,
        raises: bool = False,
    ) -> None:
        self.source_id = source_id  # type: ignore[misc]
        self._bars = bars or []
        self._reason = reason
        self._raises = raises
        self.calls = 0

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        self.calls += 1
        if self._raises:
            raise RuntimeError("provider bug")
        return ProviderResult(
            bars=self._bars,
            status=DataStatus.FRESH if self._bars else DataStatus.UNAVAILABLE,
            as_of=AFTER_CLOSE,
            source=self.source_id if self._bars else "none",
            staleness_minutes=0 if self._bars else None,
            reason=None if self._bars else self._reason,
        )


class _NamelessRung(MarketDataProvider):
    """A provider class that never declared ``source_id``: a refusal gets no sentence."""

    def __init__(self, bars: list[PriceBar]) -> None:
        self._bars = bars

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        return ProviderResult(
            bars=self._bars, status=DataStatus.FRESH, as_of=AFTER_CLOSE, source="nameless"
        )


def _equity(
    tmp_path: Path,
    primary: MarketDataProvider,
    *backups: MarketDataProvider,
    clock: Callable[[], datetime] = lambda: AFTER_CLOSE,
    cache_first: bool = True,
) -> MarketDataService:
    return equity_service(
        primary=primary,
        backups=list(backups),
        cache=PriceBarCache(db_path=tmp_path / "cache.db"),
        clock=clock,
        cache_first=cache_first,
    )


# --- G-1 to G-3: the constant itself -------------------------------------------------------


def test_g1_the_sentence_is_the_rc1640_wording_verbatim() -> None:
    assert NEW == "本機尚無此標的的日線資料，這次向來源取得資料也未成功。"


def test_g2_the_three_no_data_sentences_share_one_prefix() -> None:
    assert NEW.startswith(SHARED_PREFIX + "，")
    assert COOLDOWN_NO_CACHE_REASON.startswith(SHARED_PREFIX + "，")
    assert CACHE_ONLY_MISS_REASON.startswith(SHARED_PREFIX + "；")


@pytest.mark.parametrize(
    "word",
    [
        *("冷卻", "快取", "重試", "稍後", "很快", "網路"),
        *("連線", "代號", "下市", "token", "失敗", "可用"),
    ],
)
def test_g3_the_sentence_guesses_no_cause_and_promises_nothing(word: str) -> None:
    assert word not in NEW


def test_g3_the_sentence_is_one_closed_sentence_without_placeholders() -> None:
    assert NEW.count("。") == 1
    assert NEW.endswith("。")
    assert "{" not in NEW and "}" not in NEW


# --- G-5: a stated reason is passed on unchanged ---------------------------------------------


def test_g5_a_rung_that_states_a_reason_keeps_it_and_nothing_is_added(tmp_path: Path) -> None:
    stated = "來源暫時無法回應。"
    service = _equity(tmp_path, _Rung("twse", reason=stated), _Rung("finmind"))

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.status is DataStatus.UNAVAILABLE
    assert result.reason == _combine_reasons([stated])
    assert NEW not in (result.reason or "")


def test_g5_an_unexpected_error_keeps_its_own_sentence_and_nothing_is_added(
    tmp_path: Path,
) -> None:
    service = _equity(tmp_path, _Rung("twse", raises=True), _Rung("finmind"))

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.status is DataStatus.UNAVAILABLE
    assert result.reason == _combine_reasons([UNEXPECTED_ERROR_REASON.format(provider="twse")])
    assert NEW not in (result.reason or "")


# --- G-6: a W-c' refusal is worded by load_bars (W-d), never by this sentence ----------------


def test_g6_a_w_c_prime_without_a_sentence_carries_no_reason(tmp_path: Path) -> None:
    service = _equity(tmp_path, _NamelessRung([_bar(date(2024, 1, 2), currency="")]))

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.status is DataStatus.UNAVAILABLE and result.bars == []
    assert result.rejection == "unit_missing"
    assert result.reason is None


def test_g6_a_w_c_prime_with_a_sentence_carries_only_that_sentence(tmp_path: Path) -> None:
    service = _equity(tmp_path, _Rung("twse", bars=[_bar(date(2024, 1, 2), currency=" ")]))

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.rejection == "unit_missing"
    assert result.reason == UNIT_MISSING_REASON_TW.format(provider="twse")
    assert result.reason is not None and NEW not in result.reason


# --- G-7: a rung left with only an unfinished session's bar ---------------------------------


def test_g7_a_rung_whose_only_bar_is_still_trading_gets_the_sentence(tmp_path: Path) -> None:
    # Tue 2024-01-02 10:00 Taipei: mid-session, so that day's bar is dropped.
    tuesday = date(2024, 1, 2)
    service = _equity(
        tmp_path,
        _Rung("yfinance", bars=[_bar(tuesday, source="yfinance")]),
        clock=lambda: datetime(2024, 1, 2, 2, 0, tzinfo=UTC),
    )

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.status is DataStatus.UNAVAILABLE and result.bars == []
    assert result.rejection is None
    assert result.reason == NEW


# --- G-8: the three sentences already approved are unaffected -------------------------------


def test_g8_silent_rungs_with_a_cache_still_say_the_cache_is_served(tmp_path: Path) -> None:
    cache = PriceBarCache(db_path=tmp_path / "cache.db")
    cache.put(
        [_bar(date(2024, 1, 2))], source="twse", fetched_at=datetime(2024, 1, 2, 10, tzinfo=UTC)
    )
    service = equity_service(
        primary=_Rung("twse"), cache=cache, clock=lambda: AFTER_CLOSE, cache_first=True
    )

    result = service.get_daily_bars("2330", "TW", START, END)

    assert result.status is DataStatus.CACHED_STALE
    assert result.reason == RECENT_ATTEMPT_FAILED_REASON


def test_g8_a_second_click_inside_the_cooldown_gets_the_cooldown_sentence(
    tmp_path: Path,
) -> None:
    now = {"at": AFTER_CLOSE}
    primary = _Rung("twse")
    service = _equity(tmp_path, primary, clock=lambda: now["at"])

    first = service.get_daily_bars("2330", "TW", START, END)
    now["at"] = datetime(2024, 1, 3, 8, 20, tzinfo=UTC)  # inside TW's 1h cooldown
    second = service.get_daily_bars("2330", "TW", START, END)

    assert first.reason == NEW
    assert primary.calls == 1
    assert second.reason == COOLDOWN_NO_CACHE_REASON.format(minutes=20, cooldown_hours=1)
    assert NEW not in second.reason


def test_g8_a_cache_only_miss_still_says_no_source_was_asked(tmp_path: Path) -> None:
    primary = _Rung("twse")
    service = _equity(tmp_path, primary)

    result = service.get_cached_bars("2330", "TW", START, END)

    assert primary.calls == 0
    assert result.reason == CACHE_ONLY_MISS_REASON


# --- G-9: the index scope states it too (RC-1643 (3)) ---------------------------------------


def test_g9_the_index_scope_gets_the_sentence_when_every_rung_was_silent(
    tmp_path: Path,
) -> None:
    service = index_service(
        primary=_Rung("yfinance"),
        cache=PriceBarCache(db_path=tmp_path / "cache.db"),
        clock=lambda: AFTER_CLOSE,
        cache_first=True,
    )

    result = service.get_daily_bars("^TWII", "TW", START, END)

    assert result.status is DataStatus.UNAVAILABLE and result.bars == []
    assert result.source == "none"
    assert result.rejection is None
    assert result.reason == NEW


# --- G-10: the real TW ladder behind httpx.MockTransport ------------------------------------

Handler = Callable[[httpx.Request], httpx.Response]


def _client(base_url: str, handler: Handler) -> RateLimitedClient:
    return RateLimitedClient(
        base_url=base_url,
        min_interval_seconds=0.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _seconds: None,
    )


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("offline", request=request)


def _twse_unknown(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"stat": "很抱歉，沒有符合條件的資料!"})


def _tpex_unknown(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"stat": "ok", "tables": []})


def _finmind_empty(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"status": 200, "data": []})


@pytest.mark.parametrize(
    ("symbol", "handlers", "token"),
    [
        pytest.param(
            "2330", (_unreachable, _unreachable, _unreachable), "fake-test-token", id="offline"
        ),
        pytest.param(
            "9999", (_twse_unknown, _tpex_unknown, _finmind_empty), "fake-test-token", id="unknown"
        ),
        pytest.param("2330", (_unreachable, _unreachable, _unreachable), None, id="no-token"),
    ],
)
def test_g10_the_real_tw_ladder_failing_without_a_cache_gets_the_sentence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    symbol: str,
    handlers: tuple[Handler, Handler, Handler],
    token: str | None,
) -> None:
    if token is None:
        monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(TOKEN_ENV_VAR, token)
    twse, tpex, finmind = handlers
    service = _equity(
        tmp_path,
        TwseAdapter(client=_client("https://www.twse.com.tw", twse)),
        TpexAdapter(client=_client("https://www.tpex.org.tw", tpex)),
        FinMindAdapter(client=_client("https://api.finmindtrade.com", finmind)),
        clock=lambda: datetime(2024, 1, 10, 8, 0, tzinfo=UTC),
    )

    result = service.get_daily_bars(symbol, "TW", date(2023, 10, 1), date(2024, 1, 10))

    assert result.status is DataStatus.UNAVAILABLE
    assert result.source == "none"
    assert result.rejection is None
    assert result.reason == NEW


# --- G-11: one caller, one use --------------------------------------------------------------


def _innermost_owner(tree: ast.AST, target: ast.AST) -> str | None:
    owner: str | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and any(c is target for c in ast.walk(node)):
            owner = node.name  # ast.walk is breadth-first: the last match is innermost
    return owner


def test_g11_fall_back_to_cache_has_exactly_one_caller_in_get_daily_bars() -> None:
    source = SERVICE_PY.read_text(encoding="utf-8")
    assert source.count("self._fall_back_to_cache(") == 1
    tree = ast.parse(source)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "_fall_back_to_cache"
    ]
    assert len(calls) == 1
    assert _innermost_owner(tree, calls[0]) == "get_daily_bars"


def test_g11_the_sentence_is_defined_once_and_used_once_in_product_code() -> None:
    pattern = re.compile(rf"\b{NEW_NAME}\b")
    hits = {
        path.relative_to(APP_DIR).as_posix(): len(pattern.findall(path.read_text("utf-8")))
        for path in sorted(APP_DIR.rglob("*.py"))
    }
    assert {name: count for name, count in hits.items() if count} == {"data/service.py": 2}

    tree = ast.parse(SERVICE_PY.read_text(encoding="utf-8"))
    definitions = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == NEW_NAME for t in node.targets)
    ]
    uses = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id == NEW_NAME and isinstance(node.ctx, ast.Load)
    ]
    assert len(definitions) == 1
    assert len(uses) == 1
    assert _innermost_owner(tree, uses[0]) == "_fall_back_to_cache"
