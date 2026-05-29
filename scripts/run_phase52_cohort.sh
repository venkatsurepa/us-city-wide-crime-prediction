#!/usr/bin/env bash
# Phase 5.2 driver — train v15f on 11 remaining cohort cities (BOS already
# done in Phase 5.1). Each city's 5 seeds run in parallel; cities run
# sequentially in size order (small → large).
set -euo pipefail
ROOT="${RHYO_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
OUT_DIR="$ROOT/outputs/phase52_full_cohort_run/v15f_runs"
LOG_DIR="$ROOT/outputs/phase52_full_cohort_run/logs"
mkdir -p "$OUT_DIR" "$LOG_DIR"

CITIES_ORDER=(sea min den dc sfo san dal det phi chi nyc)
SEEDS=(1 2 3 4 5)

cd "$ROOT"
T0=$(date +%s)
for city in "${CITIES_ORDER[@]}"; do
  echo "=== $(date -Iseconds)  CITY=$city  (5 seeds in parallel) ==="
  T_CITY=$(date +%s)
  pids=()
  for s in "${SEEDS[@]}"; do
    python3 scripts/run_v15f_us.py --city "$city" --seed "$s" \
        --out-dir "$OUT_DIR" \
        > "$LOG_DIR/${city}_seed${s}.log" 2>&1 &
    pids+=($!)
  done
  # Wait for all 5 seeds; collect any non-zero exits
  failures=0
  for pid in "${pids[@]}"; do
    if ! wait "$pid"; then
      failures=$((failures+1))
    fi
  done
  T_END=$(date +%s)
  elapsed=$((T_END - T_CITY))
  if [ "$failures" -gt 0 ]; then
    echo "  CITY=$city  ELAPSED=${elapsed}s  FAILURES=$failures"
  else
    echo "  CITY=$city  ELAPSED=${elapsed}s  OK"
  fi
done
T_END=$(date +%s)
TOTAL=$((T_END - T0))
echo "=== DONE all cities, total wall-clock=${TOTAL}s ==="
