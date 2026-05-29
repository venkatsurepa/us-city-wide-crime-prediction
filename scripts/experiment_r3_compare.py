import os
#!/usr/bin/env python3
"""Experiment R3 — cross-architecture comparison.

Reads the v15f baseline (Phase 5.2 / Phase 6 / Phase 7), R3.a Poisson
GLM outputs, and R3.b hierarchical Bayesian outputs, and produces:

  D3.1 per-(city, band) calibration ratio comparison table
  D3.2 per-axis overall bias comparison (using Phase 6 methodology
       applied to R3.a + R3.b test residuals so the comparison is
       apples-to-apples)
  D3.3 per-band fairness-bias ranking comparison (mean |slope| across
       axes, computed at the cohort-pooled level)

Outputs:
  outputs/experiment_r3_comparison.md
  outputs/experiment_r3_compare/d3_1_calibration_three_way.parquet
  outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet
  outputs/experiment_r3_compare/d3_3_band_ranking.parquet
  outputs/experiment_r3_compare/residual_bias_slopes_r3a.parquet
  outputs/experiment_r3_compare/residual_bias_slopes_r3b.parquet
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
P52 = ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet"
P6_OVERALL = ROOT / "outputs/phase6_fairness_audit_overall.parquet"
P6_BAND = ROOT / "outputs/phase6_fairness_audit_cohort_band.parquet"
R3A_DIR = ROOT / "outputs/experiment_r3a_glm"
R3B_DIR = ROOT / "outputs/experiment_r3b_bayesian"
OUT_DIR = ROOT / "outputs/experiment_r3_compare"
OUT_DIR.mkdir(parents=True, exist_ok=True)

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]

N_BOOT = 1000

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r3cmp")


def standardize(x: np.ndarray) -> np.ndarray:
    sd = x.std()
    if sd == 0:
        return np.zeros_like(x)
    return (x - x.mean()) / sd


def _build_fe_matrix(fe: pd.DataFrame | None, n: int) -> np.ndarray:
    """Build [constant | one-hot FE] design matrix (drop first dummy per col)."""
    parts = [np.ones((n, 1))]
    if fe is not None:
        for col in fe.columns:
            dummies = pd.get_dummies(fe[col], drop_first=True, prefix=col).astype(float).values
            if dummies.shape[1] > 0:
                parts.append(dummies)
    return np.concatenate(parts, axis=1)


def _residualize(arr: np.ndarray, FE: np.ndarray) -> np.ndarray:
    """Frisch-Waugh-Lovell residualization: arr - FE @ (FE^+ arr)."""
    coef, *_ = np.linalg.lstsq(FE, arr, rcond=None)
    return arr - FE @ coef


def ols_with_fe(y: np.ndarray, x: np.ndarray, fe: pd.DataFrame | None = None) -> tuple[float, float]:
    """OLS y ~ x + FE via FWL. Returns (slope_on_x, se_on_x)."""
    n = len(y)
    FE = _build_fe_matrix(fe, n)
    y_r = _residualize(y, FE)
    x_r = _residualize(x.astype(float), FE)
    denom = float((x_r * x_r).sum())
    if denom <= 0:
        return float("nan"), float("nan")
    slope = float((x_r * y_r).sum() / denom)
    # SE via residuals
    resid = y_r - slope * x_r
    sigma2 = float((resid * resid).sum() / max(n - FE.shape[1] - 1, 1))
    se = float(np.sqrt(sigma2 / denom))
    return slope, se


def bootstrap_slope(y: np.ndarray, x: np.ndarray, n_boot: int, seed: int,
                    fe: pd.DataFrame | None = None) -> np.ndarray:
    """Bootstrap the FWL slope. Pre-residualize once on the full sample so each
    bootstrap iteration is a 2-variable OLS on cached residualized vectors.
    """
    n = len(y)
    FE = _build_fe_matrix(fe, n)
    y_r = _residualize(y.astype(float), FE)
    x_r = _residualize(x.astype(float), FE)
    rng = np.random.default_rng(seed)
    slopes = np.full(n_boot, np.nan)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb = y_r[idx]
        xb = x_r[idx]
        denom = float((xb * xb).sum())
        if denom <= 0:
            continue
        slopes[b] = float((xb * yb).sum() / denom)
    return slopes


def compute_residual_bias_slopes(preds: pd.DataFrame, arch: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-band cohort + overall residual bias slopes, Phase 6 style.

    preds columns: h3_r9, city, band, population, test_observed,
                   test_predicted, pct_*, adi_natrank, median_hh_income,
                   adi_suppressed_int.
    Residual = test_observed - test_predicted (per cell).
    """
    df = preds.copy()
    df["residual"] = df["test_observed"].astype(float) - df["test_predicted"].astype(float)

    # ── per-band cohort: residual ~ axis_std + C(city) ──
    cohort_rows = []
    overall_rows = []
    seed = 20260529
    for band, sub_band in df.groupby("band", observed=True):
        for axis in AXES:
            x = sub_band[axis].astype(float).values
            x_std = standardize(x)
            y = sub_band["residual"].astype(float).values
            fe = sub_band[["city"]].copy() if sub_band["city"].nunique() > 1 else None
            if np.std(x_std) == 0:
                cohort_rows.append(
                    dict(band=band, axis=axis, arch=arch,
                         bias_slope=np.nan, bias_se=np.nan, ci_lo=np.nan, ci_hi=np.nan,
                         n_cells=int(len(sub_band)), n_cities=int(sub_band["city"].nunique()),
                         ci_excludes_zero=False)
                )
                continue
            slope, se = ols_with_fe(y, x_std, fe)
            boot = bootstrap_slope(y, x_std, n_boot=N_BOOT,
                                   seed=seed + abs(hash((arch, band, axis))) % (2**31),
                                   fe=fe)
            lo, hi = np.nanpercentile(boot, [2.5, 97.5])
            cohort_rows.append(
                dict(band=band, axis=axis, arch=arch,
                     bias_slope=slope, bias_se=se, ci_lo=float(lo), ci_hi=float(hi),
                     n_cells=int(len(sub_band)),
                     n_cities=int(sub_band["city"].nunique()),
                     ci_excludes_zero=bool((lo > 0) or (hi < 0)))
            )

    # ── overall: residual ~ axis_std + C(city) + C(band) ──
    for axis in AXES:
        x = df[axis].astype(float).values
        x_std = standardize(x)
        y = df["residual"].astype(float).values
        fe = df[["city", "band"]].copy()
        slope, se = ols_with_fe(y, x_std, fe)
        boot = bootstrap_slope(y, x_std, n_boot=N_BOOT,
                               seed=seed + abs(hash((arch, "overall", axis))) % (2**31),
                               fe=fe)
        lo, hi = np.nanpercentile(boot, [2.5, 97.5])
        overall_rows.append(
            dict(axis=axis, arch=arch,
                 bias_slope_overall=slope, bias_se_overall=se,
                 ci_lo=float(lo), ci_hi=float(hi),
                 n_cells=int(len(df)),
                 n_cities=int(df["city"].nunique()),
                 ci_excludes_zero=bool((lo > 0) or (hi < 0)))
        )
    return pd.DataFrame(cohort_rows), pd.DataFrame(overall_rows)


