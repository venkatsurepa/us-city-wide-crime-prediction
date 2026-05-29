"""Generic per-(city, band) metrics with pooled bootstrap CIs for the
strengthening-pass experiments. All 12 cohort cities live under a single
--run-dir (unlike canonical where BOS sits in phase51). Feature set switches
between the 14-col NULL model (E2) and 20-col full model (R2).

Usage:
  python3 exp_compute_metrics.py --run-dir <.../v15f_runs> \
      --feature-set {null|full} --out <metrics.parquet> \
      [--point-out <per_seed_point.parquet>]
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln

SEEDS = [1, 2, 3, 4, 5]
N_BOOT = 1000
US_E3B_TEST_BINS = set(range(24, 36))
CITIES = ["bos", "sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]

BASE14 = [
    "log_pop_kontur", "lag_1", "lag_3", "lag_6", "rm_2", "rm_4", "rm_6", "rm_12",
    "quarter", "trend_slope_6", "nb_sum_1t",
    "other_types_sum_1t", "other_types_sum_rm_4", "type_rank_in_cell",
]
EXTRA6 = ["pct_nh_black", "pct_hispanic", "pct_nh_asian",
          "adi_natrank", "median_hh_income", "adi_suppressed_int"]


def features_for(feature_set: str) -> list[str]:
    return BASE14 if feature_set == "null" else BASE14 + EXTRA6


def pll_per_row(y, mu):
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_cis(y, mu, n_boot, seed):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal = np.zeros(n_boot)
    nzp = np.zeros(n_boot)
    pr = pll_per_row(y, mu)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb, mub = y[idx], mu[idx]
        cal[b] = yb.sum() / max(mub.sum(), 1e-12)
        prb = pr[idx]; nz = yb > 0
        nzp[b] = prb[nz].mean() if nz.any() else np.nan
    return cal, nzp


def discover(run_root, city):
    out = {}
    for s in SEEDS:
        md = run_root / f"seed_{s}" / city / "lgb_models"
        if md.exists():
            out[s] = sorted(p.stem for p in md.glob("*.txt"))
    return out


def eval_seed_band(run_root, seed, city, band, FEATURES):
    sd = run_root / f"seed_{seed}" / city
    fp = sd / "features_long.parquet"
    mp = sd / "lgb_models" / f"{band}.txt"
    if not fp.exists() or not mp.exists():
        return None
    grid = pd.read_parquet(fp)
    test = grid[(grid["type"] == band) & (grid["time_bin"].isin(US_E3B_TEST_BINS))]
    if len(test) == 0:
        return None
    booster = lgb.Booster(model_file=str(mp))
    raw = booster.predict(test[FEATURES].values, raw_score=True)
    mu = np.exp(raw + test["log_pop_kontur"].values)
    y = test["count"].values.astype(np.int64)
    pr = pll_per_row(y.astype(float), mu)
    nz = y > 0
    cal_b, nz_b = bootstrap_cis(y.astype(float), mu, N_BOOT, seed * 1009 + hash(band) % 9999)
    return {
        "seed": seed, "city": city, "band": band,
        "n_test_cells": int(len(test)), "n_test_events": int(y.sum()),
        "calibration_ratio": float(y.sum() / max(mu.sum(), 1e-12)),
        "nonzero_pll_mean": float(pr[nz].mean()) if nz.any() else float("nan"),
        "all_pll_mean": float(pr.mean()),
        "cal_boot": cal_b.tolist(), "nz_pll_boot": nz_b.tolist(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--feature-set", choices=["null", "full"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--point-out", type=Path, default=None)
    args = ap.parse_args()

    FEATURES = features_for(args.feature_set)
    print(f"run-dir={args.run_dir}  feature-set={args.feature_set} ({len(FEATURES)} cols)")
    rows = []
    for city in CITIES:
        trained = discover(args.run_dir, city)
        if not trained:
            print(f"  {city}: NO SEEDS"); continue
        bands = sorted(set().union(*trained.values()))
        for band in bands:
            for seed in sorted(trained):
                if band not in trained[seed]:
                    continue
                r = eval_seed_band(args.run_dir, seed, city, band, FEATURES)
                if r:
                    rows.append(r)
        print(f"  {city}: {len(bands)} bands")
    print(f"total (city,band,seed): {len(rows)}")

    if args.point_out:
        pd.DataFrame([{k: v for k, v in r.items() if k not in ("cal_boot", "nz_pll_boot")}
                      for r in rows]).to_parquet(args.point_out, index=False)

    by = defaultdict(list)
    for r in rows:
        by[(r["city"], r["band"])].append(r)
    agg = []
    for (city, band), srows in by.items():
        cal_pt = float(np.mean([r["calibration_ratio"] for r in srows]))
        nz_pt = float(np.nanmean([r["nonzero_pll_mean"] for r in srows]))
        all_pt = float(np.mean([r["all_pll_mean"] for r in srows]))
        cal_pool = np.concatenate([r["cal_boot"] for r in srows])
        nz_pool = np.concatenate([r["nz_pll_boot"] for r in srows])
        all_vals = [r["all_pll_mean"] for r in srows]
        agg.append({
            "city": city, "band": band, "n_seeds": len(srows),
            "n_test_cells": int(srows[0]["n_test_cells"]),
            "n_test_events": int(srows[0]["n_test_events"]),
            "n_bootstrap_pooled": int(len(cal_pool)),
            "calibration_ratio_mean": cal_pt,
            "calibration_ratio_ci_lo": float(np.nanpercentile(cal_pool, 2.5)),
            "calibration_ratio_ci_hi": float(np.nanpercentile(cal_pool, 97.5)),
            "nonzero_pll_mean": nz_pt,
            "nonzero_pll_mean_ci_lo": float(np.nanpercentile(nz_pool, 2.5)),
            "nonzero_pll_mean_ci_hi": float(np.nanpercentile(nz_pool, 97.5)),
            "all_pll_mean": all_pt,
            "all_pll_seed_min": float(min(all_vals)),
            "all_pll_seed_max": float(max(all_vals)),
            "all_pll_seed_spread": float(max(all_vals) - min(all_vals)),
        })
    smoke = pd.DataFrame(agg).sort_values(["city", "band"]).reset_index(drop=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    smoke.to_parquet(args.out, index=False)
    print(f"wrote {args.out} ({len(smoke)} rows)")
    oor = smoke[(smoke.calibration_ratio_mean < 0.3) | (smoke.calibration_ratio_mean > 3.0)]
    print(f"calibration outside [0.3,3.0]: {len(oor)}")
    if len(oor):
        print(oor[["city", "band", "calibration_ratio_mean"]].to_string(index=False))


if __name__ == "__main__":
    main()
