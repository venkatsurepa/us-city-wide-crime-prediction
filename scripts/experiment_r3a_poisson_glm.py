import os
#!/usr/bin/env python3
"""Experiment R3.a — per-(city, band) Poisson GLM (statsmodels).

Floor architecture replication of v15f's §7.1 property-crime cluster.

For each of the 68 trained (city, band) cells from Phase 5.2:
  1. Aggregate per-r9-cell train/test event counts via the canonical
     E3.b interleaved split (train: 18 months, test: 12 months) from
     `data/us/{city}/events_v15f.parquet`.
  2. Join with `features_modeling_ready.parquet` (5 fairness axes +
     adi_suppressed + population).
  3. Fit Poisson GLM with offset = log(pop * months_in_split + 1).
  4. Predict on test cells; compute calibration_ratio and
     nonzero_pll_mean with 1000 cell-level bootstrap CIs.

Outputs (under outputs/experiment_r3a_glm/):
  per_city_band_metrics.parquet  : 68 rows (city, band, metrics).
  per_axis_coefficients.parquet  : (city, band, axis) coefficients.
  run_summary.json               : runtime + convergence diagnostics.
"""
from __future__ import annotations

import json
import logging
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
FEATURES_PATH = ROOT / "data/us/r9_cells/features_modeling_ready.parquet"
EVENTS_DIR = ROOT / "data/us"
PHASE52_METRICS = ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet"
OUT_DIR = ROOT / "outputs/experiment_r3a_glm"
OUT_DIR.mkdir(parents=True, exist_ok=True)

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
ADI_FLAG = "adi_suppressed_int"

N_BOOT = 1000
RNG_SEED = 20260529

TRAIN_MONTHS = 18
TEST_MONTHS = 12

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("r3a")


def load_city_events(city: str) -> pd.DataFrame:
    """Aggregate per-h3_cell train/test counts per type."""
    ev = pd.read_parquet(
        EVENTS_DIR / city / "events_v15f.parquet",
        columns=["h3_cell", "type", "split"],
    )
    ev = ev[ev["split"].isin(["train", "test"])]
    agg = (
        ev.groupby(["h3_cell", "type", "split"], observed=True)
        .size()
        .reset_index(name="event_count")
    )
    wide = agg.pivot_table(
        index=["h3_cell", "type"],
        columns="split",
        values="event_count",
        fill_value=0,
    ).reset_index()
    wide.columns.name = None
    if "train" not in wide.columns:
        wide["train"] = 0
    if "test" not in wide.columns:
        wide["test"] = 0
    wide = wide.rename(columns={"train": "train_count", "test": "test_count"})
    return wide


def build_cell_grid(city: str, band: str, features: pd.DataFrame) -> pd.DataFrame:
    """Build the per-cell modeling frame for one (city, band).

    Joins ALL r9 cells in the city with their event counts for this band
    (zero counts allowed). Cells with population <= 0 are dropped.
    """
    city_feats = features[features["city_id"].str.lower() == city].copy()
    city_feats[ADI_FLAG] = city_feats["adi_suppressed"].astype(int)
    ev_wide = load_city_events(city)
    ev_band = ev_wide[ev_wide["type"] == band][["h3_cell", "train_count", "test_count"]]
    grid = city_feats.merge(
        ev_band, how="left", left_on="h3_r9", right_on="h3_cell"
    )
    grid["train_count"] = grid["train_count"].fillna(0).astype(int)
    grid["test_count"] = grid["test_count"].fillna(0).astype(int)
    grid = grid[grid["population"] > 0].copy()
    # Drop rows missing any axis or median income (kept rare via E1.d sentinel).
    needed = AXES + [ADI_FLAG]
    for col in needed:
        if col in grid.columns:
            grid = grid[grid[col].notna()]
    grid = grid.reset_index(drop=True)
    return grid


