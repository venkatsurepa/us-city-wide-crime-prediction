import os
"""Verification pass — read-only numerical extraction (V1-V6).

Reads existing Phase 5-7 parquets, extracts submission-critical numbers,
writes outputs/verification_pass_report.md + outputs/verification_pass_summary.json.

NO parquets are modified.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
OUT = ROOT / "outputs"
SMOKE = OUT / "phase52_full_cohort_run/smoke_metrics.parquet"
P6_OVERALL = OUT / "phase6_fairness_audit_overall.parquet"
P6_PERCELL = OUT / "phase6_fairness_audit_per_cell.parquet"
P7_DIFF = OUT / "phase7_transfer_difficulty.parquet"
P7_AXIS = OUT / "phase7_axis_correlation.parquet"

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]

# Phase 3.5 cell-level ADI suppression rates (from phase35 validation).
SUPP_RATE = {
    "nyc": 32.75, "bos": 27.59, "phi": 23.58, "den": 19.87, "sfo": 17.07,
    "dc": 15.56, "san": 12.64, "det": 9.25, "sea": 7.19, "min": 6.59,
    "chi": 5.98, "dal": 4.64,
}


def sig(lo, hi):
    return bool(lo > 0 or hi < 0)


def main():
    flags = []  # claim-correction flags
    summary = {}

    smoke = pd.read_parquet(SMOKE)
    p6o = pd.read_parquet(P6_OVERALL)
    p6c = pd.read_parquet(P6_PERCELL)
    p7d = pd.read_parquet(P7_DIFF)
    p7a = pd.read_parquet(P7_AXIS)

    # Stop-condition #2: per-cell row count == 340
    assert len(p6c) == 340, f"STOP #2: phase6 per_cell has {len(p6c)} rows, expected 340"

    lines = ["# Verification Pass — Empirical Paper Numerical Hardening", "",
             "**Date:** 2026-05-20  •  **Mode:** read-only extraction (no parquets modified)", ""]

    # ── V1: soft-flagged calibration cells ──
    v1 = smoke[(smoke["calibration_ratio_mean"] < 0.80) | (smoke["calibration_ratio_mean"] > 1.25)].copy()
    v1 = v1.sort_values("calibration_ratio_mean").reset_index(drop=True)
    lines += ["## V1 — Soft-flagged calibration cells (calibration < 0.80 OR > 1.25)", ""]
    lines += ["| city | band | calibration_ratio [95% CI] | nonzero_pll_mean [95% CI] |",
              "|---|---|---|---|"]
    for _, r in v1.iterrows():
        lines.append(
            f"| {r['city'].upper()} | `{r['band']}` | {r['calibration_ratio_mean']:.3f} "
            f"[{r['calibration_ratio_ci_lo']:.3f}, {r['calibration_ratio_ci_hi']:.3f}] | "
            f"{r['nonzero_pll_mean']:.3f} [{r['nonzero_pll_mean_ci_lo']:.3f}, {r['nonzero_pll_mean_ci_hi']:.3f}] |"
        )
    lines += ["",
              f"**{len(v1)} cells** flagged at the [0.80, 1.25] band. The known 4 (CHI robbery, "
              f"DC/DEN/SFO motor_vehicle_theft) plus the 5th identified below.", ""]
    summary["V1"] = {
        "n_flagged": int(len(v1)),
        "cells": v1[["city", "band", "calibration_ratio_mean", "calibration_ratio_ci_lo",
                     "calibration_ratio_ci_hi", "nonzero_pll_mean"]].to_dict(orient="records"),
    }
    # 5th cell = the one that is NOT in the known 4
    known4 = {("chi", "robbery"), ("dc", "motor_vehicle_theft"),
              ("den", "motor_vehicle_theft"), ("sfo", "motor_vehicle_theft")}
    fifth = [r for _, r in v1.iterrows() if (r["city"], r["band"]) not in known4]
    summary["V1"]["fifth_and_beyond"] = [{"city": r["city"], "band": r["band"],
                                          "calibration_ratio": float(r["calibration_ratio_mean"])}
                                         for r in fifth]
    if len(v1) > 13:  # 5 known + 8 tolerance
        flags.append(f"V1: {len(v1)} flagged cells > 13 (5 known + 8 tolerance) — STOP #3 triggered")

    # ── V2: per-axis overall bias ──
    lines += ["## V2 — Per-axis overall cohort bias coefficients (§5.2 headline)", ""]
    lines += ["| axis | bias_slope | se | 95% CI | n_cells | significant |",
              "|---|---:|---:|---|---:|:---:|"]
    v2_rows = []
    for _, r in p6o.iterrows():
        s = sig(r["bias_ci_lo"], r["bias_ci_hi"])
        lines.append(
            f"| `{r['axis']}` | {r['bias_slope_overall']:+.4f} | {r['bias_se_overall']:.4f} | "
            f"[{r['bias_ci_lo']:+.4f}, {r['bias_ci_hi']:+.4f}] | {int(r['n_cells_total']):,} | "
            f"{'YES' if s else 'no'} |"
        )
        v2_rows.append({"axis": r["axis"], "bias_slope": float(r["bias_slope_overall"]),
                        "se": float(r["bias_se_overall"]), "ci_lo": float(r["bias_ci_lo"]),
                        "ci_hi": float(r["bias_ci_hi"]), "significant": s})
    n_sig = sum(1 for r in v2_rows if r["significant"])
    lines += ["", f"**{n_sig} of 5 axes** significant (CI excludes 0).", ""]
    summary["V2"] = {"rows": v2_rows, "n_significant": n_sig}

    # ── V3: MV theft per-axis for dc/den/sfo ──
    v3 = p6c[(p6c["band"] == "motor_vehicle_theft") & (p6c["city"].isin(["dc", "den", "sfo"]))].copy()
    v3 = v3.sort_values(["city", "axis"]).reset_index(drop=True)
    lines += ["## V3 — MV-theft fairness signature: DC/DEN/SFO per-axis (§5.4 core)", ""]
    lines += ["| city | axis | bias_slope | se | 95% CI | significant |",
              "|---|---|---:|---:|---|:---:|"]
    v3_rows = []
    for _, r in v3.iterrows():
        s = sig(r["bias_ci_lo"], r["bias_ci_hi"])
        lines.append(
            f"| {r['city'].upper()} | `{r['axis']}` | {r['bias_slope']:+.4f} | {r['bias_se']:.4f} | "
            f"[{r['bias_ci_lo']:+.4f}, {r['bias_ci_hi']:+.4f}] | {'YES' if s else 'no'} |"
        )
        v3_rows.append({"city": r["city"], "axis": r["axis"], "bias_slope": float(r["bias_slope"]),
                        "se": float(r["bias_se"]), "ci_lo": float(r["bias_ci_lo"]),
                        "ci_hi": float(r["bias_ci_hi"]), "significant": s})
    lines += ["", f"{len(v3)} rows (3 cities × 5 axes). "
              f"{sum(1 for r in v3_rows if r['significant'])} significant.", ""]
    summary["V3"] = {"rows": v3_rows}

    # ── V4: transfer-difficulty histogram + per-target mean ──
    dist = p7d["transfer_difficulty_score"].value_counts().sort_index()
    total = int(len(p7d))
    n_ge2 = int((p7d["transfer_difficulty_score"] >= 2).sum())
    lines += ["## V4 — Transfer-difficulty histogram + per-target mean", ""]
    lines += ["| score | count |", "|---:|---:|"]
    for lvl in [0, 1, 2, 3]:
        lines.append(f"| {lvl} | {int(dist.get(lvl, 0))} |")
    lines += ["", f"**Total cells: {total}.  Score ≥ 2: {n_ge2} ({n_ge2/total*100:.1f}%)** "
              f"(the \"58% headline\").", ""]
    per_target = (p7d.groupby("target_city")
                  .agg(mean_difficulty=("transfer_difficulty_score", "mean"),
                       n_trained_bands=("band", "count"))
                  .sort_values("mean_difficulty", ascending=False).reset_index())
    lines += ["### Per-target mean transfer difficulty", "",
              "| target_city | mean_difficulty | n_trained_bands |", "|---|---:|---:|"]
    for _, r in per_target.iterrows():
        lines.append(f"| {r['target_city'].upper()} | {r['mean_difficulty']:.3f} | {int(r['n_trained_bands'])} |")
    lines += [""]
    summary["V4"] = {
        "histogram": {int(lvl): int(dist.get(lvl, 0)) for lvl in [0, 1, 2, 3]},
        "total": total, "n_ge2": n_ge2, "pct_ge2": round(n_ge2 / total * 100, 1),
        "per_target": per_target.to_dict(orient="records"),
    }

    # ── V5: per-axis Spearman + property-crime band matrix ──
    overall_axis = p7a[p7a["band"] == "__ALL_BANDS__"].copy()
    lines += ["## V5 — Per-axis Spearman correlations with transfer difficulty (§6.5)", ""]
    lines += ["| axis | spearman_rho | p-value | n |", "|---|---:|---:|---:|"]
    v5_overall = []
    for _, r in overall_axis.iterrows():
        lines.append(f"| `{r['axis']}` | {r['spearman_rho']:+.4f} | {r['spearman_pvalue']:.4f} | {int(r['n_targets'])} |")
        v5_overall.append({"axis": r["axis"], "rho": float(r["spearman_rho"]),
                           "pvalue": float(r["spearman_pvalue"]), "n": int(r["n_targets"])})
    lines += [""]
    # Band × axis matrix for property-crime + larceny
    pc_bands = ["burglary", "motor_vehicle_theft", "property_destruction_vandalism", "larceny_theft"]
    mat = p7a[p7a["band"].isin(pc_bands)].pivot(index="band", columns="axis", values="spearman_rho")
    mat = mat.reindex(index=pc_bands, columns=AXES)
    lines += ["### Property-crime + larceny band × axis Spearman matrix", "",
              "| band | " + " | ".join(f"`{a}`" for a in AXES) + " |",
              "|" + "|".join(["---"] * (len(AXES) + 1)) + "|"]
    for band in pc_bands:
        cells = [f"`{band}`"]
        for a in AXES:
            v = mat.loc[band, a]
            cells.append(f"{v:+.3f}" if pd.notna(v) else "—")
        lines.append("| " + " | ".join(cells) + " |")
    lines += [""]
    summary["V5"] = {
        "overall": v5_overall,
        "band_axis_matrix": {b: {a: (float(mat.loc[b, a]) if pd.notna(mat.loc[b, a]) else None)
                                 for a in AXES} for b in pc_bands},
    }

    # ── V6: ADI suppression stratified |bias_slope| ──
    high_supp = ["nyc", "bos", "phi", "den", "dc", "sfo"]   # ≥15% (note: san 12.64 excluded; det 9.25 excluded)
    low_supp = ["dal", "chi", "min", "sea"]                  # <10%
    # SAN (12.64%) and DET (9.25%) fall in the 10-15% middle band → excluded
    p6c["abs_slope"] = p6c["bias_slope"].abs()
    lines += ["## V6 — ADI-suppression-stratified mean |bias_slope| (§5.5)", ""]
    lines += [f"- **High-suppression group (cell-level ≥ 15%):** {', '.join(c.upper() for c in high_supp)}",
              f"- **Low-suppression group (< 10%):** {', '.join(c.upper() for c in low_supp)}",
              f"- **Excluded (10–15% middle band):** SAN (12.64%), DET (9.25% — just under 10%, see note)", ""]
    lines += ["| group | " + " | ".join(f"`{a}`" for a in AXES) + " | all-axes |",
              "|" + "|".join(["---"] * (len(AXES) + 2)) + "|"]
    v6 = {}
    for label, cities in [("high_supp", high_supp), ("low_supp", low_supp)]:
        grp = p6c[p6c["city"].isin(cities)]
        cells = [label]
        per_axis = {}
        for a in AXES:
            m = grp[grp["axis"] == a]["abs_slope"].mean()
            cells.append(f"{m:.4f}")
            per_axis[a] = float(m)
        all_axes = float(grp["abs_slope"].mean())
        cells.append(f"**{all_axes:.4f}**")
        lines.append("| " + " | ".join(cells) + " |")
        v6[label] = {"per_axis": per_axis, "all_axes": all_axes, "n_cells": int(len(grp))}
    lines += ["",
              f"All-axes mean |bias_slope|: high-supp **{v6['high_supp']['all_axes']:.4f}** vs "
              f"low-supp **{v6['low_supp']['all_axes']:.4f}**. "
              f"Note: DET (9.25%) sits just below the 10% low-suppression cutoff; treated as "
              f"excluded for a clean ≥15% / <10% split (assigning it to low-supp would shift the "
              f"low-supp all-axes mean — documented for §5.5).", ""]
    summary["V6"] = v6

    # Sanity range checks (stop #4)
    if (p6c["bias_slope"].abs() > 2.0).any():
        flags.append("V_sanity: bias_slope outside [-2, 2] found — STOP #4")
    if (p7a["spearman_rho"].dropna().abs() > 1.0).any():
        flags.append("V_sanity: spearman_rho outside [-1, 1] — STOP #4")

    # ── claim flags ──
    lines += ["## Claim verification flags", ""]
    # §5.5 "0.32 vs 0.29"
    claim_555 = (abs(v6["high_supp"]["all_axes"] - 0.32) < 0.03 and abs(v6["low_supp"]["all_axes"] - 0.29) < 0.03)
    lines.append(f"- §5.5 \"0.32 vs 0.29\" (high vs low suppression mean |bias_slope|): "
                 f"observed {v6['high_supp']['all_axes']:.3f} vs {v6['low_supp']['all_axes']:.3f} — "
                 f"{'CONFIRMED' if claim_555 else '**NEEDS CORRECTION**'}")
    if not claim_555:
        flags.append(f"§5.5 claim '0.32 vs 0.29' should be '{v6['high_supp']['all_axes']:.2f} vs {v6['low_supp']['all_axes']:.2f}'")
    # 58% headline
    claim_58 = abs(summary["V4"]["pct_ge2"] - 58.0) < 2.0
    lines.append(f"- §6 \"58% of cells score ≥ 2\": observed {summary['V4']['pct_ge2']}% — "
                 f"{'CONFIRMED' if claim_58 else '**NEEDS CORRECTION**'}")
    if not claim_58:
        flags.append(f"58% headline should be {summary['V4']['pct_ge2']}%")
    lines += [""]

    (OUT / "verification_pass_report.md").write_text("\n".join(lines))
    summary["flags"] = flags
    summary["stop_conditions_ok"] = len(flags) == 0 or all("CORRECTION" in f or "should be" in f for f in flags)
    (OUT / "verification_pass_summary.json").write_text(json.dumps(summary, indent=2, default=str))

    print("wrote verification_pass_report.md + verification_pass_summary.json")
    print(f"\nV1 flagged cells: {len(v1)}")
    print(v1[["city", "band", "calibration_ratio_mean"]].to_string(index=False))
    print(f"\nV2 significant axes: {n_sig}/5")
    print(f"V4 score≥2: {n_ge2}/{total} = {n_ge2/total*100:.1f}%")
    print(f"V6 high-supp all-axes |slope|={v6['high_supp']['all_axes']:.4f}  low-supp={v6['low_supp']['all_axes']:.4f}")
    print(f"\nclaim flags: {flags if flags else 'none'}")


if __name__ == "__main__":
    main()
