"""Phase 3.3 — ACS 5-yr 2019-2023 block-group demographics for 11 states/DC.

D1: Census API access via CENSUS_API_KEY env var (set in dirichlet-experiments/.env).
D2: per-state BG fetch (1 call per state covering 14 ACS variables).
D3: derive race/poverty/education shares + null/jam-code handling.
D4: left-join to block_groups.parquet, write covariate parquet.

Output: data/us/covariates/acs_5yr_2019_2023.parquet
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
OUT_PARQUET = ROOT / "data/us/covariates/acs_5yr_2019_2023.parquet"
TMP_DIR = ROOT / "data/us/covariates/raw/acs_5yr_2019_2023"

API_BASE = "https://api.census.gov/data/2023/acs/acs5"

STATES = [
    ("25", "Massachusetts", "BOS"),
    ("53", "Washington", "SEA"),
    ("27", "Minnesota", "MIN"),
    ("08", "Colorado", "DEN"),
    ("17", "Illinois", "CHI"),
    ("11", "District of Columbia", "DC"),
    ("06", "California", "SFO+SAN"),
    ("42", "Pennsylvania", "PHI"),
    ("26", "Michigan", "DET"),
    ("36", "New York", "NYC"),
    ("48", "Texas", "DAL"),
]

# 14 raw variables + NAME
VARS = [
    "B03002_001E", "B03002_003E", "B03002_004E", "B03002_006E", "B03002_012E",
    "B19013_001E",
    "C17002_001E", "C17002_002E", "C17002_003E",
    "B15003_001E", "B15003_022E", "B15003_023E", "B15003_024E", "B15003_025E",
    "B25077_001E",
]

# ACS "jam codes" (special non-numeric meanings — null/insufficient data, etc.)
JAM_CODES = {-666666666, -222222222, -333333333, -555555555, -888888888, -999999999}


def fetch_state(state_fips: str, key: str, attempt: int = 0) -> pd.DataFrame:
    params = {
        "get": "NAME," + ",".join(VARS),
        "for": "block group:*",
        "in": f"state:{state_fips} county:* tract:*",
        "key": key,
    }
    url = API_BASE + "?" + urllib.parse.urlencode(params)
    t0 = time.time()
    try:
        with urllib.request.urlopen(url, timeout=120) as resp:
            raw = resp.read()
    except Exception as e:
        if attempt < 2:
            print(f"  [retry attempt {attempt+1}] state {state_fips}: {e}", flush=True)
            time.sleep(3 * (attempt + 1))
            return fetch_state(state_fips, key, attempt=attempt + 1)
        raise

    data = json.loads(raw)
    header = data[0]
    rows = data[1:]
    df = pd.DataFrame(rows, columns=header)
    # Build 12-digit GEOID = state + county + tract + block group
    df["geoid"] = df["state"] + df["county"] + df["tract"] + df["block group"]
    df["state_fips"] = df["state"]
    df["county_fips"] = df["county"]
    df["tract_fips"] = df["tract"]
    df["bg_fips"] = df["block group"]

    # Cast numerics; treat empty + jam codes as NaN.
    for v in VARS:
        s = df[v]
        # Replace empty strings / 'null' with NaN, otherwise int64
        s = s.replace({"": None, "null": None})
        s = pd.to_numeric(s, errors="coerce")
        # apply jam-code → NaN
        s = s.where(~s.isin(list(JAM_CODES)), other=np.nan)
        df[v] = s
    elapsed = time.time() - t0
    print(
        f"  [fetch] state={state_fips} rows={len(df):,}  elapsed={elapsed:.1f}s",
        flush=True,
    )
    return df[["geoid", "state_fips", "county_fips", "tract_fips", "bg_fips"] + VARS]


def derive_shares(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    total_pop = df["B03002_001E"]
    pop_zero = total_pop.fillna(0) == 0
    with np.errstate(divide="ignore", invalid="ignore"):
        # Race / ethnicity shares (% of total pop)
        for col, num_var in [
            ("pct_nh_white", "B03002_003E"),
            ("pct_nh_black", "B03002_004E"),
            ("pct_nh_asian", "B03002_006E"),
            ("pct_hispanic", "B03002_012E"),
        ]:
            s = df[num_var] / total_pop * 100.0
            s = s.where(~pop_zero, other=0.0)  # pop=0 → 0%
            out[col] = s.round(2)
        out["pct_minority"] = (100.0 - out["pct_nh_white"]).where(~pop_zero, other=0.0).round(2)

        # Poverty (C17002 = ratio of income to poverty level; below-poverty =
        # under-0.50 + 0.50-to-0.99 ratio buckets; universe = pop for whom
        # poverty is determined, not total pop).
        # Used in place of B17001 which is suppressed at block-group geography.
        pov_univ = df["C17002_001E"]
        below = df[["C17002_002E", "C17002_003E"]].sum(axis=1, min_count=1)
        s = below / pov_univ * 100.0
        s = s.where(pov_univ.fillna(0) > 0, other=np.nan)  # universe=0 → NaN
        out["pct_below_poverty"] = s.round(2)

        # Bachelors+ (% of 25+ universe)
        edu_univ = df["B15003_001E"]
        bach_plus = df[["B15003_022E", "B15003_023E", "B15003_024E", "B15003_025E"]].sum(
            axis=1, min_count=1
        )
        s = bach_plus / edu_univ * 100.0
        s = s.where(edu_univ.fillna(0) > 0, other=np.nan)
        out["pct_bachelors_plus"] = s.round(2)

    # Passthrough monetary medians
    out["median_hh_income"] = df["B19013_001E"]  # int dollars or NaN
    out["median_home_value"] = df["B25077_001E"]  # int dollars or NaN
    out["total_pop"] = total_pop.astype("Int64")
    out["population_zero"] = pop_zero.astype(bool)
    out["vintage"] = "acs5_2019_2023"

    keep = [
        "geoid",
        "total_pop",
        "pct_nh_white",
        "pct_nh_black",
        "pct_nh_asian",
        "pct_hispanic",
        "pct_minority",
        "median_hh_income",
        "pct_below_poverty",
        "pct_bachelors_plus",
        "median_home_value",
        "population_zero",
        "vintage",
    ]
    return out[keep]


def main():
    key = os.environ.get("CENSUS_API_KEY")
    if not key:
        sys.exit("ERROR: CENSUS_API_KEY env var not set (source dirichlet-experiments/.env first)")

    print(f"[D2] Census ACS 5-yr 2019-2023 fetch — 11 states/DC", flush=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    parts: list[pd.DataFrame] = []
    for fips, name, city_label in STATES:
        print(f"  state {fips} ({name}) [{city_label}]", flush=True)
        df = fetch_state(fips, key)
        # cache per-state raw
        df.to_parquet(TMP_DIR / f"acs_5yr_2023_state{fips}.parquet", index=False)
        parts.append(df)

    raw = pd.concat(parts, ignore_index=True)
    print(f"[D2]   combined raw rows: {len(raw):,}", flush=True)

    print(f"[D3] deriving shares + jam-code handling...", flush=True)
    der = derive_shares(raw)
    print(f"[D3]   derived rows: {len(der):,}", flush=True)
    # Quick null audit
    for col in [
        "total_pop",
        "median_hh_income",
        "pct_below_poverty",
        "pct_bachelors_plus",
        "median_home_value",
    ]:
        n_null = der[col].isna().sum()
        print(f"[D3]   nulls in {col:>22}: {n_null:>6} ({n_null/len(der)*100:.2f}%)", flush=True)

    print(f"[D4] join to block_groups.parquet...", flush=True)
    bg = gpd.read_parquet(BG_PARQUET)[["geoid", "city_id"]]
    print(f"[D4]   BG rows={len(bg):,} ACS rows={len(der):,}", flush=True)
    joined = bg.merge(der, on="geoid", how="left", validate="1:1")
    # Reorder columns: geoid first, then ACS fields, city_id near front
    cols = [
        "geoid",
        "city_id",
        "total_pop",
        "pct_nh_white",
        "pct_nh_black",
        "pct_nh_asian",
        "pct_hispanic",
        "pct_minority",
        "median_hh_income",
        "pct_below_poverty",
        "pct_bachelors_plus",
        "median_home_value",
        "population_zero",
        "vintage",
    ]
    joined = joined[cols]
    # Track which BGs got ACS rows
    n_missing = joined["vintage"].isna().sum()
    print(f"[D4]   BG without ACS match: {n_missing:,} (of {len(joined):,})", flush=True)

    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    joined.to_parquet(OUT_PARQUET, index=False)
    sz = OUT_PARQUET.stat().st_size
    print(f"[D4] wrote {OUT_PARQUET} ({sz/1024:.1f} KB)", flush=True)


if __name__ == "__main__":
    main()
