"""RC-1716 / N-185 (PR-E): the settlement summary in rule-level terms, and its 判定 0 筆 variant.

Ruling:
``work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md``
第一節 (RC-1730-A / RC-1730-B, RC-1734 I1～I8), under the conditions of
``work/reviews/2026-12-11-RC1716-1712另案裁示-RC1720至RC1728-風控.md`` RC-1721～RC-1723.

* literals -- both re-read from the ruling (``_after_bold``, RC-1734 I1), their
  placeholder sets, the forbidden words (RC-1723 c, RC-1734 I7);
* structure -- each template is formatted once in ``app/``, inside
  ``_settle_pending``, on a branch over ``settled`` itself, with ``pending`` the
  post-pass ``len(unsettled)`` (RC-1723 b, RC-1734 I3);
* the real API -- the three RC-1716 reproductions, several 預定執行日 in one run,
  判定 0 筆 by a missing open / by G1 / by another run's claim, and the N-185 page
  (RC-1723 e, RC-1734 I2～I5);
* the golden registration -- RC1716-D1 next to N168-D5 leaves exactly [(A), W-B3]
  (風控 RC-1783; tech-architect 修訂一 C-12).
"""

from __future__ import annotations

import ast
import json
import re
import string
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.data.interface import PriceBar
from app.playbook import service as service_module
from app.playbook import wording
from app.playbook.models import Directive, SettlementResult
from app.playbook.store import PlaybookStore
from tests.exit_idempotency_helpers import legacy_exit_line, log_like_before_n166
from tests.prb_ruling import RULING_1228D, appendix
from tests.same_day_helpers import (
    THURSDAY,
    WEDNESDAY,
    Desk,
    bars,
    buy_line,
    hold,
    log_like_before_n172a,
)
from tests.seam_helpers import (
    GOLDEN,
    clocked_desk,
    expected_bodies,
    load_registrations,
    serving,
)
from tests.test_playbook_n190_wording import B_FORBIDDEN, RULED

#: RC-2491 (ADR-0051 Decision 10) replaced RC-1730-A and RC-1730-B.
A_HEADING = "**R1　`SETTLEMENT_SUMMARY`**"
B_HEADING = "**R2　`SETTLEMENT_SUMMARY_NONE_JUDGED`**"
NAMES = ("SETTLEMENT_SUMMARY", "SETTLEMENT_SUMMARY_NONE_JUDGED")

APP_ROOT = Path(wording.__file__).resolve().parents[1]
SERVICE_SOURCE = Path(service_module.__file__)
WORDING_SOURCE = Path(wording.__file__)

ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
OUT_OF_RANGE = "預定執行日在範圍之外的指令不計入"
BROKER = "實際成交結果以你的券商回報為準。"

#: RC-1734 I7, on top of :data:`B_FORBIDDEN` (RC-1722 第 10 條).
SUMMARY_FORBIDDEN = ("今日", "即時", "最新", "已更新", "已處理", "已完成")


def _summary_a(*, executed: int, missed: int, pending: int) -> str:
    return wording.SETTLEMENT_SUMMARY.format(executed=executed, missed=missed, pending=pending)


def _summary_b(*, pending: int) -> str:
    return wording.SETTLEMENT_SUMMARY_NONE_JUDGED.format(pending=pending)


# --- literals (RC-1734 I1, I7; RC-1723 c) -----------------------------------------------------


def test_both_are_the_ruling_verbatim() -> None:
    assert wording.SETTLEMENT_SUMMARY == appendix(A_HEADING)
    assert wording.SETTLEMENT_SUMMARY_NONE_JUDGED == appendix(B_HEADING)


def test_both_are_registered_in_ruled_against_this_ruling() -> None:
    assert RULED["SETTLEMENT_SUMMARY"] == (RULING_1228D, A_HEADING, True)
    assert RULED["SETTLEMENT_SUMMARY_NONE_JUDGED"] == (RULING_1228D, B_HEADING, True)


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}


