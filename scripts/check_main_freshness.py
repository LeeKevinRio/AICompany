#!/usr/bin/env python3
"""Report employee-line changes that live on remote branches but not on origin/main.

main is the single source of truth for employee capabilities (agents, skills,
commands, charter). Before a new product branch is cut from main, run this to
make sure no reviewed-or-pending employee change is stranded on a chore branch
or was edited directly on a product branch.

It never touches the work tree or refs; `git merge-tree --write-tree` only adds
unreferenced objects to the object database, which `git gc` reclaims.
Run `git fetch origin --prune` first so the remote refs are current.

Exit codes: 0 = main is fresh, 1 = pending employee changes found,
2 = git error or a branch could not be checked (never reported as fresh).
"""
from __future__ import annotations

import argparse
import fnmatch
import subprocess
import sys

MAIN = "origin/main"

# Paths that make up the employee line. Product ADRs under docs/adr/ are
# intentionally excluded: product branches legitimately add their own ADRs.
EMPLOYEE_PATHS = (
    ".claude",
    "CLAUDE.md",
    "回報格式.md",
    "docs/org-chart.md",
    "docs/handoff-protocol.md",
    "scripts/validate_agents.py",
    "scripts/check_main_freshness.py",
)

# Branch families scanned by default. Topic branches cut from a product branch
# inherit the product's drift and would only repeat it, so they are opt-in (--all).
DEFAULT_PATTERNS = ("origin/chore/agent-*", "origin/chore/skill-*", "origin/product/*")

# Files a product branch may override for itself without upstreaming:
# its own permission prompts and its own preview/dev-server launch config.
PRODUCT_LOCAL_OVERRIDES = {".claude/settings.json", ".claude/launch.json"}


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def tree_entries(treeish: str) -> dict[str, str]:
    """Map employee-path files to blob ids for a tree-ish (commit or tree id)."""
    out = git("ls-tree", "-r", treeish, "--", *EMPLOYEE_PATHS)
    entries = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        entries[path] = meta.split()[2]
    return entries


def is_employee_path(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in EMPLOYEE_PATHS)


def remote_branches() -> list[str]:
    out = git("for-each-ref", "--format=%(refname:short)", "refs/remotes/origin")
    return [b for b in out.split() if b not in (MAIN, "origin/HEAD", "origin")]


def pending_files(branch: str) -> tuple[list[str], set[str]]:
    """Employee files that merging the branch into main would change.

    A virtual three-way merge (git merge-tree; the work tree and refs are
    left untouched) treats squash-merged or otherwise already-applied work as
    merged, even when main has since moved on. Returns (changed files, the
    subset that conflicts); a conflict may be work already merged in another
    form, so it needs a human look rather than an automatic verdict.
    """
    result = subprocess.run(
        ["git", "-c", "core.quotepath=false", "merge-tree", "--write-tree", "--name-only", MAIN, branch],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(f"git merge-tree: {result.stderr.strip()}")
    lines = result.stdout.splitlines()
    if not lines:
        raise RuntimeError("git merge-tree: empty output")
    merged_tree = lines[0].strip()
    conflicted = set()
    if result.returncode == 1:
        # After the tree id: conflicted file names, a blank line, then messages.
        for line in lines[1:]:
            if not line:
                break
            conflicted.add(line)
    before = tree_entries(MAIN)
    after = tree_entries(merged_tree)
    changed = {f for f in before.keys() | after.keys() if before.get(f) != after.get(f)}
    conflicted = {f for f in conflicted if is_employee_path(f)}
    return sorted(changed | conflicted), conflicted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--all", action="store_true", help="scan every remote branch, not just the default families"
    )
    args = parser.parse_args()

    try:
        git("rev-parse", "--verify", "--quiet", MAIN)
        branches = remote_branches()
    except RuntimeError as exc:
        print(f"check_main_freshness: {exc}", file=sys.stderr)
        return 2

    if not args.all:
        branches = [b for b in branches if any(fnmatch.fnmatch(b, p) for p in DEFAULT_PATTERNS)]

    blocking: list[tuple[str, list[str], set[str]]] = []
    informational: list[tuple[str, list[str]]] = []
    skipped: list[str] = []
    for branch in sorted(branches):
        try:
            files, conflicted = pending_files(branch)
        except RuntimeError as exc:
            print(f"check_main_freshness: cannot check {branch}: {exc}", file=sys.stderr)
            skipped.append(branch)
            continue
        if not files:
            continue
        if branch.startswith("origin/product/"):
            local = [f for f in files if f in PRODUCT_LOCAL_OVERRIDES]
            files = [f for f in files if f not in PRODUCT_LOCAL_OVERRIDES]
            if local:
                informational.append((branch, local))
        if files:
            blocking.append((branch, files, conflicted))

    for branch, files in informational:
        print(f"[INFO] {branch} 有產品線自訂覆寫（不需回推 main）：{', '.join(files)}")

    if skipped:
        print(f"[ERROR] 有 {len(skipped)} 支分支無法檢查（見 stderr），不能判定 main 為最新：")
        for branch in skipped:
            print(f"- {branch}")

    if not blocking:
        if skipped:
            return 2
        print(f"[OK] {MAIN} 已包含所有掃描分支上的員工能力。")
        return 0

    print(f"[PENDING] 以下員工能力不在 {MAIN}，開新產品前應先合回 main：")
    for branch, files, conflicted in blocking:
        hint = "產品線直接改了員工檔，需另開 chore/agent-* 回推" if branch.startswith(
            "origin/product/"
        ) else "待審查後合回 main，或明確廢棄"
        print(f"- {branch}（{hint}）")
        for f in files:
            note = "（衝突：可能已以其他形式合入，需人工確認）" if f in conflicted else ""
            print(f"    {f}{note}")
    return 2 if skipped else 1


if __name__ == "__main__":
    sys.exit(main())
