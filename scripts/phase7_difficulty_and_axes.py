import os
"""Phase 7 D3+D4 — transfer-difficulty scores + fairness-axis correlation.

D3: per-(target, band) transfer-difficulty score from degradation vs the
    Phase 5.2 in-city diagonal.
D4: Spearman correlation between (target, band) transfer_difficulty and
    target-city population-weighted-mean of each fairness axis.

Outputs:
  outputs/phase7_transfer_difficulty.parquet
  outputs/phase7_axis_correlation.parquet
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
OUT_DIR = ROOT / "outputs"
TRANSFER = OUT_DIR / "phase7_transfer_matrix_with_cis.parquet"
DIAGONAL = OUT_DIR / "phase52_full_cohort_run/smoke_metrics.parquet"
FEATURES = ROOT / "data/us/r9_cells/features_modeling_ready.parquet"

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
COHORT = ["bos", "sea", "min", "den", "chi", "dc", "sfo", "phi", "det", "nyc", "dal", "san"]


def difficulty_score(cal_deg_mean: float, pll_deg_mean: float) -> int:
    if cal_deg_mean < 0.05 and pll_deg_mean < 0.1:
        return 0
    if cal_deg_mean < 0.10 or pll_deg_mean < 0.25:
        if (0.05 <= cal_deg_mean < 0.10) or (0.1 <= pll_deg_mean < 0.25):
            return 1
    if (0.10 <= cal_deg_mean < 0.20) or (0.25 <= pll_deg_mean < 0.50):
        return 2
    if cal_deg_mean >= 0.20 or pll_deg_mean >= 0.50:
        return 3
    # fall-through: between the tier-1 and tier-2 bins
    return 1


def main():
    transfer = pd.read_parquet(TRANSFER)
    diag = pd.read_parquet(DIAGONAL)  # city, band, calibration_ratio_mean, nonzero_pll_mean
    diag = diag.rename(columns={"city": "target_city"})
    diag_idx = diag.set_index(["target_city", "band"])

    # ── D3: transfer-difficulty per (target, band) ──
    rows = []
    for (target, band), grp in transfer.groupby(["target_city", "band"]):
        if (target, band) not in diag_idx.index:
            continue
        base_cal = float(diag_idx.loc[(target, band), "calibration_ratio_mean"])
        base_pll = float(diag_idx.loc[(target, band), "nonzero_pll_mean"])
        # Degradation per source
        cal_deg = (grp["calibration_ratio"] - 1.0).abs() - abs(1.0 - base_cal)
        pll_deg = base_pll - grp["nonzero_pll_mean"]  # positive = worse (more negative cross pll)
        cal_deg_mean = float(cal_deg.mean())
        cal_deg_max = float(cal_deg.max())
        pll_deg_mean = float(pll_deg.mean())
        pll_deg_max = float(pll_deg.max())
        score = difficulty_score(cal_deg_mean, pll_deg_mean)
        rows.append({
            "target_city": target, "band": band,
            "baseline_cal": base_cal, "baseline_pll": base_pll,
            "n_sources": int(len(grp)),
            "cal_degradation_mean": cal_deg_mean, "cal_degradation_max": cal_deg_max,
            "pll_degradation_mean": pll_deg_mean, "pll_degradation_max": pll_deg_max,
            "transfer_difficulty_score": score,
        })
    diff = pd.DataFrame(rows)
    diff.to_parquet(OUT_DIR / "phase7_transfer_difficulty.parquet", index=False)
    print(f"D3: wrote phase7_transfer_difficulty.parquet ({len(diff):,} rows)")
    print("\nTransfer-difficulty score distribution:")
    print(diff["transfer_difficulty_score"].value_counts().sort_index().to_string())
    print("\nPer-target mean difficulty:")
    print(diff.groupby("target_city")["transfer_difficulty_score"].mean().sort_values(ascending=False).to_string())
    print("\nScore ≥ 2 cells (operator review candidates):")
    hard = diff[diff["transfer_difficulty_score"] >= 2].sort_values("transfer_difficulty_score", ascending=False)
    print(hard[["target_city", "band", "baseline_cal", "cal_degradation_mean", "pll_degradation_mean", "transfer_difficulty_score"]].to_string(index=False))

    # ── D4: axis correlation ──
    # Target-city pop-weighted axis means
    feats = pd.read_parquet(FEATURES)
    feats = feats.rename(columns={"city_id": "city"})
    feats["city"] = feats["city"].str.lower()
    axis_means = {}
    for c in COHORT:
        sub = feats[feats["city"] == c]
        w = sub["population"].astype(float)
        axis_means[c] = {a: float((sub[a].astype(float) * w).sum() / w.sum()) for a in AXES}
    axis_df = pd.DataFrame(axis_means).T  # index=city, cols=axes

    # Spearman per (axis, band): correlate target difficulty vs target axis mean
    corr_rows = []
    for band, grp in diff.groupby("band"):
        g = grp.copy()
        g["city"] = g["target_city"]
        merged = g.merge(axis_df, left_on="city", right_index=True, how="left")
        for axis in AXES:
            if merged[axis].nunique() < 3 or merged["transfer_difficulty_score"].nunique() < 2:
                rho, pval = np.nan, np.nan
            else:
                rho, pval = spearmanr(merged[axis], merged["transfer_difficulty_score"])
            corr_rows.append({
                "axis": axis, "band": band,
                "spearman_rho": float(rho) if rho == rho else np.nan,
                "spearman_pvalue": float(pval) if pval == pval else np.nan,
                "n_targets": int(len(merged)),
            })
    # Also pooled across all bands (per-axis overall)
    diff_axis = diff.merge(axis_df, left_on="target_city", right_index=True, how="left")
    for axis in AXES:
        rho, pval = spearmanr(diff_axis[axis], diff_axis["transfer_difficulty_score"])
        corr_rows.append({
            "axis": axis, "band": "__ALL_BANDS__",
            "spearman_rho": float(rho), "spearman_pvalue": float(pval),
            "n_targets": int(len(diff_axis)),
        })
    corr = pd.DataFrame(corr_rows)
    corr.to_parquet(OUT_DIR / "phase7_axis_correlation.parquet", index=False)
    print(f"\nD4: wrote phase7_axis_correlation.parquet ({len(corr):,} rows)")
    print("\nPer-axis overall correlation (pooled all bands):")
    overall = corr[corr["band"] == "__ALL_BANDS__"]
    print(overall[["axis", "spearman_rho", "spearman_pvalue", "n_targets"]].to_string(index=False))
    print("\nSignificant (band, axis) correlations (p < 0.05):")
    sig = corr[(corr["band"] != "__ALL_BANDS__") & (corr["spearman_pvalue"] < 0.05)]
    if len(sig):
        print(sig.sort_values("spearman_pvalue")[["axis", "band", "spearman_rho", "spearman_pvalue", "n_targets"]].to_string(index=False))
    else:
        print("  none")

    # JSON summary
    summary = {
        "difficulty_distribution": diff["transfer_difficulty_score"].value_counts().sort_index().to_dict(),
        "per_target_mean_difficulty": diff.groupby("target_city")["transfer_difficulty_score"].mean().to_dict(),
        "hard_cells": hard.to_dict(orient="records"),
        "axis_overall": overall.to_dict(orient="records"),
        "axis_band_significant": sig.to_dict(orient="records") if len(sig) else [],
        "cross_pair_calibration_median": float(transfer["calibration_ratio"].median()),
    }
    (OUT_DIR / "phase7_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print("\nwrote phase7_summary.json")


if __name__ == "__main__":
    main()
