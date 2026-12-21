"""Outputs: ``result.json``, ``manifest.json``, card / factor CSVs and ``summary.md``.

``summary.md`` is rendered *only* from ``templates/dividend_trial_summary.txt``
(R4 / RC-2059): the fixed text there is the risk-compliance final text 3 plus
RC-2070..2072, sliced verbatim; this module only picks sections and fills
numbers. Branches that still have no approved wording (the worse-side symbol
guard; no eligible symbol) render the approved pending sentence and nothing
else -- this module must never compose wording of its own. The template's
sha256 goes into the manifest and is pinned by a test.

Number format (final text 2 (C)): differences in percentage points with two
decimals and a sign; interval ends rounded outwards, switching to three
decimals when two would change "contains 0" or "within +/-1"; returns in % with
one decimal. Negative numbers use U+2212, the glyph of the approved text.

Never imports ``app`` (constraint C2).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.replay_eval.compare import classify_lag

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "dividend_trial_summary.txt"

#: Final text 2 (B): strings no rendered summary may contain (T9 checks every branch).
BANNED = (
    "接近隨機",
    "隨機分不出來",
    "方向是對的",
    "方向大致對",
    "方向對",
    "預測得到",
    "證明",
    "比較準",
    "更準",
    "變準",
    "準確度提高了",
    "提高了準確度",
    "比較好",
    "能避開",
    "能預測",
    "被高估",
    "被低估",
    "保證",
    "一定會",
    "穩賺",
    "必漲",
    "必跌",
    "顯著",
    "有效",
    "無效",
    "推薦",
    "建議改用",
    "建議採用",
    "可以上線",
    "應該上線",
    "Recommended",
)

#: Order in which failed gates are named (RC-2072: Q1, Q2, V1-V8, then RC130 by
#: RC-2106, then RC2128 by RC-2201; one name once).
GATE_NAME_ORDER = (
    "Q1", "Q2", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8", "RC130", "RC2128",
)  # fmt: skip
#: Typographic minus used by the risk-approved text (e.g. "−2.33", "−27.6%").
MINUS = "\u2212"


class BannedWording(AssertionError):
    """A rendered summary contains a banned string."""


# --------------------------------------------------------------------------- template
def load_template(path: Path = TEMPLATE_PATH) -> dict[str, str]:
    """``{section: text}`` from the ``@@ name`` template file."""
    sections: dict[str, str] = {}
    current: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("@@ "):
            current = line[3:].strip()
            if current in sections:
                raise ValueError(f"duplicate template section {current}")
            sections[current] = ""
        elif current is not None:
            if sections[current]:
                raise ValueError(f"template section {current} must be one line")
            sections[current] = line
    return sections


def template_sha256(path: Path = TEMPLATE_PATH) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------- numbers
class SummaryInconsistent(ValueError):
    """RC-2081: the inputs contradict each other; no ``summary.md`` is produced."""


class UnrenderableNumber(SummaryInconsistent):
    """RC-2107: a figure cannot be shown without changing its reading."""


def fmt_interval(lo: float, hi: float, delta: float = 1.0) -> tuple[str, str]:
    """Outward-rounded interval ends (two decimals, three if two change the reading).

    RC-2107 item 3: if three decimals still change "contains 0" or "within
    +/-1", rendering stops (:class:`UnrenderableNumber`) instead of returning.
    """
    for nd in (2, 3):
        q = 10**nd
        lo_r, hi_r = math.floor(lo * q) / q, math.ceil(hi * q) / q
        same = classify_lag(lo_r, hi_r, delta) == classify_lag(lo, hi, delta) and (
            (lo_r <= 0 <= hi_r) == (lo <= 0 <= hi)
        )
        if same:
            return signed(lo_r, nd), signed(hi_r, nd)
    raise UnrenderableNumber(f"interval [{lo}, {hi}] changes its reading at three decimals")


def signed(x: float, nd: int = 2) -> str:
    """``+1.23`` / ``−1.23`` / ``0.00``: explicit sign, U+2212 for negatives.

    RC-2107 item 1: a value that rounds to zero at the shown precision is
    written without a sign (``0.00``), never ``+0.00`` or ``−0.00``.
    """
    text = f"{x:+.{nd}f}"
    if float(text) == 0:
        return text[1:]
    return MINUS + text[1:] if text.startswith("-") else text


def magnitude(x: float) -> str:
    """``{|pt|}`` of the higher / lower sentences (RC-2107 item 2).

    Two decimals; three when two would show ``0.00``; still ``0.000`` stops.
    """
    for nd in (2, 3):
        text = f"{abs(x):.{nd}f}"
        if float(text) != 0:
            return text
    raise UnrenderableNumber(f"point estimate {x} shows as 0.000")


def pct(x: float, nd: int = 1) -> str:
    return signed(x * 100, nd) + "%"


def pct_number(x: float, nd: int = 1) -> str:
    """A signed percentage without the ``%`` (the template carries it)."""
    return signed(x * 100, nd)


def years_text(years: float) -> str:
    """Card-span years, one decimal at most (``4`` rather than ``4.0``)."""
    return f"{round(years, 1):g}"


# --------------------------------------------------------------------------- summary
#: Categories that carry the RC-2086 divergence sentence (the others are 0 episodes
#: by definition, or render no figures at all).
DIVERGENCE_CATEGORIES = frozenset(
    {"equivalent", "undetermined", "improve", "improve_small", "worse"}
)
SPARSE_PREFIX = "sparse_divergence_episodes"
IMPROVE_OR_WORSE = frozenset({"improve", "improve_small", "worse"})


@dataclass
class SymbolFigures:
    """One symbol's figures for the tail and the endpoint sentence."""

    symbol: str
    #: Card period; ``None`` for a symbol without any card (RC-2085 / RC-2088).
    first: str | None
    last: str | None
    #: ``{"A": {"lag1": (cagr, mdd), "lag2": ...}, "B": ..., "bh": {"tr": ..., "price": ...}}``.
    comparison: dict[str, dict[str, tuple[float, float]]] = field(default_factory=dict)
    #: ``{"A": {"lag1": cagr, "lag2": cagr}, "B": ...}`` at 10 bps slippage.
    slip10: dict[str, dict[str, float]] = field(default_factory=dict)
    days_differ: int = 0
    nonoverlap_n: int = 0
    #: Sample last day (the end of the span).
    end: str = ""
    #: ``(state or None, r60, dd120)`` of R2-1.
    endpoint: tuple[str | None, float, float] = (None, 0.0, 0.0)
    post_freeze_days: int | None = None
    #: ``per_symbol.<sym>.official_factors_usable`` (``None`` outside official runs).
    official_usable: bool | None = None
    #: ``pooled.exclusion_reasons[<sym>]`` as recorded by the run, if any.
    exclusion_reasons: list[str] | None = None

    def bh_uncertain(self) -> bool:
        """Follow-card vs total-return Buy & Hold: direction differs between lags."""
        bh = self.comparison["bh"]["tr"][0]
        return any(
            (self.comparison[v]["lag1"][0] > bh) != (self.comparison[v]["lag2"][0] > bh)
            for v in ("A", "B")
        )


