"""CLI entry point of the replay evaluation tool (spec 3.3, constraints C4-C7, R1-R4).

Run from ``apps/stock-desk/backend`` (C4: ``-m``, not ``-I path/run.py``)::

    uv run python -m scripts.replay_eval.run \\
      --target advice_card --raw-dir <raw> --symbols 0050 \\
      --start 2016-01-01 --end 2026-12-15 \\
      --variant-a scripts/replay_eval/variants/advice_1.1.0_nodiv.yaml \\
      --variant-b scripts/replay_eval/variants/advice_1.1.0_div_asof.yaml \\
      --factor-source mkt_approx --costs scripts/replay_eval/config/costs.yaml \\
      --prereg "<spec.md>#2.6" --out-dir <new empty dir outside apps/>

Exit codes: 0 = done, all gates passed; 2 = a gate failed (``result.json`` still
holds the gates and reasons) or RC-130 module check failed; 1 = program error;
3 = precondition refused (``product_ref`` other than HEAD, dirty backend tree,
bad ``--out-dir``, official factors without a well-formed
``--official-provenance`` record; nothing is written).

Official factors (``--factor-source official`` / ``both``) need the RC-2128
provenance record (``provenance.py``): check (a) failing for a symbol makes its
official data unusable (the existing ``official_factors_unusable`` exclusion);
check (e) failing is gate ``RC2128`` and voids the run.

Preconditions (first version, tech-architect R1/R2): every variant's
``product_ref`` must resolve to HEAD, and ``git status --porcelain`` of the
backend must be empty (the tool's own files included). The guards against
``.env*`` / ``*.db`` / the 3/5-day rule files are installed before ``app`` is
imported. Nothing here touches the network.

This module never imports ``app`` directly; the replay modules do.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import platform
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from scripts.replay_eval import guard, provenance, stats
from scripts.replay_eval.variants import Variant, VariantError, check_pair, parse_variant

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_GATE_FAILED = 2
EXIT_REFUSED = 3
GATE_ORDER = ("Q1", "Q2", "V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8")
PACKAGE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = PACKAGE_DIR.parents[1]
TARGETS = ("advice_card",)
#: Targets named in spec 1.2 but deferred from the first version (spec 3.5 item 7).
DEFERRED_TARGETS = ("m1_switch", "backtest_page")


class Refused(RuntimeError):
    """A precondition failed; exit code 3."""


class NoCards(RuntimeError):
    """A symbol has no decision day with a full observation window (exit code 1)."""


# --------------------------------------------------------------------------- config
@dataclass
class RunConfig:
    """Fully resolved inputs of one run (``execute`` needs nothing else)."""

    raw_dir: Path
    out_dir: Path
    symbols: list[str]
    start: pd.Timestamp | None
    end: pd.Timestamp | None
    variant_a: Variant
    variant_b: Variant | None
    factor_source: str
    official_events: Path | None
    pinned_factors: Path | None
    costs: dict[str, Any]
    params: Any
    prereg: dict[str, Any]
    product_sha: str
    tool_commit: str
    freeze_dates: dict[str, pd.Timestamp]
    phase: int | None = None
    v5_reference: Path | None = None
    v5_expected: int | None = None
    v5_spec_ref: str | None = None
    v5_files_changed: list[str] | None = None
    review: dict[str, Any] = field(
        default_factory=lambda: {"reviewed": False, "rerun": False, "reviewers": 0}
    )
    direction_reversed_checked: bool = False
    #: RC-2128 provenance record of the official table (official / both only).
    official_provenance: Path | None = None
    today: pd.Timestamp = field(default_factory=lambda: pd.Timestamp(date.today()))


def git(*args: str, cwd: Path = BACKEND_DIR) -> str:
    """Run git with an argument list (never a shell)."""
    done = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def resolve_commit(ref: str, cwd: Path = BACKEND_DIR) -> str:
    if ref.startswith("-"):
        raise Refused(f"ref {ref!r} must not start with '-'")
    try:
        return git("rev-parse", "--verify", f"{ref}^{{commit}}", cwd=cwd)
    except subprocess.CalledProcessError as exc:
        raise Refused(f"cannot resolve product_ref {ref!r}") from exc


def check_clean_head(variants: Sequence[Variant], cwd: Path = BACKEND_DIR) -> str:
    """R1 / R2: every ``product_ref`` is HEAD and the backend tree is clean."""
    head = resolve_commit("HEAD", cwd)
    for v in variants:
        sha = resolve_commit(v.product_ref, cwd)
        if sha != head:
            raise Refused(
                f"variant {v.name}: product_ref {v.product_ref} ({sha[:12]}) is not HEAD "
                f"({head[:12]}); cross-version runs are not supported in this version"
            )
    dirty = git("status", "--porcelain", "--", ".", cwd=cwd)
    if dirty:
        raise Refused("apps/stock-desk/backend has uncommitted changes:\n" + dirty)
    return head


#: The repository's ``apps/`` directory (C6 forbids writing results below it).
APPS_DIR = BACKEND_DIR.parents[1]


def check_out_dir(out_dir: Path, apps_dir: Path = APPS_DIR) -> None:
    """C6: never under the repository's ``apps/``, never an existing non-empty directory."""
    resolved = out_dir.resolve()
    if resolved == apps_dir or apps_dir in resolved.parents:
        raise Refused(f"--out-dir must not be under apps/: {resolved}")
    if resolved.exists() and (not resolved.is_dir() or any(resolved.iterdir())):
        raise Refused(f"--out-dir exists and is not an empty directory: {resolved}")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prereg_info(spec: str, cwd: Path = BACKEND_DIR) -> dict[str, Any]:
    """R3: the pre-registration's file hash and the commit that last changed it."""
    path_part, _, section = spec.partition("#")
    candidates = [Path(path_part)]
    if not Path(path_part).is_absolute():
        top = Path(git("rev-parse", "--show-toplevel", cwd=cwd))
        candidates = [Path.cwd() / path_part, top / path_part]
    path = next((c for c in candidates if c.is_file()), None)
    if path is None:
        raise Refused(f"--prereg file not found: {path_part}")
    log = git("log", "-1", "--format=%H %cI", "--", str(path.resolve()), cwd=cwd).split()
    return {
        "spec": spec,
        "path": path_part,
        "section": section,
        "sha256": sha256_file(path),
        "last_commit": log[0] if log else None,
        "last_commit_time": log[1] if len(log) > 1 else None,
        "uncommitted_changes": bool(
            git("status", "--porcelain", "--", str(path.resolve()), cwd=cwd)
        ),
    }


