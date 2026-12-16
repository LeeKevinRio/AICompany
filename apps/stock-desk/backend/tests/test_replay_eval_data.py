"""Replay tool data layer: TWSE parsing (T6), approximate factors (T7), Q1/Q2.

T6 uses trimmed *real* 0050 month files (``tests/fixtures/replay_eval``):
the 2021-07-21 ex-dividend day printed as ``X0.00``, the 2025-06-18 split day
(note ``**``), and the first day of a span that follows a five-year gap.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from scripts.replay_eval import checks, factors, twse_raw
from tests import replay_eval_helpers as h

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "replay_eval"
TODAY = pd.Timestamp("2026-12-16")


def _span(raw: Path) -> tuple[pd.DataFrame, pd.Series]:
    st_raw, _ = twse_raw.load_stock(raw, "0050")
    tx, _ = twse_raw.load_taiex(raw)
    st = twse_raw.longest_contiguous(st_raw)
    return st, tx.set_index("date")["close"]


def test_t6_x_day_flag_kept_and_never_a_factor_above_one() -> None:
    st, txc = _span(FIXTURES / "raw_xday")
    row = st[st["date"] == pd.Timestamp("2021-07-21")].iloc[0]
    assert bool(row["x_flag"]) and row["change_s"] == "0.00"
    events = factors.compute_factors(st, txc)
    (ev,) = [e for e in events if e.kind == "div"]
    # close / prev_close would be 0.9964 (the research loader's wrong factor);
    # the market model gives 1.00035 > 1, which must be refused, not applied.
    assert ev.f == pytest.approx(1.00035, abs=5e-6)
    assert not ev.usable and ev.reason == "f_gt_1"
    assert all(not (e.usable and e.f is not None and e.f > 1) for e in events)


def test_t6_first_day_of_span_has_no_cross_gap_factor() -> None:
    st_raw, _ = twse_raw.load_stock(FIXTURES / "raw_xday", "0050")
    assert str(st_raw["date"].iloc[0].date()) == "2016-05-27"  # the old range is there
    st, txc = _span(FIXTURES / "raw_xday")
    assert str(st["date"].iloc[0].date()) == "2021-07-01"  # span chosen before factors
    events = factors.compute_factors(st, txc)
    assert pd.Timestamp("2021-07-01") not in {e.date for e in events}


def test_t6_split_factor_from_stock_day() -> None:
    st, txc = _span(FIXTURES / "raw_split")
    events = factors.compute_factors(st, txc)
    (ev,) = events
    assert ev.kind == "split" and ev.usable
    assert ev.f == pytest.approx(0.249987, abs=5e-7)
    assert ev.f_dec == (Decimal("47.57") - Decimal("0.41")) / Decimal("188.65")
    assert ev.prev_date == pd.Timestamp("2025-06-10")  # trading was suspended in between


def test_t6_quality_reports_ohlc_and_large_moves() -> None:
    st, _ = _span(FIXTURES / "raw_split")
    q = twse_raw.quality(st, ("open", "high", "low", "close"), 0, TODAY)
    assert q["duplicates"] == 0 and q["future_dates"] == 0 and q["nonpositive_or_nan"] == 0
    assert q["ohlc_inconsistent"] == []
    assert [d for d, _ in q["abs_daily_logret_gt_10pct"]] == ["2025-06-18"]  # the split


def test_quality_flags_inconsistent_bar_and_future_date() -> None:
    st, _ = _span(FIXTURES / "raw_split")
    bad: Any = st.copy()
    bad.loc[1, "high"] = bad.loc[1, "close"] - 1.0
    q = twse_raw.quality(bad, ("open", "high", "low", "close"), 2, pd.Timestamp("2025-06-12"))
    assert q["ohlc_inconsistent"] == [str(bad.loc[1, "date"].date())]
    assert q["future_dates"] > 0
    gate = checks.gate_q1(q, q)
    assert not gate["passed"]


def _synthetic_span() -> tuple[pd.DataFrame, pd.DataFrame]:
    s = h.make_synthetic(n=200, x_days=(120,))
    st = pd.DataFrame(
        {
            "date": s.dates,
            "close": s.close,
            "close_s": [f"{c:.2f}" for c in s.close],
            "change_s": ["0.00"] * len(s.dates),
            "x_flag": [i == 120 for i in range(len(s.dates))],
            "split_flag": False,
        }
    )
    tx = pd.DataFrame({"date": s.dates, "close": s.taiex})
    return st, tx


def test_t7_approximate_factor_is_point_in_time() -> None:
    st, tx = _synthetic_span()
    base = factors.compute_factors(st, tx.set_index("date")["close"])
    (ev,) = base
    assert ev.input_dates == [st["date"].iloc[119], st["date"].iloc[120]]
    st2, tx2 = st.copy(), tx.copy()
    st2.loc[121:, "close"] = st2.loc[121:, "close"] * 3.0
    st2.loc[121:, "close_s"] = st2.loc[121:, "close"].map(lambda x: f"{x:.2f}")
    st2.loc[125, "x_flag"] = True
    tx2.loc[121:, "close"] = tx2.loc[121:, "close"] * 0.2
    moved = factors.compute_factors(st2, tx2.set_index("date")["close"])
    assert moved[0].f == ev.f and moved[0].f_dec == ev.f_dec and moved[0].usable == ev.usable


def test_t7_factor_above_one_or_too_small_is_unusable() -> None:
    st, tx = _synthetic_span()
    up: Any = st.copy()
    up.loc[120, "close"] = up.loc[119, "close"] * 1.05  # X day up 5% with a flat market
    up.loc[120, "close_s"] = f"{up.loc[120, 'close']:.2f}"
    flat = tx.copy()
    flat.loc[120, "close"] = flat.loc[119, "close"]
    (ev,) = factors.compute_factors(up, flat.set_index("date")["close"])
    assert ev.f is not None and ev.f > 1 and not ev.usable and ev.reason == "f_gt_1"
    down: Any = st.copy()
    down.loc[120, "close"] = down.loc[119, "close"] * 0.4
    down.loc[120, "close_s"] = f"{down.loc[120, 'close']:.2f}"
    (ev2,) = factors.compute_factors(down, flat.set_index("date")["close"])
    assert not ev2.usable and ev2.reason == "f_le_0.5"


def test_leaky_factor_reads_the_next_day() -> None:
    st, tx = _synthetic_span()
    (ev,) = factors.compute_factors(st, tx.set_index("date")["close"], leaky_next_day=True)
    assert ev.input_dates[-1] == st["date"].iloc[121]
    last = st[st["date"] <= st["date"].iloc[120]]
    (cut,) = factors.compute_factors(last, tx.set_index("date")["close"], leaky_next_day=True)
    assert cut.reason == "no_next_day" and not cut.usable


def test_official_factors_and_verification(tmp_path: Path) -> None:
    st, tx = _synthetic_span()
    x = st["date"].iloc[120]
    prev = st["close_s"].iloc[119]
    ref = f"{float(prev) * 0.97:.2f}"
    csv = tmp_path / "official.csv"
    csv.write_text(
        f"symbol,ex_date,previous_close,reference_price\n0050,{x.date()},{prev},{ref}\n",
        encoding="utf-8",
    )
    official = factors.load_official_events(csv)
    events = factors.compute_factors(
        st, tx.set_index("date")["close"], source="official", official=official, symbol="0050"
    )
    (ev,) = events
    assert ev.usable and ev.source == factors.OFFICIAL_SOURCE
    assert ev.f == pytest.approx(float(ref) / float(prev))
    ok = factors.verify_official(st, events, official, "0050")
    assert ok["usable"] is True
    wrong = [factors.OfficialEvent("0050", x, "1.00", ref)]
    bad = factors.verify_official(st, events, wrong, "0050")
    assert bad["previous_close_mismatches"] and bad["usable"] is False
    missing = factors.compute_factors(
        st, tx.set_index("date")["close"], source="official", official=[]
    )
    assert missing[0].reason == "no_official_event"
    assert factors.verify_official(st, missing, [], "0050")["x_days_without_official_event"]


def test_q2_pinned_table_and_split_rules(tmp_path: Path) -> None:
    st, txc = _span(FIXTURES / "raw_split")
    events = factors.compute_factors(st, txc)
    pin = tmp_path / "pin.csv"
    pin.write_text("date,kind,factor,usable\n2025-06-18,split,0.249987,true\n", encoding="utf-8")
    gate = checks.gate_q2(events, st, factors.load_pinned(pin))
    assert gate["passed"] and gate["split_days"] == 1 and gate["pinned_table_mismatches"] == []
    pin.write_text(
        "date,kind,factor,usable\n2025-06-18,split,0.3,true\n2025-01-17,div,0.98,true\n",
        encoding="utf-8",
    )
    gate = checks.gate_q2(events, st, factors.load_pinned(pin))
    assert not gate["passed"] and len(gate["pinned_table_mismatches"]) == 2


def test_restrict_and_taiex_as_stock() -> None:
    tx, _ = twse_raw.load_taiex(FIXTURES / "raw_split")
    cut = twse_raw.restrict(tx, pd.Timestamp("2025-06-12"), pd.Timestamp("2025-06-19"))
    assert cut["date"].min() >= pd.Timestamp("2025-06-12")
    st = twse_raw.taiex_as_stock(cut)
    assert (st["volume"] == 0).all() and not st["x_flag"].any()


def test_missing_cache_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        twse_raw.load_stock(tmp_path, "0050")
    with pytest.raises(ValueError):
        twse_raw.load_taiex(tmp_path)


def _copy_fixture(tmp_path: Path, cell: str) -> Path:
    """The real 2021-07 fixture with the 2021-07-21 change cell replaced by ``cell``."""
    root = tmp_path / "raw"
    for rel in ("stock/0050/202107.json", "taiex/taiex/202107.json"):
        src = FIXTURES / "raw_xday" / rel
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        doc = json.loads(src.read_text(encoding="utf-8"))
        if rel.startswith("stock"):
            for row in doc["data"]:
                if row[0] == "110/07/21":
                    row[7] = cell
        dst.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return root


def test_m4_unparsed_change_with_x_keeps_the_flag(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path, "X")
    st, _ = twse_raw.load_stock(root, "0050")
    row = st[st["date"] == pd.Timestamp("2021-07-21")].iloc[0]
    assert bool(row["x_flag"]) and pd.isna(row["change_s"])


@pytest.mark.parametrize("cell", ["abc", "--", "+-1"])
def test_m4_unparsed_change_without_x_stops(tmp_path: Path, cell: str) -> None:
    root = _copy_fixture(tmp_path, cell)
    with pytest.raises(ValueError, match="unrecognised change column"):
        twse_raw.load_stock(root, "0050")


def test_m4_empty_change_is_not_an_event(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path, "")
    st, _ = twse_raw.load_stock(root, "0050")
    assert not st["x_flag"].any()


def test_m5_non_ok_pages_are_listed(tmp_path: Path) -> None:
    root = _copy_fixture(tmp_path, "X0.00")
    bad = root / "stock" / "0050" / "202108.json"
    bad.write_text(json.dumps({"stat": "很抱歉，沒有符合條件的資料!"}), encoding="utf-8")
    (root / "taiex" / "taiex" / "202108.json").write_text(
        json.dumps({"stat": "OK", "data": []}), encoding="utf-8"
    )
    st, _ = twse_raw.load_stock(root, "0050")
    assert st["date"].max() < pd.Timestamp("2021-08-01")
    assert twse_raw.skipped_pages(root, ["0050"]) == [
        ["stock/0050/202108.json", "很抱歉，沒有符合條件的資料!"]
    ]
    assert twse_raw.skipped_pages(FIXTURES / "raw_xday", ["0050"]) == []


def test_l2_ties_pick_the_earliest_span() -> None:
    dates = list(pd.bdate_range("2024-01-01", periods=3)) + list(
        pd.bdate_range("2024-06-03", periods=3)
    )
    df = pd.DataFrame({"date": dates, "close": range(6)})
    kept = twse_raw.longest_contiguous(df)
    assert kept["date"].iloc[0] == pd.Timestamp("2024-01-01") and len(kept) == 3