@dataclass
class SummaryInputs:
    """Everything ``summary.md`` needs; built from ``result.json`` or by T9 directly."""

    provisional: bool
    phase: int | None
    failed_gates: list[str]
    category: str | None
    reasons: list[str] = field(default_factory=list)
    guard_symbols: list[str] = field(default_factory=list)
    withheld: str | None = None
    direction_reversed_checked: bool = False
    s1_negative: bool = False
    #: The symbols of the pooled verdict, in order.
    symbols: list[SymbolFigures] = field(default_factory=list)
    #: Symbols below the card-span minimum (RC-2085 / RC-2088).
    excluded: list[SymbolFigures] = field(default_factory=list)
    reviewed: bool = False
    rerun: bool = False
    reviewers: int = 0
    fee_verified: bool = False
    factor_official: bool = False
    unrestorable: int = 0
    #: Pooled ``{"lag1": (pt, lo, hi), "lag2": ...}`` in percentage points per year.
    p1: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    #: Pooled divergence episodes ``{N}`` and divergent days ``{D}`` per lag (RC-2086).
    episodes: dict[str, int] = field(default_factory=dict)
    divergent_days: dict[str, int] = field(default_factory=dict)
    min_episodes: int = 10
    min_card_span_days: int = 730
    post_freeze_min: int = 252
    years: float = 0.0
    delta_pp: float = 1.0

    @property
    def pooled_n(self) -> int:
        return len(self.symbols)


def _sep(t: Mapping[str, str], items: Sequence[str]) -> str:
    return t["list_separator"].join(items)


