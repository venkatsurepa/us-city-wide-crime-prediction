import os
"""Phase 3.2 D4 — per-city coverage check.

For each cohort city, count r9 cells whose centroid lies inside any of the
city's assigned block groups (the cohort-internal area). Sum their
populations. Compare to a 2023 Census city estimate.

Output: outputs/phase32_kontur_per_city_coverage.json
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from shapely.geometry import Point


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
KONTUR_R9 = ROOT / "data/us/covariates/kontur_population_r9.parquet"
OUT_JSON = ROOT / "outputs/phase32_kontur_per_city_coverage.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]

# 2023 ACS 5-year (B01003 total population) city-proper / cohort-jurisdiction
# reference values. Sources: Census Bureau ACS 2019-2023 5-year estimates;
# DC = whole-district; DEN/SFO = consolidated city-county; DAL = multi-county
# cohort scope per Phase 3.1 BG assignment.
# Values are deliberately conservative round figures — Kontur is gridded
# estimation with ~20% expected deviation, so we use ±0.6 / ±1.4 ratio gate.
CENSUS_2023 = {
    "BOS": 650_700,   # Boston city
    "SEA": 749_300,   # Seattle city
    "MIN": 425_100,   # Minneapolis city
    "DEN": 716_600,   # Denver County (consolidated)
    "CHI": 2_664_500, # Chicago city
    "DC":  678_900,   # District of Columbia (whole district)
    "SFO": 808_400,   # San Francisco County (consolidated)
    "PHI": 1_550_500, # Philadelphia city
    "DET": 633_200,   # Detroit city
    "NYC": 8_258_000, # New York City
    "DAL": 1_302_900, # Dallas city (multi-county cohort scope)
    "SAN": 1_388_300, # San Diego city
}


def main():
    print(f"[D4] loading r9 parquet + cohort BGs...", flush=True)
    r9 = pd.read_parquet(KONTUR_R9)
    bg = gpd.read_parquet(BG_PARQUET)
    cohort_bg = bg[bg["city_id"].isin(COHORT)].copy().reset_index(drop=True)
    print(f"[D4]   r9 rows={len(r9):,}  cohort BGs={len(cohort_bg):,}", flush=True)

    # Compute r9 centroids (lat/lng) for spatial-join against BG polygons.
    print(f"[D4] computing r9 centroids...", flush=True)
    cells = r9["h3_r9"].to_numpy()
    centroids = np.array([h3.cell_to_latlng(c) for c in cells], dtype=np.float64)
    r9_pts = gpd.GeoDataFrame(
        {
            "h3_r9": cells,
            "population": r9["population"].to_numpy(),
        },
        geometry=gpd.points_from_xy(centroids[:, 1], centroids[:, 0], crs="EPSG:4326"),
    )
    print(f"[D4]   built {len(r9_pts):,} centroid points", flush=True)

    # Spatial join: r9 centroid in BG polygon → tag with BG's city_id
    print(f"[D4] sjoin r9 centroids → cohort BG polygons...", flush=True)
    joined = gpd.sjoin(
        r9_pts,
        cohort_bg[["city_id", "geometry"]],
        how="left",
        predicate="within",
    )
    # Some centroids may be in zero BGs (water, edge cases); drop them for city totals
    matched = joined[joined["city_id"].notna()].copy()
    unmatched_n = len(joined) - len(matched)
    print(f"[D4]   matched={len(matched):,}  unmatched-to-cohort-BGs={unmatched_n:,}", flush=True)

    per_city = (
        matched.groupby("city_id")
        .agg(r9_cells=("h3_r9", "count"), kontur_pop=("population", "sum"))
        .reset_index()
    )
    per_city["kontur_pop"] = per_city["kontur_pop"].astype(int)
    per_city["census_2023"] = per_city["city_id"].map(CENSUS_2023)
    per_city["ratio"] = per_city["kontur_pop"] / per_city["census_2023"]
    per_city["in_band_0.6_1.4"] = per_city["ratio"].between(0.6, 1.4)
    # Preserve cohort order
    per_city["_ord"] = per_city["city_id"].apply(lambda c: COHORT.index(c))
    per_city = per_city.sort_values("_ord").drop(columns="_ord").reset_index(drop=True)

    print()
    print(per_city.to_string(index=False))
    print()
    print(f"[D4]   in-band cities: {per_city['in_band_0.6_1.4'].sum()}/12")

    # Save
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    out = {
        "rows": per_city.to_dict(orient="records"),
        "unmatched_r9_centroids": int(unmatched_n),
        "in_band_count": int(per_city["in_band_0.6_1.4"].sum()),
    }
    with open(OUT_JSON, "w") as f:
        json.dump(out, f, indent=2)
    print(f"[D4] wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
