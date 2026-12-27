"""The 現金下限缺口 disclosure (風控 RC-2284～RC-2289), pinned word for word.

The ``APPROVED_*`` texts are a second copy of 風控's, as RC-2306 第 7 點 replaced
them with the first stage of ADR-0049: B-1′ and B-2 in RC-2280 起, B-2′ (the last
paragraph) in RC-2300 起, and B-3 by the ``IRON1`` of RC-2006 (Q-1 甲). They change
only when 風控 rules on a new text, never to follow the code.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, get_args

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook import _to_response
from app.api.playbook_cap1_wording import Cap1Reading, compose
from app.main import app
from app.playbook import wording
from app.playbook.models import FastMarketState, Mode, PlaybookEvaluation
from app.playbook.service import PlaybookService
from app.playbook.store import PlaybookStore
from tests.api_helpers import CLIENT_HEADERS, FakePriceService, recent_bars
from tests.playbook_helpers import batch, confirm_rule_set, params

APPROVED_B1 = (
    "注意：系統計算買進股數時，已改為先扣掉已發出、還沒記入帳冊的買單，"
    "但修正還沒有全部完成：同一批買單仍可能再次出現，頁面不會提醒。"
    "請照你 2026-12-15 的決定：以自己的下單紀錄為準，暫停加碼，做法如下。"
    "（修正全部上線並通知你解除之前，都適用。）"
)

APPROVED_B2_STEPS: tuple[str, ...] = (
    ("1. 同一檔、同一批已經下過單，之後不論再出現幾次、出現在哪個區塊，都不再買那一批。"),
    (
        "2. 每個排程日只照當天第一次看到的買單下單，並記下股票代號、第幾批和預定執行日。"
        "重新整理後才多出來的買單不買。"
    ),
    (
        "3. 照買單下單後，到那一筆預定執行日之後的第一個排程日之前，所有股票都不加碼。"
        "到了那一天，以下三項都符合才恢復：結算結果的區塊有顯示；區塊裡沒有任何一筆是這一檔、"
        "又寫著「本筆未結算，維持待結算狀態」；這一筆的結算結果和你券商的實際成交一致。"
        "有一項不符合或看不出來，就繼續不加碼。"
    ),
    (
        "4. 同一筆連續超過三個排程日還不能恢復，或券商已經成交、頁面卻沒有算作成交，請告訴我們；"
        "查明之前不加碼。"
    ),
)

APPROVED_B2_FOOTNOTES: tuple[str, ...] = (
    ("減碼、停損、停利的賣出照常。其他另外通知你的暫停加碼限制仍然有效。"),
    (
        "即使已經先扣掉還沒記入帳冊的買單，股價變動、你另外下的單、超出限價帶的成交、"
        "你另外調整的帳上現金，或持股缺收盤價而改用估算價，"
        "也可能讓實際現金比例低於 {cash_floor_ratio}%。"
    ),
)

APPROVED_B3 = (
    "鐵律①現金 {cash_floor_ratio}%：計算可買股數時，已發出、"
    "尚未入帳的買單和本次新開的買單，都按可能成交的最高價格計入；"
    "計入後帳上現金占總資產的比例會低於 {cash_floor_ratio}% 時，"
    "縮減或不開該批買單。這是決策當下的估算："
    "總資產依最近取得的收盤價計算（缺價時為估算值），之後的股價變動、你另外下的單、"
    "超出限價帶的成交，以及你另外調整的帳上現金，"
    "都可能讓實際現金比例低於 {cash_floor_ratio}%。"
)

#: Ratio stored in the rule set -> how the sentences must show it.
RATIOS = (("0.30", "30"), ("0.25", "25"), ("0.4", "40"), ("0.125", "12.5"))


def _filled(text: str, shown: str) -> str:
    return text.replace("{cash_floor_ratio}", shown)


def _expected(shown: str = "30") -> dict[str, Any]:
    return {
        "lead": _filled(APPROVED_B1, shown),
        "steps": [_filled(step, shown) for step in APPROVED_B2_STEPS],
        "footnotes": [_filled(note, shown) for note in APPROVED_B2_FOOTNOTES],
    }


def _paragraphs(notice: dict[str, Any]) -> list[str]:
    return [notice["lead"], *notice["steps"], *notice["footnotes"]]


#: What only the sentences replaced with ADR-0049 said.
RETIRED = ("沒有扣掉", "目前有缺口", "2026-12-11 查證", "即使沒有上面的缺口", "沒有計入總資產")


# --- wording ------------------------------------------------------------------


def test_the_constants_are_the_approved_text_word_for_word() -> None:
    assert wording.CASH_FLOOR_GAP_LEAD == APPROVED_B1
    assert wording.CASH_FLOOR_GAP_STEPS == APPROVED_B2_STEPS
    assert wording.CASH_FLOOR_GAP_FOOTNOTES == APPROVED_B2_FOOTNOTES
    assert wording.RULE_TEXT["IRON1"] == APPROVED_B3


def test_the_replaced_sentences_do_not_promise_the_floor() -> None:
    """ADR-0049 C49-13 (RC-1914 第 2 點)."""
    for text in (APPROVED_B1, *APPROVED_B2_FOOTNOTES, APPROVED_B3):
        assert not [word for word in ("照常把關", "不會低於三成", "保證", "一定") if word in text]


@pytest.mark.parametrize(("ratio", "shown"), RATIOS)
def test_the_cash_floor_follows_the_rule_version(ratio: str, shown: str) -> None:
    """RC-2287 第 6 點: the shared formatter fills the figure; 30 is no literal."""
    rules = params(cash_floor_ratio=Decimal(ratio))
    notice = wording.cash_floor_gap_notice(rules)

    assert notice.lead == _filled(APPROVED_B1, shown)
    assert list(notice.steps) == _expected(shown)["steps"]
    assert list(notice.footnotes) == _expected(shown)["footnotes"]
    assert wording.rule_text("IRON1", rules) == _filled(APPROVED_B3, shown)


# --- GET /api/playbook/today --------------------------------------------------


@pytest.mark.parametrize("mode", get_args(Mode))
def test_every_mode_carries_the_notice_with_its_own_ratio(mode: Mode) -> None:
    evaluation = PlaybookEvaluation(
        data_date=date(2026, 8, 11),
        execution_date=date(2026, 8, 12),
        mode=mode,
        mode_reason="",
        is_schedule_day=False,
        fast_market=FastMarketState(
            active=False, annualized_vol_20d=None, large_move_days=0, reason=None
        ),
        rules_version=1,
        params=params(cash_floor_ratio=Decimal("0.25")),
        directives=[],
        effects=[],
        warnings=[],
        snapshot=[],
    )
    disclosure = compose(
        rules_version=1,
        deploy_ratio=Decimal("0.70"),
        n_targets=5,
        batches_per_target=3,
        deploy_ratio_pct="70%",
        cap1_reading=Cap1Reading(weight=Decimal("0.10"), from_default=False),
    )

    response = _to_response(evaluation, cap1_disclosure=disclosure)

    assert response.cash_floor_gap_notice.model_dump() == _expected("25")


@pytest.fixture
def store(tmp_path: Path) -> PlaybookStore:
    return PlaybookStore(db_path=tmp_path / "playbook.db")


@pytest.fixture
def client(store: PlaybookStore) -> Iterator[TestClient]:
    prices, index = FakePriceService(), FakePriceService()
    prices.seed("2330", recent_bars([100.0] * 40, symbol="2330"))
    index.seed("^TWII", recent_bars([20000.0] * 40, symbol="^TWII"))
    service = PlaybookService(
        store=store,
        market_resolver={"TW": prices},
        index_resolver={"TW": index, "US": index},
    )
    app.dependency_overrides[get_playbook_service] = lambda: service
    app.dependency_overrides[get_cap1_reading] = lambda: Cap1Reading(
        weight=Decimal("0.10"), from_default=False
    )
    with TestClient(app, headers=CLIENT_HEADERS) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _today(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/playbook/today")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def _assert_only_in_its_own_field(body: dict[str, Any]) -> None:
    assert body["cash_floor_gap_notice"] == _expected()
    assert len(body["page_summary"]) == 3
    elsewhere = json.dumps(
        {key: value for key, value in body.items() if key != "cash_floor_gap_notice"},
        ensure_ascii=False,
    )
    for paragraph in _paragraphs(_expected()):
        assert paragraph not in elsewhere
    whole = json.dumps(body, ensure_ascii=False)
    assert not [text for text in RETIRED if text in whole]


def test_an_unconfirmed_empty_book_carries_the_notice(client: TestClient) -> None:
    body = _today(client)
    assert body["mode"] == "unconfirmed"
    assert body["directives"] == [] and body["snapshot"] == []
    _assert_only_in_its_own_field(body)


def test_a_confirmed_empty_book_carries_the_notice(
    client: TestClient, store: PlaybookStore
) -> None:
    confirm_rule_set(store)
    body = _today(client)
    assert body["mode"] == "normal"
    assert body["directives"] == [] and body["snapshot"] == []
    _assert_only_in_its_own_field(body)


def test_the_notice_stays_after_an_exit_and_out_of_the_exit_flow(
    client: TestClient, store: PlaybookStore
) -> None:
    """RC-2287 第 3 點: not in the exit confirmation, nor in what the exit answers."""
    confirm_rule_set(store)
    store.ensure_batches(["2330"], batches_per_target=3)
    store.save_batch(batch(cost="100", shares=300))

    exit_response = client.post("/api/playbook/emergency-exit")
    assert exit_response.status_code == 200
    for paragraph in _paragraphs(_expected()):
        assert paragraph not in exit_response.text

    body = _today(client)
    assert body["mode"] == "emergency_frozen"
    assert body["exit_confirm"] is not None
    _assert_only_in_its_own_field(body)


def test_the_rule_set_states_the_approved_iron1_text(client: TestClient) -> None:
    rules = client.get("/api/playbook/rule-set").json()["rules"]
    texts = {rule["rule_id"]: rule["text"] for rule in rules}
    assert texts["IRON1"] == _filled(APPROVED_B3, "30")
    assert not [text for text in RETIRED if any(text in rule for rule in texts.values())]
