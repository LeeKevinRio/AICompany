"""ADR-0051 through ``/today`` and ``POST /settle``: reads back, never breaks the page."""

from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.api.playbook import _settlement_response
from app.playbook import wording as w
from app.playbook.models import SettledLine, SettlementResult
from app.playbook.store import PlaybookStore
from tests.prb_ruling import later_ruling
from tests.recent_settlement_helpers import forbidden_in, freeze_clock, log_row
from tests.same_day_helpers import WEDNESDAY, Desk, buy_line, hold, log_like_before_n172a
from tests.seam_helpers import clocked_desk, serving

NOW = datetime(2026, 8, 12, 10, 0, tzinfo=UTC)


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    freeze_clock(monkeypatch, NOW)
    return tmp_path / "desk.db"


def _desk(db: Path, *, seed: bool = True) -> Desk:
    desk = clocked_desk(db, seed=seed)
    desk.service.pinned = WEDNESDAY
    return desk


def _today(desk: Desk) -> dict[str, Any]:
    with serving(desk) as client:
        response = client.get("/api/playbook/today")
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


def _without_clock(body: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in body.items() if key not in ("as_of", "settlement")}


def _pending_four(desk: Desk) -> None:
    """One line of each outcome, buy and sell, opening at 100 on WEDNESDAY."""
    hold(desk.store, "2330", 3, shares=300)
    miss = {"limit_low": Decimal("50"), "limit_high": Decimal("60")}
    no_band = {"limit_low": None, "limit_high": None}
    log_like_before_n172a(
        desk.store,
        [
            buy_line(batch_no=1),
            buy_line(batch_no=2).model_copy(update=miss),
            buy_line(batch_no=3, shares=100).model_copy(
                update={"action": "sell", "rule_id": "S1", **no_band}
            ),
            buy_line(batch_no=3, shares=100).model_copy(
                update={"action": "sell", "rule_id": "P1", **miss}
            ),
        ],
    )


def test_the_outcomes_stay_after_the_settling_response(db: Path) -> None:
    desk = _desk(db)
    _pending_four(desk)
    first = _today(desk)
    settled = first["settlement"]["settled"]
    block = first["recent_settlements"]
    assert [row["kind"] for row in block["rows"]] == [
        "profit_sell_missed",
        "stop_sell_executed",
        "buy_missed",
        "buy_recorded",
    ]
    # Both places state one outcome with one wording (TB-15).
    texts = {row["directive_id"]: row["text"] for row in block["rows"]}
    for line in settled:
        label = w.JUDGED_STATUS_LABELS[line["status"]]
        assert line["result_text"].startswith(f"{label}｜")
        assert f"｜{label}｜" in texts[line["directive_id"]]
    assert forbidden_in(line["result_text"] for line in settled) == []

    second = _today(desk)
    assert second["settlement"]["settled"] == []
    assert second["recent_settlements"] == block
    assert _today(_desk(db))["recent_settlements"] == block


def test_settle_on_request_states_the_outcome_too(db: Path) -> None:
    desk = _desk(db)
    _pending_four(desk)
    response = _settlement_response(desk.service.settle_on_request(today=WEDNESDAY))
    price = "判定用的開盤價 100.00｜上列股數是指令股數"
    executed = f"帳冊判定成交｜{price}；不代表券商成交，也不代表帳冊股數一定有變動。"
    missed = f"帳冊判定未成交（MISSED）｜{price}"
    assert [line.result_text for line in response.settled] == [executed, missed, executed, missed]
    assert "recent_settlements" not in response.model_dump()


