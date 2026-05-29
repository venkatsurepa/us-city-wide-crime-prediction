#!/usr/bin/env bash
# Chain the 3 strengthening-pass training campaigns sequentially (memory-safe
# on the shared box). Each writes to its own experiment dir; canonical Phase
# 5.x outputs are never touched.
set -uo pipefail
ROOT="${RHYO_REPO_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
cd "$ROOT"
NULL_AXES=pct_nh_black,pct_hispanic,pct_nh_asian,adi_natrank,median_hh_income,adi_suppressed_int

echo "########## CAMPAIGN 1/3: E2 NULL (10K, no axes) ##########"
bash scripts/run_experiment_cohort.sh outputs/experiment_e2_null/v15f_runs 10000 "$NULL_AXES"

echo "########## CAMPAIGN 2/3: R2 5K (full features) ##########"
bash scripts/run_experiment_cohort.sh outputs/experiment_r2_5k/v15f_runs 5000

echo "########## CAMPAIGN 3/3: R2 2.5K (full features) ##########"
bash scripts/run_experiment_cohort.sh outputs/experiment_r2_2_5k/v15f_runs 2500

echo "########## ALL TRAINING CAMPAIGNS COMPLETE $(date -Iseconds) ##########"
