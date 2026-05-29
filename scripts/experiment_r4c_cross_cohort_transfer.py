import os
#!/usr/bin/env python3
"""Experiment R4.c — cross-cohort transfer to LVMPD as target.

For each cohort source city (BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET,
NYC, DAL, SAN) and each LVMPD-trained band, apply the source-city
v15f model (averaged across 5 seeds) to LVMPD's test cells (R4.a bins
14-15: 2026-03..2026-04) and compute calibration_ratio + nonzero_pll_mean.

Inputs:
  outputs/phase51_smoke_test_run/v15f_runs/seed_X/bos/lgb_models/*.txt
    (BOS models, 3 bands)
  outputs/phase52_full_cohort_run/v15f_runs/seed_X/{city}/lgb_models/*.txt
    (11 other cohort cities)
  outputs/experiment_r4/lvm_v15f_runs/seed_X/seed_X/lvm/features_long.parquet
    (LVMPD features grid, same 20-col v15f feature set)

Outputs:
  outputs/experiment_r4/lvm_as_target_transfer.parquet      (per-(src,band) metrics)
  outputs/experiment_r4/lvm_transfer_difficulty.parquet     (per-band difficulty)
  outputs/experiment_r4/lvm_r4c_summary.json
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
COHORT_RUN_BOS = ROOT / "outputs/phase51_smoke_test_run/v15f_runs"
COHORT_RUN_OTHER = ROOT / "outputs/phase52_full_cohort_run/v15f_runs"
LVM_RUN_DIR = ROOT / "outputs/experiment_r4/lvm_v15f_runs"
OUT_TRANSFER = ROOT / "outputs/experiment_r4/lvm_as_target_transfer.parquet"
OUT_DIFFICULTY = ROOT / "outputs/experiment_r4/lvm_transfer_difficulty.parquet"
SUMMARY_JSON = ROOT / "outputs/experiment_r4/lvm_r4c_summary.json"

SOURCE_CITIES = ["bos", "sea", "min", "den", "chi", "dc", "sfo", "phi", "det", "nyc", "dal", "san"]
TEST_BINS = [14, 15]  # LVMPD 2026-03..2026-04
N_SEEDS = 5
N_BOOT = 1000

FEATURES_20 = [
    "log_pop_kontur",
    "lag_1", "lag_3", "lag_6",
    "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6",
    "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
    "pct_nh_black", "pct_hispanic", "pct_nh_asian",
    "adi_natrank", "median_hh_income", "adi_suppressed_int",
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4c")


def cohort_model_path(city: str, seed: int, band: str) -> Path:
    base = COHORT_RUN_BOS if city == "bos" else COHORT_RUN_OTHER
    return base / f"seed_{seed}" / city / "lgb_models" / f"{band}.txt"


def lvm_features_long(seed: int) -> Path:
    return LVM_RUN_DIR / f"seed_{seed}" / f"seed_{seed}" / "lvm" / "features_long.parquet"


def compute_pll_per_row(y, mu):
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_metrics(y, mu, n_boot, seed):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal_samples = np.zeros(n_boot)
    nz_pll_samples = np.full(n_boot, np.nan)
    pll_row = compute_pll_per_row(y, mu)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_b = y[idx]; mu_b = mu[idx]
        cal_samples[b] = y_b.sum() / max(mu_b.sum(), 1e-12)
        nz = y_b > 0
        if nz.any():
            nz_pll_samples[b] = pll_row[idx][nz].mean()
    return cal_samples, nz_pll_samples


def difficulty_score(cal_lo: float, cal_hi: float) -> int:
    """Phase 7 transfer-difficulty discretisation (per cohort spec).

    Score 0: well-calibrated in [0.85, 1.15]
    Score 1: soft-flag [0.70, 0.85) ∪ (1.15, 1.30]
    Score 2: off-flag [0.50, 0.70) ∪ (1.30, 1.50]
    Score 3: severely off (<0.50 or >1.50)

    We base the score on the calibration_ratio CI: take the worst-bounded value.
    """
    cal_mid = (cal_lo + cal_hi) / 2
    if 0.85 <= cal_mid <= 1.15:
        return 0
    if 0.70 <= cal_mid < 0.85 or 1.15 < cal_mid <= 1.30:
        return 1
    if 0.50 <= cal_mid < 0.70 or 1.30 < cal_mid <= 1.50:
        return 2
    return 3


def main():
    t0 = time.time()
    log.info("=== R4.c cross-cohort transfer to LVMPD ===")

    # Pre-load all 5 seeds of LVMPD features_long
    log.info("loading LVMPD features_long (5 seeds)...")
    lvm_grids = {}
    for s in range(1, N_SEEDS + 1):
        p = lvm_features_long(s)
        if not p.exists():
            log.warning("missing %s", p)
            continue
        g = pd.read_parquet(p)
        lvm_grids[s] = g[g["time_bin"].isin(TEST_BINS)].copy()
    log.info("loaded %d seeds of LVMPD features", len(lvm_grids))

    # All LVMPD bands available
    sample_grid = next(iter(lvm_grids.values()))
    lvm_bands = sorted(sample_grid["type"].unique())
    log.info("LVMPD bands in features_long: %s", lvm_bands)

    rows = []
    n_pairs = 0
    n_skipped = 0
    for src in SOURCE_CITIES:
        for band in lvm_bands:
            # Need all 5 seeds of source/band model
            booster_paths = [cohort_model_path(src, s, band) for s in range(1, N_SEEDS + 1)]
            missing = [p for p in booster_paths if not p.exists()]
            if missing:
                n_skipped += 1
                continue
            boosters = [lgb.Booster(model_file=str(p)) for p in booster_paths]

            # Pool predictions across seeds (LVMPD features_long is regenerated
            # per seed by run_v15f_us so we use each LVMPD seed's grid +
            # the matched-seed source model — same approach as cohort Phase 7).
            mu_pool = []
            y_pool = []
            n_cells_total = 0
            n_test_events_total = 0
            cell_keys = None
            for s in range(1, N_SEEDS + 1):
                lvm_grid = lvm_grids[s]
                band_grid = lvm_grid[lvm_grid["type"] == band].copy()
                if len(band_grid) == 0:
                    continue
                X = band_grid[FEATURES_20].values
                init = band_grid["log_pop_kontur"].values
                raw = boosters[s - 1].predict(X, raw_score=True)
                mu = np.exp(raw + init)
                y = band_grid["count"].values.astype(np.int64)
                mu_pool.append(mu); y_pool.append(y)
                if cell_keys is None:
                    cell_keys = band_grid["h3_cell"].astype(str).values
                    n_cells_total = int(len(band_grid))
                    n_test_events_total = int(y.sum())
            if not mu_pool:
                continue

            # Pool: mean prediction across seeds (since LVMPD's grid is identical
            # across seeds, y_pool stacks are identical too).
            mu_arr = np.mean(np.stack(mu_pool, axis=0), axis=0)
            y_arr = y_pool[0]  # all seeds have identical observed counts

            cal = float(y_arr.sum() / max(mu_arr.sum(), 1e-12))
            pll_row = compute_pll_per_row(y_arr.astype(float), mu_arr)
            nz = y_arr > 0
            nz_pll = float(pll_row[nz].mean()) if nz.any() else float("nan")

            cal_b, nz_pll_b = bootstrap_metrics(
                y_arr.astype(float), mu_arr, N_BOOT,
                seed=20260529 + abs(hash((src, band))) % (2 ** 31),
            )
            cal_lo = float(np.percentile(cal_b, 2.5))
            cal_hi = float(np.percentile(cal_b, 97.5))
            nz_lo = float(np.nanpercentile(nz_pll_b, 2.5))
            nz_hi = float(np.nanpercentile(nz_pll_b, 97.5))

            d = difficulty_score(cal_lo, cal_hi)
            rows.append({
                "source_city": src,
                "target_city": "lvm",
                "band": band,
                "n_test_cells": n_cells_total,
                "n_test_events": n_test_events_total,
                "calibration_ratio": cal,
                "calibration_ratio_ci_lo": cal_lo,
                "calibration_ratio_ci_hi": cal_hi,
                "nonzero_pll_mean": nz_pll,
                "nonzero_pll_mean_ci_lo": nz_lo,
                "nonzero_pll_mean_ci_hi": nz_hi,
                "difficulty_score": d,
            })
            n_pairs += 1

    if not rows:
        log.error("no transfer pairs produced")
        return

    transfer = pd.DataFrame(rows)
    transfer.to_parquet(OUT_TRANSFER, index=False)
    log.info("wrote %d (source, band) transfer rows to %s", len(transfer), OUT_TRANSFER)

    # Per-band transfer difficulty
    band_rows = []
    for band, sub in transfer.groupby("band"):
        band_rows.append({
            "band": band,
            "n_sources": int(len(sub)),
            "mean_calibration": float(sub["calibration_ratio"].mean()),
            "median_calibration": float(sub["calibration_ratio"].median()),
            "min_calibration": float(sub["calibration_ratio"].min()),
            "max_calibration": float(sub["calibration_ratio"].max()),
            "mean_difficulty_score": float(sub["difficulty_score"].mean()),
            "pct_score_0": float((sub["difficulty_score"] == 0).mean() * 100),
            "pct_score_1": float((sub["difficulty_score"] == 1).mean() * 100),
            "pct_score_2": float((sub["difficulty_score"] == 2).mean() * 100),
            "pct_score_3": float((sub["difficulty_score"] == 3).mean() * 100),
            "pct_score_2_or_higher": float((sub["difficulty_score"] >= 2).mean() * 100),
        })
    diff = pd.DataFrame(band_rows)
    diff.to_parquet(OUT_DIFFICULTY, index=False)

    summary = {
        "wall_clock_sec": round(time.time() - t0, 1),
        "n_transfer_pairs_attempted": n_pairs + n_skipped,
        "n_transfer_pairs_computed": n_pairs,
        "n_skipped_pairs_no_model": n_skipped,
        "n_source_cities": len(SOURCE_CITIES),
        "n_target_bands": len(lvm_bands),
        "mean_difficulty_overall": float(transfer["difficulty_score"].mean()),
        "pct_difficulty_2_or_higher": float((transfer["difficulty_score"] >= 2).mean() * 100),
        "lvm_test_bins": TEST_BINS,
    }
    with open(SUMMARY_JSON, "w") as fh:
        json.dump(summary, fh, indent=2)

    log.info("=== R4.c per-band difficulty summary ===")
    print(diff[["band", "n_sources", "mean_calibration", "mean_difficulty_score", "pct_score_2_or_higher"]].to_string(index=False))
    log.info("DONE in %.1fs", time.time() - t0)


if __name__ == "__main__":
    main()
