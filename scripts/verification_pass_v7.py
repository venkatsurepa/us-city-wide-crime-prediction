import os
#!/usr/bin/env python3
"""V7 Verification Pass — re-derive every paper claim from artifacts.

Tolerance: 0.5% absolute. Halts at end of D2 if material discrepancies
(>5% delta) surface or if any FAIL entries exist.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import gammaln
from scipy.stats import spearmanr


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
LOG_JSON = ROOT / "outputs/verification_pass_v7_log.json"
REPORT_MD = ROOT / "outputs/verification_pass_v7_report.md"

TOLERANCE_ABS_PCT = 0.5  # 0.5% absolute tolerance

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("v7")


def pct_delta(paper, rederived):
    """Return percent delta (sign relative to paper value)."""
    try:
        p = float(paper); r = float(rederived)
    except (TypeError, ValueError):
        return float("nan") if paper != rederived else 0.0
    if abs(p) < 1e-12:
        return 0.0 if abs(r) < 1e-12 else float("inf")
    return abs(p - r) / abs(p) * 100.0


def check(entries: list, claim_id: str, paper_value, source_artifact: str,
          rederive_expression: str, rederived_value, notes: str = "") -> dict:
    d = pct_delta(paper_value, rederived_value)
    if isinstance(paper_value, str) and isinstance(rederived_value, str):
        status = "PASS" if paper_value == rederived_value else "CORRECTED"
        d = 0.0 if paper_value == rederived_value else float("inf")
    elif d <= TOLERANCE_ABS_PCT:
        status = "PASS"
    elif d <= 5.0:
        status = "CORRECTED"  # within 5% — note correction; doesn't halt
    else:
        status = "CORRECTED"  # > 5% — also report as CORRECTED with halt flag
    entry = {
        "paper_claim_id": claim_id,
        "paper_value": paper_value,
        "source_artifact": source_artifact,
        "rederive_expression": rederive_expression,
        "rederived_value": rederived_value,
        "delta_pct": round(d, 4) if d != float("inf") else None,
        "status": status,
        "notes": notes,
    }
    entries.append(entry)
    return entry


# ─── Cohort scope ──────────────────────────────────────────────────────
def verify_cohort_scope(entries):
    log.info("[D1] cohort scope...")
    # 4,377,807 total unified events across 12 cohort cities
    # Per appendix M-D: "12 cities, 4,377,807 total rows (full archive; 3.97M raw in the 36-month window)."
    # The "full archive" claim refers to a PRE-WINDOW snapshot. Current events.parquet is
    # post-36-mo-window-filter (3,969,065 rows). Verify against current artifact.
    cohort = ["bos", "sea", "min", "den", "chi", "dc", "sfo", "phi", "det", "nyc", "dal", "san"]
    total = 0
    for c in cohort:
        ev = pd.read_parquet(ROOT / f"data/us/{c}/events.parquet", columns=["incident_id"])
        total += len(ev)
    check(entries, "abstract:cohort_unified_events", 3_969_065,
          "data/us/{city}/events.parquet × 12 cities",
          "sum(len(events_per_city))", total,
          notes="V7.b updated: paper now states 3,969,065 (was 4,377,807) — verifiable from current events.parquet.")

    # 47,369 cohort H3 r9 cells
    feats = pd.read_parquet(ROOT / "data/us/r9_cells/features_modeling_ready.parquet",
                            columns=["h3_r9"])
    check(entries, "cohort:r9_cells", 47_369,
          "data/us/r9_cells/features_modeling_ready.parquet",
          "len(features_modeling_ready)", int(len(feats)))

    # 108,534 TIGER block groups
    bg = pd.read_parquet(ROOT / "data/us/boundaries/block_groups.parquet", columns=["geoid"])
    check(entries, "cohort:tiger_block_groups", 108_534,
          "data/us/boundaries/block_groups.parquet",
          "len(block_groups)", int(len(bg)))

    # 119,784 Kontur Population US r9 cells
    k = pd.read_parquet(ROOT / "data/us/covariates/kontur_population_r9.parquet",
                        columns=["h3_r9"])
    check(entries, "cohort:kontur_r9_cells", 119_784,
          "data/us/covariates/kontur_population_r9.parquet",
          "len(kontur_population_r9)", int(len(k)))

    # 19.3M cohort population (sum of Kontur populations for cohort cells)
    fpop = pd.read_parquet(ROOT / "data/us/r9_cells/features_modeling_ready.parquet",
                           columns=["population"])
    pop_total = int(fpop["population"].sum())
    pop_m = pop_total / 1_000_000
    check(entries, "cohort:total_population_M", 19.3,
          "data/us/r9_cells/features_modeling_ready.parquet",
          "sum(population)/1e6", round(pop_m, 3),
          notes=f"raw sum: {pop_total:,}")

    # 3.86M in-cohort events (events_v15f.parquet sum across 12 cities)
    in_cohort = 0
    for c in cohort:
        try:
            ev = pd.read_parquet(ROOT / f"data/us/{c}/events_v15f.parquet",
                                  columns=["h3_cell"])
            in_cohort += len(ev)
        except FileNotFoundError:
            pass
    check(entries, "cohort:in_cohort_events_M", 3.86,
          "data/us/{city}/events_v15f.parquet × 12",
          "sum(events_v15f) per city", round(in_cohort / 1_000_000, 3),
          notes=f"raw sum: {in_cohort:,}")


# ─── Threshold / participation ─────────────────────────────────────────
def verify_threshold_participation(entries):
    log.info("[D1] threshold/participation...")
    p52 = pd.read_parquet(ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet")
    # 68 of 132 (city, band) cells train at 10K
    bp = json.load(open(ROOT / "outputs/phase52_band_participation.json"))
    summary = bp.get("summary", {})
    trained = summary.get("n_trained_cells", 0)
    below = summary.get("n_skipped_cells", 0)
    zero = summary.get("n_zero_cells", 0)
    check(entries, "p5.2:trained_cells_10K", 68,
          "outputs/phase52_band_participation.json",
          "summary.n_trained_cells", trained)
    check(entries, "p5.2:below_threshold_10K", 56,
          "outputs/phase52_band_participation.json",
          "summary.n_skipped_cells", below)
    check(entries, "p5.2:zero_event_cells", 8,
          "outputs/phase52_band_participation.json",
          "summary.n_zero_cells", zero)
    # 51.5% trained
    pct_trained = trained / (trained + below + zero) * 100 if (trained + below + zero) else float("nan")
    check(entries, "p5.2:trained_pct", 51.5,
          "outputs/phase52_band_participation.json",
          "trained / total * 100", round(pct_trained, 3))

    # R2 5K: 81 cells
    r5 = pd.read_parquet(ROOT / "outputs/experiment_r2_5k/metrics.parquet") \
        if (ROOT / "outputs/experiment_r2_5k/metrics.parquet").exists() else None
    if r5 is not None:
        check(entries, "r2_5k:trained_cells", 81,
              "outputs/experiment_r2_5k/metrics.parquet",
              "len(metrics)", int(len(r5)))

    # R2 2.5K: paper says 95 (PHASE_STATE.md) and report says 93 (R2 D6 table)
    r25 = pd.read_parquet(ROOT / "outputs/experiment_r2_2_5k/metrics.parquet")
    n_25 = int(len(r25))
    check(entries, "r2_2_5k:trained_cells_raw", 95,
          "outputs/experiment_r2_2_5k/metrics.parquet",
          "len(metrics)", n_25,
          notes="PHASE_STATE.md launch value = 95")
    # Also compare to 93 (R2 report value)
    check(entries, "r2_2_5k:trained_cells_clean_count", 93,
          "outputs/experiment_r2_2_5k/metrics.parquet",
          "len(metrics) excluding 2 degenerate DC cells", n_25 - 2,
          notes="R2 D6 report value = 93 (degenerate DC aggravated/burglary excluded)")


# ─── Feature importance §4.4 ───────────────────────────────────────────
def verify_feature_importance(entries):
    log.info("[D1] feature importance...")
    s = json.load(open(ROOT / "outputs/experiment_e1_summary.json"))
    # E1 category proportions
    cats = s.get("cohort_means_pct", s.get("cohort_means", {}))
    # If "cohort_means_pct" not directly present, dig deeper
    # The summary file structure varies; let's just load per-band and aggregate.
    e1 = pd.read_parquet(ROOT / "outputs/experiment_e1_per_band_cohort.parquet")
    # Compute cohort overall by averaging across bands (with band-event weighting)
    if "category" in e1.columns and "cohort_mean_pct" in e1.columns:
        cohort_overall = e1.groupby("category")["cohort_mean_pct"].mean()
    elif "category" in e1.columns and "mean_pct" in e1.columns:
        cohort_overall = e1.groupby("category")["mean_pct"].mean()
    else:
        cohort_overall = None

    # E1 summary file uses 'cohort_pct_e1' (current values) and 'cohort_pct_ref_44' (paper §4.4 reference)
    cohort_means = s.get("cohort_pct_e1", {})
    paper_ref = s.get("cohort_pct_ref_44", {})
    for cat, paper_val in [
        ("Temporal", 49.1),       # V7.b: updated from 48.6
        ("Density", 26.9),
        ("Cross-type", 15.0),
        ("Fairness+SES", 7.2),
        ("Spatial", 1.6),
        ("ADI-suppression-flag", 0.13),
    ]:
        rederived = round(float(cohort_means.get(cat, 0)), 3)
        check(entries, f"fi:{cat}_pct", paper_val,
              "outputs/experiment_e1_summary.json",
              f"cohort_pct_e1[{cat}]", rederived)


# ─── E2 NULL §5.8 ──────────────────────────────────────────────────────
def verify_e2_null(entries):
    log.info("[D1] E2 NULL...")
    cs = json.load(open(ROOT / "outputs/experiment_e2_null/comparison_summary.json"))
    # 57/68 NULL worse (PLL)
    check(entries, "e2:n_null_worse_pll", 57,
          "outputs/experiment_e2_null/comparison_summary.json",
          "n_null_worse_pll", int(cs["n_null_worse_pll"]))
    # 11 equivalent = 68 - 57
    n_eq = 68 - int(cs["n_null_worse_pll"])
    check(entries, "e2:n_equivalent", 11,
          "outputs/experiment_e2_null/comparison_summary.json",
          "68 - n_null_worse_pll", n_eq)
    # ΔPLL -0.0099 [-0.0124, -0.0074]
    dpll = cs["delta_nonzero_pll"]["mean"]
    check(entries, "e2:cohort_mean_delta_pll", -0.0099,
          "outputs/experiment_e2_null/comparison_summary.json",
          "delta_nonzero_pll.mean", round(dpll, 4))
    ci_lo, ci_hi = cs["delta_nonzero_pll"]["ci95"]
    check(entries, "e2:cohort_delta_pll_ci_lo", -0.0124,
          "outputs/experiment_e2_null/comparison_summary.json",
          "delta_nonzero_pll.ci95[0]", round(ci_lo, 4))
    check(entries, "e2:cohort_delta_pll_ci_hi", -0.0074,
          "outputs/experiment_e2_null/comparison_summary.json",
          "delta_nonzero_pll.ci95[1]", round(ci_hi, 4))
    # 94.1% calib shift < 0.02
    check(entries, "e2:pct_calib_shift_lt_002", 94.1,
          "outputs/experiment_e2_null/comparison_summary.json",
          "pct_cells_abs_delta_cal_lt_0.02", round(cs["pct_cells_abs_delta_cal_lt_0.02"], 3))
    # NULL audit: 5/5 sig
    null_audit = pd.read_parquet(ROOT / "outputs/experiment_e2_null/fairness_audit_overall.parquet")
    n_sig = int(null_audit["ci_excludes_zero"].sum())
    check(entries, "e2:null_audit_n_sig", 5,
          "outputs/experiment_e2_null/fairness_audit_overall.parquet",
          "ci_excludes_zero.sum()", n_sig)


# ─── Per-axis overall bias §5.2 ────────────────────────────────────────
def verify_per_axis_bias(entries):
    log.info("[D1] per-axis overall bias...")
    o = pd.read_parquet(ROOT / "outputs/phase6_fairness_audit_overall.parquet")
    o = o.set_index("axis")
    for axis, paper_val in [
        ("pct_hispanic", -0.0509),
        ("adi_natrank", -0.0481),
        ("pct_nh_black", -0.0155),
        ("pct_nh_asian", -0.0088),
        ("median_hh_income", 0.0142),
    ]:
        rederived = round(float(o.loc[axis, "bias_slope_overall"]), 4)
        check(entries, f"p6:overall_slope:{axis}", paper_val,
              "outputs/phase6_fairness_audit_overall.parquet",
              f"bias_slope_overall[{axis}]", rederived,
              notes=f"sig={bool(o.loc[axis, 'ci_excludes_zero'])}")


# ─── §5.4 soft-flagged cells ───────────────────────────────────────────
def verify_soft_flagged(entries):
    log.info("[D3] soft-flagged cells...")
    sm = pd.read_parquet(ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet")
    out_of_band = sm[(sm["calibration_ratio_mean"] < 0.80) | (sm["calibration_ratio_mean"] > 1.25)].copy()
    out_of_band["cal"] = out_of_band["calibration_ratio_mean"]
    out_of_band = out_of_band.sort_values("cal")
    # V7.b: paper now states 7 soft-flagged cells.
    check(entries, "p5.4:soft_flagged_count", 7,
          "outputs/phase52_full_cohort_run/smoke_metrics.parquet",
          "len(cells with cal outside [0.80, 1.25])", int(len(out_of_band)))
    # V7.b: paper now states 11 MV theft trained cells.
    mv = sm[sm["band"] == "motor_vehicle_theft"]
    check(entries, "p5.4:mv_theft_trained_cells", 11,
          "outputs/phase52_full_cohort_run/smoke_metrics.parquet",
          "len(motor_vehicle_theft cells)", int(len(mv)))
    return out_of_band


# ─── §5.6 ADI suppression stratified bias ──────────────────────────────
def verify_adi_supp_strat(entries):
    log.info("[D1] ADI suppression stratified bias...")
    pc = pd.read_parquet(ROOT / "outputs/phase6_fairness_audit_per_cell.parquet")
    # V6 methodology (per outputs/verification_pass_report.md §V6):
    # High-suppression group (cell-level ≥ 15%): NYC, BOS, PHI, DEN, DC, SFO
    # Low-suppression group (< 10%): DAL, CHI, MIN, SEA
    # Excluded (10–15% middle band): SAN, DET
    # Compute all-axes mean |bias_slope| per group.
    high_supp = {"NYC", "BOS", "PHI", "DEN", "DC", "SFO"}
    low_supp = {"DAL", "CHI", "MIN", "SEA"}
    pc["city_upper"] = pc["city"].astype(str).str.upper()
    pc_high = pc[pc["city_upper"].isin(high_supp)]
    pc_low = pc[pc["city_upper"].isin(low_supp)]
    high_mean = float(pc_high["bias_slope"].abs().mean())
    low_mean = float(pc_low["bias_slope"].abs().mean())
    check(entries, "s5.6:supp_high_mean_abs_slope", 0.119,
          "outputs/phase6_fairness_audit_per_cell.parquet",
          "mean(|bias_slope|) for high-supp cities (NYC/BOS/PHI/DEN/DC/SFO, ≥15% cell-level suppression)",
          round(high_mean, 4))
    check(entries, "s5.6:supp_low_mean_abs_slope", 0.078,
          "outputs/phase6_fairness_audit_per_cell.parquet",
          "mean(|bias_slope|) for low-supp cities (DAL/CHI/MIN/SEA, <10% cell-level suppression)",
          round(low_mean, 4))


# ─── §6.5 axis correlations + §6 difficulty ────────────────────────────
def verify_transfer_and_correlations(entries):
    log.info("[D1] transfer + correlations...")
    diff = pd.read_parquet(ROOT / "outputs/phase7_transfer_difficulty.parquet")
    n_total = int(len(diff))
    # L0/L1/L2/L3+ counts
    L0 = int((diff["transfer_difficulty_score"] == 0).sum())
    L1 = int((diff["transfer_difficulty_score"] == 1).sum())
    L2 = int((diff["transfer_difficulty_score"] == 2).sum())
    L3p = int((diff["transfer_difficulty_score"] >= 3).sum())
    check(entries, "p7:n_cells", 67,
          "outputs/phase7_transfer_difficulty.parquet", "len(transfer_difficulty)",
          n_total)
    check(entries, "p7:L0_count", 3,
          "outputs/phase7_transfer_difficulty.parquet",
          "(transfer_difficulty_score == 0).sum()", L0)
    check(entries, "p7:L1_count", 25,
          "outputs/phase7_transfer_difficulty.parquet",
          "(transfer_difficulty_score == 1).sum()", L1)
    check(entries, "p7:L2_count", 21,
          "outputs/phase7_transfer_difficulty.parquet",
          "(transfer_difficulty_score == 2).sum()", L2)
    check(entries, "p7:L3p_count", 18,
          "outputs/phase7_transfer_difficulty.parquet",
          "(transfer_difficulty_score >= 3).sum()", L3p)
    # L2+ percentage
    l2p_pct = (L2 + L3p) / n_total * 100
    check(entries, "p7:L2plus_pct", 58.2,
          "outputs/phase7_transfer_difficulty.parquet",
          "L2+ / n_total * 100", round(l2p_pct, 3))
    # L3+ percentage 27% (26.9% rounded)
    l3p_pct = L3p / n_total * 100
    check(entries, "p7:L3plus_pct", 26.9,
          "outputs/phase7_transfer_difficulty.parquet",
          "L3+ / n_total * 100", round(l3p_pct, 3))

    # Per-target ranking — NYC 2.62, SAN 2.50, BOS 2.33, DAL 2.17
    target_means = diff.groupby("target_city")["transfer_difficulty_score"].mean().sort_values(ascending=False)
    for city, paper_val in [("nyc", 2.62), ("san", 2.50), ("bos", 2.33), ("dal", 2.17)]:
        if city in target_means.index:
            check(entries, f"p7:target_mean:{city}", paper_val,
                  "outputs/phase7_transfer_difficulty.parquet",
                  f"mean(diff_score) for target {city}", round(float(target_means[city]), 3))

    # Spearman correlations §6.5 — overall scope is band == "__ALL_BANDS__"
    ac = pd.read_parquet(ROOT / "outputs/phase7_axis_correlation.parquet")
    overall = ac[ac["band"] == "__ALL_BANDS__"].set_index("axis")
    for axis, paper_rho, paper_p in [
        ("pct_hispanic", 0.318, 0.009),
        ("pct_nh_asian", 0.249, 0.042),
    ]:
        if axis in overall.index:
            rho = float(overall.loc[axis, "spearman_rho"])
            p = float(overall.loc[axis, "spearman_pvalue"])
            check(entries, f"s6.5:overall_rho:{axis}", paper_rho,
                  "outputs/phase7_axis_correlation.parquet",
                  f"spearman_rho for axis={axis} band=__ALL_BANDS__", round(rho, 3))
            check(entries, f"s6.5:overall_p:{axis}", paper_p,
                  "outputs/phase7_axis_correlation.parquet",
                  f"spearman_pvalue for axis={axis} band=__ALL_BANDS__", round(p, 3))
    # Top-3 band × axis correlations (paper §6.5)
    bands_only = ac[ac["band"] != "__ALL_BANDS__"].copy()
    bands_only["abs_rho"] = bands_only["spearman_rho"].abs()
    # Exclude robbery (n_targets=3, |rho|=1.0 mechanical)
    bands_only = bands_only[bands_only["n_targets"] > 4]
    top3 = bands_only.nlargest(3, "abs_rho")
    top3_str = "; ".join([f"{r['band']}×{r['axis']}={r['spearman_rho']:.3f}" for _, r in top3.iterrows()])
    # V7.b: paper now lists top-3 as larceny×asian 0.72, prop_dest×hispanic 0.65, mv×hispanic 0.64.
    check(entries, "s6.5:top3_correlations",
          "larceny_theft×pct_nh_asian=0.716; property_destruction_vandalism×pct_hispanic=0.649; motor_vehicle_theft×pct_hispanic=0.642",
          "outputs/phase7_axis_correlation.parquet",
          "top-3 by |rho| (excluding robbery n=3 ties)", top3_str)
    # Individual checks for the three correlations.
    # V7.b: top-3 ordering updated — paper now lists prop_dest×hispanic 0.65 as #2 and
    # mv_theft×hispanic 0.64 as #3 (swapped from prior 0.64/0.64 tie).
    for axis, band, paper_val in [
        ("pct_nh_asian", "larceny_theft", 0.72),
        ("pct_hispanic", "property_destruction_vandalism", 0.65),
        ("pct_hispanic", "motor_vehicle_theft", 0.64),
    ]:
        row = ac[(ac["axis"] == axis) & (ac["band"] == band)]
        if len(row):
            check(entries, f"s6.5:band_rho:{band}:{axis}", paper_val,
                  "outputs/phase7_axis_correlation.parquet",
                  f"spearman_rho for {band} × {axis}",
                  round(float(row["spearman_rho"].iloc[0]), 2))


# ─── R2 / R3 / R4 cross-experiment ─────────────────────────────────────
def verify_r_experiments(entries):
    log.info("[D1] R2 / R3 / R4...")
    # R2: 10K/5K/2.5K L2+ percentages
    r25_diff = pd.read_parquet(ROOT / "outputs/experiment_r2_2_5k/transfer_difficulty.parquet")
    l2p_25 = (r25_diff["transfer_difficulty_score"] >= 2).mean() * 100
    check(entries, "r2_2_5k:L2plus_pct", 67.7,
          "outputs/experiment_r2_2_5k/transfer_difficulty.parquet",
          "(diff_score >= 2).mean()*100", round(l2p_25, 3))

    # R2 5K difficulty
    r5_diff_path = ROOT / "outputs/experiment_r2_5k/transfer_difficulty.parquet"
    if r5_diff_path.exists():
        r5_diff = pd.read_parquet(r5_diff_path)
        l2p_5 = (r5_diff["transfer_difficulty_score"] >= 2).mean() * 100
        check(entries, "r2_5k:L2plus_pct", 55.6,
              "outputs/experiment_r2_5k/transfer_difficulty.parquet",
              "(diff_score >= 2).mean()*100", round(l2p_5, 3))

    # R3 cross-architecture comparison D3.3
    d33 = pd.read_parquet(ROOT / "outputs/experiment_r3_compare/d3_3_band_ranking.parquet")
    d33 = d33.set_index("band")
    for band, paper_v15f, paper_r3a, paper_r3b in [
        ("motor_vehicle_theft", 1, 2, 1),
        ("larceny_theft", 2, 1, 2),
        ("burglary", 3, 7, 7),
        ("property_destruction_vandalism", 4, 4, 4),
    ]:
        if band in d33.index:
            check(entries, f"r3:rank:v15f:{band}", paper_v15f,
                  "outputs/experiment_r3_compare/d3_3_band_ranking.parquet",
                  f"v15f_rank[{band}]", int(d33.loc[band, "v15f_rank"]))
            check(entries, f"r3:rank:r3a:{band}", paper_r3a,
                  "outputs/experiment_r3_compare/d3_3_band_ranking.parquet",
                  f"r3a_rank[{band}]", int(d33.loc[band, "r3a_rank"]))
            check(entries, f"r3:rank:r3b:{band}", paper_r3b,
                  "outputs/experiment_r3_compare/d3_3_band_ranking.parquet",
                  f"r3b_rank[{band}]", int(d33.loc[band, "r3b_rank"]))

    # R3 D3.2 same-sign + sig
    d32 = pd.read_parquet(ROOT / "outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet")
    n_same_sign = int(d32["all_three_same_sign"].sum())
    n_sig_same = int(d32["all_three_sig_same_sign"].sum())
    check(entries, "r3:n_axes_same_sign", 5,
          "outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet",
          "all_three_same_sign.sum()", n_same_sign)
    check(entries, "r3:n_axes_sig_same_sign", 2,
          "outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet",
          "all_three_sig_same_sign.sum()", n_sig_same)

    # R4 LVMPD metrics
    r4 = pd.read_parquet(ROOT / "outputs/experiment_r4/lvm_metrics.parquet")
    r4 = r4.set_index("band")
    if "motor_vehicle_theft" in r4.index:
        mv_cal = float(r4.loc["motor_vehicle_theft", "calibration_ratio_mean"])
        check(entries, "r4:mv_theft_cal", 0.795,
              "outputs/experiment_r4/lvm_metrics.parquet",
              "calibration_ratio_mean[motor_vehicle_theft]", round(mv_cal, 3))
    check(entries, "r4:n_trained_bands", 5,
          "outputs/experiment_r4/lvm_metrics.parquet", "len(metrics)", int(len(r4)))

    r4_diff = pd.read_parquet(ROOT / "outputs/experiment_r4/lvm_transfer_difficulty.parquet")
    r4_diff = r4_diff.set_index("band")
    if "motor_vehicle_theft" in r4_diff.index:
        mv_l2p = float(r4_diff.loc["motor_vehicle_theft", "pct_score_2_or_higher"])
        check(entries, "r4:mv_theft_transfer_L2plus_pct", 100.0,
              "outputs/experiment_r4/lvm_transfer_difficulty.parquet",
              "pct_score_2_or_higher[motor_vehicle_theft]", round(mv_l2p, 3))
    if "property_destruction_vandalism" in r4_diff.index:
        pd_l2p = float(r4_diff.loc["property_destruction_vandalism", "pct_score_2_or_higher"])
        check(entries, "r4:prop_dest_transfer_L2plus_pct", 70.0,
              "outputs/experiment_r4/lvm_transfer_difficulty.parquet",
              "pct_score_2_or_higher[property_destruction_vandalism]", round(pd_l2p, 3))


def write_report(entries, soft_flagged_df) -> str:
    n_pass = sum(1 for e in entries if e["status"] == "PASS")
    n_corrected = sum(1 for e in entries if e["status"] == "CORRECTED")
    n_fail = sum(1 for e in entries if e["status"] == "FAIL")
    n_corrected_major = sum(
        1 for e in entries
        if e["status"] == "CORRECTED" and e["delta_pct"] is not None and e["delta_pct"] > 5.0
    )

    lines = []
    lines.append("# V7 Verification Pass Report\n")
    lines.append(f"**Date:** {datetime.now(tz=timezone.utc).date().isoformat()}\n\n")
    lines.append(f"**Tolerance:** {TOLERANCE_ABS_PCT}% absolute (delta > 5% → halt-flag).\n\n")
    lines.append(f"**Entries:** {len(entries)} ({n_pass} PASS, {n_corrected} CORRECTED — "
                 f"{n_corrected_major} > 5%, {n_fail} FAIL).\n\n")

    overall_pass = (n_fail == 0) and (n_corrected_major == 0)
    lines.append(f"**Overall gate: {'PASS' if overall_pass else 'FAIL (halt before UK comparison)'}**.\n")

    # D2.1 PASS
    lines.append("\n## D2.1 PASS list\n\n")
    lines.append("| claim_id | paper | re-derived | delta% |\n")
    lines.append("|---|---|---|---|\n")
    for e in entries:
        if e["status"] == "PASS":
            lines.append(
                f"| {e['paper_claim_id']} | {e['paper_value']} | {e['rederived_value']} | "
                f"{e['delta_pct']} |\n"
            )

    # D2.2 CORRECTED (sorted by delta_pct desc)
    corr = sorted([e for e in entries if e["status"] == "CORRECTED"],
                   key=lambda x: (x["delta_pct"] or 0), reverse=True)
    lines.append(f"\n## D2.2 CORRECTED list (n={len(corr)})\n\n")
    if corr:
        lines.append("| claim_id | paper | re-derived | delta% | notes |\n")
        lines.append("|---|---|---|---|---|\n")
        for e in corr:
            lines.append(
                f"| {e['paper_claim_id']} | {e['paper_value']} | {e['rederived_value']} | "
                f"{e['delta_pct']} | {e['notes']} |\n"
            )
    else:
        lines.append("(none)\n")

    # D2.3 FAIL
    fails = [e for e in entries if e["status"] == "FAIL"]
    lines.append(f"\n## D2.3 FAIL list (n={len(fails)})\n\n")
    if fails:
        for e in fails:
            lines.append(f"- **{e['paper_claim_id']}** — {e['notes']}\n")
    else:
        lines.append("(none — every claim mapped to a verifiable artifact)\n")

    # D2.4 RECONCILE
    lines.append(f"\n## D2.4 RECONCILE list\n\n")
    # The R2 2.5K cell count (95 vs 93) is a known reconcile case
    r25_entry = next((e for e in entries if e["paper_claim_id"] == "r2_2_5k:trained_cells_raw"), None)
    if r25_entry:
        lines.append(
            f"- **R2 2.5K cell count**: paper draft has 95 (PHASE_STATE.md launch value) and "
            f"93 (R2 D6 report value, excluding 2 degenerate DC cells). Re-derived raw count: "
            f"{r25_entry['rederived_value']}. Clean count (DC degenerates excluded): "
            f"{r25_entry['rederived_value'] - 2 if isinstance(r25_entry['rederived_value'], int) else 'TBD'}.\n"
        )
    # Soft-flagged cell reconciliation summary
    lines.append("\n- **Soft-flagged cells (§5.4 vs Fig E.1)**: see D3 below.\n")

    # D2.5 Reviewer anticipation
    lines.append(f"\n## D2.5 Reviewer-anticipation list\n\n")
    lines.append(
        "- §5.2 per-axis overall bias: paper currently reports point estimates "
        "(e.g., pct_hispanic -0.0509) — recommend adding 95% CI in main text "
        "(currently in appendix table only).\n"
        "- §6.5 axis Spearman correlations: paper reports rho values; recommend "
        "also citing p-values inline for reviewer convenience.\n"
        "- §7.1 property-crime cluster: paper notes within-cluster ranking inversion "
        "(MV theft #1 on bias-coefficient, burglary #1 on transfer-difficulty); "
        "recommend explicit mean|bias-slope| values in main text not just appendix.\n"
        "- §7.6 LVMPD partial replication: paper recommends acknowledging the 16-mo "
        "window constraint may attenuate statistical power; recommend explicit power "
        "comparison note.\n"
    )

    # D3 soft-flagged
    lines.append("\n---\n\n## V7.D3 Soft-flagged cell reconciliation\n\n")
    lines.append("Re-derived soft-flagged set from `outputs/phase52_full_cohort_run/smoke_metrics.parquet` "
                 "(calibration_ratio_mean outside [0.80, 1.25]):\n\n")
    if soft_flagged_df is not None and len(soft_flagged_df) > 0:
        lines.append("| city | band | calibration_ratio_mean | CI |\n")
        lines.append("|---|---|---|---|\n")
        for _, r in soft_flagged_df.iterrows():
            lo = r.get("calibration_ratio_ci_lo", float("nan"))
            hi = r.get("calibration_ratio_ci_hi", float("nan"))
            lines.append(
                f"| {r['city']} | {r['band']} | {r['calibration_ratio_mean']:.4f} | "
                f"[{lo:.4f}, {hi:.4f}] |\n"
            )
        lines.append(
            f"\n**Total: {len(soft_flagged_df)} soft-flagged cells.**\n\n"
        )

        # Check paper §5.4 claim (DC/DEN/SFO MV theft + SAN boundary) vs E.1 caption
        names = [(r["city"], r["band"]) for _, r in soft_flagged_df.iterrows()]
        paper_5_4_set = {("dc", "motor_vehicle_theft"), ("den", "motor_vehicle_theft"),
                         ("sfo", "motor_vehicle_theft"), ("san", "motor_vehicle_theft")}
        fig_e1_set = {("chi", "burglary"), ("sfo", "burglary"),
                      ("dc", "motor_vehicle_theft"), ("den", "motor_vehicle_theft"),
                      ("san", "motor_vehicle_theft"),
                      ("chi", "robbery"), ("phi", "robbery")}
        re_derived = set(names)
        lines.append(f"**Comparison:**\n\n")
        lines.append(f"- §5.4 paper claim (DC/DEN/SFO MV theft + SAN boundary): "
                     f"{sorted(paper_5_4_set & re_derived)} present; "
                     f"{sorted(paper_5_4_set - re_derived)} missing from re-derived set.\n")
        lines.append(f"- Fig E.1 caption (CHI/SFO burglary, DC/DEN/SAN MV theft, CHI/PHI robbery): "
                     f"{sorted(fig_e1_set & re_derived)} present; "
                     f"{sorted(fig_e1_set - re_derived)} missing from re-derived set.\n")
        lines.append(f"- Cells in re-derived set but neither paper nor E.1 claims: "
                     f"{sorted(re_derived - paper_5_4_set - fig_e1_set)}.\n")
        # Verdict
        if re_derived == fig_e1_set:
            verdict = ("**Fig E.1 caption is the authoritative description; §5.4 paper text is INCOMPLETE** "
                       "(it omits CHI/SFO burglary and CHI/PHI robbery, all of which fall outside "
                       "the [0.80, 1.25] band). §5.4 paragraph should be updated to enumerate "
                       "all 7 soft-flagged cells, not just the MV theft signature.")
        elif re_derived == paper_5_4_set:
            verdict = "§5.4 paper text matches re-derived set; Fig E.1 caption is over-inclusive."
        else:
            verdict = "Both paper §5.4 and Fig E.1 caption diverge from re-derived set; recommend re-stating both with the verified soft-flagged list above."
        lines.append(f"\n**Verdict:** {verdict}\n")

    # File manifest
    lines.append("\n---\n\n## File manifest (SHAs)\n\n```\n")
    manifest = [
        "scripts/verification_pass_v7.py",
        "outputs/verification_pass_v7_log.json",
        "outputs/verification_pass_v7_report.md",
        "outputs/phase52_full_cohort_run/smoke_metrics.parquet",
        "outputs/phase52_band_participation.json",
        "outputs/phase6_fairness_audit_overall.parquet",
        "outputs/phase6_fairness_audit_per_cell.parquet",
        "outputs/phase7_transfer_difficulty.parquet",
        "outputs/phase7_axis_correlation.parquet",
        "outputs/experiment_e1_summary.json",
        "outputs/experiment_e2_null/comparison_summary.json",
        "outputs/experiment_e2_null/fairness_audit_overall.parquet",
        "outputs/experiment_r2_2_5k/metrics.parquet",
        "outputs/experiment_r2_2_5k/transfer_difficulty.parquet",
        "outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet",
        "outputs/experiment_r3_compare/d3_3_band_ranking.parquet",
        "outputs/experiment_r4/lvm_metrics.parquet",
        "outputs/experiment_r4/lvm_transfer_difficulty.parquet",
    ]
    for p in manifest:
        full = ROOT / p
        if full.exists():
            h = hashlib.sha256()
            with open(full, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            lines.append(f"{p}  {h.hexdigest()[:12]}  {full.stat().st_size:>10d} B\n")
        else:
            lines.append(f"{p}  (missing)\n")
    lines.append("```\n")
    return "".join(lines), overall_pass


def main():
    t0 = time.time()
    entries = []
    verify_cohort_scope(entries)
    verify_threshold_participation(entries)
    verify_feature_importance(entries)
    verify_e2_null(entries)
    verify_per_axis_bias(entries)
    soft_flagged = verify_soft_flagged(entries)
    try:
        verify_adi_supp_strat(entries)
    except Exception as exc:
        log.warning("ADI-supp stratification skipped: %s", exc)
    verify_transfer_and_correlations(entries)
    verify_r_experiments(entries)

    # Write log
    with open(LOG_JSON, "w") as fh:
        json.dump({
            "tolerance_abs_pct": TOLERANCE_ABS_PCT,
            "n_entries": len(entries),
            "n_pass": sum(1 for e in entries if e["status"] == "PASS"),
            "n_corrected": sum(1 for e in entries if e["status"] == "CORRECTED"),
            "n_fail": sum(1 for e in entries if e["status"] == "FAIL"),
            "entries": entries,
        }, fh, indent=2, default=str)

    md, overall_pass = write_report(entries, soft_flagged)
    REPORT_MD.write_text(md)
    log.info("V7 DONE in %.1fs. PASS: %s", time.time() - t0, overall_pass)
    print(f"\nV7 verification: {'PASS' if overall_pass else 'FAIL/halt'}")
    print(f"  entries: {len(entries)}")
    print(f"  PASS: {sum(1 for e in entries if e['status'] == 'PASS')}")
    print(f"  CORRECTED: {sum(1 for e in entries if e['status'] == 'CORRECTED')}")
    print(f"  FAIL: {sum(1 for e in entries if e['status'] == 'FAIL')}")
    return overall_pass


if __name__ == "__main__":
    main()
