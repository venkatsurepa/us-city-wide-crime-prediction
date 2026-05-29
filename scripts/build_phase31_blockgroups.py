import os
"""Phase 3.1 D3+D4: Build unified block-group parquet and validation report.

For each of the 11 cohort state/district FIPS:
  1. Load TIGER 2023 block-group shapefile (EPSG:4269).
  2. Validate geometries (drop null/empty; repair invalid with make_valid).
  3. Project to EPSG:5070 (Albers Equal Area, CONUS) for centroid + area math.
  4. Load TIGER 2023 PLACE shapefile, filter to cohort city's place_fips
     (DC = entire district, no place filter).
  5. Spatial assignment: BG centroid (computed in 5070) within cohort city's
     PLACE polygon -> city_id = that city. Otherwise city_id = null.
  6. Boundary-straddle audit: for each cohort BG, area_in_city / total_area;
     flag BGs with <60% area inside the assigned city's PLACE.

Output:
  data/us/boundaries/block_groups.parquet  (WGS84 GeoParquet)
  outputs/phase31_tiger_validation.md      (report)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import make_valid
from shapely.geometry.base import BaseGeometry

ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RAW_BG = ROOT / "data/us/boundaries/raw/tiger_bg"
RAW_PLACE = ROOT / "data/us/boundaries/raw/tiger_place"
OUT_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
OUT_REPORT = ROOT / "outputs/phase31_tiger_validation.md"

# Cohort city -> (state_fips, place_fips). place_fips=None means use entire state (DC).
STATE_TO_CITIES: dict[str, list[tuple[str, str | None]]] = {
    "25": [("BOS", "07000")],
    "53": [("SEA", "63000")],
    "27": [("MIN", "43000")],
    "08": [("DEN", "20000")],
    "17": [("CHI", "14000")],
    "11": [("DC",  None)],
    "06": [("SFO", "67000"), ("SAN", "66000")],
    "42": [("PHI", "60000")],
    "26": [("DET", "22000")],
    "36": [("NYC", "51000")],
    "48": [("DAL", "19000")],
}

STATE_NAMES = {
    "25": "Massachusetts", "53": "Washington", "27": "Minnesota",
    "08": "Colorado", "17": "Illinois", "11": "DC",
    "06": "California", "42": "Pennsylvania", "26": "Michigan",
    "36": "New York", "48": "Texas",
}

# Approximate per-city BG counts for sanity (from prompt).
EXPECTED_CITY_BG = {
    "BOS": 580, "SEA": 520, "MIN": 290, "DEN": 470, "CHI": 2200,
    "DC": 450, "SFO": 580, "PHI": 1300, "DET": 770, "NYC": 6500,
    "DAL": 1030, "SAN": 640,
}

CONUS_EQ_AREA = 5070  # Albers, NAD83
WGS84 = 4326


def repair_geom(g: BaseGeometry | None) -> BaseGeometry | None:
    if g is None or g.is_empty:
        return None
    if g.is_valid:
        return g
    repaired = make_valid(g)
    if repaired is None or repaired.is_empty:
        return None
    return repaired


def load_state(fips: str) -> tuple[gpd.GeoDataFrame, dict]:
    """Load + validate one state's block-group shapefile. Return (gdf_4326, audit)."""
    bg_zip = RAW_BG / f"tl_2023_{fips}_bg.zip"
    gdf = gpd.read_file(f"zip://{bg_zip.resolve()}!tl_2023_{fips}_bg.shp",
                        engine="pyogrio")
    n_raw = len(gdf)

    null_geom = gdf.geometry.isna().sum() + gdf.geometry.is_empty.sum()
    invalid_pre = (~gdf.geometry.is_valid & ~gdf.geometry.is_empty).sum()

    gdf["geometry"] = gdf.geometry.apply(repair_geom)
    gdf = gdf[gdf.geometry.notna()].copy()
    gdf = gdf[~gdf.geometry.is_empty].copy()

    invalid_post = (~gdf.geometry.is_valid).sum()
    n_dropped = n_raw - len(gdf)

    if gdf.crs is None:
        raise RuntimeError(f"FIPS {fips}: BG file has no CRS")
    # Reproject to 4326 for the canonical output
    gdf_4326 = gdf.to_crs(WGS84) if gdf.crs.to_epsg() != WGS84 else gdf

    audit = {
        "state_fips": fips,
        "state_name": STATE_NAMES[fips],
        "rows_raw": int(n_raw),
        "rows_final": int(len(gdf_4326)),
        "null_or_empty_geom": int(null_geom),
        "invalid_geom_pre_repair": int(invalid_pre),
        "invalid_geom_post_repair": int(invalid_post),
        "rows_dropped": int(n_dropped),
    }
    return gdf_4326, audit


