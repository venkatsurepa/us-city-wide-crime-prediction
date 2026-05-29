import os
"""E2.D3 — per-(city, band) NULL vs baseline comparison + paired bootstrap.
Writes outputs/experiment_e2_null/comparison.parquet + comparison_summary.json.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
OUT = ROOT / "outputs/experiment_e2_null"
null = pd.read_parquet(OUT / "null_metrics.parquet")
base = pd.read_parquet(ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet")

keys = ["city", "band"]
m = null[keys + ["calibration_ratio_mean", "nonzero_pll_mean"]].merge(
    base[keys + ["calibration_ratio_mean", "nonzero_pll_mean"]],
    on=keys, suffixes=("_null", "_base"))
assert len(m) == 68, f"expected 68 matched cells, got {len(m)}"
m["delta_calibration"] = m["calibration_ratio_mean_null"] - m["calibration_ratio_mean_base"]
m["delta_nonzero_pll"] = m["nonzero_pll_mean_null"] - m["nonzero_pll_mean_base"]
# sign: positive delta_cal means null further/closer? define worse = |cal-1| larger
m["null_worse_cal"] = (m["calibration_ratio_mean_null"] - 1).abs() > (m["calibration_ratio_mean_base"] - 1).abs()
m["null_worse_pll"] = m["nonzero_pll_mean_null"] < m["nonzero_pll_mean_base"]  # lower pll = worse
m.to_parquet(OUT / "comparison.parquet", index=False)


def paired_boot(vals, n_boot=1000, seed=0):
    rng = np.random.default_rng(seed)
    n = len(vals)
    means = np.array([vals[rng.integers(0, n, n)].mean() for _ in range(n_boot)])
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))

dcal = m["delta_calibration"].values
dpll = m["delta_nonzero_pll"].values
cal_ci = paired_boot(dcal, seed=1)
pll_ci = paired_boot(dpll, seed=2)

# abs-calibration-distance delta (does NULL move calibration away from 1?)
absdist = (m["calibration_ratio_mean_null"] - 1).abs().values - (m["calibration_ratio_mean_base"] - 1).abs().values
absdist_ci = paired_boot(absdist, seed=3)

summary = {
    "n_cells": int(len(m)),
    "delta_calibration": {"mean": float(dcal.mean()), "std": float(dcal.std()),
                          "median": float(np.median(dcal)),
                          "ci95": cal_ci, "ci_excludes_zero": bool(cal_ci[0] > 0 or cal_ci[1] < 0)},
    "delta_nonzero_pll": {"mean": float(dpll.mean()), "std": float(dpll.std()),
                          "median": float(np.median(dpll)),
                          "ci95": pll_ci, "ci_excludes_zero": bool(pll_ci[0] > 0 or pll_ci[1] < 0)},
    "abs_calibration_distance_delta": {"mean": float(absdist.mean()),
                                       "ci95": absdist_ci, "ci_excludes_zero": bool(absdist_ci[0] > 0 or absdist_ci[1] < 0)},
    "pct_cells_abs_delta_cal_lt_0.02": float((np.abs(dcal) < 0.02).mean() * 100),
    "pct_cells_abs_delta_cal_lt_0.05": float((np.abs(dcal) < 0.05).mean() * 100),
    "n_null_worse_cal": int(m["null_worse_cal"].sum()),
    "n_null_worse_pll": int(m["null_worse_pll"].sum()),
    "per_band_delta_pll_mean": m.groupby("band")["delta_nonzero_pll"].mean().round(4).to_dict(),
    "per_band_delta_cal_mean": m.groupby("band")["delta_calibration"].mean().round(4).to_dict(),
    "per_city_delta_pll_mean": m.groupby("city")["delta_nonzero_pll"].mean().round(4).to_dict(),
    "per_city_delta_cal_mean": m.groupby("city")["delta_calibration"].mean().round(4).to_dict(),
}
(OUT / "comparison_summary.json").write_text(json.dumps(summary, indent=2))

print("E2.D3 NULL vs baseline (68 cells)")
print(f"  delta_calibration: mean={dcal.mean():+.4f} std={dcal.std():.4f} 95%CI={cal_ci}")
print(f"  delta_nonzero_pll: mean={dpll.mean():+.4f} std={dpll.std():.4f} 95%CI={pll_ci}")
print(f"  abs-cal-distance delta: mean={absdist.mean():+.4f} 95%CI={absdist_ci}")
print(f"  % cells |delta_cal|<0.02: {summary['pct_cells_abs_delta_cal_lt_0.02']:.1f}%   <0.05: {summary['pct_cells_abs_delta_cal_lt_0.05']:.1f}%")
print(f"  NULL worse on cal: {summary['n_null_worse_cal']}/68   NULL worse on PLL: {summary['n_null_worse_pll']}/68")
print("\n  per-band mean delta_nonzero_pll (negative = NULL worse):")
for b, v in summary["per_band_delta_pll_mean"].items():
    print(f"    {b:34} {v:+.4f}")