def _gate_names(t: Mapping[str, str], failed: Sequence[str]) -> list[str] | None:
    """RC-2072: names in Q1, Q2, V1-V8 order, each distinct name once."""
    if any(f"gate_{k}" not in t for k in failed):
        return None
    ordered = [k for k in GATE_NAME_ORDER if k in failed]
    ordered += [k for k in failed if k not in GATE_NAME_ORDER]
    return list(dict.fromkeys(t[f"gate_{k}"] for k in ordered))


def _periods(t: Mapping[str, str], symbols: Sequence[SymbolFigures]) -> str:
    """``0050（卡片期間 …～…）、2330（沒有卡片）`` (RC-2085 / RC-2088)."""
    return _sep(
        t,
        [
            t["symbol_period"].format(symbol=s.symbol, first=s.first, last=s.last)
            if s.first is not None
            else t["symbol_no_cards"].format(symbol=s.symbol)
            for s in symbols
        ],
    )


def check_consistency(si: SummaryInputs) -> None:
    """RC-2081: refuse inputs that would make the summary say something untrue."""
    problems: list[str] = []
    if si.phase == 0 and not si.provisional:
        problems.append("phase 0 must be provisional (【暫定結果】)")
    names = [s.symbol for s in [*si.symbols, *si.excluded]]
    if si.phase == 0 and names and names != ["0050"]:
        problems.append(f"phase 0 is 0050 only, got {names}")
    if si.category == "identical_cards":
        if any(s.days_differ for s in si.symbols):
            problems.append("identical_cards with card days that differ")
        if any(_ab_differ(s) for s in si.symbols):
            problems.append("identical_cards with different A / B figures")
        if si.direction_reversed_checked:
            problems.append("identical_cards cannot carry the reversed-direction sentence")
    if si.category == "identical_positions":
        if sum(s.days_differ for s in si.symbols) <= 0:
            problems.append("identical_positions needs card days that differ")
        if any(si.episodes.get(k, 0) for k in ("lag1", "lag2")):
            problems.append("identical_positions needs 0 divergence episodes")
        if any(_ab_differ(s) for s in si.symbols):
            problems.append("identical_positions with different A / B figures")
    guards = [
        r for r in si.reasons if r in ("reason3_symbol_guard_improve", "guard_worse_symmetric")
    ]
    if guards:
        pooled = {s.symbol for s in si.symbols}
        if len(guards) > 1:
            problems.append("reasons three and five are mutually exclusive")
        if si.pooled_n < 2 or not si.guard_symbols or not set(si.guard_symbols) <= pooled:
            problems.append("a symbol guard needs >= 2 pooled symbols containing guard_symbols")
    if si.category in DIVERGENCE_CATEGORIES and si.episodes:
        sparse = any(r.startswith(SPARSE_PREFIX) for r in si.reasons)
        if sparse != (min(si.episodes["lag1"], si.episodes["lag2"]) < si.min_episodes):
            problems.append("reason four must appear exactly when min(N1, N2) < 10")
    if si.pooled_n > 1 and len({s.end for s in si.symbols}) > 1:
        problems.append("pooled symbols end on different days")
    # qa N12: every sentence with figures needs both pooled P1 intervals
    needs_p1 = si.category in DIVERGENCE_CATEGORIES or bool(guards)
    if needs_p1 and any(k not in si.p1 for k in ("lag1", "lag2")):
        problems.append("pooled P1 figures are missing")
        raise SummaryInconsistent("; ".join(problems))
    # RC-2102: the symbol guards only exist after an "improve" / "worse" combination
    if "reason3_symbol_guard_improve" in si.reasons and not all(
        si.p1[k][1] > 0 for k in ("lag1", "lag2")
    ):
        problems.append("reason three needs both lower bounds > 0")
    if "guard_worse_symmetric" in si.reasons and not all(si.p1[k][2] < 0 for k in ("lag1", "lag2")):
        problems.append("reason five needs both upper bounds < 0")
    if guards and (
        "reason1_interval_spans_0_and_beyond_delta" in si.reasons
        or "reason2_lags_disagree" in si.reasons
    ):
        problems.append("reasons three / five cannot appear with reason one or two")
    # RC-2111: non-overlapping samples are drawn from the differing days
    if any(s.nonoverlap_n > s.days_differ for s in si.symbols):
        problems.append("nonoverlap_n_h20 exceeds days_differ")
    # RC-2126 (replaces the RC-2104 check): exclusion groups from the two facts
    problems.extend(_exclusion_problems(si))
    if problems:
        raise SummaryInconsistent("; ".join(problems))


