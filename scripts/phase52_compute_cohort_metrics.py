import os
"""Phase 5.2 D2 — compute per-(city, band) calibration_ratio + nonzero_pll_mean
with bootstrap CIs across all 12 cohort cities (BOS from Phase 5.1, 11 from
this session).

Output:
  outputs/phase52_full_cohort_run/per_seed_point_estimates.parquet
  outputs/phase52_full_cohort_run/smoke_metrics.parquet
  outputs/phase52_full_cohort_run/metrics_summary.json
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
P51_RUN = ROOT / "outputs/phase51_smoke_test_run/v15f_runs"
P52_RUN = ROOT / "outputs/phase52_full_cohort_run/v15f_runs"
OUT_DIR = ROOT / "outputs/phase52_full_cohort_run"
SEEDS = [1, 2, 3, 4, 5]
N_BOOT = 1000

# All 12 cohort cities; BOS lives in Phase 5.1 run dir.
P51_CITIES = ["bos"]
P52_CITIES = ["sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]

# E3.b bin indices for canonical US window. Test bins truncate to whatever
# survives partial-bin exclusion.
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


def compute_pll_per_row(y: np.ndarray, mu: np.ndarray) -> np.ndarray:
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_cis(y: np.ndarray, mu: np.ndarray, n_boot: int = N_BOOT, seed: int = 0):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal_samples = np.zeros(n_boot)
    nz_pll_samples = np.zeros(n_boot)
    pll_per_row = compute_pll_per_row(y, mu)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_b = y[idx]
        mu_b = mu[idx]
        cal_samples[b] = y_b.sum() / max(mu_b.sum(), 1e-12)
        pll_b = pll_per_row[idx]
        nz = (y_b > 0)
        nz_pll_samples[b] = pll_b[nz].mean() if nz.any() else np.nan
    return cal_samples, nz_pll_samples


def discover_trained_bands(run_root: Path, city: str) -> dict[int, list[str]]:
    """Return {seed: [bands]} for the city, scanning saved model files."""
    out = {}
    for s in SEEDS:
        models_dir = run_root / f"seed_{s}" / city / "lgb_models"
        if not models_dir.exists():
            continue
        bands = sorted(p.stem for p in models_dir.glob("*.txt"))
        out[s] = bands
    return out


def evaluate_seed_band(run_root: Path, seed: int, city: str, band: str) -> dict | None:
    """Return None if features or model missing; else metric dict."""
    seed_dir = run_root / f"seed_{seed}" / city
    feat_path = seed_dir / "features_long.parquet"
    model_path = seed_dir / "lgb_models" / f"{band}.txt"
    if not feat_path.exists() or not model_path.exists():
        return None

    grid = pd.read_parquet(feat_path)
    sub = grid[grid["type"] == band]
    test = sub[sub["time_bin"].isin(US_E3B_TEST_BINS)]
    if len(test) == 0:
        return None

    booster = lgb.Booster(model_file=str(model_path))
    X_test = test[FEATURES].values
    init = test["log_pop_kontur"].values
    raw = booster.predict(X_test, raw_score=True)
    mu = np.exp(raw + init)
    y = test["count"].values.astype(np.int64)

    cal_ratio = float(y.sum() / max(mu.sum(), 1e-12))
    pll_row = compute_pll_per_row(y.astype(float), mu)
    nz = (y > 0)
    nz_pll = float(pll_row[nz].mean()) if nz.any() else float("nan")
    all_pll = float(pll_row.mean())

    cal_b, nz_pll_b = bootstrap_cis(y.astype(float), mu, n_boot=N_BOOT, seed=seed * 1009 + hash(band) % 9999)
    return {
        "seed": seed,
        "city": city,
        "band": band,
        "n_test_cells": int(len(test)),
        "n_test_events": int(y.sum()),
        "sum_y": int(y.sum()),
        "sum_mu": float(mu.sum()),
        "calibration_ratio": cal_ratio,
        "nonzero_pll_mean": nz_pll,
        "all_pll_mean": all_pll,
        "n_nonzero_cells": int(nz.sum()),
        "cal_boot": cal_b.tolist(),
        "nz_pll_boot": nz_pll_b.tolist(),
    }


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    all_rows = []

    # Iterate all 12 cities (BOS from Phase 5.1, 11 from Phase 5.2)
    for run_root, cities in [(P51_RUN, P51_CITIES), (P52_RUN, P52_CITIES)]:
        for city in cities:
            trained = discover_trained_bands(run_root, city)
            if not trained:
                print(f"  {city}: NO SEEDS TRAINED (skip)")
                continue
            bands = sorted(set().union(*trained.values()))
            print(f"  {city}: {len(bands)} bands × {len(trained)} seeds = {len(bands)*len(trained)} (city, band, seed) tuples")
            for band in bands:
                for seed in sorted(trained.keys()):
                    if band not in trained[seed]:
                        continue
                    r = evaluate_seed_band(run_root, seed, city, band)
                    if r is not None:
                        all_rows.append(r)

    print(f"\ntotal (city, band, seed) tuples evaluated: {len(all_rows)}")

    # Point-estimate parquet
    point = pd.DataFrame([{k: v for k, v in r.items() if k not in ("cal_boot", "nz_pll_boot")}
                           for r in all_rows])
    point.to_parquet(OUT_DIR / "per_seed_point_estimates.parquet", index=False)
    print(f"wrote per_seed_point_estimates.parquet ({len(point):,} rows)")

    # Per-(city, band) aggregate with pooled bootstrap CIs
    agg_rows = []
    by_cb = defaultdict(list)
    for r in all_rows:
        by_cb[(r["city"], r["band"])].append(r)
    for (city, band), seed_rows in by_cb.items():
        cal_pt = float(np.mean([r["calibration_ratio"] for r in seed_rows]))
        nz_pt = float(np.mean([r["nonzero_pll_mean"] for r in seed_rows]))
        all_pt = float(np.mean([r["all_pll_mean"] for r in seed_rows]))
        cal_pool = np.concatenate([r["cal_boot"] for r in seed_rows])
        nz_pool = np.concatenate([r["nz_pll_boot"] for r in seed_rows])
        n_test_cells = int(seed_rows[0]["n_test_cells"])
        n_test_events = int(seed_rows[0]["n_test_events"])
        all_pll_vals = [r["all_pll_mean"] for r in seed_rows]
        agg_rows.append({
            "city": city,
            "band": band,
            "n_seeds": len(seed_rows),
            "n_test_cells": n_test_cells,
            "n_test_events": n_test_events,
            "n_bootstrap_pooled": int(len(cal_pool)),
            "calibration_ratio_mean": cal_pt,
            "calibration_ratio_ci_lo": float(np.percentile(cal_pool, 2.5)),
            "calibration_ratio_ci_hi": float(np.percentile(cal_pool, 97.5)),
            "nonzero_pll_mean": nz_pt,
            "nonzero_pll_mean_ci_lo": float(np.percentile(nz_pool, 2.5)),
            "nonzero_pll_mean_ci_hi": float(np.percentile(nz_pool, 97.5)),
            "all_pll_mean": all_pt,
            "all_pll_seed_min": float(min(all_pll_vals)),
            "all_pll_seed_max": float(max(all_pll_vals)),
            "all_pll_seed_spread": float(max(all_pll_vals) - min(all_pll_vals)),
        })
    smoke = pd.DataFrame(agg_rows)
    smoke.to_parquet(OUT_DIR / "smoke_metrics.parquet", index=False)
    print(f"wrote smoke_metrics.parquet ({len(smoke):,} rows)")

    print()
    print("Per-(city, band) summary (first 30 rows):")
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    print(smoke.head(30).to_string(index=False))

    # Out-of-range flag (stop-condition #2: not halt, but flag)
    out_of_range = smoke[(smoke["calibration_ratio_mean"] < 0.3) | (smoke["calibration_ratio_mean"] > 3.0)]
    soft_range = smoke[(smoke["calibration_ratio_mean"] < 0.5) | (smoke["calibration_ratio_mean"] > 2.0)]
    print()
    print(f"  flagged outside [0.3, 3.0] (stop): {len(out_of_range)}")
    if len(out_of_range):
        print(out_of_range[["city", "band", "calibration_ratio_mean"]].to_string(index=False))
    print(f"  flagged outside [0.5, 2.0] (soft): {len(soft_range)}")
    if len(soft_range):
        print(soft_range[["city", "band", "calibration_ratio_mean"]].to_string(index=False))

    summary = {
        "n_tuples_evaluated": len(all_rows),
        "n_city_band_pairs": len(smoke),
        "cohort_calibration_ratio_mean_p25_p50_p75": (
            float(smoke["calibration_ratio_mean"].quantile(0.25)),
            float(smoke["calibration_ratio_mean"].quantile(0.50)),
            float(smoke["calibration_ratio_mean"].quantile(0.75)),
        ),
        "cohort_nonzero_pll_mean_p25_p50_p75": (
            float(smoke["nonzero_pll_mean"].quantile(0.25)),
            float(smoke["nonzero_pll_mean"].quantile(0.50)),
            float(smoke["nonzero_pll_mean"].quantile(0.75)),
        ),
        "out_of_range_hard": out_of_range[["city", "band", "calibration_ratio_mean"]].to_dict(orient="records"),
        "out_of_range_soft": soft_range[["city", "band", "calibration_ratio_mean"]].to_dict(orient="records"),
        "max_seed_pll_spread": float(smoke["all_pll_seed_spread"].max()),
        "elapsed_s": round(time.time() - t0, 2),
    }
    (OUT_DIR / "metrics_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nwrote metrics_summary.json  •  elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
