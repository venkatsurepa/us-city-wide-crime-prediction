import os
"""Phase 3.5 D1+D2+D3+D4: r9-cell integration.

Methodology decisions (locked here, documented in PHASE_STATE.md):

D-1: r9-cell coverage = geometry-driven, not event-driven. Cohort r9 set =
     all Kontur r9 cells whose centroid lies within a cohort-city BG
     (city_id NOT NULL). Zero-event cells are kept; model predicts zero
     rates explicitly.

D-2: r9-to-BG attribution = centroid-in-BG, with area-weighted overlay
     for r9 cells whose parent BG is one of the 34 boundary-straddle BGs
     flagged in Phase 3.1 (`outputs/phase31_boundary_straddle.json`).
     Area-weighted cells aggregate ACS/ADI across all BGs the r9
     hexagon intersects, weighted by intersection area.

D-3: Kontur population is per-r9 already; use directly. No re-aggregation
     from BG, no re-disaggregation from r8.

D-4: ADI suppression propagation. Centroid cell with suppressed parent
     BG -> rank=null, flag=parent's flag. Area-weighted cell with ANY
     suppressed overlapping BG -> rank from non-suppressed BGs only
     (re-normalized weights); flag="partial_suppression" if mix, parent
     flag if all suppressed.

D-5: Event aggregation = monthly per (h3_r9, year_month, type_unified),
     sparse-emit. Uniform 36-month window 2023-05-01 -> 2026-04-30.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import h3
import pandas as pd
from shapely.geometry import Point, Polygon
from shapely import make_valid

ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
KONTUR_PARQUET = ROOT / "data/us/covariates/kontur_population_r9.parquet"
ACS_PARQUET = ROOT / "data/us/covariates/acs_5yr_2019_2023.parquet"
ADI_PARQUET = ROOT / "data/us/covariates/adi_2023_bg.parquet"
STRADDLE_JSON = ROOT / "outputs/phase31_boundary_straddle.json"

OUT_DIR = ROOT / "data/us/r9_cells"
OUT_FEATURES = OUT_DIR / "features.parquet"
OUT_EVENTS = OUT_DIR / "events_monthly.parquet"
OUT_REPORT = ROOT / "outputs/phase35_r9_integration_validation.md"

CITIES = ["bos", "sea", "min", "den", "chi", "dc",
          "sfo", "phi", "det", "nyc", "dal", "san"]

WINDOW_START = pd.Timestamp("2023-05-01T00:00:00Z")
WINDOW_END = pd.Timestamp("2026-05-01T00:00:00Z")  # exclusive

ACS_COVARIATES = [
    "total_pop", "pct_nh_white", "pct_nh_black", "pct_nh_asian",
    "pct_hispanic", "pct_minority",
    "median_hh_income", "pct_below_poverty", "pct_bachelors_plus",
    "median_home_value",
]


def sha256_of_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------- D1
def build_features() -> tuple[pd.DataFrame, dict]:
    print("=== D1: building r9-cell feature table ===")
    audit: dict = {}
    t0 = time.time()

    print("  loading inputs...")
    bg = gpd.read_parquet(BG_PARQUET)
    bg_cohort = bg[bg["city_id"].notna()].copy()
    print(f"    block_groups.parquet: {len(bg):,} ({len(bg_cohort):,} cohort)")

    kontur = pd.read_parquet(KONTUR_PARQUET)
    print(f"    kontur_population_r9.parquet: {len(kontur):,} cells")

    acs = pd.read_parquet(ACS_PARQUET)
    acs_lookup = acs.set_index("geoid")
    print(f"    acs_5yr_2019_2023.parquet: {len(acs):,} BG rows")

    adi = pd.read_parquet(ADI_PARQUET)
    adi_lookup = adi.set_index("geoid")
    print(f"    adi_2023_bg.parquet: {len(adi):,} BG rows")

    straddle_records = json.loads(STRADDLE_JSON.read_text())
    straddle_geoids = {r["geoid"] for r in straddle_records}
    print(f"    boundary-straddle BGs (Phase 3.1): {len(straddle_geoids)}")

    # Step 1: r9 centroids and h3_r8 parents
    print("  computing r9 centroids...")
    t1 = time.time()
    lats: list[float] = []
    lngs: list[float] = []
    for cell in kontur["h3_r9"].to_numpy():
        lat, lng = h3.cell_to_latlng(cell)
        lats.append(lat)
        lngs.append(lng)
    kontur_centroids = gpd.GeoDataFrame(
        kontur[["h3_r9", "h3_r8", "population"]].copy(),
        geometry=gpd.points_from_xy(lngs, lats),
        crs="EPSG:4326",
    )
    print(f"    {len(kontur_centroids):,} centroids in {time.time() - t1:.1f}s")

    # Step 2: spatial-join centroid -> cohort BG (parent_geoid + city_id)
    print("  centroid-in-BG sjoin...")
    t1 = time.time()
    bg_keep = bg_cohort[["geoid", "city_id", "geometry"]].rename(
        columns={"geoid": "parent_geoid"}
    )
    cells_in_cohort = gpd.sjoin(
        kontur_centroids, bg_keep, how="inner", predicate="within"
    )
    # Some centroids may sit on a shared BG boundary; sjoin returns
    # multiple matches. Pick the first deterministically.
    cells_in_cohort = (
        cells_in_cohort
        .sort_values(["h3_r9", "parent_geoid"])
        .drop_duplicates(subset="h3_r9", keep="first")
    )
    cells_in_cohort = cells_in_cohort.drop(columns=["index_right"])
    print(f"    cohort r9 cells: {len(cells_in_cohort):,} "
          f"(of {len(kontur_centroids):,} total) in "
          f"{time.time() - t1:.1f}s")

    audit["kontur_total"] = int(len(kontur_centroids))
    audit["cohort_cells"] = int(len(cells_in_cohort))
    audit["outside_cohort"] = int(len(kontur_centroids) - len(cells_in_cohort))

    # Step 3: identify cells whose parent BG is in the boundary-straddle set
    cells_in_cohort["attribution_method"] = "centroid"
    straddle_mask = cells_in_cohort["parent_geoid"].isin(straddle_geoids)
    cells_in_cohort.loc[straddle_mask, "attribution_method"] = "area_weighted"
    n_aw = int(straddle_mask.sum())
    audit["area_weighted_cells"] = n_aw
    audit["centroid_cells"] = int(len(cells_in_cohort) - n_aw)
    print(f"  attribution method: centroid={audit['centroid_cells']:,}, "
          f"area_weighted={n_aw:,}")

    # Step 4: centroid-only attribution: simple lookup
    print("  attaching covariates (centroid-method cells)...")
    cells_cent = cells_in_cohort.loc[~straddle_mask].copy()
    # ACS join
    acs_cols = ACS_COVARIATES
    cent_acs = acs_lookup.reindex(cells_cent["parent_geoid"].to_numpy())
    for c in acs_cols:
        cells_cent[c] = cent_acs[c].to_numpy()
    # rename total_pop -> total_pop_bg (parent BG total)
    cells_cent = cells_cent.rename(columns={"total_pop": "total_pop_bg"})

    cent_adi = adi_lookup.reindex(cells_cent["parent_geoid"].to_numpy())
    cells_cent["adi_natrank"] = cent_adi["adi_natrank"].to_numpy()
    cells_cent["adi_staternk"] = cent_adi["adi_staternk"].to_numpy()
    cells_cent["adi_suppression_flag"] = cent_adi["adi_suppression_flag"].to_numpy()

    # Step 5: area-weighted attribution for boundary-straddle cells
    print("  area-weighted attribution for boundary-straddle cells...")
    t1 = time.time()
    cells_aw_rows: list[dict] = []
    if n_aw > 0:
        bg_idx = bg_cohort.set_index("geoid")
        bg_sindex = bg_cohort.sindex
        bg_geoms = bg_cohort.geometry.to_numpy()
        bg_geoids = bg_cohort["geoid"].to_numpy()
        bg_cityids = bg_cohort["city_id"].to_numpy()

        for _, row in cells_in_cohort.loc[straddle_mask].iterrows():
            r9 = row["h3_r9"]
            boundary_latlngs = h3.cell_to_boundary(r9)
            # h3 returns list of (lat, lng); shapely needs (lng, lat)
            r9_poly = Polygon([(lng, lat) for lat, lng in boundary_latlngs])
            cand_idx = list(bg_sindex.intersection(r9_poly.bounds))
            overlaps = []
            for ci in cand_idx:
                inter = bg_geoms[ci].intersection(r9_poly)
                if inter.is_empty:
                    continue
                a = inter.area
                if a <= 0:
                    continue
                overlaps.append({
                    "geoid": bg_geoids[ci],
                    "city_id": bg_cityids[ci],
                    "area": a,
                })
            if not overlaps:
                # fallback: use centroid parent BG only
                overlaps = [{
                    "geoid": row["parent_geoid"],
                    "city_id": row["city_id"],
                    "area": 1.0,
                }]
            tot = sum(o["area"] for o in overlaps)
            for o in overlaps:
                o["weight"] = o["area"] / tot

            agg = {
                "h3_r9": r9,
                "h3_r8": row["h3_r8"],
                "population": row["population"],
                "city_id": row["city_id"],
                "parent_geoid": row["parent_geoid"],
                "attribution_method": "area_weighted",
                "geometry": row["geometry"],
            }
            # ACS area-weighted means; treat null as missing (re-normalize).
            for c in acs_cols:
                wsum = 0.0
                wnorm = 0.0
                for o in overlaps:
                    if o["geoid"] not in acs_lookup.index:
                        continue
                    v = acs_lookup.at[o["geoid"], c]
                    if pd.isna(v):
                        continue
                    wsum += float(v) * o["weight"]
                    wnorm += o["weight"]
                agg[c] = (wsum / wnorm) if wnorm > 0 else None

            # ADI: re-normalize over non-suppressed BGs.
            adi_w_sum_nat = 0.0
            adi_w_sum_st = 0.0
            adi_w_norm = 0.0
            supp_flags_seen: list[str] = []
            any_unsupp = False
            for o in overlaps:
                if o["geoid"] not in adi_lookup.index:
                    continue
                rec = adi_lookup.loc[o["geoid"]]
                nat = rec["adi_natrank"]
                st = rec["adi_staternk"]
                flag = rec["adi_suppression_flag"]
                if pd.notna(flag):
                    supp_flags_seen.append(str(flag))
                else:
                    any_unsupp = True
                if pd.notna(nat):
                    adi_w_sum_nat += float(nat) * o["weight"]
                    adi_w_sum_st += float(st) * o["weight"] if pd.notna(st) else 0.0
                    adi_w_norm += o["weight"]
            if adi_w_norm > 0:
                agg["adi_natrank"] = adi_w_sum_nat / adi_w_norm
                agg["adi_staternk"] = (adi_w_sum_st / adi_w_norm) if any_unsupp else None
            else:
                agg["adi_natrank"] = None
                agg["adi_staternk"] = None
            if supp_flags_seen and any_unsupp:
                agg["adi_suppression_flag"] = "partial_suppression"
            elif supp_flags_seen and not any_unsupp:
                # all overlapping BGs suppressed -> propagate the dominant flag
                agg["adi_suppression_flag"] = ";".join(sorted(set(supp_flags_seen)))
            else:
                agg["adi_suppression_flag"] = None

            agg = {**agg, "_overlap_count": len(overlaps)}
            cells_aw_rows.append(agg)

    cells_aw = pd.DataFrame(cells_aw_rows) if cells_aw_rows else pd.DataFrame()
    if len(cells_aw):
        cells_aw = cells_aw.rename(columns={"total_pop": "total_pop_bg"})
    print(f"    area-weighted attribution: {len(cells_aw):,} cells, "
          f"{time.time() - t1:.1f}s")

    # Step 6: combine + write
    cells_cent_pl = pd.DataFrame(cells_cent.drop(columns=["geometry"]))
    aw_keep = [c for c in cells_aw.columns if c != "geometry"]
    cells_aw_pl = pd.DataFrame(cells_aw[aw_keep]) if len(cells_aw) else cells_aw

    all_cols = [
        "h3_r9", "h3_r8", "city_id", "parent_geoid", "attribution_method",
        "population",
        "total_pop_bg", "pct_nh_white", "pct_nh_black", "pct_nh_asian",
        "pct_hispanic", "pct_minority",
        "median_hh_income", "pct_below_poverty", "pct_bachelors_plus",
        "median_home_value",
        "adi_natrank", "adi_staternk", "adi_suppression_flag",
    ]
    for c in all_cols:
        if c not in cells_cent_pl.columns:
            cells_cent_pl[c] = None
        if len(cells_aw_pl) and c not in cells_aw_pl.columns:
            cells_aw_pl[c] = None
    feat = pd.concat(
        [cells_cent_pl[all_cols], cells_aw_pl[all_cols]] if len(cells_aw_pl)
        else [cells_cent_pl[all_cols]], ignore_index=True)

    # Dtype hygiene.
    feat["population"] = feat["population"].astype("int64")
    for c in ["total_pop_bg", "pct_nh_white", "pct_nh_black", "pct_nh_asian",
              "pct_hispanic", "pct_minority", "median_hh_income",
              "pct_below_poverty", "pct_bachelors_plus", "median_home_value",
              "adi_natrank", "adi_staternk"]:
        feat[c] = pd.to_numeric(feat[c], errors="coerce")

    # Sort for deterministic output.
    feat = feat.sort_values(["city_id", "h3_r9"]).reset_index(drop=True)

    audit["total_features_rows"] = int(len(feat))
    audit["unique_h3_r9"] = int(feat["h3_r9"].nunique())
    audit["build_seconds"] = round(time.time() - t0, 2)
    return feat, audit


# ---------------------------------------------------------------------- D2
def build_events_monthly(cohort_h3_set: set[str]) -> tuple[pd.DataFrame, dict]:
    print("\n=== D2: building monthly events table ===")
    audit: dict = {}
    audit["per_city_raw"] = {}
    audit["per_city_window"] = {}
    audit["per_city_in_cohort"] = {}

    frames = []
    t0 = time.time()
    for c in CITIES:
        p = ROOT / f"data/us/{c}/events.parquet"
        df = pd.read_parquet(p, columns=["h3_r9", "occurred_at",
                                         "type_unified", "city_id"])
        n_raw = len(df)
        # window filter
        df = df[(df["occurred_at"] >= WINDOW_START)
                & (df["occurred_at"] < WINDOW_END)]
        n_window = len(df)
        # drop events outside cohort r9 coverage
        df = df[df["h3_r9"].isin(cohort_h3_set)]
        n_in_cohort = len(df)
        frames.append(df)
        audit["per_city_raw"][c.upper()] = int(n_raw)
        audit["per_city_window"][c.upper()] = int(n_window)
        audit["per_city_in_cohort"][c.upper()] = int(n_in_cohort)
        print(f"  {c.upper():4} raw {n_raw:>9,}  in-window {n_window:>9,}  "
              f"in-cohort-r9 {n_in_cohort:>9,}")

    all_events = pd.concat(frames, ignore_index=True)
    print(f"  concat: {len(all_events):,} rows in {time.time() - t0:.1f}s")

    print("  aggregating to monthly...")
    all_events["year_month"] = all_events["occurred_at"].dt.strftime("%Y-%m")
    grouped = (
        all_events
        .groupby(["h3_r9", "city_id", "year_month", "type_unified"],
                 observed=True, sort=False)
        .size()
        .reset_index(name="event_count")
    )
    grouped = grouped[grouped["event_count"] > 0].copy()
    grouped["event_count"] = grouped["event_count"].astype("int32")
    grouped = grouped.sort_values(["city_id", "h3_r9", "year_month",
                                   "type_unified"]).reset_index(drop=True)

    audit["events_monthly_rows"] = int(len(grouped))
    audit["events_monthly_event_count_sum"] = int(grouped["event_count"].sum())
    audit["events_window_total"] = int(sum(audit["per_city_window"].values()))
    audit["events_in_cohort_total"] = int(sum(audit["per_city_in_cohort"].values()))
    audit["events_raw_total"] = int(sum(audit["per_city_raw"].values()))
    return grouped, audit


# ---------------------------------------------------------------------- D3
def cross_checks(feat: pd.DataFrame, evm: pd.DataFrame,
                 feat_audit: dict, evm_audit: dict) -> dict:
    print("\n=== D3: cross-checks ===")
    cohort_kontur_per_city = {
        "BOS": 1276, "SEA": 2920, "MIN": 1366, "DEN": 3045, "CHI": 5707,
        "DC": 1716, "SFO": 1406, "PHI": 3529, "DET": 3374, "NYC": 8491,
        "DAL": 8052, "SAN": 6487,
    }
    cohort_kontur_pop_per_city = {
        "BOS": 604721, "SEA": 649849, "MIN": 382788, "DEN": 622644,
        "CHI": 2647150, "DC": 615323, "SFO": 812626, "PHI": 1481277,
        "DET": 612355, "NYC": 8185809, "DAL": 1291486, "SAN": 1405721,
    }
    cohort_kontur_pop_total = sum(cohort_kontur_pop_per_city.values())

    out: dict = {}
    per_city = feat.groupby("city_id").agg(
        r9_cells=("h3_r9", "nunique"),
        population=("population", "sum"),
        bg_unique=("parent_geoid", "nunique"),
    )
    per_city["expected_cells"] = per_city.index.map(cohort_kontur_per_city)
    per_city["expected_pop"] = per_city.index.map(cohort_kontur_pop_per_city)
    per_city["cell_dev_pct"] = (
        (per_city["r9_cells"] - per_city["expected_cells"])
        / per_city["expected_cells"] * 100)
    per_city["pop_dev_pct"] = (
        (per_city["population"] - per_city["expected_pop"])
        / per_city["expected_pop"] * 100)

    # Per-city event totals
    ev_per_city = (evm.groupby("city_id")["event_count"].sum()
                   .reindex(per_city.index).fillna(0).astype(int))
    per_city["events_in_window"] = ev_per_city.values

    # ADI suppression rate per city
    feat["adi_suppressed"] = (
        feat["adi_suppression_flag"].notna()
        | feat["adi_natrank"].isna()
    )
    supp_pct = (feat.groupby("city_id")["adi_suppressed"].mean() * 100)
    per_city["adi_supp_pct"] = supp_pct.values

    # Cells with no parent BG (failed centroid join) -- shouldn't happen
    # given we only kept matched cells, but compute defensively.
    no_parent = (feat.groupby("city_id")
                 .apply(lambda g: g["parent_geoid"].isna().mean() * 100))
    per_city["no_parent_pct"] = no_parent.reindex(per_city.index).values

    # Aggregate audits
    out["per_city"] = per_city
    out["cohort_kontur_pop_total"] = cohort_kontur_pop_total
    out["cohort_kontur_cells_total"] = sum(cohort_kontur_per_city.values())
    out["events_in_cohort_total"] = int(evm["event_count"].sum())
    out["events_window_total"] = evm_audit["events_window_total"]
    out["events_raw_total"] = evm_audit["events_raw_total"]
    out["features_total_population"] = int(feat["population"].sum())

    print("Per-city integration summary:")
    print(per_city.to_string())

    # Stop-condition checks
    failures: list[str] = []
    cell_dev_max = per_city["cell_dev_pct"].abs().max()
    if cell_dev_max > 5:
        failures.append(
            f"Per-city r9 cell deviation max={cell_dev_max:.2f}% > 5%")
    event_drop_pct = (
        (out["events_window_total"] - out["events_in_cohort_total"])
        / max(out["events_window_total"], 1) * 100
    )
    if event_drop_pct > 5:
        failures.append(
            f"Event aggregation drop {event_drop_pct:.2f}% > 5% "
            f"(window={out['events_window_total']:,}, "
            f"in-cohort={out['events_in_cohort_total']:,})")
    adi_max = per_city["adi_supp_pct"].max()
    if adi_max > 20:
        failures.append(f"ADI suppression max={adi_max:.2f}% > 20%")
    np_max = per_city["no_parent_pct"].max()
    if np_max > 5:
        failures.append(f"no-parent-BG max={np_max:.2f}% > 5%")

    out["failures"] = failures
    out["event_drop_pct"] = float(event_drop_pct)
    return out


# ---------------------------------------------------------------------- D4
def write_report(feat: pd.DataFrame, evm: pd.DataFrame,
                 feat_audit: dict, evm_audit: dict,
                 cross: dict) -> None:
    lines: list[str] = []
    lines.append("# Phase 3.5 r9-Cell Integration — Validation Report")
    lines.append("")
    lines.append("**Generated:** 2026-05-19")
    lines.append(f"**Window:** {WINDOW_START.date()} → "
                 f"{(WINDOW_END - pd.Timedelta(days=1)).date()} (36 months)")
    lines.append("")
    lines.append("## Methodology decisions (locked)")
    lines.append("")
    lines.append("**D-1.** r9-cell coverage is geometry-driven: cohort r9 = "
                 "all Kontur r9 cells whose centroid lies within a cohort-city "
                 "BG (city_id ≠ null). Zero-event cells are kept as first-"
                 "class citizens; downstream modeling must predict zero rates "
                 "in low-crime cells explicitly, not condition on observed "
                 "events.")
    lines.append("")
    lines.append("**D-2.** r9-to-BG attribution = centroid-in-BG (typical "
                 "case) with area-weighted overlay for r9 cells whose parent "
                 "BG is one of the 34 boundary-straddle BGs flagged in "
                 "Phase 3.1. Area-weighted cells aggregate ACS/ADI across "
                 "all BGs the r9 hexagon intersects, weighted by intersection "
                 "area.")
    lines.append("")
    lines.append("**D-3.** Kontur population is per-r9 already; used directly "
                 "without re-aggregation from BG or re-disaggregation from "
                 "r8.")
    lines.append("")
    lines.append("**D-4.** ADI suppression propagation. Centroid cell with "
                 "suppressed parent BG → rank=null, flag=parent's flag. "
                 "Area-weighted cell with any suppressed overlapping BG → "
                 "rank from non-suppressed BGs only (re-normalized weights); "
                 "flag=`partial_suppression` if mix, parent flags joined "
                 "with `;` if all suppressed.")
    lines.append("")
    lines.append("**D-5.** Event aggregation = monthly per (h3_r9, "
                 "year_month, type_unified), sparse-emit (only non-zero "
                 "counts). Uniform 36-month window 2023-05-01 to "
                 "2026-04-30.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## D1 + D2 totals")
    lines.append("")
    lines.append(f"- Cohort r9 cells (geometry-driven): "
                 f"**{feat_audit['cohort_cells']:,}** "
                 f"(of {feat_audit['kontur_total']:,} Kontur cells; "
                 f"{feat_audit['outside_cohort']:,} fall in bbox-buffer/"
                 f"water/neighbors and are correctly excluded)")
    lines.append(f"- Attribution method: centroid "
                 f"{feat_audit['centroid_cells']:,}, area_weighted "
                 f"{feat_audit['area_weighted_cells']:,}")
    lines.append(f"- features.parquet rows: "
                 f"{feat_audit['total_features_rows']:,}")
    lines.append(f"- Cohort total population (Kontur): "
                 f"{cross['features_total_population']:,} "
                 f"(expected {cross['cohort_kontur_pop_total']:,})")
    lines.append(f"- events.parquet raw (all cities): "
                 f"{cross['events_raw_total']:,}")
    lines.append(f"- events in 36-month window: "
                 f"{cross['events_window_total']:,}")
    lines.append(f"- events in cohort r9 coverage: "
                 f"{cross['events_in_cohort_total']:,} "
                 f"(window→cohort drop: {cross['event_drop_pct']:.3f}%)")
    lines.append(f"- events_monthly rows (sparse): {len(evm):,}")
    lines.append("")
    lines.append("## Per-city integration summary")
    lines.append("")
    lines.append("| city_id | r9 cells | expected (P3.2) | cell dev % | "
                 "population | expected pop | pop dev % | events | "
                 "ADI supp % | no-parent % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    pc = cross["per_city"]
    for cid, row in pc.iterrows():
        lines.append(
            f"| {cid} | {int(row['r9_cells']):,} | "
            f"{int(row['expected_cells']):,} | "
            f"{row['cell_dev_pct']:+.2f}% | "
            f"{int(row['population']):,} | "
            f"{int(row['expected_pop']):,} | "
            f"{row['pop_dev_pct']:+.2f}% | "
            f"{int(row['events_in_window']):,} | "
            f"{row['adi_supp_pct']:.2f}% | "
            f"{row['no_parent_pct']:.2f}% |")
    lines.append("")
    lines.append("`expected (P3.2)` = per-city r9 cell count from Phase 3.2 "
                 "Kontur clip (centroid-in-BG join, same method, same vintage).")
    lines.append("")
    lines.append("## Stop-condition gates")
    lines.append("")
    if not cross["failures"]:
        lines.append("**ALL PASS.**")
    else:
        lines.append("**FAILURES (ESCALATION):**")
        for f in cross["failures"]:
            lines.append(f"- ❌ {f}")
    lines.append("")
    lines.append("Thresholds: per-city cell-count dev ≤ 5%; event-aggregation "
                 "drop ≤ 5%; ADI suppression ≤ 20%; no-parent-BG ≤ 5%.")
    lines.append("")
    lines.append("## ADI suppression-flag distribution per cohort cell")
    lines.append("")
    sd = feat["adi_suppression_flag"].fillna("(none)").value_counts()
    lines.append("| flag | count | % |")
    lines.append("|---|---:|---:|")
    for k, v in sd.items():
        lines.append(f"| {k} | {v:,} | "
                     f"{v / len(feat) * 100:.3f}% |")
    lines.append("")
    lines.append("## File manifest")
    lines.append("")
    lines.append("| file | size | sha256 |")
    lines.append("|---|---:|---|")
    for p in [OUT_FEATURES, OUT_EVENTS]:
        if p.exists():
            sz = p.stat().st_size / 1e6
            sha = sha256_of_file(p)
            lines.append(f"| `{p.relative_to(ROOT)}` | {sz:.2f} MB | `{sha}` |")
    lines.append("")
    lines.append("## features.parquet schema")
    lines.append("")
    lines.append("```")
    lines.append("h3_r9                  string        r9 cell key")
    lines.append("h3_r8                  string        r8 parent (cell_to_parent)")
    lines.append("city_id                string        BOS/SEA/MIN/DEN/CHI/DC/SFO/PHI/DET/NYC/DAL/SAN")
    lines.append("parent_geoid           string (12)   BG that contains the r9 centroid")
    lines.append("attribution_method     string        'centroid' or 'area_weighted'")
    lines.append("population             int64         Kontur r9 population (D-3)")
    lines.append("total_pop_bg           float         parent-BG ACS total_pop")
    lines.append("pct_nh_white           float")
    lines.append("pct_nh_black           float")
    lines.append("pct_nh_asian           float")
    lines.append("pct_hispanic           float")
    lines.append("pct_minority           float")
    lines.append("median_hh_income       float")
    lines.append("pct_below_poverty      float")
    lines.append("pct_bachelors_plus     float")
    lines.append("median_home_value      float")
    lines.append("adi_natrank            float|null    ADI national percentile; null if suppressed")
    lines.append("adi_staternk           float|null    ADI state decile; null if suppressed")
    lines.append("adi_suppression_flag   string|null   GQ / PH / GQ-PH / QDI / partial_suppression / joined")
    lines.append("```")
    lines.append("")
    lines.append("## events_monthly.parquet schema")
    lines.append("")
    lines.append("```")
    lines.append("h3_r9          string        r9 cell key (joins features.parquet)")
    lines.append("city_id        string")
    lines.append("year_month     string        YYYY-MM")
    lines.append("type_unified   string        one of 11 unified categories")
    lines.append("event_count    int32         > 0 (sparse format)")
    lines.append("```")
    lines.append("")
    OUT_REPORT.write_text("\n".join(lines))


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    feat, feat_audit = build_features()
    print(f"\nfeatures rows: {len(feat):,}")

    cohort_h3_set = set(feat["h3_r9"].to_list())

    evm, evm_audit = build_events_monthly(cohort_h3_set)
    print(f"\nevents_monthly rows: {len(evm):,}")

    cross = cross_checks(feat, evm, feat_audit, evm_audit)

    print("\n--- writing features.parquet ---")
    feat.to_parquet(OUT_FEATURES, compression="snappy", index=False)
    print(f"  {OUT_FEATURES} {OUT_FEATURES.stat().st_size/1e6:.2f} MB")
    print("\n--- writing events_monthly.parquet ---")
    evm.to_parquet(OUT_EVENTS, compression="snappy", index=False)
    print(f"  {OUT_EVENTS} {OUT_EVENTS.stat().st_size/1e6:.2f} MB")

    write_report(feat, evm, feat_audit, evm_audit, cross)
    print(f"\nWrote {OUT_REPORT}")

    if cross["failures"]:
        print("\nESCALATION — stop-condition failures:")
        for f in cross["failures"]:
            print(f"  ❌ {f}")
        return 2
    print("\nAll stop-condition gates PASS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
