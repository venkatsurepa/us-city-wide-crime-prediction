"""
ArcGIS Feature Service adapter for US crime portals.

Phase 1: Minneapolis implementation. Other ArcGIS-FS cities (DC, Denver,
Detroit, Atlanta) are Phase 4.

Endpoint pattern:
    <feature-service-url>/<layer>/query
        ?where=<sql>
        &outFields=*
        &outSR=4326
        &f=json
        &resultOffset=N
        &resultRecordCount=M
        &returnGeometry=true

Pagination uses `resultOffset` + `resultRecordCount`. We honor
`exceededTransferLimit` to detect when more pages remain.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import h3
import pandas as pd

from .base import (
    AdapterConfig,
    BaseAdapter,
    UNIFIED_EVENTS_DTYPES,
    http_get_with_retry,
    to_utc,
)

LOG = logging.getLogger(__name__)

ARCGIS_PAGE_DEFAULT = 1_000

_UNIFIED_LABEL_TO_SLUG: dict[str, str] = {
    "Homicide": "homicide",
    "Sexual assault": "sexual_assault",
    "Robbery": "robbery",
    "Aggravated assault": "aggravated_assault",
    "Simple assault": "simple_assault",
    "Burglary": "burglary",
    "Larceny / theft": "larceny_theft",
    "Motor vehicle theft": "motor_vehicle_theft",
    "Arson": "arson",
    "Property destruction / vandalism": "property_destruction_vandalism",
    "Drug / weapon / public order": "drug_weapon_public_order",
}

_MAPPINGS_DIR_DEFAULT = Path(__file__).resolve().parents[3] / "mappings"


def _load_min_offense_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/min_offense_to_unified.csv -> {offense -> slug}."""
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "min_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        off = str(r["min_offense_code"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[off] = slug
    return out


