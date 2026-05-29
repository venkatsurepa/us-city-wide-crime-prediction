import os
"""Phase 6 D2 + D3 + D4 — fairness audit OLS regressions at three levels.

Inputs: outputs/phase6_residuals_per_cell.parquet (from D1)

D2: per-(city, band, axis) OLS — residual ~ axis (cell-level).
    Aggregate (city, band, h3_cell) → sum residual across test bins;
    each h3_cell becomes one row. 68 cells × 5 axes = 340 OLS fits.
    Bootstrap CI: 1000 h3_cell-level resamples per (city, band, axis).

D3: per-(band, axis) cohort-pooled OLS — residual ~ axis + C(city).
    Pool h3_cells across all cities where the band trained.
    Bootstrap CI: 1000 resamples stratified by city.

D4: per-axis overall — residual ~ axis + C(city) + C(band).
    Pool all (city, band, h3_cell). 5 axes total.
    Bootstrap CI: 1000 stratified resamples (by city × band).

Outputs:
  outputs/phase6_fairness_audit_per_cell.parquet     (D2: 340 rows)
  outputs/phase6_fairness_audit_cohort_band.parquet  (D3: ~55 rows)
  outputs/phase6_fairness_audit_overall.parquet      (D4: 5 rows)
  outputs/phase6_fairness_audit_summary.json         (machine-readable)
"""
from __future__ import annotations

import json
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
warnings.filterwarnings("ignore")


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RESID = ROOT / "outputs/phase6_residuals_per_cell.parquet"
OUT_DIR = ROOT / "outputs"

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
N_BOOT = 1000


