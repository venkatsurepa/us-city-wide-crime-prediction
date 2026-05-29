import os
"""Phase 3.5 D1 — build the per-r9-cell static feature table.

Inputs:
  data/us/covariates/kontur_population_r9.parquet       (Phase 3.2)
  data/us/boundaries/block_groups.parquet                (Phase 3.1)
  data/us/covariates/acs_5yr_2019_2023.parquet           (Phase 3.3)
  data/us/covariates/adi_2023_bg.parquet                 (Phase 3.4)
  outputs/phase31_boundary_straddle.json                 (Phase 3.1)

Methodology (committed in PHASE_STATE.md):
  D-1: r9-cell coverage is geometry-driven — cohort r9 cells = union of
       r9 cells whose centroid lies inside any cohort city's BG. Zero-
       event cells are first-class citizens.
  D-2: attribution = centroid-in-BG by default; for r9 cells whose
       centroid falls in one of the 34 boundary-straddle BGs (Phase
       3.1), area-weight covariates across all BGs the r9 hexagon
       overlaps.
  D-3: Kontur population is per-r9; no re-aggregation.
  D-4: ADI suppression propagates from parent BG; area-weighted
       attribution → 'partial_suppression' if any contributing BG is
       suppressed.

Output: data/us/r9_cells/features.parquet
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
from shapely.geometry import Polygon


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
KONTUR_R9 = ROOT / "data/us/covariates/kontur_population_r9.parquet"
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
ACS = ROOT / "data/us/covariates/acs_5yr_2019_2023.parquet"
ADI = ROOT / "data/us/covariates/adi_2023_bg.parquet"
STRADDLE_JSON = ROOT / "outputs/phase31_boundary_straddle.json"

OUT_PARQUET = ROOT / "data/us/r9_cells/features.parquet"


def _r9_polygon_wgs84(h3_cell: str) -> Polygon:
    boundary = h3.cell_to_boundary(h3_cell)  # list of (lat, lng) in v4
    # shapely takes (x, y) = (lng, lat)
    coords = [(lng, lat) for lat, lng in boundary]
    coords.append(coords[0])  # close ring
    return Polygon(coords)


def main():
    t0 = time.time()
    print("[D1] loading inputs...", flush=True)
    r9 = pd.read_parquet(KONTUR_R9)
    print(f"  Kontur r9 cells: {len(r9):,}")
    bg = gpd.read_parquet(BG_PARQUET)
    print(f"  TIGER 2023 BGs: {len(bg):,}")
    acs = pd.read_parquet(ACS)
    adi = pd.read_parquet(ADI)
    with open(STRADDLE_JSON) as f:
        straddle = json.load(f)
    straddle_geoids = {r["geoid"] for r in straddle}
    print(f"  ACS rows: {len(acs):,}  ADI rows: {len(adi):,}  straddle BGs: {len(straddle_geoids)}")

    # ── Step 1: r9 centroids → GeoDataFrame ──
    t1 = time.time()
    print("[D1] computing r9 centroids...", flush=True)
    cells = r9["h3_r9"].to_numpy()
    centroids = np.array([h3.cell_to_latlng(c) for c in cells], dtype=np.float64)
    r9_pts = gpd.GeoDataFrame(
        {
            "h3_r9": cells,
            "population": r9["population"].to_numpy(),
            "h3_r8": r9["h3_r8"].to_numpy(),
            "centroid_lat": centroids[:, 0],
            "centroid_lng": centroids[:, 1],
        },
        geometry=gpd.points_from_xy(centroids[:, 1], centroids[:, 0], crs="EPSG:4326"),
    )
    print(f"  done {time.time()-t1:.1f}s", flush=True)

    # ── Step 2: centroid-sjoin r9 → cohort BGs ──
    t1 = time.time()
    print("[D1] centroid sjoin → cohort BG parents...", flush=True)
    cohort_bg = bg[bg["city_id"].notna()][["geoid", "city_id", "geometry"]].copy().reset_index(drop=True)
    joined = gpd.sjoin(r9_pts, cohort_bg, how="left", predicate="within").drop(columns=["index_right"])
    matched = joined["geoid"].notna()
    print(f"  matched r9 (centroid in cohort BG): {matched.sum():,} / {len(joined):,}", flush=True)
    cohort_cells = joined[matched].copy().reset_index(drop=True)
    cohort_cells = cohort_cells.rename(columns={"geoid": "parent_geoid"})
    # default attribution
    cohort_cells["attribution_method"] = "centroid"
    print(f"  done {time.time()-t1:.1f}s", flush=True)

    # ── Step 3: identify cells whose parent BG is on the straddle list ──
    n_straddle_cells_total = int(cohort_cells["parent_geoid"].isin(straddle_geoids).sum())
    print(f"[D2] cells with straddle parent BG: {n_straddle_cells_total:,}", flush=True)

    # ── Step 4: build join lookups for ACS + ADI ──
    acs_lookup = acs.set_index("geoid")
    adi_lookup = adi.set_index("geoid")
    acs_cols = [
        "total_pop", "pct_nh_white", "pct_nh_black", "pct_nh_asian", "pct_hispanic",
        "pct_minority", "median_hh_income", "pct_below_poverty", "pct_bachelors_plus",
        "median_home_value",
    ]
    adi_cols = ["adi_natrank", "adi_staternk", "adi_suppression_flag"]

    # Initialize covariate cols on cohort_cells
    for c in acs_cols:
        cohort_cells[c] = pd.NA
    cohort_cells["adi_natrank"] = pd.NA
    cohort_cells["adi_staternk"] = pd.NA
    cohort_cells["adi_suppression_flag"] = pd.NA

    # ── Centroid-attribution branch (default) ──
    t1 = time.time()
    print("[D1] centroid-attribution branch...", flush=True)
    non_straddle = cohort_cells[~cohort_cells["parent_geoid"].isin(straddle_geoids)].index
    parent_acs = acs_lookup.reindex(cohort_cells.loc[non_straddle, "parent_geoid"])[acs_cols].reset_index(drop=True)
    parent_adi = adi_lookup.reindex(cohort_cells.loc[non_straddle, "parent_geoid"])[adi_cols].reset_index(drop=True)
    for col in acs_cols:
        cohort_cells.loc[non_straddle, col] = parent_acs[col].values
    for col in adi_cols:
        cohort_cells.loc[non_straddle, col] = parent_adi[col].values
    print(f"  centroid attribution applied to {len(non_straddle):,} cells in {time.time()-t1:.1f}s", flush=True)

    # ── Area-weighted branch (boundary-straddle parent BGs) ──
    t1 = time.time()
    print("[D2] area-weighted attribution for straddle cells...", flush=True)
    straddle_idx = cohort_cells[cohort_cells["parent_geoid"].isin(straddle_geoids)].index
    # We need ALL nearby BGs (not just cohort BGs) for the area-weighted overlay,
    # because a straddle cell may extend outside its assigned city's BG into a
    # different city/county's BG that has its own ACS/ADI row.
    # Use bg with full coverage (108,534 BGs), sindex-driven candidate selection.
    bg_full = bg[["geoid", "geometry"]].copy().reset_index(drop=True)
    bg_sindex = bg_full.sindex
    for idx in straddle_idx:
        h3_cell = cohort_cells.at[idx, "h3_r9"]
        hex_poly = _r9_polygon_wgs84(h3_cell)
        cand_idx = list(bg_sindex.intersection(hex_poly.bounds))
        cands = bg_full.iloc[cand_idx]
        # Compute intersection area; build area-weighted means
        overlapping = []
        for _, row in cands.iterrows():
            inter = hex_poly.intersection(row.geometry)
            if inter.is_empty or inter.area <= 0:
                continue
            overlapping.append((row["geoid"], float(inter.area)))
        if not overlapping:
            # fall back: keep centroid-attribution (parent_geoid stays as is, but covariates are nulls)
            # Try fall back to lookup by parent_geoid directly
            pg = cohort_cells.at[idx, "parent_geoid"]
            for col in acs_cols:
                v = acs_lookup.at[pg, col] if pg in acs_lookup.index else pd.NA
                cohort_cells.at[idx, col] = v
            for col in adi_cols:
                v = adi_lookup.at[pg, col] if pg in adi_lookup.index else pd.NA
                cohort_cells.at[idx, col] = v
            continue
        total_w = sum(w for _, w in overlapping)
        # area-weighted means for ACS numeric cols
        for col in acs_cols:
            num = 0.0
            denom = 0.0
            for geoid, w in overlapping:
                v = acs_lookup.at[geoid, col] if geoid in acs_lookup.index else None
                if pd.notna(v):
                    num += float(v) * w
                    denom += w
            cohort_cells.at[idx, col] = (num / denom) if denom > 0 else pd.NA
        # ADI numeric → area-weighted; flag → "partial_suppression" if any contributing is suppressed
        adi_nat_num = 0.0
        adi_nat_denom = 0.0
        adi_state_num = 0.0
        adi_state_denom = 0.0
        any_suppressed = False
        contributing_geoids_with_suppression = []
        for geoid, w in overlapping:
            if geoid not in adi_lookup.index:
                continue
            row = adi_lookup.loc[geoid]
            nat = row["adi_natrank"]
            st = row["adi_staternk"]
            flag = row["adi_suppression_flag"]
            if pd.notna(flag):
                any_suppressed = True
                contributing_geoids_with_suppression.append((geoid, str(flag)))
                continue
            if pd.notna(nat):
                adi_nat_num += float(nat) * w
                adi_nat_denom += w
            if pd.notna(st):
                adi_state_num += float(st) * w
                adi_state_denom += w
        cohort_cells.at[idx, "adi_natrank"] = (adi_nat_num / adi_nat_denom) if adi_nat_denom > 0 else pd.NA
        cohort_cells.at[idx, "adi_staternk"] = (adi_state_num / adi_state_denom) if adi_state_denom > 0 else pd.NA
        cohort_cells.at[idx, "adi_suppression_flag"] = "partial_suppression" if any_suppressed else pd.NA
        # update parent_geoid to the BG with max intersection area (canonical "parent" for indexing)
        canon_parent, _ = max(overlapping, key=lambda x: x[1])
        cohort_cells.at[idx, "parent_geoid"] = canon_parent
        cohort_cells.at[idx, "attribution_method"] = "area_weighted"
    print(f"  done {time.time()-t1:.1f}s", flush=True)

    # Round area-weighted percentages back to 2 decimals (cosmetic; preserves provenance)
    for col in ["pct_nh_white", "pct_nh_black", "pct_nh_asian", "pct_hispanic", "pct_minority",
                "pct_below_poverty", "pct_bachelors_plus"]:
        cohort_cells[col] = pd.to_numeric(cohort_cells[col], errors="coerce").round(2)

    # Reorder + slim columns
    cohort_cells = cohort_cells.rename(columns={
        "total_pop": "total_pop_bg",
        "population": "population",  # Kontur per-r9
    })
    out_cols = [
        "h3_r9", "h3_r8", "city_id", "parent_geoid",
        "population",
        "total_pop_bg",
        "pct_nh_white", "pct_nh_black", "pct_nh_asian", "pct_hispanic", "pct_minority",
        "median_hh_income", "pct_below_poverty", "pct_bachelors_plus", "median_home_value",
        "adi_natrank", "adi_staternk", "adi_suppression_flag",
        "attribution_method",
    ]
    out = cohort_cells[out_cols].copy()
    # Coerce dtypes:
    out["adi_natrank"] = pd.to_numeric(out["adi_natrank"], errors="coerce")
    out["adi_staternk"] = pd.to_numeric(out["adi_staternk"], errors="coerce")
    out["population"] = out["population"].astype("int64")
    out["total_pop_bg"] = pd.to_numeric(out["total_pop_bg"], errors="coerce").round().astype("Int64")
    out["median_hh_income"] = pd.to_numeric(out["median_hh_income"], errors="coerce")
    out["median_home_value"] = pd.to_numeric(out["median_home_value"], errors="coerce")

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_PARQUET, index=False)
    sz = OUT_PARQUET.stat().st_size
    print(f"\n[D1] wrote {OUT_PARQUET} ({sz/1024:.1f} KB, {len(out):,} rows)")
    print(f"  attribution_method counts:")
    print(out["attribution_method"].value_counts().to_dict())
    print(f"  ADI suppression breakdown (post-propagation):")
    print(out["adi_suppression_flag"].value_counts(dropna=False).to_dict())
    print(f"  per-city cell counts:")
    print(out.groupby("city_id").size().sort_values(ascending=False).to_string())
    print(f"\n[D1] total elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
