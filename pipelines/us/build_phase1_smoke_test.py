"""Phase 1 smoke-test — derive a four-city-schema view from the unified
Boston parquet for v15f training, then orchestrate the bootstrap-CI
post-processor and the CI-overlap test against the D4 reference.

This script is structured as three callable entry points:

  derive   -> read data/us/bos/events.parquet (unified schema), apply
              mappings/unified_to_boston_k5.csv to produce a "band_K5"
              category, and emit a four-city-schema view at
              data/us/bos/events_fourcity_schema.parquet. Also creates
              outputs/phase1_smoke_test_run/data/boston/events.parquet
              as a hardlink so the v15f script's `--data-dir` layout
              resolves.

  postprocess -> mirror build_phase1_boston_reference.py against the
              smoke v15f_runs directory; emit
              outputs/phase1_smoke_test_run/smoke_metrics.parquet.

  compare  -> CI-overlap test against
              outputs/phase1_boston_reference/reference_metrics.parquet;
              emit outputs/phase1_smoke_test_report.md.

Run order: derive -> (operator-side v15f 5 seeds) -> postprocess -> compare.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln

US_PAPER = Path(__file__).resolve().parents[2]
REPO = US_PAPER.parent
UNIFIED_BOS = US_PAPER / "data" / "us" / "bos" / "events.parquet"
DERIVED_BOS = US_PAPER / "data" / "us" / "bos" / "events_fourcity_schema.parquet"
SMOKE_OUT = US_PAPER / "outputs" / "phase1_smoke_test_run"
SMOKE_DATA = SMOKE_OUT / "data"
SMOKE_RUNS = SMOKE_OUT / "v15f_runs"
SMOKE_METRICS = SMOKE_OUT / "smoke_metrics.parquet"
SMOKE_POINT = SMOKE_OUT / "per_seed_point_estimates.parquet"
REFERENCE_METRICS = US_PAPER / "outputs" / "phase1_boston_reference" / "reference_metrics.parquet"
K5_MAPPING_CSV = US_PAPER / "mappings" / "unified_to_boston_k5.csv"
SMOKE_REPORT = US_PAPER / "outputs" / "phase1_smoke_test_report.md"
PARTIAL_STATUS = US_PAPER / "outputs" / "phase1_partial_status.md"
CLOSURE_REPORT = US_PAPER / "outputs" / "phase1_closure_report.md"

BASELINE_FEATURE_COLS = [
    "log_pop_kontur",
    "lag_1", "lag_3", "lag_6",
    "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6",
    "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
]
MIN_MU = 1e-9
SEEDS = [1, 2, 3, 4, 5]
N_BOOTSTRAP_PER_SEED = 1000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
)
LOG = logging.getLogger("phase1_smoke")


def derive() -> int:
    LOG.info("loading unified parquet: %s", UNIFIED_BOS)
    df = pd.read_parquet(UNIFIED_BOS)
    LOG.info("  rows: %d, cols: %s", len(df), df.columns.tolist())

    k5 = pd.read_csv(K5_MAPPING_CSV, comment="#")
    k5map = dict(zip(k5["type_unified"], k5["band_K5"]))
    LOG.info("  k5 mapping: %s", k5map)

    band_int = df["type_unified"].astype("string").map(k5map)
    n_unmapped = band_int.isna().sum()
    if n_unmapped:
        LOG.error("  %d unmapped type_unified values; cannot proceed", n_unmapped)
        LOG.error("    distinct unmapped: %s",
                  df.loc[band_int.isna(), "type_unified"].value_counts().to_dict())
        return 2
    band_str = "band_" + band_int.astype(int).astype(str)

    ts = pd.to_datetime(df["occurred_at"], utc=True).dt.tz_convert(None)
    view = pd.DataFrame({
        "event_id": df["incident_id"].astype(str),
        "timestamp": ts,
        "lat": df["lat"].astype(float),
        "lon": df["lng"].astype(float),
        "original_category": band_str.astype(str),
        "h3_cell": df["h3_r9"].astype(str),
    })

    LOG.info("  band counts:\n%s",
             view["original_category"].value_counts().sort_index().to_string())
    LOG.info("  time range: %s -> %s", view["timestamp"].min(), view["timestamp"].max())
    n_months = (
        view["timestamp"].dt.year * 12 + view["timestamp"].dt.month
    ).nunique()
    LOG.info("  unique months: %d", n_months)

    DERIVED_BOS.parent.mkdir(parents=True, exist_ok=True)
    view.to_parquet(DERIVED_BOS, index=False)
    LOG.info("wrote %s (%d rows, %d MB)",
             DERIVED_BOS, len(view), DERIVED_BOS.stat().st_size // (1024 * 1024))

    boston_link_dir = SMOKE_DATA / "boston"
    boston_link_dir.mkdir(parents=True, exist_ok=True)
    link_target = boston_link_dir / "events.parquet"
    if link_target.exists() or link_target.is_symlink():
        link_target.unlink()
    link_target.symlink_to(DERIVED_BOS.resolve())
    LOG.info("symlinked %s -> %s", link_target, DERIVED_BOS)

    return 0


def paired_season_test_bins(max_bin: int) -> list[int]:
    year3_bins = list(range(24, max_bin + 1))
    return [b for b in year3_bins if (b - 24) % 2 == 1]


def reconstruct_predictions(seed_dir: Path, band: str) -> pd.DataFrame:
    features = pd.read_parquet(seed_dir / "features_long.parquet")
    sub = features[features["type"] == band].copy()
    max_bin = int(sub["time_bin"].max())
    test_bins = paired_season_test_bins(max_bin)
    test = sub[sub["time_bin"].isin(test_bins)].copy()
    if test.empty:
        raise RuntimeError(f"empty test for seed_dir={seed_dir} band={band}")

    X_test = test[BASELINE_FEATURE_COLS].values
    init_test = test["log_pop_kontur"].values
    y_test = test["count"].values.astype(float)

    model = lgb.Booster(model_file=str(seed_dir / "lgb_models" / f"{band}.txt"))
    raw_pred = model.predict(X_test, raw_score=True)
    log_mu = raw_pred + init_test
    mu = np.maximum(np.exp(log_mu), MIN_MU)

    return pd.DataFrame({
        "h3_cell": test["h3_cell"].values,
        "time_bin": test["time_bin"].values,
        "y_true": y_test,
        "mu_pred": mu,
    })


def cross_check_pll(preds: pd.DataFrame, expected_pll: float) -> float:
    y = preds["y_true"].values
    mu = preds["mu_pred"].values
    per_row = y * np.log(mu) - mu - gammaln(y + 1)
    pll = float(np.mean(per_row))
    if abs(pll - expected_pll) > 1e-6:
        LOG.warning("PLL drift: recomputed=%.6f expected=%.6f diff=%.2e",
                    pll, expected_pll, pll - expected_pll)
    return pll


def bootstrap_metrics(preds: pd.DataFrame, n_iter: int, seed: int) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    by_cell = {
        cell: g[["y_true", "mu_pred"]].values
        for cell, g in preds.groupby("h3_cell", sort=False)
    }
    cells = np.array(list(by_cell.keys()))
    n_cells = len(cells)

    cal_ratio = np.empty(n_iter, dtype=np.float64)
    nz_pll = np.empty(n_iter, dtype=np.float64)
    for i in range(n_iter):
        idx = rng.integers(0, n_cells, size=n_cells)
        rows = np.vstack([by_cell[c] for c in cells[idx]])
        y, mu = rows[:, 0], rows[:, 1]
        sum_y = y.sum()
        cal_ratio[i] = mu.sum() / sum_y if sum_y > 0 else np.nan
        nz = y > 0
        if nz.any():
            per_row = y[nz] * np.log(mu[nz]) - mu[nz] - gammaln(y[nz] + 1)
            nz_pll[i] = float(per_row.mean())
        else:
            nz_pll[i] = np.nan
    return {"calibration_ratio": cal_ratio, "nonzero_pll_mean": nz_pll}


def postprocess() -> int:
    bands_present: set[str] = set()
    for seed in SEEDS:
        seed_dir = SMOKE_RUNS / f"seed_{seed}" / "boston"
        if not seed_dir.exists():
            LOG.error("missing seed dir: %s", seed_dir)
            return 2
        pll = json.loads((seed_dir / "test_pll_per_type.json").read_text())
        bands_present.update(pll.keys())
    bands = sorted(bands_present)
    LOG.info("bands trained in smoke run: %s", bands)

    boot_by_band: dict[str, dict[str, list[np.ndarray]]] = {
        b: {"calibration_ratio": [], "nonzero_pll_mean": []} for b in bands
    }
    point_rows = []

    for seed in SEEDS:
        seed_dir = SMOKE_RUNS / f"seed_{seed}" / "boston"
        pll_table = json.loads((seed_dir / "test_pll_per_type.json").read_text())
        for band in bands:
            if band not in pll_table:
                LOG.warning("seed=%d band=%s not in pll_table; skipping", seed, band)
                continue
            preds = reconstruct_predictions(seed_dir, band)
            expected_pll = pll_table[band]["test_pll"]
            recomputed_pll = cross_check_pll(preds, expected_pll)

            y, mu = preds["y_true"].values, preds["mu_pred"].values
            cal_point = float(mu.sum() / y.sum()) if y.sum() > 0 else float("nan")
            nz_mask = y > 0
            nz_point = float(
                np.mean(y[nz_mask] * np.log(mu[nz_mask])
                        - mu[nz_mask] - gammaln(y[nz_mask] + 1))
            ) if nz_mask.any() else float("nan")

            boots = bootstrap_metrics(
                preds, N_BOOTSTRAP_PER_SEED,
                seed=10_000 + seed * 100 + ord(band[-1]),
            )
            boot_by_band[band]["calibration_ratio"].append(boots["calibration_ratio"])
            boot_by_band[band]["nonzero_pll_mean"].append(boots["nonzero_pll_mean"])

            point_rows.append({
                "seed": seed,
                "band": band,
                "n_test_rows": int(len(preds)),
                "n_test_cells": int(preds["h3_cell"].nunique()),
                "n_test_nonzero_rows": int(nz_mask.sum()),
                "test_pll_script": expected_pll,
                "test_pll_recomputed": recomputed_pll,
                "test_pll_drift": abs(expected_pll - recomputed_pll),
                "calibration_ratio_point": cal_point,
                "nonzero_pll_mean_point": nz_point,
            })

    summary = []
    for band in bands:
        cal_all = np.concatenate(boot_by_band[band]["calibration_ratio"])
        nzp_all = np.concatenate(boot_by_band[band]["nonzero_pll_mean"])
        cal_all = cal_all[~np.isnan(cal_all)]
        nzp_all = nzp_all[~np.isnan(nzp_all)]
        cal_seed_means = np.array([
            arr[~np.isnan(arr)].mean()
            for arr in boot_by_band[band]["calibration_ratio"]
        ])
        nzp_seed_means = np.array([
            arr[~np.isnan(arr)].mean()
            for arr in boot_by_band[band]["nonzero_pll_mean"]
        ])
        seed_points = [r for r in point_rows if r["band"] == band]
        cal_point_across = float(np.mean([r["calibration_ratio_point"] for r in seed_points]))
        nzp_point_across = float(np.mean([r["nonzero_pll_mean_point"] for r in seed_points]))
        summary.append({
            "city_id": "BOS",
            "band": band,
            "n_bootstrap_total": int(len(cal_all)),
            "calibration_ratio_point": cal_point_across,
            "calibration_ratio_ci_lo": float(np.percentile(cal_all, 2.5)),
            "calibration_ratio_ci_hi": float(np.percentile(cal_all, 97.5)),
            "calibration_ratio_seed_mean_min": float(cal_seed_means.min()),
            "calibration_ratio_seed_mean_max": float(cal_seed_means.max()),
            "nonzero_pll_mean_point": nzp_point_across,
            "nonzero_pll_mean_ci_lo": float(np.percentile(nzp_all, 2.5)),
            "nonzero_pll_mean_ci_hi": float(np.percentile(nzp_all, 97.5)),
            "nonzero_pll_mean_seed_mean_min": float(nzp_seed_means.min()),
            "nonzero_pll_mean_seed_mean_max": float(nzp_seed_means.max()),
        })

    SMOKE_OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary).to_parquet(SMOKE_METRICS, index=False)
    pd.DataFrame(point_rows).to_parquet(SMOKE_POINT, index=False)
    LOG.info("wrote %s (%d rows) and %s (%d rows)",
             SMOKE_METRICS, len(summary), SMOKE_POINT, len(point_rows))
    return 0


def _interval_overlap(a_lo: float, a_hi: float, b_lo: float, b_hi: float) -> bool:
    return not (a_hi < b_lo or b_hi < a_lo)


def compare() -> int:
    ref = pd.read_parquet(REFERENCE_METRICS).set_index("band")
    smoke = pd.read_parquet(SMOKE_METRICS).set_index("band")
    ref_bands = set(ref.index)
    smoke_bands = set(smoke.index)
    common = sorted(ref_bands & smoke_bands)
    ref_only = sorted(ref_bands - smoke_bands)
    smoke_only = sorted(smoke_bands - ref_bands)

    rows = []
    all_overlap = True
    for band in common:
        for metric in ("calibration_ratio", "nonzero_pll_mean"):
            r_lo = ref.loc[band, f"{metric}_ci_lo"]
            r_hi = ref.loc[band, f"{metric}_ci_hi"]
            s_lo = smoke.loc[band, f"{metric}_ci_lo"]
            s_hi = smoke.loc[band, f"{metric}_ci_hi"]
            r_pt = ref.loc[band, f"{metric}_point"]
            s_pt = smoke.loc[band, f"{metric}_point"]
            ov = _interval_overlap(r_lo, r_hi, s_lo, s_hi)
            if not ov:
                all_overlap = False
            rows.append({
                "band": band,
                "metric": metric,
                "ref_point": r_pt,
                "ref_ci": f"[{r_lo:.4f}, {r_hi:.4f}]",
                "smoke_point": s_pt,
                "smoke_ci": f"[{s_lo:.4f}, {s_hi:.4f}]",
                "overlap": "YES" if ov else "NO",
            })

    if ref_only or smoke_only:
        all_overlap = False

    runtime_t0 = datetime.now(timezone.utc)
    md = []
    md.append("# Phase 1 — smoke-test gate report")
    md.append("")
    md.append(f"**Date:** {runtime_t0.date().isoformat()}")
    md.append("")
    md.append("**Inputs:**")
    md.append(f"- Reference: `{REFERENCE_METRICS.relative_to(US_PAPER)}`")
    md.append(f"- Smoke:     `{SMOKE_METRICS.relative_to(US_PAPER)}`")
    md.append(f"- Derived parquet: `{DERIVED_BOS.relative_to(US_PAPER)}`")
    md.append(f"- 11→K5 mapping:   `{K5_MAPPING_CSV.relative_to(US_PAPER)}`")
    md.append("")
    md.append("## Band coverage")
    md.append("")
    md.append(f"- Bands in D4 reference: `{sorted(ref_bands)}`")
    md.append(f"- Bands trained in smoke: `{sorted(smoke_bands)}`")
    if ref_only:
        md.append(f"- **Reference-only (no smoke counterpart):** `{ref_only}`")
    if smoke_only:
        md.append(f"- **Smoke-only (no reference counterpart):** `{smoke_only}`")
    md.append("")

    md.append("## Per-band CI comparison")
    md.append("")
    md.append("| band | metric | ref point [95% CI] | smoke point [95% CI] | overlap |")
    md.append("|---|---|---|---|---|")
    for r in rows:
        md.append(
            f"| {r['band']} | {r['metric']} | {r['ref_point']:.4f} {r['ref_ci']} | "
            f"{r['smoke_point']:.4f} {r['smoke_ci']} | {r['overlap']} |"
        )
    md.append("")
    md.append("## Disposition")
    md.append("")
    if all_overlap and not ref_only and not smoke_only:
        md.append("**CLOSED** — all bands overlap on both metrics, no band coverage drift.")
    else:
        md.append("**DISJOINT** — at least one band/metric CI is disjoint, or band coverage differs between reference and smoke.")
        md.append("")
        md.append("Phase 1 NOT closed. Escalation required (see `pipelines/us/build_phase1_smoke_test.py` for derivation source and post-processor invocation).")
    md.append("")
    md.append("---")
    md.append("")
    md.append("## Operational notes")
    md.append("")
    md.append("- Smoke-run v15f training was invoked with "
              "`--boston-taxonomy native_original_category` so that the "
              "K5 band, pre-derived from the unified 11-axis taxonomy via "
              "`mappings/unified_to_boston_k5.csv`, is consumed directly "
              "as the `type` column. The reference used "
              "`taxonomy_source=bpd_k5` against raw BPD descriptions "
              "in the four-city Boston parquet's `original_category` "
              "column, mapped via `category_mapping.json`. The two paths "
              "produce the same `type ∈ {band_0..band_4}` label set; "
              "differences in band populations between the two ingestions "
              "are documented in `outputs/bos_unmapped_decomposition.md` "
              "and in the K5 mapping CSV header.")
    md.append("- Smoke window is May 2023 – Mar 2026 (~35 months) vs "
              "reference Jan 2023 – Apr 2026 (~39 months). The "
              "`paired_season` split selects train=[0,23] (24 mo) and "
              "year-3 val/test bins; the year-3 windows therefore differ "
              "by ~4 months.")
    SMOKE_REPORT.write_text("\n".join(md))
    LOG.info("wrote %s", SMOKE_REPORT)

    if all_overlap and not ref_only and not smoke_only:
        partial_text = PARTIAL_STATUS.read_text() if PARTIAL_STATUS.exists() else ""
        partial_text += "\n\nPhase 1 CLOSED — Phase 2 ready to launch.\n"
        if PARTIAL_STATUS.exists():
            PARTIAL_STATUS.rename(CLOSURE_REPORT)
            CLOSURE_REPORT.write_text(partial_text)
            LOG.info("renamed %s -> %s", PARTIAL_STATUS, CLOSURE_REPORT)
        return 0
    return 1


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in {"derive", "postprocess", "compare"}:
        print("usage: build_phase1_smoke_test.py {derive|postprocess|compare}", file=sys.stderr)
        return 2
    cmd = argv[1]
    if cmd == "derive":
        return derive()
    if cmd == "postprocess":
        return postprocess()
    if cmd == "compare":
        return compare()
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
