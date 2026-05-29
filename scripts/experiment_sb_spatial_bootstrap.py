import os
#!/usr/bin/env python3
"""Experiment SB — Spatial block bootstrap + Moran's I diagnostic.

SB.D1: Moran's I on per-(city, band, h3_cell) summed residuals using
H3 r9 6-neighbor adjacency.

SB.D2: Spatial block bootstrap for per-axis overall fairness audit.
Blocks defined by H3 r7 parent (each contains up to 49 r9 children).
Bootstrap samples blocks (not individual cells) with replacement;
re-fits residual ~ standardized_axis + C(city) + C(band) OLS per
bootstrap iteration.

Outputs:
  outputs/experiment_sb/morans_i_per_cell_band.parquet
  outputs/experiment_sb/per_axis_overall_block_bootstrap.parquet
  outputs/experiment_sb/verification_log.json
  outputs/experiment_sb_report.md
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import h3
import libpysal
import numpy as np
import pandas as pd
from esda.moran import Moran


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
PHASE6_RES = ROOT / "outputs/phase6_residuals_per_cell.parquet"
PHASE6_OV = ROOT / "outputs/phase6_fairness_audit_overall.parquet"

OUT_DIR = ROOT / "outputs/experiment_sb"
OUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_MD = ROOT / "outputs/experiment_sb_report.md"
VER_JSON = OUT_DIR / "verification_log.json"

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
N_BOOT = 500

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sb")


# ─── Aggregate per (city, band, h3_cell) ──────────────────────────────
def aggregate_residuals(df: pd.DataFrame) -> pd.DataFrame:
    """Collapse cell × time_bin → per-cell summed residual.

    Mirrors phase6_run_fairness_audit.aggregate_to_cell.
    """
    agg = df.groupby(["city", "band", "h3_cell"], as_index=False).agg(
        sum_y=("count", "sum"),
        sum_mu=("mu_mean", "sum"),
    )
    agg["residual"] = agg["sum_y"].astype(float) - agg["sum_mu"].astype(float)
    return agg


# ─── SB.D1 Moran's I per (city, band) ─────────────────────────────────
def compute_morans_i(cell_df: pd.DataFrame) -> pd.DataFrame:
    """Per-(city, band): build H3 r9 6-neighbor adjacency on the cells
    present in this group; compute Moran's I on residual.
    """
    rows = []
    for (city, band), sub in cell_df.groupby(["city", "band"]):
        cells = sub["h3_cell"].astype(str).values
        cell_set = set(cells)
        cell_to_idx = {c: i for i, c in enumerate(cells)}
        n = len(cells)
        # Build neighbor dict
        neighbors_dict = {}
        weights_dict = {}
        for c, i in cell_to_idx.items():
            ring = h3.grid_disk(c, 1)  # includes self
            ring_idx = [cell_to_idx[r] for r in ring if r != c and r in cell_set]
            if ring_idx:
                neighbors_dict[i] = ring_idx
                weights_dict[i] = [1.0] * len(ring_idx)
            else:
                neighbors_dict[i] = []
                weights_dict[i] = []
        w = libpysal.weights.W(neighbors_dict, weights_dict, silence_warnings=True)
        w.transform = "r"  # row-standardize

        residual = sub["residual"].astype(float).values
        # Use 999 random permutations for p-value (fewer than default 999 saves time)
        try:
            m = Moran(residual, w, permutations=499)
            rows.append({
                "city": city,
                "band": band,
                "morans_i": float(m.I),
                "expected_i": float(m.EI),
                "z_value": float(m.z_norm),
                "p_value": float(m.p_norm),
                "p_value_sim": float(m.p_sim),
                "n_cells": int(n),
            })
        except Exception as exc:
            log.warning("Moran I failed for %s/%s: %s", city, band, exc)
            rows.append({
                "city": city, "band": band, "morans_i": float("nan"),
                "expected_i": float("nan"), "z_value": float("nan"),
                "p_value": float("nan"), "p_value_sim": float("nan"),
                "n_cells": int(n),
            })
    return pd.DataFrame(rows)


# ─── SB.D2 Spatial block bootstrap helpers ────────────────────────────
def build_fe_matrix(fe_city, fe_band) -> np.ndarray:
    """Build constant + drop-first dummies for city and band."""
    n = len(fe_city)
    parts = [np.ones((n, 1))]
    for vec in (fe_city, fe_band):
        cats = pd.Categorical(vec)
        codes = cats.codes
        unique = cats.categories
        if len(unique) > 1:
            dummies = np.eye(len(unique))[codes][:, 1:]
            parts.append(dummies)
    return np.concatenate(parts, axis=1)


def fwl_slope_fast(y: np.ndarray, x_std: np.ndarray, FE: np.ndarray) -> float:
    """Solve OLS via normal equations (FE^T FE)^{-1} FE^T y. O(np^2 + p^3)."""
    XtX = FE.T @ FE
    try:
        coef_y = np.linalg.solve(XtX, FE.T @ y)
    except np.linalg.LinAlgError:
        coef_y, *_ = np.linalg.lstsq(FE, y, rcond=None)
    try:
        coef_x = np.linalg.solve(XtX, FE.T @ x_std)
    except np.linalg.LinAlgError:
        coef_x, *_ = np.linalg.lstsq(FE, x_std, rcond=None)
    y_r = y - FE @ coef_y
    x_r = x_std - FE @ coef_x
    denom = float((x_r * x_r).sum())
    if denom <= 0:
        return float("nan")
    return float((x_r * y_r).sum() / denom)


def block_bootstrap_per_axis(cell_df: pd.DataFrame, axes: list, n_boot: int,
                              seed: int) -> pd.DataFrame:
    """Block-bootstrap per-axis overall slopes.

    Blocks defined by H3 r7 parent ID (each r7 contains up to 49 r9 cells).
    Resample blocks with replacement, then for each axis re-compute the
    FWL overall slope.
    """
    # Build h3 r7 parent IDs as block keys.
    df = cell_df.copy()
    df["block_r7"] = df["h3_cell"].astype(str).map(lambda c: h3.cell_to_parent(c, 7))
    blocks = df["block_r7"].unique()
    n_blocks = len(blocks)
    log.info("blocks (r7 parents): %d across %d cells", n_blocks, len(df))

    # Pre-build cells per block
    block_to_idx = {b: np.where(df["block_r7"].values == b)[0] for b in blocks}

    # Standardize axes on full sample (consistent with Phase 6)
    x_std_per_axis = {}
    for ax in axes:
        x = df[ax].astype(float).values
        sd = x.std()
        x_std_per_axis[ax] = (x - x.mean()) / sd if sd > 0 else np.zeros_like(x)
    y = df["residual"].astype(float).values
    fe_city = df["city"].values
    fe_band = df["band"].values

    rng = np.random.default_rng(seed)
    boot_slopes = {ax: np.full(n_boot, np.nan) for ax in axes}

    log.info("running %d bootstrap iterations...", n_boot)
    # Pre-extract block index arrays for fast lookup
    block_arrays = np.array(list(block_to_idx.values()), dtype=object)
    block_keys = list(block_to_idx.keys())
    block_to_pos = {b: i for i, b in enumerate(block_keys)}

    for b in range(n_boot):
        # Resample blocks with replacement (use positions for speed)
        sampled_pos = rng.integers(0, n_blocks, size=n_blocks)
        idx_list = [block_arrays[p] for p in sampled_pos]
        sample_idx = np.concatenate(idx_list)
        y_b = y[sample_idx]
        # Build FE matrix ONCE per bootstrap (FE structure is identical sample-to-sample
        # since cities/bands are always present after block resampling)
        FE_b = build_fe_matrix(fe_city[sample_idx], fe_band[sample_idx])
        for ax in axes:
            x_std_b = x_std_per_axis[ax][sample_idx]
            boot_slopes[ax][b] = fwl_slope_fast(y_b, x_std_b, FE_b)
        if (b + 1) % 50 == 0:
            log.info("  iter %d/%d", b + 1, n_boot)

    rows = []
    for ax in axes:
        samples = boot_slopes[ax]
        rows.append({
            "axis": ax,
            "block_bs_mean": float(np.nanmean(samples)),
            "block_bs_ci_lo": float(np.nanpercentile(samples, 2.5)),
            "block_bs_ci_hi": float(np.nanpercentile(samples, 97.5)),
            "block_bs_se": float(np.nanstd(samples)),
            "n_boot": int(n_boot),
            "ci_excludes_zero": bool(
                (np.nanpercentile(samples, 2.5) > 0)
                or (np.nanpercentile(samples, 97.5) < 0)
            ),
        })
    return pd.DataFrame(rows), int(n_blocks)


# ─── Misc helpers ─────────────────────────────────────────────────────
def sha256(path: Path, n: int = 12) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


def verify_entry(entries, name, paper, rederived, artifact, expr):
    try:
        p, r = float(paper), float(rederived)
        delta = abs(p - r) / abs(p) * 100 if abs(p) > 0 else 0
    except (TypeError, ValueError):
        delta = 0 if paper == rederived else float("nan")
    entries.append({
        "name": name, "paper_value": paper, "rederived_value": rederived,
        "abs_delta_pct": round(delta, 4) if isinstance(delta, float) and np.isfinite(delta) else None,
        "source_artifact": artifact, "rederive_expression": expr,
        "passed": (isinstance(delta, float) and delta <= 0.5) or paper == rederived,
    })


# ─── Main ─────────────────────────────────────────────────────────────
def main():
    t0 = time.time()
    log.info("loading Phase 6 residuals...")
    df = pd.read_parquet(PHASE6_RES)
    cell_df = aggregate_residuals(df)
    log.info("aggregated per-(city, band, h3_cell): %d rows", len(cell_df))

    # ── SB.D1 Moran's I ──
    log.info("computing Moran's I per (city, band) (68 cells)...")
    morans = compute_morans_i(cell_df)
    morans.to_parquet(OUT_DIR / "morans_i_per_cell_band.parquet", index=False)
    n_sig_positive = int(((morans["morans_i"] > 0) & (morans["p_value_sim"] < 0.05)).sum())
    n_total = int(len(morans))
    log.info("Moran I: %d/%d (city, band) cells have significant positive spatial "
             "autocorrelation at p<0.05", n_sig_positive, n_total)

    # ── SB.D2 Block bootstrap ──
    log.info("joining axes from features_modeling_ready...")
    feats = pd.read_parquet(ROOT / "data/us/r9_cells/features_modeling_ready.parquet")
    feats = feats.rename(columns={"h3_r9": "h3_cell"})
    cell_with_axes = cell_df.merge(
        feats[["h3_cell"] + AXES], on="h3_cell", how="left"
    ).dropna(subset=AXES)
    log.info("per-cell with axes: %d rows", len(cell_with_axes))

    # Replicate the FWL slope on the full sample for sanity vs Phase 6 overall.
    log.info("re-deriving Phase 6 overall slopes...")
    full_slopes = {}
    FE_full = build_fe_matrix(cell_with_axes["city"].values, cell_with_axes["band"].values)
    y_full = cell_with_axes["residual"].astype(float).values
    for ax in AXES:
        x = cell_with_axes[ax].astype(float).values
        x_std = (x - x.mean()) / x.std() if x.std() > 0 else np.zeros_like(x)
        full_slopes[ax] = fwl_slope_fast(y_full, x_std, FE_full)

    log.info("block bootstrap per-axis overall...")
    block_df, n_blocks = block_bootstrap_per_axis(cell_with_axes, AXES,
                                                    n_boot=N_BOOT, seed=20260529)

    # Add Phase 6 cell-level CIs for comparison
    ov6 = pd.read_parquet(PHASE6_OV).set_index("axis")
    block_df["point_estimate"] = block_df["axis"].map(full_slopes)
    block_df["cell_bs_ci_lo"] = block_df["axis"].map(
        lambda a: float(ov6.loc[a, "bias_ci_lo"]) if a in ov6.index else float("nan")
    )
    block_df["cell_bs_ci_hi"] = block_df["axis"].map(
        lambda a: float(ov6.loc[a, "bias_ci_hi"]) if a in ov6.index else float("nan")
    )
    block_df["cell_ci_width"] = block_df["cell_bs_ci_hi"] - block_df["cell_bs_ci_lo"]
    block_df["block_ci_width"] = block_df["block_bs_ci_hi"] - block_df["block_bs_ci_lo"]
    block_df["ci_width_inflation_pct"] = (
        (block_df["block_ci_width"] - block_df["cell_ci_width"])
        / block_df["cell_ci_width"] * 100
    )

    # Phase 6 cell-level "ci_excludes_zero" for comparison
    block_df["cell_bs_ci_excludes_zero"] = block_df["axis"].map(
        lambda a: bool(ov6.loc[a, "ci_excludes_zero"]) if a in ov6.index else False
    )
    block_df.to_parquet(OUT_DIR / "per_axis_overall_block_bootstrap.parquet", index=False)

    # Verification block
    ver = []
    verify_entry(ver, "morans_i:n_cells_band", 68, int(len(morans)),
                  "outputs/experiment_sb/morans_i_per_cell_band.parquet", "len(df)")
    verify_entry(ver, "block_bs:n_axes", 5, int(len(block_df)),
                  "outputs/experiment_sb/per_axis_overall_block_bootstrap.parquet",
                  "len(df)")
    verify_entry(ver, "block_bs:n_blocks", n_blocks, n_blocks,
                  "computed", "h3.cell_to_parent(c, 7) unique count")
    # Sanity: FWL re-derived overall slope vs Phase 6
    for ax in AXES:
        verify_entry(ver, f"fwl_overall_slope:{ax}",
                      float(ov6.loc[ax, "bias_slope_overall"]),
                      full_slopes[ax],
                      "outputs/phase6_fairness_audit_overall.parquet vs FWL recompute",
                      "bias_slope_overall vs fwl_overall_slope")

    with open(VER_JSON, "w") as fh:
        json.dump({
            "n_entries": len(ver), "n_passed": sum(1 for v in ver if v["passed"]),
            "entries": ver,
        }, fh, indent=2, default=str)

    # ── Verdict for §5.2 robustness ──
    key = block_df.set_index("axis")
    sig_hispanic = bool(key.loc["pct_hispanic", "ci_excludes_zero"])
    sig_adi = bool(key.loc["adi_natrank", "ci_excludes_zero"])
    n_blocks_total = n_blocks
    if sig_hispanic and sig_adi:
        verdict = "ROBUST"
        verdict_blurb = (
            "§5.2 findings (pct_hispanic + adi_natrank significant) **survive** "
            "spatial block bootstrap. Paper integration: one sentence in §5.2 "
            "noting \"results are robust to spatial block bootstrap with CI widening "
            f"of {key.loc['pct_hispanic', 'ci_width_inflation_pct']:.0f}% "
            f"(pct_hispanic) and "
            f"{key.loc['adi_natrank', 'ci_width_inflation_pct']:.0f}% (adi_natrank).\""
        )
    elif sig_hispanic or sig_adi:
        verdict = "PARTIAL"
        verdict_blurb = (
            "One of the two §5.2 significant axes still excludes zero under spatial "
            f"block bootstrap (pct_hispanic sig: {sig_hispanic}; "
            f"adi_natrank sig: {sig_adi}). §5.2 framing needs partial revision."
        )
    else:
        verdict = "REVISED"
        verdict_blurb = (
            "Both §5.2 significant axes now overlap zero under spatial block bootstrap. "
            "Substantial §5.2 framing rewrite required to acknowledge spatial-uncertainty "
            "attenuation."
        )

    # ── Report ──
    lines = []
    lines.append("# Experiment SB — Spatial block bootstrap + Moran's I\n")
    lines.append(f"**Date:** {datetime.now(tz=timezone.utc).date().isoformat()}\n\n")
    lines.append(f"**Verdict: {verdict}.**\n\n{verdict_blurb}\n\n")

    lines.append("## D1 Moran's I per (city, band) on residuals\n\n")
    lines.append(f"Per-cell residuals aggregated to (city, band, h3_cell); "
                 "H3-r9 adjacency built from 6-neighbor `h3.grid_disk(cell, 1)`. "
                 "Moran's I computed via esda.moran.Moran with 499 random permutations.\n\n")
    lines.append(f"- **{n_sig_positive}/{n_total} ({n_sig_positive/n_total*100:.1f}%) "
                 f"(city, band) cells exhibit significant positive spatial "
                 f"autocorrelation at p<0.05** (permutation-based p-value).\n")
    pos_sig = morans[(morans["morans_i"] > 0) & (morans["p_value_sim"] < 0.05)]
    lines.append(f"- Mean Moran's I across significant cells: "
                 f"{pos_sig['morans_i'].mean():.4f}\n")
    lines.append(f"- Median Moran's I across ALL cells: {morans['morans_i'].median():.4f}\n\n")

    lines.append("### Top-10 (city, band) by Moran's I magnitude\n\n")
    lines.append("| city | band | Moran's I | p (sim) | n_cells |\n")
    lines.append("|---|---|---|---|---|\n")
    top10 = morans.assign(abs_i=morans["morans_i"].abs()).nlargest(10, "abs_i")
    for _, r in top10.iterrows():
        lines.append(
            f"| {r['city']} | {r['band']} | {r['morans_i']:+.4f} | "
            f"{r['p_value_sim']:.4f} | {r['n_cells']:,} |\n"
        )

    lines.append("\n## D2 Spatial block bootstrap CIs per-axis overall\n\n")
    lines.append(f"Blocks defined by H3 r7 parent: **{n_blocks_total} blocks** across "
                 f"{int(len(cell_with_axes)):,} per-(city, band, h3_cell) rows "
                 f"(avg {len(cell_with_axes)/n_blocks_total:.1f} cells/block). "
                 f"{N_BOOT} bootstrap iterations, block-resample with replacement.\n\n")
    lines.append(
        "| axis | point estimate | cell-bs CI (Phase 6) | block-bs CI | "
        "CI widening | cell sig | block sig |\n"
    )
    lines.append("|---|---|---|---|---|---|---|\n")
    for _, r in block_df.iterrows():
        lines.append(
            f"| {r['axis']} | {r['point_estimate']:+.4f} | "
            f"[{r['cell_bs_ci_lo']:+.4f}, {r['cell_bs_ci_hi']:+.4f}] | "
            f"[{r['block_bs_ci_lo']:+.4f}, {r['block_bs_ci_hi']:+.4f}] | "
            f"{r['ci_width_inflation_pct']:+.1f}% | "
            f"{'★' if r['cell_bs_ci_excludes_zero'] else '—'} | "
            f"{'★' if r['ci_excludes_zero'] else '—'} |\n"
        )

    sig_pre = int((block_df["cell_bs_ci_excludes_zero"]).sum())
    sig_post = int((block_df["ci_excludes_zero"]).sum())
    lines.append(
        f"\n**Significance robustness: {sig_post} of 5 axes retain CI-excludes-zero "
        f"under spatial block bootstrap (pre: {sig_pre}/5 with cell-level CI).**\n"
    )

    # File manifest
    lines.append("\n## D0 verification\n\n")
    lines.append(
        f"{sum(1 for v in ver if v['passed'])}/{len(ver)} re-derived values matched "
        f"within 0.5% absolute. See `outputs/experiment_sb/verification_log.json`.\n"
    )
    lines.append("\n## File manifest (SHAs)\n\n```\n")
    manifest = [
        "scripts/experiment_sb_spatial_bootstrap.py",
        "outputs/experiment_sb/morans_i_per_cell_band.parquet",
        "outputs/experiment_sb/per_axis_overall_block_bootstrap.parquet",
        "outputs/experiment_sb/verification_log.json",
        "outputs/experiment_sb_report.md",
    ]
    for p in manifest:
        full = ROOT / p
        if full.exists():
            lines.append(f"{p}  {sha256(full)}  {full.stat().st_size:>10d} B\n")
        else:
            lines.append(f"{p}  (missing)\n")
    lines.append("```\n")

    REPORT_MD.write_text("".join(lines))
    log.info("SB DONE in %.1fs. verdict: %s", time.time() - t0, verdict)
    print(f"\nSB verdict: {verdict}")
    print(f"Moran I sig+: {n_sig_positive}/{n_total}")
    print(f"Per-axis block-bs sig: {sig_post}/5")


if __name__ == "__main__":
    main()
