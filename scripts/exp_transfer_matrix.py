"""Generic cross-city transfer matrix for R2 (single --run-dir, full 20-col
features). Mirrors phase7_transfer_matrix.py but all 12 cities live under one
run dir.

Usage:
  python3 exp_transfer_matrix.py --run-dir <.../v15f_runs> --out <with_cis.parquet>
"""
from __future__ import annotations

import argparse
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln

SEEDS = [1, 2, 3, 4, 5]
N_BOOT = 1000
US_E3B_TEST_BINS = set(range(24, 36))
CITIES = ["bos", "sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]
FEATURES = [
    "log_pop_kontur", "lag_1", "lag_3", "lag_6", "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6", "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
    "pct_nh_black", "pct_hispanic", "pct_nh_asian",
    "adi_natrank", "median_hh_income", "adi_suppressed_int",
]


def pll_per_row(y, mu):
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def trained_bands(run_dir, city):
    md = run_dir / "seed_1" / city / "lgb_models"
    return sorted(p.stem for p in md.glob("*.txt")) if md.exists() else []


def load_grid(run_dir, target, band):
    fp = run_dir / "seed_1" / target / "features_long.parquet"
    if not fp.exists():
        return None
    grid = pd.read_parquet(fp)
    sub = grid[(grid["type"] == band) & (grid["time_bin"].isin(US_E3B_TEST_BINS))]
    return sub if len(sub) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--raw-out", type=Path, default=None)
    args = ap.parse_args()

    city_bands = {c: trained_bands(args.run_dir, c) for c in CITIES}
    all_bands = sorted(set().union(*city_bands.values()))
    ci_rows, raw_rows = [], []
    for band in all_bands:
        sources = [c for c in CITIES if band in city_bands[c]]
        if len(sources) < 2:
            continue
        grids = {t: load_grid(args.run_dir, t, band) for t in sources}
        grids = {t: g for t, g in grids.items() if g is not None}
        models = {}
        for s in sources:
            ms = [lgb.Booster(model_file=str(args.run_dir / f"seed_{seed}" / s / "lgb_models" / f"{band}.txt"))
                  for seed in SEEDS
                  if (args.run_dir / f"seed_{seed}" / s / "lgb_models" / f"{band}.txt").exists()]
            if ms:
                models[s] = ms
        for source in sources:
            if source not in models:
                continue
            for target in sources:
                if source == target or target not in grids:
                    continue
                grid = grids[target]
                X = grid[FEATURES].values
                init = grid["log_pop_kontur"].values
                y = grid["count"].values.astype(np.int64)
                mus = [np.exp(b.predict(X, raw_score=True) + init) for b in models[source]]
                mu_ens = np.mean(mus, axis=0)
                for seed_i, mu_s in enumerate(mus, start=1):
                    pr = pll_per_row(y.astype(float), mu_s)
                    nz = y > 0
                    raw_rows.append({"source_city": source, "target_city": target, "band": band,
                                     "seed": seed_i, "calibration_ratio": float(y.sum() / max(mu_s.sum(), 1e-12)),
                                     "nonzero_pll_mean": float(pr[nz].mean()) if nz.any() else np.nan})
                pr_ens = pll_per_row(y.astype(float), mu_ens)
                rng = np.random.default_rng(abs(hash((source, target, band))) % (2**32))
                n = len(y); cal_b = np.zeros(N_BOOT); nz_b = np.zeros(N_BOOT)
                for b in range(N_BOOT):
                    idx = rng.integers(0, n, size=n)
                    yb, mub = y[idx], mu_ens[idx]
                    cal_b[b] = yb.sum() / max(mub.sum(), 1e-12)
                    prb = pr_ens[idx]; nzb = yb > 0
                    nz_b[b] = prb[nzb].mean() if nzb.any() else np.nan
                ci_rows.append({"source_city": source, "target_city": target, "band": band,
                                "calibration_ratio": float(y.sum() / max(mu_ens.sum(), 1e-12)),
                                "calibration_ci_lo": float(np.nanpercentile(cal_b, 2.5)),
                                "calibration_ci_hi": float(np.nanpercentile(cal_b, 97.5)),
                                "nonzero_pll_mean": float(pr_ens[y > 0].mean()),
                                "nonzero_pll_ci_lo": float(np.nanpercentile(nz_b, 2.5)),
                                "nonzero_pll_ci_hi": float(np.nanpercentile(nz_b, 97.5)),
                                "n_test_events": int(y.sum()), "n_predicted_cells": int(len(y))})
        print(f"  band {band}: {len(sources)} cities", flush=True)
    ci = pd.DataFrame(ci_rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    ci.to_parquet(args.out, index=False)
    if args.raw_out:
        pd.DataFrame(raw_rows).to_parquet(args.raw_out, index=False)
    print(f"wrote {args.out} ({len(ci)} pairs)")
    print(f"cross-pair calibration median={ci['calibration_ratio'].median():.3f}")


if __name__ == "__main__":
    main()
