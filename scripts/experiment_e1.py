import os
"""Experiment E1 — per-band feature-importance breakdown.

Read-only: extract gain importance from trained v15f models, group by
the §4.4 6-category taxonomy, pool per band + per cluster, test the §7.2
mechanism-2 hypothesis (property bands rely more on density + SES than
violent bands).

Outputs:
  outputs/experiment_e1_per_city_band_importance.parquet
  outputs/experiment_e1_per_band_cohort.parquet
  outputs/experiment_e1_cluster_comparison.parquet
  outputs/experiment_e1_summary.json
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
OUT = ROOT / "outputs"
P51_RUN = OUT / "phase51_smoke_test_run/v15f_runs"
P52_RUN = OUT / "phase52_full_cohort_run/v15f_runs"
SEEDS = [1, 2, 3, 4, 5]
N_BOOT = 1000

CITY_RUN = {"bos": P51_RUN}
for c in ["sea", "min", "den", "dc", "sfo", "san", "dal", "det", "phi", "chi", "nyc"]:
    CITY_RUN[c] = P52_RUN
CITIES = list(CITY_RUN.keys())

# D1: feature → group taxonomy (all 20 v15f features)
FEATURE_GROUP = {
    "lag_1": "Temporal", "lag_3": "Temporal", "lag_6": "Temporal",
    "rm_2": "Temporal", "rm_4": "Temporal", "rm_6": "Temporal", "rm_12": "Temporal",
    "quarter": "Temporal", "trend_slope_6": "Temporal",
    "log_pop_kontur": "Density",
    "other_types_sum_1t": "Cross-type", "other_types_sum_rm_4": "Cross-type",
    "type_rank_in_cell": "Cross-type",
    "pct_nh_black": "Fairness+SES", "pct_hispanic": "Fairness+SES",
    "pct_nh_asian": "Fairness+SES", "adi_natrank": "Fairness+SES",
    "median_hh_income": "Fairness+SES",
    "adi_suppressed_int": "ADI-suppression-flag",
    "nb_sum_1t": "Spatial",
}
GROUPS = ["Temporal", "Density", "Cross-type", "Fairness+SES", "Spatial", "ADI-suppression-flag"]

PROPERTY = ["burglary", "motor_vehicle_theft", "property_destruction_vandalism", "larceny_theft"]
VIOLENT = ["homicide", "sexual_assault", "robbery", "aggravated_assault", "simple_assault"]
OTHER = ["drug_weapon_public_order", "arson"]
CLUSTER_OF = {**{b: "Property" for b in PROPERTY}, **{b: "Violent" for b in VIOLENT}, **{b: "Other" for b in OTHER}}


def trained_bands(city: str) -> list[str]:
    md = CITY_RUN[city] / "seed_1" / city / "lgb_models"
    return sorted(p.stem for p in md.glob("*.txt")) if md.exists() else []


def model_group_pcts(city: str, band: str, seed: int) -> tuple[dict, float] | None:
    mp = CITY_RUN[city] / f"seed_{seed}" / city / "lgb_models" / f"{band}.txt"
    if not mp.exists():
        return None
    booster = lgb.Booster(model_file=str(mp))
    names = booster.feature_name()
    gains = booster.feature_importance(importance_type="gain")
    grp_gain = defaultdict(float)
    for n, g in zip(names, gains):
        grp_gain[FEATURE_GROUP[n]] += float(g)
    total = sum(grp_gain.values())
    pcts = {g: (grp_gain.get(g, 0.0) / total * 100 if total > 0 else 0.0) for g in GROUPS}
    return pcts, total


def boot_ci(vals: list[float], seed: int = 0) -> tuple[float, float, float]:
    arr = np.array(vals, dtype=float)
    if len(arr) == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = np.array([rng.choice(arr, size=len(arr), replace=True).mean() for _ in range(N_BOOT)])
    return float(arr.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main():
    # ── unmapped feature check (stop #2) ──
    sample = lgb.Booster(model_file=str(CITY_RUN["nyc"] / "seed_1/nyc/lgb_models/larceny_theft.txt"))
    unmapped = [n for n in sample.feature_name() if n not in FEATURE_GROUP]
    assert not unmapped, f"STOP #2: unmapped features {unmapped}"
    print(f"D1: all {len(sample.feature_name())} features mapped to {len(GROUPS)} groups; no gaps.")

    # ── D2: per-(city, band, seed) → per-(city, band) with bootstrap ──
    pcb_rows = []
    seed_ctr = 0
    # store per (city,band): {group: [5 seed pcts]}, [5 totals]
    cb_data = {}
    for city in CITIES:
        for band in trained_bands(city):
            group_vals = defaultdict(list)
            totals = []
            for seed in SEEDS:
                res = model_group_pcts(city, band, seed)
                if res is None:
                    continue
                pcts, total = res
                for g in GROUPS:
                    group_vals[g].append(pcts[g])
                totals.append(total)
            cb_data[(city, band)] = (group_vals, totals)
            for g in GROUPS:
                pt, lo, hi = boot_ci(group_vals[g], seed=seed_ctr)
                seed_ctr += 1
                pcb_rows.append({
                    "city_id": city, "band": band, "feature_group": g,
                    "importance_pct_point": pt, "importance_pct_ci_lo": lo,
                    "importance_pct_ci_hi": hi, "n_seeds": len(group_vals[g]),
                    "total_gain_mean": float(np.mean(totals)) if totals else 0.0,
                })
    pcb = pd.DataFrame(pcb_rows)
    pcb.to_parquet(OUT / "experiment_e1_per_city_band_importance.parquet", index=False)
    print(f"D2: wrote per_city_band_importance.parquet ({len(pcb)} rows = {pcb.groupby(['city_id','band']).ngroups} cells × {len(GROUPS)} groups)")

    # ── D3: cohort-pool per band (total-gain-weighted across cities) ──
    band_rows = []
    bands_all = sorted({b for (_, b) in cb_data.keys()})
    for band in bands_all:
        cities_b = [c for (c, b2) in cb_data.keys() if b2 == band]
        for g in GROUPS:
            # Weight each city's seed-mean pct by that city's mean total gain
            weighted_vals = []
            weights = []
            pooled_seed_pcts = []  # for bootstrap: pool all (city,seed) pcts weighted
            for c in cities_b:
                gv, totals = cb_data[(c, band)]
                city_mean_pct = float(np.mean(gv[g]))
                city_weight = float(np.mean(totals))
                weighted_vals.append(city_mean_pct * city_weight)
                weights.append(city_weight)
            point = sum(weighted_vals) / sum(weights) if sum(weights) > 0 else float("nan")
            # Bootstrap: resample cities (with their weights) 1000x
            rng = np.random.default_rng(hash((band, g)) % (2**32))
            city_pcts = np.array([float(np.mean(cb_data[(c, band)][0][g])) for c in cities_b])
            city_wts = np.array([float(np.mean(cb_data[(c, band)][1])) for c in cities_b])
            if len(cities_b) >= 2:
                boots = []
                for _ in range(N_BOOT):
                    idx = rng.integers(0, len(cities_b), size=len(cities_b))
                    w = city_wts[idx]
                    boots.append((city_pcts[idx] * w).sum() / w.sum() if w.sum() > 0 else np.nan)
                lo, hi = float(np.nanpercentile(boots, 2.5)), float(np.nanpercentile(boots, 97.5))
            else:
                lo = hi = point
            band_rows.append({
                "band": band, "feature_group": g, "importance_pct_point": point,
                "importance_pct_ci_lo": lo, "importance_pct_ci_hi": hi,
                "n_cities_contributing": len(cities_b),
            })
    perband = pd.DataFrame(band_rows)
    perband.to_parquet(OUT / "experiment_e1_per_band_cohort.parquet", index=False)
    # Stop #3: per-band sums ~100%
    sums = perband.groupby("band")["importance_pct_point"].sum()
    print(f"D3: wrote per_band_cohort.parquet ({len(perband)} rows). Per-band sum range [{sums.min():.2f}, {sums.max():.2f}]%")
    assert (sums - 100).abs().max() < 1.0, f"STOP #3: per-band sums off 100%: {sums.to_dict()}"

    # ── D4: cluster comparison ──
    clu_rows = []
    for cluster, bands in [("Property", PROPERTY), ("Violent", VIOLENT), ("Other", OTHER)]:
        bands_present = [b for b in bands if b in bands_all]
        for g in GROUPS:
            band_pts = perband[(perband["band"].isin(bands_present)) & (perband["feature_group"] == g)]["importance_pct_point"].values
            if len(band_pts) == 0:
                continue
            point = float(np.mean(band_pts))
            # Bootstrap over bands in cluster
            rng = np.random.default_rng(hash((cluster, g)) % (2**32))
            if len(band_pts) >= 2:
                boots = [rng.choice(band_pts, size=len(band_pts), replace=True).mean() for _ in range(N_BOOT)]
                lo, hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
            else:
                lo = hi = point
            clu_rows.append({
                "cluster": cluster, "feature_group": g, "importance_pct_point": point,
                "importance_pct_ci_lo": lo, "importance_pct_ci_hi": hi,
                "n_bands_in_cluster": len(bands_present),
            })
    cluster = pd.DataFrame(clu_rows)
    cluster.to_parquet(OUT / "experiment_e1_cluster_comparison.parquet", index=False)
    print(f"D4: wrote cluster_comparison.parquet ({len(cluster)} rows)")

    # ── Mechanism verdict ──
    def cval(clu, grp, col):
        r = cluster[(cluster["cluster"] == clu) & (cluster["feature_group"] == grp)]
        return float(r[col].iloc[0]) if len(r) else float("nan")

    prop_dens, prop_dens_lo, prop_dens_hi = cval("Property", "Density", "importance_pct_point"), cval("Property", "Density", "importance_pct_ci_lo"), cval("Property", "Density", "importance_pct_ci_hi")
    viol_dens, viol_dens_lo, viol_dens_hi = cval("Violent", "Density", "importance_pct_point"), cval("Violent", "Density", "importance_pct_ci_lo"), cval("Violent", "Density", "importance_pct_ci_hi")
    prop_ses, prop_ses_lo, prop_ses_hi = cval("Property", "Fairness+SES", "importance_pct_point"), cval("Property", "Fairness+SES", "importance_pct_ci_lo"), cval("Property", "Fairness+SES", "importance_pct_ci_hi")
    viol_ses, viol_ses_lo, viol_ses_hi = cval("Violent", "Fairness+SES", "importance_pct_point"), cval("Violent", "Fairness+SES", "importance_pct_ci_lo"), cval("Violent", "Fairness+SES", "importance_pct_ci_hi")

    dens_higher = prop_dens > viol_dens
    dens_ci_disjoint = prop_dens_lo > viol_dens_hi or viol_dens_lo > prop_dens_hi
    ses_higher = prop_ses > viol_ses
    ses_ci_disjoint = prop_ses_lo > viol_ses_hi or viol_ses_lo > prop_ses_hi

    dens_support = dens_higher and dens_ci_disjoint
    ses_support = ses_higher and ses_ci_disjoint
    if dens_support and ses_support:
        verdict = "SUPPORTED"
    elif dens_higher and ses_higher:
        verdict = "PARTIALLY SUPPORTED (both directional, CI overlap on >=1)"
    elif dens_higher or ses_higher:
        verdict = "PARTIALLY SUPPORTED (one criterion directional)"
    else:
        verdict = "NOT SUPPORTED"

    print(f"\n=== MECHANISM 2 VERDICT: {verdict} ===")
    print(f"  Density:      Property {prop_dens:.2f}% [{prop_dens_lo:.2f},{prop_dens_hi:.2f}] vs Violent {viol_dens:.2f}% [{viol_dens_lo:.2f},{viol_dens_hi:.2f}]  (higher={dens_higher}, CI-disjoint={dens_ci_disjoint})")
    print(f"  Fairness+SES: Property {prop_ses:.2f}% [{prop_ses_lo:.2f},{prop_ses_hi:.2f}] vs Violent {viol_ses:.2f}% [{viol_ses_lo:.2f},{viol_ses_hi:.2f}]  (higher={ses_higher}, CI-disjoint={ses_ci_disjoint})")

    # ── §4.4 cohort consistency check (stop #4) ──
    # Cohort-wide = total-gain-weighted across ALL (city, band)
    all_group_gain = defaultdict(float)
    grand_total = 0.0
    for (c, b), (gv, totals) in cb_data.items():
        mt = float(np.mean(totals))
        for g in GROUPS:
            all_group_gain[g] += float(np.mean(gv[g])) / 100 * mt
        grand_total += mt
    cohort_pct = {g: all_group_gain[g] / grand_total * 100 for g in GROUPS}
    ref_44 = {"Temporal": 48.6, "Density": 26.9, "Cross-type": 15.0, "Fairness+SES": 7.2, "Spatial": 1.6, "ADI-suppression-flag": 0.13}
    print("\n§4.4 consistency check (E1 cohort-pooled vs paper §4.4):")
    max_dev = 0.0
    for g in GROUPS:
        dev = abs(cohort_pct[g] - ref_44[g])
        max_dev = max(max_dev, dev)
        print(f"  {g:22} E1={cohort_pct[g]:6.2f}%  §4.4={ref_44[g]:6.2f}%  dev={dev:.2f}")
    print(f"  max deviation: {max_dev:.2f}pp")

    summary = {
        "verdict": verdict,
        "density": {"property": prop_dens, "property_ci": [prop_dens_lo, prop_dens_hi],
                     "violent": viol_dens, "violent_ci": [viol_dens_lo, viol_dens_hi],
                     "higher": dens_higher, "ci_disjoint": dens_ci_disjoint},
        "fairness_ses": {"property": prop_ses, "property_ci": [prop_ses_lo, prop_ses_hi],
                          "violent": viol_ses, "violent_ci": [viol_ses_lo, viol_ses_hi],
                          "higher": ses_higher, "ci_disjoint": ses_ci_disjoint},
        "cohort_pct_e1": cohort_pct,
        "cohort_pct_ref_44": ref_44,
        "max_deviation_pp": max_dev,
        "feature_group_map": FEATURE_GROUP,
    }
    (OUT / "experiment_e1_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nwrote experiment_e1_summary.json")


if __name__ == "__main__":
    main()
