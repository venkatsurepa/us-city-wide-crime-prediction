import os
"""Recompute R2 2.5K fairness audit (D3 per-band + D4 overall) EXCLUDING the 2
degenerate sub-threshold DC cells (aggravated_assault, burglary) whose
catastrophic miscalibration (~0.0001) dominates the pooled OLS. D2 skipped
(not needed for the sensitivity report). Writes *_clean parquets.
"""
from __future__ import annotations
import importlib.util, json, time
from pathlib import Path
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")

_spec = importlib.util.spec_from_file_location(
    "p6", str(Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1])) / "scripts/phase6_run_fairness_audit.py"))
_p6 = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_p6)
AXES, N_BOOT = _p6.AXES, _p6.N_BOOT
aggregate_to_cell, standardize, fit_ols, bootstrap_slope = (
    _p6.aggregate_to_cell, _p6.standardize, _p6.fit_ols, _p6.bootstrap_slope)

OUT = Path(Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1])) / "outputs/experiment_r2_2_5k")
DEGEN = {("dc", "aggravated_assault"), ("dc", "burglary")}

t0 = time.time()
df = pd.read_parquet(OUT / "residuals_per_cell.parquet")
cell_df = aggregate_to_cell(df)
mask = ~cell_df.apply(lambda r: (r["city"], r["band"]) in DEGEN, axis=1)
cell_df = cell_df[mask].reset_index(drop=True)
print(f"cells after dropping degenerate: {cell_df.groupby(['city','band']).ngroups}")

sc = 0
# D3 per-(band, axis)
d3 = []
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
        boot = bootstrap_slope(y, xs, n_boot=N_BOOT, seed=sc, fe_cols=fe, strata=sub["city"].values); sc += 1
        d3.append({"band": band, "axis": axis, "bias_slope_cohort": slope,
                   "bias_ci_lo_cohort": float(np.nanpercentile(boot, 2.5)),
                   "bias_ci_hi_cohort": float(np.nanpercentile(boot, 97.5)),
                   "n_cells_total": len(sub), "n_cities_included": len(cities),
                   "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0)})
pd.DataFrame(d3).to_parquet(OUT / "fairness_audit_cohort_band_clean.parquet", index=False)

# D4 overall
fe = cell_df[["city", "band"]].copy()
strata = (cell_df["city"].astype(str) + "/" + cell_df["band"].astype(str)).values
d4 = []
for axis in AXES:
    y = cell_df["residual"].values.astype(float)
    xs = standardize(cell_df[axis].values.astype(float))
    slope, se, _ = fit_ols(y, xs, fe_cols=fe)
    boot = bootstrap_slope(y, xs, n_boot=N_BOOT, seed=sc, fe_cols=fe, strata=strata); sc += 1
    d4.append({"axis": axis, "bias_slope_overall": slope, "bias_se_overall": se,
               "bias_ci_lo": float(np.nanpercentile(boot, 2.5)),
               "bias_ci_hi": float(np.nanpercentile(boot, 97.5)),
               "n_cells_total": len(cell_df), "n_bands_included": cell_df["band"].nunique(),
               "n_cities_included": cell_df["city"].nunique(),
               "ci_excludes_zero": bool(np.nanpercentile(boot, 2.5) > 0 or np.nanpercentile(boot, 97.5) < 0)})
d4 = pd.DataFrame(d4)
d4.to_parquet(OUT / "fairness_audit_overall_clean.parquet", index=False)
print("\nD4 overall (degenerate-excluded):")
print(d4[["axis", "bias_slope_overall", "bias_ci_lo", "bias_ci_hi", "ci_excludes_zero"]].to_string(index=False))
print(f"\nelapsed {time.time()-t0:.1f}s")