def calibration_status(c: float) -> str:
    if pd.isna(c):
        return "n/a"
    if 0.85 <= c <= 1.15:
        return "calibrated"
    if 0.80 <= c <= 1.25:
        return "soft_flag"
    return "off"


def d3_1_calibration(p52: pd.DataFrame, r3a: pd.DataFrame, r3b: pd.DataFrame) -> pd.DataFrame:
    """Three-way calibration ratio table per (city, band)."""
    base = p52[["city", "band", "calibration_ratio_mean", "calibration_ratio_ci_lo", "calibration_ratio_ci_hi"]].copy()
    base = base.rename(columns={
        "calibration_ratio_mean": "v15f_cal",
        "calibration_ratio_ci_lo": "v15f_lo",
        "calibration_ratio_ci_hi": "v15f_hi",
    })
    a = r3a[["city", "band", "calibration_ratio_point", "calibration_ratio_ci_lo", "calibration_ratio_ci_hi"]].copy()
    a = a.rename(columns={
        "calibration_ratio_point": "r3a_cal",
        "calibration_ratio_ci_lo": "r3a_lo",
        "calibration_ratio_ci_hi": "r3a_hi",
    })
    b = r3b[["city", "band", "calibration_ratio_point", "calibration_ratio_ci_lo", "calibration_ratio_ci_hi"]].copy()
    b = b.rename(columns={
        "calibration_ratio_point": "r3b_cal",
        "calibration_ratio_ci_lo": "r3b_lo",
        "calibration_ratio_ci_hi": "r3b_hi",
    })
    merged = base.merge(a, on=["city", "band"], how="left").merge(b, on=["city", "band"], how="left")
    merged["v15f_status"] = merged["v15f_cal"].apply(calibration_status)
    merged["r3a_status"] = merged["r3a_cal"].apply(calibration_status)
    merged["r3b_status"] = merged["r3b_cal"].apply(calibration_status)
    merged["all_three_calibrated"] = (
        (merged["v15f_status"] == "calibrated")
        & (merged["r3a_status"] == "calibrated")
        & (merged["r3b_status"] == "calibrated")
    )
    merged["all_three_off"] = (
        (merged["v15f_status"] == "off")
        & (merged["r3a_status"] == "off")
        & (merged["r3b_status"] == "off")
    )
    return merged.sort_values(["city", "band"]).reset_index(drop=True)


