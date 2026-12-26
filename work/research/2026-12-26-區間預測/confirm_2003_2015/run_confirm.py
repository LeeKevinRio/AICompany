"""Command line for the one-off confirmation declared in
``work/research/2026-12-26-區間預測確認宣告-2003至2015-quant.md``.

  --check-only   file counts, dates and defects only; never prints a return figure
  --dry-run      synthetic files only (the directory must hold a SYNTHETIC marker)
  (neither)      the formal run; needs --qa-review and a committed declaration

Exit code: 0 finished or check clean, 2 undecidable, 3 technical abort (no result).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import confirm_lib as cl  # noqa: E402

ROOT = HERE.parents[3]
DECL = ROOT / "work/research/2026-12-26-區間預測確認宣告-2003至2015-quant.md"
RAW = ROOT / "work/research/2026-12-16-預測準確度盤點/data/raw/taiex/taiex"
CODE = [HERE / "confirm_lib.py", HERE / "run_confirm.py",
        HERE.parent / "range_lib.py", HERE.parent / "run_range_eval.py",
        ROOT / "apps/stock-desk/backend/scripts/replay_eval/twse_raw.py",
        ROOT / "apps/stock-desk/backend/scripts/replay_eval/factors.py"]
REMOTE = "origin/product/stock-desk"
NEW_MONTHS = [m for m in cl.CONFIRM.months if m >= "200212"]


class Abort(Exception):
    """Technical stop before any result exists."""


def git(*args: str) -> str:
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)
    if p.returncode != 0:
        raise Abort(f"git {args[0]} failed: {p.stderr.decode('utf-8', 'replace').strip()}")
    return p.stdout.decode("utf-8")


def body(text: str) -> str:
    a, b = "<!-- DECL-BEGIN -->", "<!-- DECL-END -->"
    if text.count(a) != 1 or text.count(b) != 1:
        raise Abort("declaration markers not found exactly once")
    return text[text.index(a): text.index(b)]


def preflight(raw: Path, qa: Path | None) -> dict:
    """Order and version evidence. The data must have entered git after the declaration."""
    if raw.resolve() != RAW:
        raise Abort("the formal run reads the default directory only")
    if qa is None or not qa.resolve().is_file():
        raise Abort("--qa-review must name the qa-reviewer PASS record")
    if not cl.pinned_ok():
        raise Abort("range_lib.py or run_range_eval.py differs from the pinned version")
    months = [RAW / f"{m}.json" for m in cl.CONFIRM.months]
    for p in [DECL, qa.resolve(), *CODE, *months]:
        git("ls-files", "--error-unmatch", "--", str(p))
        if git("status", "--porcelain", "--", str(p)).strip():
            raise Abort(f"uncommitted change: {p.name}")
    rel = DECL.relative_to(ROOT).as_posix()
    now = body(DECL.read_text("utf-8"))
    adds: set[str] = set()
    for m in NEW_MONTHS:
        log = git("log", "--format=%H", "--", str(RAW / f"{m}.json")).split()
        adds.add(log[-1])
    for c in sorted(adds):
        if body(git("show", f"{c}^:{rel}")) != now:
            raise Abort(f"declaration changed after the data entered git in {c}")
    head = git("rev-parse", "HEAD").strip()
    git("merge-base", "--is-ancestor", head, REMOTE)
    return {"head": head, "data_commits": sorted(adds),
            "declaration_first_commit": git("log", "--format=%H", "--", str(DECL)).split()[-1],
            "declaration_body_sha256": hashlib.sha256(now.encode()).hexdigest(),
            "qa_review": str(qa),
            "code_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in CODE}}


def note(out: Path, stage: str, detail: str = "") -> None:
    """Append-only log of every attempt, including technical aborts."""
    out.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "stage": stage,
            "detail": detail}
    with (out / "attempts.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw-dir", type=Path, default=RAW)
    ap.add_argument("--out-dir", type=Path, default=HERE / "out")
    ap.add_argument("--qa-review", type=Path)
    ap.add_argument("--correction-review", type=Path,
                    help="approval for a corrected rerun; the first result is kept")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check-only", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.check_only:
        _, rep = cl.load(a.raw_dir)
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return 2 if rep["problems"] else 0
    formal = not a.dry_run
    out = a.out_dir
    try:
        first = HERE / "out"
        if formal and out.resolve() != first and not (
                a.correction_review and a.correction_review.is_file()
                and (first / "result.json").exists()):
            raise Abort("another --out-dir needs --correction-review and an existing result")
        if not formal and (not (a.raw_dir / "SYNTHETIC").is_file()
                           or out.resolve() == HERE / "out"):
            raise Abort("--dry-run needs a SYNTHETIC marker and a separate --out-dir")
        if (out / "result.json").exists():
            raise Abort("result.json already exists; the confirmation runs once")
        note(out, "start", "formal" if formal else "synthetic dry run")
        meta = preflight(a.raw_dir, a.qa_review) if formal else {"synthetic": True}
        if a.correction_review:
            meta["correction_review"] = str(a.correction_review)
        df, rep = cl.load(a.raw_dir)
        if rep["problems"]:
            # No score exists yet, so files may be completed from the same official
            # source and the run repeated; every attempt stays on record.
            note(out, "undecidable", f"{len(rep['problems'])} problem(s)")
            stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
            (out / f"undecidable_{stamp}.json").write_text(json.dumps(
                {"verdict": "undecidable", "meta": meta, "data": rep},
                ensure_ascii=False, indent=1), "utf-8")
            print("verdict: undecidable")
            for p in rep["problems"]:
                print(" ", p)
            return 2
        note(out, "computing", rep["combined_sha256"])
        doc, daily = cl.run(df)
        doc = {"meta": meta, "data": rep, **doc}
        keep = [c for c in daily.columns if c not in ("t", "seg") and not c.startswith("pb_")]
        text = json.dumps(doc, ensure_ascii=False, indent=1, default=lambda o: o.item())
        daily[keep].to_csv(out / "daily.csv", index=False, float_format="%.6f")
        (out / "result.json").write_text(text, "utf-8")
        note(out, "done", doc["verdict"])
    except Abort as e:
        print(f"abort (no result): {e}")
        if not (out / "result.json").exists():
            note(out, "abort", str(e))
        return 3
    except Exception as e:  # recorded, then re-raised: no result was written or shown
        note(out, "abort", f"{type(e).__name__}: {e}")
        raise
    print("verdict:", doc["verdict"], doc["gates_B"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
