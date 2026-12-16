"""T9: ``summary.md`` wording, on every branch the template can render.

Final text 2 (B) of the spec's revision 2 requires the banned-wording check on
every rendered branch: category x undetermined reasons x provisional/formal x
single/multi symbol x gate failure x the reversed-direction sentence. The
must-say markers come from revision 1 R1-4 item 7.

The template file is pinned by sha256 (R4 / RC-2059): changing any character
of the risk-approved text fails this suite until risk-compliance re-reviews it
and the pin is updated together with that review.
"""

from __future__ import annotations

import itertools
from dataclasses import replace

import pytest

from scripts.replay_eval import report
from scripts.replay_eval.report import SummaryInputs, render_summary

#: sha256 of templates/dividend_trial_summary.txt as approved (RC-2050..2060 final text 3).
TEMPLATE_SHA256 = "d37195c464b701a854a1003f411d393bcbf1399bd7c88cc1023765bc718217f3"
MUST_SAY = (
    "不代表未來",
    "不構成買賣建議",
    "含息",
    "不含息",
    "訊號日收盤成交",
    "次一交易日收盤成交",
    "手續費率",
    "審查",
    "量測本身不會提高準確度",
    # revision 2 additions (must-say 9-12)
    "除息因子用的是",
    "一直抱著只是對照基準，不是建議",
    "不論結果是哪一類，都不等於可以改產品；要改產品，另外走審查和風控。",
)
PENDING = "此分支的摘要句型尚待風控核定，暫不提供摘要。\n"


def _inputs(**kw: object) -> SummaryInputs:
    base = SummaryInputs(
        provisional=True,
        phase=0,
        failed_gates=[],
        category="equivalent",
        symbols=[("0050", "2022-12-23", "2026-12-15")],
        pooled_n=1,
        unrestorable=1,
        p1={"lag1": (0.31, -0.42, 0.95), "lag2": (-0.12, -0.83, 0.61)},
        comparison={
            "A": {"lag1": (0.237, -0.276), "lag2": (0.248, -0.264)},
            "B": {"lag1": (0.293, -0.235), "lag2": (0.265, -0.292)},
            "bh": {"tr": (0.381, -0.275), "price": (0.345, -0.285)},
        },
        slip10={"A": {"lag1": 0.217, "lag2": 0.228}, "B": {"lag1": 0.275, "lag2": 0.248}},
        bh_uncertain=False,
        days_differ=103,
        nonoverlap_n=14,
        end="2026-12-15",
        endpoints=[("0050", "sharp_drop", -0.2, -0.27)],
        post_freeze_days=49,
        years=4.0,
    )
    return replace(base, **kw)  # type: ignore[arg-type]


INTERVALS = {
    "equivalent": {"lag1": (0.31, -0.42, 0.95), "lag2": (-0.12, -0.83, 0.61)},
    "undetermined": {"lag1": (4.48, 0.04, 9.81), "lag2": (1.48, -2.33, 5.71)},
    "improve": {"lag1": (2.0, 0.5, 3.5), "lag2": (1.5, 0.2, 2.9)},
    "improve_small": {"lag1": (0.5, 0.1, 0.9), "lag2": (0.4, 0.05, 0.8)},
    "worse": {"lag1": (-2.0, -3.5, -0.5), "lag2": (-1.5, -2.9, -0.2)},
    "identical_cards": {"lag1": (0.0, 0.0, 0.0), "lag2": (0.0, 0.0, 0.0)},
}
REASON_SETS = [
    ["reason1_interval_spans_0_and_beyond_delta"],
    ["reason1_interval_spans_0_and_beyond_delta", "reason2_lags_disagree"],
    ["reason2_lags_disagree"],
    ["reason3_symbol_guard_improve"],
    ["reason1_interval_spans_0_and_beyond_delta", "reason3_symbol_guard_improve"],
]
MULTI = [
    ("0050", "2018-12-20", "2026-12-15"),
    ("2330", "2018-12-20", "2026-12-15"),
    ("2882", "2018-12-20", "2026-12-15"),
]
MULTI_END = [
    ("0050", "sharp_drop", -0.2, -0.27),
    ("2330", None, 0.01, -0.05),
    ("2882", None, 0.0, 0.0),
]


