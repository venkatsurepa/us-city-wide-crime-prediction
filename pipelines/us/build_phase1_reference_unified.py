"""Phase 1 re-derivation — re-derive D4 Boston reference under the same
unified->K5 mapping path the smoke-test uses, so the two pipelines can
be CI-compared apples-to-apples.

Steps:
  derive   -> apply mappings/boston_fourcity_description_to_unified.csv to
              ../data/boston/events.parquet, drop OOS_* rows, apply
              mappings/unified_to_boston_k5.csv to assign band_K5,
              emit data/us/bos/events_fourcity_reference_unified.parquet.
              Also creates outputs/phase1_boston_reference_unified/data/
              boston/events.parquet symlink for v15f input.
  postprocess -> mirror build_phase1_boston_reference.py against the
              re-derived v15f run dirs; emit reference_metrics_unified.parquet.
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
FC_BOS = REPO / "data" / "boston" / "events.parquet"
DESC_MAP = US_PAPER / "mappings" / "boston_fourcity_description_to_unified.csv"
K5_MAP = US_PAPER / "mappings" / "unified_to_boston_k5.csv"
REDERIVED_BOS = US_PAPER / "data" / "us" / "bos" / "events_fourcity_reference_unified.parquet"
RU_OUT = US_PAPER / "outputs" / "phase1_boston_reference_unified"
RU_DATA = RU_OUT / "data"
RU_RUNS = RU_OUT / "v15f_runs"
RU_METRICS = RU_OUT / "reference_metrics_unified.parquet"
RU_POINT = RU_OUT / "per_seed_point_estimates.parquet"
RU_SPEC = RU_OUT / "reference_spec_unified.md"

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

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s | %(levelname)-7s | %(message)s")
LOG = logging.getLogger("phase1_reference_unified")


def derive() -> int:
    LOG.info("loading four-city Boston parquet: %s", FC_BOS)
    df = pd.read_parquet(FC_BOS)
    LOG.info("  rows: %d, cols: %s", len(df), df.columns.tolist())

    desc_map = pd.read_csv(DESC_MAP, comment="#")
    d2u = dict(zip(desc_map["original_category"], desc_map["unified_category"]))
    LOG.info("  description->unified map: %d rows", len(d2u))

    df["unified_category"] = df["original_category"].map(d2u)
    n_unmapped = df["unified_category"].isna().sum()
    if n_unmapped:
        unmapped_vals = df.loc[df["unified_category"].isna(), "original_category"].value_counts()
        LOG.error("  %d unmapped rows (descriptions missing from map):", n_unmapped)
        for k, v in unmapped_vals.items():
            LOG.error("    %r: %d", k, v)
        return 2

    pre_drop = len(df)
    df = df[~df["unified_category"].astype(str).str.startswith("OOS_")].copy()
    LOG.info("  dropped %d OOS_* rows (admin + spec_omit); kept %d",
             pre_drop - len(df), len(df))

    k5 = pd.read_csv(K5_MAP, comment="#")
    k5map = dict(zip(k5["type_unified"], k5["band_K5"]))
    LOG.info("  unified->K5 map: %s", k5map)
    band_int = df["unified_category"].map(k5map)
    n_unmapped_k5 = band_int.isna().sum()
    if n_unmapped_k5:
        LOG.error("  %d rows fail unified->K5 mapping: %s",
                  n_unmapped_k5, df.loc[band_int.isna(), "unified_category"].value_counts().to_dict())
        return 2
    band_str = "band_" + band_int.astype(int).astype(str)

    # The four-city parquet's `timestamp` is already tz-naive.
    view = pd.DataFrame({
        "event_id": df["event_id"].astype(str),
        "timestamp": pd.to_datetime(df["timestamp"]),
        "lat": df["lat"].astype(float),
        "lon": df["lon"].astype(float),
        "original_category": band_str.astype(str),
        "h3_cell": df["h3_cell"].astype(str),
    })

    LOG.info("  band counts:\n%s",
             view["original_category"].value_counts().sort_index().to_string())
    LOG.info("  time range: %s -> %s", view["timestamp"].min(), view["timestamp"].max())

    REDERIVED_BOS.parent.mkdir(parents=True, exist_ok=True)
    view.to_parquet(REDERIVED_BOS, index=False)
    LOG.info("wrote %s (%d rows, %d KB)",
             REDERIVED_BOS, len(view), REDERIVED_BOS.stat().st_size // 1024)

    boston_link_dir = RU_DATA / "boston"
    boston_link_dir.mkdir(parents=True, exist_ok=True)
    link_target = boston_link_dir / "events.parquet"
    if link_target.exists() or link_target.is_symlink():
        link_target.unlink()
    link_target.symlink_to(REDERIVED_BOS.resolve())
    LOG.info("symlinked %s -> %s", link_target, REDERIVED_BOS)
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
        seed_dir = RU_RUNS / f"seed_{seed}" / "boston"
        pll_table = json.loads((seed_dir / "test_pll_per_type.json").read_text())
        bands_present.update(pll_table.keys())
    bands = sorted(bands_present)
    LOG.info("bands trained in re-derived reference: %s", bands)

    boot_by_band: dict[str, dict[str, list[np.ndarray]]] = {
        b: {"calibration_ratio": [], "nonzero_pll_mean": []} for b in bands
    }
    point_rows = []
    for seed in SEEDS:
        seed_dir = RU_RUNS / f"seed_{seed}" / "boston"
        pll_table = json.loads((seed_dir / "test_pll_per_type.json").read_text())
        for band in bands:
            if band not in pll_table:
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
        seed_points = [r for r in point_rows if r["band"] == band]
        cal_point_across = float(np.mean([r["calibration_ratio_point"] for r in seed_points]))
        nzp_point_across = float(np.mean([r["nonzero_pll_mean_point"] for r in seed_points]))
        cal_seed_means = np.array([
            arr[~np.isnan(arr)].mean()
            for arr in boot_by_band[band]["calibration_ratio"]
        ])
        nzp_seed_means = np.array([
            arr[~np.isnan(arr)].mean()
            for arr in boot_by_band[band]["nonzero_pll_mean"]
        ])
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

    RU_OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary).to_parquet(RU_METRICS, index=False)
    pd.DataFrame(point_rows).to_parquet(RU_POINT, index=False)
    LOG.info("wrote %s (%d rows) and %s (%d rows)",
             RU_METRICS, len(summary), RU_POINT, len(point_rows))

    md = []
    md.append("# Phase 1 — re-derived D4 Boston reference (unified→K5 path)")
    md.append("")
    md.append(f"**Date:** {datetime.now(timezone.utc).date().isoformat()}")
    md.append("")
    md.append("## Purpose")
    md.append("")
    md.append("Re-derive the v15f Boston reference under the same "
              "unified→K5 mapping the US-adapter smoke-test uses, so the "
              "two pipelines can be CI-compared apples-to-apples. The "
              "original D4 build at `outputs/phase1_boston_reference/` "
              "applies `boston/category_mapping.json` BPD-K5 directly to "
              "the four-city parquet's `original_category`; this re-"
              "derivation instead routes through the unified-11 taxonomy "
              "then collapses to K5, matching what the US-adapter ingest "
              "produces structurally.")
    md.append("")
    md.append("## Pipeline")
    md.append("")
    md.append("1. Load `../data/boston/events.parquet` (115,532 rows).")
    md.append("2. Apply `mappings/boston_fourcity_description_to_unified.csv` "
              "(description -> 11 unified slugs or OOS_admin/OOS_spec_omit).")
    md.append("3. Drop OOS_* rows.")
    md.append("4. Apply `mappings/unified_to_boston_k5.csv` (11 slugs -> "
              "5 K5 bands).")
    md.append("5. Write `data/us/bos/events_fourcity_reference_unified.parquet`.")
    md.append("6. Run `phase2_wave2_per_city_lgb_v15f_ensemble.py --city "
              "boston --boston-taxonomy native_nibrs --split-strategy "
              "paired_season --seed N` for N in 1..5.")
    md.append("7. Reconstruct cell-level predictions via the same logic "
              "in `build_phase1_boston_reference.py`; cluster-bootstrap "
              "1000 × 5 seeds = 5000 percentile-method 95% CIs per band.")
    md.append("")
    md.append("## Point estimates + 95% CIs (per band)")
    md.append("")
    md.append("| band | n_bootstrap | cal_ratio (point [CI]) | nonzero_pll_mean (point [CI]) |")
    md.append("|---|--:|---|---|")
    for r in summary:
        md.append(
            f"| {r['band']} | {r['n_bootstrap_total']} | "
            f"{r['calibration_ratio_point']:.4f} "
            f"[{r['calibration_ratio_ci_lo']:.4f}, {r['calibration_ratio_ci_hi']:.4f}] | "
            f"{r['nonzero_pll_mean_point']:.4f} "
            f"[{r['nonzero_pll_mean_ci_lo']:.4f}, {r['nonzero_pll_mean_ci_hi']:.4f}] |"
        )
    md.append("")
    md.append("## Per-seed point estimates (drift inspection)")
    md.append("")
    md.append("| seed | band | n_test_rows | n_test_cells | n_test_nonzero_rows | "
              "test_pll (script) | test_pll (recomputed) | drift | "
              "calibration_ratio_point | nonzero_pll_mean_point |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in point_rows:
        md.append(
            f"| {r['seed']} | {r['band']} | {r['n_test_rows']} | "
            f"{r['n_test_cells']} | {r['n_test_nonzero_rows']} | "
            f"{r['test_pll_script']:.4f} | {r['test_pll_recomputed']:.4f} | "
            f"{r['test_pll_drift']:.1e} | {r['calibration_ratio_point']:.4f} | "
            f"{r['nonzero_pll_mean_point']:.4f} |"
        )
    RU_SPEC.write_text("\n".join(md))
    LOG.info("wrote %s", RU_SPEC)
    return 0


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in {"derive", "postprocess"}:
        print("usage: build_phase1_reference_unified.py {derive|postprocess}",
              file=sys.stderr)
        return 2
    if argv[1] == "derive":
        return derive()
    return postprocess()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
