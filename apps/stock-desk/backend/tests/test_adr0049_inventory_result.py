"""ADR-0049 D9 (PR-0): the Chinese inventory result (``adr0049_inventory/result_text.py``).

The expected texts below are typed out again from the risk officer's final text 5
(RC-2300 file) and final texts 1 and 2 (RC-2320 file) on purpose, never built from the module's
own constants.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from app.data import cache
from app.playbook.store import PlaybookStore
from scripts.adr0049_inventory import run_inventory as tool
from scripts.adr0049_inventory.result_text import result_text
from tests.test_adr0049_inventory import _exec, add_batch, add_line, set_cash

LOCAL_DAY = date(2026, 12, 27)

ITEMS = {
    "INVENTORY": "adr0049-d9/1",
    "as_of": "2026-12-26",
    "class_A_count": "1",
    "class_A_reserve_bounded_lines": "67932",
    "class_A_unbounded_count": "0",
    "class_B_count": "2",
    "class_B_reserve_bounded_lines": "1135864",
    "class_B_unbounded_count": "0",
    "class_C_count": "3",
    "class_C_reserve_bounded_lines": "999",
    "class_C_unbounded_count": "0",
    "class_D_count": "0",
    "class_D_reserve_bounded_lines": "0",
    "class_D_unbounded_count": "0",
    "total_count": "6",
    "total_reserve_bounded_lines": "1204794",
    "total_unbounded_count": "0",
    "consistency_ok": "1",
    "band_only_limit_low_missing": "0",
    "band_only_limit_high_missing": "0",
    "band_both_missing": "0",
    "band_complete_reference_missing": "4",
    "batch_no_null_count": "0",
    "ESTIMATE_cash_floor_ratio": "0.30",
    "ESTIMATE_B0": "1234567",
    "ESTIMATE_buys_paused": "0",
    "ESTIMATE_pause_reasons": "none",
}

CONTINUE = "結果：可以照步驟繼續。第一次計算仍可能縮減股數，或因為當天的資料不足而停止開新買單。"
CONTINUE_PAUSED = "結果：可以照步驟繼續。更新後預計會先停止開新買單，直到額度恢復；卡住的買單要等第二段上線才能處理，這段期間可能一直停著。"  # noqa: E501
STOP = "結果：請先停在這裡，不要更新，也不要打開產品，把這一行和上面的張數告訴我們，金額可以不用傳。原因：{}。"  # noqa: E501
NOT_COMPLETED = "結果：請先停在這裡，不要更新，不要打開產品，也不要再執行一次，把這一行告訴我們。原因：盤點工具沒有正常完成。"  # noqa: E501

FULL_TEXT = """\
盤點結果（2026-12-27，只讀取您帳冊的複本，沒有修改帳冊）

- 還沒記入帳冊的買單共 6 張，按可能成交的最高價格估算，共佔用 1,204,794 元。
  - 預定執行日還沒到：1 張，67,932 元。
  - 預定執行日已到，還沒有開盤價可以判定：2 張，1,135,864 元。
  - 同一批已經不在待買進狀態，系統不會再判定：3 張，999 元。
  - 系統判定成交、還沒扣帳：0 張，0 元。
  - 上面各項金額都分別進位到整數，相加後最多可能比合計多 3 元。
- 價格資料不完整的買單：只缺限價帶下限 0 張，只缺上限 0 張，上下限都缺 0 張；限價帶完整、但沒有參考價 4 張。
- 依電腦裡存下來的收盤價估算，更新後第一次計算時，可用來開新買單的額度約 1,234,567 元。這是估算，實際以更新後當天的計算為準。

結果：可以照步驟繼續。第一次計算仍可能縮減股數，或因為當天的資料不足而停止開新買單。"""  # noqa: E501

FULL_TEXT_UNKNOWN_BUDGET = """\
盤點結果（2026-12-27，只讀取您帳冊的複本，沒有修改帳冊）

