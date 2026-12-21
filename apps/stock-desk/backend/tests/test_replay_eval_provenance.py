"""RC-2128 checks (a) and (e) of the official table, done in code (``provenance.py``).

Every file is fake and lives under ``tmp_path``: an archived "response", a
parser, a qa review and the provenance record. The end-to-end tests run the
real pipeline on the synthetic cache with an official-events CSV that passes
checks (b)-(d), so (a) / (e) are the only thing that changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from scripts.replay_eval import guard, provenance, report, run, twse_raw
from scripts.replay_eval import replay_advice as ra
from scripts.replay_eval.variants import parse_variant
from tests import replay_eval_helpers as h

BACKEND = Path(__file__).resolve().parents[1]
PACKAGE = BACKEND / "scripts" / "replay_eval"
VAR_A = PACKAGE / "variants" / "advice_1.1.0_nodiv.yaml"
VAR_B = PACKAGE / "variants" / "advice_1.1.0_div_asof.yaml"
COSTS = PACKAGE / "config" / "costs.yaml"
TEMPLATE_SHA256 = "6d28485facd2084429565418ed25e6a7d9bad4dd03d66c72b69dad403ecc9865"


def _csv(tmp_path: Path) -> Path:
    path = tmp_path / "official_factors.csv"
    path.write_text("symbol,ex_date,previous_close,reference_price\n", encoding="utf-8")
    return path


def _record(tmp_path: Path, **kw: Any) -> tuple[Path, Path]:
    csv = _csv(tmp_path)
    return h.write_provenance(tmp_path / "prov", csv, **kw), csv


def _rewrite(record: Path, edit: Any) -> None:
    doc = json.loads(record.read_text(encoding="utf-8"))
    edit(doc)
    record.write_text(json.dumps(doc), encoding="utf-8")


# --------------------------------------------------------------------------- (a)
def test_a_and_e_pass(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    doc = provenance.verify(record, csv, ["0050"])
    assert doc["record"]["sha256"] == h.sha256_of(record) and doc["record"]["error"] is None
    (raw,) = doc["a_raw_files"]
    assert raw["passed"] and raw["actual_sha256"] == raw["recorded_sha256"]
    assert raw["actual_bytes"] == raw["recorded_bytes"]
    assert doc["a_symbols"]["0050"] == {
        "raw_files": ["raw/req01_TWT49U.json"],
        "problems": [],
        "passed": True,
    }
    gate = doc["e_parser_review"]
    assert gate["passed"] is True and gate["problems"] == []
    assert gate["parser"]["actual_sha256"] == gate["parser"]["reviewed_sha256"]
    assert gate["review"]["verdict_in_file"] == "PASS" and gate["review"]["names_parser_sha256"]


def test_a_hash_mismatch_makes_the_symbol_unusable(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    raw = tmp_path / "prov" / "raw" / "req01_TWT49U.json"
    raw.write_bytes(raw.read_bytes().replace(b"OK", b"KO"))  # same size, other bytes
    doc = provenance.verify(record, csv, ["0050"])
    assert doc["a_raw_files"][0]["problems"] == ["sha256_mismatch"]
    assert doc["a_symbols"]["0050"]["passed"] is False
    assert doc["a_symbols"]["0050"]["problems"] == ["raw/req01_TWT49U.json: sha256_mismatch"]
    assert doc["e_parser_review"]["passed"] is True  # (a) never voids the run


def test_a_missing_file(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    (tmp_path / "prov" / "raw" / "req01_TWT49U.json").unlink()
    doc = provenance.verify(record, csv, ["0050"])
    assert doc["a_raw_files"][0]["problems"] == ["file_missing"]
    assert doc["a_raw_files"][0]["actual_sha256"] is None
    assert doc["a_symbols"]["0050"]["passed"] is False


def test_a_symbol_without_a_recorded_file(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    doc = provenance.verify(record, csv, ["0050", "2330"])
    assert doc["a_symbols"]["0050"]["passed"] is True
    assert doc["a_symbols"]["2330"] == {
        "raw_files": [],
        "problems": ["no_recorded_raw_file_for_symbol"],
        "passed": False,
    }


@pytest.mark.parametrize(
    ("override", "problem"),
    [
        ({"http_status": 307}, "http_status_not_200"),  # e.g. the TWSE block page
        ({"url": "https://example.com/TWT49U"}, "url_not_twse_official"),
        ({"url": "http://www.twse.com.tw/rwd/zh/exRight/TWT49U"}, "url_not_twse_official"),
        ({"url": "https://www.twse.com.tw.evil.example/x"}, "url_not_twse_official"),
        ({"fetched_utc": "2026-12-20 01:00"}, "fetched_utc_not_iso8601_with_zone"),
        ({"bytes": 1}, "bytes_mismatch"),
    ],
)
def test_a_record_fields_checked(tmp_path: Path, override: dict[str, Any], problem: str) -> None:
    record, csv = _record(tmp_path, **override)
    doc = provenance.verify(record, csv, ["0050"])
    assert doc["a_raw_files"][0]["problems"] == [problem]
    assert doc["a_symbols"]["0050"]["passed"] is False


# --------------------------------------------------------------------------- (e)
def test_e_parser_changed_after_review_voids(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    parser = tmp_path / "prov" / "parse_twt49u.py"
    parser.write_text(parser.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["passed"] is False
    assert gate["problems"] == [
        "parser_sha256_differs_from_record",
        "parser_is_not_the_reviewed_version",
    ]


def test_e_record_updated_but_review_is_of_an_older_parser(tmp_path: Path) -> None:
    """Re-hashing the edited parser into the record is not a review (RC-2128 item 1 (e))."""
    record, csv = _record(tmp_path)
    parser = tmp_path / "prov" / "parse_twt49u.py"
    parser.write_text("# a new version\n", encoding="utf-8")
    _rewrite(record, lambda d: d["parser"].update(sha256=h.sha256_of(parser)))
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == ["parser_is_not_the_reviewed_version"] and not gate["passed"]


@pytest.mark.parametrize(
    "verdict",
    [
        "## Verdict\nNEEDS_CHANGES\nBLOCKING_ISSUES=true\n",
        "## Verdict\nPASS\nBLOCKING_ISSUES=true\n",
        "## Verdict\nPASS\n",
        "PASS\nBLOCKING_ISSUES=false\n",  # no Verdict section
    ],
)
def test_e_review_file_not_a_pass_voids(tmp_path: Path, verdict: str) -> None:
    record, csv = _record(tmp_path, verdict=verdict)
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == ["review_file_verdict_not_pass"] and not gate["passed"]


def test_e_recorded_conclusion_not_pass_voids(tmp_path: Path) -> None:
    record, csv = _record(tmp_path, conclusion="NEEDS_CHANGES")
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == ["recorded_review_conclusion_not_pass"]


def test_e_review_must_name_the_parser_and_stay_unchanged(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    review = tmp_path / "prov" / "review.md"
    review.write_text("## Summary\nno hash here\n\n" + h.REVIEW_PASS, encoding="utf-8")
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == [
        "review_file_sha256_mismatch",
        "review_file_does_not_name_parser_sha256",
    ]
    review.unlink()
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == ["review_file_missing"]


def test_e_events_csv_must_be_the_recorded_one(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    csv.write_text(csv.read_text(encoding="utf-8") + "0050,2020-01-02,1.00,0.99\n", "utf-8")
    gate = provenance.verify(record, csv, ["0050"])["e_parser_review"]
    assert gate["problems"] == ["events_csv_sha256_mismatch"]
    assert provenance.verify(record, None, ["0050"])["e_parser_review"]["problems"] == [
        "events_csv_missing"
    ]


def test_no_record_fails_a_and_e(tmp_path: Path) -> None:
    doc = provenance.verify(None, _csv(tmp_path), ["0050"])
    assert doc["a_symbols"]["0050"]["problems"] == ["no_valid_provenance_record"]
    assert doc["e_parser_review"]["passed"] is False
    assert doc["record"]["error"] == "no --official-provenance record given"


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        ("## Verdict\nPASS\nBLOCKING_ISSUES=false\n", "PASS"),
        ("## Verdict\n**PASS**\n`BLOCKING_ISSUES=false`\n", "PASS"),
        ("## Verdict\nPASS\nBLOCKING_ISSUES=false\n## After\nNEEDS_CHANGES\n", "PASS"),
        ("## Verdict\nNEEDS_CHANGES\n\n## Verdict\nPASS\nBLOCKING_ISSUES=false\n", "PASS"),
        ("## Verdict\nPASS\nBLOCKING_ISSUES=false\n\n## Verdict\nNEEDS_CHANGES\n", "NEEDS_CHANGES"),
        ("## Verdict\nPASS / NEEDS_CHANGES\nBLOCKING_ISSUES=false\n", "unknown"),
        ("nothing\n", "unknown"),
    ],
)
def test_review_verdict_parsing(text: str, verdict: str) -> None:
    assert provenance.review_verdict(text) == verdict


# --------------------------------------------------------------------------- record format
@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda d: d.pop("parser"), "missing"),
        (lambda d: d.update(extra=1), "unknown keys"),
        (lambda d: d.update(schema="v0"), "schema"),
        (lambda d: d.update(raw_files=[]), "non-empty list"),
        (lambda d: d["raw_files"][0].update(sha256="ABC"), "64 lowercase hex"),
        (lambda d: d["raw_files"][0].update(symbols=[50]), "quoted string"),
        (lambda d: d["raw_files"][0].update(bytes=True), "non-negative integer"),
        (lambda d: d["review"].update(parser_sha256=""), "non-empty quoted string"),
    ],
)
def test_malformed_records_are_refused(tmp_path: Path, edit: Any, message: str) -> None:
    record, _ = _record(tmp_path)
    _rewrite(record, edit)
    with pytest.raises(provenance.ProvenanceError, match=message):
        provenance.load_provenance(record)


def test_yaml_record_and_unquoted_symbol(tmp_path: Path) -> None:
    record, _ = _record(tmp_path)
    doc = json.loads(record.read_text(encoding="utf-8"))
    raw = doc["raw_files"][0]
    lines = [
        f"schema: {doc['schema']}",
        "raw_files:",
        f"  - path: {raw['path']}",
        f'    sha256: "{raw["sha256"]}"',
        f"    bytes: {raw['bytes']}",
        f'    url: "{raw["url"]}"',
        '    fetched_utc: "2026-12-20T01:00:00Z"',
        "    http_status: 200",
        '    symbols: ["0050"]',
        f'events_csv: {{path: x.csv, sha256: "{doc["events_csv"]["sha256"]}"}}',
        f'parser: {{path: parse_twt49u.py, sha256: "{doc["parser"]["sha256"]}"}}',
        "review:",
        "  path: review.md",
        f'  sha256: "{doc["review"]["sha256"]}"',
        f'  parser_sha256: "{doc["review"]["parser_sha256"]}"',
        "  conclusion: PASS",
    ]
    yaml_record = record.with_suffix(".yaml")
    yaml_record.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert provenance.load_provenance(yaml_record).raw_files[0].symbols == ("0050",)
    unquoted = "\n".join(lines).replace('["0050"]', "[0050]")
    yaml_record.write_text(unquoted + "\n", encoding="utf-8")
    with pytest.raises(provenance.ProvenanceError, match="quoted string"):
        provenance.load_provenance(yaml_record)


@pytest.mark.parametrize(
    "dup",
    [
        lambda t: t.replace('"schema": ', '"schema": "x", "schema": ', 1),  # top level
        lambda t: t.replace('"sha256": ', '"sha256": "' + "0" * 64 + '", "sha256": ', 1),
        lambda t: t.replace('"conclusion": ', '"conclusion": "PASS", "conclusion": ', 1),
    ],
    ids=["top", "raw_file", "review"],
)
def test_duplicate_keys_are_refused(
    tmp_path: Path, dup: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """qa L4: a repeated key is refused instead of silently keeping the last value."""
    record, csv = _record(tmp_path)
    text = record.read_text(encoding="utf-8")
    record.write_text(dup(text), encoding="utf-8")
    assert record.read_text(encoding="utf-8") != text
    with pytest.raises(provenance.ProvenanceError, match="duplicate key"):
        provenance.load_provenance(record)
    official = ["--factor-source", "official", "--official-events", str(csv)]
    argv = _argv(tmp_path, *official, "--official-provenance", str(record))
    capsys.readouterr()
    assert run.main(argv) == run.EXIT_REFUSED
    assert "duplicate key" in capsys.readouterr().err
    assert not (tmp_path / "o").exists()


def test_duplicate_key_through_a_yaml_merge_is_refused(tmp_path: Path) -> None:
    record = tmp_path / "r.yaml"
    record.write_text("a: &x {k: 1}\nb:\n  <<: *x\n  k: 2\n", encoding="utf-8")
    with pytest.raises(provenance.ProvenanceError, match="duplicate key"):
        provenance.load_provenance(record)


# --------------------------------------------------------------------------- CLI
def _argv(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "--raw-dir", str(tmp_path), "--symbols", "0050",
        "--variant-a", str(VAR_A), "--variant-b", str(VAR_B),
        "--costs", str(COSTS), "--prereg", "spec.md#2.6",
        "--out-dir", str(tmp_path / "o"), *extra,
    ]  # fmt: skip


def test_cli_official_needs_a_well_formed_record(tmp_path: Path) -> None:
    record, csv = _record(tmp_path)
    official = ["--factor-source", "official", "--official-events", str(csv)]
    assert run.main(_argv(tmp_path, *official)) == run.EXIT_REFUSED
    _rewrite(record, lambda d: d.pop("review"))
    both = ["--factor-source", "both", "--official-events", str(csv)]
    assert run.main(_argv(tmp_path, *both, "--official-provenance", str(record))) == (
        run.EXIT_REFUSED
    )
    assert not (tmp_path / "o").exists()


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
        "factor_source": "official",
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


def _official_run(
    raw_dir: Path, v5_reference: Path, tmp_path: Path, tamper: Any = None, **cfg_kw: Any
) -> tuple[int, dict[str, Any], Path]:
    csv = h.official_csv(tmp_path / "off", raw_dir)
    record = h.write_provenance(tmp_path / "prov", csv)
    if tamper is not None:
        tamper(tmp_path / "prov")
    out = tmp_path / "o"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(guard, "forbidden_modules_loaded", lambda: [])
        code, result = run.execute(
            _config(
                raw_dir,
                out,
                v5_reference=v5_reference,
                official_events=csv,
                official_provenance=record,
                **cfg_kw,
            )
        )
    return code, result, out


def test_e2e_a_and_e_pass(raw_dir: Path, v5_reference: Path, tmp_path: Path) -> None:
    code, result, out = _official_run(raw_dir, v5_reference, tmp_path)
    assert code == run.EXIT_OK and "void" not in result
    assert result["gates"]["RC2128"]["passed"] is True
    check = result["gates"]["Q2"]["official_check"]
    assert check["usable_b_to_d"] is True and check["raw_files_a"]["passed"] is True
    assert check["usable"] is True
    assert result["per_symbol"]["0050"]["official_factors_usable"] is True
    assert result["pooled"]["eligible_symbols"] == ["0050"]
    on_disk = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert on_disk["official_provenance"]["a_symbols"]["0050"]["passed"] is True
    assert on_disk["official_provenance"]["e_parser_review"]["passed"] is True
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert (
        manifest["official_provenance"]["sha256"]
        == on_disk["official_provenance"]["record"]["sha256"]
    )
    assert manifest["summary_template_sha256"] == TEMPLATE_SHA256 == report.template_sha256()


def test_e2e_a_hash_mismatch_excludes_through_the_existing_path(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    """(a) fails: G3 exclusion with the existing RC-2120 / RC-2121 wording, run not void."""

    def tamper(prov: Path) -> None:
        raw = prov / "raw" / "req01_TWT49U.json"
        raw.write_bytes(raw.read_bytes() + b"\n")

    code, result, out = _official_run(raw_dir, v5_reference, tmp_path, tamper)
    assert code == run.EXIT_OK and "void" not in result
    assert result["gates"]["RC2128"]["passed"] is True
    check = result["gates"]["Q2"]["official_check"]
    assert check["usable_b_to_d"] is True and check["usable"] is False
    assert check["raw_files_a"]["problems"] == [
        "raw/req01_TWT49U.json: sha256_mismatch",
        "raw/req01_TWT49U.json: bytes_mismatch",
    ]
    assert result["pooled"]["exclusion_reasons"] == {"0050": ["official_factors_unusable"]}
    assert result["pooled"]["P1"] is None and result["verdict"]["category"] is None
    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("【暫定結果】這次量測沒有任何標的可以參與判定：0050（卡片期間")
    assert "的證交所官方除息資料沒有通過事先規定的核對（卡片期間已達門檻）" in summary


def test_e2e_e_parser_changed_voids_the_run(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    def tamper(prov: Path) -> None:
        (prov / "parse_twt49u.py").write_text("# changed after review\n", encoding="utf-8")

    code, result, out = _official_run(raw_dir, v5_reference, tmp_path, tamper)
    assert code == run.EXIT_GATE_FAILED and result["void"] is True
    gate = result["gates"]["RC2128"]
    assert gate["passed"] is False and "parser_is_not_the_reviewed_version" in gate["problems"]
    assert result["verdict"]["category"] is None and result["verdict"]["void"] is True
    assert "RC2128" in result["verdict"]["failed_gates"]
    assert "per_symbol" not in result and not (out / "cards_0050_A.csv").exists()
    assert result["official_provenance"]["e_parser_review"]["passed"] is False
    # RC-2201: the approved gate name; phase 0 keeps the provisional mark
    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert summary == "【暫定結果】" + RC2201_RC2128_ONLY


# --------------------------------------------------------------------------- RC-2201 samples
#: RC-2201 rendering of gate_failed with the approved RC2128 name (risk file, verbatim).
RC2201_RC2128_ONLY = (
    "這次量測沒有通過事先設定的證交所官方除息資料解析與審查紀錄檢查，結果作廢，"
    "不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
)
RC2201_Q2_AND_RC2128 = (
    "這次量測沒有通過事先設定的除權息與分割資料、證交所官方除息資料解析與審查紀錄檢查，"
    "結果作廢，不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。\n"
)


def _change_parser(prov: Path) -> None:
    (prov / "parse_twt49u.py").write_text("# changed after review\n", encoding="utf-8")


def _assert_void_summary(code: int, result: dict[str, Any], out: Path, expected: str) -> None:
    assert code == run.EXIT_GATE_FAILED and result["void"] is True
    assert result["verdict"]["category"] is None and "per_symbol" not in result
    assert not (out / "cards_0050_A.csv").exists()
    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert summary == expected and report.banned_hits(summary) == []


def test_e2e_rc2201_sample_i_only_rc2128_fails(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    """RC-2201 sample (i): only (e) fails; formal phase 1, so no provisional mark."""
    code, result, out = _official_run(raw_dir, v5_reference, tmp_path, _change_parser, phase=1)
    failed = [k for k, g in result["gates"].items() if k != "all_passed" and not g["passed"]]
    assert failed == ["RC2128"]
    assert result["verdict"]["failed_gates"] == ["RC2128"]
    _assert_void_summary(code, result, out, RC2201_RC2128_ONLY)


def test_e2e_rc2201_sample_ii_q2_and_rc2128_fail(
    raw_dir: Path, v5_reference: Path, tmp_path: Path
) -> None:
    """RC-2201 sample (ii): (e) fails and Q2 fails on a pinned-table mismatch."""
    pinned = tmp_path / "pinned.csv"
    pinned.write_text("date,kind,factor,usable\n2001-01-02,div,0.99,true\n", encoding="utf-8")
    code, result, out = _official_run(
        raw_dir, v5_reference, tmp_path, _change_parser, phase=1, pinned_factors=pinned
    )
    failed = [k for k, g in result["gates"].items() if k != "all_passed" and not g["passed"]]
    assert failed == ["Q2", "RC2128"]
    q2 = result["gates"]["Q2"]
    assert ["2001-01-02", "pinned but no X day in data"] in q2["pinned_table_mismatches"]
    _assert_void_summary(code, result, out, RC2201_Q2_AND_RC2128)
