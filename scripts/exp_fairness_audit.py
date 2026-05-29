import os
"""Generic fairness audit (D2 per-cell + D3 per-band + D4 overall) reusing the
canonical Phase 6 OLS + stratified-bootstrap logic, with configurable input
residuals + output paths. Used by E2 (NULL audit) and R2 (5K/2.5K audits).

Usage:
  python3 exp_fairness_audit.py --resid <residuals.parquet> --out-dir <dir> \
      [--prefix fairness_audit]
"""
from __future__ import annotations

import argparse
import json
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# Reuse the exact canonical estimators.
import importlib.util
_spec = importlib.util.spec_from_file_location(
    "p6", str(Path(str(Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1])) / "scripts/phase6_run_fairness_audit.py"))))
_p6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p6)

AXES = _p6.AXES
N_BOOT = _p6.N_BOOT
aggregate_to_cell = _p6.aggregate_to_cell
standardize = _p6.standardize
fit_ols = _p6.fit_ols
bootstrap_slope = _p6.bootstrap_slope


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resid", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--prefix", default="fairness_audit")
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    df = pd.read_parquet(args.resid)
    cell_df = aggregate_to_cell(df)
    print(f"cells: {len(cell_df):,}  (city,band): {cell_df.groupby(['city','band']).ngroups}")

    # D2 per-(city, band, axis)
    d2_rows = []
    sc = 0
    for (city, band), sub in cell_df.groupby(["city", "band"], observed=True):
        sub = sub.reset_index(drop=True)
        for axis in AXES:
            y = sub["residual"].values.astype(float)
            x = sub[axis].values.astype(float)
            xs = standardize(x)
            if np.std(xs) == 0:
                d2_rows.append({"city": city, "band": band, "axis": axis,
                                "bias_slope": np.nan, "bias_se": np.nan,
                                "bias_ci_lo": np.nan, "bias_ci_hi": np.nan,
                                "n_cells": len(sub), "note": "axis_no_variation"})
                continue
            slope, se, _ = fit_ols(y, xs)
            boot = bootstrap_slope(y, xs, n_boot=N_BOOT, seed=sc); sc += 1
            d2_rows.append({"city": city, "band": band, "axis": axis,
                            "bias_slope": slope, "bias_se": se,
                            "bias_ci_lo": float(np.nanpercentile(boot, 2.5)),
                            "bias_ci_hi": float(np.nanpercentile(boot, 97.5)),
                            "n_cells": len(sub), "note": "ok"})
    d2 = pd.DataFrame(d2_rows)
    d2.to_parquet(args.out_dir / f"{args.prefix}_per_cell.parquet", index=False)
    print(f"D2 rows: {len(d2)}")

    # D3 per-(band, axis) with city FE
    d3_rows = []
    for band, sub in cell_df.groupby("band", observed=True):
        sub = sub.reset_index(drop=True)
        cities = sub["city"].unique().tolist()
        if len(cities) < 2:
            continue
        fe = sub[["city"]].copy()
        for axis in AXES:
            y = sub["residual"].values.astype(float)
            xs = standardize(sub[axis].values.astype(float))
            if np.std(xs) == 0:
                continue
            slope, se, _ = fit_ols(y, xs, fe_cols=fe)
            boot = bootstrap_slope(y, xs, n_boot=N_BOOT, seed=sc, fe_cols=fe,
                                   strata=sub["city"].values); sc += 1
            d3_rows.append({"band": band, "axis": axis,
                            "bias_slope_cohort": slope, "bias_se_cohort": se,
                            "bias_ci_lo_cohort": float(np.nanpercentile(boot, 2.5)),
                            "bias_ci_hi_cohort": float(np.nanpercentile(boot, 97.5)),
                            "n_cells_total": len(sub), "n_cities_included": len(cities),
                            "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0)})
    d3 = pd.DataFrame(d3_rows)
    d3.to_parquet(args.out_dir / f"{args.prefix}_cohort_band.parquet", index=False)
    print(f"D3 rows: {len(d3)}  significant: {int(d3['ci_excludes_zero'].sum()) if len(d3) else 0}")

    # D4 per-axis overall with city + band FE
    d4_rows = []
    fe = cell_df[["city", "band"]].copy()
    strata = (cell_df["city"].astype(str) + "/" + cell_df["band"].astype(str)).values
    for axis in AXES:
        y = cell_df["residual"].values.astype(float)
        xs = standardize(cell_df[axis].values.astype(float))
        slope, se, _ = fit_ols(y, xs, fe_cols=fe)
        boot = bootstrap_slope(y, xs, n_boot=N_BOOT, seed=sc, fe_cols=fe, strata=strata); sc += 1
        d4_rows.append({"axis": axis, "bias_slope_overall": slope, "bias_se_overall": se,
                        "bias_ci_lo": float(np.nanpercentile(boot, 2.5)),
                        "bias_ci_hi": float(np.nanpercentile(boot, 97.5)),
                        "n_cells_total": len(cell_df),
                        "n_bands_included": cell_df["band"].nunique(),
                        "n_cities_included": cell_df["city"].nunique(),
                        "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0)})
    d4 = pd.DataFrame(d4_rows)
    d4.to_parquet(args.out_dir / f"{args.prefix}_overall.parquet", index=False)
    print("\nD4 overall:")
    print(d4[["axis", "bias_slope_overall", "bias_ci_lo", "bias_ci_hi", "ci_excludes_zero"]].to_string(index=False))

    summary = {"d4_overall": d4.to_dict(orient="records"),
               "d3_significant": d3[d3.ci_excludes_zero].to_dict(orient="records") if len(d3) else [],
               "n_d2": len(d2), "n_d3": len(d3), "n_d4": len(d4),
               "elapsed_s": round(time.time() - t0, 2)}
    (args.out_dir / f"{args.prefix}_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nelapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