def freeze_date(rules_path: Path, cwd: Path = BACKEND_DIR) -> pd.Timestamp:
    """Spec 1.4.4: the commit date of the last change to the variant's rule file."""
    out = git("log", "-1", "--format=%cs", "--", str(rules_path), cwd=cwd)
    if not out:
        raise Refused(f"rule file {rules_path} has no commit history")
    return pd.Timestamp(out)


def load_costs(path: Path) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise Refused(f"{path.name}: must be a mapping")
    for key in ("fee", "tax_etf", "tax_stock"):
        item = doc.get(key)
        if not isinstance(item, dict) or not {"value", "source", "verified_on"} <= set(item):
            raise Refused(f"{path.name}: {key} needs value, source and verified_on")
    return doc


def costs_verified(costs: dict[str, Any]) -> bool:
    return all(costs[k]["verified_on"] for k in ("fee", "tax_etf", "tax_stock"))


def symbol_params(p: Any, symbol: str, costs: dict[str, Any]) -> Any:
    """``p`` with the fee and the symbol's tax taken from ``costs.yaml`` (qa M1)."""
    return dataclasses.replace(p, fee=float(costs["fee"]["value"]), tax=tax_for(symbol, costs))


def tax_for(symbol: str, costs: dict[str, Any]) -> float:
    """ETFs (``00xx``) and the index pay the ETF tax; other symbols the stock tax."""
    key = "tax_etf" if symbol.startswith("00") or symbol == "TAIEX" else "tax_stock"
    return float(costs[key]["value"])


