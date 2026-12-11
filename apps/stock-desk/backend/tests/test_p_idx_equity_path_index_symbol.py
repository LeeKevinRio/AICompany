"""P-IDX: the equity daily-bar path refuses ``^``-prefixed symbols (ADR-0047).

tech-architect ruling of 2026-12-09
(``work/reviews/2026-12-09-TWII個股路徑處置裁定與ADR-0047草案-技術架構.md``):
D-1 to D-6, constraints B-1 to B-8, tests T-1 to T-6. Background:
``work/reviews/2026-12-09-TWII後端行為查證-dev-lead.md`` ([DL-TWII]).
W-e wording and its test requirements: risk-compliance-officer, 2026-12-09
(``work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md``; RC-1540,
RC-1545, RC-1546).

Every database here lives under ``tmp_path``; no source is reached.
"""

from __future__ import annotations

import ast
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.api.deps import get_market_resolver
from app.data.admission import (
    INDEX_SERIES_PREFIX,
    AdmissionReason,
    AdmissionResult,
    admit_any_shape,
    admit_equity_daily_bars,
    admit_symbol,
)
from app.data.cache import CacheReadResult, FetchCoverage, PriceBarCache
from app.data.gate_wording import (
    EQUITY_GATE_WORDING,
    EQUITY_PATH_INDEX_SYMBOL_REASON,
    SYMBOL_NOT_ADMITTED_REASON_TW,
    SYMBOL_NOT_ADMITTED_REASON_US,
)
from app.data.interface import DataStatus, Market, MarketDataProvider, PriceBar, ProviderResult
from app.data.service import (
    COOLDOWN_NO_CACHE_REASON,
    RECENT_ATTEMPT_FAILED_REASON,
    MarketDataService,
)
from app.main import app
from app.positions.models import INDEX_SYMBOL_PREFIX, INDEX_SYMBOL_REJECTED_MESSAGE
from app.services.market import NO_BARS_REASON, PROVIDER_REASON_PREFIX, load_bars
from tests.conftest import ApiHarness
from tests.import_graph import APP_ROOT, imported_modules
from tests.market_service_helpers import build_service, equity_service, index_service
from tests.test_rules_invalidation_wording import FRONTEND_FORBIDDEN_TERMS

#: Wednesday 2024-01-10, 18:00 in Taipei: after the TW close.
NOW = datetime(2024, 1, 10, 10, 0, tzinfo=UTC)
START, END = date(2024, 1, 1), date(2024, 1, 10)
#: Weekdays the index path last answered for, a full session behind ``END``.
STALE_DAYS = [date(2024, 1, d) for d in (2, 3, 4, 5, 8, 9)]
#: The bar a live spy answers with: a session closed in both markets at ``NOW``.
LIVE_DAY = date(2024, 1, 9)

#: The approved sentences, written out here so the comparisons below do not
#: lean on the constants under test. The verbatim locks in T-6 spell them out
#: again inline (RC-1546 point 1).
W_E_TEXT = (
    "此代號以「^」開頭，本系統的個股日線不處理這種形式，未向任何來源查詢。"
    "這種寫法通常是指數，系統無法逐一分辨。"
)
W_A_TEXT = (
    "本系統只查詢這種形式的美股代號：1 至 5 個英文字母，可接單一字母的類別字尾（如 BRK.B）；"
    "此代號不在其內，未向任何來源查詢。帶其他字尾的代號可能是外國交易所的掛牌（價格單位未必是美元），"
    "也可能是特別股等美國商品，系統無法逐一分辨。"
)
W_B_TEXT = (
    "此台股代號是「數字後接英文字母 K」的形式，本系統不處理這種形式，未向任何來源查詢。"
    "這類代號可能是以外幣計價的掛牌商品，價格單位未必是新台幣。"
)


# --- fixtures and spies ----------------------------------------------------------------------


def _index_bar(symbol: str, market: Market, day: date, *, as_of: datetime = NOW) -> PriceBar:
    """A bar in the shape the index path writes it: yfinance, the market's currency."""
    return PriceBar(
        symbol=symbol,
        market=market,
        date=day,
        open=Decimal("17000"),
        high=Decimal("17100"),
        low=Decimal("16900"),
        close=Decimal("17050"),
        volume=1,
        currency="TWD" if market == "TW" else "USD",
        as_of=as_of,
        source="yfinance",
    )