def test_placeholders() -> None:
    """RC-1730: (A) the three counts, (B) ``{pending}`` alone; no date (RC-1733)."""
    assert _fields(wording.SETTLEMENT_SUMMARY) == {"executed", "missed", "pending"}
    assert _fields(wording.SETTLEMENT_SUMMARY_NONE_JUDGED) == {"pending"}


@pytest.mark.parametrize("name", NAMES)
def test_no_forbidden_word_and_no_dated_basis(name: str) -> None:
    sentence = getattr(wording, name)
    for banned in (*B_FORBIDDEN, *SUMMARY_FORBIDDEN):
        assert banned not in sentence, (name, banned)
    assert re.search(r"依\s*{", sentence) is None
    assert ISO_DATE.search(sentence) is None


@pytest.mark.parametrize("name", NAMES)
def test_head_scope_and_tail_are_kept(name: str) -> None:
    """RC-1722 第 5～7 條, but RC-2491 lets the pointer to the recent list follow the
    broker clause: the clause is still there, whole, and the full text is pinned."""
    sentence = getattr(wording, name)
    assert sentence.startswith("T+1 結算：")
    assert f"，{OUT_OF_RANGE}；" in sentence
    assert sentence.count(BROKER[:-1]) == 1
    assert (
        sentence
        == {
            "SETTLEMENT_SUMMARY": (
                "T+1 結算：各筆指令依其預定執行日的開盤價判定。只算本次結算（含全"
                "部出清的賣出）：帳冊判定成交 {executed} 筆、帳冊判定未成"
                "交（MISSED）{missed} 筆；本次結算範圍內另有未結算 {"
                "pending} 筆，預定執行日在範圍之外的指令不計入；實際成交結果"
                "以你的券商回報為準。逐筆判定請看排程台頁面的「近期帳冊判定紀錄」（該"
                "區塊不含全部出清的賣出，筆數不一定相同）。"
            ),
            "SETTLEMENT_SUMMARY_NONE_JUDGED": (
                "T+1 結算：本次結算沒有判定任何指令；本次結算範圍內維持待結算的指"
                "令有 {pending} 筆，預定執行日在範圍之外的指令不計入；實際"
                "成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前"
                "的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定"
                "紀錄」（全部出清的賣出不在那裡）。"
            ),
        }[name]
    )


def test_the_none_judged_variant_is_not_nothing_pending() -> None:
    """RC-1734 I6: one shared opening clause, never the same sentence."""
    head = "T+1 結算：本次結算沒有判定任何指令；"
    assert wording.SETTLEMENT_SUMMARY_NONE_JUDGED.startswith(head)
    assert wording.SETTLEMENT_NOTHING_PENDING.startswith(head)
    for pending in (0, 1, 2):
        assert _summary_b(pending=pending) != wording.SETTLEMENT_NOTHING_PENDING
    assert "依" not in wording.SETTLEMENT_SUMMARY_NONE_JUDGED  # RC-1721: no 「依…判定」


# --- structure (RC-1723 b, RC-1734 I3) --------------------------------------------------------


def _app_sources() -> list[Path]:
    return sorted(APP_ROOT.rglob("*.py"))


