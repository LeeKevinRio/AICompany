"""T9: ``summary.md`` wording, on every branch the template can render.

Final text 2 (B) of the spec's revision 2 requires the banned-wording check on
every rendered branch: category x undetermined reasons x provisional/formal x
single/multi symbol x gate failure x the reversed-direction sentence. The
must-say markers come from revision 1 R1-4 item 7, with "分歧區段" checked only
for the categories RC-2086 applies it to.

Only *consistent* inputs are rendered: RC-2081 makes the renderer refuse
contradictory ones, and those combinations are tested as "must stop" instead.

The template file is pinned by sha256 (R4 / RC-2059): changing any character
of the risk-approved text fails this suite until risk-compliance re-reviews it
and the pin is updated together with that review.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import replace
from typing import Any

import pytest

from scripts.replay_eval import report
from scripts.replay_eval.report import (
    SummaryInconsistent,
    SummaryInputs,
    SymbolFigures,
    render_summary,
)

#: sha256 of templates/dividend_trial_summary.txt as approved
#: (final text 3, RC-2070..2072, RC-2082..2088, RC-2106/2110, RC-2120..2123, RC-2140/2153,
#: RC-2201 gate name for RC2128).
TEMPLATE_SHA256 = "6d28485facd2084429565418ed25e6a7d9bad4dd03d66c72b69dad403ecc9865"
MINUS = "−"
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
SPARSE = "sparse_divergence_episodes_lt_10"
R1 = "reason1_interval_spans_0_and_beyond_delta"
R2 = "reason2_lags_disagree"
R3 = "reason3_symbol_guard_improve"
R5 = "guard_worse_symmetric"

_A = {"lag1": (0.237, -0.276), "lag2": (0.248, -0.264)}
_B = {"lag1": (0.293, -0.235), "lag2": (0.265, -0.292)}
_BH = {"tr": (0.381, -0.275), "price": (0.345, -0.285)}
_SLIP_A = {"lag1": 0.217, "lag2": 0.228}
_SLIP_B = {"lag1": 0.275, "lag2": 0.248}


def fig(
    symbol: str = "0050",
    first: str | None = "2022-12-23",
    last: str | None = "2026-12-15",
    *,
    same: bool = False,
    endpoint: tuple[str | None, float, float] = ("sharp_drop", -0.2, -0.27),
    days_differ: int = 103,
    uncertain: bool = False,
    post_freeze: int = 49,
) -> SymbolFigures:
    """One symbol's figures; ``same`` makes A and B identical (the two identical categories)."""
    a = dict(_A)
    if uncertain:  # lag 1 above Buy & Hold, lag 2 below: direction differs
        a = {"lag1": (0.40, -0.25), "lag2": (0.30, -0.26)}
    b = dict(a) if same else dict(_B)
    return SymbolFigures(
        symbol=symbol,
        first=first,
        last=last,
        comparison={"A": a, "B": b, "bh": dict(_BH)},
        slip10={"A": dict(_SLIP_A), "B": dict(_SLIP_A) if same else dict(_SLIP_B)},
        days_differ=days_differ,
        nonoverlap_n=min(14, days_differ),  # RC-2111: never above days_differ
        end="2026-12-15",
        endpoint=endpoint,
        post_freeze_days=post_freeze,
    )


MULTI_PERIOD = ("2018-12-20", "2026-12-15")


def multi(
    *, same: bool = False, endpoints: str = "mixed", uncertain: str = "", days: int = 40
) -> list[SymbolFigures]:
    ends: dict[str, tuple[str | None, float, float]] = {
        "0050": ("sharp_drop", -0.2, -0.27),
        "2330": ("sharp_rise", 0.12, -0.03),
        "2882": (None, 0.01, -0.05),
    }
    if endpoints == "none":
        ends = {k: (None, 0.01, -0.05) for k in ends}
    return [
        fig(
            s,
            *MULTI_PERIOD,
            same=same,
            endpoint=ends[s],
            days_differ=0 if same and days == 0 else days,
            uncertain=s in uncertain,
            post_freeze=300,
        )
        for s in ("0050", "2330", "2882")
    ]


INTERVALS: dict[str, dict[str, tuple[float, float, float]]] = {
    "equivalent": {"lag1": (0.31, -0.42, 0.95), "lag2": (-0.12, -0.83, 0.61)},
    "undetermined": {"lag1": (4.48, 0.04, 9.81), "lag2": (1.48, -2.33, 5.71)},
    "improve": {"lag1": (2.0, 0.5, 3.5), "lag2": (1.5, 0.2, 2.9)},
    "improve_small": {"lag1": (0.5, 0.1, 0.9), "lag2": (0.4, 0.05, 0.8)},
    "worse": {"lag1": (-2.0, -3.5, -0.5), "lag2": (-1.5, -2.9, -0.2)},
    "identical_cards": {"lag1": (0.0, 0.0, 0.0), "lag2": (0.0, 0.0, 0.0)},
    "identical_positions": {"lag1": (0.0, 0.0, 0.0), "lag2": (0.0, 0.0, 0.0)},
}


def _inputs(**kw: Any) -> SummaryInputs:
    cat = kw.get("category", "equivalent")
    identical = cat in ("identical_cards", "identical_positions")
    base = SummaryInputs(
        provisional=True,
        phase=0,
        failed_gates=[],
        category="equivalent",
        symbols=[fig(same=identical, days_differ=0 if cat == "identical_cards" else 103)],
        unrestorable=1,
        p1=INTERVALS.get(cat, INTERVALS["equivalent"]),
        episodes={"lag1": 0, "lag2": 0} if identical else {"lag1": 12, "lag2": 11},
        divergent_days={"lag1": 0, "lag2": 0} if identical else {"lag1": 70, "lag2": 72},
        years=4.0,
    )
    return replace(base, **kw)


def _formal(**kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "provisional": False,
        "phase": 1,
        "reviewed": True,
        "rerun": True,
        "reviewers": 2,
        "fee_verified": True,
        "factor_official": True,
        "unrestorable": 0,
    }
    out.update(kw)
    return out