def fit_poisson(grid: pd.DataFrame, n_months: int) -> sm.GLM | None:
    """Fit statsmodels Poisson GLM on training counts.

    Offset = log(population * n_months + 1) so the rate captures
    per-(cell × month) events per unit population-month.
    """
    X_cols = AXES + [ADI_FLAG]
    X = sm.add_constant(grid[X_cols].astype(float).values, has_constant="add")
    y = grid["train_count"].astype(float).values
    pop = grid["population"].astype(float).values
    offset = np.log(pop * n_months + 1.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            model = sm.GLM(
                y, X, family=sm.families.Poisson(), offset=offset
            )
            res = model.fit(maxiter=200, atol=1e-8, tol=1e-8)
        except Exception as exc:
            log.warning("fit failed: %s", exc)
            return None
    return res


def predict_test(res, grid: pd.DataFrame, n_months: int) -> np.ndarray:
    X_cols = AXES + [ADI_FLAG]
    X = sm.add_constant(grid[X_cols].astype(float).values, has_constant="add")
    pop = grid["population"].astype(float).values
    offset = np.log(pop * n_months + 1.0)
    eta = X @ res.params + offset
    mu = np.exp(eta)
    return mu


def compute_pll_per_row(y: np.ndarray, mu: np.ndarray) -> np.ndarray:
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_metrics(y: np.ndarray, mu: np.ndarray, n_boot: int, seed: int):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal_samples = np.zeros(n_boot)
    nz_pll_samples = np.full(n_boot, np.nan)
    pll_row = compute_pll_per_row(y, mu)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_b = y[idx]
        mu_b = mu[idx]
        cal_samples[b] = y_b.sum() / max(mu_b.sum(), 1e-12)
        nz = y_b > 0
        if nz.any():
            nz_pll_samples[b] = pll_row[idx][nz].mean()
    return cal_samples, nz_pll_samples


def fit_one_cell(
    city: str,
    band: str,
    features: pd.DataFrame,
    return_predictions: bool = False,
) -> tuple[dict, list[dict]] | tuple[dict, list[dict], pd.DataFrame]:
    grid = build_cell_grid(city, band, features)
    if len(grid) < 25:
        m = {
            "city": city,
            "band": band,
            "convergence_status": "skipped_insufficient_cells",
            "n_cells_total": int(len(grid)),
        }
        if return_predictions:
            return m, [], pd.DataFrame()
        return m, []

    res = fit_poisson(grid, n_months=TRAIN_MONTHS)
    if res is None or not getattr(res, "converged", True):
        m = {
            "city": city,
            "band": band,
            "convergence_status": "did_not_converge",
            "n_cells_total": int(len(grid)),
        }
        if return_predictions:
            return m, [], pd.DataFrame()
        return m, []

    mu_test = predict_test(res, grid, n_months=TEST_MONTHS)
    y_test = grid["test_count"].astype(float).values

    cal_point = float(y_test.sum() / max(mu_test.sum(), 1e-12))
    pll_row = compute_pll_per_row(y_test, mu_test)
    nz_mask = y_test > 0
    nz_pll_point = float(pll_row[nz_mask].mean()) if nz_mask.any() else float("nan")

    cal_b, nz_pll_b = bootstrap_metrics(
        y_test, mu_test, n_boot=N_BOOT, seed=RNG_SEED + abs(hash((city, band))) % (2**31)
    )
    cal_lo, cal_hi = float(np.percentile(cal_b, 2.5)), float(np.percentile(cal_b, 97.5))
    nz_lo = float(np.nanpercentile(nz_pll_b, 2.5))
    nz_hi = float(np.nanpercentile(nz_pll_b, 97.5))

    metrics_row = {
        "city": city,
        "band": band,
        "n_cells_total": int(len(grid)),
        "n_test_cells": int(len(grid)),
        "n_test_events": int(y_test.sum()),
        "n_nonzero_cells": int(nz_mask.sum()),
        "calibration_ratio_point": cal_point,
        "calibration_ratio_ci_lo": cal_lo,
        "calibration_ratio_ci_hi": cal_hi,
        "nonzero_pll_mean_point": nz_pll_point,
        "nonzero_pll_mean_ci_lo": nz_lo,
        "nonzero_pll_mean_ci_hi": nz_hi,
        "convergence_status": "converged",
        "glm_deviance": float(res.deviance),
        "glm_pearson_chi2": float(res.pearson_chi2),
        "glm_n_iter": int(getattr(res, "fit_history", {}).get("iteration", -1) or -1),
    }

    coef_names = ["const"] + AXES + [ADI_FLAG]
    coef_rows = []
    params = np.asarray(res.params)
    bse = np.asarray(res.bse)
    ci = res.conf_int()
    pvals = np.asarray(res.pvalues)
    for i, name in enumerate(coef_names):
        coef_rows.append(
            {
                "city": city,
                "band": band,
                "axis": name,
                "coefficient": float(params[i]),
                "std_error": float(bse[i]),
                "ci_lo": float(ci[i][0]),
                "ci_hi": float(ci[i][1]),
                "p_value": float(pvals[i]),
                "n_cells": int(len(grid)),
            }
        )

    if return_predictions:
        pred_df = grid[["h3_r9"]].copy()
        pred_df["city"] = city
        pred_df["band"] = band
        pred_df["population"] = grid["population"].values
        for col in AXES + [ADI_FLAG]:
            pred_df[col] = grid[col].values
        pred_df["test_observed"] = y_test
        pred_df["test_predicted"] = mu_test
        return metrics_row, coef_rows, pred_df
    return metrics_row, coef_rows


def main():
    t0 = time.time()
    log.info("loading features...")
    features = pd.read_parquet(FEATURES_PATH)
    cells = pd.read_parquet(PHASE52_METRICS)[["city", "band"]].drop_duplicates()
    log.info("trained cells: %d", len(cells))

    metrics_rows = []
    coef_rows = []
    pred_rows = []
    n_converged = 0
    for _, row in cells.sort_values(["city", "band"]).iterrows():
        c, b = row["city"], row["band"]
        log.info("fitting %s / %s", c, b)
        m, cf, preds = fit_one_cell(c, b, features, return_predictions=True)
        metrics_rows.append(m)
        coef_rows.extend(cf)
        pred_rows.append(preds)
        if m.get("convergence_status") == "converged":
            n_converged += 1
            log.info(
                "  → cal=%.4f [%.4f, %.4f]  nz_pll=%.4f  n_cells=%d",
                m["calibration_ratio_point"],
                m["calibration_ratio_ci_lo"],
                m["calibration_ratio_ci_hi"],
                m["nonzero_pll_mean_point"],
                m["n_cells_total"],
            )
        else:
            log.warning("  → %s", m.get("convergence_status"))

    metrics_df = pd.DataFrame(metrics_rows)
    coef_df = pd.DataFrame(coef_rows)
    pred_df = pd.concat([p for p in pred_rows if len(p)], axis=0, ignore_index=True)
    metrics_df.to_parquet(OUT_DIR / "per_city_band_metrics.parquet", index=False)
    coef_df.to_parquet(OUT_DIR / "per_axis_coefficients.parquet", index=False)
    pred_df.to_parquet(OUT_DIR / "per_cell_predictions.parquet", index=False)

    summary = {
        "n_cells_attempted": int(len(cells)),
        "n_cells_converged": int(n_converged),
        "n_cells_failed": int(len(cells) - n_converged),
        "wall_clock_seconds": round(time.time() - t0, 2),
        "axes": AXES,
        "adi_flag": ADI_FLAG,
        "n_bootstrap": N_BOOT,
        "train_months": TRAIN_MONTHS,
        "test_months": TEST_MONTHS,
        "calibration_ratio_summary": {
            "n_in_85_115": int(
                metrics_df["calibration_ratio_point"].between(0.85, 1.15).sum()
            ),
            "n_in_80_125": int(
                metrics_df["calibration_ratio_point"].between(0.80, 1.25).sum()
            ),
            "n_outside_3_30": int(
                ((metrics_df["calibration_ratio_point"] < 0.3)
                 | (metrics_df["calibration_ratio_point"] > 3.0)).sum()
            ),
            "n_outside_05_20": int(
                ((metrics_df["calibration_ratio_point"] < 0.05)
                 | (metrics_df["calibration_ratio_point"] > 20.0)).sum()
            ),
            "min": float(metrics_df["calibration_ratio_point"].min()),
            "max": float(metrics_df["calibration_ratio_point"].max()),
            "median": float(metrics_df["calibration_ratio_point"].median()),
        },
    }
    with open(OUT_DIR / "run_summary.json", "w") as fh:
        json.dump(summary, fh, indent=2)
    log.info(
        "DONE. %d/%d converged in %.1fs", n_converged, len(cells), summary["wall_clock_seconds"]
    )


if __name__ == "__main__":
    main()