def load_place_polygon(fips: str, place_fips: str | None) -> BaseGeometry:
    """Return cohort city's PLACE polygon in EPSG:4326. If place_fips is None
    (DC case), return the union of all PLACE polygons (=whole district)."""
    place_zip = RAW_PLACE / f"tl_2023_{fips}_place.zip"
    gdf = gpd.read_file(f"zip://{place_zip.resolve()}!tl_2023_{fips}_place.shp",
                        engine="pyogrio")
    gdf["geometry"] = gdf.geometry.apply(repair_geom)
    gdf = gdf[gdf.geometry.notna()].copy()
    gdf_4326 = gdf.to_crs(WGS84) if gdf.crs.to_epsg() != WGS84 else gdf
    if place_fips is None:
        # DC: full district. union all rows (there is one Washington row, but
        # be defensive in case TIGER changes structure).
        return gdf_4326.geometry.union_all()
    matched = gdf_4326[gdf_4326["PLACEFP"] == place_fips]
    if len(matched) == 0:
        raise RuntimeError(
            f"FIPS {fips}: place_fips {place_fips} not found in PLACE "
            f"shapefile. Available codes: "
            f"{sorted(gdf_4326['PLACEFP'].unique())[:20]}...")
    return matched.geometry.union_all()


def assign_cities() -> tuple[gpd.GeoDataFrame, list[dict], list[dict], list[dict]]:
    per_state_audits: list[dict] = []
    per_city_audits: list[dict] = []
    ambiguity_records: list[dict] = []

    state_gdfs: list[gpd.GeoDataFrame] = []

    for fips in STATE_TO_CITIES:
        print(f"\n--- FIPS {fips} ({STATE_NAMES[fips]}) ---")
        t0 = time.time()
        gdf, audit = load_state(fips)
        print(f"  loaded {audit['rows_raw']} BG rows "
              f"(dropped {audit['rows_dropped']}, "
              f"invalid pre-repair {audit['invalid_geom_pre_repair']})")

        # Project to equal-area for centroid + area math
        gdf_5070 = gdf.to_crs(CONUS_EQ_AREA)
        gdf_5070["_centroid"] = gdf_5070.geometry.centroid
        gdf_5070["_area_m2"] = gdf_5070.geometry.area

        # Resolve place polygons for each cohort city in this state
        place_geoms_5070: dict[str, BaseGeometry] = {}
        for city_id, place_fips in STATE_TO_CITIES[fips]:
            geom_4326 = load_place_polygon(fips, place_fips)
            geom_5070 = gpd.GeoSeries([geom_4326], crs=WGS84).to_crs(CONUS_EQ_AREA).iloc[0]
            place_geoms_5070[city_id] = geom_5070
            label = "WHOLE_DISTRICT" if place_fips is None else place_fips
            print(f"  PLACE {city_id} ({label}) area "
                  f"{geom_5070.area / 1e6:8.2f} km^2")

        # Centroid-in-polygon assignment.
        city_ids = list(place_geoms_5070.keys())
        city_assignments: list[str | None] = []
        for cent in gdf_5070["_centroid"]:
            hit = None
            for cid in city_ids:
                if place_geoms_5070[cid].contains(cent):
                    hit = cid
                    break
            city_assignments.append(hit)
        gdf_5070["city_id"] = city_assignments

        # Ambiguity audit: for each assigned BG, area_in_city / total_area.
        for cid in city_ids:
            mask = gdf_5070["city_id"] == cid
            if not mask.any():
                continue
            sub = gdf_5070[mask]
            place_geom = place_geoms_5070[cid]
            inter_area = sub.geometry.intersection(place_geom).area.values
            tot_area = sub["_area_m2"].values
            in_frac = inter_area / tot_area
            n_amb = int((in_frac < 0.6).sum())
            for idx, frac in zip(sub.index[in_frac < 0.6], in_frac[in_frac < 0.6]):
                ambiguity_records.append({
                    "geoid": str(gdf_5070.at[idx, "GEOID"]),
                    "assigned_city": cid,
                    "frac_in_city": float(frac),
                })
            per_city_audits.append({
                "city_id": cid,
                "state_fips": fips,
                "assigned_count": int(mask.sum()),
                "expected_count": EXPECTED_CITY_BG.get(cid),
                "deviation_pct": (
                    (mask.sum() - EXPECTED_CITY_BG[cid]) / EXPECTED_CITY_BG[cid] * 100
                    if EXPECTED_CITY_BG.get(cid) else None),
                "boundary_straddle_count": n_amb,
            })

        # Carry assignments back to the 4326 GeoDataFrame.
        gdf["city_id"] = gdf_5070["city_id"].values

        # Derive split FIPS fields.
        gdf["state_fips"] = gdf["STATEFP"].astype(str).str.zfill(2)
        gdf["county_fips"] = gdf["COUNTYFP"].astype(str).str.zfill(3)
        gdf["tract_fips"] = gdf["TRACTCE"].astype(str).str.zfill(6)
        gdf["bg_fips"] = gdf["BLKGRPCE"].astype(str)
        gdf["geoid"] = gdf["GEOID"].astype(str).str.zfill(12)
        gdf["aland"] = gdf["ALAND"].astype("int64")
        gdf["awater"] = gdf["AWATER"].astype("int64")

        keep_cols = ["geoid", "state_fips", "county_fips", "tract_fips",
                     "bg_fips", "aland", "awater", "city_id", "geometry"]
        gdf = gdf[keep_cols].copy()

        audit["assigned_to_cohort"] = int(gdf["city_id"].notna().sum())
        audit["unassigned_non_cohort"] = int(gdf["city_id"].isna().sum())
        audit["elapsed_s"] = round(time.time() - t0, 2)
        per_state_audits.append(audit)

        print(f"  cohort-assigned {audit['assigned_to_cohort']}, "
              f"non-cohort {audit['unassigned_non_cohort']} "
              f"({audit['elapsed_s']}s)")

        state_gdfs.append(gdf)

    all_bg = pd.concat(state_gdfs, ignore_index=True)
    all_bg = gpd.GeoDataFrame(all_bg, geometry="geometry", crs=WGS84)
    return all_bg, per_state_audits, per_city_audits, ambiguity_records


