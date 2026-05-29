#!/usr/bin/env python3
"""Experiment R4 D2 — LVMPD Phase 3 covariate integration.

Pipeline (single script, replicates Phase 3.1-3.5 + 4.2 for LVMPD/Clark
County NV alone):
  1. Download TIGER 2023 NV (state FIPS 32) block groups.
  2. Fetch ACS 5-yr 2019-2023 NV block-group variables.
  3. Slice NV ADI v4.0.1 from the existing US-wide CSV.
  4. Filter Kontur Population US 2023-11 r8 cells to the LVMPD bbox;
     disaggregate r8 → r9 with even-split (matching Phase 3.2).
  5. Centroid-sjoin LVMPD r9 → NV BGs; join ACS + ADI.
  6. Apply E1.d sentinel (binary `adi_suppressed` + city-median imputation
     for suppressed cells).
  7. Output:
       data/us/lvm/boundaries/nv_block_groups_clark.parquet
       data/us/lvm/covariates/acs_5yr_2019_2023_nv.parquet
       data/us/lvm/covariates/adi_2023_bg_nv.parquet
       data/us/lvm/covariates/kontur_population_r9_lvm.parquet
       data/us/r9_cells/features_modeling_ready_lvm.parquet
"""
from __future__ import annotations

import io
import json
import logging
import os
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import pyogrio


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
LVM_DIR = ROOT / "data/us/lvm"
LVM_BOUND = LVM_DIR / "boundaries/nv_block_groups_clark.parquet"
LVM_ACS = LVM_DIR / "covariates/acs_5yr_2019_2023_nv.parquet"
LVM_ADI = LVM_DIR / "covariates/adi_2023_bg_nv.parquet"
LVM_KONTUR_R9 = LVM_DIR / "covariates/kontur_population_r9_lvm.parquet"
ADI_RAW = ROOT / "data/us/covariates/raw/adi/US_2023_ADI_Census_Block_Group_v4_0_1.csv"
KONTUR_GPKG = ROOT / "data/us/covariates/raw/kontur_population_US_20231101.gpkg"
OUT_FEATURES = ROOT / "data/us/r9_cells/features_modeling_ready_lvm.parquet"
SUMMARY_JSON = ROOT / "outputs/experiment_r4/lvm_phase3_summary.json"

ENV_PATH = Path(Path(os.environ.get("RHYO_ENV_PATH", "/dev/null")))

# LVMPD jurisdiction = Clark County NV (county FIPS 003). Buffered bbox for
# Kontur centroid filter. Centroid-sjoin restricts to actual BG geometries.
LVM_BBOX = (-116.3, 35.0, -114.0, 37.0)  # (minx, miny, maxx, maxy)
NV_STATE_FIPS = "32"
CLARK_COUNTY_FIPS = "003"

ACS_API_BASE = "https://api.census.gov/data/2023/acs/acs5"
ACS_VARS = [
    "B03002_001E", "B03002_003E", "B03002_004E", "B03002_006E", "B03002_012E",
    "B19013_001E",
    "C17002_001E", "C17002_002E", "C17002_003E",
    "B15003_001E", "B15003_022E", "B15003_023E", "B15003_024E", "B15003_025E",
    "B25077_001E",
]
JAM_CODES = {-666666666, -222222222, -333333333, -555555555, -888888888, -999999999}

USER_AGENT = "us-paper-phase-r4/1.0 (REDACTED-CONTACT-AT-PUBLICATION)"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4_phase3")