REASON_SETS_SINGLE = [[R1], [R1, R2], [R2], [SPARSE], [R1, R2, SPARSE]]
#: RC-2102: reasons three / five only after "improve" / "worse", never with one or two.
REASON_SETS_MULTI = [*REASON_SETS_SINGLE, [R3], [R3, SPARSE], [R5], [R5, SPARSE]]
#: Intervals that actually produce each reason set (compare.decide).
REASON_INTERVALS: dict[str, dict[str, tuple[float, float, float]]] = {
    "R1": {"lag1": (1.0, -0.5, 2.5), "lag2": (1.2, -0.4, 2.8)},  # both undetermined
    "R1+R2": INTERVALS["undetermined"],  # improve + undetermined
    "R2": {"lag1": (2.0, 0.5, 3.5), "lag2": (0.31, -0.42, 0.95)},  # improve + equivalent
    "SPARSE": INTERVALS["improve"],
    "R1+R2+SPARSE": INTERVALS["undetermined"],
    "R3": INTERVALS["improve"],
    "R3+SPARSE": INTERVALS["improve"],
    "R5": INTERVALS["worse"],
    "R5+SPARSE": INTERVALS["worse"],
}
_KEY = {R1: "R1", R2: "R2", R3: "R3", R5: "R5", SPARSE: "SPARSE"}


def reason_intervals(reasons: list[str]) -> dict[str, tuple[float, float, float]]:
    return REASON_INTERVALS["+".join(_KEY[r] for r in reasons)]


def _branches() -> list[tuple[str, SummaryInputs]]:
    out: list[tuple[str, SummaryInputs]] = []
    cats = [
        "identical_cards",
        "identical_positions",
        "equivalent",
        "improve",
        "improve_small",
        "worse",
    ]
    scopes = ["single-phase0", "single-formal", "multi-provisional", "multi-formal"]
    for cat, scope, rev, s1, unc, endp in itertools.product(
        cats, scopes, (False, True), (False, True), (False, True), ("a", "b", "c")
    ):
        if s1 and cat not in ("improve", "improve_small"):
            continue
        if rev and cat == "identical_cards":
            continue  # RC-2081: cannot happen
        identical = cat in ("identical_cards", "identical_positions")
        days = 0 if cat == "identical_cards" else 103
        kw: dict[str, Any] = {
            "category": cat,
            "p1": INTERVALS[cat],
            "direction_reversed_checked": rev,
            "s1_negative": s1,
        }
        if scope.startswith("single"):
            ep = {"a": ("sharp_drop", -0.2, -0.27), "b": ("sharp_rise", 0.12, -0.03)}.get(
                endp, (None, 0.01, -0.05)
            )
            kw["symbols"] = [fig(same=identical, endpoint=ep, days_differ=days, uncertain=unc)]
            if scope == "single-formal":
                kw.update(_formal())
                kw["symbols"] = [replace(kw["symbols"][0], post_freeze_days=300)]
        else:
            kw["symbols"] = multi(
                same=identical,
                endpoints="none" if endp == "c" else "mixed",
                uncertain="2330" if unc else "",
                days=0 if cat == "identical_cards" else 40,
            )
            kw.update(_formal() if scope == "multi-formal" else {"phase": None})
            if endp == "b":  # one symbol below the card-span minimum (RC-2085)
                kw["excluded"] = [fig("2882", "2025-03-03", "2026-12-15", post_freeze=300)]
                kw["symbols"] = kw["symbols"][:2]
        out.append((f"{cat}-{scope}-{rev}-{s1}-{unc}-{endp}", _inputs(**kw)))
    for reasons, scope in itertools.product(REASON_SETS_MULTI, scopes):
        is_multi = scope.startswith("multi")
        if not is_multi and reasons not in REASON_SETS_SINGLE:
            continue
        sparse = SPARSE in reasons
        kw = {
            "category": "undetermined",
            "reasons": reasons,
            "guard_symbols": ["2330"] if {R3, R5} & set(reasons) else [],
            "p1": reason_intervals(reasons),
            "episodes": {"lag1": 8, "lag2": 9} if sparse else {"lag1": 12, "lag2": 11},
        }
        if is_multi:
            kw["symbols"] = multi()
            kw.update(_formal() if scope == "multi-formal" else {"phase": None})
        elif scope == "single-formal":
            kw.update(_formal())
        out.append((f"undetermined-{'+'.join(reasons)}-{scope}", _inputs(**kw)))
    return out


BRANCHES = _branches()
DIVERGENCE_CATS = {"equivalent", "undetermined", "improve", "improve_small", "worse"}


def test_template_is_the_approved_text() -> None:
    assert report.template_sha256() == TEMPLATE_SHA256


@pytest.mark.parametrize(("name", "si"), BRANCHES, ids=[b[0] for b in BRANCHES])
def test_t9_every_branch_is_clean_and_says_what_it_must(name: str, si: SummaryInputs) -> None:
    text = render_summary(si)
    assert report.banned_hits(text) == []
    for marker in MUST_SAY:
        assert marker in text, (name, marker)
    assert ("分歧區段" in text) is (si.category in DIVERGENCE_CATS)
    assert text.startswith("【暫定結果】") is (si.provisional or si.phase == 0)
    assert ("這是用近似除息因子" in text) is (si.phase == 0)
    assert ("另外，改變的方向與設計時的預期相反" in text) is si.direction_reversed_checked
    assert "{" not in text and "}" not in text
    if si.pooled_n > 1:
        assert "各標的分列，不是合併後的數字" in text
        assert all(f"{s.symbol} 改前：" in text for s in si.symbols)


# --------------------------------------------------------------------------- numbers
def test_t9_numbers_follow_final_text_c() -> None:
    text = render_summary(
        _inputs(category="undetermined", reasons=[R1, R2], p1=INTERVALS["undetermined"])
    )
    assert "訊號日收盤成交 +4.48 個百分點（95% 區間 +0.04～+9.81）" in text
    assert f"次一交易日收盤成交 +1.48 個百分點（{MINUS}2.33～+5.71）" in text
    assert (
        "至少一種成交時點假設下，區間同時包含 0 和超出正負 1 個百分點的值；"
        "兩種成交時點假設得出的結論不一致。" in text
    )
    worse = render_summary(_inputs(category="worse", p1=INTERVALS["worse"]))
    assert "訊號日收盤成交低 2.00 個百分點" in worse  # absolute value, direction from the category
    assert (
        f"最後 60 個交易日含息漲跌 {MINUS}20.0%，距最後 120 個交易日內最高點 {MINUS}27.0%" in worse
    )
    assert f"改前：訊號日收盤成交 +23.7%／{MINUS}27.6%" in worse
    assert "約 4 年卡片" in worse  # one decimal at most, "4" not "4.0" (RC-2073 text)
    assert "在 0050、2022-12-23～2026-12-15 上，" in worse  # RC-2091: single symbol unchanged


