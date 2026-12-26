"""Dry-run tests. No real 2002-12..2015-12 file is needed or read.

Real files touched: 2017-07..2026-12 only, to reproduce the already published
2021-2026 row for method B. Run: ``uv run python test_confirm.py`` or pytest.
"""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import confirm_lib as cl  # noqa: E402
import run_confirm as rc  # noqa: E402
import simulate_error_rates as sim  # noqa: E402


def write_synthetic(raw: Path, seed: int = 7) -> None:
    """GARCH closes on weekdays (minus ten-odd holidays a year) in the official layout."""
    raw.mkdir(parents=True)
    (raw / "SYNTHETIC").touch()
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("1999-01-04", "2015-12-31")
    days = days[(days.dayofyear % 23 != 0) | (days.dayofyear > 330)]
    v, x = 1.4e-4, []
    for _ in days:
        e = float(np.clip(rng.normal() * v ** 0.5, -0.06, 0.06))
        x.append(e)
        v = 3e-6 + 0.08 * e * e + 0.90 * v
    px = pd.Series(6000 * np.exp(np.cumsum(x)), index=days)
    for ym, part in px.groupby(px.index.strftime("%Y%m")):
        data = [[f"{d.year - 1911}/{d:%m/%d}", *[f"{p:,.2f}"] * 4] for d, p in part.items()]
        doc = {"stat": "OK", "title": "SYNTHETIC", "date": f"{ym}01", "fields": cl.FIELDS,
               "data": data, "total": len(data)}
        (raw / f"{ym}.json").write_text(json.dumps(doc, ensure_ascii=False), "utf-8")


def edit(path: Path, change) -> None:
    doc = json.loads(path.read_text("utf-8"))
    change(doc)
    path.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")


def test_dry_run_and_defects() -> None:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        good = tmp / "good"
        write_synthetic(good)
        out = tmp / "out"
        args = ["--dry-run", "--raw-dir", str(good), "--out-dir", str(out)]
        assert rc.main(args) == 0
        res = json.loads((out / "result.json").read_text("utf-8"))
        assert res["verdict"] in ("history_not_rejected", "failed")
        assert (res["verdict"] == "failed") == (not all(res["gates_B"].values()))
        s = res["results"]
        assert s["first"] == "2003-01-01" and s["last"] == "2015-12-24"
        assert sorted(s["B"]["coverage_by_year"]) == [str(y) for y in range(2003, 2016)]
        before = (out / "result.json").read_bytes()
        assert rc.main(args) == 3  # runs once
        assert (out / "result.json").read_bytes() == before

        def drop_middle(d):
            d["data"] = d["data"][:4]
            d["total"] = 4

        def conflict(d):
            d["data"].append([d["data"][3][0], "1.00", "1.00", "1.00", "1.00"])
            d["total"] += 1

        def scale_close(d):
            r = d["data"][5]
            r[4] = f"{float(r[4].replace(',', '')) * 1.2:,.2f}"

        cases = {
            "missing": lambda p: (p / "200806.json").unlink(),
            "conflict": lambda p: edit(p / "200806.json", conflict),
            "short": lambda p: edit(p / "200806.json", drop_middle),
            "bad_total": lambda p: edit(p / "200806.json", lambda d: d["data"].pop()),
            "stat": lambda p: edit(p / "200806.json", lambda d: d.update(stat="busy")),
            "blank_price": lambda p: edit(p / "200806.json",
                                          lambda d: d["data"][2].__setitem__(4, "--")),
            "wrong_month": lambda p: shutil.copy(p / "200805.json", p / "200806.json"),
            "jump": lambda p: edit(p / "200806.json", scale_close),
            "odd_name": lambda p: shutil.copy(p / "200806.json", p / "200806_2.json"),
            "not_json": lambda p: (p / "200806.json").write_text("<html>", "utf-8"),
        }
        for name, damage in cases.items():
            bad, o = tmp / name, tmp / f"out_{name}"
            shutil.copytree(good, bad)
            damage(bad)
            code = rc.main(["--dry-run", "--raw-dir", str(bad), "--out-dir", str(o)])
            assert code == 2, name
            assert not (o / "result.json").exists() and not (o / "daily.csv").exists(), name
            (f,) = o.glob("undecidable_*.json")
            u = json.loads(f.read_text("utf-8"))
            assert u["verdict"] == "undecidable" and "results" not in u, name
            print(f"  {name}: {u['data']['problems'][:2]}")

        # identical duplicate rows are dropped and recorded, not a defect
        same = tmp / "same"
        shutil.copytree(good, same)
        edit(same / "200806.json",
             lambda d: d.update(data=[*d["data"], d["data"][3]], total=d["total"] + 1))
        a, _ = cl.load(good)
        b, rep = cl.load(same)
        assert rep["problems"] == [] and len(rep["identical_duplicates"]) == 1 and a.equals(b)

        # a real directory cannot be scored through the dry-run door
        assert rc.main(["--dry-run", "--raw-dir", str(rc.RAW), "--out-dir", str(tmp / "x")]) == 3
        # the formal run cannot be repeated into another directory
        assert rc.main(["--out-dir", str(tmp / "f")]) == 3
        assert not (tmp / "f/result.json").exists()