def write_report(bg: gpd.GeoDataFrame,
                 per_state: list[dict],
                 per_city: list[dict],
                 ambiguities: list[dict],
                 parquet_size_mb: float) -> None:
    lines: list[str] = []
    lines.append("# Phase 3.1 TIGER Block-Group Boundaries — Validation Report")
    lines.append("")
    lines.append(f"**Generated:** 2026-05-18")
    lines.append("")
    lines.append("**Source:** TIGER/Line 2023 BG + PLACE shapefiles")
    lines.append(f"**Output:** `data/us/boundaries/block_groups.parquet` "
                 f"({parquet_size_mb:.2f} MB)")
    lines.append(f"**Total block groups (11 states):** {len(bg):,}")
    lines.append(f"**Cohort-assigned (12 cities):** "
                 f"{int(bg['city_id'].notna().sum()):,}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Per-state block-group counts + geometry validation")
    lines.append("")
    lines.append("| state_fips | state | rows raw | rows final | "
                 "null/empty | invalid pre-repair | invalid post-repair | "
                 "cohort-assigned | non-cohort | sec |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in per_state:
        lines.append(
            f"| {r['state_fips']} | {r['state_name']} | "
            f"{r['rows_raw']:,} | {r['rows_final']:,} | "
            f"{r['null_or_empty_geom']} | {r['invalid_geom_pre_repair']} | "
            f"{r['invalid_geom_post_repair']} | "
            f"{r['assigned_to_cohort']:,} | "
            f"{r['unassigned_non_cohort']:,} | {r['elapsed_s']} |")
    lines.append("")
    total_raw = sum(r["rows_raw"] for r in per_state)
    total_final = sum(r["rows_final"] for r in per_state)
    total_inv_pre = sum(r["invalid_geom_pre_repair"] for r in per_state)
    total_inv_post = sum(r["invalid_geom_post_repair"] for r in per_state)
    lines.append(f"**Totals:** raw {total_raw:,}, final {total_final:,}, "
                 f"invalid pre-repair {total_inv_pre}, "
                 f"invalid post-repair {total_inv_post} "
                 f"({total_inv_post / max(total_final, 1) * 100:.4f}%)")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Per-cohort-city block-group counts")
    lines.append("")
    lines.append("| city_id | state_fips | assigned | expected | "
                 "deviation % | boundary-straddle | flag |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for r in per_city:
        dev = r["deviation_pct"]
        dev_s = f"{dev:+.1f}%" if dev is not None else "—"
        flag = ""
        if dev is not None and abs(dev) > 25:
            flag = "**ESCALATE (>25%)**"
        elif dev is not None and abs(dev) > 10:
            flag = "watch"
        lines.append(
            f"| {r['city_id']} | {r['state_fips']} | "
            f"{r['assigned_count']:,} | "
            f"{r['expected_count'] if r['expected_count'] else '—'} | "
            f"{dev_s} | {r['boundary_straddle_count']} | {flag} |")
    lines.append("")
    lines.append("Expected counts from Phase 3.1 prompt (approximate cohort sizes); "
                 "deviation = (assigned - expected) / expected × 100.")
    lines.append("Boundary-straddle = centroid in city but <60% of BG area inside "
                 "the city's PLACE polygon.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"## Boundary-straddle audit ({len(ambiguities)} BGs)")
    lines.append("")
    if not ambiguities:
        lines.append("None.")
    else:
        lines.append("| geoid | assigned_city | frac_in_city |")
        lines.append("|---|---|---:|")
        sorted_amb = sorted(ambiguities, key=lambda r: r["frac_in_city"])
        for r in sorted_amb[:30]:
            lines.append(
                f"| {r['geoid']} | {r['assigned_city']} | "
                f"{r['frac_in_city']:.3f} |")
        if len(sorted_amb) > 30:
            lines.append("")
            lines.append(f"(...{len(sorted_amb) - 30} more rows; "
                         "full list available at "
                         "`outputs/phase31_boundary_straddle.json`)")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Output parquet schema")
    lines.append("")
    lines.append("```")
    lines.append("geoid          string (12)  — STATEFP+COUNTYFP+TRACTCE+BLKGRPCE")
    lines.append("state_fips     string (2)")
    lines.append("county_fips    string (3)")
    lines.append("tract_fips     string (6)")
    lines.append("bg_fips        string (1)")
    lines.append("aland          int64        — land area, m^2")
    lines.append("awater         int64        — water area, m^2")
    lines.append("city_id        string|null  — BOS/SEA/MIN/DEN/CHI/DC/SFO/PHI/")
    lines.append("                             DET/NYC/DAL/SAN or null (non-cohort)")
    lines.append("geometry       MultiPolygon — WGS84 (EPSG:4326)")
    lines.append("```")
    lines.append("")
    OUT_REPORT.write_text("\n".join(lines))

    # Also dump full ambiguity list as JSON for downstream phases.
    (ROOT / "outputs/phase31_boundary_straddle.json").write_text(
        json.dumps(ambiguities, indent=2))


def main() -> int:
    print("Phase 3.1 D3: building unified BG parquet...")
    bg, per_state, per_city, ambs = assign_cities()

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    bg.to_parquet(OUT_PARQUET, compression="snappy", index=False)
    sz_mb = OUT_PARQUET.stat().st_size / 1e6

    print(f"\nWrote {OUT_PARQUET} ({sz_mb:.2f} MB, {len(bg):,} rows)")

    print("\nPhase 3.1 D4: writing validation report...")
    write_report(bg, per_state, per_city, ambs, sz_mb)
    print(f"Wrote {OUT_REPORT}")

    # Quick stdout summary
    print("\n=== Per-city assignment ===")
    for r in per_city:
        dev = r["deviation_pct"]
        dev_s = f"{dev:+.1f}%" if dev is not None else "—"
        print(f"  {r['city_id']:4}  assigned {r['assigned_count']:6,}  "
              f"expected {str(r['expected_count']):>6}  dev {dev_s:>7}  "
              f"straddle {r['boundary_straddle_count']}")

    # Stop condition: any city deviation > 25%
    escalate = [r for r in per_city
                if r["deviation_pct"] is not None
                and abs(r["deviation_pct"]) > 25]
    if escalate:
        print("\nESCALATION: cities with >25% deviation:")
        for r in escalate:
            print(f"  {r['city_id']}: assigned {r['assigned_count']}, "
                  f"expected {r['expected_count']}, "
                  f"dev {r['deviation_pct']:+.1f}%")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
