import os
"""Phase 7 D1+D2 — cross-city transfer matrix + bootstrap CIs.

For each band, for each (source, target) city pair where the band trained
in BOTH (source has a model; target has a features_long grid):
  - Apply source's 5-seed models to target's test-set feature grid
  - Compute calibration_ratio + nonzero_pll_mean (5-seed ensemble)
  - Bootstrap 95% CIs (1000 cell resamples × 5 seeds)

Self-pairs (source==target) are taken from the Phase 5.2 diagonal
(smoke_metrics.parquet) — not recomputed.

Outputs:
  outputs/phase7_transfer_matrix_raw.parquet      (per source-target-band-seed)
  outputs/phase7_transfer_matrix_with_cis.parquet (per source-target-band + CIs)
"""
from __future__ import annotations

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
OUT_DIR = ROOT / "outputs"
SEEDS = [1, 2, 3, 4, 5]
N_BOOT = 1000
US_E3B_TEST_BINS = set(range(24, 36))

CITY_RUN = {"bos": P51_RUN}
for c in ["sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]:
    CITY_RUN[c] = P52_RUN
CITIES = list(CITY_RUN.keys())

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


def trained_bands(city: str) -> list[str]:
    md = CITY_RUN[city] / "seed_1" / city / "lgb_models"
    if not md.exists():
        return []
    return sorted(p.stem for p in md.glob("*.txt"))


def load_target_test_grid(target: str, band: str) -> pd.DataFrame | None:
    """Target's feature grid for the band on test bins (seed-invariant)."""
    feat = CITY_RUN[target] / "seed_1" / target / "features_long.parquet"
    if not feat.exists():
        return None
    grid = pd.read_parquet(feat)
    sub = grid[(grid["type"] == band) & (grid["time_bin"].isin(US_E3B_TEST_BINS))]
    return sub if len(sub) else None


def pll_per_row(y, mu):
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def main():
    t0 = time.time()
    # Precompute trained bands per city
    city_bands = {c: trained_bands(c) for c in CITIES}
    print("Trained bands per city:")
    for c in CITIES:
        print(f"  {c}: {len(city_bands[c])} ({city_bands[c]})")

    # All bands that trained in ≥1 city
    all_bands = sorted(set().union(*city_bands.values()))
    print(f"\nbands across cohort: {all_bands}")

    raw_rows = []
    ci_rows = []
    n_pairs = 0
    for band in all_bands:
        sources = [c for c in CITIES if band in city_bands[c]]
        targets = [c for c in CITIES if band in city_bands[c]]  # need target grid → must have trained
        if len(sources) < 2:
            print(f"  band {band}: only {len(sources)} city trained — no transfer pairs")
            continue
        # Pre-load target grids once per band
        target_grids = {}
        for t in targets:
            g = load_target_test_grid(t, band)
            if g is not None:
                target_grids[t] = g
        # Pre-load source models once per band
        source_models = {}
        for s in sources:
            models = []
            for seed in SEEDS:
                mp = CITY_RUN[s] / f"seed_{seed}" / s / "lgb_models" / f"{band}.txt"
                if mp.exists():
                    models.append(lgb.Booster(model_file=str(mp)))
            if models:
                source_models[s] = models

        for source in sources:
            if source not in source_models:
                continue
            for target in targets:
                if source == target:
                    continue  # diagonal handled separately
                if target not in target_grids:
                    continue
                grid = target_grids[target]
                X = grid[FEATURES].values
                init = grid["log_pop_kontur"].values
                y = grid["count"].values.astype(np.int64)
                # 5-seed ensemble mu (mean of per-seed mu)
                mus = []
                for booster in source_models[source]:
                    raw = booster.predict(X, raw_score=True)
                    mus.append(np.exp(raw + init))
                mu_ens = np.mean(mus, axis=0)
                # per-seed metrics
                for seed_i, booster in enumerate(source_models[source], start=1):
                    raw = booster.predict(X, raw_score=True)
                    mu_s = np.exp(raw + init)
                    cal = float(y.sum() / max(mu_s.sum(), 1e-12))
                    pr = pll_per_row(y.astype(float), mu_s)
                    nz = y > 0
                    nz_pll = float(pr[nz].mean()) if nz.any() else float("nan")
                    raw_rows.append({
                        "source_city": source, "target_city": target, "band": band,
                        "seed": seed_i, "calibration_ratio": cal, "nonzero_pll_mean": nz_pll,
                        "n_test_events": int(y.sum()), "n_predicted_cells": int(len(y)),
                    })
                # Bootstrap CI on ensemble mu
                rng = np.random.default_rng(abs(hash((source, target, band))) % (2**32))
                n = len(y)
                cal_b = np.zeros(N_BOOT)
                nz_b = np.zeros(N_BOOT)
                pr_ens = pll_per_row(y.astype(float), mu_ens)
                for b in range(N_BOOT):
                    idx = rng.integers(0, n, size=n)
                    yb = y[idx]; mub = mu_ens[idx]
                    cal_b[b] = yb.sum() / max(mub.sum(), 1e-12)
                    prb = pr_ens[idx]; nzb = yb > 0
                    nz_b[b] = prb[nzb].mean() if nzb.any() else np.nan
                cal_ens = float(y.sum() / max(mu_ens.sum(), 1e-12))
                nz_ens = float(pr_ens[y > 0].mean())
                ci_rows.append({
                    "source_city": source, "target_city": target, "band": band,
                    "calibration_ratio": cal_ens,
                    "calibration_ci_lo": float(np.nanpercentile(cal_b, 2.5)),
                    "calibration_ci_hi": float(np.nanpercentile(cal_b, 97.5)),
                    "nonzero_pll_mean": nz_ens,
                    "nonzero_pll_ci_lo": float(np.nanpercentile(nz_b, 2.5)),
                    "nonzero_pll_ci_hi": float(np.nanpercentile(nz_b, 97.5)),
                    "n_test_events": int(y.sum()), "n_predicted_cells": int(len(y)),
                })
                n_pairs += 1
        print(f"  band {band}: {len(sources)} cities → {len([r for r in ci_rows if r['band']==band])} transfer pairs", flush=True)

    raw = pd.DataFrame(raw_rows)
    ci = pd.DataFrame(ci_rows)
    raw.to_parquet(OUT_DIR / "phase7_transfer_matrix_raw.parquet", index=False)
    ci.to_parquet(OUT_DIR / "phase7_transfer_matrix_with_cis.parquet", index=False)
    print(f"\nwrote phase7_transfer_matrix_raw.parquet ({len(raw):,} rows)")
    print(f"wrote phase7_transfer_matrix_with_cis.parquet ({len(ci):,} rows)")
    print(f"transfer pairs: {n_pairs}")

    # Stop-condition #2: calibration outside [0.05, 20.0]
    bad = ci[(ci["calibration_ratio"] < 0.05) | (ci["calibration_ratio"] > 20.0)]
    print(f"\ncalibration outside [0.05, 20.0]: {len(bad)}")
    if len(bad):
        print(bad[["source_city", "target_city", "band", "calibration_ratio"]].to_string(index=False))

    print(f"\ncross-pair calibration_ratio: median={ci['calibration_ratio'].median():.3f}  "
          f"p25={ci['calibration_ratio'].quantile(0.25):.3f}  p75={ci['calibration_ratio'].quantile(0.75):.3f}")
    print(f"cross-pair nonzero_pll_mean: median={ci['nonzero_pll_mean'].median():.3f}")
    print(f"elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