def test_fmt_interval_rounds_outwards_and_keeps_the_reading() -> None:
    assert report.fmt_interval(0.4449, 9.5941) == ("+0.44", "+9.60")
    assert report.fmt_interval(0.004, 2.0) == ("+0.004", "+2.000")  # 0.00 would contain 0
    assert report.fmt_interval(0.2, 0.996) == ("+0.200", "+0.996")  # 1.00 would leave the band
    assert report.fmt_interval(-1.004, 0.5) == (f"{MINUS}1.01", "+0.50")
    assert report.years_text(3.98) == "4" and report.years_text(4.26) == "4.3"


def test_rc2091_rc2107_point_estimate_never_prints_signed_zero() -> None:
    """RC-2091 asked; RC-2107 decided: a point that rounds to zero prints as 0.00."""
    assert report.signed(-0.004) == "0.00"
    assert report.signed(0.004) == "0.00"


# --------------------------------------------------------------------------- RC-2086
def test_rc2086_full_divergence_sentence_single_and_multi() -> None:
    single = render_summary(_inputs())
    full = (  # RC-2110 wording (replaces RC-2086)
        "分歧區段（照卡片進出時兩個版本一個持有、一個空手的期間，相隔不到 20 個交易日的算同一段）"
        "在訊號日收盤成交有 12 段，次一交易日收盤成交有 11 段{multi}；這些區段裡兩個版本實際"
        "一個持有、一個空手的交易日，訊號日收盤成交共 70 個，次一交易日收盤成交共 72 個{multi}；"
        "依事先的規定，少於 10 段時不下結論。"
    )
    assert "約 14 筆。" + full.format(multi="") + "樣本最後一天是" in single
    many = render_summary(_inputs(symbols=multi(), phase=None))
    assert full.format(multi="（3 檔加總）") + "樣本最後一天是" in many


def test_rc2086_short_sentence_when_reason_four_holds() -> None:
    kw: dict[str, Any] = {
        "category": "undetermined",
        "reasons": [SPARSE],
        "episodes": {"lag1": 8, "lag2": 8},
        "p1": INTERVALS["undetermined"],
    }
    short = (  # RC-2110 wording (replaces RC-2086)
        "分歧區段裡兩個版本實際一個持有、一個空手的交易日：訊號日收盤成交共 70 個，"
        "次一交易日收盤成交共 72 個{m}。"
    )
    assert short.format(m="") + "樣本最後一天是" in render_summary(_inputs(**kw))
    many = render_summary(_inputs(**kw, symbols=multi(), phase=None))
    assert short.format(m="（3 檔加總）") in many


# --------------------------------------------------------------------------- RC-2082..2085
def test_rc2082_multi_endpoint_lists_every_symbol() -> None:
    text = render_summary(_inputs(symbols=multi(), phase=None))
    assert (
        "各標的的終點：0050：落在急跌之中（最後 60 個交易日含息漲跌 "
        f"{MINUS}20.0%，距最後 120 個交易日內最高點 {MINUS}27.0%）；"
        "2330：落在急漲之中（最後 60 個交易日含息漲跌 +12.0%，距最後 120 個交易日內最高點 "
        f"{MINUS}3.0%）；2882：未達急跌或急漲的門檻（最後 60 個交易日含息漲跌 +1.0%，"
        f"距最後 120 個交易日內最高點 {MINUS}5.0%）。有標的終點落在急跌或急漲之中" in text
    )
    calm = render_summary(_inputs(symbols=multi(endpoints="none"), phase=None))
    assert "各標的的終點" not in calm
    assert "報酬數字對樣本終點敏感，之後行情不同，數字可能改變。" in calm


def test_rc2083_multi_comparison_per_symbol_and_uncertain_by_symbol() -> None:
    text = render_summary(_inputs(symbols=multi(uncertain="2330"), phase=None))
    assert text.count(" 改前：訊號日收盤成交 ") == 3
    assert (
        "一直抱著只是對照基準，不是建議，而且沒有扣成本。2330 和一直抱著相比，報酬高低不確定。"
        in text
    )
    assert (
        "滑價每次 10 bps 時，換算每年報酬（訊號日收盤成交／次一交易日收盤成交）：0050 改前" in text
    )
    assert "；2330 改前 " in text and "；2882 改前 " in text
    assert (
        "兩個版本有 120 個交易日的卡片不同，以互不重疊的樣本計約 42 筆（都是 3 檔加總）。" in text
    )
    plain = render_summary(_inputs(symbols=multi(), phase=None))
    assert "報酬高低不確定" not in plain


def test_rc2084_multi_category_sentences() -> None:
    text = render_summary(
        _inputs(category="improve", p1=INTERVALS["improve"], symbols=multi(), phase=None)
    )
    assert text.split("\n\n")[1].startswith(
        "在 0050（卡片期間 2018-12-20～2026-12-15）、2330（卡片期間 2018-12-20～2026-12-15）、"
        "2882（卡片期間 2018-12-20～2026-12-15），3 檔等權合併的結果上，改用含息價格之後"
    )
    pos = render_summary(
        _inputs(category="identical_positions", symbols=multi(same=True), phase=None)
    )
    assert "在這段資料上有 120 個交易日（3 檔加總）的卡片不同" in pos


def test_rc2085_excluded_symbols_are_disclosed() -> None:
    syms = multi()[:2]
    excluded = [fig("2882", "2025-03-03", "2026-12-15"), fig("00878", None, None)]
    text = render_summary(_inputs(symbols=syms, excluded=excluded, phase=None))
    assert (
        "，2 檔等權合併判定；2882（卡片期間 2025-03-03～2026-12-15）、00878（沒有卡片）"
        "未達事先規定的卡片期間門檻（至少 2 年的連續卡片），不參與判定；品管" in text
    )


def test_rc2087_reason_five_after_reason_four() -> None:
    text = render_summary(
        _inputs(
            category="undetermined",
            reasons=[R5, SPARSE],
            guard_symbols=["2882"],
            episodes={"lag1": 8, "lag2": 9},
            p1=INTERVALS["worse"],
            symbols=multi(),
            phase=None,
        )
    )
    body = text.split("\n\n")[1]
    four = body.index("分歧區段（")
    five = body.index("合併來看改後較低，但 2882 單獨看，改後每年高超過 1 個百分點")
    assert four < five
    assert "（這是單一標的的點估計，不確定的範圍很寬）。依事先定的規則" in body