class _Rung(MarketDataProvider):
    """A live source spy: records every symbol asked, answers with bars or nothing."""

    source_id = "stub"

    def __init__(self, *, answers: bool) -> None:
        self.answers = answers
        self.asked: list[str] = []

    def get_daily_bars(self, symbol: str, start: date, end: date) -> ProviderResult:
        self.asked.append(symbol)
        market: Market = "US" if symbol == "^GSPC" else "TW"
        if not self.answers:
            return ProviderResult(
                bars=[],
                status=DataStatus.UNAVAILABLE,
                as_of=NOW,
                source=self.source_id,
                staleness_minutes=None,
            )
        return ProviderResult(
            bars=[_index_bar(symbol, market, LIVE_DAY)],
            status=DataStatus.FRESH,
            as_of=NOW,
            source=self.source_id,
            staleness_minutes=0,
        )


class _SpyCache(PriceBarCache):
    """Counts every read the service can make of the cache."""

    def __init__(self, db_path: Path) -> None:
        super().__init__(db_path=db_path)
        self.reads = 0

    def get(
        self,
        symbol: str,
        market: Market,
        start: date,
        end: date,
        *,
        now: datetime | None = None,
    ) -> CacheReadResult | None:
        self.reads += 1
        return super().get(symbol, market, start, end, now=now)

    def fetch_coverage(self, symbol: str, market: Market) -> FetchCoverage | None:
        self.reads += 1
        return super().fetch_coverage(symbol, market)

    def last_attempt_at(self, symbol: str, market: Market) -> datetime | None:
        self.reads += 1
        return super().last_attempt_at(symbol, market)

    def last_trade_date(self, symbol: str, market: Market, start: date, end: date) -> date | None:
        self.reads += 1
        return super().last_trade_date(symbol, market, start, end)


def _seed_as_the_index_path(
    cache: PriceBarCache, symbol: str, market: Market, *, days: list[date], fetched_at: datetime
) -> None:
    """Rows, coverage and attempt as the index ladder leaves them after a fetch."""
    cache.put(
        [_index_bar(symbol, market, d) for d in days], source="yfinance", fetched_at=fetched_at
    )
    cache.record_fetch(symbol, market, start=days[0], end=days[-1], fetched_at=fetched_at)
    cache.record_attempt(symbol, market, at=fetched_at)


def _attempt_rows(cache: PriceBarCache, symbol: str, market: Market) -> list[tuple[str]]:
    """The attempt log rows of one series, read straight from the file (not a spied read)."""
    with closing(sqlite3.connect(cache.db_path)) as conn:
        rows: list[tuple[str]] = conn.execute(
            "SELECT last_attempt_at FROM price_bars_attempt_log WHERE symbol = ? AND market = ?",
            (symbol, market),
        ).fetchall()
    return rows


def _template_head(template: str) -> str:
    """The fixed opening of a ``str.format`` template, before its first slot."""
    return template.split("{", 1)[0]


# --- T-1: the admission itself ---------------------------------------------------------------

INDEX_SYMBOLS = [
    pytest.param("^TWII", "TW", id="TWII-TW"),
    pytest.param("^GSPC", "US", id="GSPC-US"),
    pytest.param(" ^TWII", "TW", id="leading-space-TW"),
    pytest.param("^", "TW", id="bare-caret-TW"),
    # D-1 is market-independent: the same refusal whichever market is named.
    pytest.param("^TWII", "US", id="TWII-US"),
    pytest.param("^GSPC", "TW", id="GSPC-TW"),
    pytest.param("\t^gspc \n", "US", id="whitespace-lower-US"),
    pytest.param("^", "US", id="bare-caret-US"),
]

EQUITY_SYMBOLS = [
    ("00679B", "TW"),
    ("00631L", "TW"),
    ("00632R", "TW"),
    ("00635U", "TW"),
    ("0050", "TW"),
    ("2330", "TW"),
    ("AAPL", "US"),
    ("BRK.B", "US"),
]


@pytest.mark.parametrize(("symbol", "market"), INDEX_SYMBOLS)
def test_t1_a_caret_symbol_is_refused_with_the_new_reason(symbol: str, market: str) -> None:
    assert admit_equity_daily_bars(symbol, market) == AdmissionResult(
        admitted=False,
        reason=AdmissionReason.EQUITY_PATH_INDEX_SYMBOL,
        rule_verified=False,
    )