G1_REASONS = ["card_span_below_minimum"]
G2_REASONS = ["card_span_below_minimum", "official_factors_unusable"]
G3_REASONS = ["official_factors_unusable"]


def _short_span(si: SummaryInputs, s: SymbolFigures) -> bool:
    """Fact 1: card span below the minimum (``< 730`` calendar days) or no cards at all."""
    if s.first is None or s.last is None:
        return True
    return (pd.Timestamp(s.last) - pd.Timestamp(s.first)).days < si.min_card_span_days


def exclusion_groups(si: SummaryInputs) -> dict[str, list[SymbolFigures]]:
    """RC-2120: G1 short span only, G2 both, G3 official data only (input order kept).

    Grouped from the two facts alone; a symbol with neither fact is left out
    here and refused by :func:`check_consistency`.
    """
    groups: dict[str, list[SymbolFigures]] = {"G1": [], "G2": [], "G3": []}
    for s in si.excluded:
        short, bad = _short_span(si, s), s.official_usable is False
        if short and not bad:
            groups["G1"].append(s)
        elif short and bad:
            groups["G2"].append(s)
        elif bad:
            groups["G3"].append(s)
    return groups


def _exclusion_problems(si: SummaryInputs) -> list[str]:
    """RC-2126 items 1-6."""
    out: list[str] = []
    groups = exclusion_groups(si)
    unexplained = [
        s.symbol for s in si.excluded if not _short_span(si, s) and s.official_usable is not False
    ]
    if unexplained:  # item 1
        out.append(f"excluded symbols {unexplained} have no exclusion reason")
    if (groups["G2"] or groups["G3"]) and not si.factor_official:  # item 2
        out.append("official-data exclusions (G2 / G3) in a run without official factors")
    expected = {"G1": G1_REASONS, "G2": G2_REASONS, "G3": G3_REASONS}
    for name, members in groups.items():
        for s in members:
            if s.exclusion_reasons is not None and s.exclusion_reasons != expected[name]:
                out.append(f"{s.symbol}: recorded exclusion reasons disagree with the facts")
    for s in si.excluded:  # item 3
        no_cards = s.first is None or s.last is None
        if no_cards and s.exclusion_reasons == G3_REASONS:
            out.append(f"{s.symbol}: a symbol without cards cannot be in G3")
    if si.factor_official:  # item 4
        bad_pooled = [s.symbol for s in si.symbols if s.official_usable is False]
        if bad_pooled:
            out.append(f"eligible symbols {bad_pooled} have unusable official factors")
    if not si.failed_gates:  # item 5: which replacement sentence applies
        no_symbol = si.withheld is not None and si.withheld.startswith("no symbol")
        if no_symbol and si.symbols:
            out.append("'no eligible symbol' with eligible symbols")
        if no_symbol and not si.excluded:
            out.append("'no eligible symbol' without any excluded symbol to list")
        if not si.symbols and not no_symbol and si.withheld is not None:
            out.append("no eligible symbol but a different withheld reason")
        if not si.symbols and si.category is not None:
            out.append("a category without any eligible symbol")
    if not si.symbols and si.direction_reversed_checked:  # item 6
        out.append("reversed-direction flag without any eligible symbol")
    return out


def _excluded_clause(t: Mapping[str, str], si: SummaryInputs) -> str:
    """RC-2120: G1, G2 then G3, each group opening with "；"."""
    groups = exclusion_groups(si)
    keys = (("G1", "excluded_clause"), ("G2", "excluded_clause_g2"), ("G3", "excluded_clause_g3"))
    return "".join(
        t[key].format(symbols_periods=_periods(t, groups[g])) for g, key in keys if groups[g]
    )


def _ab_differ(s: SymbolFigures) -> bool:
    return s.comparison.get("A") != s.comparison.get("B") or s.slip10.get("A") != s.slip10.get("B")


def _is_pending(si: SummaryInputs) -> bool:
    """Branches without approved wording render only ``pending``.

    Left today: any withheld reason without an approved sentence; unknown gate
    codes are handled by the gate-failure branch.
    """
    if si.withheld is not None and si.withheld.startswith(
        ("direction_reversed", "no symbol", "insufficient_sample")
    ):
        return False
    return si.category is None


