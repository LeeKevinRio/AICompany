#!/usr/bin/env bash
# Reproduce Phase 0 of the dividend-adjustment trial (research prototype).
# Offline: no network access; reads only the cached official TWSE JSON files.
# Never opens .env* or *.db (guarded in the script).
set -euo pipefail
REPO="$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
HERE="$REPO/work/research/2026-12-16-含息試驗-phase0"
RAW="$REPO/work/research/2026-12-16-預測準確度盤點/data/raw"
PY="$REPO/apps/stock-desk/backend/.venv/bin/python"
WORK="$(mktemp -d)"
V5_REF=ad6eae4864b944c564026924b31c3a2be3275bff

# V5 regression anchor: product app/ at the inventory commit, extracted (no worktree).
mkdir -p "$WORK/v5ref"
git -C "$REPO" archive "$V5_REF" apps/stock-desk/backend/app \
  | tar -x -C "$WORK/v5ref" --exclude='*.db' --exclude='.env*'
(cd "$WORK" && "$PY" -I -B "$HERE/phase0_dividend_trial.py" v5 "$RAW" \
  "$WORK/v5ref/apps/stock-desk/backend" "$HERE/_v5_cards_TAIEX.csv")

# Main run (product code at HEAD). Exit code 2 = a gate failed (result voided).
(cd "$WORK" && "$PY" -I -B "$HERE/phase0_dividend_trial.py" main "$RAW" \
  "$REPO/apps/stock-desk/backend" "$HERE")
rm -rf "$WORK"