def test_reproduces_published_row() -> None:
    w = cl.Window("201707", "202612", "2021-01-01", "2026-12-15", "2026-12-15")
    df, rep = cl.load(rc.RAW, w)
    # 2026 stops in mid-December: the trading-day floor is meant for full years
    assert rep["problems"] == ["2026: only 230 trading days"], rep["problems"]
    doc, d = cl.run(df, w)
    (row,) = [r for r in csv.DictReader((HERE.parent / "out/summary.csv").open())
              if (r["target"], r["segment"], r["symbol"], r["method"])
              == ("h5_80", "OOS", "TAIEX", "B")]
    b = doc["results"]["B"]
    assert len(d) == int(row["n_daily"])
    for mine, col in (("coverage", "coverage"), ("miss_low", "miss_low"),
                      ("miss_high", "miss_high"), ("winkler", "winkler"),
                      ("winkler_rel_C", "winkler_rel_C"),
                      ("coverage_high_vol", "coverage_high_vol")):
        assert abs(b[mine] - float(row[col])) <= 5.1e-5, mine
    assert abs(b["coverage_ci_b20"][0] - float(row["cov_lo"])) <= 5.1e-5
    print("  published 2021-2026 row reproduced; gates", doc["gates_B"])


def test_simulator_matches_reference() -> None:
    for kind in sim.DGPS:
        r = sim.paths(kind, 1, np.random.default_rng(3))[0]
        dates = pd.Series(pd.bdate_range("1999-01-04", periods=sim.N))
        d = cl.base.evaluate(dates, r, cl.H, cl.NOMINAL)
        d = d[d["t"] >= sim.N_WARM].reset_index(drop=True)
        d["date"] = pd.to_datetime([f"{2003 + i // sim.N_YEAR}-06-01" for i in range(len(d))])
        ref = cl.base.summarise(d, cl.H, cl.NOMINAL, (20, 60))
        q = sim.quick(r)
        for c in ("lo_B", "hi_B", "lo_C", "hi_C"):
            assert np.abs(100 * q[c] - d[c].to_numpy()).max() < 1e-9, c
        s = sim.summary(q, (1.0, 1.0), sim.starts(len(d)))
        for key in ("coverage", "miss_low", "miss_high", "winkler_rel_C", "coverage_high_vol"):
            assert abs(s["B"][key] - ref["B"][key]) < 1e-9, key
        assert np.allclose(s["B"]["coverage_ci_b20"], ref["B"]["coverage_ci_b20"], atol=1e-12)
        assert abs(s["B"]["phase0"]["kupiec_p"] - ref["B"]["phase0"]["kupiec_p"]) < 1e-12
        assert cl.gates(s, sim.YEARS) == cl.gates(ref, sim.YEARS)


def test_gate_bounds() -> None:
    ok = {"coverage": 0.80, "coverage_ci_b20": (0.77, 0.83), "phase0": {"kupiec_p": 0.5},
          "winkler_rel_C": 0.0, "coverage_high_vol": 0.70, "miss_low": 0.05, "miss_high": 0.15,
          "coverage_by_year": dict.fromkeys(range(2003, 2016), 0.65)}
    yrs = cl.CONFIRM.years
    assert cl.verdict(cl.gates({"B": ok}, yrs)) == "history_not_rejected"
    for gate, bad in {
        "G1": {"coverage": 0.7499}, "G2": {"coverage_ci_b20": (0.801, 0.85)},
        "G3": {"winkler_rel_C": 1e-9}, "G4": {"coverage_high_vol": 0.9001},
        "G5": {"coverage_by_year": dict.fromkeys(range(2003, 2015), 0.8)},
        "G6": {"miss_high": 0.1501},
    }.items():
        g = cl.gates({"B": {**ok, **bad}}, yrs)
        assert [k for k, v in g.items() if not v] == [gate]
        assert cl.verdict(g) == "failed"
    assert not cl.gates({"B": {**ok, "coverage_high_vol": float("nan")}}, yrs)["G4"]
    assert len(cl.CONFIRM.months) == 204 and len(rc.NEW_MONTHS) == 157 and cl.pinned_ok()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            print(name)
            fn()
    print("all dry-run tests ok")