def _function(path: Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    (found,) = [
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    return found


def _format_calls(node: ast.AST, name: str) -> list[ast.Call]:
    return [
        call
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "format"
        and ast.unparse(call.func.value) == f"wording.{name}"
    ]


@pytest.mark.parametrize("name", NAMES)
def test_each_template_is_formatted_once_in_app_inside_settle_pending(name: str) -> None:
    needle = f"{name}.format("
    counts = {
        path: path.read_text(encoding="utf-8").count(needle)
        for path in _app_sources()
        if needle in path.read_text(encoding="utf-8")
    }
    assert counts == {SERVICE_SOURCE: 1}
    assert len(_format_calls(_function(SERVICE_SOURCE, "_settle_pending"), name)) == 1


def test_the_branch_is_on_settled_and_pending_is_the_post_pass_unsettled() -> None:
    settle = _function(SERVICE_SOURCE, "_settle_pending")
    (branch,) = [
        node
        for node in ast.walk(settle)
        if isinstance(node, ast.If) and _format_calls(node, "SETTLEMENT_SUMMARY")
    ]
    assert ast.unparse(branch.test) == "settled"
    (a_call,) = [c for stmt in branch.body for c in _format_calls(stmt, "SETTLEMENT_SUMMARY")]
    (b_call,) = [
        c for stmt in branch.orelse for c in _format_calls(stmt, "SETTLEMENT_SUMMARY_NONE_JUDGED")
    ]
    assert {k.arg: ast.unparse(k.value) for k in a_call.keywords} == {
        "executed": "result.executed",
        "missed": "result.missed",
        "pending": "len(unsettled)",
    }
    assert {k.arg: ast.unparse(k.value) for k in b_call.keywords} == {"pending": "len(unsettled)"}
    assert not a_call.args and not b_call.args

    # RC-1734 I3: ``unsettled`` is final (G1 reasons, then N1／N1b) before the branch.
    assignments: list[ast.Assign | ast.AnnAssign] = [
        node
        for node in ast.walk(settle)
        if (
            isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == ["unsettled"]
        )
        or (isinstance(node, ast.AnnAssign) and ast.unparse(node.target) == "unsettled")
    ]
    assignments.sort(key=lambda node: node.lineno)
    assert [ast.unparse(node.value) for node in assignments if node.value is not None] == [
        "[]",
        "self._with_batch_filled_reasons(unsettled, blocked)",
        "self._with_stale_exit_notes(unsettled, loaded)",
    ]
    assert assignments[-1].lineno < branch.lineno


def test_nothing_else_in_app_reads_the_two_templates_or_the_sentences() -> None:
    """Only ``wording`` (definition) and ``service`` (the branch) name them; no
    module keys on the sentence text (RC-1734 I6)."""
    for path in _app_sources():
        text = path.read_text(encoding="utf-8")
        if path not in (WORDING_SOURCE, SERVICE_SOURCE):
            for name in NAMES:
                assert name not in text, (path, name)
        if path != WORDING_SOURCE:
            assert "T+1 結算：" not in text, path
            assert "本次結算沒有判定任何指令" not in text, path


# --- the real API (RC-1723 e, RC-1734 I2～I5) --------------------------------------------------


def _desk(tmp_path: Path) -> Desk:
    return clocked_desk(tmp_path / "playbook.db")


def _pin(desk: Desk, day: date) -> None:
    """Pin ``/today`` and ``POST /settle`` to ``day`` (``today=`` injection, no clock patch)."""
    desk.service.pinned = day
    real = desk.service.settle_on_request

    def settle_on_request(*, today: date | None = None) -> SettlementResult:
        return real(today=today or day)

    desk.service.settle_on_request = settle_on_request  # type: ignore[method-assign]


def _with_opens(
    symbol: str, opens: dict[date, str], *, missing: frozenset[date] = frozenset()
) -> list[PriceBar]:
    return [
        bar.model_copy(update={"open": Decimal(opens[bar.date])}) if bar.date in opens else bar
        for bar in bars(symbol, 100.0)
        if bar.date not in missing
    ]


def _today(desk: Desk) -> dict[str, Any]:
    with serving(desk) as client:
        response = client.get("/api/playbook/today")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _settle(desk: Desk) -> dict[str, Any]:
    with serving(desk) as client:
        response = client.post("/api/playbook/settle")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _summaries(settlement: dict[str, Any]) -> list[str]:
    """Every 「T+1 結算：」 sentence of the run -- (A), (B), NOTHING_PENDING alike, so
    the caller's exact comparison also rules out a second or a different one."""
    return [text for text in settlement["warnings"] if text.startswith("T+1 結算：")]


def _assert_a(settlement: dict[str, Any], *, executed: int, missed: int, pending: int) -> str:
    """(A) with these counts, exactly once; RC-1734 I2 and I4 on the one element."""
    # I2: (A) is only ever rendered for a run that judged at least one line.
    assert settlement["executed"] + settlement["missed"] == len(settlement["settled"]) >= 1
    assert (settlement["executed"], settlement["missed"]) == (executed, missed)
    assert len(settlement["unsettled"]) == pending
    summary = _summary_a(executed=executed, missed=missed, pending=pending)
    assert _summaries(settlement) == [summary]
    assert ISO_DATE.search(summary) is None  # I4: the summary element alone
    assert wording.SETTLEMENT_NOTHING_PENDING not in settlement["warnings"]
    return summary


def _assert_b(settlement: dict[str, Any], *, pending: int) -> str:
    assert settlement["settled"] == []
    assert (settlement["executed"], settlement["missed"]) == (0, 0)
    summary = _summary_b(pending=pending)
    assert len(settlement["unsettled"]) == pending
    assert _summaries(settlement) == [summary]
    assert ISO_DATE.search(summary) is None  # I4
    assert wording.SETTLEMENT_NOTHING_PENDING not in settlement["warnings"]
    # RC-1721: W-B3 and N2 only follow a claimed line, so (B) is the last warning.
    assert settlement["warnings"][-1] == summary
    return summary


def _exit_due(desk: Desk, *lines: Directive) -> None:
    log_like_before_n166(desk.store, list(lines))


# -- the three RC-1716 reproductions --


def test_late_back_fill_judges_on_the_lines_own_day_and_says_no_date(tmp_path: Path) -> None:
    """(a): no Wednesday bar on Wednesday; Thursday brings it back with its own open."""
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    _exit_due(desk, legacy_exit_line("2454", 200))  # 預定執行日 WEDNESDAY
    desk.prices.seed("2454", _with_opens("2454", {}, missing=frozenset({WEDNESDAY})))

    _pin(desk, WEDNESDAY)
    wednesday = _today(desk)["settlement"]
    _assert_b(wednesday, pending=1)

    desk.prices.seed("2454", _with_opens("2454", {WEDNESDAY: "47.00", THURSDAY: "53.00"}))
    _pin(desk, THURSDAY)
    thursday = _today(desk)["settlement"]

    _assert_a(thursday, executed=1, missed=0, pending=0)
    assert thursday["settled_on"] == THURSDAY.isoformat()  # the field keeps its meaning
    (line,) = thursday["settled"]
    assert line["open_price"] == "47.00"
    assert f"預定執行日 {WEDNESDAY.isoformat()}" in line["line"]


def test_page_not_opened_on_the_day_needs_no_data_gap(tmp_path: Path) -> None:
    """(b): every bar is there; the first settlement simply runs on Thursday."""
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    _exit_due(desk, legacy_exit_line("2454", 200))
    desk.prices.seed("2454", _with_opens("2454", {WEDNESDAY: "47.00", THURSDAY: "53.00"}))
    _pin(desk, THURSDAY)

    body = _settle(desk)

    _assert_a(body, executed=1, missed=0, pending=0)
    assert body["settled_on"] == THURSDAY.isoformat()
    assert body["settled"][0]["open_price"] == "47.00"


def test_settled_on_the_day_itself(tmp_path: Path) -> None:
    """The control: same sentence on the 預定執行日 itself."""
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    _exit_due(desk, legacy_exit_line("2454", 200))
    desk.prices.seed("2454", _with_opens("2454", {WEDNESDAY: "47.00"}))
    _pin(desk, WEDNESDAY)

    body = _settle(desk)

    _assert_a(body, executed=1, missed=0, pending=0)
    assert body["settled_on"] == WEDNESDAY.isoformat()


def test_several_execution_dates_in_one_run(tmp_path: Path) -> None:
    """(d): two 預定執行日 judged together; one rule-level sentence for both."""
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    hold(desk.store, "2454", 2, shares=200)
    _exit_due(
        desk,
        legacy_exit_line("2454", 200, execution_date=WEDNESDAY),
        legacy_exit_line("2454", 200, execution_date=THURSDAY).model_copy(update={"batch_no": 2}),
    )
    desk.prices.seed("2454", _with_opens("2454", {WEDNESDAY: "47.00", THURSDAY: "53.00"}))
    _pin(desk, THURSDAY)

    body = _settle(desk)

    _assert_a(body, executed=2, missed=0, pending=0)
    days = sorted(item["directive"]["execution_date"] for item in body["settled"])
    assert days == [WEDNESDAY.isoformat(), THURSDAY.isoformat()]
    assert sorted(item["open_price"] for item in body["settled"]) == ["47.00", "53.00"]


def test_a_missed_buy_and_a_pending_line_share_one_summary(tmp_path: Path) -> None:
    """(A)'s three counts at once: executed, MISSED and an in-range line left pending."""
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    _exit_due(desk, legacy_exit_line("2454", 200), legacy_exit_line("3008", 100))
    log_like_before_n172a(desk.store, [buy_line(reference="50")])  # band 49～51, open 100
    desk.prices.seed("2454", _with_opens("2454", {WEDNESDAY: "47.00"}))
    _pin(desk, WEDNESDAY)

    body = _settle(desk)

    _assert_a(body, executed=1, missed=1, pending=1)
    assert [item["directive"]["symbol"] for item in body["unsettled"]] == ["3008"]


# -- 判定 0 筆 (B) --


def test_none_judged_because_no_line_has_an_open(tmp_path: Path) -> None:
    desk = _desk(tmp_path)
    hold(desk.store, "2454", 1, shares=200)
    _exit_due(desk, legacy_exit_line("2454", 200), legacy_exit_line("3008", 100))
    desk.prices.seed("2454", _with_opens("2454", {}, missing=frozenset({WEDNESDAY})))
    _pin(desk, WEDNESDAY)

    body = _settle(desk)

    summary = _assert_b(body, pending=2)
    assert body["warnings"] == [*(item["reason"] for item in body["unsettled"]), summary]


def test_none_judged_because_g1_refused_the_only_line(tmp_path: Path) -> None:
    """A buy for a batch that is already open: priced, refused by the claim (G1)."""
    desk = _desk(tmp_path)
    hold(desk.store, "2330", 1)
    log_like_before_n172a(desk.store, [buy_line()])
    _pin(desk, WEDNESDAY)

    body = _settle(desk)

    summary = _assert_b(body, pending=1)
    (line,) = body["unsettled"]
    assert line["reason"].startswith("2330第 1 批買進")  # SETTLEMENT_BATCH_ALREADY_FILLED_NOTE
    assert body["warnings"] == [line["reason"], summary]


def _claimed_elsewhere(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    """RC-1734 I3: another run claims every priced line first; G1 is not the cause."""

    def claim_directive(self: PlaybookStore, directive_id: int, **_: Any) -> bool:
        return False

    def batch_blocking_claim(self: PlaybookStore, directive_id: int) -> None:
        return None

    monkeypatch.setattr(PlaybookStore, "claim_directive", claim_directive)
    monkeypatch.setattr(PlaybookStore, "batch_blocking_claim", batch_blocking_claim)


def test_none_judged_because_another_run_claimed_every_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _desk(tmp_path)
    hold(desk.store, "2330", 1)
    _exit_due(desk, legacy_exit_line("2330", 300))
    _pin(desk, WEDNESDAY)
    _claimed_elsewhere(desk, monkeypatch)

    body = _settle(desk)

    summary = _assert_b(body, pending=0)
    assert body["unsettled"] == []
    assert body["warnings"] == [summary]


def test_claimed_elsewhere_and_missing_opens_count_only_the_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk = _desk(tmp_path)
    hold(desk.store, "2330", 1)
    hold(desk.store, "2454", 1, shares=200)
    hold(desk.store, "3008", 1, shares=100)
    _exit_due(
        desk,
        legacy_exit_line("2330", 300),
        legacy_exit_line("2454", 200),
        legacy_exit_line("3008", 100),
    )
    # 2330 is priced and claimed by another run; 2454 and 3008 have no Wednesday bar.
    desk.prices.seed("2454", _with_opens("2454", {}, missing=frozenset({WEDNESDAY})))
    _pin(desk, WEDNESDAY)
    _claimed_elsewhere(desk, monkeypatch)

    body = _settle(desk)

    _assert_b(body, pending=2)
    assert sorted(item["directive"]["symbol"] for item in body["unsettled"]) == ["2454", "3008"]


# -- N-185 (RC-1734 I5) --


def test_n185_a_later_exit_in_the_block_is_outside_the_count(tmp_path: Path) -> None:
    """``/today`` on Wednesday: an R1 buy due today is judged, while the block lists
    the exit submitted today, due Thursday -- outside this settlement's range."""
    desk = _desk(tmp_path)
    hold(desk.store, "2330", 2)
    log_like_before_n172a(desk.store, [buy_line(batch_no=1)])  # due WEDNESDAY
    desk.service.emergency_exit(today=WEDNESDAY)  # batch 2, due THURSDAY
    _pin(desk, WEDNESDAY)

    body = _today(desk)

    later = [
        line
        for line in body["pending_exit_directives"]
        if line["directive"]["execution_date"] > WEDNESDAY.isoformat()
    ]
    assert [
        (line["directive"]["batch_no"], line["directive"]["execution_date"]) for line in later
    ] == [(2, THURSDAY.isoformat())]
    rows = [row for section in body["pending_exit_block"]["sections"] for row in section["rows"]]
    assert [(row["symbol"], row["batch_no"]) for row in rows] == [("2330", 2)]
    settlement = body["settlement"]
    summary = _assert_a(settlement, executed=1, missed=0, pending=0)
    assert OUT_OF_RANGE in summary
    assert [item["directive"]["rule_id"] for item in settlement["settled"]] == ["R1"]


# -- the golden registration (風控 RC-1783; tech-architect 修訂一 C-12, 釐清八 E-35) --

#: N168-D5 as registered (``approved/n168.json``), fixed here so a registration
#: that touches it fails (RC-1783: D5 stays as it is).
D5_SOURCE = (
    "ADR-0034 Decision 5 W-B3（work/reviews/2026-10-31-N168方案裁示-風控.md 第二節之五；"
    "緊接 SETTLEMENT_SUMMARY）；末句依 work/reviews/2026-11-04-N168停止點S3至S6裁示-風控.md "
    "第二節第 2 點修訂版逐字定稿"
)
D5_APPROVAL = (
    "work/reviews/2026-11-04-ADR0035補充四釐清二-tech-architect.md E-8"
    "（N-168 預先核准清單，E-7 第 2 點）"
)


def test_the_registered_settlement_list_is_exactly_the_summary_then_w_b3() -> None:
    registrations = load_registrations()
    (d5,) = [
        delta
        for registration in registrations
        for delta in registration.deltas
        if delta["id"] == "N168-D5"
    ]
    assert (d5["source"], d5["approval"]) == (D5_SOURCE, D5_APPROVAL)
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    expected = expected_bodies(golden, registrations)
    assert expected["after_exit"]["today_next_day"]["settlement"]["warnings"] == [
        wording.SETTLEMENT_SUMMARY.format(executed=3, missed=0, pending=0),
        d5["after"],
    ]