# --------------------------------------------------------------------------- RC-2102
@pytest.mark.parametrize(
    ("reasons", "p1", "match"),
    [
        ([R5], INTERVALS["undetermined"], "reason five needs both upper bounds"),
        ([R3], INTERVALS["undetermined"], "reason three needs both lower bounds"),
        ([R3], INTERVALS["worse"], "reason three needs both lower bounds"),
        ([R5], INTERVALS["improve"], "reason five needs both upper bounds"),
        ([R1, R3], INTERVALS["improve"], "cannot appear with reason one or two"),
        ([R2, R3], INTERVALS["improve"], "cannot appear with reason one or two"),
        ([R1, R5], INTERVALS["worse"], "cannot appear with reason one or two"),
        ([R2, R5], INTERVALS["worse"], "cannot appear with reason one or two"),
    ],
)
def test_rc2102_symbol_guards_match_the_pooled_intervals(
    reasons: list[str], p1: dict[str, tuple[float, float, float]], match: str
) -> None:
    _expect_stop(
        _inputs(
            category="undetermined",
            reasons=reasons,
            guard_symbols=["2330"],
            p1=p1,
            symbols=multi(),
            phase=None,
        ),
        match,
    )


def test_rc2102_former_samples_now_stop() -> None:
    """T9 second edition samples 14, 15 and 405-414 (contradictory) must stop."""
    many: dict[str, Any] = {"symbols": multi(), "phase": None, "p1": INTERVALS["undetermined"]}
    for reasons in ([R5, R2, SPARSE, R1], [R3], [R1, R3, SPARSE], [R2, R5], [R5, SPARSE], [R5]):
        sparse = SPARSE in reasons
        si = _inputs(
            category="undetermined",
            reasons=reasons,
            guard_symbols=["2330"],
            episodes={"lag1": 8, "lag2": 9} if sparse else {"lag1": 12, "lag2": 11},
            **many,
        )
        with pytest.raises(SummaryInconsistent):
            render_summary(si)


def test_rc2088_no_eligible_symbol_replaces_everything() -> None:
    si = _inputs(
        category=None,
        withheld="no symbol meets the pre-registered card-span minimum",
        symbols=[],
        excluded=[fig("0050", "2025-03-03", "2026-12-15"), fig("2330", None, None)],
        phase=None,
    )
    assert render_summary(si) == (
        "【暫定結果】這次量測的標的都沒有達到事先規定的卡片期間門檻（至少 2 年的連續卡片）："
        "0050（卡片期間 2025-03-03～2026-12-15）、2330（沒有卡片）。依事先定的規則，不做判定，"
        "不提供類別，也不引用任何報酬數字；這不代表改用含息價格之後有差別或沒有差別。"
        "資料補齊後會照同一套事先規定重跑，紀錄都保留。\n"
    )
    formal = replace(si, provisional=False, phase=1)
    assert render_summary(formal).startswith("這次量測的標的都沒有達到")


# --------------------------------------------------------------------------- RC-2081
def _expect_stop(si: SummaryInputs, match: str) -> None:
    with pytest.raises(SummaryInconsistent, match=match):
        render_summary(si)


def test_rc2081_phase0_is_provisional_and_0050_only() -> None:
    _expect_stop(_inputs(provisional=False), "phase 0 must be provisional")
    _expect_stop(_inputs(symbols=multi()), "phase 0 is 0050 only")
    _expect_stop(_inputs(symbols=[fig("2330")]), "phase 0 is 0050 only")
    _expect_stop(_inputs(excluded=[fig("2330")]), "phase 0 is 0050 only")


def test_rc2081_identical_cards_conditions() -> None:
    ok = _inputs(category="identical_cards")
    assert render_summary(ok).count("沒有任何一張卡片改變") == 1
    _expect_stop(replace(ok, symbols=[fig(same=True, days_differ=3)]), "card days that differ")
    _expect_stop(replace(ok, symbols=[fig(days_differ=0)]), "different A / B")
    _expect_stop(replace(ok, direction_reversed_checked=True), "reversed-direction")


def test_rc2081_identical_positions_conditions() -> None:
    ok = _inputs(category="identical_positions")
    assert "個交易日的卡片不同，但在兩種成交時點假設下" in render_summary(ok)
    _expect_stop(replace(ok, symbols=[fig(same=True, days_differ=0)]), "needs card days")
    _expect_stop(replace(ok, episodes={"lag1": 1, "lag2": 0}), "0 divergence episodes")
    _expect_stop(replace(ok, symbols=[fig()]), "different A / B")


def test_rc2081_symbol_guards_need_a_pool() -> None:
    kw: dict[str, Any] = {"category": "undetermined", "p1": INTERVALS["improve"]}
    _expect_stop(_inputs(**kw, reasons=[R3], guard_symbols=["0050"]), "symbol guard")
    _expect_stop(
        _inputs(
            category="undetermined", p1=INTERVALS["worse"], reasons=[R5], guard_symbols=["0050"]
        ),
        "symbol guard",
    )
    many = {"symbols": multi(), "phase": None}
    _expect_stop(_inputs(**kw, **many, reasons=[R3], guard_symbols=["9999"]), "symbol guard")
    _expect_stop(_inputs(**kw, **many, reasons=[R3], guard_symbols=[]), "symbol guard")
    _expect_stop(
        _inputs(**kw, **many, reasons=[R3, R5], guard_symbols=["2330"]), "mutually exclusive"
    )


def test_rc2081_reason_four_iff_too_few_episodes() -> None:
    kw: dict[str, Any] = {"category": "undetermined", "p1": INTERVALS["undetermined"]}
    _expect_stop(_inputs(**kw, reasons=[R1], episodes={"lag1": 9, "lag2": 12}), "reason four")
    _expect_stop(_inputs(**kw, reasons=[SPARSE], episodes={"lag1": 10, "lag2": 10}), "reason four")
    _expect_stop(_inputs(episodes={"lag1": 3, "lag2": 12}), "reason four")  # equivalent


def test_rc2081_pooled_symbols_end_together() -> None:
    syms = multi()
    syms[1] = replace(syms[1], end="2026-12-14")
    _expect_stop(_inputs(symbols=syms, phase=None), "different days")


def test_rc2081_run_writes_no_summary_on_inconsistency(tmp_path: Any) -> None:
    """The check runs before anything is rendered: no partial text can escape."""
    with pytest.raises(SummaryInconsistent):
        render_summary(_inputs(provisional=False))


