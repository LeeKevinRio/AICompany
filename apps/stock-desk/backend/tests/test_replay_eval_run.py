"""Replay tool CLI and end-to-end run (spec 3.3, constraints C4-C6, R1-R4).

Git preconditions are tested on throwaway repositories under ``tmp_path``
(``git init``), never on this repository's history (tech-architect G6). The
end-to-end runs use a synthetic TWSE cache and tiny bootstrap counts.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from scripts.replay_eval import compare, guard, report, run, twse_raw
from scripts.replay_eval import replay_advice as ra
from scripts.replay_eval.variants import VariantError, check_pair, parse_variant
from tests import replay_eval_helpers as h

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "scripts" / "replay_eval"
VAR_A = PACKAGE / "variants" / "advice_1.1.0_nodiv.yaml"
VAR_B = PACKAGE / "variants" / "advice_1.1.0_div_asof.yaml"
COSTS = PACKAGE / "config" / "costs.yaml"


# --------------------------------------------------------------------------- variants
def test_shipped_variant_files_parse() -> None:
    a, b = parse_variant(VAR_A), parse_variant(VAR_B)
    assert a.kinds == {"split"} and b.kinds == {"split", "div"}
    assert a.split_volume and b.split_volume and b.cap4_atr == "raw_path"
    assert a.product_ref == b.product_ref == "HEAD" and a.rules_file is None
    check_pair(a, b)
    desc = b.describe("sha", "default.yaml 1.1.0", "mkt_approx")
    assert desc["dividend_adjust"] == "asof (mkt_approx factors)" and "cap4_atr" in desc


@pytest.mark.parametrize(
    "body",
    [
        "name: x\nunknown: 1\n",
        "notes: no name\n",
        "name: x\ndividend_adjust: total\n",
        "name: x\nsplit_adjust: false\nvolume: split_adjusted\n",
        "name: x\nproduct_ref: --upload-pack=evil\n",
        "name: x\ncap4_atr: other\n",
        "name: x\nvolume: weird\n",
        "name: x\nsplit_adjust: maybe\n",
        "- a list\n",
    ],
)
def test_bad_variant_files_are_refused(tmp_path: Path, body: str) -> None:
    path = tmp_path / "v.yaml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(VariantError):
        parse_variant(path)


def test_variant_pair_rules(tmp_path: Path) -> None:
    raw_atr = tmp_path / "b.yaml"
    raw_atr.write_text("name: b\ndividend_adjust: asof\ncap4_atr: raw_path\n", encoding="utf-8")
    div_a = tmp_path / "a.yaml"
    div_a.write_text("name: a\ndividend_adjust: asof\nrules_file: r.yaml\n", encoding="utf-8")
    b, a = parse_variant(raw_atr), parse_variant(div_a)
    assert a.rules_file == (tmp_path / "r.yaml").resolve()
    with pytest.raises(VariantError):
        check_pair(a, b)
    with pytest.raises(VariantError):
        check_pair(b, None)
    with pytest.raises(VariantError):
        check_pair(b, a)
    nosplit = tmp_path / "n.yaml"
    nosplit.write_text("name: n\nsplit_adjust: false\n", encoding="utf-8")
    n = parse_variant(nosplit)
    assert n.volume == "raw" and n.kinds == frozenset() and not n.split_volume


# --------------------------------------------------------------------------- preconditions
def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    (root / "rules.yaml").write_text("v: 1\n", encoding="utf-8")
    (root / "spec.md").write_text("# 2.6\n", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "one")
    (root / "rules.yaml").write_text("v: 2\n", encoding="utf-8")
    _git(root, "commit", "-q", "-am", "two")
    return root


def _variant(tmp_path: Path, ref: str) -> Any:
    p = tmp_path / f"v_{ref.replace('~', '_')}.yaml"
    p.write_text(f"name: v\nproduct_ref: '{ref}'\n", encoding="utf-8")
    return parse_variant(p)


def test_r1_r2_clean_head_only(tmp_path: Path, repo: Path) -> None:
    head = _git(repo, "rev-parse", "HEAD")
    assert run.check_clean_head([_variant(tmp_path, "HEAD")], cwd=repo) == head
    with pytest.raises(run.Refused, match="not HEAD"):
        run.check_clean_head([_variant(tmp_path, "HEAD~1")], cwd=repo)
    with pytest.raises(run.Refused, match="cannot resolve"):
        run.check_clean_head([_variant(tmp_path, "nope")], cwd=repo)
    with pytest.raises(run.Refused):
        run.resolve_commit("-x", cwd=repo)
    (repo / "rules.yaml").write_text("dirty\n", encoding="utf-8")
    with pytest.raises(run.Refused, match="uncommitted"):
        run.check_clean_head([_variant(tmp_path, "HEAD")], cwd=repo)


def test_r3_prereg_and_freeze_date(repo: Path) -> None:
    info = run.prereg_info(f"{repo / 'spec.md'}#2.6", cwd=repo)
    assert info["section"] == "2.6" and len(info["sha256"]) == 64
    assert info["last_commit"] == _git(repo, "log", "-1", "--format=%H", "--", "spec.md")
    assert info["uncommitted_changes"] is False
    with pytest.raises(run.Refused):
        run.prereg_info("missing.md#1", cwd=repo)
    assert run.freeze_date(repo / "rules.yaml", cwd=repo) == pd.Timestamp(
        _git(repo, "log", "-1", "--format=%cs", "--", "rules.yaml")
    )
    with pytest.raises(run.Refused):
        run.freeze_date(repo / "spec2.md", cwd=repo)


def test_c6_out_dir_rules(tmp_path: Path) -> None:
    run.check_out_dir(tmp_path / "new")
    empty = tmp_path / "empty"
    empty.mkdir()
    run.check_out_dir(empty)
    (empty / "x").write_text("x", encoding="utf-8")
    with pytest.raises(run.Refused):
        run.check_out_dir(empty)
    # L6: only the repository's own apps/ is off limits
    run.check_out_dir(tmp_path / "apps" / "out")
    with pytest.raises(run.Refused):
        run.check_out_dir(run.APPS_DIR / "stock-desk" / "out")
    with pytest.raises(run.Refused):
        run.check_out_dir(tmp_path / "x", apps_dir=tmp_path)


def test_costs_and_tax(tmp_path: Path) -> None:
    costs = run.load_costs(COSTS)
    assert not run.costs_verified(costs)
    assert run.tax_for("0050", costs) == 0.001 and run.tax_for("2330", costs) == 0.003
    assert run.tax_for("TAIEX", costs) == 0.001
    bad = tmp_path / "c.yaml"
    bad.write_text("fee: {value: 0.001}\n", encoding="utf-8")
    with pytest.raises(run.Refused):
        run.load_costs(bad)


def _argv(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "--raw-dir", str(tmp_path), "--symbols", "0050",
        "--variant-a", str(VAR_A), "--variant-b", str(VAR_B),
        "--costs", str(COSTS), "--prereg", "spec.md#2.6", *extra,
    ]  # fmt: skip


def test_cli_refusals_exit_3(tmp_path: Path) -> None:
    out = ["--out-dir", str(tmp_path / "o")]
    assert run.main([*_argv(tmp_path), *out, "--target", "m1_switch"]) == run.EXIT_REFUSED
    assert run.main([*_argv(tmp_path), "--out-dir", str(BACKEND / "x")]) == run.EXIT_REFUSED
    assert run.main([*_argv(tmp_path), *out, "--factor-source", "official"]) == run.EXIT_REFUSED
    assert run.main([*_argv(tmp_path), *out, "--exec", "lag1"]) == run.EXIT_REFUSED
    missing = ["--raw-dir", str(tmp_path / "none")]
    assert run.main([*_argv(tmp_path), *out, *missing]) == run.EXIT_REFUSED
    assert not (tmp_path / "o").exists()


def test_c4_module_entry_point_runs() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "scripts.replay_eval.run", "--help"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0 and "--variant-b" in done.stdout


# --------------------------------------------------------------------------- end to end
def _config(raw: Path, out: Path, **kw: Any) -> run.RunConfig:
    base: dict[str, Any] = {
        "raw_dir": raw,
        "out_dir": out,
        "symbols": ["0050"],
        "start": None,
        "end": None,
        "variant_a": parse_variant(VAR_A),
        "variant_b": parse_variant(VAR_B),
        "factor_source": "mkt_approx",
        "official_events": None,
        "pinned_factors": None,
        "costs": run.load_costs(COSTS),
        "params": h.FAST,
        "prereg": {"spec": "spec.md#2.6", "sha256": "0" * 64},
        "product_sha": "f" * 40,
        "tool_commit": "f" * 40,
        "freeze_dates": {"A": pd.Timestamp("2021-07-01"), "B": pd.Timestamp("2021-07-01")},
        "phase": 0,
        "today": pd.Timestamp("2026-12-16"),
    }
    base.update(kw)
    return run.RunConfig(**base)


@pytest.fixture(scope="module")
def raw_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return h.write_raw_dir(tmp_path_factory.mktemp("raw"), h.make_synthetic())


@pytest.fixture(scope="module")
def v5_reference(raw_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    tx_raw, _ = twse_raw.load_taiex(raw_dir)
    tx = twse_raw.longest_contiguous(tx_raw)
    cards = ra.Replayer("TAIEX", as_of=h.AS_OF).run(twse_raw.taiex_as_stock(tx), tx, (h.SPEC_A,))
    out = tmp_path_factory.mktemp("v5")
    report.write_cards(out, "TAIEX", "ref", cards.cards["A"])
    return out / "cards_TAIEX_ref.csv"


def _rc130_counts_only_this_run(mp: pytest.MonkeyPatch) -> None:
    """Make the RC-130 check see only modules loaded after this call.

    Other tests in this process (the full backend suite) may already have
    imported app.forecast / app.outlook. The real RC-130 check on a fresh
    process is test_t12_fresh_process_loads_no_direction_modules.
    """
    before = set(guard.forbidden_modules_loaded())
    real = guard.forbidden_modules_loaded
    mp.setattr(guard, "forbidden_modules_loaded", lambda: sorted(set(real()) - before))


@pytest.fixture(scope="module")
def passed_run(
    raw_dir: Path, v5_reference: Path, tmp_path_factory: pytest.TempPathFactory
) -> tuple[int, dict[str, Any], Path]:
    out = tmp_path_factory.mktemp("out")
    with pytest.MonkeyPatch.context() as mp:
        _rc130_counts_only_this_run(mp)
        code, result = run.execute(
            _config(raw_dir, out, v5_reference=v5_reference, v5_expected=None)
        )
    return code, result, out


def test_end_to_end_all_gates_pass(passed_run: tuple[int, dict[str, Any], Path]) -> None:
    code, result, out = passed_run
    failed = {k: v for k, v in result["gates"].items() if k != "all_passed" and not v["passed"]}
    assert failed == {} and code == run.EXIT_OK
    assert set(result["gates"]) == {*run.GATE_ORDER, "RC130", "all_passed"}
    assert result["gates"]["RC130"]["passed"] is True and "void" not in result
    for name in ("result.json", "manifest.json", "summary.md", "factors_0050.csv",
                 "cards_0050_A.csv", "cards_0050_B.csv", "cards_TAIEX_A_v5.csv"):  # fmt: skip
        assert (out / name).is_file(), name
    doc = json.loads((out / "result.json").read_text(encoding="utf-8"))
    sym = doc["per_symbol"]["0050"]
    assert {"A", "B", "buy_and_hold", "diff_B_minus_A", "disagreement", "mechanism_S4"} <= set(sym)
    p1 = sym["diff_B_minus_A"]["P1"]
    assert set(p1) == {"lag1", "lag2"} and "time_in_market" in p1["lag1"]
    assert doc["pooled"]["eligible_symbols"] == [] or doc["pooled"]["P1"]
    assert (
        doc["verdict"]["provisional"] is True and doc["status"] == "provisional_descriptive_phase0"
    )
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["summary_template_sha256"] == report.template_sha256()
    assert manifest["rc130_forbidden_modules_loaded"] == []
    assert manifest["raw_pages_skipped"] == []
    assert "self-declaration" in manifest["review"]["source"]
    assert "scripts/replay_eval" not in manifest["tool_files_sha256"]
    assert "run.py" in manifest["tool_files_sha256"]
    text = (out / "summary.md").read_text(encoding="utf-8")
    assert report.banned_hits(text) == []
    assert result["gates"]["V8"]["leaky_factors"]


def test_rc2128_not_applied_without_official_factors(
    passed_run: tuple[int, dict[str, Any], Path],
) -> None:
    """mkt_approx: no provenance record is needed, read or reported (RC-2128 is official-only)."""
    _code, result, out = passed_run
    assert "RC2128" not in result["gates"] and "official_provenance" not in result
    assert "official_check" not in result["gates"]["Q2"]
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["official_provenance"] is None


def test_end_to_end_gate_failure_voids_the_run(raw_dir: Path, tmp_path: Path) -> None:
    with pytest.MonkeyPatch.context() as mp:
        _rc130_counts_only_this_run(mp)
        code, result = run.execute(_config(raw_dir, tmp_path / "o", params=h.FAST))
    assert code == run.EXIT_GATE_FAILED
    assert result["gates"]["RC130"]["passed"] is True  # only V5 fails here
    assert result["gates"]["V5"]["passed"] is False
    assert result["verdict"]["category"] is None and result["verdict"]["void"] is True
    assert result["void"] is True  # qa N3: the top-level flag, in memory and on disk
    assert json.loads((tmp_path / "o" / "result.json").read_text(encoding="utf-8"))["void"] is True
    assert "per_symbol" not in result
    summary = (tmp_path / "o" / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("【暫定結果】這次量測沒有通過事先設定的與先前結果的一致性檢查")
    assert not (tmp_path / "o" / "cards_0050_A.csv").exists()


def test_m1_symbol_params_take_fee_and_tax_from_costs() -> None:
    costs = run.load_costs(COSTS)
    costs["fee"] = {**costs["fee"], "value": 0.004}
    sp = run.symbol_params(h.FAST, "2330", costs)
    assert sp.fee == 0.004 and sp.tax == 0.003
    assert run.symbol_params(h.FAST, "0050", costs).tax == 0.001


@pytest.fixture(scope="module")
def costly_leaky_run(
    raw_dir: Path, v5_reference: Path, tmp_path_factory: pytest.TempPathFactory
) -> tuple[int, dict[str, Any], Path, list[Any]]:
    """One run with a 0.4% fee in costs.yaml and a forced RC-130 leak (M1 + M2)."""
    out = tmp_path_factory.mktemp("costly")
    costs = run.load_costs(COSTS)
    costs["fee"] = {**costs["fee"], "value": 0.004}
    seen: list[Any] = []
    real_strategies = compare.strategies

    def spy(cards: Any, legs: Any, p: Any) -> Any:
        seen.append((p, real_strategies(cards, legs, p)[0]))
        return real_strategies(cards, legs, p)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(compare, "strategies", spy)
        mp.setattr(guard, "forbidden_modules_loaded", lambda: ["app.forecast"])
        code, result = run.execute(_config(raw_dir, out, v5_reference=v5_reference, costs=costs))
    return code, result, out, seen


def test_m1_fee_from_yaml_reaches_the_strategy(
    costly_leaky_run: tuple[int, dict[str, Any], Path, list[Any]],
    passed_run: tuple[int, dict[str, Any], Path],
) -> None:
    _code, _result, _out, seen = costly_leaky_run
    (params, strat) = seen[0]
    assert params.fee == 0.004
    base = passed_run[1]["per_symbol"]["0050"]["A"]["follow_card"]["lag1"]["slip0"]["tr"]
    costly = strat["A"]["lag1"]["slip0"]["tr"]
    assert costly["round_trips"] == base["round_trips"] > 0
    assert costly["total_return"] < base["total_return"]


def test_m2_rc130_leak_voids_the_result(
    costly_leaky_run: tuple[int, dict[str, Any], Path, list[Any]],
) -> None:
    code, result, out, _seen = costly_leaky_run
    assert code == run.EXIT_GATE_FAILED
    doc = json.loads((out / "result.json").read_text(encoding="utf-8"))
    for res in (result, doc):
        assert res["void"] is True and res["gates"]["all_passed"] is False
        assert res["gates"]["RC130"] == {
            "forbidden_modules_loaded": ["app.forecast"],
            "rule": "no app.forecast / app.outlook module may be loaded by the run",
            "passed": False,
        }
        assert res["verdict"]["category"] is None and res["verdict"]["failed_gates"] == ["RC130"]
        assert "per_symbol" not in res and "pooled" not in res
    assert not (out / "cards_0050_A.csv").exists() and not (out / "cards_0050_B.csv").exists()
    # RC-2106: the gate-failure sentence with the approved RC130 name
    assert (out / "summary.md").read_text(encoding="utf-8") == (
        "【暫定結果】這次量測沒有通過事先設定的產品預測程式隔離檢查，結果作廢，"
        "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
    )


def test_rc2081_inconsistent_summary_stops_after_result_json(tmp_path: Path) -> None:
    out = tmp_path / "o"
    out.mkdir()
    result: dict[str, Any] = {
        "gates": {"Q1": {"passed": True}, "all_passed": True},
        # phase 0 that claims not to be provisional: RC-2081 item 1
        "verdict": {"provisional": False, "phase": 0, "category": None, "withheld": "x"},
    }
    run_info = {
        "reviewed": False, "rerun": False, "reviewers": 0, "fee_verified": False,
        "factor_official": False, "delta_pp": 1.0, "post_freeze_min": 252, "min_episodes": 10,
    }  # fmt: skip
    with (
        pytest.MonkeyPatch.context() as mp,
        pytest.raises(report.SummaryInconsistent),
    ):
        mp.setattr(guard, "forbidden_modules_loaded", lambda: [])
        run.finish(_config(tmp_path, out), result, {}, run_info, {}, 0.0, report)
    assert (out / "result.json").is_file() and (out / "manifest.json").is_file()
    assert not (out / "summary.md").exists()


def test_rc2103_identical_positions_reversed_goes_through_decide(
    passed_run: tuple[int, dict[str, Any], Path],
) -> None:
    """decide -> result.json -> summary_inputs -> render, nothing built by hand downstream."""
    doc = copy.deepcopy(passed_run[1])
    sym = doc["per_symbol"]["0050"]
    sym["B"]["follow_card"] = copy.deepcopy(sym["A"]["follow_card"])  # Delta == 0
    for lag in ("lag1", "lag2"):
        doc["pooled"]["P1"][lag]["divergence_episodes"] = 0
        doc["pooled"]["P1"][lag]["divergent_days"] = 0
    assert sym["disagreement"]["days_differ"] > 0
    run_info = {
        "reviewed": False, "rerun": False, "reviewers": 0, "fee_verified": False,
        "factor_official": False, "delta_pp": 1.0, "post_freeze_min": 252, "min_episodes": 10,
        "min_card_span_days": 30,
    }  # fmt: skip
    appendix = "另外，改變的方向與設計時的預期相反"
    for reversed_, expected in ((True, True), (False, False)):
        vi = compare.VerdictInputs(
            gates_passed=True,
            failed_gates=[],
            provisional=True,
            phase=0,
            lag_classes={"lag1": "equivalent", "lag2": "equivalent"},
            identical_cards=False,
            direction_reversed=reversed_,
            direction_reversed_checked=True,
            delta_identically_zero=True,
            min_episodes_found=0,
            points_by_symbol={"0050": {"lag1": 0.0, "lag2": 0.0}},
            s1_point=None,
            eligible_symbols=["0050"],
        )
        doc["verdict"] = compare.decide(vi, h.FAST)
        assert doc["verdict"]["category"] == "identical_positions"
        assert doc["verdict"].get("direction_reversed_checked_no_error", False) is expected
        text = report.render_summary(report.summary_inputs(doc, run_info))
        assert (appendix in text) is expected
        assert "個交易日的卡片不同，但在兩種成交時點假設下" in text


def test_n5_symbol_without_cards_raises_a_named_error(tmp_path: Path) -> None:
    raw = h.write_raw_dir(tmp_path / "raw", h.make_synthetic(n=300, x_days=(100,)))
    with pytest.raises(run.NoCards, match="no decision day has a full observation window"):
        run.execute(_config(raw, tmp_path / "o"))


def test_n2_rc2088_no_eligible_symbol_end_to_end(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    """Real pipeline: every symbol below the card-span minimum -> RC-2088 sentence."""
    params = dataclasses.replace(h.FAST, min_card_span_days=10_000)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(guard, "forbidden_modules_loaded", lambda: [])
        code, result = run.execute(
            _config(raw_dir, tmp_path / "o", params=params, v5_reference=v5_reference)
        )
    assert code == run.EXIT_OK
    assert result["pooled"]["symbols"] == [] and result["pooled"]["eligible_symbols"] == []
    assert result["pooled"]["exclusion_reasons"] == {"0050": ["card_span_below_minimum"]}
    assert result["pooled"]["P1"] is None  # RC-2127: nothing pooled from excluded symbols
    assert result["per_symbol"]["0050"]["exclusion"]["reasons"] == ["card_span_below_minimum"]
    assert result["verdict"]["category"] is None
    summary = (tmp_path / "o" / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("【暫定結果】這次量測的標的都沒有達到事先規定的卡片期間門檻")


def test_n10_official_source_with_unusable_data_end_to_end(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    """factor_source=official, official data failing the checks: G3 -> RC-2121 (RC-2153 text)."""
    st, _tx = h.load(raw_dir)
    x_days = st.loc[st["x_flag"], "date"]
    csv = tmp_path / "official.csv"
    rows = ["symbol,ex_date,previous_close,reference_price"]
    # previous_close does not match STOCK_DAY: (c) fails, so the symbol is unusable
    rows += [f"0050,{d.date()},1.00,0.97" for d in x_days]
    csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(guard, "forbidden_modules_loaded", lambda: [])
        code, result = run.execute(
            _config(
                raw_dir,
                tmp_path / "o",
                v5_reference=v5_reference,
                factor_source="official",
                official_events=csv,
                official_provenance=h.write_provenance(tmp_path / "prov", csv),
            )
        )
    assert code == run.EXIT_OK
    assert result["gates"]["RC2128"]["passed"] is True  # only (c) fails here
    assert result["gates"]["Q2"]["official_check"]["raw_files_a"]["passed"] is True
    assert result["gates"]["Q2"]["official_check"]["usable"] is False
    assert result["pooled"]["exclusion_reasons"] == {"0050": ["official_factors_unusable"]}
    assert result["pooled"]["P1"] is None and result["verdict"]["category"] is None
    assert "not results under official factors" in result["per_symbol"]["0050"]["exclusion"]["note"]
    summary = (tmp_path / "o" / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("【暫定結果】這次量測沒有任何標的可以參與判定：0050（卡片期間")
    assert "的證交所官方除息資料沒有通過事先規定的核對（卡片期間已達門檻）" in summary
    assert "可能不會隨時間解決。紀錄都保留。" in summary
    assert report.banned_hits(summary) == []


def test_n11_banned_wording_through_finish_writes_no_summary(
    passed_run: tuple[int, dict[str, Any], Path], tmp_path: Path
) -> None:
    out = tmp_path / "o"
    out.mkdir()
    doc = copy.deepcopy(passed_run[1])
    bad = dict(report.load_template())
    bad["pending"] = "改後比較準。"  # the synthetic run withholds its category -> pending
    run_info = {
        "reviewed": False, "rerun": False, "reviewers": 0, "fee_verified": False,
        "factor_official": False, "delta_pp": 1.0, "post_freeze_min": 252, "min_episodes": 10,
        "min_card_span_days": 30,
    }  # fmt: skip
    doc["verdict"]["category"] = None
    doc["verdict"]["withheld"] = "unknown_reason"
    with pytest.MonkeyPatch.context() as mp, pytest.raises(report.BannedWording):
        mp.setattr(guard, "forbidden_modules_loaded", lambda: [])
        mp.setattr(report, "load_template", lambda path=report.TEMPLATE_PATH: bad)
        run.finish(_config(tmp_path, out), doc, {}, run_info, {}, 0.0, report)
    assert (out / "result.json").is_file() and (out / "manifest.json").is_file()
    assert not (out / "summary.md").exists()


def test_rc2157_no_cards_says_it_is_about_the_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_cards(_cfg: Any) -> tuple[int, dict[str, Any]]:
        raise run.NoCards("0050: no decision day has a full observation window")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(run, "config_from_args", lambda _args: _config(tmp_path, tmp_path / "o"))
        mp.setattr(run, "execute", no_cards)
        code = run.main(_argv(tmp_path, "--out-dir", str(tmp_path / "o")))
    assert code == run.EXIT_ERROR
    err = capsys.readouterr().err
    assert "資料不足、非程式錯誤" in err and "Traceback" not in err