def render_summary(si: SummaryInputs, template: Mapping[str, str] | None = None) -> str:
    """Render ``summary.md`` (template text only, numbers filled in).

    Raises :class:`SummaryInconsistent` (RC-2081) before rendering anything
    when the inputs contradict each other, and :class:`BannedWording` when the
    result contains a banned string. The banned-wording check cannot be turned
    off (RC-2154).
    """
    t = template if template is not None else load_template()
    check_consistency(si)
    text = _render(si, t)
    hits = banned_hits(text)
    if hits:
        raise BannedWording(f"banned wording in summary: {hits}")
    return text


def _render(si: SummaryInputs, t: Mapping[str, str]) -> str:
    mark = t["provisional_mark"] if si.provisional or si.phase == 0 else ""
    if si.failed_gates:
        names = _gate_names(t, si.failed_gates)
        if names is None:
            return _checked(t["pending"])
        return _checked(mark + t["gate_failed"].format(failed=_sep(t, names)))
    if si.withheld is not None and si.withheld.startswith("direction_reversed"):
        return _checked(t["direction_reversed_withheld"])
    groups = exclusion_groups(si)
    official_excluded = bool(groups["G2"] or groups["G3"])
    if si.withheld is not None and si.withheld.startswith("no symbol"):
        if not official_excluded:  # all G1: RC-2088 unchanged
            return _checked(
                mark + t["no_eligible"].format(symbols_periods=_periods(t, si.excluded))
            )
        listing = t["all_excluded_separator"].join(  # RC-2121
            t[key].format(symbols_periods=_periods(t, groups[g]))
            for g, key in (
                ("G1", "all_excluded_g1"),
                ("G2", "all_excluded_g2"),
                ("G3", "all_excluded_g3"),
            )
            if groups[g]
        )
        return _checked(
            mark
            + t["all_excluded"].format(
                groups=listing,
                g12_clause=t["all_excluded_g12_clause"] if groups["G1"] or groups["G2"] else "",
            )
        )
    if si.withheld is not None and si.withheld.startswith("insufficient_sample"):  # RC-2123
        return _checked(
            mark
            + t["insufficient_sample"].format(
                symbols_periods=_periods(t, si.symbols),
                excluded_clause=_excluded_clause(t, si),
                appendix=t["direction_reversed_appendix"] if si.direction_reversed_checked else "",
                official_clause=t["insufficient_official_clause"] if official_excluded else "",
            )
        )
    if _is_pending(si):
        return _checked(t["pending"])
    head = mark + t["head"].format(
        symbols_periods=_periods(t, si.symbols),
        pooled_clause=t["pooled_clause"].format(n=si.pooled_n) if si.pooled_n > 1 else "",
        excluded_clause=_excluded_clause(t, si),
        review_status=(
            t["review_reviewed"].format(
                rerun=t["rerun_yes"] if si.rerun else t["rerun_no"], n=si.reviewers
            )
            if si.reviewed
            else t["review_not_reviewed"]
        ),
        fee_status=t["fee_verified"] if si.fee_verified else t["fee_unverified"],
        factor_source=t["factor_official"] if si.factor_official else t["factor_approx"],
        unrestorable_clause=(
            t["unrestorable_clause"].format(k=si.unrestorable) if si.unrestorable else ""
        ),
    )
    body = _category_sentence(si, t)
    if si.direction_reversed_checked:
        body += t["direction_reversed_appendix"]
    if groups["G3"]:  # RC-2122: after the category sentence and any appendix
        body += t["scope_g3"]
    return _checked("\n\n".join([head, body, _tail(si, t)]))


def _numbers(si: SummaryInputs) -> dict[str, str]:
    pt1, lo1, hi1 = si.p1["lag1"]
    pt2, lo2, hi2 = si.p1["lag2"]
    lo1s, hi1s = fmt_interval(lo1, hi1, si.delta_pp)
    lo2s, hi2s = fmt_interval(lo2, hi2, si.delta_pp)
    return {
        "pt1": signed(pt1),
        "pt2": signed(pt2),
        "abs_pt1": magnitude(pt1) if si.category in IMPROVE_OR_WORSE else f"{abs(pt1):.2f}",
        "abs_pt2": magnitude(pt2) if si.category in IMPROVE_OR_WORSE else f"{abs(pt2):.2f}",
        "lo1": lo1s,
        "hi1": hi1s,
        "lo2": lo2s,
        "hi2": hi2s,
    }


