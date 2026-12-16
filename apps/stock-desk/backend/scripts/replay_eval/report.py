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
from dataclasses import dataclass, field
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

#: Order in which failed gates are named (RC-2072: Q1, Q2, V1-V8; one name once).
GATE_NAME_ORDER = ("Q1", "Q2", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8")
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
def fmt_interval(lo: float, hi: float, delta: float = 1.0) -> tuple[str, str]:
    """Outward-rounded interval ends (two decimals, three if two change the reading)."""
    for nd in (2, 3):
        q = 10**nd
        lo_r, hi_r = math.floor(lo * q) / q, math.ceil(hi * q) / q
        same = classify_lag(lo_r, hi_r, delta) == classify_lag(lo, hi, delta) and (
            (lo_r <= 0 <= hi_r) == (lo <= 0 <= hi)
        )
        if same or nd == 3:
            return signed(lo_r, nd), signed(hi_r, nd)
    raise AssertionError("unreachable")


def signed(x: float, nd: int = 2) -> str:
    """``+1.23`` / ``−1.23``: explicit sign, negative typeset with U+2212."""
    text = f"{x:+.{nd}f}"
    return MINUS + text[1:] if text.startswith("-") else text


def pct(x: float, nd: int = 1) -> str:
    return signed(x * 100, nd) + "%"


def pct_number(x: float, nd: int = 1) -> str:
    """A signed percentage without the ``%`` (the template carries it)."""
    return signed(x * 100, nd)


def years_text(years: float) -> str:
    """Card-span years, one decimal at most (``4`` rather than ``4.0``)."""
    return f"{round(years, 1):g}"


# --------------------------------------------------------------------------- summary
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
    #: ``(symbol, first card, last card)`` per symbol.
    symbols: list[tuple[str, str, str]] = field(default_factory=list)
    pooled_n: int = 1
    reviewed: bool = False
    rerun: bool = False
    reviewers: int = 0
    fee_verified: bool = False
    factor_official: bool = False
    unrestorable: int = 0
    #: ``{"lag1": (pt, lo, hi), "lag2": ...}`` in percentage points per year.
    p1: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    #: ``{"A": {"lag1": (cagr, mdd), ...}, "B": ..., "bh": {"tr": ..., "price": ...}}``.
    comparison: dict[str, dict[str, tuple[float, float]]] = field(default_factory=dict)
    #: ``{"A": {"lag1": cagr, "lag2": cagr}, "B": ...}`` at 10 bps slippage.
    slip10: dict[str, dict[str, float]] = field(default_factory=dict)
    bh_uncertain: bool = False
    days_differ: int = 0
    nonoverlap_n: int = 0
    end: str = ""
    #: ``[(symbol, state or None, r60, dd120)]``.
    endpoints: list[tuple[str, str | None, float, float]] = field(default_factory=list)
    post_freeze_days: int | None = None
    post_freeze_min: int = 252
    years: float = 0.0
    #: Divergence episodes per lag (summed over the pooled symbols; RC-2070).
    episodes: dict[str, int] = field(default_factory=dict)
    delta_pp: float = 1.0


def _sep(t: Mapping[str, str], items: Sequence[str]) -> str:
    return t["list_separator"].join(items)


def _gate_names(t: Mapping[str, str], failed: Sequence[str]) -> list[str] | None:
    """RC-2072: names in Q1, Q2, V1-V8 order, each distinct name once."""
    if any(f"gate_{k}" not in t for k in failed):
        return None
    ordered = [k for k in GATE_NAME_ORDER if k in failed]
    ordered += [k for k in failed if k not in GATE_NAME_ORDER]
    return list(dict.fromkeys(t[f"gate_{k}"] for k in ordered))


def _is_pending(si: SummaryInputs) -> bool:
    """Branches that still have no approved wording render only ``pending``.

    The worse-side symbol guard has no reason sentence in final text 3 or in
    RC-2070..2072; a run without any eligible symbol has no category at all.
    """
    if si.withheld is not None and si.withheld.startswith("direction_reversed"):
        return False
    if si.category is None:
        return True
    return "guard_worse_symmetric" in si.reasons


def render_summary(si: SummaryInputs, template: Mapping[str, str] | None = None) -> str:
    """Render ``summary.md`` for one result (only template text, numbers filled in)."""
    t = template if template is not None else load_template()
    mark = t["provisional_mark"] if si.provisional else ""
    if si.failed_gates:
        names = _gate_names(t, si.failed_gates)
        if names is None:
            return _checked(t["pending"])
        return _checked(mark + t["gate_failed"].format(failed=_sep(t, names)))
    if si.withheld is not None and si.withheld.startswith("direction_reversed"):
        return _checked(t["direction_reversed_withheld"])
    if _is_pending(si):
        return _checked(t["pending"])
    head = mark + t["head"].format(
        symbols_periods=_sep(
            t,
            [t["symbol_period"].format(symbol=s, first=f, last=last) for s, f, last in si.symbols],
        ),
        pooled_clause=t["pooled_clause"].format(n=si.pooled_n) if si.pooled_n > 1 else "",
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
    return _checked("\n\n".join([head, body, _tail(si, t)]))


def _numbers(si: SummaryInputs) -> dict[str, str]:
    pt1, lo1, hi1 = si.p1["lag1"]
    pt2, lo2, hi2 = si.p1["lag2"]
    lo1s, hi1s = fmt_interval(lo1, hi1, si.delta_pp)
    lo2s, hi2s = fmt_interval(lo2, hi2, si.delta_pp)
    return {
        "pt1": signed(pt1),
        "pt2": signed(pt2),
        "abs_pt1": f"{abs(pt1):.2f}",
        "abs_pt2": f"{abs(pt2):.2f}",
        "lo1": lo1s,
        "hi1": hi1s,
        "lo2": lo2s,
        "hi2": hi2s,
    }


def _category_sentence(si: SummaryInputs, t: Mapping[str, str]) -> str:
    cat = si.category
    if cat == "identical_cards":
        return t["category_identical_cards"]
    if cat == "identical_positions":
        return t["category_identical_positions"].format(d=si.days_differ)
    n = _numbers(si)
    names = _sep(t, [s for s, _f, _l in si.symbols])
    period = f"{min(f for _s, f, _l in si.symbols)}～{max(last for _s, _f, last in si.symbols)}"
    if cat == "equivalent":
        return t["category_equivalent"].format(**n)
    if cat == "undetermined":
        rs = []
        if any(r.startswith("sparse_divergence_episodes") for r in si.reasons):
            # RC-2070: reason four always comes first.
            rs.append(
                t["reason4"].format(
                    n1=si.episodes["lag1"],
                    n2=si.episodes["lag2"],
                    multi=t["reason4_multi"].format(n=si.pooled_n) if si.pooled_n > 1 else "",
                )
            )
        if "reason1_interval_spans_0_and_beyond_delta" in si.reasons:
            rs.append(t["reason1"])
        if "reason2_lags_disagree" in si.reasons:
            rs.append(t["reason2"])
        if "reason3_symbol_guard_improve" in si.reasons:
            rs.append(t["reason3"].format(symbols=_sep(t, si.guard_symbols)))
        return t["category_undetermined"].format(reasons=t["reason_separator"].join(rs), **n)
    if cat in {"improve", "improve_small"}:
        return t["category_improve"].format(
            symbols=names,
            period=period,
            small_clause=t["improve_small_clause"] if cat == "improve_small" else "",
            s1_clause=t["s1_negative_clause"] if si.s1_negative else "",
            **n,
        )
    if cat == "worse":
        return t["category_worse"].format(symbols=names, period=period, **n)
    raise ValueError(f"no sentence for category {cat!r}")


def _tail(si: SummaryInputs, t: Mapping[str, str]) -> str:
    c = si.comparison
    triggered = [e for e in si.endpoints if e[1] is not None]
    if triggered:
        state = "sharp_drop" if any(e[1] == "sharp_drop" for e in triggered) else "sharp_rise"
        readings = [
            t["endpoint_reading"].format(r60=pct_number(r60), dd120=pct_number(dd120))
            for _s, _st, r60, dd120 in si.endpoints
        ]
        if len(si.endpoints) > 1:
            readings = [
                t["endpoint_reading_symbol"].format(symbol=e[0], reading=r)
                for e, r in zip(si.endpoints, readings, strict=True)
            ]
        endpoint = t["endpoint_triggered"].format(
            state=t["endpoint_sharp_drop" if state == "sharp_drop" else "endpoint_sharp_rise"],
            reading=t["reason_separator"].join(readings),
        )
    else:
        endpoint = t["endpoint_generic"]
    short = si.post_freeze_days is None or si.post_freeze_days < si.post_freeze_min
    return t["tail"].format(
        a_lag1_cagr=pct(c["A"]["lag1"][0]),
        a_lag1_mdd=pct(c["A"]["lag1"][1]),
        a_lag2_cagr=pct(c["A"]["lag2"][0]),
        a_lag2_mdd=pct(c["A"]["lag2"][1]),
        b_lag1_cagr=pct(c["B"]["lag1"][0]),
        b_lag1_mdd=pct(c["B"]["lag1"][1]),
        b_lag2_cagr=pct(c["B"]["lag2"][0]),
        b_lag2_mdd=pct(c["B"]["lag2"][1]),
        bh_tr_cagr=pct(c["bh"]["tr"][0]),
        bh_tr_mdd=pct(c["bh"]["tr"][1]),
        bh_price_cagr=pct(c["bh"]["price"][0]),
        bh_price_mdd=pct(c["bh"]["price"][1]),
        bh_uncertain=t["bh_uncertain"] if si.bh_uncertain else "",
        a_slip_lag1=pct(si.slip10["A"]["lag1"]),
        a_slip_lag2=pct(si.slip10["A"]["lag2"]),
        b_slip_lag1=pct(si.slip10["B"]["lag1"]),
        b_slip_lag2=pct(si.slip10["B"]["lag2"]),
        days_differ=si.days_differ,
        nonoverlap_n=si.nonoverlap_n,
        end=si.end,
        endpoint=endpoint,
        post_freeze=t["post_freeze_short"].format(n=si.post_freeze_days or 0) if short else "",
        phase0=t["phase0"].format(years=years_text(si.years)) if si.phase == 0 else "",
    )


def banned_hits(text: str) -> list[str]:
    return [w for w in BANNED if w in text]


def _checked(text: str) -> str:
    hits = banned_hits(text)
    if hits:
        raise BannedWording(f"banned wording in summary: {hits}")
    return text + "\n"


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
    )
    if failed or si.category is None:
        return si
    syms = list(result["pooled"]["symbols"])
    per = result["per_symbol"]
    si.symbols = [(s, per[s]["A"]["first_card"], per[s]["A"]["last_card"]) for s in syms]
    si.pooled_n = len(syms)
    si.unrestorable = sum(
        1
        for s in syms
        for x in per[s]["corporate_actions"]
        if x["kind"] == "div" and not x["usable"]
    )
    pooled = result["pooled"]["P1"]
    si.p1 = {
        k: (pooled[k]["point_pp_per_year"], *pooled[k]["ci95_envelope"]) for k in ("lag1", "lag2")
    }
    si.episodes = {k: int(pooled[k]["divergence_episodes"]) for k in ("lag1", "lag2")}
    first = per[syms[0]]
    fa, fb, bh = first["A"]["follow_card"], first["B"]["follow_card"], first["buy_and_hold"]

    def cm(blk: Mapping[str, Any]) -> tuple[float, float]:
        return (float(blk["cagr"]), float(blk["max_drawdown"]))

    si.comparison = {
        "A": {k: cm(fa[k]["slip0"]["tr"]) for k in ("lag1", "lag2")},
        "B": {k: cm(fb[k]["slip0"]["tr"]) for k in ("lag1", "lag2")},
        "bh": {"tr": cm(bh["tr"]), "price": cm(bh["price"])},
    }
    si.slip10 = {
        "A": {k: float(fa[k]["slip10"]["tr"]["cagr"]) for k in ("lag1", "lag2")},
        "B": {k: float(fb[k]["slip10"]["tr"]["cagr"]) for k in ("lag1", "lag2")},
    }
    bh_cagr = bh["tr"]["cagr"]
    si.bh_uncertain = any(
        (fv["lag1"]["slip0"]["tr"]["cagr"] > bh_cagr)
        != (fv["lag2"]["slip0"]["tr"]["cagr"] > bh_cagr)
        for fv in (fa, fb)
    )
    si.days_differ = sum(per[s]["disagreement"]["days_differ"] for s in syms)
    si.nonoverlap_n = sum(per[s]["disagreement"]["nonoverlap_n_h20"] for s in syms)
    si.end = max(per[s]["span"][1] for s in syms)
    si.endpoints = [
        (s, per[s]["endpoint"]["triggered"], per[s]["endpoint"]["r60"], per[s]["endpoint"]["dd120"])
        for s in syms
    ]
    si.post_freeze_days = min(per[s]["post_freeze_trading_days"] for s in syms)
    a0 = first["A"]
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