@pytest.mark.parametrize(("symbol", "market"), EQUITY_SYMBOLS)
def test_t1_equity_symbols_are_still_admitted(symbol: str, market: str) -> None:
    assert admit_equity_daily_bars(symbol, market) == AdmissionResult(
        admitted=True, reason=AdmissionReason.ADMITTED, rule_verified=False
    )


@pytest.mark.parametrize("symbol", ["00700K", "00636K", "2330k"])
def test_t1_digits_and_k_keep_their_own_reason(symbol: str) -> None:
    result = admit_equity_daily_bars(symbol, "TW")
    assert result.admitted is False
    assert result.reason is AdmissionReason.TW_FOREIGN_CURRENCY_UNIT


@pytest.mark.parametrize("symbol", ["TSCO.LON", "7203.T", "", "  "])
def test_t1_other_us_refusals_keep_a_w_a_reason(symbol: str) -> None:
    # Non-canonicalisable input (blank) still lands on a W-a reason, as before.
    result = admit_equity_daily_bars(symbol, "US")
    assert result.admitted is False
    assert result.reason in {
        AdmissionReason.US_MULTI_CHAR_SUFFIX,
        AdmissionReason.US_SHAPE_NOT_ADMITTED,
    }


def test_t1_the_full_width_caret_is_a_known_residual() -> None:
    # ADR-0047 consequences: U+FF3E is not checked (no source or directory writes it).
    assert admit_equity_daily_bars("\uff3eTWII", "TW").admitted is True


def test_t1_b2_the_shared_rules_and_the_index_admission_judge_as_before() -> None:
    # D-4 / B-2: the check lives in the equity admission only.
    assert admit_symbol("^TWII", "TW").reason is AdmissionReason.ADMITTED
    assert admit_symbol("^GSPC", "US").reason is AdmissionReason.US_SHAPE_NOT_ADMITTED
    assert admit_any_shape("^TWII", "TW").admitted is True
    assert admit_any_shape("^GSPC", "US").admitted is True
    assert all(
        admit_symbol(s, m).reason is not AdmissionReason.EQUITY_PATH_INDEX_SYMBOL
        for s, m in [("^TWII", "TW"), ("^GSPC", "US"), ("^", "TW"), ("^", "US")]
    )


# --- B-1, B-3: where the check may and may not live ------------------------------------------


def _string_constants(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]


def test_b1_the_service_holds_no_caret_check() -> None:
    service = APP_ROOT / "data" / "service.py"
    assert not [value for value in _string_constants(service) if value.startswith("^")]
    names = {
        n.id if isinstance(n, ast.Name) else n.attr
        for n in ast.walk(ast.parse(service.read_text(encoding="utf-8")))
        if isinstance(n, ast.Name | ast.Attribute)
    }
    assert "INDEX_SERIES_PREFIX" not in names
    assert "startswith" not in names


def test_b3_the_admission_defines_its_own_prefix_and_imports_no_positions() -> None:
    admission = APP_ROOT / "data" / "admission.py"
    assert INDEX_SERIES_PREFIX == "^"
    assert not any(
        m == "app.positions" or m.startswith("app.positions.")
        for m in imported_modules(admission, "app.data.admission")
    )
    for path in sorted((APP_ROOT / "data").rglob("*.py")):
        assert "INDEX_SYMBOL_PREFIX" not in path.read_text(encoding="utf-8"), path


# --- T-2: both service entries, against a cache the index path filled -----------------------


def _equity_service_over(cache: PriceBarCache) -> tuple[_Rung, MarketDataService]:
    rung = _Rung(answers=True)
    return rung, equity_service(primary=rung, cache=cache, clock=lambda: NOW, cache_first=True)


@pytest.mark.parametrize("entry", ["get_daily_bars", "get_cached_bars"])
@pytest.mark.parametrize(("symbol", "market"), [("^TWII", "TW"), ("^GSPC", "US")])
def test_t2_a_caret_symbol_reads_no_cache_asks_no_source_writes_no_attempt(
    tmp_path: Path, entry: str, symbol: str, market: Market
) -> None:
    cache = _SpyCache(tmp_path / "bars.db")
    # Fresh as of NOW: before ADR-0047 the TW layer 0 served exactly these rows.
    _seed_as_the_index_path(cache, symbol, market, days=[*STALE_DAYS, END], fetched_at=NOW)
    attempts_before = _attempt_rows(cache, symbol, market)
    cache.reads = 0
    rung, service = _equity_service_over(cache)

    result = getattr(service, entry)(symbol, market, START, END)

    assert result.bars == []
    assert result.status is DataStatus.UNAVAILABLE
    assert result.rejection == "symbol_not_admitted"
    assert result.reason == W_E_TEXT
    # RC-1546 point 7: nothing on the refusal reads as "a source was asked".
    assert result.source == "none"
    assert result.staleness_minutes is None
    assert rung.asked == []  # provider spy: zero calls
    assert cache.reads == 0  # no cache read of any kind
    assert _attempt_rows(cache, symbol, market) == attempts_before == [(NOW.isoformat(),)]