def _category_sentence(si: SummaryInputs, t: Mapping[str, str]) -> str:
    cat = si.category
    multi = si.pooled_n > 1
    if cat == "identical_cards":
        return t["category_identical_cards"]
    if cat == "identical_positions":
        d = sum(s.days_differ for s in si.symbols)
        if multi:
            return t["category_identical_positions_multi"].format(d=d, n=si.pooled_n)
        return t["category_identical_positions"].format(d=d)
    n = _numbers(si)
    if multi:
        where = t["where_multi"].format(symbols_periods=_periods(t, si.symbols), n=si.pooled_n)
    else:
        only = si.symbols[0]
        where = t["where_single"].format(symbols=only.symbol, period=f"{only.first}～{only.last}")
    if cat == "equivalent":
        return t["category_equivalent"].format(**n)
    if cat == "undetermined":
        rs = []
        if any(r.startswith(SPARSE_PREFIX) for r in si.reasons):
            # RC-2070: reason four always comes first.
            rs.append(
                t["reason4"].format(
                    n1=si.episodes["lag1"],
                    n2=si.episodes["lag2"],
                    multi=t["reason4_multi"].format(n=si.pooled_n) if multi else "",
                )
            )
        if "reason1_interval_spans_0_and_beyond_delta" in si.reasons:
            rs.append(t["reason1"])
        if "reason2_lags_disagree" in si.reasons:
            rs.append(t["reason2"])
        if "reason3_symbol_guard_improve" in si.reasons:
            rs.append(t["reason3"].format(symbols=_sep(t, si.guard_symbols)))
        if "guard_worse_symmetric" in si.reasons:  # RC-2087: reason five, last
            rs.append(t["reason5"].format(symbols=_sep(t, si.guard_symbols)))
        return t["category_undetermined"].format(reasons=t["reason_separator"].join(rs), **n)
    if cat in {"improve", "improve_small"}:
        return t["category_improve"].format(
            where=where,
            small_clause=t["improve_small_clause"] if cat == "improve_small" else "",
            s1_clause=t["s1_negative_clause"] if si.s1_negative else "",
            **n,
        )
    if cat == "worse":
        return t["category_worse"].format(where=where, **n)
    raise ValueError(f"no sentence for category {cat!r}")


def _figures(s: SymbolFigures) -> dict[str, str]:
    c = s.comparison
    return {
        "a_lag1_cagr": pct(c["A"]["lag1"][0]),
        "a_lag1_mdd": pct(c["A"]["lag1"][1]),
        "a_lag2_cagr": pct(c["A"]["lag2"][0]),
        "a_lag2_mdd": pct(c["A"]["lag2"][1]),
        "b_lag1_cagr": pct(c["B"]["lag1"][0]),
        "b_lag1_mdd": pct(c["B"]["lag1"][1]),
        "b_lag2_cagr": pct(c["B"]["lag2"][0]),
        "b_lag2_mdd": pct(c["B"]["lag2"][1]),
        "bh_tr_cagr": pct(c["bh"]["tr"][0]),
        "bh_tr_mdd": pct(c["bh"]["tr"][1]),
        "bh_price_cagr": pct(c["bh"]["price"][0]),
        "bh_price_mdd": pct(c["bh"]["price"][1]),
        "a_slip_lag1": pct(s.slip10["A"]["lag1"]),
        "a_slip_lag2": pct(s.slip10["A"]["lag2"]),
        "b_slip_lag1": pct(s.slip10["B"]["lag1"]),
        "b_slip_lag2": pct(s.slip10["B"]["lag2"]),
    }