def aggregate_to_cell(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse cell × time_bin residuals to per-(city, band, h3_cell)."""
    agg = (
        df.groupby(["city", "band", "h3_cell"], as_index=False, observed=True)
        .agg(
            sum_y=("count", "sum"),
            sum_mu=("mu_mean", "sum"),
            n_bins=("time_bin", "nunique"),
            **{a: (a, "first") for a in AXES},
            adi_suppressed_int=("adi_suppressed_int", "first"),
        )
    )
    agg["residual"] = agg["sum_y"].astype(float) - agg["sum_mu"].astype(float)
    return agg


def standardize(x: np.ndarray) -> np.ndarray:
    """Z-score within sample (so OLS coefficients are comparable across axes)."""
    s = x.std()
    if s == 0:
        return np.zeros_like(x)
    return (x - x.mean()) / s


def fit_ols(y: np.ndarray, x: np.ndarray, fe_cols: pd.DataFrame | None = None) -> tuple[float, float, np.ndarray]:
    """Fit OLS residual ~ x (+ FE). Returns (slope, se, predictions)."""
    X_parts = [x.reshape(-1, 1)]
    if fe_cols is not None and len(fe_cols.columns) > 0:
        # Use one-hot for fixed effects (drop first to avoid collinearity)
        for col in fe_cols.columns:
            dummies = pd.get_dummies(fe_cols[col], drop_first=True, prefix=col).astype(float).values
            if dummies.shape[1] > 0:
                X_parts.append(dummies)
    X = np.concatenate(X_parts, axis=1)
    X = sm.add_constant(X)
    model = sm.OLS(y, X).fit()
    return float(model.params[1]), float(model.bse[1]), model.fittedvalues


def bootstrap_slope(y: np.ndarray, x: np.ndarray, n_boot: int = N_BOOT, seed: int = 0,
                     fe_cols: pd.DataFrame | None = None,
                     strata: np.ndarray | None = None) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(y)
    slopes = np.zeros(n_boot)
    if strata is None:
        for b in range(n_boot):
            idx = rng.integers(0, n, size=n)
            try:
                slope, _, _ = fit_ols(y[idx], x[idx], fe_cols.iloc[idx] if fe_cols is not None else None)
            except Exception:
                slope = float("nan")
            slopes[b] = slope
    else:
        # Stratified bootstrap: resample within each stratum
        strata_unique = np.unique(strata)
        stratum_idxs = {s: np.where(strata == s)[0] for s in strata_unique}
        for b in range(n_boot):
            resampled = []
            for s in strata_unique:
                avail = stratum_idxs[s]
                resampled.append(rng.choice(avail, size=len(avail), replace=True))
            idx = np.concatenate(resampled)
            try:
                slope, _, _ = fit_ols(y[idx], x[idx], fe_cols.iloc[idx] if fe_cols is not None else None)
            except Exception:
                slope = float("nan")
            slopes[b] = slope
    return slopes


def main():
    t0 = time.time()
    print(f"loading {RESID.name} ...", flush=True)
    df = pd.read_parquet(RESID)
    cell_df = aggregate_to_cell(df)
    print(f"  per-(city, band, h3_cell) rows: {len(cell_df):,}")
    print(f"  unique (city, band): {cell_df.groupby(['city','band']).ngroups}")

    # ── D2: per-(city, band, axis) ──
    print("\nD2: per-(city, band, axis) OLS + bootstrap ({} cells × {} axes)".format(
        cell_df.groupby(["city","band"]).ngroups, len(AXES)))
    d2_rows = []
    seed_counter = 0
    for (city, band), sub in cell_df.groupby(["city", "band"], observed=True):
        sub = sub.reset_index(drop=True)
        for axis in AXES:
            y = sub["residual"].values.astype(float)
            x = sub[axis].values.astype(float)
            # Standardize axis so slope = "residual change per 1 SD of axis"
            x_std = standardize(x)
            if np.std(x_std) == 0:
                # All same axis value (no variation) — skip
                d2_rows.append({
                    "city": city, "band": band, "axis": axis,
                    "bias_slope": float("nan"), "bias_se": float("nan"),
                    "bias_ci_lo": float("nan"), "bias_ci_hi": float("nan"),
                    "n_cells": len(sub),
                    "axis_p25": float(np.percentile(x, 25)), "axis_p75": float(np.percentile(x, 75)),
                    "axis_iqr": float(np.percentile(x, 75) - np.percentile(x, 25)),
                    "note": "axis_no_variation",
                })
                continue
            slope, se, _ = fit_ols(y, x_std)
            boot = bootstrap_slope(y, x_std, n_boot=N_BOOT, seed=seed_counter)
            seed_counter += 1
            d2_rows.append({
                "city": city, "band": band, "axis": axis,
                "bias_slope": slope, "bias_se": se,
                "bias_ci_lo": float(np.nanpercentile(boot, 2.5)),
                "bias_ci_hi": float(np.nanpercentile(boot, 97.5)),
                "n_cells": len(sub),
                "axis_p25": float(np.percentile(x, 25)), "axis_p75": float(np.percentile(x, 75)),
                "axis_iqr": float(np.percentile(x, 75) - np.percentile(x, 25)),
                "note": "ok",
            })
    d2 = pd.DataFrame(d2_rows)
    d2.to_parquet(OUT_DIR / "phase6_fairness_audit_per_cell.parquet", index=False)
    print(f"  D2 rows: {len(d2):,}  wrote phase6_fairness_audit_per_cell.parquet")

    # ── D3: per-(band, axis) pooled with city FE ──
    print("\nD3: per-(band, axis) cohort-pooled OLS + stratified bootstrap")
    d3_rows = []
    for band, sub in cell_df.groupby("band", observed=True):
        sub = sub.reset_index(drop=True)
        cities = sub["city"].unique().tolist()
        if len(cities) < 2:
            continue  # Need ≥2 cities for FE
        fe_cols = sub[["city"]].copy()
        for axis in AXES:
            y = sub["residual"].values.astype(float)
            x_std = standardize(sub[axis].values.astype(float))
            if np.std(x_std) == 0:
                continue
            slope, se, _ = fit_ols(y, x_std, fe_cols=fe_cols)
            boot = bootstrap_slope(y, x_std, n_boot=N_BOOT, seed=seed_counter,
                                     fe_cols=fe_cols, strata=sub["city"].values)
            seed_counter += 1
            d3_rows.append({
                "band": band, "axis": axis,
                "bias_slope_cohort": slope, "bias_se_cohort": se,
                "bias_ci_lo_cohort": float(np.nanpercentile(boot, 2.5)),
                "bias_ci_hi_cohort": float(np.nanpercentile(boot, 97.5)),
                "n_cells_total": len(sub),
                "n_cities_included": len(cities),
                "cities_included": ",".join(sorted(cities)),
                "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0),
            })
    d3 = pd.DataFrame(d3_rows)
    d3.to_parquet(OUT_DIR / "phase6_fairness_audit_cohort_band.parquet", index=False)
    print(f"  D3 rows: {len(d3):,}  wrote phase6_fairness_audit_cohort_band.parquet")

    # ── D4: per-axis overall with city + band FE ──
    print("\nD4: per-axis overall OLS + stratified bootstrap (across all 68 city-band cells)")
    d4_rows = []
    fe_cols = cell_df[["city", "band"]].copy()
    strata = cell_df["city"].astype(str) + "/" + cell_df["band"].astype(str)
    strata_arr = strata.values
    for axis in AXES:
        y = cell_df["residual"].values.astype(float)
        x_std = standardize(cell_df[axis].values.astype(float))
        slope, se, _ = fit_ols(y, x_std, fe_cols=fe_cols)
        boot = bootstrap_slope(y, x_std, n_boot=N_BOOT, seed=seed_counter,
                                 fe_cols=fe_cols, strata=strata_arr)
        seed_counter += 1
        d4_rows.append({
            "axis": axis,
            "bias_slope_overall": slope, "bias_se_overall": se,
            "bias_ci_lo": float(np.nanpercentile(boot, 2.5)),
            "bias_ci_hi": float(np.nanpercentile(boot, 97.5)),
            "n_cells_total": len(cell_df),
            "n_bands_included": cell_df["band"].nunique(),
            "n_cities_included": cell_df["city"].nunique(),
            "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0),
        })
    d4 = pd.DataFrame(d4_rows)
    d4.to_parquet(OUT_DIR / "phase6_fairness_audit_overall.parquet", index=False)
    print(f"  D4 rows: {len(d4):,}  wrote phase6_fairness_audit_overall.parquet")

    # ── Summary printouts ──
    print()
    print("D4 overall results:")
    print(d4[["axis", "bias_slope_overall", "bias_se_overall", "bias_ci_lo", "bias_ci_hi", "ci_excludes_zero"]].to_string(index=False))

    print()
    print(f"D3 cohort-band: {d3['ci_excludes_zero'].sum()} of {len(d3)} (band, axis) pairs have CI excluding 0")
    sig_d3 = d3[d3["ci_excludes_zero"]]
    if len(sig_d3) > 0:
        print(sig_d3[["band", "axis", "bias_slope_cohort", "bias_ci_lo_cohort", "bias_ci_hi_cohort", "n_cells_total"]].to_string(index=False))

    print()
    extreme = d2[(d2["bias_slope"].abs() > 2.0)]
    print(f"D2 per-cell: {len(extreme)} of {len(d2)} (city, band, axis) cells have |bias_slope| > 2.0")
    if len(extreme) > 0:
        print(extreme[["city", "band", "axis", "bias_slope", "bias_ci_lo", "bias_ci_hi"]].to_string(index=False))

    # Save JSON summary
    summary = {
        "d4_overall": d4.to_dict(orient="records"),
        "d3_significant_band_axis": sig_d3.to_dict(orient="records") if len(sig_d3) else [],
        "d2_extreme": extreme.to_dict(orient="records") if len(extreme) else [],
        "n_d2_rows": int(len(d2)),
        "n_d3_rows": int(len(d3)),
        "n_d4_rows": int(len(d4)),
        "elapsed_s": round(time.time() - t0, 2),
    }
    (OUT_DIR / "phase6_fairness_audit_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nwrote phase6_fairness_audit_summary.json  •  elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