def test_one_select_after_the_commit(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = _desk(db)
    _pending_four(desk)
    statements: list[str] = []
    connect = PlaybookStore._connect

    def traced(self: PlaybookStore) -> sqlite3.Connection:
        conn = connect(self)
        conn.set_trace_callback(statements.append)
        return conn

    monkeypatch.setattr(PlaybookStore, "_connect", traced)
    _today(desk)
    reads = [index for index, sql in enumerate(statements) if "AS twin" in sql]
    writes = [
        index
        for index, sql in enumerate(statements)
        if sql.startswith(("BEGIN IMMEDIATE", "COMMIT", "INSERT", "UPDATE", "DELETE"))
    ]
    assert len(reads) == 1 and reads[0] > max(writes)
    assert "settled_at >" not in statements[reads[0]]


@pytest.mark.parametrize("seed", [True, False])
def test_a_failed_read_costs_the_block_only(
    db: Path, seed: bool, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    desk = _desk(db, seed=seed)
    if seed:
        _today(desk)
    healthy = _without_clock(_today(desk))

    def broken(self: PlaybookStore) -> list[Any]:
        raise sqlite3.OperationalError("secret detail")

    monkeypatch.setattr(PlaybookStore, "read_judged_directives", broken)
    with caplog.at_level(logging.ERROR):
        body = _without_clock(_today(desk))
    block = body.pop("recent_settlements")
    old = healthy.pop("recent_settlements")
    assert body == healthy
    assert block["state"] == "unavailable" and block["rows"] == block["undated_rows"] == []
    assert (block["window_start"], block["window_end"]) == (old["window_start"], "2026-08-12")
    assert "secret detail" in caplog.text and "secret detail" not in str(block)


def test_an_unreadable_field_is_unavailable_and_a_bad_price_is_not(db: Path) -> None:
    desk = _desk(db)
    log_row(db, settled_open_price="abc", settled_at="2026-08-12T01:00:00+00:00")
    block = _today(desk)["recent_settlements"]
    assert block["state"] == "listed"
    assert block["rows"][0]["notes"][-1] == w.RECENT_SETTLEMENT_NO_PRICE_NOTE
    # Not ``execution_date``: an existing read of the log refuses that one already.
    log_row(db, symbol="", settled_at="2026-08-12T01:00:00+00:00")
    assert _today(desk)["recent_settlements"]["state"] == "unavailable"


@pytest.mark.parametrize("method", ["claim_directive", "commit_evaluation"])
def test_a_settlement_or_commit_failure_still_raises(
    db: Path, method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _desk(db)
    _pending_four(desk)

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("book")

    monkeypatch.setattr(PlaybookStore, method, broken)
    with pytest.raises(RuntimeError, match="book"):
        desk.service.evaluate_today()


def test_an_unconfirmed_rule_set_lists_and_settles_nothing(db: Path) -> None:
    desk = _desk(db, seed=False)
    desk.store.ensure_batches(["2330"], batches_per_target=3)
    log_row(db, settled_at="2026-06-13T01:00:00+00:00")
    log_row(db, settled_at="2026-06-12T01:00:00+00:00")
    log_row(db, settled=0, status="pending", settled_at=None, settled_open_price=None)
    before = desk.store.directive_log()
    body = _today(desk)
    block = body["recent_settlements"]
    assert body["settlement"] is None
    assert (block["window_start"], block["window_degraded"]) == ("2026-06-13", True)
    assert [row["directive_id"] for row in block["rows"]] == [1]
    assert block["notes"][0] == w.RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE
    assert desk.store.directive_log() == before


def test_an_exit_sell_judged_missed_is_said_logged_and_breaks_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """RC-2616 測試 2、3: R4 丁, and every other line of the response as usual."""
    buy = buy_line().model_copy(update={"status": "missed"})
    exit_sell = buy_line(batch_no=2).model_copy(
        update={"action": "sell", "rule_id": "EMERGENCY", "status": "missed"}
    )
    stop = buy_line(batch_no=3).model_copy(
        update={"action": "sell", "rule_id": "S1", "status": "executed"}
    )
    price = Decimal("100")

    def response(*items: tuple[int, Any]) -> Any:
        return _settlement_response(
            SettlementResult(
                settled_on=date(2026, 8, 12),
                settled=[
                    SettledLine(directive_id=key, directive=line, open_price=price)
                    for key, line in items
                ],
                unsettled=[],
                warnings=["摘要"],
            )
        )

    with caplog.at_level(logging.ERROR):
        mixed = response((1, buy), (2, exit_sell), (3, stop))
    assert mixed.settled[1].result_text == later_ruling("**R4 丁").format(open_price="100.00")
    assert forbidden_in([mixed.settled[1].result_text]) == []
    assert "directive_id=2" in caplog.text
    others = response((1, buy), (3, stop))
    assert [mixed.settled[0], mixed.settled[2]] == others.settled
    assert mixed.warnings == others.warnings == ["摘要"]