# --------------------------------------------------------------------------- gates & others
def test_t9_gate_failure_wording() -> None:
    text = render_summary(_inputs(failed_gates=["V2", "V3", "Q1"]))
    assert text == (
        "【暫定結果】這次量測沒有通過事先設定的資料品質、防止偷看未來資料檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )
    formal = render_summary(_inputs(failed_gates=["V5", "V6", "Q2"], **_formal()))
    assert formal.startswith(
        "這次量測沒有通過事先設定的除權息與分割資料、與先前結果的一致性、還原計算與產品的一致性檢查"
    )
    assert report.banned_hits(formal) == []


@pytest.mark.parametrize(
    ("failed", "names"),
    [
        (["V4"], "成交時點對齊"),
        (["V7"], "風險上限輸入一致性"),
        (["V8"], "防止偷看未來資料"),
        # RC-2072: Q1, Q2, V1-V8 order, a shared name only once, joined by "、"
        (["V8", "V7", "V4", "V2"], "防止偷看未來資料、成交時點對齊、風險上限輸入一致性"),
        (
            ["V7", "Q1", "V8", "V6"],
            "資料品質、還原計算與產品的一致性、風險上限輸入一致性、防止偷看未來資料",
        ),
    ],
)
def test_t9_rc2072_gate_names(failed: list[str], names: str) -> None:
    text = render_summary(_inputs(failed_gates=failed))
    assert text == (
        f"【暫定結果】這次量測沒有通過事先設定的{names}檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )


def test_t9_unknown_gate_code_renders_pending() -> None:
    assert render_summary(_inputs(failed_gates=["Q1", "ZZ9"])) == PENDING


@pytest.mark.parametrize(
    ("failed", "names"),
    [
        (["RC130"], "產品預測程式隔離"),
        (["RC130", "V2"], "防止偷看未來資料、產品預測程式隔離"),  # RC-2106: after V8
    ],
)
def test_rc2106_rc130_gate_name(failed: list[str], names: str) -> None:
    assert render_summary(_inputs(failed_gates=failed)) == (
        f"【暫定結果】這次量測沒有通過事先設定的{names}檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )


@pytest.mark.parametrize(
    ("failed", "names"),
    [
        (["RC2128"], "證交所官方除息資料解析與審查紀錄"),
        (["RC2128", "Q2"], "除權息與分割資料、證交所官方除息資料解析與審查紀錄"),
        (["RC2128", "RC130"], "產品預測程式隔離、證交所官方除息資料解析與審查紀錄"),
    ],
)
def test_rc2201_rc2128_gate_name(failed: list[str], names: str) -> None:
    """RC-2201: the approved name, named after RC130 (end-to-end in the provenance tests)."""
    assert report.load_template()["gate_RC2128"] == "證交所官方除息資料解析與審查紀錄"
    assert render_summary(_inputs(failed_gates=failed)) == (
        f"【暫定結果】這次量測沒有通過事先設定的{names}檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )


def test_t9_rc2070_reason_four_first_single_and_multi() -> None:
    reasons = [R1, R2, SPARSE]
    four = (
        "分歧區段（照卡片進出時兩個版本一個持有、一個空手的期間，相隔不到 20 個交易日的算同一段）"
        "在訊號日收盤成交有 8 段、次一交易日收盤成交有 9 段{multi}，"
        "至少一種假設下少於事先規定的 10 段，"
        "段數這麼少時，算出來的區間本身不可靠；至少一種成交時點假設下"
    )
    kw: dict[str, Any] = {
        "category": "undetermined",
        "reasons": reasons,
        "episodes": {"lag1": 8, "lag2": 9},
        "p1": INTERVALS["undetermined"],
    }
    assert four.format(multi="") in render_summary(_inputs(**kw))
    many = render_summary(_inputs(**kw, symbols=multi(), phase=None))
    assert four.format(multi="（3 檔加總）") in many


def test_t9_rc2071_identical_positions() -> None:
    text = render_summary(
        _inputs(category="identical_positions", symbols=[fig(same=True, days_differ=7)])
    )
    assert (
        "改用含息價格之後，在這段資料上有 7 個交易日的卡片不同，但在兩種成交時點假設下，"
        "照卡片進出的持有與空手時點都沒有改變，所以兩個版本照卡片進出的報酬完全相同。" in text
    )
    assert text.startswith("【暫定結果】這是歷史統計") and "對照數字" in text


def test_t9_reversed_direction_while_checking() -> None:
    si = _inputs(category=None, withheld="direction_reversed: check code before any category")
    assert (
        render_summary(si)
        == "結果出現與設計預期相反的情形，研究部門正在檢查程式，暫不提供類別與數字。\n"
    )


INSUFF = "insufficient_sample: a block length is >= n/2, no interval"
NO_SYMBOL = "no symbol is eligible for the pooled verdict (see pooled.exclusion_reasons)"
INSUFF_TAIL = (
    "。依事先定的規則，不做判定，不提供類別，也不引用任何報酬數字；這不代表改用含息價格之後"
    "有差別或沒有差別。資料補齊後會照同一套事先規定重跑，紀錄都保留。\n"
)
INSUFF_HEAD = "這次量測可用的交易日太少，事先規定的三種區間計算設定中至少一種算不出 95% 區間："


def test_rc2123_insufficient_sample_replaces_everything() -> None:
    single = render_summary(_inputs(category=None, withheld=INSUFF))
    assert single == (
        "【暫定結果】" + INSUFF_HEAD + "0050（卡片期間 2022-12-23～2026-12-15）" + INSUFF_TAIL
    )
    many = render_summary(_inputs(category=None, withheld=INSUFF, symbols=multi(), **_formal()))
    assert many.startswith(INSUFF_HEAD + "0050（卡片期間 2018-12-20～2026-12-15）、2330")
    excl = render_summary(
        _inputs(
            category=None,
            withheld=INSUFF,
            symbols=multi()[:2],
            excluded=[fig("2882", "2025-03-03", "2026-12-15")],
            phase=None,
        )
    )
    assert (
        "2330（卡片期間 2018-12-20～2026-12-15）；2882（卡片期間 2025-03-03～2026-12-15）"
        "未達事先規定的卡片期間門檻（至少 2 年的連續卡片），不參與判定" + INSUFF_TAIL
    ) in excl


# --------------------------------------------------------------------------- RC-2104 / 2107 / 2111
def test_rc2126_item1_excluded_without_a_reason_stops() -> None:
    long_excl = [fig("2882", "2018-12-20", "2026-12-15")]  # long span, official usable
    _expect_stop(
        _inputs(symbols=multi()[:2], excluded=long_excl, phase=None), "no exclusion reason"
    )
    _expect_stop(
        _inputs(
            category=None, withheld=INSUFF, symbols=multi()[:2], excluded=long_excl, phase=None
        ),
        "no exclusion reason",
    )


def test_rc2126_item2_official_groups_need_official_factors() -> None:
    g3 = [replace(fig("2882", *MULTI_PERIOD), official_usable=False)]
    _expect_stop(_inputs(symbols=multi()[:2], excluded=g3, phase=None), "without official factors")


def test_rc2126_item3_no_cards_never_in_g3() -> None:
    no_cards = replace(
        fig("2882", None, None),
        official_usable=False,
        exclusion_reasons=["official_factors_unusable"],
    )
    _expect_stop(
        _inputs(symbols=multi()[:2], excluded=[no_cards], **_formal()),
        "cannot be in G3",
    )
    mismatch = replace(
        fig("2882", "2025-03-03", "2026-12-15"), exclusion_reasons=["official_factors_unusable"]
    )
    _expect_stop(
        _inputs(symbols=multi()[:2], excluded=[mismatch], phase=None), "disagree with the facts"
    )


def test_rc2126_item4_eligible_symbols_need_usable_official_factors() -> None:
    syms = multi()
    syms[0] = replace(syms[0], official_usable=False)
    _expect_stop(_inputs(symbols=syms, **_formal()), "unusable official factors")


def test_rc2126_item5_replacement_sentences_follow_the_groups() -> None:
    excl = [fig("2882", "2025-03-03", "2026-12-15")]
    _expect_stop(
        _inputs(category=None, withheld=NO_SYMBOL, symbols=multi()[:2], excluded=excl, phase=None),
        "with eligible symbols",
    )
    _expect_stop(
        _inputs(category=None, withheld=NO_SYMBOL, symbols=[], excluded=[], phase=None),
        "without any excluded symbol",
    )
    _expect_stop(
        _inputs(category=None, withheld=INSUFF, symbols=[], excluded=excl, phase=None),
        "different withheld reason",
    )
    _expect_stop(_inputs(symbols=[], excluded=excl, phase=None), "category without any eligible")


def test_rc2126_item6_no_eligible_symbol_cannot_carry_the_reversed_flag() -> None:
    _expect_stop(
        _inputs(
            category=None,
            withheld=NO_SYMBOL,
            symbols=[],
            excluded=[fig("2882", "2025-03-03", "2026-12-15")],
            direction_reversed_checked=True,
            phase=None,
        ),
        "reversed-direction flag without any eligible",
    )


def test_rc2107_zero_is_unsigned() -> None:
    assert report.signed(-0.004) == "0.00" and report.signed(0.004) == "0.00"
    assert report.signed(0.0) == "0.00" and report.signed(-0.006) == f"{MINUS}0.01"
    assert report.pct(-0.0004) == "0.0%" and report.pct(0.0004) == "0.0%"
    assert report.pct_number(-0.00049) == "0.0"
    assert report.fmt_interval(-0.004, 0.0) == (f"{MINUS}0.01", "0.00")


def test_rc2107_magnitude_three_decimals_then_stop() -> None:
    assert report.magnitude(-1.234) == "1.23"
    assert report.magnitude(0.004) == "0.004"
    with pytest.raises(report.UnrenderableNumber):
        report.magnitude(0.0004)
    small = {"lag1": (0.004, 0.001, 0.009), "lag2": (0.006, 0.002, 0.009)}
    text = render_summary(_inputs(category="improve_small", p1=small))
    assert (
        "訊號日收盤成交高 0.004 個百分點" in text and "次一交易日收盤成交高 0.01 個百分點" in text
    )
    zero = {"lag1": (0.0004, 0.0001, 0.009), "lag2": (0.006, 0.002, 0.009)}
    _expect_stop(_inputs(category="improve_small", p1=zero), "0.000")


def test_rc2107_interval_that_cannot_keep_its_reading_stops() -> None:
    # hi just below 1: three decimals round it up to 1.000 and the class changes
    with pytest.raises(report.UnrenderableNumber):
        report.fmt_interval(0.2, 0.99995)
    with pytest.raises(report.UnrenderableNumber):
        report.fmt_interval(0.00001, 2.0)


def test_rc2111_nonoverlap_cannot_exceed_differing_days() -> None:
    bad = replace(fig(same=True, days_differ=12), nonoverlap_n=14)
    _expect_stop(_inputs(category="identical_positions", symbols=[bad]), "nonoverlap_n_h20")


def test_banned_wording_is_refused() -> None:
    bad = dict(report.load_template())
    bad["category_identical_cards"] = "改後比較準。"
    with pytest.raises(report.BannedWording):
        render_summary(_inputs(category="identical_cards"), bad)


def test_template_sections_are_single_lines() -> None:
    sections = report.load_template()
    assert {"head", "tail_single_lead", "tail_rest", "pending", "gate_failed"} <= set(sections)
    assert all("\n" not in v and v for v in sections.values())


# --------------------------------------------------------------------------- through decide
# RC-2124 / RC-2129: these branches are produced the way a real run produces
# them -- VerdictInputs -> compare.decide -> a result.json document ->
# report.summary_inputs -> render -- never by building SummaryInputs by hand.


def _entry(f: SymbolFigures, official_usable: bool | None) -> dict[str, Any]:
    """A ``per_symbol`` entry of result.json carrying ``f``'s figures."""

    def fc(v: str) -> dict[str, Any]:
        return {
            lag: {
                "slip0": {
                    "tr": {
                        "cagr": f.comparison[v][lag][0],
                        "max_drawdown": f.comparison[v][lag][1],
                    }
                },
                "slip10": {"tr": {"cagr": f.slip10[v][lag]}},
            }
            for lag in ("lag1", "lag2")
        }

    bh = f.comparison["bh"]
    entry: dict[str, Any] = {
        "A": {"first_card": f.first, "last_card": f.last, "follow_card": fc("A")},
        "B": {"first_card": f.first, "last_card": f.last, "follow_card": fc("B")},
        "buy_and_hold": {
            "tr": {"cagr": bh["tr"][0], "max_drawdown": bh["tr"][1]},
            "price": {"cagr": bh["price"][0], "max_drawdown": bh["price"][1]},
        },
        "disagreement": {"days_differ": f.days_differ, "nonoverlap_n_h20": f.nonoverlap_n},
        "span": ["2017-07-03", f.end],
        "endpoint": {"triggered": f.endpoint[0], "r60": f.endpoint[1], "dd120": f.endpoint[2]},
        "post_freeze_trading_days": f.post_freeze_days,
        "corporate_actions": [],
    }
    if official_usable is not None:
        entry["official_factors_usable"] = official_usable
    return entry


def via_decide(
    symbols: list[SymbolFigures],
    excluded: list[tuple[SymbolFigures, list[str]]] | None = None,
    *,
    p1: dict[str, tuple[float, float, float]] | None = None,
    episodes: tuple[int, int] = (12, 11),
    divergent: tuple[int, int] = (70, 72),
    reversed_: bool = False,
    checked: bool = False,
    delta_zero: bool = False,
    insufficient: bool = False,
    official: bool = False,
    phase: int | None = None,
) -> str:
    """Render the summary of a synthetic run, routing the verdict through decide."""
    from scripts.replay_eval import compare

    excluded = excluded or []
    p1 = p1 or INTERVALS["equivalent"]
    names = [f.symbol for f in symbols]
    per = {f.symbol: _entry(f, True if official else None) for f in symbols}
    for f, reasons in excluded:
        per[f.symbol] = _entry(
            f, False if "official_factors_unusable" in reasons else (True if official else None)
        )
    pooled: dict[str, Any] = {
        "symbols": names,
        "eligible_symbols": names,
        "descriptive_only_symbols": [f.symbol for f, _r in excluded],
        "exclusion_reasons": {f.symbol: r for f, r in excluded},
        "P1": None,
    }
    if names:
        pooled["P1"] = {
            lag: {
                "point_pp_per_year": p1[lag][0],
                "ci95_envelope": [p1[lag][1], p1[lag][2]],
                "class_envelope": compare.classify_lag(p1[lag][1], p1[lag][2]),
                "divergence_episodes": 0 if delta_zero else episodes[i],
                "divergent_days": 0 if delta_zero else divergent[i],
                **({"insufficient_sample": {}} if insufficient else {}),
            }
            for i, lag in enumerate(("lag1", "lag2"))
        }
    provisional = (not official) or phase == 0
    vi = compare.VerdictInputs(
        gates_passed=True,
        failed_gates=[],
        provisional=provisional,
        phase=phase,
        lag_classes={k: v["class_envelope"] for k, v in (pooled["P1"] or {}).items()},
        identical_cards=all(f.days_differ == 0 for f in symbols) if symbols else False,
        direction_reversed=reversed_ and bool(names),
        direction_reversed_checked=checked,
        delta_identically_zero=delta_zero,
        min_episodes_found=0 if delta_zero else min(episodes),
        points_by_symbol={n: {"lag1": p1["lag1"][0], "lag2": p1["lag2"][0]} for n in names},
        s1_point=None,
        eligible_symbols=names,
        insufficient_sample=insufficient,
    )
    doc = {
        "gates": {"Q1": {"passed": True}, "all_passed": True},
        "verdict": compare.decide(vi, compare.Params()),
        "per_symbol": per,
        "pooled": pooled,
    }
    run_info = {
        "reviewed": not provisional, "rerun": not provisional, "reviewers": 0 if provisional else 2,
        "fee_verified": False, "factor_official": official, "delta_pp": 1.0,
        "post_freeze_min": 252, "min_episodes": 10, "min_card_span_days": 730,
    }  # fmt: skip
    return render_summary(report.summary_inputs(doc, run_info))


LONG = MULTI_PERIOD
SHORT = ("2025-03-03", "2026-12-15")
G1 = ["card_span_below_minimum"]
G2 = ["card_span_below_minimum", "official_factors_unusable"]
G3 = ["official_factors_unusable"]
G1_TXT = "未達事先規定的卡片期間門檻（至少 2 年的連續卡片），不參與判定"
G2_TXT = (
    "未達事先規定的卡片期間門檻（至少 2 年的連續卡片），證交所官方除息資料也沒有通過事先規定"
    "的核對，不參與判定"
)
G3_TXT = "的證交所官方除息資料沒有通過事先規定的核對（卡片期間已達門檻），不參與判定"
SCOPE = (  # RC-2140 (replaces the withdrawn RC-2122 sentence)
    "有標的因為證交所官方除息資料沒有通過核對而不參與判定。一般而言，除息次數越多的標的，"
    "越可能因為這類核對而被排除；這個試驗量的正是除息的影響，所以上面的結果只適用於參與判定的"
    "標的，不能套用到被排除的標的，也不能據此推論改用含息價格對被排除標的的影響是大是小、"
    "對報酬有利或不利。"
)
WITHDRAWN_RC2122 = "受這次修正影響較大"
APPENDIX = (
    "另外，改變的方向與設計時的預期相反：改後在除息之後一段期間，防禦類卡片反而比改前多。"
    "研究部門已檢查程式，沒有發現錯誤，原因尚未查明。"
)


def _f(sym: str, period: tuple[str | None, str | None] = LONG, **kw: Any) -> SymbolFigures:
    return replace(fig(sym, *period, post_freeze=300, **kw), endpoint=(None, 0.01, -0.05))


def test_rc2120_groups_in_the_opening_clause() -> None:
    text = via_decide(
        [_f("0050"), _f("2330")],
        [
            (_f("2882", SHORT), G1),
            (_f("00878", (None, None)), G2),
            (_f("2412"), G2[1:]),
            (_f("1101", SHORT), G2),
        ],  # fmt: skip
        official=True,
        phase=1,
    )
    assert (
        "，2 檔等權合併判定；2882（卡片期間 2025-03-03～2026-12-15）"
        + G1_TXT
        + "；00878（沒有卡片）、1101（卡片期間 2025-03-03～2026-12-15）"
        + G2_TXT
        + "；2412（卡片期間 2018-12-20～2026-12-15）"
        + G3_TXT
        + "；品管"
    ) in text
    assert SCOPE in text  # RC-2122: G3 present and a category given


def test_rc2121_all_excluded_with_official_groups() -> None:
    only_g3 = via_decide([], [(_f("0050"), G3)], official=True, phase=0)
    assert only_g3 == (
        "【暫定結果】這次量測沒有任何標的可以參與判定：0050（卡片期間 2018-12-20～2026-12-15）"
        "的證交所官方除息資料沒有通過事先規定的核對（卡片期間已達門檻）。依事先定的規則，不做判定，"
        "不提供類別，也不引用任何報酬數字；這不代表改用含息價格之後有差別或沒有差別。"
        "證交所官方除息資料沒有通過核對的原因要先查明，可能不會隨時間解決。紀錄都保留。\n"
    )
    mixed = via_decide(
        [],
        [(_f("2330", SHORT), G1), (_f("2882"), G3)],
        official=True,
        phase=1,
    )
    assert mixed.startswith("這次量測沒有任何標的可以參與判定：2330（卡片期間")
    assert (
        "（至少 2 年的連續卡片）；2882（卡片期間 2018-12-20～2026-12-15）的證交所官方除息資料"
    ) in mixed
    assert (
        "可能不會隨時間解決；卡片期間不足的部分，資料補齊後會照同一套事先規定重跑。紀錄都保留。"
        in mixed
    )
    all_g1 = via_decide([], [(_f("0050", SHORT), G1)], phase=0)
    assert all_g1.startswith(
        "【暫定結果】這次量測的標的都沒有達到事先規定的卡片期間門檻"
    )  # RC-2088


def test_rc2122_scope_sentence_follows_the_appendix() -> None:
    text = via_decide(
        [_f("0050", same=True, days_differ=40), _f("2330", same=True, days_differ=40)],
        [(_f("2882"), G3)],
        delta_zero=True,
        reversed_=True,
        checked=True,
        official=True,
        phase=1,
    )
    body = text.split("\n\n")[1]
    assert body.startswith("改用含息價格之後，在這段資料上有 80 個交易日（2 檔加總）的卡片不同")
    assert body.endswith(APPENDIX + SCOPE)


def test_rc2123_insufficient_sample_with_appendix_and_official_clause() -> None:
    plain = via_decide([_f("0050")], insufficient=True, phase=0)
    assert APPENDIX not in plain and "原因要先查明" not in plain
    both = via_decide(
        [_f("0050"), _f("2330")],
        [(_f("2882"), G3)],
        insufficient=True,
        reversed_=True,
        checked=True,
        official=True,
        phase=1,
    )
    assert (
        "；這不代表改用含息價格之後有差別或沒有差別。"
        + APPENDIX
        + "證交所官方除息資料沒有通過核對的原因要先查明，可能不會隨時間解決。"
        "資料補齊後會照同一套事先規定重跑，紀錄都保留。\n"
    ) in both
    assert G3_TXT in both and SCOPE not in both


@pytest.mark.parametrize("many", [False, True])
def test_rc2124_identical_positions_with_appendix_through_decide(many: bool) -> None:
    syms = [_f("0050", same=True, days_differ=40)]
    if many:
        syms.append(_f("2330", same=True, days_differ=40))
    text = via_decide(
        syms, delta_zero=True, reversed_=True, checked=True, phase=None if many else 0
    )
    body = text.split("\n\n")[1]
    assert body.endswith("也不代表建議卡準或不準。" + APPENDIX)
    unchecked = via_decide(syms, delta_zero=True, reversed_=False, phase=None if many else 0)
    assert APPENDIX not in unchecked


def test_revision4_flag_table_through_decide() -> None:
    """Spec revision 4 R4-1: input -> category -> flag."""
    from scripts.replay_eval import compare

    def verdict(**kw: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "gates_passed": True, "failed_gates": [], "provisional": True, "phase": None,
            "lag_classes": {"lag1": "equivalent", "lag2": "equivalent"},
            "identical_cards": False, "direction_reversed": False,
            "direction_reversed_checked": False, "delta_identically_zero": False,
            "min_episodes_found": 12, "points_by_symbol": {"0050": {"lag1": 0.1, "lag2": 0.1}},
            "s1_point": None, "eligible_symbols": ["0050"],
        }  # fmt: skip
        base.update(kw)
        return compare.decide(compare.VerdictInputs(**base), compare.Params())

    flag = "direction_reversed_checked_no_error"
    on = {"direction_reversed": True, "direction_reversed_checked": True}
    rows: list[tuple[dict[str, Any], str | None, str | None, bool]] = [
        ({"identical_cards": True}, "identical_cards", None, False),
        ({"direction_reversed": True}, None, "direction_reversed", False),
        ({**on, "delta_identically_zero": True}, "identical_positions", None, True),
        ({**on, "insufficient_sample": True}, None, "insufficient_sample", True),
        (on, "equivalent", None, True),
        ({"direction_reversed_checked": True}, "equivalent", None, False),
        ({**on, "eligible_symbols": []}, None, "no symbol", False),
        ({**on, "gates_passed": False, "failed_gates": ["V2"]}, None, None, False),
    ]
    for kw, category, withheld, flagged in rows:
        v = verdict(**kw)
        assert v["category"] == category, kw
        assert (v.get("withheld") or "").startswith(withheld or "") if withheld else True
        assert (flag in v) is flagged, kw


def test_rc2153_reworded_branches_pass_the_banned_list() -> None:
    """RC-2153: "可能不會" replaced "不一定會"; the check stays on (RC-2154)."""
    text = via_decide([], [(_f("0050"), G3)], official=True, phase=0)
    assert "可能不會隨時間解決" in text and report.banned_hits(text) == []
    import inspect

    assert "enforce_banned" not in inspect.signature(render_summary).parameters


def test_rc2155_template_fixed_text_has_no_banned_string() -> None:
    """Static check: the template's text outside {placeholders} carries no banned string."""
    for name, text in report.load_template().items():
        fixed = re.sub(r"\{[^{}]*\}", "\u0000", text)
        hits = [w for w in report.BANNED if any(w in part for part in fixed.split("\u0000"))]
        assert hits == [], (name, hits)
    whole = re.sub(r"\{[^{}]*\}", "\u0000", report.TEMPLATE_PATH.read_text(encoding="utf-8"))
    assert [w for w in report.BANNED if w in whole] == []


def test_rc2155_static_check_has_teeth(tmp_path: Any) -> None:
    bad = tmp_path / "t.txt"
    bad.write_text("@@ x\n原因不一定會{k}解決\n", encoding="utf-8")
    fixed = re.sub(r"\{[^{}]*\}", "\u0000", report.load_template(bad)["x"])
    assert "一定會" in [w for w in report.BANNED if any(w in p for p in fixed.split("\u0000"))]


def test_n9_rc2123_appendix_without_official_clause() -> None:
    text = via_decide([_f("0050"), _f("2330")], insufficient=True, reversed_=True, checked=True)
    assert text == (
        "【暫定結果】這次量測可用的交易日太少，事先規定的三種區間計算設定中至少一種算不出 "
        "95% 區間：0050（卡片期間 2018-12-20～2026-12-15）、"
        "2330（卡片期間 2018-12-20～2026-12-15）。"
        "依事先定的規則，不做判定，不提供類別，也不引用任何報酬數字；這不代表改用含息價格之後"
        "有差別或沒有差別。" + APPENDIX + "資料補齊後會照同一套事先規定重跑，紀錄都保留。\n"
    )


def test_n12_missing_p1_is_an_inconsistency() -> None:
    _expect_stop(_inputs(p1={}), "pooled P1 figures are missing")
    one_lag = {"lag1": (1.0, 0.1, 2.0)}
    _expect_stop(
        _inputs(
            category="undetermined",
            reasons=[R3],
            guard_symbols=["2330"],
            p1=one_lag,
            symbols=multi(),
            phase=None,
        ),
        "pooled P1 figures are missing",
    )


def test_rc2140_withdrawn_rc2122_wording_is_gone() -> None:
    text = (report.TEMPLATE_PATH).read_text(encoding="utf-8")
    assert WITHDRAWN_RC2122 not in text and SCOPE in text
