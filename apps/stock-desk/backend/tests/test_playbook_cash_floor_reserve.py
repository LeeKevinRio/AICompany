"""ADR-0049 stage one: the cash floor reserves the buys already sent (T-1～T-11, T-13～T-15,
T-21～T-23, T-25, T-27).

RC-1907: two evaluations could each spend the same cash, because a buy leaves the
book's cash only when it settles. The figures are the ADR's 甲 column.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_cap1_reading, get_playbook_service
from app.api.playbook import _to_response
from app.api.playbook_cap1_wording import Cap1Reading, compose
from app.main import app
from app.playbook import wording
from app.playbook.engine import worst_fill_price
from app.playbook.models import BatchState, Directive, PlaybookEvaluation
from app.playbook.store import PlaybookStore
from tests import playbook_helpers as helper
from tests.api_helpers import CLIENT_HEADERS
from tests.cash_floor_helpers import (
    ONE_RESERVE,
    PAUSED,
    buys,
    classes,
    floor_sentences,
    insert_buy,
    record_commits,
)
from tests.same_day_helpers import (
    MONDAY,
    THURSDAY,
    TUESDAY,
    WEDNESDAY,
    Desk,
    bars,
    buy_line,
    capped,
    commit_of,
    evaluation_of,
    hold,
    log_rows,
    open_desk,
)

FRIDAY = date(2026, 8, 14)
FLOOR = Decimal("0.30")


def _shares(evaluation: PlaybookEvaluation) -> dict[str, int]:
    return {line.symbol: line.shares for line in evaluation.directives if line.action == "buy"}


def _two(tmp_path: Path, cash: str) -> Desk:
    return open_desk(tmp_path / "playbook.db", symbols=("1101", "2330"), cash=Decimal(cash))


def _late(desk: Desk, symbol: str) -> None:
    """``symbol`` has no bar at all until it is seeded again."""
    desk.prices.seed(symbol, [])


def _settle_at(desk: Desk, day: date, opening: str) -> None:
    """Every line due on ``day`` opens at ``opening`` and is settled."""
    for symbol in ("1101", "2330"):
        desk.prices.seed(
            symbol,
            [
                bar.model_copy(update={"open": Decimal(opening)}) if bar.date == day else bar
                for bar in bars(symbol, 100.0)
            ],
        )
    desk.service.settle_pending(today=day)


def _db(desk: Desk) -> Path:
    return desk.store.db_path


# --- T-1～T-4: the reproduced scenarios, reversed ----------------------------------------


@pytest.mark.parametrize(("opening", "left"), [("100", "31400"), ("102", "30028")])
def test_t1_one_evaluation_charges_new_buys_at_their_highest_price(
    tmp_path: Path, opening: str, left: str
) -> None:
    desk = _two(tmp_path, "100000")

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    # 70,000 - 666 x 102 = 2,068 -> 20 股.
    assert _shares(evaluation) == {"1101": 666, "2330": 20}
    _settle_at(desk, WEDNESDAY, opening)
    cash = desk.store.portfolio_state().cash
    assert cash == Decimal(left)
    assert cash >= FLOOR * Decimal("100000")


@pytest.mark.parametrize(
    ("cash", "second_buy", "at_100", "at_102"),
    [("100000", 20, "31400", "30028"), ("150000", 363, "47100", "45042")],
)
@pytest.mark.parametrize("opening", ["100", "102"])
def test_t2_a_refresh_cannot_spend_the_same_cash_twice(
    tmp_path: Path, cash: str, second_buy: int, at_100: str, at_102: str, opening: str
) -> None:
    desk = _two(tmp_path, cash)
    _late(desk, "1101")
    assert _shares(desk.service.evaluate_today(today=TUESDAY)) == {"2330": 666}
    desk.prices.seed("1101", bars("1101", 100.0))

    second = desk.service.evaluate_today(today=TUESDAY)

    assert _shares(second) == {"2330": 666, "1101": second_buy}
    _settle_at(desk, WEDNESDAY, opening)
    left = desk.store.portfolio_state().cash
    assert left == Decimal(at_100 if opening == "100" else at_102)
    assert left >= FLOOR * Decimal(cash)


@pytest.mark.parametrize(("cash", "second_buy"), [("100000", 20), ("150000", 363)])
def test_t3_a_line_due_but_without_a_bar_still_holds_its_cash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cash: str, second_buy: int
) -> None:
    """Thursday buys 2330; on Friday its bar is not there yet and 1101's data arrives."""
    desk = _two(tmp_path, cash)
    _late(desk, "1101")
    desk.prices.seed("2330", capped(bars("2330", 100.0), THURSDAY))
    desk.index.seed("^TWII", capped(bars("^TWII", 20000.0), THURSDAY))
    assert _shares(desk.service.evaluate_today(today=THURSDAY)) == {"2330": 666}
    desk.prices.seed("1101", capped(bars("1101", 100.0), THURSDAY))
    commits = record_commits(desk, monkeypatch)

    friday = desk.service.evaluate_today(today=FRIDAY)

    assert [item.reserve_class for item in commits.state.reserved] == ["B"]
    assert _shares(friday)["1101"] == second_buy