def _branches() -> list[tuple[str, SummaryInputs]]:
    out: list[tuple[str, SummaryInputs]] = []
    cats = ["identical_cards", "equivalent", "improve", "improve_small", "worse"]
    for cat, prov, multi, rev, s1, unc, endp in itertools.product(
        cats,
        (True, False),
        (False, True),
        (False, True),
        (False, True),
        (False, True),
        ("sharp_drop", "sharp_rise", None),
    ):
        if s1 and cat not in ("improve", "improve_small"):
            continue
        kw: dict[str, object] = {
            "category": cat,
            "provisional": prov,
            "phase": 0 if prov else 1,
            "p1": INTERVALS[cat],
            "direction_reversed_checked": rev,
            "s1_negative": s1,
            "bh_uncertain": unc,
            "endpoints": [("0050", endp, -0.2 if endp == "sharp_drop" else 0.12, -0.27)],
            "post_freeze_days": 49 if prov else 300,
            "reviewed": not prov,
            "rerun": not prov,
            "reviewers": 0 if prov else 2,
            "fee_verified": not prov,
            "factor_official": not prov,
            "unrestorable": 1 if prov else 0,
        }
        if multi:
            kw.update(symbols=MULTI, pooled_n=3, endpoints=MULTI_END)
        out.append((f"{cat}-{prov}-{multi}-{rev}-{s1}-{unc}-{endp}", _inputs(**kw)))
    for reasons, prov, multi in itertools.product(REASON_SETS, (True, False), (False, True)):
        kw = {
            "category": "undetermined",
            "reasons": reasons,
            "guard_symbols": ["2330"],
            "provisional": prov,
            "p1": INTERVALS["undetermined"],
        }
        if multi:
            kw.update(symbols=MULTI, pooled_n=3, endpoints=MULTI_END)
        out.append((f"undetermined-{reasons}-{prov}-{multi}", _inputs(**kw)))
    return out


BRANCHES = _branches()


def test_template_is_the_approved_text() -> None:
    assert report.template_sha256() == TEMPLATE_SHA256


@pytest.mark.parametrize(("name", "si"), BRANCHES, ids=[b[0] for b in BRANCHES])
def test_t9_every_branch_is_clean_and_says_what_it_must(name: str, si: SummaryInputs) -> None:
    text = render_summary(si)
    assert report.banned_hits(text) == []
    for marker in MUST_SAY:
        assert marker in text, (name, marker)
    assert text.startswith("【暫定結果】") is si.provisional
    assert ("這是用近似除息因子" in text) is (si.phase == 0)
    assert ("另外，改變的方向與設計時的預期相反" in text) is si.direction_reversed_checked
    assert "{" not in text and "}" not in text


def test_t9_numbers_follow_final_text_c() -> None:
    text = render_summary(
        _inputs(category="undetermined", reasons=REASON_SETS[1], p1=INTERVALS["undetermined"])
    )
    assert "訊號日收盤成交 +4.48 個百分點（95% 區間 +0.04～+9.81）" in text
    assert "次一交易日收盤成交 +1.48 個百分點（-2.33～+5.71）" in text
    assert (
        "至少一種成交時點假設下，區間同時包含 0 和超出正負 1 個百分點的值；"
        "兩種成交時點假設得出的結論不一致。" in text
    )
    worse = render_summary(_inputs(category="worse", p1=INTERVALS["worse"]))
    assert "訊號日收盤成交低 2.00 個百分點" in worse  # absolute value, direction from the category
    assert "最後 60 個交易日含息漲跌 -20.0%，距最後 120 個交易日內最高點 -27.0%" in worse


def test_fmt_interval_rounds_outwards_and_keeps_the_reading() -> None:
    assert report.fmt_interval(0.4449, 9.5941) == ("+0.44", "+9.60")
    assert report.fmt_interval(0.004, 2.0) == ("+0.004", "+2.000")  # 0.00 would contain 0
    assert report.fmt_interval(0.2, 0.996) == ("+0.200", "+0.996")  # 1.00 would leave the band
    assert report.fmt_interval(-1.004, 0.5) == ("-1.01", "+0.50")


