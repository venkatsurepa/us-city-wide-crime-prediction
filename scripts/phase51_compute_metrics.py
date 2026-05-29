import os
"""Phase 5.1 D3 — compute calibration_ratio + nonzero_pll_mean per (seed, band)
with 1000-resample cell-level bootstrap CIs.

For each (seed, band) (BOS only):
  1. Load features_long.parquet + trained LGB model
  2. Filter to test bins (e3b_interleaved on the city's bin set)
  3. Predict mu on test rows (init_score = log_pop_kontur)
  4. Compute calibration_ratio = sum(y) / sum(mu)
  5. Compute nonzero_pll_mean = mean over rows with y>0 of y*log(mu) - mu - log(y!)
  6. Bootstrap CIs: 1000 cell-level resamples per (seed, band)

Aggregate across seeds:
  - point estimate = mean over 5 seeds
  - 95% CI = 2.5/97.5 percentile of 5000 bootstrapped values pooled

Output: outputs/phase51_smoke_test_run/metrics_per_seed_band.json
        outputs/phase51_smoke_test_run/per_seed_point_estimates.parquet
        outputs/phase51_smoke_test_run/smoke_metrics.parquet
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RUN_DIR = ROOT / "outputs/phase51_smoke_test_run/v15f_runs"
OUT_DIR = ROOT / "outputs/phase51_smoke_test_run"
SEEDS = [1, 2, 3, 4, 5]
CITY = "bos"
BANDS = ["larceny_theft", "property_destruction_vandalism", "simple_assault"]
N_BOOT = 1000

# E3.b bin indices for the canonical US window (start = 2023-05).
# Val = Q4 of yrs 1 + 2 = calendar Oct/Nov/Dec → bins 5,6,7 (yr 1) + 17,18,19 (yr 2).
# Test = year 3 = bins 24..35 (truncated to whatever survives partial-bin exclusion).
US_E3B_VAL_BINS = {5, 6, 7, 17, 18, 19}
US_E3B_TEST_BINS = set(range(24, 36))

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


def compute_pll_per_row(y: np.ndarray, mu: np.ndarray) -> np.ndarray:
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_cis(y: np.ndarray, mu: np.ndarray, n_boot: int = N_BOOT, seed: int = 0):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal_samples = np.zeros(n_boot)
    nz_pll_samples = np.zeros(n_boot)
    pll_per_row = compute_pll_per_row(y, mu)
    nz_mask_base = y > 0
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_b = y[idx]
        mu_b = mu[idx]
        cal_samples[b] = y_b.sum() / max(mu_b.sum(), 1e-12)
        pll_b = pll_per_row[idx]
        nz = (y_b > 0)
        nz_pll_samples[b] = pll_b[nz].mean() if nz.any() else np.nan
    return cal_samples, nz_pll_samples


def evaluate_seed_band(seed: int, band: str) -> dict:
    seed_dir = RUN_DIR / f"seed_{seed}" / CITY
    feat_path = seed_dir / "features_long.parquet"
    model_path = seed_dir / "lgb_models" / f"{band}.txt"
    if not feat_path.exists():
        raise FileNotFoundError(feat_path)
    if not model_path.exists():
        raise FileNotFoundError(model_path)

    grid = pd.read_parquet(feat_path)
    sub = grid[grid["type"] == band].copy()
    # Filter to test bins (canonical e3b_interleaved bin indices)
    test = sub[sub["time_bin"].isin(US_E3B_TEST_BINS)]
    if len(test) == 0:
        raise RuntimeError(f"empty test for seed={seed} band={band}")

    booster = lgb.Booster(model_file=str(model_path))
    X_test = test[FEATURES].values
    init = test["log_pop_kontur"].values
    raw = booster.predict(X_test, raw_score=True)
    mu = np.exp(raw + init)
    y = test["count"].values.astype(np.int64)

    cal_ratio = y.sum() / max(mu.sum(), 1e-12)
    pll_row = compute_pll_per_row(y.astype(float), mu)
    nz = (y > 0)
    nz_pll = float(pll_row[nz].mean()) if nz.any() else float("nan")
    all_pll = float(pll_row.mean())

    # Bootstrap
    cal_b, nz_pll_b = bootstrap_cis(y.astype(float), mu, n_boot=N_BOOT, seed=seed * 1009)
    return {
        "seed": seed,
        "band": band,
        "n_test_cells": int(len(test)),
        "n_test_events": int(y.sum()),
        "sum_y": int(y.sum()),
        "sum_mu": float(mu.sum()),
        "calibration_ratio": float(cal_ratio),
        "nonzero_pll_mean": nz_pll,
        "all_pll_mean": all_pll,
        "n_nonzero_cells": int(nz.sum()),
        "cal_boot": cal_b.tolist(),
        "nz_pll_boot": nz_pll_b.tolist(),
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Phase 5.1 metrics: {len(SEEDS)} seeds × {len(BANDS)} bands × {N_BOOT} bootstrap resamples")
    t0 = time.time()

    rows = []
    for seed in SEEDS:
        for band in BANDS:
            try:
                r = evaluate_seed_band(seed, band)
                rows.append(r)
                print(
                    f"  seed={seed} {band:32}  n_test={r['n_test_cells']:>5}  "
                    f"sum_y={r['sum_y']:>5}  sum_mu={r['sum_mu']:>8.1f}  "
                    f"cal={r['calibration_ratio']:.4f}  nz_pll={r['nonzero_pll_mean']:.4f}  "
                    f"all_pll={r['all_pll_mean']:.4f}",
                    flush=True,
                )
            except Exception as e:
                print(f"  seed={seed} {band}: FAILED — {e}", flush=True)

    # Per-(seed, band) point estimates
    point = (
        pd.DataFrame([{k: v for k, v in r.items() if k not in ("cal_boot", "nz_pll_boot")} for r in rows])
    )
    point.to_parquet(OUT_DIR / "per_seed_point_estimates.parquet", index=False)
    print(f"\nwrote per_seed_point_estimates.parquet ({len(point):,} rows)")

    # Aggregate across seeds: pool bootstrap samples (5 seeds × 1000 = 5000 per (band, metric))
    # 95% CI = 2.5 / 97.5 percentile of pooled
    agg_rows = []
    for band in BANDS:
        seed_rows = [r for r in rows if r["band"] == band]
        if not seed_rows:
            continue
        cal_pt = float(np.mean([r["calibration_ratio"] for r in seed_rows]))
        nz_pt = float(np.mean([r["nonzero_pll_mean"] for r in seed_rows]))
        all_pt = float(np.mean([r["all_pll_mean"] for r in seed_rows]))
        cal_pool = np.concatenate([r["cal_boot"] for r in seed_rows])
        nz_pool = np.concatenate([r["nz_pll_boot"] for r in seed_rows])
        agg_rows.append({
            "band": band,
            "n_seeds": len(seed_rows),
            "n_bootstrap_pooled": int(len(cal_pool)),
            "calibration_ratio_mean": cal_pt,
            "calibration_ratio_ci_lo": float(np.percentile(cal_pool, 2.5)),
            "calibration_ratio_ci_hi": float(np.percentile(cal_pool, 97.5)),
            "nonzero_pll_mean": nz_pt,
            "nonzero_pll_mean_ci_lo": float(np.percentile(nz_pool, 2.5)),
            "nonzero_pll_mean_ci_hi": float(np.percentile(nz_pool, 97.5)),
            "all_pll_mean": all_pt,
            "seed_pll_min": float(min(r["all_pll_mean"] for r in seed_rows)),
            "seed_pll_max": float(max(r["all_pll_mean"] for r in seed_rows)),
            "seed_pll_spread": float(max(r["all_pll_mean"] for r in seed_rows) - min(r["all_pll_mean"] for r in seed_rows)),
        })
    smoke = pd.DataFrame(agg_rows)
    smoke.to_parquet(OUT_DIR / "smoke_metrics.parquet", index=False)
    print(f"wrote smoke_metrics.parquet ({len(smoke):,} rows)")

    print("\nFinal per-(BOS, band) metrics (mean across 5 seeds + 95% CI):")
    pd.set_option("display.width", 200)
    print(smoke.to_string(index=False))

    # Save JSON copy (without the huge bootstrap arrays, for at-a-glance review)
    summary = {
        "agg": agg_rows,
        "per_seed": [{k: v for k, v in r.items() if k not in ("cal_boot", "nz_pll_boot")} for r in rows],
        "n_seeds": len(SEEDS),
        "n_bands_trained": len(BANDS),
        "n_bands_skipped_below_threshold": 11 - len(BANDS),
        "elapsed_s": round(time.time() - t0, 2),
    }
    (OUT_DIR / "metrics_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"wrote metrics_summary.json  •  elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