# --------------------------------------------------------------------------- pipeline
def _gate_block(per_symbol: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
    blocks = {s: g[key] for s, g in per_symbol.items() if key in g}
    if len(blocks) == 1:
        return next(iter(blocks.values()))
    return {"per_symbol": blocks, "passed": all(b["passed"] for b in blocks.values())}


def execute(cfg: RunConfig) -> tuple[int, dict[str, Any]]:
    """Run the whole evaluation; returns ``(exit code, result document)``."""
    from scripts.replay_eval import checks, compare, factors, report, twse_raw
    from scripts.replay_eval import replay_advice as ra
    from scripts.replay_eval.paths import index_from_returns, return_series

    t_start = time.time()
    p: compare.Params = dataclasses.replace(cfg.params, fee=float(cfg.costs["fee"]["value"]))
    out = cfg.out_dir
    out.mkdir(parents=True, exist_ok=True)
    as_of = datetime(cfg.today.year, cfg.today.month, cfg.today.day, tzinfo=UTC)
    official = factors.load_official_events(cfg.official_events) if cfg.official_events else None
    pinned = factors.load_pinned(cfg.pinned_factors) if cfg.pinned_factors else None
    main_source: factors.FactorSource = (
        "mkt_approx" if cfg.factor_source == "mkt_approx" else "official"
    )
    two = cfg.variant_b is not None
    ruleset_a = ra.load_ruleset(cfg.variant_a.rules_file)
    ruleset_b = ra.load_ruleset(cfg.variant_b.rules_file) if cfg.variant_b else None
    spec_a = ra.ReplaySpec("A", cfg.variant_a.kinds, cfg.variant_a.split_volume, None, ruleset_a)
    specs: list[ra.ReplaySpec] = [spec_a]
    if cfg.variant_b is not None:
        specs.append(
            ra.ReplaySpec(
                "B",
                cfg.variant_b.kinds,
                cfg.variant_b.split_volume,
                "A" if cfg.variant_b.cap4_atr == "raw_path" else None,
                ruleset_b,
            )
        )
    main_specs = tuple(specs)
    names = tuple(s.name for s in main_specs)
    extra_specs: list[ra.ReplaySpec] = []
    if cfg.variant_a.split_adjust:
        extra_specs.append(
            ra.ReplaySpec("A_nosplit", cfg.variant_a.kinds - {"split"}, False, None, ruleset_a)
        )
    if two and cfg.factor_source == "both":
        b = main_specs[1]
        extra_specs.append(dataclasses.replace(b, name="B_approx", events_key="approx"))
    all_specs = main_specs + tuple(extra_specs)
    v8_specs = main_specs
    # RC-2128 (a) / (e): verified once per run, before any symbol is replayed
    prov_doc = (
        provenance.verify(cfg.official_provenance, cfg.official_events, cfg.symbols)
        if main_source == "official"
        else None
    )
    if two and main_source == "official":
        v8_specs = (main_specs[0], dataclasses.replace(main_specs[1], events_key="approx"))

    tx_all_raw, tx_dups = twse_raw.load_taiex(cfg.raw_dir)
    tx_all = twse_raw.restrict(tx_all_raw, cfg.start, cfg.end)
    tx = twse_raw.longest_contiguous(tx_all)
    q_tx = twse_raw.quality(tx, ("open", "high", "low", "close"), tx_dups, cfg.today)

    sym_gates: dict[str, dict[str, Any]] = {}
    sym_state: dict[str, dict[str, Any]] = {}
    for sym in cfg.symbols:
        sp = symbol_params(p, sym, cfg.costs)
        rp = ra.Replayer(sym, as_of=as_of, factor_source=main_source, official=official)
        if sym == "TAIEX":
            st_raw, dups = twse_raw.taiex_as_stock(tx_all), tx_dups
        else:
            st_loaded, dups = twse_raw.load_stock(cfg.raw_dir, sym)
            st_raw = twse_raw.restrict(st_loaded, cfg.start, cfg.end)
        full = rp.run(st_raw, tx, all_specs)
        if len(full.cards["A"]) == 0:
            # qa N5 / RC-2111: say so instead of failing somewhere downstream
            raise NoCards(
                f"{sym}: no decision day has a full observation window "
                f"({rp.lookback} calendar days) in the selected data"
            )
        st, events = full.st, full.events
        print(sym, "replay done", len(full.cards["A"]), "cards", flush=True)
        g: dict[str, Any] = {}
        q_st = twse_raw.quality(st, ("open", "high", "low", "close"), dups, cfg.today)
        g["Q1"] = checks.gate_q1(q_st, q_tx)
        off_check = (
            factors.verify_official(st, events, official or [], sym)
            if main_source == "official"
            else None
        )
        if off_check is not None and prov_doc is not None:
            # RC-2128 item 3: (a) failing makes the symbol's official data unusable
            a_sym = prov_doc["a_symbols"][sym]
            off_check["usable_b_to_d"] = off_check["usable"]
            off_check["raw_files_a"] = a_sym
            off_check["usable"] = bool(off_check["usable"] and a_sym["passed"])
        g["Q2"] = checks.gate_q2(events, st, pinned, off_check)
        g["V1"] = checks.gate_v1(full.v1_checked)
        card_days = list(full.cards["A"].index)
        rng = np.random.default_rng(p.seed)
        g["V2"] = checks.gate_v2(rp, st_raw, tx_all, main_specs, full, rng, p.v2_samples, names)
        g["V3"] = checks.gate_v3(rp, st_raw, tx_all, main_specs, full, rng, p.v3_cutoffs, names)
        note = (
            "approximate factors used as the event set (no verified official factors yet)"
            if main_source == "mkt_approx"
            else "official factors used as the event set"
        )
        g["V6"] = checks.gate_v6(rp, st, events, card_days, rng, p.v6_samples, note)
        if not checks.product_constants_match():
            g["V6"]["passed"] = False
            g["V6"]["error"] = "factor band in factors.py differs from app.dividends.models"
        if two:
            g["V7"] = checks.gate_v7(full.cards["A"], full.cards["B"])
            g["V8"] = checks.gate_v8(rp, st_raw, tx_all, v8_specs, events, card_days)
        print(sym, "gates V2-V8 done", flush=True)
        ret_tr = return_series(st, events, {"div", "split"})
        ret_px = return_series(st, events, {"split"})
        strat, series = compare.strategies(
            {s.name: full.cards[s.name] for s in all_specs}, {"tr": ret_tr, "price": ret_px}, sp
        )
        g["V4"] = checks.gate_v4(strat, names)
        sym_gates[sym] = g
        fac = report.factor_frame([e.table_row() for e in events])
        report.write_factors(out, sym, fac)
        sym_state[sym] = {
            "rp": rp,
            "full": full,
            "st": st,
            "events": events,
            "strat": strat,
            "series": series,
            "ret_tr": ret_tr,
            "ret_px": ret_px,
            "fac": fac,
            "params": sp,
        }

    # V5 regression anchor (once; TAIEX as an instrument, variant A at HEAD)
    v5_cards = None
    if cfg.v5_reference is not None:
        rp5 = ra.Replayer("TAIEX", as_of=as_of, factor_source="mkt_approx")
        tx5 = twse_raw.longest_contiguous(tx_all_raw)
        r5 = rp5.run(twse_raw.taiex_as_stock(tx5), tx5, (spec_a,))
        v5_cards = r5.cards["A"]
        report.write_cards(out, "TAIEX", "A_v5", v5_cards)
    v5 = checks.gate_v5(
        v5_cards,
        cfg.v5_reference,
        cfg.v5_expected,
        cfg.product_sha,
        cfg.v5_spec_ref,
        cfg.v5_files_changed,
    )
    gates: dict[str, Any] = {}
    for key in GATE_ORDER:
        if key == "V5":
            gates["V5"] = v5
        elif any(key in g for g in sym_gates.values()):
            gates[key] = _gate_block(sym_gates, key)
    if prov_doc is not None:  # RC-2128 item 3: (e) failing voids the whole run
        gates["RC2128"] = prov_doc["e_parser_review"]
    gates["all_passed"] = all(gates[k]["passed"] for k in gates if k != "all_passed")
    failed = [k for k in gates if k != "all_passed" and not gates[k]["passed"]]

    provisional = main_source != "official" or cfg.phase == 0
    status = "provisional_descriptive" if provisional else "formal"
    if cfg.phase is not None:
        status += f"_phase{cfg.phase}"
    manifest = build_manifest(cfg, sym_state, t_start)
    result: dict[str, Any] = {
        "schema_version": "1",
        "prereg": cfg.prereg["spec"],
        "status": status,
        "target": "advice_card",
        "gates": gates,
        "manifest": manifest,
    }
    if prov_doc is not None:
        result["official_provenance"] = prov_doc
    run_info = {
        **cfg.review,
        "fee_verified": costs_verified(cfg.costs),
        "factor_official": main_source == "official",
        "delta_pp": p.delta_pp,
        "post_freeze_min": p.post_freeze_n_min,
        "min_episodes": p.min_episodes,
        "min_card_span_days": p.min_card_span_days,
        "factor_source": main_source,
    }
    if not gates["all_passed"] or not two:
        verdict_inputs = compare.VerdictInputs(
            gates_passed=bool(gates["all_passed"]),
            failed_gates=failed,
            provisional=provisional,
            phase=cfg.phase,
            lag_classes={},
            identical_cards=False,
            direction_reversed=False,
            direction_reversed_checked=False,
            delta_identically_zero=False,
            min_episodes_found=0,
            points_by_symbol={},
            s1_point=None,
        )
        result["verdict"] = compare.decide(verdict_inputs, p)
        if not two and gates["all_passed"]:
            result["verdict"]["withheld"] = "single variant: no comparison, no category"
            result["per_symbol"] = {
                s: single_variant_report(s, st_, cfg, compare) for s, st_ in sym_state.items()
            }
            result["pooled"] = {"symbols": list(cfg.symbols)}
        return finish(cfg, result, manifest, run_info, sym_state, t_start, report)

    per_symbol: dict[str, Any] = {}
    deltas: dict[str, dict[int, pd.Series]] = {}
    for sym, s in sym_state.items():
        sp = s["params"]
        c_a, c_b = s["full"].cards["A"], s["full"].cards["B"]
        series, strat, st, events = s["series"], s["strat"], s["st"], s["events"]
        p1 = compare.p1(series, sp)
        print(sym, "P1 done", flush=True)
        tr_idx = index_from_returns(s["ret_tr"])
        px_idx = index_from_returns(s["ret_px"])
        s3 = compare.disagreement(c_a, c_b, tr_idx, sp)
        s4 = compare.mechanism(c_a, c_b, events, st, sp)
        s1 = compare.discrimination(c_a, c_b, tr_idx, sp)
        print(sym, "S1 done", flush=True)
        first_lag = sp.lags[0]
        bh_tr_ret = s["ret_tr"].reindex(series[("A", first_lag, 0.0, "tr")][0].index)
        bh_px_ret = s["ret_px"].reindex(bh_tr_ret.index)
        mid = c_a.index[len(c_a) // 2]
        per_v = {
            v: compare.per_variant(
                v,
                s["full"].cards[v],
                series,
                strat,
                tr_idx,
                px_idx,
                bh_tr_ret,
                cfg.freeze_dates[v],
                mid,
                sp,
            )
            for v in ("A", "B")
        }
        print(sym, "per-variant done", flush=True)
        bh = {
            "tr": stats.metrics(bh_tr_ret.dropna()),
            "price": stats.metrics(bh_px_ret.dropna()),
            "note": "Buy & Hold not charged costs",
        }
        entry: dict[str, Any] = {
            "span": [str(st["date"].iloc[0].date()), str(st["date"].iloc[-1].date())],
            "span_rows": int(len(st)),
            "corporate_actions": s["fac"].to_dict("records"),
            "A": per_v["A"],
            "B": per_v["B"],
            "buy_and_hold": bh,
            "diff_B_minus_A": {"P1": p1, "S1": s1},
            "disagreement": s3,
            "mechanism_S4": s4,
        }
        if "A_nosplit" in s["full"].cards:
            c_n = s["full"].cards["A_nosplit"]
            app_: dict[str, Any] = {
                "days_differ_A_vs_A_nosplit": int((c_a["action"] != c_n["action"]).sum())
            }
            for lag in sp.lags:
                s_a, _ = series[("A", lag, 0.0, "tr")]
                s_n, _ = series[("A_nosplit", lag, 0.0, "tr")]
                app_[f"lag{lag}_point_pp_per_year_A_minus_A_nosplit"] = float(
                    (s_a - s_n).mean() * compare.PP_PER_YEAR
                )
            entry["appendix_split_effect"] = app_
        if "B_approx" in s["full"].cards:
            entry["sensitivity_S6"] = {
                f"lag{lag}_point_pp_per_year_B_approx_minus_B": float(
                    (
                        series[("B_approx", lag, 0.0, "tr")][0] - series[("B", lag, 0.0, "tr")][0]
                    ).mean()
                    * compare.PP_PER_YEAR
                )
                for lag in sp.lags
            }
        entry["endpoint"] = compare.endpoint(tr_idx, bh_tr_ret, p1)
        entry["post_freeze_trading_days"] = per_v["A"]["segments"]["post_freeze"]["trading_days"]
        if main_source == "official":
            entry["official_factors_usable"] = bool(
                sym_gates[sym]["Q2"].get("official_check", {}).get("usable", False)
            )
        per_symbol[sym] = entry
        deltas[sym] = {lag: compare.delta_series(series, lag) for lag in sp.lags}
        report.write_cards(out, sym, "A", c_a)
        report.write_cards(out, sym, "B", c_b)

    # RC-2120 / RC-2126: the two facts behind an exclusion, recorded per symbol.
    exclusion: dict[str, list[str]] = {}
    for name in cfg.symbols:
        span = compare.card_span_days(
            per_symbol[name]["A"]["first_card"], per_symbol[name]["A"]["last_card"]
        )
        reasons = []
        if span < p.min_card_span_days:
            reasons.append("card_span_below_minimum")
        if main_source == "official" and not per_symbol[name].get("official_factors_usable", False):
            reasons.append("official_factors_unusable")
        if reasons:
            exclusion[name] = reasons
            per_symbol[name]["exclusion"] = {
                "reasons": reasons,
                "note": (
                    "descriptive only, not part of the verdict"
                    + (
                        "; not results under official factors (the official ex-dividend "
                        "data did not pass the pre-registered checks)"
                        if "official_factors_unusable" in reasons
                        else ""
                    )
                ),
            }
    eligible = [name for name in cfg.symbols if name not in exclusion]
    if eligible:
        pooled = compare.pooled_p1(
            {s: deltas[s] for s in eligible},
            {s: per_symbol[s]["diff_B_minus_A"]["P1"] for s in cfg.symbols},
            p,
        )
    else:  # qa N2 / RC-2127: nothing is pooled from excluded symbols
        pooled = {
            "symbols": [],
            "P1": None,
            "note": "no eligible symbol: no pooled P1 is computed",
        }
    pooled["eligible_symbols"] = eligible
    pooled["descriptive_only_symbols"] = [s for s in cfg.symbols if s not in eligible]
    pooled["exclusion_reasons"] = exclusion
    pooled_p1_doc: dict[str, Any] = pooled["P1"] or {}
    s1_points = [
        per_symbol[s]["diff_B_minus_A"]["S1"]["h20"]["mean_diff"][f"block{p.blocks[0]}"][0]
        for s in eligible
        if "h20" in per_symbol[s]["diff_B_minus_A"]["S1"]
    ]
    vi = compare.VerdictInputs(
        gates_passed=True,
        failed_gates=[],
        provisional=provisional,
        phase=cfg.phase,
        lag_classes={k: v["class_envelope"] for k, v in pooled_p1_doc.items()},
        identical_cards=all(per_symbol[s]["disagreement"]["days_differ"] == 0 for s in eligible),
        direction_reversed=any(
            per_symbol[s]["mechanism_S4"]["direction_reversed"] for s in eligible
        ),
        direction_reversed_checked=cfg.direction_reversed_checked,
        delta_identically_zero=all(
            per_symbol[s]["diff_B_minus_A"]["P1"][f"lag{lag}"]["delta_identically_zero"]
            for s in eligible
            for lag in p.lags
        ),
        min_episodes_found=min(
            (
                sum(
                    per_symbol[s]["diff_B_minus_A"]["P1"][f"lag{lag}"]["divergence_episodes"]
                    for s in eligible
                )
                for lag in p.lags
            ),
            default=0,
        ),
        points_by_symbol={
            s: {
                f"lag{lag}": per_symbol[s]["diff_B_minus_A"]["P1"][f"lag{lag}"]["point_pp_per_year"]
                for lag in p.lags
            }
            for s in eligible
        },
        s1_point=float(np.mean(s1_points)) if s1_points else None,
        eligible_symbols=eligible,
        insufficient_sample=any("insufficient_sample" in v for v in pooled_p1_doc.values()),
    )
    result["variants"] = {
        "A": cfg.variant_a.describe(
            cfg.product_sha, rules_label(cfg.variant_a, ruleset_a, ra), cfg.factor_source
        ),
        "B": cfg.variant_b.describe(
            cfg.product_sha, rules_label(cfg.variant_b, ruleset_b, ra), main_source
        )
        if cfg.variant_b
        else None,
    }
    result["per_symbol"] = per_symbol
    result["pooled"] = pooled
    result["verdict"] = compare.decide(vi, p)
    return finish(cfg, result, manifest, run_info, sym_state, t_start, report)


def rules_label(variant: Variant, ruleset: Any, ra: Any) -> str:
    name = variant.rules_file.name if variant.rules_file else "default.yaml"
    return f"{name} {ra.ruleset_version(ruleset)}"


def single_variant_report(
    sym: str, s: dict[str, Any], cfg: RunConfig, compare: Any
) -> dict[str, Any]:
    """Spec 3.3: only ``--variant-a`` -> one version's report, no diff, no category."""
    from scripts.replay_eval.paths import index_from_returns

    sp = s["params"]
    st, series = s["st"], s["series"]
    c_a = s["full"].cards["A"]
    tr_idx, px_idx = index_from_returns(s["ret_tr"]), index_from_returns(s["ret_px"])
    bh_tr_ret = s["ret_tr"].reindex(series[("A", sp.lags[0], 0.0, "tr")][0].index)
    mid = c_a.index[len(c_a) // 2]
    return {
        "span": [str(st["date"].iloc[0].date()), str(st["date"].iloc[-1].date())],
        "corporate_actions": s["fac"].to_dict("records"),
        "A": compare.per_variant(
            "A", c_a, series, s["strat"], tr_idx, px_idx, bh_tr_ret, cfg.freeze_dates["A"], mid, sp
        ),
        "buy_and_hold": {
            "tr": stats.metrics(bh_tr_ret.dropna()),
            "price": stats.metrics(s["ret_px"].reindex(bh_tr_ret.index).dropna()),
            "note": "Buy & Hold not charged costs",
        },
    }


def finish(
    cfg: RunConfig,
    result: dict[str, Any],
    manifest: dict[str, Any],
    run_info: dict[str, Any],
    sym_state: dict[str, dict[str, Any]],
    t_start: float,
    report: Any,
) -> tuple[int, dict[str, Any]]:
    """Write every output file; return the exit code.

    RC-130 is a gate (qa M2): when a forbidden module was loaded, the result is
    voided exactly like any other failed gate -- no category, no per-symbol
    figures, no card files -- before anything is written.
    """
    manifest["runtime_seconds"] = round(time.time() - t_start, 1)
    leaked = guard.forbidden_modules_loaded()
    manifest["rc130_forbidden_modules_loaded"] = leaked
    gates = result["gates"]
    gates.pop("all_passed", None)
    gates["RC130"] = {
        "forbidden_modules_loaded": leaked,
        "rule": "no app.forecast / app.outlook module may be loaded by the run",
        "passed": not leaked,
    }
    gates["all_passed"] = all(g["passed"] for k, g in gates.items() if k != "all_passed")
    failed = [k for k in gates if k != "all_passed" and not gates[k]["passed"]]
    if failed:
        result["void"] = True
    if leaked:
        verdict = result.get("verdict", {})
        result["verdict"] = {
            "provisional": verdict.get("provisional", True),
            "descriptive_only": verdict.get("descriptive_only", True),
            **({"phase": verdict["phase"]} if "phase" in verdict else {}),
            "category": None,
            "void": True,
            "failed_gates": failed,
        }
        result.pop("per_symbol", None)
        result.pop("pooled", None)
        for sym in cfg.symbols:
            for v in ("A", "B"):
                (cfg.out_dir / f"cards_{sym}_{v}.csv").unlink(missing_ok=True)
    report.write_json(cfg.out_dir / "result.json", result)
    report.write_json(cfg.out_dir / "manifest.json", manifest)
    if cfg.variant_b is None:
        text = report.load_template()["pending"] + "\n"
    else:
        text = report.render_summary(report.summary_inputs(result, run_info))
    (cfg.out_dir / "summary.md").write_text(text, encoding="utf-8")
    if failed:
        print("GATES FAILED", failed)
        return EXIT_GATE_FAILED, result
    print("DONE", result["verdict"].get("category"), manifest["runtime_seconds"], "s")
    return EXIT_OK, result


def build_manifest(
    cfg: RunConfig, sym_state: dict[str, dict[str, Any]], t_start: float
) -> dict[str, Any]:
    """Spec 1.4.5 plus R1 / R3 / R4."""
    from scripts.replay_eval import report, twse_raw

    tool_files = sorted(
        p for p in PACKAGE_DIR.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    )
    raw = twse_raw.raw_files(cfg.raw_dir, [s for s in cfg.symbols])
    return {
        "tool": "scripts/replay_eval (apps/stock-desk/backend)",
        "tool_commit": cfg.tool_commit,
        "tool_files_sha256": {str(p.relative_to(PACKAGE_DIR)): sha256_file(p) for p in tool_files},
        "product_ref": cfg.product_sha,
        "product_app_files_changed_since_v5_ref": cfg.v5_files_changed,
        "v5_product_ref": cfg.v5_spec_ref,
        "variant_files": {
            "A": {"path": str(cfg.variant_a.source_path), "text": cfg.variant_a.source_text},
            "B": (
                {"path": str(cfg.variant_b.source_path), "text": cfg.variant_b.source_text}
                if cfg.variant_b
                else None
            ),
        },
        "raw_files_sha256": {str(p.relative_to(cfg.raw_dir)): sha256_file(p) for p in raw},
        "factor_source": cfg.factor_source,
        "official_events": (
            {"path": str(cfg.official_events), "sha256": sha256_file(cfg.official_events)}
            if cfg.official_events
            else None
        ),
        "official_provenance": (
            {"path": str(cfg.official_provenance), "sha256": sha256_file(cfg.official_provenance)}
            if cfg.official_provenance is not None and cfg.official_provenance.is_file()
            else None
        ),
        "pinned_factors": (
            {"path": str(cfg.pinned_factors), "sha256": sha256_file(cfg.pinned_factors)}
            if cfg.pinned_factors
            else None
        ),
        "factor_table": {
            s: [e.manifest_row() for e in st["events"]] for s, st in sym_state.items()
        },
        "costs": {**cfg.costs, "slippage_bps": list(cfg.params.slippages_bps)},
        "params": {
            **cfg.params.manifest(),
            "lookback_days": next(iter(sym_state.values()))["rp"].lookback if sym_state else None,
            "freeze_dates": {k: str(v.date()) for k, v in cfg.freeze_dates.items()},
            "start": str(cfg.start.date()) if cfg.start is not None else None,
            "end": str(cfg.end.date()) if cfg.end is not None else None,
            "symbols": list(cfg.symbols),
            "phase": cfg.phase,
        },
        "versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "run_started_utc": datetime.fromtimestamp(t_start, UTC).isoformat(),
        "prereg": cfg.prereg,
        "summary_template_sha256": report.template_sha256(),
        "review": {
            **cfg.review,
            "source": "command-line self-declaration (--review-status / --review-rerun / "
            "--reviewers); not verified by the tool (qa L3)",
        },
        "raw_pages_skipped": twse_raw.skipped_pages(cfg.raw_dir, list(cfg.symbols)),
        "guards": "open/io.open/sqlite3.connect refuse .env*, *.db, h3.yaml, h5.yaml",
    }


# --------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="python -m scripts.replay_eval.run", description=__doc__.split("\n")[0]
    )
    ap.add_argument("--target", default="advice_card", choices=(*TARGETS, *DEFERRED_TARGETS))
    ap.add_argument("--raw-dir", type=Path, required=True)
    ap.add_argument("--symbols", nargs="+", required=True)
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--variant-a", type=Path, required=True)
    ap.add_argument("--variant-b", type=Path)
    ap.add_argument(
        "--factor-source", choices=("mkt_approx", "official", "both"), default="mkt_approx"
    )
    ap.add_argument("--official-events", type=Path)
    ap.add_argument(
        "--official-provenance",
        type=Path,
        help="RC-2128 record of the official raw files, parser and qa review (YAML / JSON)",
    )
    ap.add_argument("--pinned-factors", type=Path, help="pre-registered factor table checked by Q2")
    ap.add_argument("--costs", type=Path, required=True)
    ap.add_argument("--horizons", nargs="+", type=int, default=[5, 20, 60])
    ap.add_argument("--exec", nargs="+", default=["lag1", "lag2"], choices=("lag1", "lag2"))
    ap.add_argument("--slippage-bps", nargs="+", type=float, default=[0.0, 10.0])
    ap.add_argument("--block-lengths", nargs="+", type=int, default=[20, 60, 120])
    ap.add_argument("--reps", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261216)
    ap.add_argument("--prereg", required=True)
    ap.add_argument("--phase", type=int, choices=(0, 1))
    ap.add_argument("--v5-reference", type=Path, help="inventory card CSV for gate V5")
    ap.add_argument("--v5-expected-cards", type=int)
    ap.add_argument("--v5-spec-ref", help="commit the V5 reference was produced at (recorded only)")
    ap.add_argument("--review-status", choices=("not_reviewed", "reviewed"), default="not_reviewed")
    ap.add_argument("--review-rerun", action="store_true")
    ap.add_argument("--reviewers", type=int, default=0)
    ap.add_argument(
        "--direction-reversed-checked",
        action="store_true",
        help="quant checked the code after a reversed S4 and found no error",
    )
    ap.add_argument("--out-dir", type=Path, required=True)
    return ap


def config_from_args(args: argparse.Namespace) -> RunConfig:
    """Validate the CLI and resolve git facts (raises :class:`Refused`)."""
    from scripts.replay_eval import compare
    from scripts.replay_eval import replay_advice as ra

    if args.target != "advice_card":
        raise Refused(f"target {args.target} is deferred in this version (spec 3.5 item 7)")
    if args.factor_source in ("official", "both"):
        if args.official_events is None:
            raise Refused("--factor-source official/both needs --official-events")
        if args.official_provenance is None:
            raise Refused("--factor-source official/both needs --official-provenance (RC-2128)")
        try:
            provenance.load_provenance(args.official_provenance)
        except provenance.ProvenanceError as exc:
            raise Refused(f"--official-provenance: {exc}") from exc
    if sorted(args.exec) != ["lag1", "lag2"]:
        raise Refused("both execution lags are required (spec 1.4.3: never quote one end only)")
    check_out_dir(args.out_dir)
    if not args.raw_dir.is_dir():
        raise Refused(f"--raw-dir is not a directory: {args.raw_dir}")
    try:
        va = parse_variant(args.variant_a)
        vb = parse_variant(args.variant_b) if args.variant_b else None
        check_pair(va, vb)
    except VariantError as exc:
        raise Refused(str(exc)) from exc
    head = check_clean_head([v for v in (va, vb) if v is not None])
    freeze = {"A": freeze_date(va.rules_file or ra.default_rules_path())}
    if vb is not None:
        freeze["B"] = freeze_date(vb.rules_file or ra.default_rules_path())
    files_changed = None
    if args.v5_spec_ref:
        spec_sha = resolve_commit(args.v5_spec_ref)
        files_changed = git("diff", "--name-only", spec_sha, head, "--", "app").splitlines()
    params = compare.Params(
        horizons=tuple(args.horizons),
        lags=(1, 2),
        slippages_bps=tuple(args.slippage_bps),
        blocks=tuple(args.block_lengths),
        reps=args.reps,
        seed=args.seed,
    )
    return RunConfig(
        raw_dir=args.raw_dir.resolve(),
        out_dir=args.out_dir.resolve(),
        symbols=list(args.symbols),
        start=pd.Timestamp(args.start) if args.start else None,
        end=pd.Timestamp(args.end) if args.end else None,
        variant_a=va,
        variant_b=vb,
        factor_source=args.factor_source,
        official_events=args.official_events,
        pinned_factors=args.pinned_factors,
        costs=load_costs(args.costs),
        params=params,
        prereg=prereg_info(args.prereg),
        product_sha=head,
        tool_commit=head,
        freeze_dates=freeze,
        phase=args.phase,
        v5_reference=args.v5_reference,
        v5_expected=args.v5_expected_cards,
        v5_spec_ref=resolve_commit(args.v5_spec_ref) if args.v5_spec_ref else None,
        v5_files_changed=files_changed,
        review={
            "reviewed": args.review_status == "reviewed",
            "rerun": bool(args.review_rerun),
            "reviewers": int(args.reviewers),
        },
        direction_reversed_checked=bool(args.direction_reversed_checked),
        official_provenance=(
            args.official_provenance.resolve() if args.official_provenance else None
        ),
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    uninstall = guard.install_guard()  # before anything imports app
    try:
        from scripts.replay_eval import replay_advice as ra

        ra.assert_app_is_local()
        try:
            cfg = config_from_args(args)
        except Refused as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return EXIT_REFUSED
        code, _ = execute(cfg)
        return code
    except NoCards as exc:
        # RC-2157: same exit code, but say it is about the data, not a bug
        print(
            f"資料不足、非程式錯誤（insufficient data, not a program error）: {exc}",
            file=sys.stderr,
        )
        return EXIT_ERROR
    except Exception as exc:  # exit code 1 = program error, traceback kept
        import traceback

        traceback.print_exc()
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    finally:
        uninstall()


if __name__ == "__main__":
    raise SystemExit(main())