@pytest.mark.parametrize(("symbol", "market"), [("^TWII", "TW"), ("^GSPC", "US")])
def test_t2_load_bars_passes_w_e_through_alone(tmp_path: Path, symbol: str, market: Market) -> None:
    cache = PriceBarCache(db_path=tmp_path / "bars.db")
    _seed_as_the_index_path(cache, symbol, market, days=[*STALE_DAYS, END], fetched_at=NOW)
    _rung, service = _equity_service_over(cache)

    loaded = load_bars({market: service}, symbol=symbol, market=market, start=START, end=END)

    assert loaded.bars == []
    assert loaded.reason == W_E_TEXT
    assert PROVIDER_REASON_PREFIX not in loaded.reason


# --- RC-1546 point 6: W-a and W-b still answer every other refusal ---------------------------

#: Refused by a market rule, not by D-1: each keeps its market's sentence.
MARKET_RULE_REFUSALS = [
    pytest.param("TSCO.LON", "US", W_A_TEXT, id="US-exchange-suffix-W-a"),
    pytest.param("7203.T", "US", W_A_TEXT, id="US-foreign-suffix-W-a"),
    pytest.param("00700K", "TW", W_B_TEXT, id="TW-digits-K-W-b"),
]


@pytest.mark.parametrize("entry", ["get_daily_bars", "get_cached_bars"])
@pytest.mark.parametrize(("symbol", "market", "expected"), MARKET_RULE_REFUSALS)
def test_rc1546_6_market_rule_refusals_keep_w_a_and_w_b(
    tmp_path: Path, entry: str, symbol: str, market: Market, expected: str
) -> None:
    rung, service = _equity_service_over(_SpyCache(tmp_path / "bars.db"))

    result = getattr(service, entry)(symbol, market, START, END)

    assert result.rejection == "symbol_not_admitted"
    assert result.reason == expected
    assert result.reason != W_E_TEXT
    assert rung.asked == []


# --- T-3: the equity path no longer delays the index path ([DL-TWII] side finding) ------------


@pytest.mark.parametrize("cached", ["nothing_cached", "stale_cache"], ids=str)
def test_t3_an_equity_call_leaves_the_index_cooldown_alone(tmp_path: Path, cached: str) -> None:
    cache = PriceBarCache(db_path=tmp_path / "shared.db")
    if cached == "stale_cache":
        # Last full index fetch two days ago (outside the 1 h cooldown), one session behind.
        _seed_as_the_index_path(
            cache, "^TWII", "TW", days=STALE_DAYS, fetched_at=NOW - timedelta(days=2)
        )
    attempts_before = _attempt_rows(cache, "^TWII", "TW")
    # The equity rungs fail, as TWSE / TPEx / FinMind would for ``^TWII``.
    failing = [_Rung(answers=False) for _ in range(3)]
    equity = equity_service(
        primary=failing[0], backups=failing[1:], cache=cache, clock=lambda: NOW, cache_first=True
    )
    index_rung = _Rung(answers=True)
    index = index_service(primary=index_rung, cache=cache, clock=lambda: NOW, cache_first=True)

    equity.get_daily_bars("^TWII", "TW", START, END)
    attempts_after_equity = _attempt_rows(cache, "^TWII", "TW")
    answer = index.get_daily_bars("^TWII", "TW", START, END)

    # The index layer 0 is not pushed back into the cooldown by an equity attempt.
    assert answer.reason != RECENT_ATTEMPT_FAILED_REASON
    assert not (answer.reason or "").startswith(_template_head(COOLDOWN_NO_CACHE_REASON))
    assert index_rung.asked == ["^TWII"]  # the index path still asks its source
    assert answer.rejection is None
    assert answer.bars != []
    assert attempts_after_equity == attempts_before  # the equity path wrote no attempt
    assert all(rung.asked == [] for rung in failing)


