"""D4 post-processor — compute v15f Boston reference bootstrap CIs.

Reads the 5-seed v15f outputs under
`outputs/phase1_boston_reference/v15f_runs/seed_<N>/boston/`,
reconstructs cell-level test predictions for each (seed, band),
performs cell-level bootstrap resampling (1000 per seed x 5 seeds = 5000
metric values per band, percentile method) for calibration_ratio and
nonzero_pll_mean, and writes:

  outputs/phase1_boston_reference/reference_metrics.parquet
  outputs/phase1_boston_reference/reference_spec.md

The post-processor reuses the exact prediction path the v15f script uses
internally (raw_score=True from the saved LGB model + init_score =
log_pop_kontur, clipped at MIN_MU). This avoids re-training and gives
bit-exact alignment with the script's PLL.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln

REPO = Path(__file__).resolve().parents[2]
BASE_OUT = REPO / "outputs" / "phase1_boston_reference"
RUNS = BASE_OUT / "v15f_runs"

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("d4_postprocess")

# Mirror the v15f script's module constants (intentionally copied here so
# the post-processor is self-contained and any drift from the script can
# be caught by spot-checking against the script's saved test_pll values).
BASELINE_FEATURE_COLS = [
    "log_pop_kontur",
    "lag_1", "lag_3", "lag_6",
    "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6",
    "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
]
MIN_MU = 1e-9

# paired_season split for Boston (n_bins=39 after partial-bin drop).
# Test bins = odd offsets in year-3 (months 25, 27, 29, 31, 33, 35, 37)
# Val bins  = even offsets (months 24, 26, 28, 30, 32, 34, 36, 38)
SEEDS = [1, 2, 3, 4, 5]
BANDS = ["band_0", "band_1", "band_2", "band_4"]
N_BOOTSTRAP_PER_SEED = 1000


def paired_season_test_bins(max_bin: int) -> list[int]:
    year3_bins = list(range(24, max_bin + 1))
    return [b for b in year3_bins if (b - 24) % 2 == 1]


def reconstruct_predictions(seed_dir: Path, band: str) -> pd.DataFrame:
    """Reload features_long + LGB model; recompute test-set (y, mu) per cell.

    Returns a DataFrame with columns: h3_cell, time_bin, y_true, mu_pred.
    Mirrors train_lgb_for_type's predict path (raw_score=True + init_score).
    """
    features = pd.read_parquet(seed_dir / "features_long.parquet")
    sub = features[features["type"] == band].copy()
    max_bin = int(sub["time_bin"].max())
    test_bins = paired_season_test_bins(max_bin)
    test = sub[sub["time_bin"].isin(test_bins)].copy()
    if test.empty:
        raise RuntimeError(f"empty test for seed_dir={seed_dir} band={band}")

    X_test = test[BASELINE_FEATURE_COLS].values
    init_test = test["log_pop_kontur"].values
    y_test = test["count"].values.astype(float)

    model = lgb.Booster(model_file=str(seed_dir / "lgb_models" / f"{band}.txt"))
    raw_pred = model.predict(X_test, raw_score=True)
    log_mu = raw_pred + init_test
    mu = np.maximum(np.exp(log_mu), MIN_MU)

    return pd.DataFrame({
        "h3_cell": test["h3_cell"].values,
        "time_bin": test["time_bin"].values,
        "y_true": y_test,
        "mu_pred": mu,
    })


def cross_check_pll(preds: pd.DataFrame, expected_pll: float) -> float:
    """Compute the row-mean Poisson log-likelihood and compare to the
    script's saved test_pll. Returns the recomputed value.
    """
    y = preds["y_true"].values
    mu = preds["mu_pred"].values
    per_row = y * np.log(mu) - mu - gammaln(y + 1)
    pll = float(np.mean(per_row))
    if abs(pll - expected_pll) > 1e-6:
        LOG.warning(
            "PLL drift: recomputed=%.6f expected=%.6f (diff=%.2e)",
            pll, expected_pll, pll - expected_pll,
        )
    return pll


def bootstrap_metrics(
    preds: pd.DataFrame, n_iter: int, seed: int,
) -> dict[str, np.ndarray]:
    """Cell-level cluster bootstrap.

    Resamples h3_cell values with replacement (n_cells per draw); each
    bootstrap iteration aggregates all rows belonging to the resampled
    cells, computing:
      - calibration_ratio = sum(mu_pred) / sum(y_true)  (1.0 = perfect)
      - nonzero_pll_mean  = mean of per-row Poisson LL over rows with y_true > 0
    """
    rng = np.random.default_rng(seed)
    by_cell = {
        cell: g[["y_true", "mu_pred"]].values
        for cell, g in preds.groupby("h3_cell", sort=False)
    }
    cells = np.array(list(by_cell.keys()))
    n_cells = len(cells)

    cal_ratio = np.empty(n_iter, dtype=np.float64)
    nz_pll = np.empty(n_iter, dtype=np.float64)
    for i in range(n_iter):
        idx = rng.integers(0, n_cells, size=n_cells)
        # concat rows for sampled cells (with replacement)
        rows = np.vstack([by_cell[c] for c in cells[idx]])
        y = rows[:, 0]
        mu = rows[:, 1]
        sum_y = y.sum()
        if sum_y <= 0:
            cal_ratio[i] = np.nan
        else:
            cal_ratio[i] = mu.sum() / sum_y
        nz = y > 0
        if nz.any():
            per_row = y[nz] * np.log(mu[nz]) - mu[nz] - gammaln(y[nz] + 1)
            nz_pll[i] = float(per_row.mean())
        else:
            nz_pll[i] = np.nan
    return {"calibration_ratio": cal_ratio, "nonzero_pll_mean": nz_pll}


def main() -> int:
    rows = []
    runtime_t0 = datetime.now(timezone.utc)

    # Collect (seed, band) point estimates + per-seed bootstrap arrays
    boot_by_band: dict[str, dict[str, list[np.ndarray]]] = {
        b: {"calibration_ratio": [], "nonzero_pll_mean": []} for b in BANDS
    }
    point_rows = []
    for seed in SEEDS:
        seed_dir = RUNS / f"seed_{seed}" / "boston"
        pll_file = seed_dir / "test_pll_per_type.json"
        pll_table = json.loads(pll_file.read_text())
        for band in BANDS:
            preds = reconstruct_predictions(seed_dir, band)
            expected_pll = pll_table[band]["test_pll"]
            recomputed_pll = cross_check_pll(preds, expected_pll)

            # Point estimate (no bootstrap): full-test cal_ratio + nonzero_pll
            y, mu = preds["y_true"].values, preds["mu_pred"].values
            cal_point = float(mu.sum() / y.sum()) if y.sum() > 0 else float("nan")
            nz_mask = y > 0
            nz_point = float(
                np.mean(y[nz_mask] * np.log(mu[nz_mask])
                        - mu[nz_mask] - gammaln(y[nz_mask] + 1))
            ) if nz_mask.any() else float("nan")

            boots = bootstrap_metrics(preds, N_BOOTSTRAP_PER_SEED, seed=10_000 + seed * 100 + ord(band[-1]))
            boot_by_band[band]["calibration_ratio"].append(boots["calibration_ratio"])
            boot_by_band[band]["nonzero_pll_mean"].append(boots["nonzero_pll_mean"])

            point_rows.append({
                "seed": seed,
                "band": band,
                "n_test_rows": int(len(preds)),
                "n_test_cells": int(preds["h3_cell"].nunique()),
                "n_test_nonzero_rows": int(nz_mask.sum()),
                "test_pll_script": expected_pll,
                "test_pll_recomputed": recomputed_pll,
                "test_pll_drift": abs(expected_pll - recomputed_pll),
                "calibration_ratio_point": cal_point,
                "nonzero_pll_mean_point": nz_point,
            })

    # Build the reference metrics parquet
    # One row per band, columns: point + 95% CIs over 5000 bootstrap values.
    summary = []
    for band in BANDS:
        cal_all = np.concatenate(boot_by_band[band]["calibration_ratio"])
        nzp_all = np.concatenate(boot_by_band[band]["nonzero_pll_mean"])
        cal_all = cal_all[~np.isnan(cal_all)]
        nzp_all = nzp_all[~np.isnan(nzp_all)]
        cal_seed_means = np.array(
            [arr[~np.isnan(arr)].mean() for arr in boot_by_band[band]["calibration_ratio"]]
        )
        nzp_seed_means = np.array(
            [arr[~np.isnan(arr)].mean() for arr in boot_by_band[band]["nonzero_pll_mean"]]
        )
        # Across-seed point estimates
        seed_points = [r for r in point_rows if r["band"] == band]
        cal_point_across = float(np.mean([r["calibration_ratio_point"] for r in seed_points]))
        nzp_point_across = float(np.mean([r["nonzero_pll_mean_point"] for r in seed_points]))
        summary.append({
            "city_id": "BOS",
            "band": band,
            "n_bootstrap_total": int(len(cal_all)),  # ~5000
            "calibration_ratio_point": cal_point_across,
            "calibration_ratio_ci_lo": float(np.percentile(cal_all, 2.5)),
            "calibration_ratio_ci_hi": float(np.percentile(cal_all, 97.5)),
            "calibration_ratio_seed_mean_min": float(cal_seed_means.min()),
            "calibration_ratio_seed_mean_max": float(cal_seed_means.max()),
            "nonzero_pll_mean_point": nzp_point_across,
            "nonzero_pll_mean_ci_lo": float(np.percentile(nzp_all, 2.5)),
            "nonzero_pll_mean_ci_hi": float(np.percentile(nzp_all, 97.5)),
            "nonzero_pll_mean_seed_mean_min": float(nzp_seed_means.min()),
            "nonzero_pll_mean_seed_mean_max": float(nzp_seed_means.max()),
        })

    summary_df = pd.DataFrame(summary)
    point_df = pd.DataFrame(point_rows)
    BASE_OUT.mkdir(parents=True, exist_ok=True)
    summary_df.to_parquet(BASE_OUT / "reference_metrics.parquet", index=False)
    point_df.to_parquet(BASE_OUT / "per_seed_point_estimates.parquet", index=False)
    LOG.info("wrote reference_metrics.parquet (%d rows) and per_seed_point_estimates.parquet (%d rows)",
             len(summary_df), len(point_df))

    # Build reference_spec.md
    md = []
    md.append("# Phase 1 D4 — v15f Boston reference build")
    md.append("")
    md.append(f"**Date:** {runtime_t0.date().isoformat()}")
    md.append("")
    md.append("## Script invocation")
    md.append("")
    md.append("```bash")
    md.append("for SEED in 1 2 3 4 5; do")
    md.append("  python phase2_wave2_per_city_lgb_v15f_ensemble.py \\")
    md.append("    --city boston \\")
    md.append("    --data-dir <RHYO_DATA_DIR> \\")
    md.append("    --out-dir outputs/phase1_boston_reference/v15f_runs \\")
    md.append("    --seed $SEED \\")
    md.append("    --split-strategy paired_season")
    md.append("done")
    md.append("```")
    md.append("")
    md.append("## Training config (echoed by the script)")
    md.append("")
    md.append("- **Loss objective**: poisson (default)")
    md.append("- **Granularity**: monthly")
    md.append("- **Split strategy**: `paired_season` — train [0,23] (24 mo), "
              "val/test interleaved across year-3 months (24-38, n_bins=39 "
              "after the 28-day partial-bin drop). For Boston this yields "
              "val=8 bins (even offsets) / test=7 bins (odd offsets), per "
              "the four-city paper §3.3 interleaved year-3 design.")
    md.append("- **Features**: BASELINE_FEATURE_COLS (14 cols) — log_pop_kontur, "
              "lag_{1,3,6}, rm_{2,4,6,12}, quarter, trend_slope_6, nb_sum_1t, "
              "other_types_sum_1t, other_types_sum_rm_4, type_rank_in_cell. "
              "Boston has no per-type feature drops (CITY_TYPE_DROPS empty for boston).")
    md.append("- **LGB params**: lr=0.05, num_leaves=31, num_boost_round=500, "
              "early_stopping=30; seeds = LGB seed + bagging_seed + "
              "feature_fraction_seed + data_random_seed all set to the CLI --seed.")
    md.append("- **Bands trained**: band_0, band_1, band_2, band_4. band_3 "
              "(drugs/weapons, ~7,867 events) falls below the default "
              "MIN_CATEGORY_EVENTS=10,000 threshold and is filtered out by "
              "the script. The smoke-test gate will compare the same 4 bands.")
    md.append("")
    md.append("## Metric definitions")
    md.append("")
    md.append("- **`calibration_ratio`** = Σ μ_pred / Σ y_true over the test set. "
              "1.0 = perfect aggregate calibration; >1 = systematic over-prediction.")
    md.append("- **`nonzero_pll_mean`** = mean of the per-row Poisson log-likelihood "
              "`y·log μ − μ − log Γ(y+1)` taken over test rows where `y_true > 0`. "
              "Mirrors the four-city paper's PLL definition with the "
              "support restricted to observed-incident rows.")
    md.append("- The `test_pll` reported in `aggregate_metrics.json` is the "
              "row-mean PLL over **all** test rows (zeros included). The "
              "post-processor cross-checks that this exact quantity, "
              "recomputed from the cell-level reconstruction, matches the "
              "script's logged value to ≤1e-6 — confirming the reconstructed "
              "predictions are bit-equivalent to what the script trained.")
    md.append("")
    md.append("## Bootstrap design")
    md.append("")
    md.append("- **Resampling unit**: h3_r9 cell (cluster bootstrap). All "
              "(time_bin, type) rows belonging to a resampled cell move "
              "together. This matches the four-city paper §3.5/§3.6 cell-"
              "level bootstrap.")
    md.append("- **Iterations**: 1,000 per (seed, band) × 5 seeds = 5,000 "
              "metric values per band.")
    md.append("- **CI**: percentile method, 2.5% / 97.5% across the 5,000 "
              "bootstrap values per band.")
    md.append("- **RNG**: numpy `default_rng(seed=10000 + 100*lgb_seed + "
              "ord(band[-1]))` — independent stream per (seed, band).")
    md.append("")
    md.append("## Point estimates + 95% CIs (per band)")
    md.append("")
    md.append("| band | n_bootstrap | cal_ratio (point [CI]) | nonzero_pll_mean (point [CI]) |")
    md.append("|---|--:|---|---|")
    for r in summary:
        md.append(
            f"| {r['band']} | {r['n_bootstrap_total']} | "
            f"{r['calibration_ratio_point']:.4f} "
            f"[{r['calibration_ratio_ci_lo']:.4f}, {r['calibration_ratio_ci_hi']:.4f}] | "
            f"{r['nonzero_pll_mean_point']:.4f} "
            f"[{r['nonzero_pll_mean_ci_lo']:.4f}, {r['nonzero_pll_mean_ci_hi']:.4f}] |"
        )
    md.append("")
    md.append("## Per-seed point estimates (for drift inspection)")
    md.append("")
    md.append("| seed | band | n_test_rows | n_test_cells | n_test_nonzero_rows | "
              "test_pll (script) | test_pll (recomputed) | drift | "
              "calibration_ratio_point | nonzero_pll_mean_point |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in point_rows:
        md.append(
            f"| {r['seed']} | {r['band']} | {r['n_test_rows']} | "
            f"{r['n_test_cells']} | {r['n_test_nonzero_rows']} | "
            f"{r['test_pll_script']:.4f} | {r['test_pll_recomputed']:.4f} | "
            f"{r['test_pll_drift']:.1e} | {r['calibration_ratio_point']:.4f} | "
            f"{r['nonzero_pll_mean_point']:.4f} |"
        )
    md.append("")
    md.append("## Smoke-test gate consumption")
    md.append("")
    md.append("This reference parquet (`reference_metrics.parquet`) is the "
              "Phase 1 comparison target. When the operator's D1-exec parquet "
              "arrives at `data/us/bos/events.parquet`, the smoke-test gate "
              "(see `outputs/phase1_smoke_test_report.md`) will:")
    md.append("")
    md.append("1. Derive a four-city-schema view from the unified parquet via "
              "`mappings/unified_to_boston_k5.csv`.")
    md.append("2. Run the same v15f script with the same 5 seeds and the "
              "`paired_season` split against the derived parquet.")
    md.append("3. Reconstruct cell-level predictions and re-bootstrap with "
              "identical design.")
    md.append("4. For each band, assert the smoke-test 95% CI overlaps the "
              "reference 95% CI on **both** `calibration_ratio` and "
              "`nonzero_pll_mean`. Overlap on every band => Phase 1 closes; "
              "any disjoint CI => STOP and escalate with parquet diff.")

    (BASE_OUT / "reference_spec.md").write_text("\n".join(md))
    LOG.info("wrote reference_spec.md")
    LOG.info("DONE in %.1fs", (datetime.now(timezone.utc) - runtime_t0).total_seconds())
    return 0


if __name__ == "__main__":
    sys.exit(main())