def _load_den_offense_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/den_offense_to_unified.csv -> {OFFENSE_TYPE_ID -> slug}.

    OOS_admin / OOS_spec_omit map to None (drop rows in normalize).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "den_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        tid = str(r["den_offense_type_id"]).strip()
        unified = str(r["unified_category"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(unified)
        if slug:
            out[tid] = slug
        # OOS_* rows intentionally not added — normalize() drops them
    return out


def _load_dc_offense_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/dc_offense_to_unified.csv -> {OFFENSE -> slug}."""
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "dc_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        off = str(r["dc_offense"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[off] = slug
    return out


def _load_det_offense_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/det_offense_to_unified.csv -> {offense_category -> slug}."""
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "det_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        cat = str(r["det_offense_category"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[cat] = slug
    return out


class ArcGISFSAdapter(BaseAdapter):
    """ArcGIS Feature Service (REST) adapter, generic.

    Per-city subclasses provide normalize() and may override
    `feature_server_urls` (a list of layer endpoints, one per year for
    portals that publish per-year datasets — e.g. Minneapolis).
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = ARCGIS_PAGE_DEFAULT,
        feature_server_urls: list[str] | None = None,
    ) -> None:
        super().__init__(config)
        self.page_limit = page_limit
        self.feature_server_urls = feature_server_urls or [config.endpoint_url]

    # -------------------------------------------------------------- fetch
    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Page through each FeatureServer URL, accumulating attributes + geom."""
        pages: list[pd.DataFrame] = []
        date_field = self.config.date_field
        # ArcGIS-FS date predicate uses TIMESTAMP literals (not epoch ms in
        # SQL92 syntax mode; some portals accept epoch ms but Minneapolis
        # does not).
        since_lit = since.strftime("%Y-%m-%d %H:%M:%S")
        until_lit = until.strftime("%Y-%m-%d %H:%M:%S")
        for fs_url in self.feature_server_urls:
            offset = 0
            while True:
                params = {
                    "where": (
                        f"{date_field} >= TIMESTAMP '{since_lit}' "
                        f"AND {date_field} < TIMESTAMP '{until_lit}'"
                    ),
                    "outFields": "*",
                    "outSR": "4326",
                    "f": "json",
                    "returnGeometry": "true",
                    "resultRecordCount": self.page_limit,
                    "resultOffset": offset,
                }
                resp = http_get_with_retry(
                    f"{fs_url.rstrip('/')}/query",
                    params=params,
                    timeout=120,
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"ArcGIS-FS GET failed: {resp.status_code} {resp.text[:200]}"
                    )
                data = resp.json()
                if "error" in data:
                    raise RuntimeError(f"ArcGIS-FS error: {data['error']}")
                features = data.get("features", [])
                if not features:
                    break
                rows = []
                for f in features:
                    attrs = dict(f.get("attributes") or {})
                    geom = f.get("geometry") or {}
                    attrs["_lng"] = geom.get("x")
                    attrs["_lat"] = geom.get("y")
                    rows.append(attrs)
                pages.append(pd.DataFrame(rows))
                self.log.info(
                    "fetched page: rows=%d offset=%d url=%s",
                    len(features), offset, fs_url,
                )
                if not data.get("exceededTransferLimit", False) and len(features) < self.page_limit:
                    break
                offset += self.page_limit
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    # ----------------------------------------------------------- normalize
    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError("Use a per-city subclass (e.g. MinneapolisAdapter)")


def _drop_partial_final_month(
    df: pd.DataFrame, min_days: int = 28, tz: str = "UTC",
    log: logging.Logger = LOG,
) -> pd.DataFrame:
    """Drop final calendar month if its observed day-span is < min_days."""
    if df.empty:
        return df
    occ_local = df["occurred_at"].dt.tz_convert(tz)
    year_month = occ_local.dt.year * 100 + occ_local.dt.month
    final_ym = int(year_month.max())
    mask_final = year_month == final_ym
    if not mask_final.any():
        return df
    final_days = occ_local.loc[mask_final].dt.day
    if final_days.max() - final_days.min() + 1 >= min_days:
        return df
    log.info(
        "_drop_partial_final_month: dropping %d rows in %d (span=%d days)",
        int(mask_final.sum()), final_ym,
        int(final_days.max() - final_days.min() + 1),
    )
    return df.loc[~mask_final].copy()


class MinneapolisAdapter(ArcGISFSAdapter):
    """Minneapolis MPD Police Incidents — per-year FeatureServer endpoints.

    Source schema (relevant columns; observed at Phase 1 verification 2026-05-15):
      caseNumber       string  per-incident identifier
      reportedDateTime epoch_ms   report timestamp
      beginDate        epoch_ms   occurrence date (no time)
      beginTime        smallint   24h HHMM clock time
      offense          string  short MPD offense code (e.g. AUTOTH)
      description      string  long form
      UCRCode          string  FBI UCR Part I code (01-10) — Part-I-only catalog
      centerLat,
      centerLong       float64 (mirrored in geometry.x/y at full precision)
      neighborhood, precinct, publicaddress

    Coordinate publication: 14-decimal geometry.x/y but `publicaddress`
    rendered at hundred-block granularity. spatial_uncertainty_m = 100,
    anonymization_scheme = hundred-block (per T-MIN verification).

    Mapping: `mappings/min_offense_to_unified.csv` keyed on `offense` short
    code. Built at D3 time from observed inventory (see
    `outputs/min_unmapped_offense_codes.log`).
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = ARCGIS_PAGE_DEFAULT,
        feature_server_urls: list[str] | None = None,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit, feature_server_urls)
        self._offense_to_unified = _load_min_offense_mapping(mapping_csv_path)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["offense"] = out["offense"].astype("string").str.strip()
        out["type_unified"] = out["offense"].map(self._offense_to_unified)
        out["type_local"] = out["offense"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "offense"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) rows with unmapped offense code; "
                "codes: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                unmapped_codes,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: combine beginDate (epoch ms; midnight city-local)
        # with beginTime (smallint HHMM) where available; fall back to
        # reportedDateTime for rows missing beginDate.
        begin_date_ms = pd.to_numeric(out["beginDate"], errors="coerce")
        begin_time = pd.to_numeric(out.get("beginTime", pd.NA), errors="coerce")
        # epoch_ms -> UTC instant -> back to city-local naive for hour-mod
        bd_utc = pd.to_datetime(begin_date_ms, unit="ms", utc=True, errors="coerce")
        bd_local = bd_utc.dt.tz_convert(self.config.city_local_tz)
        # Add HHMM offset
        hr = (begin_time // 100).astype("Int64")
        mi = (begin_time % 100).astype("Int64")
        # Build a local naive timestamp with offset applied
        bd_naive = bd_local.dt.tz_localize(None)
        bd_naive = bd_naive + pd.to_timedelta(hr.fillna(0).astype(int), unit="h") \
                            + pd.to_timedelta(mi.fillna(0).astype(int), unit="m")
        # Re-localize to city tz then UTC
        bd_local_filled = bd_naive.dt.tz_localize(
            self.config.city_local_tz, nonexistent="NaT", ambiguous="NaT"
        )
        out["occurred_at"] = bd_local_filled.dt.tz_convert("UTC")

        # reported_at: reportedDateTime epoch ms -> UTC
        if "reportedDateTime" in out.columns:
            rd_ms = pd.to_numeric(out["reportedDateTime"], errors="coerce")
            out["reported_at"] = pd.to_datetime(
                rd_ms, unit="ms", utc=True, errors="coerce"
            )
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # Fill missing occurred_at with reported_at when needed
        out["occurred_at"] = out["occurred_at"].fillna(out["reported_at"])

        # 3. lat/lng — geometry takes precedence (highest precision)
        if "_lat" in out.columns and "_lng" in out.columns:
            out["lat"] = pd.to_numeric(out["_lat"], errors="coerce")
            out["lng"] = pd.to_numeric(out["_lng"], errors="coerce")
        else:
            out["lat"] = pd.to_numeric(out["centerLat"], errors="coerce")
            out["lng"] = pd.to_numeric(out["centerLong"], errors="coerce")
        # fallback to centerLat/Long if geometry was null
        if "centerLat" in out.columns:
            out["lat"] = out["lat"].fillna(pd.to_numeric(out["centerLat"], errors="coerce"))
            out["lng"] = out["lng"].fillna(pd.to_numeric(out["centerLong"], errors="coerce"))
        invalid = (
            out["lat"].isna()
            | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info("normalize: dropping %d rows with invalid lat/lng", int(invalid.sum()))
        out = out.loc[~invalid].copy()

        # Drop rows with missing occurred_at after all fallbacks
        bad_ts = out["occurred_at"].isna()
        if bad_ts.any():
            self.log.info("normalize: dropping %d rows with no parseable timestamp",
                          int(bad_ts.sum()))
            out = out.loc[~bad_ts].copy()

        # 4. h3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id from caseNumber
        out["incident_id"] = out["caseNumber"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter on final month
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out


class DenverAdapter(ArcGISFSAdapter):
    """Denver DPD CRIME_OFFENSES_P — single FeatureServer rolling 5y window.

    Source schema (verified at Phase 2.1 T-DEN, 2026-05-16):
      OBJECTID              int   internal ArcGIS PK
      INCIDENT_ID           str   per-incident DP-prefixed id
      OFFENSE_ID            str   per-offense id (concat incident+code+ext)
      OFFENSE_CODE          str   4-digit DPD offense code
      OFFENSE_CODE_EXTENSION str  extension (e.g. '0')
      OFFENSE_TYPE_ID       str   slug, e.g. 'theft-of-motor-vehicle' (mapping key)
      OFFENSE_CATEGORY_ID   str   coarser DPD category (13 values)
      FIRST_OCCURRENCE_DATE int   epoch_ms, occurrence start
      LAST_OCCURRENCE_DATE  int   epoch_ms, nullable
      REPORTED_DATE         int   epoch_ms, report timestamp (date_field for window)
      INCIDENT_ADDRESS      str   '3000 BLK STOUT ST' style
      GEO_X, GEO_Y          float Colorado State Plane (NOT WGS84)
      GEO_LON, GEO_LAT      float WGS84 -- USE THESE
      DISTRICT_ID, PRECINCT_ID, NEIGHBORHOOD_ID
      IS_CRIME              int   1 = crime, 0 = non-crime (always filter to 1)
      IS_TRAFFIC            int   0 = non-traffic, 1 = traffic (filter to 0)
      VICTIM_COUNT          int

    Spatial verification: 8-decimal-precision lat/lng on hundred-block-anonymized
    addresses. Same-block records show distinct lat/lng pairs ~50-100m apart
    (sample: '1500 BLK MARKET ST' had 2 distinct coord pairs across 3 records).
    spatial_uncertainty_m = 100 (conservative; published as hundred-block).

    Mapping: `mappings/den_offense_to_unified.csv` keyed on OFFENSE_TYPE_ID.
    173 distinct slugs in the rolling 5y inventory.

    Window: cohort spec is rolling 5y, but Phase 2 ingest takes the 36-month
    intersection. cities.json time_range_start='rolling_5y' is informational;
    the ingest script clamps to [today_first_of_month - 36*31 days, today_first_of_month).
    """

    DEFAULT_WHERE_PREDICATE = "IS_CRIME=1 AND IS_TRAFFIC=0"

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = ARCGIS_PAGE_DEFAULT,
        feature_server_urls: list[str] | None = None,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit, feature_server_urls)
        self._offense_to_unified = _load_den_offense_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Override base fetch to inject IS_CRIME/IS_TRAFFIC filter."""
        pages: list[pd.DataFrame] = []
        date_field = self.config.date_field
        since_lit = since.strftime("%Y-%m-%d %H:%M:%S")
        until_lit = until.strftime("%Y-%m-%d %H:%M:%S")
        for fs_url in self.feature_server_urls:
            offset = 0
            while True:
                params = {
                    "where": (
                        f"{date_field} >= TIMESTAMP '{since_lit}' "
                        f"AND {date_field} < TIMESTAMP '{until_lit}' "
                        f"AND {self.DEFAULT_WHERE_PREDICATE}"
                    ),
                    "outFields": "*",
                    "outSR": "4326",
                    "f": "json",
                    "returnGeometry": "true",
                    "resultRecordCount": self.page_limit,
                    "resultOffset": offset,
                    "orderByFields": "OBJECTID ASC",
                }
                resp = http_get_with_retry(
                    f"{fs_url.rstrip('/')}/query",
                    params=params,
                    timeout=180,
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"ArcGIS-FS GET failed: {resp.status_code} {resp.text[:200]}"
                    )
                data = resp.json()
                if "error" in data:
                    raise RuntimeError(f"ArcGIS-FS error: {data['error']}")
                features = data.get("features", [])
                if not features:
                    break
                rows = []
                for f in features:
                    attrs = dict(f.get("attributes") or {})
                    geom = f.get("geometry") or {}
                    attrs["_lng"] = geom.get("x")
                    attrs["_lat"] = geom.get("y")
                    rows.append(attrs)
                pages.append(pd.DataFrame(rows))
                self.log.info(
                    "fetched page: rows=%d offset=%d", len(features), offset,
                )
                exceeded = data.get("exceededTransferLimit", False)
                if not exceeded and len(features) < self.page_limit:
                    break
                offset += self.page_limit
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["OFFENSE_TYPE_ID"] = out["OFFENSE_TYPE_ID"].astype("string").str.strip()
        out["type_unified"] = out["OFFENSE_TYPE_ID"].map(self._offense_to_unified)
        out["type_local"] = out["OFFENSE_TYPE_ID"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "OFFENSE_TYPE_ID"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped OFFENSE_TYPE_ID rows; "
                "top-10 codes: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                dict(list(sorted(unmapped_codes.items(), key=lambda kv: -kv[1])[:10])),
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: prefer FIRST_OCCURRENCE_DATE, fall back to REPORTED_DATE.
        # All three are epoch_ms (UTC instant per ESRI convention).
        first_occ = pd.to_numeric(out.get("FIRST_OCCURRENCE_DATE", pd.NA), errors="coerce")
        reported = pd.to_numeric(out.get("REPORTED_DATE", pd.NA), errors="coerce")
        first_occ_ts = pd.to_datetime(first_occ, unit="ms", utc=True, errors="coerce")
        reported_ts = pd.to_datetime(reported, unit="ms", utc=True, errors="coerce")
        out["occurred_at"] = first_occ_ts.fillna(reported_ts)
        out["reported_at"] = reported_ts

        # 3. lat/lng — prefer GEO_LAT/GEO_LON (8-dec WGS84); fall back to geometry x/y
        out["lat"] = pd.to_numeric(out.get("GEO_LAT"), errors="coerce")
        out["lng"] = pd.to_numeric(out.get("GEO_LON"), errors="coerce")
        if "_lat" in out.columns:
            out["lat"] = out["lat"].fillna(pd.to_numeric(out["_lat"], errors="coerce"))
            out["lng"] = out["lng"].fillna(pd.to_numeric(out["_lng"], errors="coerce"))

        invalid = (
            out["lat"].isna() | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info("normalize: dropping %d rows with invalid lat/lng", int(invalid.sum()))
        out = out.loc[~invalid].copy()

        bad_ts = out["occurred_at"].isna()
        if bad_ts.any():
            self.log.info("normalize: dropping %d rows with no parseable timestamp",
                          int(bad_ts.sum()))
            out = out.loc[~bad_ts].copy()

        # 4. H3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id — use OFFENSE_ID (per-offense unique). DPD INCIDENT_ID
        # is per-incident; multiple offenses per incident would produce duplicate
        # incident_ids. OFFENSE_ID = INCIDENT_ID + OFFENSE_CODE + extension and
        # is the natural per-row PK.
        out["incident_id"] = out["OFFENSE_ID"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out


class DCAdapter(ArcGISFSAdapter):
    """DC MPD Crime Incidents — per-year FeatureServer endpoints.

    Source schema (verified at Phase 2.2 T-DC, 2026-05-17):
      CCN              string  Central Complaint Number (per-incident PK)
      REPORT_DAT       epoch_ms  report timestamp (window filter field)
      START_DATE       epoch_ms  occurrence start
      END_DATE         epoch_ms  occurrence end, nullable
      BLOCK            string  hundred-block address
      OFFENSE          string  9 distinct values (mapping key)
      METHOD           string  GUN/KNIFE/OTHERS
      LATITUDE,LONGITUDE float WGS84

    OFFENSE values (T-DC inventory): HOMICIDE, SEX ABUSE, ROBBERY,
    ASSAULT W/DANGEROUS WEAPON, BURGLARY, THEFT/OTHER, THEFT F/AUTO,
    MOTOR VEHICLE THEFT, ARSON. DC MPD publishes Part-I-equivalent only.

    Per-year layer URLs resolved at T-DC verification:
      2022 -> .../FeatureServer/4   2023 -> .../FeatureServer/5
      2024 -> .../FeatureServer/6   2025 -> .../FeatureServer/7
      2026 -> .../FeatureServer/41

    Mapping: `mappings/dc_offense_to_unified.csv` keyed on OFFENSE string.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = ARCGIS_PAGE_DEFAULT,
        feature_server_urls: list[str] | None = None,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit, feature_server_urls)
        self._offense_to_unified = _load_dc_offense_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["OFFENSE"] = out["OFFENSE"].astype("string").str.strip()
        out["type_unified"] = out["OFFENSE"].map(self._offense_to_unified)
        out["type_local"] = out["OFFENSE"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "OFFENSE"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) rows with unmapped OFFENSE; "
                "codes: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                unmapped_codes,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: prefer START_DATE, fall back to REPORT_DAT.
        # All epoch_ms (UTC instant per ESRI convention).
        start_ms = pd.to_numeric(out.get("START_DATE", pd.NA), errors="coerce")
        report_ms = pd.to_numeric(out.get("REPORT_DAT", pd.NA), errors="coerce")
        start_ts = pd.to_datetime(start_ms, unit="ms", utc=True, errors="coerce")
        report_ts = pd.to_datetime(report_ms, unit="ms", utc=True, errors="coerce")
        out["occurred_at"] = start_ts.fillna(report_ts)
        out["reported_at"] = report_ts

        # 3. lat/lng — prefer LATITUDE/LONGITUDE; fall back to geometry x/y
        out["lat"] = pd.to_numeric(out.get("LATITUDE"), errors="coerce")
        out["lng"] = pd.to_numeric(out.get("LONGITUDE"), errors="coerce")
        if "_lat" in out.columns:
            out["lat"] = out["lat"].fillna(pd.to_numeric(out["_lat"], errors="coerce"))
            out["lng"] = out["lng"].fillna(pd.to_numeric(out["_lng"], errors="coerce"))

        invalid = (
            out["lat"].isna() | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info("normalize: dropping %d rows with invalid lat/lng", int(invalid.sum()))
        out = out.loc[~invalid].copy()

        bad_ts = out["occurred_at"].isna()
        if bad_ts.any():
            self.log.info("normalize: dropping %d rows with no parseable timestamp",
                          int(bad_ts.sum()))
            out = out.loc[~bad_ts].copy()

        # 4. H3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id from CCN (per-incident PK in MPD's ASAP system)
        out["incident_id"] = out["CCN"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out


class DetroitAdapter(ArcGISFSAdapter):
    """Detroit DPD RMS Crime Incidents — per-year FeatureServer endpoints.

    Source schema (verified 2026-05-17 T-DET):
      incident_entry_id      string  per-row entry id
      crime_id               string  per-crime PK
      report_number          string  Incident Number
      offense_category       string  32 distinct vals (MAPPING KEY)
      offense_description    string  finer narrative
      state_offense_code     string  4-digit Michigan MICR code
      charge_description     string  duplicate of offense_description usually
      arrest_charge          string  5-digit MICR (charge-side variant)
      incident_occurred_at   epoch_ms  occurrence timestamp (DATE FIELD)
      incident_time          string  HHMM string (redundant with occurred_at)
      latitude, longitude    double   WGS84
      ESRI_OID               oid     internal PK
      nearest_intersection, scout_car_area, police_precinct,
      census_block_2020_geoid, neighborhood, council_district, zip_code

    Per-year layer URLs:
      RMS_Crime_Incidents_2023 / 2024 / 2025 / 2026 on
      services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services
      (each at /FeatureServer/0)

    Per Phase 2.1 lesson, DPD is NIBRS-aligned (via Michigan MICR/MSP
    submission) but publishes MICR codes, not raw NIBRS Group A codes.
    Mapping is keyed on `offense_category` (the DPD top-level), not on
    `state_offense_code`. NIBRS-codes mapping CSV is NOT reusable here.

    spatial_uncertainty_m=55 per registry.cities DET.notes (180ft random
    offset along street segment; MICR/NIBRS via Michigan State Police).
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = ARCGIS_PAGE_DEFAULT,
        feature_server_urls: list[str] | None = None,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit, feature_server_urls)
        self._offense_to_unified = _load_det_offense_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["offense_category"] = out["offense_category"].astype("string").str.strip()
        out["type_unified"] = out["offense_category"].map(self._offense_to_unified)
        out["type_local"] = out["offense_category"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "offense_category"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped offense_category rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at — incident_occurred_at is epoch_ms UTC instant
        occ_ms = pd.to_numeric(out.get("incident_occurred_at", pd.NA), errors="coerce")
        out["occurred_at"] = pd.to_datetime(occ_ms, unit="ms", utc=True, errors="coerce")
        # reported_at: DPD doesn't publish a separate report timestamp on this
        # feed; use updated_at as a defensible proxy if present
        if "updated_at" in out.columns:
            upd_ms = pd.to_numeric(out["updated_at"], errors="coerce")
            out["reported_at"] = pd.to_datetime(upd_ms, unit="ms", utc=True, errors="coerce")
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng — prefer geometry x/y, fall back to lat/lng columns
        out["lat"] = pd.to_numeric(out.get("latitude"), errors="coerce")
        out["lng"] = pd.to_numeric(out.get("longitude"), errors="coerce")
        if "_lat" in out.columns:
            out["lat"] = out["lat"].fillna(pd.to_numeric(out["_lat"], errors="coerce"))
            out["lng"] = out["lng"].fillna(pd.to_numeric(out["_lng"], errors="coerce"))

        invalid = (
            out["lat"].isna() | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info("normalize: dropping %d rows with invalid lat/lng", int(invalid.sum()))
        out = out.loc[~invalid].copy()

        bad_ts = out["occurred_at"].isna()
        if bad_ts.any():
            self.log.info("normalize: dropping %d rows with no parseable timestamp",
                          int(bad_ts.sum()))
            out = out.loc[~bad_ts].copy()

        # 4. H3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id — prefer crime_id (per-crime unique); fall back
        for col in ("crime_id", "incident_entry_id", "report_number"):
            if col in out.columns:
                out["incident_id"] = out[col].astype("string")
                break

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out