# --- T-4: the three endpoints ---------------------------------------------------------------


@pytest.fixture
def equity_api(api_harness: ApiHarness, tmp_path: Path) -> Iterator[tuple[ApiHarness, list[_Rung]]]:
    """The harness with the real equity ladders over a cache the index path filled.

    The cache holds ``^TWII`` / ``^GSPC`` rows written today, so without ADR-0047
    layer 0 would serve them and ``/api/bars/%5ETWII`` would answer ``ok``.
    """
    cache = PriceBarCache(db_path=tmp_path / "equity_api.db")
    now = datetime.now(UTC)
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(30, -1, -1)]
    series: list[tuple[str, Market]] = [("^TWII", "TW"), ("^GSPC", "US")]
    for symbol, market in series:
        rows = [_index_bar(symbol, market, d, as_of=now) for d in days]
        cache.put(rows, source="yfinance", fetched_at=now)
        cache.record_fetch(symbol, market, start=days[0], end=today, fetched_at=now)
    rungs = [_Rung(answers=True), _Rung(answers=True)]
    tw = equity_service(primary=rungs[0], cache=cache, cache_first=True)
    us = equity_service(primary=rungs[1], cache=cache, cache_first=True)
    app.dependency_overrides[get_market_resolver] = lambda: {"TW": tw, "US": us}
    yield api_harness, rungs  # the harness clears every override on teardown


ENDPOINTS = [
    pytest.param("/api/bars/%5ETWII?market=TW", id="bars-TWII"),
    pytest.param("/api/signals/%5ETWII?market=TW", id="signals-TWII"),
    pytest.param("/api/advice/%5ETWII?market=TW", id="advice-TWII"),
    pytest.param("/api/bars/%5EGSPC?market=US", id="bars-GSPC"),
    pytest.param("/api/signals/%5EGSPC?market=US", id="signals-GSPC"),
    pytest.param("/api/advice/%5EGSPC?market=US", id="advice-GSPC"),
]


@pytest.mark.parametrize("url", ENDPOINTS)
def test_t4_each_endpoint_answers_insufficient_data_with_w_e(
    equity_api: tuple[ApiHarness, list[_Rung]], url: str
) -> None:
    harness, rungs = equity_api

    response = harness.client.get(url)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_data"
    assert body["reason"] == W_E_TEXT
    for other in (W_A_TEXT, W_B_TEXT):
        assert other not in body["reason"]
    assert NO_BARS_REASON.split("{symbol}", 1)[1].strip() not in body["reason"]
    for market, symbol in (("TW", "^TWII"), ("US", "^GSPC")):
        assert NO_BARS_REASON.format(market=market, symbol=symbol) not in body["reason"]
    if url.startswith("/api/bars/"):
        assert body["bars"] == []
        assert body["data"]["bar_count"] == 0
    elif url.startswith("/api/signals/"):
        assert body["signals"] is None
        assert body["benchmark"] is None
    else:
        assert body["advice"] is None
    assert all(rung.asked == [] for rung in rungs)


@pytest.mark.parametrize("endpoint", ["bars", "signals", "advice"])
def test_t4_tw_and_us_caret_symbols_get_the_same_reason(
    equity_api: tuple[ApiHarness, list[_Rung]], endpoint: str
) -> None:
    # RC-1546 point 8: one sentence for every market, at each of the three endpoints.
    harness, _rungs = equity_api

    tw = harness.client.get(f"/api/{endpoint}/%5ETWII?market=TW").json()["reason"]
    us = harness.client.get(f"/api/{endpoint}/%5EGSPC?market=US").json()["reason"]

    assert tw == us == W_E_TEXT