def _tail(si: SummaryInputs, t: Mapping[str, str]) -> str:
    multi = si.pooled_n > 1
    days_differ = sum(s.days_differ for s in si.symbols)
    nonoverlap = sum(s.nonoverlap_n for s in si.symbols)
    if multi:  # RC-2083: every symbol listed, nothing pooled
        uncertain = [s.symbol for s in si.symbols if s.bh_uncertain()]
        lead = (
            t["multi_compare_lead"]
            + "".join(
                t["multi_compare_item"].format(symbol=s.symbol, **_figures(s)) for s in si.symbols
            )
            + t["multi_compare_disclaimer"]
            + (t["multi_bh_uncertain"].format(symbols=_sep(t, uncertain)) if uncertain else "")
            + t["multi_slip_lead"]
            + t["multi_item_separator"].join(
                t["multi_slip_item"].format(symbol=s.symbol, **_figures(s)) for s in si.symbols
            )
            + t["multi_cards"].format(
                days_differ=days_differ, nonoverlap_n=nonoverlap, n=si.pooled_n
            )
        )
    else:
        only = si.symbols[0]
        lead = t["tail_single_lead"].format(
            bh_uncertain=t["bh_uncertain"] if only.bh_uncertain() else "",
            days_differ=days_differ,
            nonoverlap_n=nonoverlap,
            **_figures(only),
        )
    divergence = ""
    if si.category in DIVERGENCE_CATEGORIES:  # RC-2086
        dmulti = t["divergence_multi"].format(n=si.pooled_n) if multi else ""
        if any(r.startswith(SPARSE_PREFIX) for r in si.reasons):
            divergence = t["divergence_short"].format(
                d1=si.divergent_days["lag1"], d2=si.divergent_days["lag2"], multi=dmulti
            )
        else:
            divergence = t["divergence_full"].format(
                n1=si.episodes["lag1"],
                d1=si.divergent_days["lag1"],
                n2=si.episodes["lag2"],
                d2=si.divergent_days["lag2"],
                multi=dmulti,
            )
    return lead + divergence + _tail_rest(si, t)


def _tail_rest(si: SummaryInputs, t: Mapping[str, str]) -> str:
    multi = si.pooled_n > 1
    triggered = [s for s in si.symbols if s.endpoint[0] is not None]
    if triggered and multi:  # RC-2082: every symbol, triggered or not
        states = {
            "sharp_drop": t["endpoint_multi_drop"],
            "sharp_rise": t["endpoint_multi_rise"],
            None: t["endpoint_multi_none"],
        }
        endpoint = (
            t["endpoint_multi_lead"]
            + t["multi_item_separator"].join(
                t["endpoint_multi_item"].format(
                    symbol=s.symbol,
                    state=states[s.endpoint[0]],
                    reading=t["endpoint_reading"].format(
                        r60=pct_number(s.endpoint[1]), dd120=pct_number(s.endpoint[2])
                    ),
                )
                for s in si.symbols
            )
            + t["endpoint_multi_end"]
        )
    elif triggered:
        only = triggered[0]
        endpoint = t["endpoint_triggered"].format(
            state=t[
                "endpoint_sharp_drop" if only.endpoint[0] == "sharp_drop" else "endpoint_sharp_rise"
            ],
            reading=t["endpoint_reading"].format(
                r60=pct_number(only.endpoint[1]), dd120=pct_number(only.endpoint[2])
            ),
        )
    else:
        endpoint = t["endpoint_generic"]
    days = [s.post_freeze_days for s in si.symbols]
    post_n = None if any(d is None for d in days) else min(d for d in days if d is not None)
    short = post_n is None or post_n < si.post_freeze_min
    return t["tail_rest"].format(
        end=max(s.end for s in si.symbols),
        endpoint=endpoint,
        post_freeze=t["post_freeze_short"].format(n=post_n or 0) if short else "",
        phase0=t["phase0"].format(years=years_text(si.years)) if si.phase == 0 else "",
    )


def banned_hits(text: str) -> list[str]:
    return [w for w in BANNED if w in text]


def _checked(text: str) -> str:
    """Final newline; the banned-wording check runs once in :func:`render_summary`."""
    return text + "\n"


def _symbol_figures(sym: str, entry: Mapping[str, Any]) -> SymbolFigures:
    fa, fb, bh = entry["A"]["follow_card"], entry["B"]["follow_card"], entry["buy_and_hold"]

    def cm(blk: Mapping[str, Any]) -> tuple[float, float]:
        return (float(blk["cagr"]), float(blk["max_drawdown"]))

    ep = entry["endpoint"]
    return SymbolFigures(
        symbol=sym,
        first=entry["A"]["first_card"],
        last=entry["A"]["last_card"],
        comparison={
            "A": {k: cm(fa[k]["slip0"]["tr"]) for k in ("lag1", "lag2")},
            "B": {k: cm(fb[k]["slip0"]["tr"]) for k in ("lag1", "lag2")},
            "bh": {"tr": cm(bh["tr"]), "price": cm(bh["price"])},
        },
        slip10={
            "A": {k: float(fa[k]["slip10"]["tr"]["cagr"]) for k in ("lag1", "lag2")},
            "B": {k: float(fb[k]["slip10"]["tr"]["cagr"]) for k in ("lag1", "lag2")},
        },
        days_differ=int(entry["disagreement"]["days_differ"]),
        nonoverlap_n=int(entry["disagreement"]["nonoverlap_n_h20"]),
        end=entry["span"][1],
        endpoint=(ep["triggered"], float(ep["r60"]), float(ep["dd120"])),
        post_freeze_days=int(entry["post_freeze_trading_days"]),
        official_usable=entry.get("official_factors_usable"),
    )