def d3_2_per_axis_overall(v15f_overall: pd.DataFrame,
                          r3a_overall: pd.DataFrame,
                          r3b_overall: pd.DataFrame) -> pd.DataFrame:
    v = v15f_overall[["axis", "bias_slope_overall", "bias_ci_lo", "bias_ci_hi", "ci_excludes_zero"]].copy()
    v.columns = ["axis", "v15f_slope", "v15f_lo", "v15f_hi", "v15f_sig"]
    a = r3a_overall[["axis", "bias_slope_overall", "ci_lo", "ci_hi", "ci_excludes_zero"]].copy()
    a.columns = ["axis", "r3a_slope", "r3a_lo", "r3a_hi", "r3a_sig"]
    b = r3b_overall[["axis", "bias_slope_overall", "ci_lo", "ci_hi", "ci_excludes_zero"]].copy()
    b.columns = ["axis", "r3b_slope", "r3b_lo", "r3b_hi", "r3b_sig"]
    out = v.merge(a, on="axis", how="left").merge(b, on="axis", how="left")
    # Direction agreement: do all 3 share the same sign?
    out["all_three_same_sign"] = (
        (np.sign(out["v15f_slope"]) == np.sign(out["r3a_slope"]))
        & (np.sign(out["v15f_slope"]) == np.sign(out["r3b_slope"]))
    )
    # All three significant in same direction?
    out["all_three_sig_same_sign"] = (
        out["all_three_same_sign"] & out["v15f_sig"] & out["r3a_sig"] & out["r3b_sig"]
    )
    return out


