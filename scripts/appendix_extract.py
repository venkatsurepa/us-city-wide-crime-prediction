import os
"""Appendix extraction — read-only parquet → markdown tables.

Produces E-A, E-B, E-C (3 sub-tables), M-B. Reproducibility appendices
(E-D, M-D) and prose appendices (M-A, M-C) are written separately.

No parquets modified.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
OUT = ROOT / "outputs"

# Canonical unified-taxonomy declaration order (persons → property → society)
BAND_ORDER = [
    "homicide", "sexual_assault", "robbery", "aggravated_assault", "simple_assault",
    "burglary", "larceny_theft", "motor_vehicle_theft", "property_destruction_vandalism",
    "drug_weapon_public_order", "arson",
]
CITIES = ["BOS", "CHI", "DAL", "DC", "DEN", "DET", "MIN", "NYC", "PHI", "SAN", "SEA", "SFO"]
AXIS_ORDER = ["pct_hispanic", "adi_natrank", "pct_nh_black", "pct_nh_asian", "median_hh_income"]
AXIS_LABEL = {
    "pct_hispanic": "Hispanic %", "adi_natrank": "ADI national rank",
    "pct_nh_black": "NH Black %", "pct_nh_asian": "NH Asian %",
    "median_hh_income": "Median HH income",
}

manifest = {}


def band_sort_key(b):
    return BAND_ORDER.index(b) if b in BAND_ORDER else 99


# ────────────────────────── E-A ──────────────────────────
def build_e_a():
    smoke = pd.read_parquet(OUT / "phase52_full_cohort_run/smoke_metrics.parquet")
    part = json.loads((OUT / "phase52_band_participation.json").read_text())
    # pivot[band][city] = event count
    pivot = part["pivot"]
    smoke_idx = smoke.set_index([smoke["city"].str.upper(), "band"])

    rows = []
    n_trained = n_below = n_zero = 0
    for city in CITIES:
        for band in BAND_ORDER:
            n_ev = int(pivot.get(city, {}).get(band, 0))
            if n_ev >= 10_000:
                status = "trained"; n_trained += 1
            elif n_ev > 0:
                status = "below_threshold"; n_below += 1
            else:
                status = "zero"; n_zero += 1
            key = (city, band)
            if status == "trained" and key in smoke_idx.index:
                r = smoke_idx.loc[key]
                cal = f"{r['calibration_ratio_mean']:.3f}"
                cal_lo = f"{r['calibration_ratio_ci_lo']:.3f}"
                cal_hi = f"{r['calibration_ratio_ci_hi']:.3f}"
                pll = f"{r['nonzero_pll_mean']:.3f}"
                pll_lo = f"{r['nonzero_pll_mean_ci_lo']:.3f}"
                pll_hi = f"{r['nonzero_pll_mean_ci_hi']:.3f}"
                ntc = f"{int(r['n_test_cells']):,}"
            else:
                cal = cal_lo = cal_hi = pll = pll_lo = pll_hi = ntc = "—"
            rows.append((city, band, status, f"{n_ev:,}", cal, cal_lo, cal_hi, pll, pll_lo, pll_hi, ntc))

    lines = ["# Appendix E-A — Per-(City, Band) Full Metric Table", "",
             "All 132 (city, band) cells. Calibration + nonzero-PLL with 95% bootstrap CIs "
             "(5-seed ensemble, 5,000 pooled resamples) for trained cells. Source: "
             "`phase52_full_cohort_run/smoke_metrics.parquet` + `phase52_band_participation.json`.", "",
             "| City | Band | Status | Events (36mo) | Calib | Calib CI lo | Calib CI hi | nzPLL | nzPLL CI lo | nzPLL CI hi | Test cells |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    lines += ["", f"**Totals:** {n_trained} trained / {n_below} below-threshold / {n_zero} zero "
              f"= {n_trained + n_below + n_zero} cells."]
    (OUT / "appendix_e_a_per_city_band_metrics.md").write_text("\n".join(lines))
    manifest["E-A"] = {"rows": len(rows), "trained": n_trained, "below": n_below, "zero": n_zero}
    return n_trained, n_below, n_zero


# ────────────────────────── E-B ──────────────────────────
def build_e_b():
    d2 = pd.read_parquet(OUT / "phase6_fairness_audit_per_cell.parquet")
    d2["sig"] = ((d2["bias_ci_lo"] > 0) | (d2["bias_ci_hi"] < 0)).map({True: "Y", False: "N"})
    d2["abs_slope"] = d2["bias_slope"].abs()
    lines = ["# Appendix E-B — Per-(City, Band, Axis) Bias Coefficients", "",
             "All 340 (city, band, axis) cells (68 trained cells × 5 axes). OLS slope of "
             "test residual on standardized axis, 95% bootstrap CI. Sorted by axis, then "
             "|bias_slope| descending. Source: `phase6_fairness_audit_per_cell.parquet`.", ""]
    for axis in AXIS_ORDER:
        sub = d2[d2["axis"] == axis].sort_values("abs_slope", ascending=False)
        lines += [f"## {AXIS_LABEL[axis]} (`{axis}`)", "",
                  "| City | Band | slope | SE | CI lo | CI hi | Sig | n_cells | axis p25 | axis p75 |",
                  "|---|---|---:|---:|---:|---:|:--:|---:|---:|---:|"]
        for _, r in sub.iterrows():
            lines.append(
                f"| {r['city'].upper()} | {r['band']} | {r['bias_slope']:+.4f} | {r['bias_se']:.4f} | "
                f"{r['bias_ci_lo']:+.4f} | {r['bias_ci_hi']:+.4f} | {r['sig']} | {int(r['n_cells'])} | "
                f"{r['axis_p25']:.2f} | {r['axis_p75']:.2f} |"
            )
        lines.append("")
    (OUT / "appendix_e_b_per_cell_bias_coefficients.md").write_text("\n".join(lines))
    manifest["E-B"] = {"rows": int(len(d2))}
    return len(d2)


# ────────────────────────── E-C ──────────────────────────
def build_e_c():
    tm = pd.read_parquet(OUT / "phase7_transfer_matrix_with_cis.parquet")
    diff = pd.read_parquet(OUT / "phase7_transfer_difficulty.parquet")
    axc = pd.read_parquet(OUT / "phase7_axis_correlation.parquet")
    smoke = pd.read_parquet(OUT / "phase52_full_cohort_run/smoke_metrics.parquet")

    # E-C.1: full matrix incl. self-pairs (diagonal from smoke_metrics)
    diag_rows = []
    for _, r in smoke.iterrows():
        diag_rows.append({
            "source_city": r["city"], "target_city": r["city"], "band": r["band"],
            "calibration_ratio": r["calibration_ratio_mean"],
            "calibration_ci_lo": r["calibration_ratio_ci_lo"], "calibration_ci_hi": r["calibration_ratio_ci_hi"],
            "nonzero_pll_mean": r["nonzero_pll_mean"], "nonzero_pll_ci_lo": r["nonzero_pll_mean_ci_lo"],
            "nonzero_pll_ci_hi": r["nonzero_pll_mean_ci_hi"], "n_test_events": r["n_test_events"],
            "n_predicted_cells": r["n_test_cells"], "self_pair": True,
        })
    tm2 = tm.copy(); tm2["self_pair"] = False
    full = pd.concat([tm2, pd.DataFrame(diag_rows)], ignore_index=True)
    full["_bk"] = full["band"].map(band_sort_key)
    full = full.sort_values(["_bk", "source_city", "target_city"]).drop(columns="_bk")

    lines = ["# Appendix E-C — Transfer Matrix Raw Data", "",
             "Three sub-tables from Phase 7 cross-city transfer. Self-pairs (E-C.1) carry the "
             "Phase 5.2 in-city diagonal baseline.", "",
             "## E-C.1 — Full per-(source, target, band) transfer matrix", "",
             f"{len(full)} rows (560 cross-city + {len(diag_rows)} self-pairs). Source: "
             "`phase7_transfer_matrix_with_cis.parquet` + diagonal from `smoke_metrics.parquet`.", "",
             "| Source | Target | Band | Calib | Calib lo | Calib hi | nzPLL | nzPLL lo | nzPLL hi | Events | Cells | Self |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|:--:|"]
    for _, r in full.iterrows():
        lines.append(
            f"| {r['source_city'].upper()} | {r['target_city'].upper()} | {r['band']} | "
            f"{r['calibration_ratio']:.3f} | {r['calibration_ci_lo']:.3f} | {r['calibration_ci_hi']:.3f} | "
            f"{r['nonzero_pll_mean']:.3f} | {r['nonzero_pll_ci_lo']:.3f} | {r['nonzero_pll_ci_hi']:.3f} | "
            f"{int(r['n_test_events']):,} | {int(r['n_predicted_cells']):,} | "
            f"{'Y' if r['self_pair'] else ''} |"
        )

    # E-C.2: difficulty
    diff_s = diff.sort_values(["transfer_difficulty_score", "target_city"], ascending=[False, True])
    lines += ["", "## E-C.2 — Per-(target, band) transfer-difficulty scores", "",
              f"{len(diff)} (target, band) cells. Source: `phase7_transfer_difficulty.parquet`.", "",
              "| Target | Band | Baseline calib | Baseline PLL | Cal deg mean | Cal deg max | PLL deg mean | PLL deg max | Score |",
              "|---|---|---:|---:|---:|---:|---:|---:|:--:|"]
    for _, r in diff_s.iterrows():
        lines.append(
            f"| {r['target_city'].upper()} | {r['band']} | {r['baseline_cal']:.3f} | {r['baseline_pll']:.3f} | "
            f"{r['cal_degradation_mean']:+.3f} | {r['cal_degradation_max']:+.3f} | "
            f"{r['pll_degradation_mean']:+.3f} | {r['pll_degradation_max']:+.3f} | {int(r['transfer_difficulty_score'])} |"
        )

    # E-C.3: axis correlations (exclude __ALL_BANDS__ pooled rows, list per-band)
    axc_band = axc[axc["band"] != "__ALL_BANDS__"].copy()
    axc_band["abs_rho"] = axc_band["spearman_rho"].abs()
    axc_band["sig"] = (axc_band["spearman_pvalue"] < 0.05).map({True: "Y", False: "N"})
    lines += ["", "## E-C.3 — Per-(axis, band) Spearman correlations", "",
              f"{len(axc_band)} (axis, band) rows + 5 pooled-overall (shown last). "
              "Source: `phase7_axis_correlation.parquet`.", "",
              "| Axis | Band | Spearman ρ | p-value | n_targets | Sig |",
              "|---|---|---:|---:|---:|:--:|"]
    for axis in AXIS_ORDER:
        sub = axc_band[axc_band["axis"] == axis].sort_values("abs_rho", ascending=False)
        for _, r in sub.iterrows():
            rho = f"{r['spearman_rho']:+.4f}" if pd.notna(r["spearman_rho"]) else "—"
            pv = f"{r['spearman_pvalue']:.4f}" if pd.notna(r["spearman_pvalue"]) else "—"
            lines.append(f"| {AXIS_LABEL[axis]} | {r['band']} | {rho} | {pv} | {int(r['n_targets'])} | {r['sig']} |")
    # pooled overall
    pooled = axc[axc["band"] == "__ALL_BANDS__"]
    lines += ["", "### Per-axis pooled-overall (all bands)", "",
              "| Axis | Spearman ρ | p-value | n | Sig |", "|---|---:|---:|---:|:--:|"]
    for axis in AXIS_ORDER:
        r = pooled[pooled["axis"] == axis]
        if len(r):
            r = r.iloc[0]
            lines.append(f"| {AXIS_LABEL[axis]} | {r['spearman_rho']:+.4f} | {r['spearman_pvalue']:.4f} | "
                         f"{int(r['n_targets'])} | {'Y' if r['spearman_pvalue']<0.05 else 'N'} |")
    (OUT / "appendix_e_c_transfer_matrix.md").write_text("\n".join(lines))
    manifest["E-C"] = {"ec1_rows": int(len(full)), "ec2_rows": int(len(diff)), "ec3_rows": int(len(axc_band))}
    return len(full), len(diff), len(axc_band)


# ────────────────────────── M-B ──────────────────────────
def build_m_b():
    part = json.loads((OUT / "phase52_band_participation.json").read_text())
    pivot = part["pivot"]
    # Definitions + NIBRS/UCR mapping notes per unified category
    spec = {
        "homicide": ("Murder + non-negligent manslaughter.", "09A, 09B", "Criminal Homicide (Part I)"),
        "sexual_assault": ("Rape + sexual assault offenses.", "11A, 11B, 11C, 11D, 36A, 36B", "Rape (Part I)"),
        "robbery": ("Taking property by force or threat.", "120", "Robbery (Part I)"),
        "aggravated_assault": ("Assault with weapon or serious injury.", "13A", "Aggravated Assault (Part I)"),
        "simple_assault": ("Assault without weapon / minor injury.", "13B", "Other Assaults (Part II)"),
        "burglary": ("Unlawful entry to commit theft/felony.", "220", "Burglary (Part I)"),
        "larceny_theft": ("Theft of property without force/entry.", "23A-23H", "Larceny-Theft (Part I)"),
        "motor_vehicle_theft": ("Theft of a motor vehicle.", "240", "Motor Vehicle Theft (Part I)"),
        "property_destruction_vandalism": ("Destruction/damage/vandalism of property.", "290", "Vandalism (Part II)"),
        "drug_weapon_public_order": ("Drug/narcotic + weapon-law + public-order offenses.", "35A, 35B, 520, 90C, 90D, 90E", "Drug Abuse / Weapons (Part II)"),
        "arson": ("Intentional burning of property.", "200", "Arson (Part I)"),
    }
    lines = ["# Appendix M-B — Unified 11-Category Taxonomy Specification", "",
             "Canonical normative reference for the unified taxonomy. NIBRS Group A codes "
             "and UCR Part-I/II mappings are the conceptual backbone; per-city counts are the "
             "36-month window event totals. Source: `mappings/*.csv` + `phase52_band_participation.json`.", "",
             "## Taxonomy + crosswalk", "",
             "| # | Unified category | Scope | NIBRS Group A | UCR mapping |",
             "|---:|---|---|---|---|"]
    for i, band in enumerate(BAND_ORDER, 1):
        scope, nibrs, ucr = spec[band]
        lines.append(f"| {i} | `{band}` | {scope} | {nibrs} | {ucr} |")
    lines += ["", "## Per-city 36-month event counts", "",
              "| Unified category | " + " | ".join(CITIES) + " | Total |",
              "|---|" + "|".join(["---:"] * (len(CITIES) + 1)) + "|"]
    for band in BAND_ORDER:
        counts = [int(pivot.get(c, {}).get(band, 0)) for c in CITIES]
        lines.append(f"| `{band}` | " + " | ".join(f"{c:,}" for c in counts) + f" | **{sum(counts):,}** |")
    # column totals
    totals = [sum(int(pivot.get(c, {}).get(b, 0)) for b in BAND_ORDER) for c in CITIES]
    lines.append(f"| **Total** | " + " | ".join(f"**{t:,}**" for t in totals) + f" | **{sum(totals):,}** |")
    lines += ["", "Vendor-RMS note: Boston (BPD RMS), Denver/Detroit/Minneapolis (ArcGIS-FS "
              "vendor offense slugs), San Diego (NIBRS `ibr_offense`), Dallas (raw NIBRS "
              "`nibrs_code` + Group B/999/null → OOS_admin). Per-city mapping CSVs in `mappings/`."]
    (OUT / "appendix_m_b_taxonomy_spec.md").write_text("\n".join(lines))
    manifest["M-B"] = {"categories": len(BAND_ORDER), "cities": len(CITIES)}


def main():
    t, b, z = build_e_a()
    print(f"E-A: 132 cells = {t} trained / {b} below / {z} zero")
    assert (t, b, z) == (68, 56, 8), f"STOP #2: E-A counts {(t,b,z)} != (68,56,8)"
    n = build_e_b()
    print(f"E-B: {n} rows")
    assert n == 340, f"STOP #3: E-B rows {n} != 340"
    f, d, a = build_e_c()
    print(f"E-C: {f} matrix rows / {d} difficulty / {a} axis-band")
    build_m_b()
    print("M-B: written")
    (OUT / "appendix_extract_manifest_partial.json").write_text(json.dumps(manifest, indent=2))
    print("\nmanifest:", json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
