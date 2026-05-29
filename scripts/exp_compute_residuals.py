"""Generic per-r9-cell test-set residuals for the strengthening experiments.
All 12 cities under one --run-dir. Feature set switches null(14)/full(20).
Axis values are always read from the grid (present even in NULL runs) so the
downstream audit can regress residuals against them.

Usage:
  python3 exp_compute_residuals.py --run-dir <.../v15f_runs> \
      --feature-set {null|full} --out <residuals.parquet>
"""
from __future__ import annotations

import argparse
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

SEEDS = [1, 2, 3, 4, 5]
US_E3B_TEST_BINS = set(range(24, 36))
CITIES = ["bos", "sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]
AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]

BASE14 = [
    "log_pop_kontur", "lag_1", "lag_3", "lag_6", "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6", "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
]
EXTRA6 = ["pct_nh_black", "pct_hispanic", "pct_nh_asian",
          "adi_natrank", "median_hh_income", "adi_suppressed_int"]


def discover(run_root, city):
    out = {}
    for s in SEEDS:
        md = run_root / f"seed_{s}" / city / "lgb_models"
        if md.exists():
            out[s] = sorted(p.stem for p in md.glob("*.txt"))
    return out


def predict_test(run_root, seed, city, band, FEATURES):
    sd = run_root / f"seed_{seed}" / city
    fp = sd / "features_long.parquet"
    mp = sd / "lgb_models" / f"{band}.txt"
    if not fp.exists() or not mp.exists():
        return None
    grid = pd.read_parquet(fp)
    test = grid[(grid["type"] == band) & (grid["time_bin"].isin(US_E3B_TEST_BINS))].copy()
    if len(test) == 0:
        return None
    booster = lgb.Booster(model_file=str(mp))
    raw = booster.predict(test[FEATURES].values, raw_score=True)
    test["mu"] = np.exp(raw + test["log_pop_kontur"].values)
    return test[["h3_cell", "time_bin", "count", "mu"] + AXES + ["adi_suppressed_int", "log_pop_kontur"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--feature-set", choices=["null", "full"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    FEATURES = BASE14 if args.feature_set == "null" else BASE14 + EXTRA6
    print(f"run-dir={args.run_dir}  feature-set={args.feature_set} ({len(FEATURES)} cols)")

    all_rows = []
    for city in CITIES:
        trained = discover(args.run_dir, city)
        if not trained:
            continue
        bands = sorted(set().union(*trained.values()))
        for band in bands:
            per_seed = []
            for seed in sorted(trained):
                if band not in trained[seed]:
                    continue
                df = predict_test(args.run_dir, seed, city, band, FEATURES)
                if df is not None:
                    df["seed"] = seed
                    per_seed.append(df)
            if not per_seed:
                continue
            cat = pd.concat(per_seed, ignore_index=True)
            agg = cat.groupby(["h3_cell", "time_bin"], as_index=False).agg(
                mu_mean=("mu", "mean"), n_seeds=("seed", "nunique"),
                count=("count", "first"), log_pop_kontur=("log_pop_kontur", "first"),
                pct_nh_black=("pct_nh_black", "first"), pct_hispanic=("pct_hispanic", "first"),
                pct_nh_asian=("pct_nh_asian", "first"), adi_natrank=("adi_natrank", "first"),
                median_hh_income=("median_hh_income", "first"),
                adi_suppressed_int=("adi_suppressed_int", "first"))
            agg["residual"] = agg["count"].astype(float) - agg["mu_mean"]
            agg["city"] = city
            agg["band"] = band
            all_rows.append(agg)
    out = pd.concat(all_rows, ignore_index=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(args.out, index=False)
    print(f"wrote {args.out}  ({len(out):,} rows; {out.groupby(['city','band']).ngroups} cells)")


if __name__ == "__main__":
    main()
