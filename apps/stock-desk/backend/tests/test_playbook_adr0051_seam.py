"""The exact content SEAM-T2 cannot see: it drops ``added_keys`` (seam ruling 3.3).

On the golden scenarios with a fixed clock: ``recent_settlements`` in full, the three
``result_text`` values, and that the key appears in no other place.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.playbook import wording as w
from tests.recent_settlement_helpers import forbidden_in, freeze_clock
from tests.seam_helpers import APPROVED, SCENARIOS

NOW = datetime(2026, 8, 12, 10, 0, tzinfo=UTC)
STANDING = list(w.RECENT_SETTLEMENTS_STANDING_NOTES)


def _period(start: str) -> str:
    return (
        f"列出帳冊判定日（台北）{start} 起到 2026-08-12 的紀錄；"
        "沒有可用判定日期的排在最後，不受期間限制。"
    )


#: ``after_exit`` and ``authored``: one bar a calendar day, so the 20th before 08-12.
EMPTY: dict[str, Any] = {
    "state": "empty",
    "rule_set_confirmed": True,
    "window_start": "2026-07-23",
    "window_end": "2026-08-12",
    "window_degraded": False,
    "heading": "近期帳冊判定紀錄",
    "notes": [_period("2026-07-23"), w.RECENT_SETTLEMENTS_EMPTY_NOTE, *STANDING],
    "rows": [],
    "undated_note": None,
    "undated_rows": [],
}
#: The exit's two sells are not in it; the buy it left in flight is.
NEXT_DAY: dict[str, Any] = {
    **EMPTY,
    "state": "listed",
    "notes": [_period("2026-07-23"), *STANDING, w.RECENT_SETTLEMENTS_RECORDED_BUY_NOTE],
    "rows": [
        {
            "directive_id": 1,
            "symbol": "2330",
            "batch_no": 1,
            "action": "buy",
            "rule_id": "R1",
            "shares": 666,
            "execution_date": "2026-08-12",
            "status": "executed",
            "open_price": "100.0",
            "settled_on": "2026-08-12",
            "kind": "buy_recorded",
            "text": (
                "2330｜第 1 批｜買進｜R1 排程日進場｜指令股數 666 股｜預定執行日 2026-08-12｜"
                "帳冊判定成交｜判定用的開盤價 100.00｜帳冊判定日期（台北）2026-08-12"
            ),
            "notes": [w.RECENT_SETTLEMENT_KIND_NOTES["buy_recorded"]],
        }
    ],
}
UNCONFIRMED: dict[str, Any] = {
    **EMPTY,
    "rule_set_confirmed": False,
    "window_start": "2026-06-13",
    "window_degraded": True,
    "notes": [
        w.RECENT_SETTLEMENTS_RULES_UNCONFIRMED_NOTE,
        _period("2026-06-13"),
        w.RECENT_SETTLEMENTS_EMPTY_NOTE,
        *STANDING,
    ],
}
BUY_RESULT = (
    "帳冊判定成交｜判定用的開盤價 100.00｜上列股數是指令股數；"
    "不代表券商成交，也不代表帳冊股數一定有變動。"
)
EXIT_RESULT = (
    "全部出清的賣出：帳冊判定成交｜判定用的開盤價 100.00｜上列股數是指令股數；"
    "不代表券商成交，也不代表帳冊股數一定有變動。這項結果可能只短暫出現，"
    "重新整理或切回頁面後不再顯示，請以券商紀錄為準。帳冊可能已依這筆減少股數；"
    "如果沒有賣掉，請告訴我們。"
)


@pytest.fixture
def bodies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, dict[str, Any]]:
    freeze_clock(monkeypatch, NOW)
    return {name: run(tmp_path / f"{name}.db") for name, run in SCENARIOS.items()}


def _paths(value: Any, key: str, at: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    if isinstance(value, dict):
        for name, item in value.items():
            if name == key:
                yield (*at, name)
            yield from _paths(item, key, (*at, name))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _paths(item, key, (*at, index))


def test_the_block_on_every_golden_response(bodies: dict[str, dict[str, Any]]) -> None:
    found = {
        (scenario, name): body["recent_settlements"]
        for scenario, responses in bodies.items()
        for name, body in responses.items()
        if "recent_settlements" in body
    }
    assert found == {
        ("authored", "today"): EMPTY,
        ("authored", "today_again"): EMPTY,
        ("after_exit", "today"): EMPTY,
        ("after_exit", "today_next_day"): NEXT_DAY,
        ("unauthored", "today"): UNCONFIRMED,
        ("unauthored", "today_after_exit"): UNCONFIRMED,
    }


def test_the_result_text_of_every_settled_line_and_nowhere_else(
    bodies: dict[str, dict[str, Any]],
) -> None:
    settled = bodies["after_exit"]["today_next_day"]["settlement"]["settled"]
    assert [(line["directive"]["rule_id"], line["result_text"]) for line in settled] == [
        ("R1", BUY_RESULT),
        ("EMERGENCY", EXIT_RESULT),
        ("EMERGENCY", EXIT_RESULT),
    ]
    assert forbidden_in(line["result_text"] for line in settled) == []
    assert list(_paths(bodies, "result_text")) == [
        ("after_exit", "today_next_day", "settlement", "settled", index, "result_text")
        for index in range(3)
    ]


def test_the_registrations_are_appended_last() -> None:
    def ids(name: str) -> list[str]:
        raw = json.loads((APPROVED / name).read_text(encoding="utf-8"))
        return [delta["id"] for delta in raw["deltas"]]

    assert ids("n168.json")[-1] == "ADR51-D1"
    assert ids("n171a.json")[-3:] == ["ADR51-D2", "ADR51-D3", "ADR51-D4"]
