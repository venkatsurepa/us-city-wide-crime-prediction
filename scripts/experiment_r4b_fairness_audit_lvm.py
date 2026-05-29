import os
#!/usr/bin/env python3
"""Experiment R4.b — fairness audit on LVMPD.

Three-level audit (matches Phase 6 methodology applied to LVMPD's test
residuals):
  D2 per-(lvm, band, axis): OLS of residual ~ standardised axis.
  D3 per-(band, axis) cohort-pooled: single city so equivalent to D2.
  D4 per-axis overall: OLS of residual ~ axis + band fixed effects pooled
     across all 5 LVMPD trained bands.

Inputs:
  outputs/experiment_r4/lvm_per_cell_predictions.parquet  (R4.a, all
    5 seeds × 5 bands × test bins × cells)
  data/us/r9_cells/features_modeling_ready_lvm.parquet    (axes per h3_r9)

Outputs:
  outputs/experiment_r4/lvm_fairness_audit_per_cell.parquet     (D2)
  outputs/experiment_r4/lvm_fairness_audit_band.parquet         (D3)
  outputs/experiment_r4/lvm_fairness_audit_overall.parquet      (D4)
  outputs/experiment_r4/lvm_fairness_audit_summary.json
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
PRED_PATH = ROOT / "outputs/experiment_r4/lvm_per_cell_predictions.parquet"
FEATURES_PATH = ROOT / "data/us/r9_cells/features_modeling_ready_lvm.parquet"
OUT_D2 = ROOT / "outputs/experiment_r4/lvm_fairness_audit_per_cell.parquet"
OUT_D3 = ROOT / "outputs/experiment_r4/lvm_fairness_audit_band.parquet"
OUT_D4 = ROOT / "outputs/experiment_r4/lvm_fairness_audit_overall.parquet"
SUMMARY_JSON = ROOT / "outputs/experiment_r4/lvm_fairness_audit_summary.json"

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
N_BOOT = 1000

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4b")


def standardize(x: np.ndarray) -> np.ndarray:
    sd = x.std()
    if sd == 0:
        return np.zeros_like(x)
    return (x - x.mean()) / sd


def _build_fe_matrix(fe: pd.DataFrame | None, n: int) -> np.ndarray:
    parts = [np.ones((n, 1))]
    if fe is not None:
        for col in fe.columns:
            dummies = pd.get_dummies(fe[col], drop_first=True, prefix=col).astype(float).values
            if dummies.shape[1] > 0:
                parts.append(dummies)
    return np.concatenate(parts, axis=1)


def _residualize(arr: np.ndarray, FE: np.ndarray) -> np.ndarray:
    coef, *_ = np.linalg.lstsq(FE, arr, rcond=None)
    return arr - FE @ coef


def ols_slope(y: np.ndarray, x: np.ndarray, fe: pd.DataFrame | None = None
              ) -> tuple[float, float]:
    n = len(y)
    FE = _build_fe_matrix(fe, n)
    y_r = _residualize(y.astype(float), FE)
    x_r = _residualize(x.astype(float), FE)
    denom = float((x_r * x_r).sum())
    if denom <= 0:
        return float("nan"), float("nan")
    slope = float((x_r * y_r).sum() / denom)
    resid = y_r - slope * x_r
    sigma2 = float((resid * resid).sum() / max(n - FE.shape[1] - 1, 1))
    se = float(np.sqrt(sigma2 / denom))
    return slope, se


def bootstrap_slope(y, x, n_boot, seed, fe=None):
    n = len(y)
    FE = _build_fe_matrix(fe, n)
    y_r = _residualize(y.astype(float), FE)
    x_r = _residualize(x.astype(float), FE)
    rng = np.random.default_rng(seed)
    slopes = np.full(n_boot, np.nan)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb = y_r[idx]; xb = x_r[idx]
        denom = float((xb * xb).sum())
        if denom > 0:
            slopes[b] = float((xb * yb).sum() / denom)
    return slopes


def main():
    t0 = time.time()
    log.info("loading R4.a per-cell predictions + LVM features...")
    pred = pd.read_parquet(PRED_PATH)
    feats = pd.read_parquet(FEATURES_PATH)
    feats = feats.rename(columns={"h3_r9": "h3_cell"})
    log.info("predictions: %d rows; features: %d cells", len(pred), len(feats))

    # Aggregate cell-month predictions to cell-level by summing across seeds
    # and across the 2 test bins. That gives one (h3_cell, band) observation
    # per test cell per band, which Phase 6 uses for residuals.
    agg = pred.groupby(["band", "h3_cell"], observed=True).agg(
        sum_observed=("observed", "sum"),
        sum_predicted=("predicted", "sum"),
        n_cell_month_seed_rows=("observed", "size"),
    ).reset_index()
    # Divide by N_SEEDS to express predictions on a per-seed basis (then 1 set of obs)
    n_seeds = 5
    agg["residual"] = agg["sum_observed"].astype(float) / n_seeds - agg["sum_predicted"].astype(float) / n_seeds
    # Actually: observed is just the test target (same across seeds); summing over seeds
    # multiplies by N_SEEDS. The seed-mean residual is (obs - mean_pred):
    agg["mean_observed_per_seed"] = agg["sum_observed"] / n_seeds
    agg["mean_predicted_per_seed"] = agg["sum_predicted"] / n_seeds
    agg["residual"] = agg["mean_observed_per_seed"] - agg["mean_predicted_per_seed"]
    log.info("per-(band, h3_cell) cells: %d", len(agg))

    # Join axes
    join = agg.merge(feats[["h3_cell"] + AXES + ["population"]], on="h3_cell", how="left")
    log.info("after axis join: %d (drop %d with missing axes)",
             join[AXES].notna().all(axis=1).sum(), join[AXES].isna().any(axis=1).sum())
    join = join.dropna(subset=AXES).copy()
    log.info("kept %d residual rows", len(join))

    # ─── D2: per-(band, axis) OLS (city = LVM is sole) ───
    d2_rows = []
    seed = 20260529
    for band, sub_band in join.groupby("band"):
        sub_band = sub_band.reset_index(drop=True)
        for ax in AXES:
            x = sub_band[ax].astype(float).values
            x_std = standardize(x)
            y = sub_band["residual"].astype(float).values
            slope, se = ols_slope(y, x_std)
            boot = bootstrap_slope(y, x_std, N_BOOT,
                                   seed + abs(hash((band, ax))) % (2**31))
            lo, hi = np.nanpercentile(boot, [2.5, 97.5])
            d2_rows.append({
                "city": "lvm", "band": band, "axis": ax,
                "bias_slope": slope, "bias_se": se,
                "bias_ci_lo": float(lo), "bias_ci_hi": float(hi),
                "n_cells": int(len(sub_band)),
                "ci_excludes_zero": bool((lo > 0) or (hi < 0)),
            })
    d2 = pd.DataFrame(d2_rows)
    d2.to_parquet(OUT_D2, index=False)

    # ─── D3: per-(band, axis) cohort-pooled — LVMPD has 1 city so equivalent to D2 ───
    d3 = d2.rename(columns={
        "bias_slope": "bias_slope_cohort",
        "bias_se": "bias_se_cohort",
        "bias_ci_lo": "bias_ci_lo_cohort",
        "bias_ci_hi": "bias_ci_hi_cohort",
    })[["band","axis","bias_slope_cohort","bias_se_cohort","bias_ci_lo_cohort",
        "bias_ci_hi_cohort","n_cells","ci_excludes_zero"]].copy()
    d3["n_cities_included"] = 1
    d3["cities_included"] = ["lvm"] * len(d3)
    d3.to_parquet(OUT_D3, index=False)

    # ─── D4: per-axis overall — residual ~ axis + C(band) ───
    d4_rows = []
    for ax in AXES:
        x = join[ax].astype(float).values
        x_std = standardize(x)
        y = join["residual"].astype(float).values
        fe = join[["band"]].copy()
        slope, se = ols_slope(y, x_std, fe)
        boot = bootstrap_slope(y, x_std, N_BOOT,
                               seed + abs(hash(("overall", ax))) % (2**31), fe=fe)
        lo, hi = np.nanpercentile(boot, [2.5, 97.5])
        d4_rows.append({
            "axis": ax,
            "bias_slope_overall": slope,
            "bias_se_overall": se,
            "bias_ci_lo": float(lo),
            "bias_ci_hi": float(hi),
            "n_cells": int(len(join)),
            "n_bands_included": int(join["band"].nunique()),
            "n_cities_included": 1,
            "ci_excludes_zero": bool((lo > 0) or (hi < 0)),
        })
    d4 = pd.DataFrame(d4_rows)
    d4.to_parquet(OUT_D4, index=False)

    summary = {
        "n_bands": int(join["band"].nunique()),
        "n_residual_cells_total": int(len(join)),
        "d2_total_rows": int(len(d2)),
        "d3_total_rows": int(len(d3)),
        "d4_n_sig_axes": int(d4["ci_excludes_zero"].sum()),
        "wall_clock_sec": round(time.time() - t0, 1),
    }
    with open(SUMMARY_JSON, "w") as fh:
        json.dump(summary, fh, indent=2)

    log.info("=== D4 per-axis overall ===")
    print(d4.to_string(index=False))
    log.info("DONE in %.1fs", time.time() - t0)


if __name__ == "__main__":
    main()
