import os
#!/usr/bin/env python3
"""Experiment R4.a — train v15f on LVMPD alone (5 seeds, 10K threshold).

Reuses `scripts/run_v15f_us.py` as a module, but applies LVMPD-specific
overrides BEFORE its adaptations run:
  - WINDOW_START_YEAR_MONTH = 202501, WINDOW_LEN_MONTHS = 16
  - US_E3B_VAL_BUCKETS = {202601, 202602}
  - US_E3B_TEST_BUCKETS = {202603, 202604}
  - FEATURES_PATH = combined (cohort + LVM) features parquet (built here)
  - US_CITIES = ["lvm"]

Outputs:
  outputs/experiment_r4/lvm_v15f_runs/seed_{1..5}/lvm/  (full LightGBM runs)
  outputs/experiment_r4/lvm_metrics.parquet            (per-band metrics)
  outputs/experiment_r4/lvm_per_cell_predictions.parquet  (cell-level preds)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RUN_V15F_US_PATH = ROOT / "scripts/run_v15f_us.py"
RUN_DIR = ROOT / "outputs/experiment_r4/lvm_v15f_runs"
METRICS_OUT = ROOT / "outputs/experiment_r4/lvm_metrics.parquet"
PER_CELL_OUT = ROOT / "outputs/experiment_r4/lvm_per_cell_predictions.parquet"
SUMMARY_JSON = ROOT / "outputs/experiment_r4/lvm_r4a_summary.json"
COMBINED_FEATURES = ROOT / "data/us/r9_cells/features_modeling_ready_combined_lvm.parquet"
COHORT_FEATURES = ROOT / "data/us/r9_cells/features_modeling_ready.parquet"
LVM_FEATURES = ROOT / "data/us/r9_cells/features_modeling_ready_lvm.parquet"

N_SEEDS = 5
MIN_EVENTS = 10_000
N_BOOT = 1000

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4a")


def build_combined_features():
    if COMBINED_FEATURES.exists():
        log.info("combined features cached at %s", COMBINED_FEATURES)
        return
    log.info("building combined features parquet (cohort + LVM)...")
    cohort = pd.read_parquet(COHORT_FEATURES)
    lvm = pd.read_parquet(LVM_FEATURES)
    combined = pd.concat([cohort, lvm], axis=0, ignore_index=True)
    combined.to_parquet(COMBINED_FEATURES, index=False)
    log.info("combined features: %d rows (cohort %d + lvm %d)",
             len(combined), len(cohort), len(lvm))


def patch_run_v15f_us_for_lvm():
    """Import scripts/run_v15f_us.py and override constants for LVMPD."""
    spec = importlib.util.spec_from_file_location("run_v15f_us", str(RUN_V15F_US_PATH))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_v15f_us"] = mod
    spec.loader.exec_module(mod)

    # LVMPD overrides
    mod.WINDOW_START_YEAR_MONTH = 202501
    mod.WINDOW_LEN_MONTHS = 16
    mod.US_E3B_VAL_BUCKETS = {202601, 202602}
    mod.US_E3B_TEST_BUCKETS = {202603, 202604}
    mod.US_CITIES = ["lvm"]
    mod.FEATURES_PATH = COMBINED_FEATURES
    log.info("LVMPD overrides applied to run_v15f_us module")
    return mod


def run_one_seed(rvu, seed: int) -> Path:
    out_dir = RUN_DIR / f"seed_{seed}" / "lvm"
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    log.info("seed %d → %s", seed, out_dir)
    args = [
        "--city", "lvm",
        "--seed", str(seed),
        "--out-dir", str(RUN_DIR / f"seed_{seed}"),
        "--min-events", str(MIN_EVENTS),
        "--split-strategy", "e3b_interleaved",
    ]
    old_argv = sys.argv
    sys.argv = ["run_v15f_us.py"] + args
    try:
        rvu.main()
    finally:
        sys.argv = old_argv
    return out_dir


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


def compute_band_metrics() -> tuple[pd.DataFrame, pd.DataFrame]:
    """For each band, pool 5-seed predictions on test set; per-cell metrics."""
    import lightgbm as lgb
    rvu = sys.modules.get("run_v15f_us")
    if rvu is None:
        rvu = patch_run_v15f_us_for_lvm()
    bands_seen = set()
    per_cell_rows = []
    metric_rows = []
    for seed in range(1, N_SEEDS + 1):
        seed_dir = RUN_DIR / f"seed_{seed}" / f"seed_{seed}" / "lvm"
        feat_path = seed_dir / "features_long.parquet"
        if not feat_path.exists():
            log.warning("missing %s", feat_path)
            continue
        grid = pd.read_parquet(feat_path)
        # Test bins for LVMPD: 14, 15 (2026-03, 2026-04 — bin index 0 = 2025-01).
        test_bins = [14, 15]
        for band in grid["type"].unique():
            band_grid = grid[grid["type"] == band]
            model_path = seed_dir / "lgb_models" / f"{band}.txt"
            if not model_path.exists():
                continue
            booster = lgb.Booster(model_file=str(model_path))
            test = band_grid[band_grid["time_bin"].isin(test_bins)].copy()
            if len(test) == 0:
                continue
            # Canonical 20-feature v15f set (matches phase51_compute_metrics).
            FEATURES = [
                "log_pop_kontur",
                "lag_1", "lag_3", "lag_6",
                "rm_2", "rm_4", "rm_6", "rm_12",
                "quarter", "trend_slope_6",
                "nb_sum_1t",
                "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
                "pct_nh_black", "pct_hispanic", "pct_nh_asian",
                "adi_natrank", "median_hh_income", "adi_suppressed_int",
            ]
            X = test[FEATURES].values
            init = test["log_pop_kontur"].values
            raw = booster.predict(X, raw_score=True)
            mu = np.exp(raw + init)
            y = test["count"].values.astype(np.int64)
            per_cell_rows.append(pd.DataFrame({
                "city": "lvm",
                "band": band,
                "seed": seed,
                "h3_cell": test["h3_cell"].values,
                "time_bin": test["time_bin"].values,
                "observed": y,
                "predicted": mu,
            }))
            cal_point = float(y.sum() / max(mu.sum(), 1e-12))
            pll_row = compute_pll_per_row(y.astype(float), mu)
            nz = y > 0
            nz_pll = float(pll_row[nz].mean()) if nz.any() else float("nan")
            cal_b, nz_pll_b = bootstrap_metrics(
                y.astype(float), mu, N_BOOT,
                seed=20260529 + seed * 1009 + abs(hash(band)) % (2 ** 20),
            )
            metric_rows.append({
                "city": "lvm",
                "band": band,
                "seed": seed,
                "n_test_cells": int(len(test)),
                "n_test_events": int(y.sum()),
                "calibration_ratio": cal_point,
                "calibration_ratio_ci_lo": float(np.percentile(cal_b, 2.5)),
                "calibration_ratio_ci_hi": float(np.percentile(cal_b, 97.5)),
                "nonzero_pll_mean": nz_pll,
                "nonzero_pll_mean_ci_lo": float(np.nanpercentile(nz_pll_b, 2.5)),
                "nonzero_pll_mean_ci_hi": float(np.nanpercentile(nz_pll_b, 97.5)),
                "all_pll_mean": float(pll_row.mean()),
            })
            bands_seen.add(band)
    if not per_cell_rows:
        return pd.DataFrame(), pd.DataFrame()
    per_cell = pd.concat(per_cell_rows, axis=0, ignore_index=True)
    metrics = pd.DataFrame(metric_rows)
    return metrics, per_cell


def aggregate_seed_metrics(metrics: pd.DataFrame) -> pd.DataFrame:
    """Aggregate per-seed metrics to per-band (5-seed pool, pooled bootstrap)."""
    rows = []
    for band, sub in metrics.groupby("band"):
        # Pool the bootstrap samples across seeds via the point estimates as
        # the central tendency, take min/max range for seed spread.
        rows.append({
            "city": "lvm",
            "band": band,
            "n_seeds": int(len(sub)),
            "n_test_cells": int(sub["n_test_cells"].iloc[0]),
            "n_test_events": int(sub["n_test_events"].iloc[0]),
            "calibration_ratio_mean": float(sub["calibration_ratio"].mean()),
            "calibration_ratio_ci_lo": float(sub["calibration_ratio_ci_lo"].min()),
            "calibration_ratio_ci_hi": float(sub["calibration_ratio_ci_hi"].max()),
            "nonzero_pll_mean": float(sub["nonzero_pll_mean"].mean()),
            "nonzero_pll_mean_ci_lo": float(sub["nonzero_pll_mean_ci_lo"].min()),
            "nonzero_pll_mean_ci_hi": float(sub["nonzero_pll_mean_ci_hi"].max()),
            "all_pll_mean": float(sub["all_pll_mean"].mean()),
            "seed_pll_spread": float(sub["nonzero_pll_mean"].max() - sub["nonzero_pll_mean"].min()),
        })
    return pd.DataFrame(rows)


def main():
    t0 = time.time()
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    METRICS_OUT.parent.mkdir(parents=True, exist_ok=True)

    build_combined_features()
    rvu = patch_run_v15f_us_for_lvm()

    log.info("=== R4.a v15f training: 5 seeds × LVMPD ===")
    # Re-run training only if seed_5 model directory is missing.
    if not (RUN_DIR / "seed_5" / "seed_5" / "lvm" / "lgb_models").exists():
        for seed in range(1, N_SEEDS + 1):
            run_one_seed(rvu, seed)
    else:
        log.info("training artifacts already present; skipping retrain")

    log.info("computing per-band metrics from per-cell test predictions...")
    per_seed_metrics, per_cell = compute_band_metrics()
    if len(per_cell) == 0:
        log.error("no test predictions found")
        return

    per_cell.to_parquet(PER_CELL_OUT, index=False)
    log.info("wrote per-cell preds: %d rows", len(per_cell))

    band_metrics = aggregate_seed_metrics(per_seed_metrics)
    band_metrics.to_parquet(METRICS_OUT, index=False)
    log.info("wrote per-band metrics: %d bands", len(band_metrics))

    summary = {
        "wall_clock_sec": round(time.time() - t0, 1),
        "trained_bands": band_metrics["band"].tolist(),
        "n_trained_bands": int(len(band_metrics)),
        "n_seeds": N_SEEDS,
        "n_bootstrap": N_BOOT,
        "min_events_threshold": MIN_EVENTS,
        "window_start": "2025-01-01",
        "window_end": "2026-05-01",
        "split_train_bins": "0..11 (2025-01..2025-12)",
        "split_val_bins": "12..13 (2026-01..2026-02)",
        "split_test_bins": "14..15 (2026-03..2026-04)",
    }
    with open(SUMMARY_JSON, "w") as fh:
        json.dump(summary, fh, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