def load_census_key() -> str:
    key = os.environ.get("CENSUS_API_KEY")
    if key:
        return key
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text().splitlines():
            if line.strip().startswith("CENSUS_API_KEY"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("CENSUS_API_KEY not set and not in .env")


# ─────────────────────────────────────────────────────── TIGER 2023 NV ──
def step_tiger_nv() -> gpd.GeoDataFrame:
    """Download NV TIGER 2023 block groups → GeoDataFrame, filter Clark County."""
    LVM_BOUND.parent.mkdir(parents=True, exist_ok=True)
    if LVM_BOUND.exists():
        log.info("TIGER NV cached at %s", LVM_BOUND)
        return gpd.read_parquet(LVM_BOUND)

    url = f"https://www2.census.gov/geo/tiger/TIGER2023/BG/tl_2023_{NV_STATE_FIPS}_bg.zip"
    log.info("downloading %s", url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=180) as resp:
        zbytes = resp.read()
    log.info("downloaded %d bytes", len(zbytes))

    with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
        names = zf.namelist()
        shp_name = next(n for n in names if n.endswith(".shp"))
        # Extract to temp dir for shapefile reading
        tmp = LVM_BOUND.parent / "raw_tiger_nv"
        tmp.mkdir(parents=True, exist_ok=True)
        zf.extractall(tmp)
    shp_path = tmp / shp_name
    bg_all = gpd.read_file(str(shp_path))
    log.info("NV BGs (all counties): %d", len(bg_all))

    # Clark County FIPS = 003 (LVMPD jurisdiction).
    bg_all["geoid"] = bg_all["GEOID"].astype(str)
    bg_all["state_fips"] = bg_all["geoid"].str[:2]
    bg_all["county_fips"] = bg_all["geoid"].str[2:5]
    bg_all["tract_fips"] = bg_all["geoid"].str[5:11]
    bg_all["bg_fips"] = bg_all["geoid"].str[11:12]
    bg_clark = bg_all[bg_all["county_fips"] == CLARK_COUNTY_FIPS].copy().reset_index(drop=True)
    bg_clark["aland"] = bg_clark["ALAND"]
    bg_clark["awater"] = bg_clark["AWATER"]
    bg_clark["city_id"] = "LVM"
    cols = ["geoid", "state_fips", "county_fips", "tract_fips", "bg_fips",
            "aland", "awater", "city_id", "geometry"]
    bg_clark = bg_clark[cols].copy()
    bg_clark.to_parquet(LVM_BOUND)
    log.info("Clark Co BGs: %d → %s", len(bg_clark), LVM_BOUND)
    return bg_clark


# ─────────────────────────────────────────────────────── ACS NV fetch ──
def step_acs_nv() -> pd.DataFrame:
    if LVM_ACS.exists():
        log.info("ACS NV cached at %s", LVM_ACS)
        return pd.read_parquet(LVM_ACS)
    LVM_ACS.parent.mkdir(parents=True, exist_ok=True)
    key = load_census_key()
    params = {
        "get": "NAME," + ",".join(ACS_VARS),
        "for": "block group:*",
        "in": f"state:{NV_STATE_FIPS} county:* tract:*",
        "key": key,
    }
    url = ACS_API_BASE + "?" + urllib.parse.urlencode(params)
    log.info("fetching ACS NV BGs from Census API")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read()
    data = json.loads(raw)
    header = data[0]
    rows = data[1:]
    df = pd.DataFrame(rows, columns=header)
    df["geoid"] = df["state"] + df["county"] + df["tract"] + df["block group"]
    df["state_fips"] = df["state"]
    df["county_fips"] = df["county"]
    df["tract_fips"] = df["tract"]
    df["bg_fips"] = df["block group"]
    for v in ACS_VARS:
        s = pd.to_numeric(df[v].replace({"": None, "null": None}), errors="coerce")
        s = s.where(~s.isin(list(JAM_CODES)), other=np.nan)
        df[v] = s

    # Derive shares (mirrors build_phase33_acs.py)
    total_pop = df["B03002_001E"]
    pop_zero = total_pop.fillna(0) == 0
    out = pd.DataFrame()
    out["geoid"] = df["geoid"]
    out["state_fips"] = df["state_fips"]
    out["county_fips"] = df["county_fips"]
    out["tract_fips"] = df["tract_fips"]
    out["bg_fips"] = df["bg_fips"]
    with np.errstate(divide="ignore", invalid="ignore"):
        for col, num_var in [
            ("pct_nh_white", "B03002_003E"),
            ("pct_nh_black", "B03002_004E"),
            ("pct_nh_asian", "B03002_006E"),
            ("pct_hispanic", "B03002_012E"),
        ]:
            s = df[num_var] / total_pop * 100.0
            s = s.where(~pop_zero, other=0.0)
            out[col] = s.round(2)
        out["pct_minority"] = (100.0 - out["pct_nh_white"]).where(~pop_zero, other=0.0).round(2)
        pov_univ = df["C17002_001E"]
        below = df[["C17002_002E", "C17002_003E"]].sum(axis=1, min_count=1)
        s = below / pov_univ * 100.0
        s = s.where(pov_univ.fillna(0) > 0, other=np.nan)
        out["pct_below_poverty"] = s.round(2)
        edu_univ = df["B15003_001E"]
        bach_plus = df[["B15003_022E", "B15003_023E", "B15003_024E", "B15003_025E"]].sum(
            axis=1, min_count=1
        )
        s = bach_plus / edu_univ * 100.0
        s = s.where(edu_univ.fillna(0) > 0, other=np.nan)
        out["pct_bachelors_plus"] = s.round(2)
    out["median_hh_income"] = df["B19013_001E"]
    out["median_home_value"] = df["B25077_001E"]
    out["total_pop"] = total_pop.astype("Int64")
    out["population_zero"] = pop_zero.astype(bool)
    out["vintage"] = "acs5_2019_2023"
    out["city_id"] = "LVM"
    out = out[out["county_fips"] == CLARK_COUNTY_FIPS].copy()  # restrict to Clark County
    out.to_parquet(LVM_ACS, index=False)
    log.info("ACS Clark Co BGs: %d → %s", len(out), LVM_ACS)
    return out


# ─────────────────────────────────────────────────────── ADI NV slice ──
def step_adi_nv() -> pd.DataFrame:
    if LVM_ADI.exists():
        log.info("ADI NV cached at %s", LVM_ADI)
        return pd.read_parquet(LVM_ADI)
    LVM_ADI.parent.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(ADI_RAW, dtype=str, keep_default_na=False)
    df = df.rename(columns={"FIPS": "geoid", "GISJOIN": "gisjoin"})
    df["geoid"] = df["geoid"].str.strip()
    df["state_fips"] = df["geoid"].str[:2]
    df["county_fips"] = df["geoid"].str[2:5]
    nv = df[(df["state_fips"] == NV_STATE_FIPS) & (df["county_fips"] == CLARK_COUNTY_FIPS)].copy()
    log.info("ADI NV Clark Co rows: %d", len(nv))
    # Coerce ADI rank (numeric → Int16; suppression → flag str)
    suppression_flags = {"GQ", "PH", "GQ-PH", "QDI"}
    def coerce(s):
        s_clean = s.str.strip()
        rank = pd.to_numeric(s_clean, errors="coerce").astype("Int16")
        flag = s_clean.where(~s_clean.str.match(r"^\d+$", na=False), other=pd.NA)
        return rank, flag
    nv["adi_natrank"], nv["adi_suppression_flag"] = coerce(nv["ADI_NATRANK"])
    nv["adi_staternk"], _ = coerce(nv["ADI_STATERNK"])
    nv["vintage"] = "adi_2023_v4.0_acs_2019_2023"
    nv["aland"] = pd.NA
    nv["awater"] = pd.NA
    nv["city_id"] = "LVM"
    keep = ["geoid", "gisjoin", "state_fips", "city_id",
            "aland", "awater", "adi_natrank", "adi_staternk",
            "adi_suppression_flag", "vintage"]
    out = nv[keep].copy()
    out.to_parquet(LVM_ADI, index=False)
    log.info("ADI Clark Co BGs: %d → %s", len(out), LVM_ADI)
    return out


# ─────────────────────────────────────────────────────── Kontur slice ──
def step_kontur_lvm() -> pd.DataFrame:
    if LVM_KONTUR_R9.exists():
        log.info("Kontur LVM r9 cached at %s", LVM_KONTUR_R9)
        return pd.read_parquet(LVM_KONTUR_R9)
    LVM_KONTUR_R9.parent.mkdir(parents=True, exist_ok=True)

    log.info("reading Kontur gpkg (no geometry)...")
    df = pyogrio.read_dataframe(str(KONTUR_GPKG), read_geometry=False)
    df = df.rename(columns={"h3": "h3_r8"})
    log.info("loaded %d r8 cells", len(df))

    # Centroid filter to LVM bbox
    cells = df["h3_r8"].to_numpy()
    centroids = np.array([h3.cell_to_latlng(c) for c in cells], dtype=np.float64)
    df["lat"] = centroids[:, 0]
    df["lng"] = centroids[:, 1]
    minx, miny, maxx, maxy = LVM_BBOX
    mask = (df["lng"] >= minx) & (df["lng"] <= maxx) & (df["lat"] >= miny) & (df["lat"] <= maxy)
    pre = df[mask].copy()
    log.info("Kontur r8 in LVM bbox: %d", len(pre))

    # Integer-preserving r8 → r9 even-split (matches Phase 3.2 / build_phase32_kontur)
    raw_pop = pre["population"].astype(float)
    pop_int = np.rint(raw_pop).astype(np.int64)
    pre["population"] = pop_int
    log.info("integer rounding |delta|: %.4f", float((raw_pop - pop_int).abs().sum()))

    children_rows = []
    base = (pre["population"].values // 7).astype(np.int64)
    rem = (pre["population"].values % 7).astype(np.int64)
    parents = pre["h3_r8"].values
    for i, p in enumerate(parents):
        kids = h3.cell_to_children(p, 9)
        if len(kids) != 7:
            raise RuntimeError(f"r8 {p}: {len(kids)} children")
        b = int(base[i]); r = int(rem[i])
        for j, k in enumerate(kids):
            children_rows.append((k, p, b + (1 if j < r else 0)))

    r9 = pd.DataFrame(children_rows, columns=["h3_r9", "h3_r8", "population"])
    r9["bbox_city_ids"] = [["LVM"]] * len(r9)
    r9["disaggregation_method"] = "even_split"
    r9.to_parquet(LVM_KONTUR_R9, index=False)
    log.info("Kontur LVM r9: %d → %s", len(r9), LVM_KONTUR_R9)
    return r9


# ─────────────────────────────────────────────── r9 features assembly ──
def step_r9_features(bg: gpd.GeoDataFrame, acs: pd.DataFrame, adi: pd.DataFrame,
                     r9: pd.DataFrame) -> pd.DataFrame:
    """Centroid-sjoin r9 to NV BGs, join ACS + ADI; apply E1.d sentinel."""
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
    bg_subset = bg[["geoid", "city_id", "geometry"]].copy().reset_index(drop=True)
    log.info("centroid sjoin r9 (%d) → Clark Co BGs (%d)...", len(r9_pts), len(bg_subset))
    joined = gpd.sjoin(r9_pts, bg_subset, how="left", predicate="within").drop(columns=["index_right"])
    matched = joined["geoid"].notna()
    log.info("matched (in some BG): %d / %d", int(matched.sum()), len(joined))
    cohort = joined[matched].copy().reset_index(drop=True)
    cohort = cohort.rename(columns={"geoid": "parent_geoid"})
    cohort["attribution_method"] = "centroid"
    cohort["city_id"] = "LVM"

    acs_lookup = acs.set_index("geoid")
    adi_lookup = adi.set_index("geoid")
    acs_cols = [
        "total_pop", "pct_nh_white", "pct_nh_black", "pct_nh_asian",
        "pct_hispanic", "pct_minority", "median_hh_income",
        "pct_below_poverty", "pct_bachelors_plus", "median_home_value",
    ]
    adi_cols = ["adi_natrank", "adi_staternk", "adi_suppression_flag"]
    a = acs_lookup.reindex(cohort["parent_geoid"])[acs_cols].reset_index(drop=True)
    d = adi_lookup.reindex(cohort["parent_geoid"])[adi_cols].reset_index(drop=True)
    for c in acs_cols:
        cohort[c] = a[c].values
    for c in adi_cols:
        cohort[c] = d[c].values

    # E1.d: binary flag + city-median ADI sentinel
    suppressed_set = {"GQ", "PH", "GQ-PH", "QDI", "partial_suppression"}
    cohort["adi_natrank"] = pd.to_numeric(cohort["adi_natrank"], errors="coerce")
    cohort["adi_suppressed"] = (
        cohort["adi_natrank"].isna() | cohort["adi_suppression_flag"].isin(suppressed_set)
    )
    n_supp = int(cohort["adi_suppressed"].sum())
    log.info("LVM adi_suppressed: %d / %d (%.2f%%)",
             n_supp, len(cohort), n_supp / max(len(cohort), 1) * 100)
    city_median = float(cohort.loc[~cohort["adi_suppressed"], "adi_natrank"].median())
    log.info("LVM ADI sentinel (city median over unsuppressed): %.2f", city_median)
    cohort.loc[cohort["adi_suppressed"], "adi_natrank"] = city_median

    # population from Kontur
    cohort["population"] = cohort["population"].astype(int)

    # Match cohort schema (features_modeling_ready columns)
    out_cols = [
        "h3_r9", "h3_r8", "city_id", "parent_geoid", "population",
        "pct_nh_black", "pct_hispanic", "pct_nh_asian",
        "adi_natrank", "median_hh_income", "adi_suppressed",
        "attribution_method",
    ]
    # Coerce to cohort dtypes
    cohort["pct_nh_black"] = pd.to_numeric(cohort["pct_nh_black"], errors="coerce").astype("float32")
    cohort["pct_hispanic"] = pd.to_numeric(cohort["pct_hispanic"], errors="coerce").astype("float32")
    cohort["pct_nh_asian"] = pd.to_numeric(cohort["pct_nh_asian"], errors="coerce").astype("float32")
    cohort["adi_natrank"] = pd.to_numeric(cohort["adi_natrank"], errors="coerce").astype("float32")
    cohort["median_hh_income"] = pd.to_numeric(cohort["median_hh_income"], errors="coerce").astype("float32")
    cohort["adi_suppressed"] = cohort["adi_suppressed"].astype(bool)
    cohort["population"] = cohort["population"].astype("int64")
    out = cohort[out_cols].copy()
    # E2.b: keep 5 axes + adi_suppressed; only these cols are written to
    # features_modeling_ready_lvm.parquet (same schema as cohort).
    return out


def main():
    t0 = time.time()
    summary = {"start_iso": pd.Timestamp.now(tz="UTC").isoformat()}
    log.info("=== R4 D2 Phase 3 for LVMPD ===")

    bg = step_tiger_nv()
    summary["nv_bg_total_clark_co"] = int(len(bg))

    acs = step_acs_nv()
    summary["acs_clark_co"] = int(len(acs))
    summary["acs_pct_null_total_pop"] = round(
        float(acs["total_pop"].isna().mean()) * 100, 3
    )

    adi = step_adi_nv()
    summary["adi_clark_co"] = int(len(adi))
    summary["adi_pct_suppressed"] = round(
        float(adi["adi_suppression_flag"].notna().mean()) * 100, 3
    )

    r9 = step_kontur_lvm()
    summary["kontur_lvm_r9_cells"] = int(len(r9))
    summary["kontur_lvm_total_pop"] = int(r9["population"].sum())

    features = step_r9_features(bg, acs, adi, r9)
    OUT_FEATURES.parent.mkdir(parents=True, exist_ok=True)
    features.to_parquet(OUT_FEATURES, index=False)
    summary["features_lvm_rows"] = int(len(features))
    summary["features_lvm_complete_case"] = int(
        features.dropna(subset=["pct_nh_black", "pct_hispanic", "pct_nh_asian",
                                "adi_natrank", "median_hh_income"]).shape[0]
    )
    summary["features_lvm_population_zero"] = int((features["population"] == 0).sum())
    summary["wall_clock_sec"] = round(time.time() - t0, 1)

    SUMMARY_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(SUMMARY_JSON, "w") as fh:
        json.dump(summary, fh, indent=2, default=str)
    log.info("DONE in %.1fs", time.time() - t0)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