@pytest.mark.parametrize("endpoint", ["bars", "signals", "advice"])
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        pytest.param("TSCO.LON?market=US", W_A_TEXT, id="US-W-a"),
        pytest.param("00700K?market=TW", W_B_TEXT, id="TW-W-b"),
    ],
)
def test_rc1546_6_endpoints_keep_w_a_and_w_b(
    equity_api: tuple[ApiHarness, list[_Rung]], endpoint: str, path: str, expected: str
) -> None:
    harness, rungs = equity_api

    response = harness.client.get(f"/api/{endpoint}/{path}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_data"
    assert body["reason"] == expected
    assert all(rung.asked == [] for rung in rungs)


# --- T-5: the index path still serves ^TWII --------------------------------------------------


@pytest.mark.parametrize(("symbol", "market"), [("^TWII", "TW"), ("^GSPC", "US")])
def test_t5_the_index_service_still_admits_caret_symbols(
    tmp_path: Path, symbol: str, market: Market
) -> None:
    rung = _Rung(answers=True)
    service = index_service(
        primary=rung, cache=PriceBarCache(db_path=tmp_path / "i.db"), clock=lambda: NOW
    )

    result = service.get_daily_bars(symbol, market, START, END)
    cached = service.get_cached_bars(symbol, market, START, END)

    assert rung.asked == [symbol]
    assert result.rejection is None
    assert [bar.symbol for bar in result.bars] == [symbol]
    assert cached.rejection is None
    assert [bar.symbol for bar in cached.bars] == [symbol]
    assert result.reason != W_E_TEXT
    assert cached.reason != W_E_TEXT


@pytest.mark.parametrize("answers", [True, False], ids=["source-answers", "source-fails"])
@pytest.mark.parametrize("cached", ["nothing_cached", "stale_cache"], ids=str)
def test_t5_the_index_service_never_states_w_e_for_twii(
    tmp_path: Path, answers: bool, cached: str
) -> None:
    # RC-1546 point 9: whatever the index path answers for ^TWII, it is not W-e.
    cache = PriceBarCache(db_path=tmp_path / "i.db")
    if cached == "stale_cache":
        _seed_as_the_index_path(
            cache, "^TWII", "TW", days=STALE_DAYS, fetched_at=NOW - timedelta(days=2)
        )
    service = index_service(
        primary=_Rung(answers=answers), cache=cache, clock=lambda: NOW, cache_first=True
    )

    reasons = [
        service.get_daily_bars("^TWII", "TW", START, END).reason,
        service.get_cached_bars("^TWII", "TW", START, END).reason,
        load_bars({"TW": service}, symbol="^TWII", market="TW", start=START, end=END).reason,
    ]

    for reason in reasons:
        assert reason != W_E_TEXT
        assert W_E_TEXT not in (reason or "")


def test_d3_a_service_without_wording_states_no_w_e(tmp_path: Path) -> None:
    # D-3: W-e is equity wording only; a ladder built with ``wording=None`` (the
    # index path's) states nothing even if handed a refusing admission.
    rung = _Rung(answers=True)
    service = build_service(
        primary=rung,
        cache=PriceBarCache(db_path=tmp_path / "w.db"),
        scope="index",
        clock=lambda: NOW,
        admission=admit_equity_daily_bars,
    )

    result = service.get_daily_bars("^TWII", "TW", START, END)

    assert result.rejection == "symbol_not_admitted"
    assert result.reason is None
    assert rung.asked == []


# --- T-6: the W-e constant -------------------------------------------------------------------


def test_t6_w_e_is_locked_verbatim() -> None:
    # RC-1540 / RC-1546 point 1: the right-hand side is the approved text, spelled out.
    assert EQUITY_GATE_WORDING.equity_path_index_symbol == (
        "此代號以「^」開頭，本系統的個股日線不處理這種形式，未向任何來源查詢。"
        "這種寫法通常是指數，系統無法逐一分辨。"
    )
    assert EQUITY_PATH_INDEX_SYMBOL_REASON == (
        "此代號以「^」開頭，本系統的個股日線不處理這種形式，未向任何來源查詢。"
        "這種寫法通常是指數，系統無法逐一分辨。"
    )
    assert "{" not in EQUITY_PATH_INDEX_SYMBOL_REASON


def test_t6_w_e_is_one_str_for_every_market() -> None:
    # RC-1545 point 2: a single ``str``, not a per-market mapping.
    assert type(EQUITY_GATE_WORDING.equity_path_index_symbol) is str
    assert EQUITY_GATE_WORDING.equity_path_index_symbol is EQUITY_PATH_INDEX_SYMBOL_REASON


def test_t6_w_e_names_the_same_prefix_d1_checks() -> None:
    # RC-1546 point 2 (as C-16 ties W-b to TW_SYMBOL_RULE): the prefix D-1 checks,
    # half-width, quoted as it is in the sentence; never the full-width U+FF3E.
    assert INDEX_SERIES_PREFIX == "^"
    assert f"以「{INDEX_SERIES_PREFIX}」開頭" in EQUITY_PATH_INDEX_SYMBOL_REASON
    assert "\uff3e" not in EQUITY_PATH_INDEX_SYMBOL_REASON


@pytest.mark.parametrize("term", ["台股", "美股", "新台幣", "美元"])
def test_t6_w_e_names_no_market(term: str) -> None:
    # RC-1546 point 3: TW and US share the sentence, so it names neither.
    assert term not in EQUITY_PATH_INDEX_SYMBOL_REASON


@pytest.mark.parametrize("term", ["市場基準", "持倉", "請改", "股票或 ETF", "例如"])
def test_t6_w_e_does_not_copy_the_positions_sentence(term: str) -> None:
    # RC-1546 point 4: the tests may import both sides; ``app.data`` still does not (B-3).
    assert INDEX_SYMBOL_PREFIX == INDEX_SERIES_PREFIX
    assert term in INDEX_SYMBOL_REJECTED_MESSAGE  # each phrase is the positions sentence's
    assert term not in EQUITY_PATH_INDEX_SYMBOL_REASON


#: The company's eight forbidden terms for reader-facing wording.
COMPANY_FORBIDDEN_TERMS = (
    "沒有風險",
    "不影響",
    "已解決",
    "安全",
    "推薦",
    "最佳",
    "不用擔心",
    "很快",
)


def _shared_forbidden_terms() -> tuple[str, ...]:
    """Every term in ``shared/forbidden-terms.json``, every category."""
    payload = json.loads(
        (APP_ROOT.parents[1] / "shared" / "forbidden-terms.json").read_text(encoding="utf-8")
    )
    terms = tuple(
        term for key, value in payload.items() if not key.startswith("_") for term in value
    )
    assert terms  # the file was found and read
    return terms


def test_t6_w_e_passes_the_forbidden_term_scans() -> None:
    # RC-1546 point 5.
    shared = _shared_forbidden_terms()
    assert {"保證", "目標價"} <= set(shared)
    terms = set(COMPANY_FORBIDDEN_TERMS) | set(shared) | set(FRONTEND_FORBIDDEN_TERMS)
    assert [term for term in sorted(terms) if term in EQUITY_PATH_INDEX_SYMBOL_REASON] == []


def test_t6_w_e_carries_no_number() -> None:
    # RC-1546 point 5: Arabic and full-width digits and percent signs only. Chinese
    # numerals are not negative characters -- "逐一" is not a threshold (RC-1512).
    assert re.search(r"[0-9０-９]", EQUITY_PATH_INDEX_SYMBOL_REASON) is None
    assert "%" not in EQUITY_PATH_INDEX_SYMBOL_REASON
    assert "％" not in EQUITY_PATH_INDEX_SYMBOL_REASON


def test_t6_w_a_and_w_b_are_locked_verbatim() -> None:
    # RC-1546 point 6: unchanged by P-IDX, the right-hand side spelled out.
    assert SYMBOL_NOT_ADMITTED_REASON_US == (
        "本系統只查詢這種形式的美股代號：1 至 5 個英文字母，可接單一字母的類別字尾（如 BRK.B）；"
        "此代號不在其內，未向任何來源查詢。帶其他字尾的代號可能是外國交易所的掛牌（價格單位未必是美元），"
        "也可能是特別股等美國商品，系統無法逐一分辨。"
    )
    assert SYMBOL_NOT_ADMITTED_REASON_TW == (
        "此台股代號是「數字後接英文字母 K」的形式，本系統不處理這種形式，未向任何來源查詢。"
        "這類代號可能是以外幣計價的掛牌商品，價格單位未必是新台幣。"
    )


def test_t6_w_a_and_w_b_stay_the_market_rule_sentences() -> None:
    assert dict(EQUITY_GATE_WORDING.symbol_not_admitted) == {
        "US": SYMBOL_NOT_ADMITTED_REASON_US,
        "TW": SYMBOL_NOT_ADMITTED_REASON_TW,
    }
    assert EQUITY_PATH_INDEX_SYMBOL_REASON not in EQUITY_GATE_WORDING.symbol_not_admitted.values()


def test_t6_the_module_level_texts_match_the_constants() -> None:
    # The comparisons above use W_E_TEXT / W_A_TEXT / W_B_TEXT; tie them back.
    assert W_E_TEXT == EQUITY_PATH_INDEX_SYMBOL_REASON
    assert W_A_TEXT == SYMBOL_NOT_ADMITTED_REASON_US
    assert W_B_TEXT == SYMBOL_NOT_ADMITTED_REASON_TW