def test_t4_a_reissued_batch_keeps_both_reservations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wednesday's bar never comes: the batch is bought again on Thursday and fills on
    Friday; the first line, which G1 now refuses, is still held back."""
    desk = open_desk(tmp_path / "playbook.db")
    desk.prices.seed("2330", [bar for bar in bars("2330", 100.0) if bar.date != WEDNESDAY])
    commits = record_commits(desk, monkeypatch)
    desk.service.evaluate_today(today=TUESDAY)

    thursday = desk.service.evaluate_today(today=THURSDAY)
    assert _shares(thursday) == {"2330": 666}
    assert buys(_db(desk)) == [("2330", 1, 666), ("2330", 1, 666)]

    desk.service.evaluate_today(today=FRIDAY)
    state = commits.state
    assert [item.reserve_class for item in state.reserved] == ["C"]
    assert state.reserved_total == ONE_RESERVE
    assert (state.cash, state.total_assets) == (Decimal("933400"), Decimal("1000000"))
    assert state.budget == Decimal("565468")
    # Every line in the log bought for real, at the highest price.
    bought = sum(shares for _, _, shares in buys(_db(desk)))
    assert Decimal("1000000") - bought * Decimal("102") >= FLOOR * Decimal("1000000")


# --- T-5: two evaluations from one state --------------------------------------------------


def _one_sided(tmp_path: Path, missing: str) -> Desk:
    desk = open_desk(tmp_path / "playbook.db", symbols=("1101", "2330"), seed=False)
    _late(desk, missing)
    return desk


def test_t5_the_later_commit_is_sized_under_the_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two(tmp_path, "100000")
    first, second = _one_sided(tmp_path, "1101"), _one_sided(tmp_path, "2330")

    def first_commits() -> None:
        assert _shares(first.service.evaluate_today(today=TUESDAY)) == {"2330": 666}

    commits = record_commits(second, monkeypatch, before=first_commits)

    response = second.service.evaluate_today(today=TUESDAY)

    # Evaluated from the same state: neither preview knew of the other.
    assert _shares(commits.evaluations[0]) == {"1101": 666}
    assert commits.evaluations[0].floor_preview_notes == ()
    assert _shares(response) == {"2330": 666, "1101": 20}
    assert [warning for warning in response.warnings if "鐵律①" in warning] == [
        "1101：鐵律①現金 30%：計入尚未入帳買單的預留 67,932 元後，本批股數由 666 股縮減為 20 股。"
    ]
    assert next(
        line.rule_summary for line in response.directives if line.symbol == "1101"
    ).endswith(
        "｜鐵律①現金 30%：計入尚未入帳買單的預留 67,932 元後，本批股數由 666 股縮減為 20 股。"
    )
    spent = sum(shares * 102 for _, _, shares in buys(_db(second)))
    assert spent == 69972 <= 70000


def test_t5_a_shrink_only_the_preview_made_is_not_stated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The preview shrinks; cash is raised before the commit; the locked result does not."""
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("50000"))
    commits = record_commits(
        desk, monkeypatch, before=lambda: desk.store.set_cash(Decimal("1000000"))
    )

    response = desk.service.evaluate_today(today=TUESDAY)

    assert len(commits.evaluations[0].floor_preview_notes) == 1
    assert _shares(commits.evaluations[0]) == {"2330": 343}
    assert _shares(response) == {"2330": 666}
    assert not [warning for warning in response.warnings if "鐵律①" in warning]
    assert "鐵律①" not in response.directives[0].rule_summary


def test_t5_threads_racing_for_the_lock_leave_one_of_the_two_serial_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _two(tmp_path, "100000")
    both = [_one_sided(tmp_path, "1101"), _one_sided(tmp_path, "2330")]
    barrier = threading.Barrier(2)
    failures: list[BaseException] = []
    for one in both:
        record_commits(one, monkeypatch, before=lambda: barrier.wait(timeout=30))

    def run(one: Desk) -> None:
        try:
            one.service.evaluate_today(today=TUESDAY)
        except BaseException as error:  # noqa: BLE001 - collected for the assertion
            failures.append(error)

    threads = [threading.Thread(target=run, args=(one,)) for one in both]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == [] and not any(thread.is_alive() for thread in threads)
    logged = {symbol: shares for symbol, _, shares in buys(_db(desk))}
    assert logged in ({"2330": 666, "1101": 20}, {"2330": 20, "1101": 666})


# --- T-6～T-8, T-14: what P holds ---------------------------------------------------------


