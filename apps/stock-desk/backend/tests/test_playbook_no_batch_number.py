"""A buy without a 批次號, in every list a response names it in (風控 RC-2448～RC-2450).

Today's engine always gives a buy its batch, so these rows are written with plain
SQL, the way a damaged or an old log would hold them. The item says what the book
does with such a buy; :func:`test_the_item_states_what_the_book_really_does` settles
one for real to hold the sentence to it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook_cap1_wording import Cap1Reading
from app.main import app
from app.playbook import service as service_module
from app.playbook import wording
from tests.api_helpers import CLIENT_HEADERS
from tests.cash_floor_helpers import (
    ONE_RESERVE,
    PAUSED,
    floor_sentences,
    insert_buy,
    record_commits,
)
from tests.same_day_helpers import (
    MONDAY,
    THURSDAY,
    WEDNESDAY,
    Desk,
    buy_line,
    commit_of,
    evaluation_of,
    hold,
    log_rows,
)
from tests.seam_helpers import clocked_desk
from tests.test_playbook_entry_before_exit import FORBIDDEN

#: RC-2448 filled in for a buy of 1101, 666 股, due on Wednesday.
NO_BATCH_ITEM = (
    "1101（沒有批次編號）買進 666 股（規則 R1，預定執行日 2026-08-12；"
    "這筆是例外：因為沒有批次編號，帳冊即使判定成交，也不會記為持有批次，不會扣除帳冊現金，"
    "停損停利與全部出清都不涵蓋它；是否成交請以你的券商回報為準，並請告訴我們，查明之前不要加碼）"
)
BATCH_ITEM = "2330第 1 批買進 666 股（規則 R1，預定執行日 2026-08-12）"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return clocked_desk(tmp_path / "playbook.db")


@pytest.fixture
def client(desk: Desk) -> Iterator[TestClient]:
    app.dependency_overrides[get_playbook_service] = lambda: desk.service
    app.dependency_overrides[get_cap1_reading] = lambda: Cap1Reading(
        weight=Decimal("0.10"), from_default=False
    )
    with TestClient(app, headers=CLIENT_HEADERS) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _body(response: Any) -> dict[str, Any]:
    """The response, checked: no sentence of it shows a missing 批次號 as text."""
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    texts = list(_strings(body))
    assert texts
    assert not [text for text in texts if "None" in text or "第  批" in text or "第 批" in text]
    return body


def _today(client: TestClient) -> dict[str, Any]:
    return _body(client.get("/api/playbook/today"))


def _naming(warnings: list[str], template: str) -> str:
    """The one warning rendered from ``template``."""
    head = template.partition("{")[0]
    tail = template.rpartition("}")[2]
    (found,) = [text for text in warnings if text.startswith(head) and text.endswith(tail)]
    return found


# --- the three sentences ------------------------------------------------------------------


def test_an_earlier_buy_of_the_same_day_uses_each_lists_own_item(
    desk: Desk, client: TestClient
) -> None:
    insert_buy(desk.store.db_path, symbol="1101", batch_no=None, low=None)

    warnings = _today(client)["warnings"]

    assert _naming(warnings, wording.SAME_DAY_EARLIER_ENTRY_NOTE) == (
        wording.SAME_DAY_EARLIER_ENTRY_NOTE.format(entry_count=1, entry_items=NO_BATCH_ITEM)
    )
    assert "（1101（沒有批次編號，預定 2026-08-12 執行））" in floor_sentences(warnings)[1]


def test_buys_with_and_without_a_batch_number_are_listed_together(
    desk: Desk, client: TestClient
) -> None:
    insert_buy(desk.store.db_path, symbol="1101", batch_no=None, low=None)
    insert_buy(desk.store.db_path, symbol="2330", batch_no=1)

    warnings = _today(client)["warnings"]

    assert _naming(warnings, wording.SAME_DAY_EARLIER_ENTRY_NOTE) == (
        wording.SAME_DAY_EARLIER_ENTRY_NOTE.format(
            entry_count=2, entry_items=f"{NO_BATCH_ITEM}、{BATCH_ITEM}"
        )
    )


def test_an_exit_and_the_freeze_after_it_use_the_item(desk: Desk, client: TestClient) -> None:
    hold(desk.store, "2330", 2, shares=300)
    insert_buy(desk.store.db_path, symbol="1101", batch_no=None, low=None)

    exit_body = _body(client.post("/api/playbook/emergency-exit"))
    after = _today(client)

    assert [item["directive"]["symbol"] for item in exit_body["directives"]] == ["2330"]
    assert (
        wording.EMERGENCY_EXIT_PENDING_ENTRY_NOTE.format(entry_count=1, entry_items=NO_BATCH_ITEM)
        in exit_body["message"]
    )
    assert after["mode"] == "emergency_frozen"
    assert _naming(after["warnings"], wording.PENDING_ENTRY_FROZEN_NOTE) == (
        wording.PENDING_ENTRY_FROZEN_NOTE.format(entry_count=1, entry_items=NO_BATCH_ITEM)
    )


# --- the text and the one place that picks it ---------------------------------------------


def test_the_item_carries_no_word_the_w_series_may_not() -> None:
    """It is read inside the W series, so their list applies as well, with no exemption."""
    item = wording.SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH
    assert [word for word in FORBIDDEN if word in item] == []


def test_only_one_function_picks_the_item() -> None:
    tree = ast.parse(Path(service_module.__file__).read_text(encoding="utf-8"))
    users = [
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        if isinstance(node, ast.Attribute) and node.attr == "SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH"
    ]
    assert users == ["_entry_item"]


# --- what the item says is what happens ---------------------------------------------------


def test_the_item_states_what_the_book_really_does(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    hold(desk.store, "2330", 1, shares=300)
    row = insert_buy(desk.store.db_path, symbol="2330", batch_no=None)
    cash = desk.store.portfolio_state().cash
    batches = desk.store.list_batches()

    settled = desk.service.settle_pending(today=WEDNESDAY)

    # Judged executed at Wednesday's open of 100, inside the band ...
    assert [(line.directive_id, line.directive.status) for line in settled.settled] == [
        (row, "executed")
    ]
    assert [line[-2:] for line in log_rows(desk.store.db_path)] == [(1, "executed")]
    # ... and nothing on the book moved.
    assert desk.store.portfolio_state().cash == cash
    assert desk.store.list_batches() == batches

    commits = record_commits(desk, monkeypatch)
    desk.service.evaluate_today(today=THURSDAY)
    kept = {item.directive_id: item for item in commits.state.reserved}
    assert kept[row].reserve_class == "D"
    assert kept[row].amount == ONE_RESERVE


# --- RC-2449, RC-2450: which sentences, in what order -------------------------------------


def _notes_of(desk: Desk, *, rules_move: bool) -> list[str]:
    """The sentences of a commit whose one planned buy has no 參考價."""
    line = buy_line().model_copy(update={"reference_price": None})
    evaluation = evaluation_of(desk.store, [line])
    if rules_move:
        desk.store.submit_rule_change(
            evaluation.params.model_copy(
                update={"version": 2, "effective_date": MONDAY, "p1_ratio": Decimal("1.30")}
            )
        )
    commit = commit_of(desk.store, evaluation)
    assert commit.written == [] and log_rows(desk.store.db_path) == []
    assert commit.cash_floor is not None
    return wording.cash_floor_notes(
        commit.cash_floor, params=evaluation.params, data_date=evaluation.data_date
    )


MISSING_PRICE = (
    "2330 第 1 批：依據資料日 2026-08-11 沒有參考價，"
    "無法估算這張買單最多會用掉多少現金，本批不開買單。"
)


def test_moved_rules_leave_no_sentence_about_a_single_buy(desk: Desk) -> None:
    """RC-2449: the buys were not looked at one by one, so none is spoken of."""
    assert _notes_of(desk, rules_move=False) == [MISSING_PRICE]
    assert _notes_of(desk, rules_move=True) == [
        PAUSED,
        "這次計算過程中規則設定有變動，買進股數是依變動前的設定算出，所以不採用；"
        "下一次評估會依目前生效的設定重新計算。",
    ]


def test_the_order_is_lead_reasons_estimate_then_each_buy(desk: Desk) -> None:
    """RC-2450. That the block follows 非排程日／凍結 is
    ``test_t27_the_reasons_are_stated_on_a_day_without_a_buy``."""
    desk.store.set_cash(Decimal("-1000"))
    hold(desk.store, "1101", 1, shares=100)

    notes = _notes_of(desk, rules_move=False)

    assert notes[0] == PAUSED
    assert notes[1].startswith("帳上現金為 -1,000 元，是負數。")
    assert notes[2].startswith("計入尚未入帳買單的預留 0 元後，")
    assert notes[3].startswith("1101 在依據資料日 2026-08-11 沒有收盤價，")
    assert notes[4:] == [MISSING_PRICE]
