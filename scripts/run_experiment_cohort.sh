#!/usr/bin/env bash
# Generic v15f cohort driver for the strengthening-pass experiments (E2 + R2).
# Trains all 12 cohort cities, 5 seeds each (5 seeds parallel per city, cities
# sequential small->large). Does NOT touch canonical Phase 5.x outputs.
#
# Usage:
#   run_experiment_cohort.sh <OUT_DIR> <MIN_EVENTS> [EXCLUDE_FEATURES]
#     OUT_DIR          : .../v15f_runs target
#     MIN_EVENTS       : band-participation threshold (10000 / 5000 / 2500)
#     EXCLUDE_FEATURES : optional comma list withheld from training (E2 NULL)
set -uo pipefail
ROOT="${RHYO_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
OUT_DIR="$1"
MIN_EVENTS="$2"
EXCLUDE="${3:-}"
LOG_DIR="$(dirname "$OUT_DIR")/logs"
mkdir -p "$OUT_DIR" "$LOG_DIR"

# small -> large so memory peak is back-loaded onto otherwise-idle late stages
CITIES_ORDER=(bos sea min den dc sfo san dal det phi chi nyc)
SEEDS=(1 2 3 4 5)

EXCL_ARG=()
if [ -n "$EXCLUDE" ]; then EXCL_ARG=(--exclude-features "$EXCLUDE"); fi

cd "$ROOT"
T0=$(date +%s)
echo "=== START $(date -Iseconds)  OUT=$OUT_DIR  MIN_EVENTS=$MIN_EVENTS  EXCLUDE='${EXCLUDE}' ==="
total_fail=0
for city in "${CITIES_ORDER[@]}"; do
  T_CITY=$(date +%s)
  pids=()
  for s in "${SEEDS[@]}"; do
    python3 scripts/run_v15f_us.py --city "$city" --seed "$s" \
        --out-dir "$OUT_DIR" --min-events "$MIN_EVENTS" "${EXCL_ARG[@]}" \
        > "$LOG_DIR/${city}_seed${s}.log" 2>&1 &
    pids+=($!)
  done
  failures=0
  for pid in "${pids[@]}"; do
    if ! wait "$pid"; then failures=$((failures+1)); fi
  done
  total_fail=$((total_fail+failures))
  elapsed=$(( $(date +%s) - T_CITY ))
  if [ "$failures" -gt 0 ]; then
    echo "  CITY=$city  ELAPSED=${elapsed}s  FAILURES=$failures"
  else
    echo "  CITY=$city  ELAPSED=${elapsed}s  OK"
  fi
done
TOTAL=$(( $(date +%s) - T0 ))
echo "=== DONE OUT=$OUT_DIR  total_wall=${TOTAL}s  total_failures=${total_fail} ==="