def test_t6_a_line_claimed_but_not_booked_is_still_reserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A commit between the claim and the booking, today two transactions."""
    desk = _two(tmp_path, "100000")
    _late(desk, "1101")
    desk.service.evaluate_today(today=TUESDAY)
    other = PlaybookStore(db_path=_db(desk))
    seen: list[Any] = []
    real_settle = desk.store.settle

    def settle(directive: Directive, **kwargs: Any) -> None:
        line = buy_line(symbol="1101", execution_date=THURSDAY)
        seen.append(commit_of(other, evaluation_of(other, [line]), as_of=WEDNESDAY))
        real_settle(directive, **kwargs)

    monkeypatch.setattr(desk.store, "settle", settle)
    desk.service.settle_pending(today=WEDNESDAY)

    (commit,) = seen
    assert [(item.directive.symbol, item.reserve_class) for item in commit.cash_floor.reserved] == [
        ("2330", "D")
    ]
    assert commit.cash_floor.reserved_total == ONE_RESERVE
    assert [line.shares for line in commit.written] == [20]
    # Booked now: the cash moved, and only the new line is held back.
    assert [
        item.directive.symbol for item in desk.store.read_cash_floor_inputs(WEDNESDAY).pending_buys
    ] == ["1101"]


def test_t7_rows_from_before_this_release_count_from_the_first_evaluation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _two(tmp_path, "1000000")
    hold(desk.store, "2330", 1, shares=100)
    pending, refused = (
        insert_buy(
            _db(desk),
            symbol=symbol,
            batch_no=batch_no,
            execution_date=date(2026, 5, 4),
            rules_version=0,
            created_at="2026-05-01T00:00:00+00:00",
        )
        for symbol, batch_no in (("1101", 2), ("2330", 1))
    )
    commits = record_commits(desk, monkeypatch)

    desk.service.evaluate_today(today=TUESDAY)

    assert {item.directive_id: item.reserve_class for item in commits.state.reserved} == {
        pending: "B",
        refused: "C",
    }
    assert commits.state.reserved_total == 2 * ONE_RESERVE


def test_t8_nothing_releases_a_reservation_with_time(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    desk.prices.seed("2330", capped(bars("2330", 100.0), TUESDAY))
    desk.service.evaluate_today(today=TUESDAY)
    ((first, kind),) = classes(desk.store, TUESDAY).items()
    assert kind == "A"

    for day in (THURSDAY, date(2026, 8, 18), date(2026, 8, 20), date(2026, 8, 25)):
        desk.service.evaluate_today(today=day)
        kept = {item.directive_id: item for item in _pending(desk.store, day)}
        assert kept[first].reserve_class == "B"
        assert kept[first].directive.shares == 666
    assert classes(desk.store, TUESDAY + timedelta(days=365))[first] == "B"


def _pending(store: PlaybookStore, day: date) -> tuple[Any, ...]:
    return store.read_cash_floor_inputs(day).pending_buys


@pytest.mark.parametrize(
    ("batch_status", "settled", "status", "expected"),
    [
        ("planned", 0, "pending", "A"),
        ("open", 0, "pending", "C"),
        ("closed", 0, "pending", "C"),
        ("skipped", 0, "pending", "C"),
        (None, 0, "pending", "A"),
        ("planned", 1, "executed", "D"),
        ("skipped", 1, "executed", "D"),
        (None, 1, "executed", "D"),
        ("open", 1, "executed", None),
        ("closed", 1, "executed", None),
        ("planned", 1, "missed", None),
    ],
)
def test_t14_the_class_follows_the_batch(
    tmp_path: Path, batch_status: Any, settled: int, status: str, expected: str | None
) -> None:
    store = PlaybookStore(db_path=tmp_path / "playbook.db")
    if batch_status is not None:
        store.save_batch(BatchState(symbol="2330", batch_no=1, status=batch_status))
    row = insert_buy(store.db_path, status=status, settled=settled)

    assert classes(store, TUESDAY).get(row) == expected
    if expected == "A":  # due on its 預定執行日 itself, not the day after
        assert classes(store, WEDNESDAY)[row] == "B"


@pytest.mark.parametrize(
    ("settled", "status", "expected"), [(0, "pending", "A"), (1, "executed", "D")]
)
def test_t14_a_row_without_a_batch_number_reads_as_one_without_a_batch(
    tmp_path: Path, settled: int, status: str, expected: str
) -> None:
    store = PlaybookStore(db_path=tmp_path / "playbook.db")
    row = insert_buy(store.db_path, batch_no=None, status=status, settled=settled)
    assert classes(store, TUESDAY) == {row: expected}


def test_sells_and_other_lines_are_never_reserved(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    sell = buy_line().model_copy(update={"rule_id": "S1", "action": "sell"})
    commit_of(desk.store, evaluation_of(desk.store, [sell]))
    assert _pending(desk.store, TUESDAY) == ()


# --- T-9a: cash below zero ----------------------------------------------------------------


def test_t9a_negative_cash_with_assets_left_states_reasons_1_and_6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _two(tmp_path, "-5000.5")
    hold(desk.store, "1101", 1, shares=100)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert buys(_db(desk)) == [] and _shares(evaluation) == {}
    assert commits.state.reasons == ("cash_negative", "insufficient_after_reserve")
    # T = 4,999.5; -5,000.5 / 4,999.5 = -100.02%, every figure rounded down.
    assert floor_sentences(evaluation.warnings) == [
        PAUSED,
        "帳上現金為 -5,001 元，是負數。請對照券商帳戶的實際餘額，確認兩者是否一致。",
        "計入尚未入帳買單的預留 0 元後，帳上現金為 -5,001 元，約占總資產 4,999 元的 -100.1%，"
        "沒有高於鐵律①的 30%，沒有可用來買進的額度。",
    ]


def test_t9a_negative_cash_without_assets_states_reasons_1_and_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _two(tmp_path, "-5000")
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert buys(_db(desk)) == []
    assert commits.state.ratio_after_reserve is None
    assert floor_sentences(evaluation.warnings) == [
        PAUSED,
        "帳上現金為 -5,000 元，是負數。請對照券商帳戶的實際餘額，確認兩者是否一致。",
        "帳上現金加上持股市值合計為 -5,000 元，不是正數，無法計算現金比例。",
    ]


# --- T-10, T-11, T-21, T-23: what a new buy costs -----------------------------------------


@pytest.mark.parametrize(("cash", "second_buy"), [("100000", 20), ("150000", 363)])
def test_t10_t21_a_line_logged_earlier_costs_nothing_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cash: str, second_buy: int
) -> None:
    """1101 is logged and sorts before the new 2330, which still gets the whole rest."""
    desk = _two(tmp_path, cash)
    _late(desk, "2330")
    desk.service.evaluate_today(today=TUESDAY)
    desk.prices.seed("2330", bars("2330", 100.0))
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    # The preview charges 1101 a second time and leaves 2330 less.
    assert _shares(commits.evaluations[0]).get("2330", 0) < second_buy
    assert [item.symbol for item in commits.state.allocations] == ["2330"]
    assert _shares(evaluation) == {"1101": 666, "2330": second_buy}


@pytest.mark.parametrize("cash", ["1000000", "120000", "97047", "97000", "50000", "146", "145"])
def test_t11_with_nothing_in_flight_only_the_price_differs(tmp_path: Path, cash: str) -> None:
    """The pre-ADR arithmetic, with 102 in place of 100, gives the same shares."""
    desk = _two(tmp_path, cash)
    evaluation = desk.service.evaluate_today(today=TUESDAY)

    budget = Decimal(cash) - FLOOR * Decimal(cash)
    expected: dict[str, int] = {}
    for symbol in ("1101", "2330"):
        shares = min(666, int(budget // Decimal("102")))
        if shares:
            expected[symbol] = shares
            budget -= Decimal("102") * shares
    assert _shares(evaluation) == expected


def test_a_buy_left_no_share_states_the_order_the_budget_was_used_in(tmp_path: Path) -> None:
    desk = _two(tmp_path, "97050")  # 67,935 - 67,932 = 3 left
    evaluation = desk.service.evaluate_today(today=TUESDAY)
    assert _shares(evaluation) == {"1101": 666}
    assert [warning for warning in evaluation.warnings if "鐵律①" in warning] == [
        "鐵律①現金 30%：計入尚未入帳買單的預留後，本次可用額度依代號順序分配，"
        "輪到 2330 第 1 批時已不足買進 1 股，本批不開買單。"
    ]
    assert PAUSED not in evaluation.warnings
    assert evaluation.rules_fully_evaluated is False


@pytest.mark.parametrize(("band", "price"), [("1", "102"), ("2", "102"), ("5", "105")])
def test_t23_a_narrower_band_does_not_make_a_buy_cheaper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, band: str, price: str
) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("50000"))
    helper.confirm_rule_set(desk.store, slippage_band_pct=Decimal(band))
    commits = record_commits(desk, monkeypatch)

    assert _shares(desk.service.evaluate_today(today=TUESDAY)) == {"2330": 35000 // int(price)}
    desk.service.evaluate_today(today=TUESDAY)
    assert [item.worst_price for item in commits.state.reserved] == [Decimal(price)]


def test_worst_fill_price_is_unbounded_when_either_end_is_missing() -> None:
    ends = {"reference_price": Decimal("100")}
    low, high = Decimal("98"), Decimal("102")
    assert worst_fill_price(**ends, limit_low=None, limit_high=high) is None
    assert worst_fill_price(**ends, limit_low=low, limit_high=None) is None
    assert worst_fill_price(**ends, limit_low=None, limit_high=None) is None
    assert worst_fill_price(reference_price=None, limit_low=low, limit_high=high) == high


# --- T-13: bands and reference prices that are not there ----------------------------------


@pytest.mark.parametrize(("low", "high"), [("98", None), (None, "102"), (None, None)])
def test_t13_an_unbounded_buy_stops_every_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, low: str | None, high: str | None
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    insert_buy(_db(desk), symbol="1101", batch_no=2, low=low, high=high)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert buys(_db(desk)) == [("1101", 2, 666)]
    state = commits.state
    assert state.reasons == ("reserve_unbounded",)
    assert (state.reserved_total, state.budget, state.ratio_after_reserve) == (None, None, None)
    assert floor_sentences(evaluation.warnings) == [
        PAUSED,
        "有 1 張已發出、尚未入帳的買單沒有完整的限價帶（1101 第 2 批（預定 2026-08-12 執行）），"
        "系統無法估算它們最多會用掉多少現金。這些買單仍在預留中的期間，每次評估都不會開新買單。",
    ]


def test_t13_a_missing_reference_price_alone_is_bounded_by_the_band(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    insert_buy(_db(desk), symbol="1101", batch_no=2, reference=None)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert [item.worst_price for item in commits.state.reserved] == [Decimal("102")]
    assert commits.state.reasons == ()
    assert _shares(evaluation)["2330"] == 666


def test_t13_buys_with_and_without_a_batch_number_are_both_named(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    insert_buy(_db(desk), symbol="1101", batch_no=None, low=None, execution_date=MONDAY)
    insert_buy(_db(desk), symbol="1216", batch_no=3, high=None, execution_date=THURSDAY)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    reason = floor_sentences(evaluation.warnings)[1]
    assert reason.startswith(
        "有 2 張已發出、尚未入帳的買單沒有完整的限價帶（"
        "1101（沒有批次編號，預定 2026-08-10 執行）、"
        "1216 第 3 批（預定 2026-08-13 執行）），"
    )
    assert "None" not in "".join(evaluation.warnings)
    assert "第  批" not in reason


@pytest.mark.parametrize(
    ("missing", "sentence"),
    [
        (
            {"reference_price": None},
            "2330 第 1 批：依據資料日 2026-08-11 沒有參考價，"
            "無法估算這張買單最多會用掉多少現金，本批不開買單。",
        ),
        (
            {"limit_low": None},
            "2330 第 1 批：無法估算這張買單最多會用掉多少現金，本批不開買單。",
        ),
        (
            {"limit_high": None},
            "2330 第 1 批：無法估算這張買單最多會用掉多少現金，本批不開買單。",
        ),
    ],
)
@pytest.mark.parametrize("cash", ["1000000", "-1"])
def test_t13_a_new_buy_that_cannot_be_priced_gets_no_share_and_says_why(
    tmp_path: Path, missing: dict[str, None], sentence: str, cash: str
) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal(cash))
    line = buy_line().model_copy(update=missing)
    evaluation = evaluation_of(desk.store, [line])

    commit = commit_of(desk.store, evaluation)

    assert commit.written == [] and log_rows(_db(desk)) == []
    assert commit.cash_floor is not None
    assert not commit.cash_floor.cut_nothing
    notes = wording.cash_floor_notes(
        commit.cash_floor, params=evaluation.params, data_date=evaluation.data_date
    )
    # RC-2007 第 2 點: this one is about missing data, so it is stated either way.
    assert notes[-1] == sentence
    assert (PAUSED in notes) is (cash == "-1")


def test_t13_negative_cash_and_an_unbounded_buy_state_reasons_1_and_4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("-1"))
    hold(desk.store, "2330", 1, shares=100)
    insert_buy(_db(desk), symbol="1101", low=None)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert commits.state.reasons == ("cash_negative", "reserve_unbounded")
    sentences = floor_sentences(evaluation.warnings)
    assert len(sentences) == 3
    assert sentences[1].startswith("帳上現金為 -1 元，是負數。")
    assert sentences[2].startswith("有 1 張已發出、尚未入帳的買單沒有完整的限價帶（")


def test_t13_an_unvalued_holding_and_an_unbounded_buy_state_reasons_3_and_4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    for batch_no in (1, 2):
        hold(desk.store, "1101", batch_no, shares=100, peak_close=None)
        _drop_cost(desk.store, "1101", batch_no)
    insert_buy(_db(desk), symbol="1216", low=None)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert commits.state.reasons == ("holding_unvalued", "reserve_unbounded")
    assert (commits.state.holdings_value, commits.state.total_assets) == (None, None)
    sentences = floor_sentences(evaluation.warnings)
    assert len(sentences) == 3
    assert sentences[1] == (  # one symbol, listed once
        "持股 1101 沒有當天收盤價、買進後的最高收盤價，也沒有買進成本，"
        "無法估算總資產，所以算不出現金比例。"
    )
    assert sentences[2].startswith("有 1 張已發出、尚未入帳的買單沒有完整的限價帶（")


def _drop_cost(store: PlaybookStore, symbol: str, batch_no: int) -> None:
    batch = store.get_batch(symbol, batch_no)
    assert batch is not None
    store.save_batch(batch.model_copy(update={"cost": None, "peak_close": None}))


# --- T-15: one lock, one connection -------------------------------------------------------


def test_t15_nothing_else_runs_while_the_lock_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _two(tmp_path, "100000")
    events: list[tuple[int, str]] = []
    opened = 0
    real_connect = desk.store._connect
    real_bars = desk.prices.get_daily_bars

    def connect() -> sqlite3.Connection:
        nonlocal opened
        opened += 1
        serial = opened
        events.append((serial, "-- open"))
        conn = real_connect()
        conn.set_trace_callback(lambda sql: events.append((serial, " ".join(sql.split()))))
        return conn

    def get_daily_bars(*args: Any, **kwargs: Any) -> Any:
        events.append((0, "-- load"))
        return real_bars(*args, **kwargs)

    monkeypatch.setattr(desk.store, "_connect", connect)
    monkeypatch.setattr(desk.prices, "get_daily_bars", get_daily_bars)

    desk.service.evaluate_today(today=TUESDAY)

    # The only write lock of this run that sizes buys is the evaluation's.
    begins = [at for at, (_, sql) in enumerate(events) if sql == "BEGIN IMMEDIATE"]
    (begin,) = [
        at
        for at in begins
        if any("INSERT INTO playbook_directives" in sql for _, sql in events[at:])
    ]
    serial = events[begin][0]
    commit = next(at for at in range(begin, len(events)) if events[at] == (serial, "COMMIT"))
    held = events[begin : commit + 1]
    assert {owner for owner, _ in held} == {serial}
    statements = [sql for _, sql in held]

    def at(text: str) -> int:
        return next(place for place, sql in enumerate(statements) if text in sql)

    order = [
        at("BEGIN IMMEDIATE"),
        at("SELECT 1 FROM playbook_directives"),  # K1／K2
        at("FROM playbook_batches ORDER BY"),
        at("SELECT key, value FROM playbook_state"),
        at("(settled = 0 OR status = 'executed')"),
        at("SELECT payload FROM playbook_rule_params"),
        at("INSERT INTO playbook_directives"),
        at("INSERT INTO playbook_schedule"),
        at("COMMIT"),
    ]
    assert order == sorted(order)
    assert events.index((0, "-- load")) < begin
    assert not [event for event in events[begin:] if event == (0, "-- load")]


def test_t15_the_read_before_the_lock_is_one_read_transaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    traces: list[list[str]] = []
    real_connect = desk.store._connect

    def connect() -> sqlite3.Connection:
        conn = real_connect()
        traces.append([])
        conn.set_trace_callback(traces[-1].append)
        return conn

    monkeypatch.setattr(desk.store, "_connect", connect)
    desk.store.read_cash_floor_inputs(TUESDAY)

    (trace,) = traces
    assert trace[0] == "BEGIN" and trace[-1] == "COMMIT"
    assert len(trace) == 5
    assert all(sql.lstrip().startswith("SELECT") for sql in trace[1:-1])


# --- the commit's own guards --------------------------------------------------------------


def test_a_previewed_buy_without_a_candidate_is_refused(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    evaluation = evaluation_of(desk.store, [buy_line()], buy_candidates=())
    with pytest.raises(ValueError, match="without a candidate"):
        commit_of(desk.store, evaluation)
    assert log_rows(_db(desk)) == []


def test_the_plan_cannot_be_left_out(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    with pytest.raises(TypeError, match="plan"):
        desk.store.commit_evaluation(  # type: ignore[call-arg]
            evaluation_of(desk.store, [buy_line()]), as_of=TUESDAY
        )


@pytest.mark.parametrize(
    "change", [{"shares": 667}, {"shares": 0}, {"symbol": "1101"}, {"action": "sell"}]
)
def test_a_plan_that_returns_more_than_it_was_given_writes_nothing(
    tmp_path: Path, change: dict[str, Any]
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    evaluation = evaluation_of(desk.store, [buy_line()])
    good = commit_plan(evaluation)

    def plan(inputs: Any, lines: Any) -> Any:
        sized = good(inputs, lines)
        return sized.model_copy(
            update={"directives": tuple(line.model_copy(update=change) for line in lines)}
        )

    with pytest.raises(ValueError, match="was not given"):
        desk.store.commit_evaluation(evaluation, plan=plan, as_of=TUESDAY)
    assert log_rows(_db(desk)) == []


def commit_plan(evaluation: PlaybookEvaluation) -> Callable[[Any, Any], Any]:
    from tests.same_day_helpers import floor_plan

    return floor_plan(evaluation)


# --- T-22: nothing internal in the response -----------------------------------------------


def test_t22_the_preview_fields_never_leave_the_process(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("50000"))
    app.dependency_overrides[get_playbook_service] = lambda: desk.service
    app.dependency_overrides[get_cap1_reading] = lambda: Cap1Reading(
        weight=Decimal("0.10"), from_default=False
    )
    try:
        with TestClient(app, headers=CLIENT_HEADERS) as client:
            text = client.get("/api/playbook/today").text
    finally:
        app.dependency_overrides.clear()
    dumped = desk.service.evaluate_today(today=TUESDAY).model_dump_json()
    assert "本批股數由 666 股縮減為 343 股" in text
    for name in (
        "buy_candidates",
        "floor_preview_notes",
        "complete_before_floor",
        '"cash_floor"',
        "allocations",
    ):
        assert name not in text
        assert name not in dumped


# --- T-25: the rules move between the evaluation and its commit ---------------------------


def _new_rules(store: PlaybookStore, **changes: Any) -> None:
    current = store.active_params(TUESDAY)
    store.submit_rule_change(current.model_copy(update=changes))


def _hold_a_stop_loss(store: PlaybookStore, symbol: str) -> None:
    """Batch 1 meets S1 at a close of 100 (112 x 0.90); batches 2 and 3 keep S2 and S3 off."""
    hold(store, symbol, 1, shares=300, cost="112")
    for batch_no in (2, 3):
        hold(store, symbol, batch_no, shares=300, cost="100")


_RULE_MOVES: tuple[dict[str, Any], ...] = (
    {"version": 2, "effective_date": MONDAY, "cash_floor_ratio": Decimal("0.10")},
    {"cash_floor_ratio": Decimal("0.10")},  # the same version, replaced
    {"version": 2, "effective_date": MONDAY, "p1_ratio": Decimal("1.30")},  # same floor
)


@pytest.mark.parametrize("changes", _RULE_MOVES)
def test_t25_no_buy_is_written_when_the_rules_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changes: dict[str, Any]
) -> None:
    desk = _two(tmp_path, "1000000")
    _hold_a_stop_loss(desk.store, "2330")
    commits = record_commits(desk, monkeypatch, before=lambda: _new_rules(desk.store, **changes))

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert _shares(commits.evaluations[0]) == {"1101": 666}
    assert [(line.symbol, line.rule_id) for line in evaluation.directives] == [("2330", "S1")]
    assert commits.state.reasons == ("rules_changed",)
    assert commits.state.rules_version == changes.get("version", 1)
    assert floor_sentences(evaluation.warnings) == [
        PAUSED,
        "這次計算過程中規則設定有變動，買進股數是依變動前的設定算出，所以不採用；"
        "下一次評估會依目前生效的設定重新計算。",
    ]
    assert evaluation.rules_fully_evaluated is False


def test_t25_a_rule_change_for_a_later_day_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = open_desk(tmp_path / "playbook.db")
    record_commits(
        desk,
        monkeypatch,
        before=lambda: _new_rules(
            desk.store, version=2, effective_date=WEDNESDAY, cash_floor_ratio=Decimal("0.9")
        ),
    )
    assert _shares(desk.service.evaluate_today(today=TUESDAY)) == {"2330": 666}


@pytest.mark.parametrize(
    ("unbounded", "reasons", "starts"),
    [
        (True, ("reserve_unbounded", "rules_changed"), ("有 1 張已發出", "這次計算過程中")),
        (
            False,
            ("rules_changed", "insufficient_after_reserve"),
            ("這次計算過程中", "計入尚未入帳買單的預留 67,932 元後"),
        ),
    ],
)
def test_t25_moved_rules_are_stated_with_every_other_reason(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    unbounded: bool,
    reasons: tuple[str, ...],
    starts: tuple[str, str],
) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("1000000" if unbounded else "90000"))
    insert_buy(_db(desk), symbol="1101", low=None if unbounded else "98")
    commits = record_commits(
        desk, monkeypatch, before=lambda: _new_rules(desk.store, **_RULE_MOVES[2])
    )

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert commits.state.reasons == reasons
    sentences = floor_sentences(evaluation.warnings)
    assert len(sentences) == 3
    assert all(text.startswith(start) for text, start in zip(sentences[1:], starts, strict=True))


# --- T-27: refreshes, order, estimates, days without a buy --------------------------------


def test_t27_a_refresh_of_a_shrunk_day_says_nothing_new(tmp_path: Path) -> None:
    desk = _two(tmp_path, "100000")
    first = desk.service.evaluate_today(today=TUESDAY)
    rows = log_rows(_db(desk))

    second = desk.service.evaluate_today(today=TUESDAY)

    assert log_rows(_db(desk)) == rows
    assert second.directives == first.directives
    text = "".join(second.warnings)
    assert "本次評估沒有產生" not in text and "縮減為" not in text and "不開買單" not in text
    assert not _entry_notes(second)
    assert _entry_notes(second, cash=desk, to="100") == 1


def _entry_notes(evaluation: PlaybookEvaluation, *, cash: Desk | None = None, to: str = "") -> int:
    """How many SAME_DAY_EARLIER_ENTRY_NOTE there are -- after moving the cash, if asked."""
    if cash is not None:
        cash.store.set_cash(Decimal(to))
        evaluation = cash.service.evaluate_today(today=TUESDAY)
    head = wording.SAME_DAY_EARLIER_ENTRY_NOTE.partition("{")[0]
    tail = wording.SAME_DAY_EARLIER_ENTRY_NOTE.rpartition("}")[2]
    return sum(
        1 for warning in evaluation.warnings if warning.startswith(head) and warning.endswith(tail)
    )


@pytest.mark.parametrize(("cash", "noted"), [("146", 0), ("145", 1)])
def test_t27_the_earlier_buy_is_noted_once_the_cash_cannot_pay_one_share_of_it(
    tmp_path: Path, cash: str, noted: int
) -> None:
    """146 x 0.7 = 102.2 buys one share at 102; 145 x 0.7 = 101.5 does not."""
    desk = open_desk(tmp_path / "playbook.db")
    first = desk.service.evaluate_today(today=TUESDAY)
    assert _entry_notes(first, cash=desk, to=cash) == noted


def test_t27_lines_are_written_in_symbol_order_with_a_deferral_between(tmp_path: Path) -> None:
    desk = open_desk(tmp_path / "playbook.db", symbols=("1101", "2303", "2330", "9999"))
    desk.prices.seed("2303", bars("2303", 100.0, {TUESDAY: 110.0}))
    _hold_a_stop_loss(desk.store, "9999")

    desk.service.evaluate_today(today=TUESDAY)

    assert [(row[0], row[2]) for row in log_rows(_db(desk))] == [
        ("9999", "S1"),
        ("1101", "R1"),
        ("2303", "R2"),
        ("2330", "R1"),
    ]


_LONG = (
    "1101 在依據資料日 2026-08-11 沒有收盤價，"
    "總資產改用買進後的最高收盤價估算（沒有時用買進成本），"
    "本次的現金比例以這個估算值計算。當天實際收盤如果高於估算用的價格，"
    "實際現金比例會比本次計算的低。"
)
_SHORT = (
    "1101 在依據資料日 2026-08-11 沒有收盤價，"
    "總資產改用買進後的最高收盤價估算（沒有時用買進成本），"
    "估算值可能和實際市值不同。"
)


def _estimates(evaluation: PlaybookEvaluation) -> list[str]:
    return [warning for warning in evaluation.warnings if "總資產改用" in warning]


@pytest.mark.parametrize(("peak", "value"), [("150", "45000"), (None, "36000")])
def test_t27_an_estimated_holding_counts_and_is_disclosed_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, peak: str | None, value: str
) -> None:
    desk = _two(tmp_path, "1000000")
    _late(desk, "1101")
    for batch_no in (1, 2):
        hold(
            desk.store,
            "1101",
            batch_no,
            shares=150,
            cost="120",
            peak_close=None if peak is None else Decimal(peak),
        )
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert commits.state.holdings_value == Decimal(value)
    assert commits.state.estimated_symbols == ("1101",)
    assert _estimates(evaluation) == [_LONG]
    assert _shares(evaluation) == {"2330": 666}


@pytest.mark.parametrize("case", ["assets_not_positive", "unbounded"])
def test_t27_the_short_disclosure_when_no_ratio_can_be_computed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    desk = _two(tmp_path, "-50000" if case == "assets_not_positive" else "1000000")
    _late(desk, "1101")
    hold(desk.store, "1101", 1, shares=100)
    if case == "unbounded":
        insert_buy(_db(desk), symbol="1216", high=None)
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert commits.state.ratio_after_reserve is None
    assert _estimates(evaluation) == [_SHORT]
    assert floor_sentences(evaluation.warnings)[-1] == _SHORT  # after every reason


def test_t27_no_estimate_is_disclosed_next_to_a_holding_without_any_price(
    tmp_path: Path,
) -> None:
    desk = _two(tmp_path, "1000000")
    _late(desk, "1101")
    hold(desk.store, "1101", 1, shares=100)
    hold(desk.store, "1216", 1, shares=100)
    _drop_cost(desk.store, "1216", 1)

    evaluation = desk.service.evaluate_today(today=TUESDAY)

    assert _estimates(evaluation) == []
    assert floor_sentences(evaluation.warnings)[1].startswith("持股 1216 沒有當天收盤價")


@pytest.mark.parametrize("day", ["not_a_schedule_day", "frozen", "refresh"])
def test_t27_the_reasons_are_stated_on_a_day_without_a_buy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, day: str
) -> None:
    """RC-2303: whether a buy was due or not, after the sentence that says why none was."""
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("-5000"))
    if day == "refresh":
        # Every batch is held: nothing to buy on either run.
        for batch_no in (1, 2, 3):
            hold(desk.store, "2330", batch_no, shares=10)
        desk.service.evaluate_today(today=TUESDAY)
    else:
        hold(desk.store, "2330", 1, shares=30)
    if day == "frozen":
        desk.store.freeze(until=date(2026, 9, 1), reason="S3")
    commits = record_commits(desk, monkeypatch)

    evaluation = desk.service.evaluate_today(
        today=MONDAY if day == "not_a_schedule_day" else TUESDAY
    )

    assert commits.evaluations[-1].buy_candidates == ()
    # T = -5,000 + 3,000 = -2,000.
    assert floor_sentences(evaluation.warnings) == [
        PAUSED,
        "帳上現金為 -5,000 元，是負數。請對照券商帳戶的實際餘額，確認兩者是否一致。",
        "帳上現金加上持股市值合計為 -2,000 元，不是正數，無法計算現金比例。",
    ]
    if day == "refresh":
        return
    reason = (
        wording.NOT_SCHEDULE_DAY_NOTE.format(data_date=MONDAY.isoformat())
        if day == "not_a_schedule_day"
        else wording.FROZEN_NOTE.format(mode=wording.MODE_LABELS["frozen"])
    )
    assert evaluation.warnings.count(reason) == 1
    assert evaluation.warnings.index(reason) < evaluation.warnings.index(PAUSED)


def test_t27_an_empty_ledger_is_not_called_a_day_without_a_hit_while_buys_are_paused(
    tmp_path: Path,
) -> None:
    desk = open_desk(tmp_path / "playbook.db", cash=Decimal("-1"))
    for batch_no in (1, 2, 3):
        hold(desk.store, "2330", batch_no, shares=10)

    paused = desk.service.evaluate_today(today=TUESDAY)
    desk.store.set_cash(Decimal("1000000"))
    clear = desk.service.evaluate_today(today=TUESDAY)

    assert paused.directives == clear.directives == []
    assert (paused.rules_fully_evaluated, clear.rules_fully_evaluated) == (False, True)
    disclosure = compose(
        rules_version=1,
        deploy_ratio=Decimal("0.70"),
        n_targets=5,
        batches_per_target=3,
        deploy_ratio_pct="70%",
        cap1_reading=Cap1Reading(weight=Decimal("0.10"), from_default=False),
    )
    assert _to_response(paused, cap1_disclosure=disclosure).no_directive_note is None
    assert _to_response(clear, cap1_disclosure=disclosure).no_directive_note is not None