def d3_3_band_ranking(v15f_band: pd.DataFrame,
                      r3a_band: pd.DataFrame,
                      r3b_band: pd.DataFrame) -> pd.DataFrame:
    """Per-band mean |bias_slope| across the 5 axes, ranked descending."""
    def rank(df, slope_col, name):
        d = df[df["axis"].isin(AXES)].copy()
        d["abs"] = d[slope_col].abs()
        r = d.groupby("band")["abs"].mean().reset_index(name=f"{name}_mean_abs_slope")
        r[f"{name}_rank"] = r[f"{name}_mean_abs_slope"].rank(ascending=False, method="min").astype(int)
        return r

    v = rank(v15f_band, "bias_slope_cohort", "v15f")
    a = rank(r3a_band, "bias_slope", "r3a")
    b = rank(r3b_band, "bias_slope", "r3b")

    out = v.merge(a, on="band", how="outer").merge(b, on="band", how="outer")
    out = out.sort_values("v15f_rank").reset_index(drop=True)
    out["mean_rank_change_vs_v15f"] = (
        ((out["r3a_rank"] - out["v15f_rank"]).abs() + (out["r3b_rank"] - out["v15f_rank"]).abs()) / 2.0
    )
    return out


def write_report(d31: pd.DataFrame, d32: pd.DataFrame, d33: pd.DataFrame,
                 r3a_sum: dict, r3b_sum: dict) -> str:
    lines = []
    lines.append("# Experiment R3 — Cross-architecture comparison\n")
    lines.append("**Status:** R3.a Poisson GLM + R3.b hierarchical Bayesian "
                 "Poisson trained on the same per-(city, band) frame as v15f. "
                 "All comparisons hold the data, split (E3.b interleaved year-3, "
                 "train=18 mo / test=12 mo), and feature set (5 fairness axes + "
                 "adi_suppressed) constant.\n")

    # ── Convergence summary ──
    lines.append("## Convergence + runtime\n")
    lines.append(f"- **R3.a (Poisson GLM, statsmodels):** "
                 f"{r3a_sum['n_cells_converged']}/{r3a_sum['n_cells_attempted']} cells converged "
                 f"in {r3a_sum['wall_clock_seconds']:.1f}s.\n")
    lines.append(f"- **R3.b (hierarchical Bayesian, numpyro SVI):** "
                 f"{r3b_sum.get('all_converged', False)} all bands converged "
                 f"in {r3b_sum['wall_clock_seconds']:.1f}s "
                 f"({r3b_sum['svi_steps']} steps × {len(r3b_sum.get('bands', []))} bands; "
                 f"max tail ELBO rel-std "
                 f"{max(d['elbo_tail_relstd'] for d in r3b_sum.get('diagnostics', [])):.4f}).\n")

    # ── D3.1 calibration ──
    lines.append("\n## D3.1 Per-(city, band) calibration ratio agreement\n")
    n_all = len(d31)
    n_all_cal = int(d31["all_three_calibrated"].sum())
    n_all_off = int(d31["all_three_off"].sum())
    lines.append(f"Across {n_all} trained (city, band) cells:\n")
    lines.append(f"- All three architectures calibrated (∈ [0.85, 1.15]): **{n_all_cal}** "
                 f"({n_all_cal/n_all*100:.1f}%).\n")
    lines.append(f"- All three off (< 0.80 or > 1.25): **{n_all_off}** "
                 f"({n_all_off/n_all*100:.1f}%).\n")
    # Soft-flag overlap
    soft_v = (d31["v15f_status"] == "soft_flag") | (d31["v15f_status"] == "off")
    soft_a = (d31["r3a_status"] == "soft_flag") | (d31["r3a_status"] == "off")
    soft_b = (d31["r3b_status"] == "soft_flag") | (d31["r3b_status"] == "off")
    n_soft_all_three = int((soft_v & soft_a & soft_b).sum())
    n_soft_v15f_only = int((soft_v & ~soft_a & ~soft_b).sum())
    lines.append(f"- Soft-flagged ∪ off across all three: **{n_soft_all_three}** "
                 f"(v15f-only soft/off: {n_soft_v15f_only}).\n")

    # Property-crime cluster cells — count how many soft/off
    pc_bands = {"motor_vehicle_theft", "burglary", "property_destruction_vandalism"}
    pc = d31[d31["band"].isin(pc_bands)]
    pc_all_soft = int(((pc["v15f_status"] != "calibrated") & (pc["r3a_status"] != "calibrated")
                       & (pc["r3b_status"] != "calibrated")).sum())
    lines.append(f"- **Property-crime cluster (MV-theft + burglary + property-destruction): "
                 f"{pc_all_soft} of {len(pc)} cells are non-calibrated under all three architectures.**\n")

    lines.append("\nFull per-cell table (excerpt; full parquet at "
                 "`outputs/experiment_r3_compare/d3_1_calibration_three_way.parquet`):\n")
    lines.append("\n| city | band | v15f | r3a (GLM) | r3b (Bayes) | agree calibrated? |\n")
    lines.append("|---|---|---|---|---|---|\n")
    for _, r in d31.iterrows():
        agree = "yes" if r["all_three_calibrated"] else ("no — all off" if r["all_three_off"] else "mixed")
        lines.append(
            f"| {r['city']} | {r['band']} | "
            f"{r['v15f_cal']:.3f} | {r['r3a_cal']:.3f} | "
            f"{r['r3b_cal'] if pd.notna(r['r3b_cal']) else float('nan'):.3f} | {agree} |\n"
        )

    # ── D3.2 per-axis overall ──
    lines.append("\n## D3.2 Per-axis overall bias agreement\n")
    lines.append("Overall residual-on-axis bias slope (residual = observed − predicted), with "
                 "city + band fixed effects. v15f from `outputs/phase6_fairness_audit_overall.parquet`; "
                 "R3.a + R3.b computed on the same Phase-6 OLS methodology applied to the new "
                 "architectures' test residuals. **Axis is z-scored within sample**, so the slope "
                 "is the change in residual (in raw event-count units) per 1 SD increase in axis.\n")
    lines.append("\n| axis | v15f slope | R3.a slope | R3.b slope | all same sign? | all sig? |\n")
    lines.append("|---|---|---|---|---|---|\n")
    for _, r in d32.iterrows():
        lines.append(
            f"| {r['axis']} | {r['v15f_slope']:+.4f}{' *' if r['v15f_sig'] else ''} | "
            f"{r['r3a_slope']:+.4f}{' *' if r['r3a_sig'] else ''} | "
            f"{r['r3b_slope']:+.4f}{' *' if r['r3b_sig'] else ''} | "
            f"{'yes' if r['all_three_same_sign'] else 'no'} | "
            f"{'yes' if r['all_three_sig_same_sign'] else 'no'} |\n"
        )
    n_sig_same = int(d32["all_three_sig_same_sign"].sum())
    n_same_sign = int(d32["all_three_same_sign"].sum())
    lines.append(
        f"\n**{n_sig_same} of 5 axes significant in the same direction across all three architectures. "
        f"{n_same_sign} of 5 share direction (sign) across all three.**\n"
    )

    # ── D3.3 band ranking ──
    lines.append("\n## D3.3 Per-band mean |bias slope| ranking\n")
    lines.append("Per-band cohort residual bias slope magnitude, averaged across the 5 fairness axes, "
                 "then ranked descending. Rank 1 = most-biased band under the architecture. v15f from "
                 "`outputs/phase6_fairness_audit_cohort_band.parquet`; R3.a + R3.b computed identically "
                 "on the new architectures' test residuals.\n")
    lines.append("\n| band | v15f mean\\|slope\\| (rank) | R3.a mean\\|slope\\| (rank) | "
                 "R3.b mean\\|slope\\| (rank) |\n")
    lines.append("|---|---|---|---|\n")
    for _, r in d33.iterrows():
        def fmt(val, rank): return f"{val:.4f} (#{rank})" if pd.notna(val) else "—"
        lines.append(
            f"| {r['band']} | {fmt(r['v15f_mean_abs_slope'], int(r['v15f_rank']) if pd.notna(r['v15f_rank']) else '-')} | "
            f"{fmt(r['r3a_mean_abs_slope'], int(r['r3a_rank']) if pd.notna(r['r3a_rank']) else '-')} | "
            f"{fmt(r['r3b_mean_abs_slope'], int(r['r3b_rank']) if pd.notna(r['r3b_rank']) else '-')} |\n"
        )
    # Property-crime cluster ranking position
    pc_v = d33[d33["band"].isin(pc_bands)]
    v_ranks = sorted(pc_v["v15f_rank"].dropna().astype(int).tolist())
    a_ranks = sorted(pc_v["r3a_rank"].dropna().astype(int).tolist())
    b_ranks = sorted(pc_v["r3b_rank"].dropna().astype(int).tolist())
    lines.append(
        f"\n**Property-crime cluster (MV theft, burglary, property destruction) v15f ranks: "
        f"{v_ranks}; R3.a ranks: {a_ranks}; R3.b ranks: {b_ranks}.**\n"
    )
    mv_v = d33[d33["band"] == "motor_vehicle_theft"]["v15f_rank"].iloc[0]
    mv_a = d33[d33["band"] == "motor_vehicle_theft"]["r3a_rank"].iloc[0]
    mv_b = d33[d33["band"] == "motor_vehicle_theft"]["r3b_rank"].iloc[0]
    lines.append(
        f"\n**Motor-vehicle theft ranks: v15f #{int(mv_v)}, R3.a #{int(mv_a)}, R3.b #{int(mv_b)}.**\n"
    )

    return "".join(lines)


