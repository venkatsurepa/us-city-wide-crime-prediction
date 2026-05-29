import os
"""Phase 6 D1 — compute per-r9-cell test-set residuals across all 68 trained
(city, band) cells × 5 seeds.

For each (city, band, seed):
  1. Load v15f features_long.parquet + saved LGB model
  2. Filter to test bins (E3.b: bins 24..end)
  3. Predict mu = exp(raw + log_pop_kontur)
  4. Compute residual = y - mu (raw Poisson residual)

Then aggregate per (city, band, h3_cell):
  - mean mu across 5 seeds  → seed-mean mu
  - residual = y - seed_mean_mu (single residual per cell)
  - carry the 5 axis values + adi_suppressed_int

Output: outputs/phase6_residuals_per_cell.parquet
"""
from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
P51_RUN = ROOT / "outputs/phase51_smoke_test_run/v15f_runs"
P52_RUN = ROOT / "outputs/phase52_full_cohort_run/v15f_runs"
OUT_DIR = ROOT / "outputs"
SEEDS = [1, 2, 3, 4, 5]

P51_CITIES = ["bos"]
P52_CITIES = ["sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]

US_E3B_TEST_BINS = set(range(24, 36))

FEATURES = [
    "log_pop_kontur",
    "lag_1", "lag_3", "lag_6",
    "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6",
    "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
    "pct_nh_black", "pct_hispanic", "pct_nh_asian",
    "adi_natrank", "median_hh_income", "adi_suppressed_int",
]

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]


def discover_trained(run_root: Path, city: str):
    """Return {seed: [bands]}."""
    out = {}
    for s in SEEDS:
        md = run_root / f"seed_{s}" / city / "lgb_models"
        if md.exists():
            out[s] = sorted(p.stem for p in md.glob("*.txt"))
    return out


def predict_test(run_root: Path, seed: int, city: str, band: str) -> pd.DataFrame | None:
    seed_dir = run_root / f"seed_{seed}" / city
    feat = seed_dir / "features_long.parquet"
    model = seed_dir / "lgb_models" / f"{band}.txt"
    if not feat.exists() or not model.exists():
        return None
    grid = pd.read_parquet(feat)
    sub = grid[grid["type"] == band]
    test = sub[sub["time_bin"].isin(US_E3B_TEST_BINS)].copy()
    if len(test) == 0:
        return None
    booster = lgb.Booster(model_file=str(model))
    raw = booster.predict(test[FEATURES].values, raw_score=True)
    mu = np.exp(raw + test["log_pop_kontur"].values)
    test["mu"] = mu
    keep = ["h3_cell", "time_bin", "count", "mu"] + AXES + ["adi_suppressed_int", "log_pop_kontur"]
    return test[keep]


def main():
    t0 = time.time()
    all_rows = []
    for run_root, cities in [(P51_RUN, P51_CITIES), (P52_RUN, P52_CITIES)]:
        for city in cities:
            trained = discover_trained(run_root, city)
            if not trained:
                continue
            bands = sorted(set().union(*trained.values()))
            for band in bands:
                # Collect mu across seeds for this (city, band)
                per_seed = []
                for seed in sorted(trained.keys()):
                    if band not in trained[seed]:
                        continue
                    df = predict_test(run_root, seed, city, band)
                    if df is None:
                        continue
                    df["seed"] = seed
                    per_seed.append(df)
                if not per_seed:
                    continue
                # Concatenate; group by (h3_cell, time_bin) and average mu across seeds
                cat = pd.concat(per_seed, ignore_index=True)
                # cell-level (time_bin × h3_cell) is the modeling unit
                agg = (
                    cat.groupby(["h3_cell", "time_bin"], as_index=False)
                    .agg(
                        mu_mean=("mu", "mean"),
                        n_seeds=("seed", "nunique"),
                        count=("count", "first"),
                        log_pop_kontur=("log_pop_kontur", "first"),
                        pct_nh_black=("pct_nh_black", "first"),
                        pct_hispanic=("pct_hispanic", "first"),
                        pct_nh_asian=("pct_nh_asian", "first"),
                        adi_natrank=("adi_natrank", "first"),
                        median_hh_income=("median_hh_income", "first"),
                        adi_suppressed_int=("adi_suppressed_int", "first"),
                    )
                )
                agg["residual"] = agg["count"].astype(float) - agg["mu_mean"]
                agg["city"] = city
                agg["band"] = band
                all_rows.append(agg)
                print(
                    f"  {city:4} {band:32}  n_test_cells_x_bin={len(agg):>6}  "
                    f"n_seeds={agg['n_seeds'].max()}  "
                    f"sum_y={int(agg['count'].sum()):>6} sum_mu={agg['mu_mean'].sum():>8.1f} "
                    f"mean_resid={agg['residual'].mean():+.4f}",
                    flush=True,
                )

    out = pd.concat(all_rows, ignore_index=True)
    print(f"\ntotal rows: {len(out):,} ; unique (city, band): {out.groupby(['city','band']).ngroups}")
    out_path = OUT_DIR / "phase6_residuals_per_cell.parquet"
    out.to_parquet(out_path, index=False)
    print(f"wrote {out_path}  ({out_path.stat().st_size/1024:.1f} KB)")
    print(f"elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