def summary_inputs(result: Mapping[str, Any], run_info: Mapping[str, Any]) -> SummaryInputs:
    """Reduce a ``result.json`` document to :class:`SummaryInputs`."""
    v = result["verdict"]
    gates = result["gates"]
    order = [k for k in gates if k != "all_passed"]
    failed = [k for k in order if not gates[k]["passed"]]
    si = SummaryInputs(
        provisional=bool(v.get("provisional", True)),
        phase=v.get("phase"),
        failed_gates=failed,
        category=v.get("category"),
        reasons=list(v.get("reasons", [])),
        guard_symbols=list(v.get("guard_symbols", [])),
        withheld=v.get("withheld"),
        direction_reversed_checked=bool(v.get("direction_reversed_checked_no_error", False)),
        s1_negative=bool(v.get("s1_h20_point_negative", False)),
        reviewed=bool(run_info["reviewed"]),
        rerun=bool(run_info["rerun"]),
        reviewers=int(run_info["reviewers"]),
        fee_verified=bool(run_info["fee_verified"]),
        factor_official=bool(run_info["factor_official"]),
        delta_pp=float(run_info["delta_pp"]),
        post_freeze_min=int(run_info["post_freeze_min"]),
        min_episodes=int(run_info.get("min_episodes", 10)),
        min_card_span_days=int(run_info.get("min_card_span_days", 730)),
    )
    per = result.get("per_symbol", {})
    pooled_doc = result.get("pooled", {})
    excluded = list(pooled_doc.get("descriptive_only_symbols", []))
    missing = [s for s in excluded if s not in per]
    if missing:  # RC-2111: never drop an excluded symbol silently
        raise SummaryInconsistent(f"excluded symbols {missing} have no per-symbol figures")
    reasons = pooled_doc.get("exclusion_reasons", {})
    si.excluded = [
        replace(_symbol_figures(s, per[s]), exclusion_reasons=reasons.get(s)) for s in excluded
    ]
    if failed or (si.category is None and si.withheld is None):
        return si
    eligible = list(pooled_doc.get("eligible_symbols", pooled_doc.get("symbols", [])))
    si.symbols = [_symbol_figures(s, per[s]) for s in eligible]
    if not si.symbols or not pooled_doc.get("P1"):
        return si
    si.unrestorable = sum(
        1
        for s in eligible
        for x in per[s]["corporate_actions"]
        if x["kind"] == "div" and not x["usable"]
    )
    pooled = pooled_doc["P1"]
    si.p1 = {
        k: (pooled[k]["point_pp_per_year"], *pooled[k]["ci95_envelope"]) for k in ("lag1", "lag2")
    }
    si.episodes = {k: int(pooled[k]["divergence_episodes"]) for k in ("lag1", "lag2")}
    si.divergent_days = {k: int(pooled[k]["divergent_days"]) for k in ("lag1", "lag2")}
    a0 = per[eligible[0]]["A"]
    si.years = (pd.Timestamp(a0["last_card"]) - pd.Timestamp(a0["first_card"])).days / 365.25
    return si


# --------------------------------------------------------------------------- files
def dumps(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, default=str)


def write_json(path: Path, doc: Any) -> None:
    path.write_text(dumps(doc), encoding="utf-8")


def write_cards(out_dir: Path, symbol: str, variant: str, cards: pd.DataFrame) -> None:
    cols = ["action", "aggregated", "confidence", "rules"]
    cards[cols].rename_axis("date").to_csv(out_dir / f"cards_{symbol}_{variant}.csv")


def factor_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def write_factors(out_dir: Path, symbol: str, frame: pd.DataFrame) -> None:
    frame.to_csv(out_dir / f"factors_{symbol}.csv", index=False)