def main():
    log.info("loading baseline tables...")
    p52 = pd.read_parquet(P52)
    p6_overall = pd.read_parquet(P6_OVERALL)
    p6_band = pd.read_parquet(P6_BAND)

    log.info("loading R3.a + R3.b outputs...")
    r3a_metrics = pd.read_parquet(R3A_DIR / "per_city_band_metrics.parquet")
    r3a_preds = pd.read_parquet(R3A_DIR / "per_cell_predictions.parquet")
    r3a_sum = json.load(open(R3A_DIR / "run_summary.json"))

    r3b_metrics = pd.read_parquet(R3B_DIR / "per_city_band_metrics.parquet")
    r3b_preds = pd.read_parquet(R3B_DIR / "per_cell_predictions.parquet")
    r3b_sum = json.load(open(R3B_DIR / "run_summary.json"))

    log.info("computing residual bias slopes for R3.a...")
    r3a_cohort, r3a_overall = compute_residual_bias_slopes(r3a_preds, "r3a")
    log.info("computing residual bias slopes for R3.b...")
    r3b_cohort, r3b_overall = compute_residual_bias_slopes(r3b_preds, "r3b")

    r3a_cohort.to_parquet(OUT_DIR / "residual_bias_slopes_r3a.parquet", index=False)
    r3b_cohort.to_parquet(OUT_DIR / "residual_bias_slopes_r3b.parquet", index=False)

    # ── D3.1, D3.2, D3.3 ──
    log.info("building D3.1 calibration comparison...")
    d31 = d3_1_calibration(p52, r3a_metrics, r3b_metrics)
    log.info("building D3.2 per-axis overall comparison...")
    d32 = d3_2_per_axis_overall(p6_overall, r3a_overall, r3b_overall)
    log.info("building D3.3 per-band ranking comparison...")
    d33 = d3_3_band_ranking(p6_band, r3a_cohort, r3b_cohort)

    d31.to_parquet(OUT_DIR / "d3_1_calibration_three_way.parquet", index=False)
    d32.to_parquet(OUT_DIR / "d3_2_per_axis_overall.parquet", index=False)
    d33.to_parquet(OUT_DIR / "d3_3_band_ranking.parquet", index=False)

    log.info("writing markdown report...")
    md = write_report(d31, d32, d33, r3a_sum, r3b_sum)
    (ROOT / "outputs/experiment_r3_comparison.md").write_text(md)
    log.info("done.")


if __name__ == "__main__":
    main()
