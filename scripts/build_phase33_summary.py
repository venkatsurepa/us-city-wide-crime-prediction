import os
"""Phase 3.3 D5 — per-city ACS demographic summary for validation report.

Computes population-weighted means (race/ethnicity/poverty/education) and
population-weighted medians (income, home value) per cohort city; also
emits raw per-state BG-count audit and Kontur cross-check.

Outputs: outputs/phase33_acs_per_city_summary.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
ACS = ROOT / "data/us/covariates/acs_5yr_2019_2023.parquet"
KONTUR_R9 = ROOT / "data/us/covariates/kontur_population_r9.parquet"
BG = ROOT / "data/us/boundaries/block_groups.parquet"
OUT_JSON = ROOT / "outputs/phase33_acs_per_city_summary.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]


def weighted_mean(values: pd.Series, weights: pd.Series) -> float:
    """Population-weighted mean, ignoring rows where values or weights are NaN/0."""
    mask = values.notna() & weights.notna() & (weights > 0)
    if mask.sum() == 0:
        return float("nan")
    v = values[mask].astype(float)
    w = weights[mask].astype(float)
    return float((v * w).sum() / w.sum())


def weighted_median(values: pd.Series, weights: pd.Series) -> float:
    mask = values.notna() & weights.notna() & (weights > 0)
    if mask.sum() == 0:
        return float("nan")
    v = values[mask].astype(float).to_numpy()
    w = weights[mask].astype(float).to_numpy()
    order = np.argsort(v)
    v_sorted = v[order]
    w_sorted = w[order]
    cum = np.cumsum(w_sorted)
    cutoff = cum[-1] / 2.0
    idx = np.searchsorted(cum, cutoff)
    return float(v_sorted[min(idx, len(v_sorted) - 1)])


def main():
    acs = pd.read_parquet(ACS)
    print(f"ACS rows: {len(acs):,}")

    # Per-state BG-count audit
    bg = gpd.read_parquet(BG)[["geoid", "state_fips", "city_id"]]
    bg_per_state = bg.groupby("state_fips").size().rename("tiger_bg").reset_index()
    acs_state = acs.assign(state_fips=acs["geoid"].str[:2])
    acs_per_state = (
        acs_state[acs_state["vintage"].notna()]
        .groupby("state_fips")
        .size()
        .rename("acs_bg")
        .reset_index()
    )
    state_audit = bg_per_state.merge(acs_per_state, on="state_fips", how="left")
    state_audit["acs_bg"] = state_audit["acs_bg"].fillna(0).astype(int)
    state_audit["delta"] = state_audit["tiger_bg"] - state_audit["acs_bg"]
    state_audit["pct_delta"] = (state_audit["delta"] / state_audit["tiger_bg"] * 100).round(3)
    print()
    print("Per-state BG-count audit (TIGER 2023 vs ACS 2019-2023):")
    print(state_audit.to_string(index=False))

    # Per-cohort-city summary
    cohort = acs[acs["city_id"].isin(COHORT) & acs["vintage"].notna()].copy()
    cohort["total_pop_f"] = cohort["total_pop"].astype("Float64")

    rows = []
    for city in COHORT:
        sub = cohort[cohort["city_id"] == city]
        if len(sub) == 0:
            continue
        w = sub["total_pop_f"]
        row = {
            "city_id": city,
            "bg_count": int(len(sub)),
            "total_pop": int(sub["total_pop"].fillna(0).sum()),
            "pct_nh_white_wmean": round(weighted_mean(sub["pct_nh_white"], w), 2),
            "pct_nh_black_wmean": round(weighted_mean(sub["pct_nh_black"], w), 2),
            "pct_nh_asian_wmean": round(weighted_mean(sub["pct_nh_asian"], w), 2),
            "pct_hispanic_wmean": round(weighted_mean(sub["pct_hispanic"], w), 2),
            "pct_minority_wmean": round(weighted_mean(sub["pct_minority"], w), 2),
            "pct_below_poverty_wmean": round(weighted_mean(sub["pct_below_poverty"], w), 2),
            "pct_bachelors_plus_wmean": round(weighted_mean(sub["pct_bachelors_plus"], w), 2),
            "median_hh_income_wmedian": int(weighted_median(sub["median_hh_income"], w))
            if not np.isnan(weighted_median(sub["median_hh_income"], w))
            else None,
            "median_home_value_wmedian": int(weighted_median(sub["median_home_value"], w))
            if not np.isnan(weighted_median(sub["median_home_value"], w))
            else None,
            "bg_zero_pop": int(sub["population_zero"].sum()),
            "bg_null_median_income": int(sub["median_hh_income"].isna().sum()),
            "bg_null_home_value": int(sub["median_home_value"].isna().sum()),
            "bg_null_poverty": int(sub["pct_below_poverty"].isna().sum()),
            "bg_null_edu": int(sub["pct_bachelors_plus"].isna().sum()),
        }
        rows.append(row)
    per_city = pd.DataFrame(rows)
    print()
    print("Per-city cohort summary (population-weighted means/medians):")
    short_cols = [
        "city_id", "bg_count", "total_pop",
        "pct_nh_white_wmean", "pct_nh_black_wmean", "pct_nh_asian_wmean", "pct_hispanic_wmean",
        "pct_below_poverty_wmean", "pct_bachelors_plus_wmean",
        "median_hh_income_wmedian", "median_home_value_wmedian",
    ]
    print(per_city[short_cols].to_string(index=False))

    # Kontur cross-check: per-city Kontur cohort pop vs ACS cohort pop
    r9 = pd.read_parquet(KONTUR_R9)
    import h3
    cells = r9["h3_r9"].to_numpy()
    centroids = np.array([h3.cell_to_latlng(c) for c in cells], dtype=np.float64)
    r9_pts = gpd.GeoDataFrame(
        {"h3_r9": cells, "population": r9["population"].to_numpy()},
        geometry=gpd.points_from_xy(centroids[:, 1], centroids[:, 0], crs="EPSG:4326"),
    )
    bg_full = gpd.read_parquet(BG)
    cohort_bg = bg_full[bg_full["city_id"].isin(COHORT)][["city_id", "geometry"]]
    joined = gpd.sjoin(r9_pts, cohort_bg, how="left", predicate="within")
    matched = joined[joined["city_id"].notna()]
    kontur_per_city = (
        matched.groupby("city_id")["population"].sum().rename("kontur_pop").reset_index()
    )
    per_city = per_city.merge(kontur_per_city, on="city_id", how="left")
    per_city["acs_kontur_ratio"] = (per_city["total_pop"] / per_city["kontur_pop"]).round(3)

    print()
    print("ACS vs Kontur sanity (per cohort city):")
    print(
        per_city[["city_id", "bg_count", "total_pop", "kontur_pop", "acs_kontur_ratio"]].to_string(
            index=False
        )
    )

    # Stop-condition checks
    print()
    in_band = per_city["acs_kontur_ratio"].between(0.75, 1.25)
    print(f"ACS/Kontur ratio in [0.75, 1.25]: {int(in_band.sum())}/12")
    if (~in_band).any():
        print("  out-of-band:", per_city[~in_band]["city_id"].tolist())

    # Null-variable check (stop-condition #4: >20% nulls on total_pop → escalate)
    print()
    nulls_summary = []
    for city in COHORT:
        sub = acs[acs["city_id"] == city]
        n = len(sub)
        n_null_pop = int(sub["total_pop"].isna().sum())
        nulls_summary.append({"city_id": city, "bgs": n, "null_total_pop": n_null_pop, "pct": round(n_null_pop / n * 100, 2) if n else 0})
    print("null total_pop per cohort city:")
    print(pd.DataFrame(nulls_summary).to_string(index=False))

    out = {
        "per_state": state_audit.to_dict(orient="records"),
        "per_city": per_city.to_dict(orient="records"),
        "null_total_pop_per_city": nulls_summary,
        "acs_kontur_in_band": int(in_band.sum()),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(f"\nwrote {OUT_JSON}")


if __name__ == "__main__":
    main()