- 還沒記入帳冊的買單共 6 張，按可能成交的最高價格估算，共佔用 1,204,794 元。其中 6 張算不出最多會用掉多少現金，沒有計入上面的金額。
  - 預定執行日還沒到：1 張，67,932 元。
  - 預定執行日已到，還沒有開盤價可以判定：2 張，1,135,864 元。
  - 同一批已經不在待買進狀態，系統不會再判定：3 張，999 元。
  - 系統判定成交、還沒扣帳：0 張，0 元。
  - 上面各項金額都分別進位到整數，相加後最多可能比合計多 3 元。
- 價格資料不完整的買單：只缺限價帶下限 1 張，只缺上限 2 張，上下限都缺 3 張；限價帶完整、但沒有參考價 4 張。
- 目前的資料算不出更新後可用來開新買單的額度。

結果：請先停在這裡，不要更新，也不要打開產品，把這一行和上面的張數告訴我們，金額可以不用傳。原因：有買單缺少限價帶、目前的資料算不出額度。"""  # noqa: E501


def render(**changes: str) -> str:
    return result_text(list({**ITEMS, **changes}.items()), inventory_date=LOCAL_DAY)


def result_line(text: str) -> str:
    lines = text.splitlines()
    assert [line for line in lines if line.startswith("結果：")] == [lines[-1]]
    return lines[-1]


# --- the whole text ----------------------------------------------------------------------


def test_the_full_text_is_the_final_text_word_for_word() -> None:
    assert render() == FULL_TEXT


def test_unbounded_lines_and_an_unknown_budget_use_their_own_sentences() -> None:
    text = render(
        total_unbounded_count="6",
        band_only_limit_low_missing="1",
        band_only_limit_high_missing="2",
        band_both_missing="3",
        ESTIMATE_B0="NA",
        ESTIMATE_pause_reasons="reserve_unbounded",
    )
    assert text == FULL_TEXT_UNKNOWN_BUDGET


# --- the result sentence -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("budget", "shown", "expected"),
    [
        ("1", "1", CONTINUE),
        ("0", "0", CONTINUE_PAUSED),
        ("-1234567", "-1,234,567", CONTINUE_PAUSED),
    ],
)
def test_the_budget_picks_the_sentence(budget: str, shown: str, expected: str) -> None:
    text = render(ESTIMATE_B0=budget, ESTIMATE_pause_reasons="nothing_left_after_reserve")
    assert f"可用來開新買單的額度約 {shown} 元。" in text
    assert result_line(text) == expected


STOP_CASES = [
    ({"consistency_ok": "0"}, "買單張數或金額加總不符"),
    ({"total_unbounded_count": "1"}, "有買單缺少限價帶"),
    ({"ESTIMATE_pause_reasons": "cash_negative,total_assets_not_positive"}, "帳上現金是負數"),
    ({"class_D_count": "1"}, "有買單判定成交但還沒扣帳"),
    ({"batch_no_null_count": "1"}, "有買單沒有批次編號"),
    ({"ESTIMATE_B0": "NA"}, "目前的資料算不出額度"),
]


@pytest.mark.parametrize(("changes", "reason"), STOP_CASES)
def test_every_stop_condition_alone(changes: dict[str, str], reason: str) -> None:
    text = render(**changes)
    assert result_line(text) == STOP.format(reason)
    assert text.startswith("盤點結果（")  # the numbers are still shown


@pytest.mark.parametrize("skipped", range(len(STOP_CASES)))
def test_every_reason_that_holds_is_listed_in_the_fixed_order(skipped: int) -> None:
    cases = [case for index, case in enumerate(STOP_CASES) if index != skipped]
    changes = {key: value for change, _ in reversed(cases) for key, value in change.items()}
    reasons = "、".join(reason for _, reason in cases)
    assert result_line(render(**changes)) == STOP.format(reasons)


def test_all_six_reasons_together() -> None:
    changes = {key: value for change, _ in STOP_CASES for key, value in change.items()}
    assert result_line(render(**changes)) == STOP.format(
        "買單張數或金額加總不符、有買單缺少限價帶、帳上現金是負數、"
        "有買單判定成交但還沒扣帳、有買單沒有批次編號、目前的資料算不出額度"
    )


# --- an inventory that did not complete --------------------------------------------------

UNUSED_KEYS = {
    "INVENTORY",
    "as_of",
    "class_A_unbounded_count",
    "class_B_unbounded_count",
    "class_C_unbounded_count",
    "class_D_unbounded_count",
    "ESTIMATE_cash_floor_ratio",
    "ESTIMATE_buys_paused",
}


@pytest.mark.parametrize("key", [key for key in ITEMS if key not in UNUSED_KEYS])
def test_a_missing_or_unreadable_item_shows_only_the_sentence(key: str) -> None:
    items = [(name, value) for name, value in ITEMS.items() if name != key]
    assert result_text(items, inventory_date=LOCAL_DAY) == NOT_COMPLETED
    if key != "ESTIMATE_pause_reasons":
        assert render(**{key: "?"}) == NOT_COMPLETED


def test_no_items_at_all_shows_only_the_sentence() -> None:
    assert result_text([], inventory_date=LOCAL_DAY) == NOT_COMPLETED


# --- the command line --------------------------------------------------------------------


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "copy.db"
    PlaybookStore(path)
    _exec(path, cache._CREATE_TABLE_SQL)
    return path


def test_the_items_used_here_are_the_ones_the_tool_prints(
    db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert tool.main([str(db)]) == tool.EXIT_OK
    printed = {line.split("\t")[0] for line in capsys.readouterr().out.splitlines()}
    assert set(ITEMS) <= printed


def test_result_mode_prints_the_text_with_the_local_date(
    db: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tool, "_local_today", lambda: LOCAL_DAY)
    add_batch(db, "2330", "planned")
    add_line(db, on="2000-01-03")
    set_cash(db, "150000")
    assert tool.main([str(db), "--result"]) == tool.EXIT_OK
    captured = capsys.readouterr()
    assert captured.err == ""
    lines = captured.out.splitlines()
    assert lines[0] == "盤點結果（2026-12-27，只讀取您帳冊的複本，沒有修改帳冊）"
    assert "  - 預定執行日已到，還沒有開盤價可以判定：1 張，67,932 元。" in lines
    assert "可用來開新買單的額度約 37,068 元。" in captured.out
    assert lines[-1] == CONTINUE


def test_a_stop_result_is_still_a_completed_run(
    db: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_line(db, "1101", settled=1, status="executed", batch_no=None)
    set_cash(db, "-1")
    assert tool.main([str(db), "--result"]) == tool.EXIT_OK
    assert capsys.readouterr().out.splitlines()[-1] == STOP.format(
        "帳上現金是負數、有買單判定成交但還沒扣帳、有買單沒有批次編號"
    )


def test_every_failure_prints_only_the_sentence(
    db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def outcome(*args: str) -> tuple[int, str, str]:
        code = tool.main([*args, "--result"])
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    only_sentence = (f"{NOT_COMPLETED}\n", "")
    assert outcome(str(tmp_path / "typo.db")) == (tool.EXIT_ERROR, *only_sentence)
    assert outcome(str(tmp_path / "stock-desk.db")) == (tool.EXIT_REFUSED, *only_sentence)
    assert outcome() == (tool.EXIT_USAGE, *only_sentence)
    assert outcome(str(db), "--as-of", "2026-12-26") == (tool.EXIT_USAGE, *only_sentence)
    monkeypatch.setattr(tool, "take_inventory", lambda conn, *, as_of: [("total_count", "1")])
    assert outcome(str(db)) == (tool.EXIT_ERROR, *only_sentence)


def test_result_mode_runs_by_file_path_and_writes_utf8(db: Path) -> None:
    """How the one-click file starts it, with a stdout that cannot encode Chinese by default."""
    run = subprocess.run(
        [sys.executable, "-X", "utf8=0", tool.__file__, str(db), "--result"],
        capture_output=True,
        check=False,
        cwd=db.parent,
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
    )
    assert (run.returncode, run.stderr) == (0, b"")
    text = run.stdout.decode("utf-8")
    assert text.startswith("盤點結果（")
    assert text.splitlines()[-1] == CONTINUE_PAUSED