def test_t9_gate_failure_wording() -> None:
    text = render_summary(_inputs(failed_gates=["V2", "V3", "Q1"]))
    assert text == (
        "【暫定結果】這次量測沒有通過事先設定的防止偷看未來資料、資料品質檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )
    formal = render_summary(_inputs(failed_gates=["V5", "V6", "Q2"], provisional=False))
    assert formal.startswith(
        "這次量測沒有通過事先設定的與先前結果的一致性、還原計算與產品的一致性、除權息與分割資料檢查"
    )
    assert report.banned_hits(formal) == []


@pytest.mark.parametrize("gate", ["V4", "V7", "V8"])
def test_t9_unnamed_gates_render_pending(gate: str) -> None:
    assert render_summary(_inputs(failed_gates=["Q1", gate])) == PENDING


def test_t9_reversed_direction_while_checking() -> None:
    si = _inputs(category=None, withheld="direction_reversed: check code before any category")
    assert (
        render_summary(si)
        == "結果出現與設計預期相反的情形，研究部門正在檢查程式，暫不提供類別與數字。\n"
    )


@pytest.mark.parametrize(
    "si",
    [
        _inputs(category="identical_positions"),
        _inputs(
            category="undetermined",
            reasons=[
                "reason1_interval_spans_0_and_beyond_delta",
                "sparse_divergence_episodes_lt_10",
            ],
        ),
        _inputs(category="undetermined", reasons=["guard_worse_symmetric"]),
        _inputs(category=None, withheld="no symbol meets the pre-registered card-span minimum"),
    ],
    ids=["identical_positions", "sparse_episodes", "worse_guard", "no_eligible_symbol"],
)
def test_t9_unapproved_branches_render_only_the_pending_sentence(si: SummaryInputs) -> None:
    assert render_summary(si) == PENDING


def test_banned_wording_is_refused() -> None:
    bad = dict(report.load_template())
    bad["category_identical_cards"] = "改後比較準。"
    with pytest.raises(report.BannedWording):
        render_summary(_inputs(category="identical_cards"), bad)


def test_template_sections_are_single_lines(tmp_path: object) -> None:
    sections = report.load_template()
    assert {"head", "tail", "pending", "gate_failed"} <= set(sections)
    assert all("\n" not in v and v for v in sections.values())


# --------------------------------------------------------------------------- TODO (R2-4)
# Risk-compliance is still writing the wording for these branches (spec revision 2
# R2-4). The tool renders the pending sentence until then. When the approved text
# arrives, add it to the template, update TEMPLATE_SHA256 with that review, and
# drop the xfail markers (strict: an accidental early pass fails the suite).


@pytest.mark.xfail(
    strict=True, reason="TODO(risk R2-4 item 1): identical-positions wording pending"
)
def test_todo_identical_positions_sentence() -> None:
    assert render_summary(_inputs(category="identical_positions")) != PENDING


@pytest.mark.xfail(strict=True, reason="TODO(risk R2-4 item 2): sparse-episodes reason pending")
def test_todo_sparse_episodes_sentence_and_marker() -> None:
    text = render_summary(
        _inputs(category="undetermined", reasons=["sparse_divergence_episodes_lt_10"])
    )
    assert "分歧區段" in text  # R1-4 item 7 must-say marker, needs the approved sentence


@pytest.mark.xfail(strict=True, reason="TODO(risk R2-4 item 3): V4/V7/V8 failure names pending")
def test_todo_v4_v7_v8_gate_names() -> None:
    assert render_summary(_inputs(failed_gates=["V7"])) != PENDING


@pytest.mark.xfail(
    strict=True, reason="TODO(risk R1-4 item 7): '分歧區段' must-say has no approved slot"
)
def test_todo_divergence_marker_in_every_summary() -> None:
    assert "分歧區段" in render_summary(_inputs())
