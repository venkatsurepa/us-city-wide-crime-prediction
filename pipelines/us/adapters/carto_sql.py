"""
Carto SQL adapter for US crime portals.

Phase 2.3 implementation. Phase 0 stub replaced.

Cities served by this adapter (v2 §1, 1 of 14):
    Philadelphia

Endpoint pattern (Philadelphia):
    https://phl.carto.com/api/v2/sql?q=<SQL>&format=json

Pagination: Carto SQL endpoint supports LIMIT / OFFSET directly in the SQL.
For large pulls the team uses LIMIT N OFFSET M chunks ordered by a stable
key (usually `objectid`).

Auth: Philadelphia's Carto endpoint is unauthenticated public-read. The
endpoint is rate-limited; throttle to ~1 req/sec.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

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

CARTO_PAGE_DEFAULT = 50_000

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


def _load_phi_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/phi_offense_to_unified.csv -> {text_general_code -> slug}."""
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "phi_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        code = str(r["phi_text_general_code"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[code] = slug
    return out


def _drop_partial_final_month(
    df: pd.DataFrame, min_days: int = 28, tz: str = "UTC",
    log: logging.Logger = LOG,
) -> pd.DataFrame:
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


class CartoSQLAdapter(BaseAdapter):
    """Carto SQL API adapter, generic.

    Per-city subclasses provide normalize(). Today only Philadelphia.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = CARTO_PAGE_DEFAULT,
        carto_table: str | None = None,
        throttle_seconds: float = 0.5,
    ) -> None:
        super().__init__(config)
        self.page_limit = page_limit
        self.carto_table = carto_table or config.extra.get("carto_table")
        self.throttle_seconds = throttle_seconds
        if not self.carto_table:
            raise RuntimeError("CartoSQLAdapter requires carto_table")

    # -------------------------------------------------------------- fetch
    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Page through the Carto SQL endpoint with LIMIT/OFFSET on objectid.

        Philadelphia's date field is dispatch_date_time. PHI publishes 8-10
        decimal lat/long via separate point_x/point_y columns plus the_geom.
        """
        date_field = self.config.date_field
        offset = 0
        pages: list[pd.DataFrame] = []
        while True:
            sql = (
                f"SELECT objectid, dc_dist, psa, dispatch_date_time, dispatch_date, "
                f"dispatch_time, hour, dc_key, location_block, ucr_general, "
                f"text_general_code, point_x, point_y "
                f"FROM {self.carto_table} "
                f"WHERE {date_field} >= '{since.strftime('%Y-%m-%dT%H:%M:%S')}' "
                f"  AND {date_field} <  '{until.strftime('%Y-%m-%dT%H:%M:%S')}' "
                f"ORDER BY objectid "
                f"LIMIT {self.page_limit} OFFSET {offset}"
            )
            resp = http_get_with_retry(
                self.config.endpoint_url,
                params={"q": sql, "format": "json"},
                timeout=180,
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Carto SQL GET failed: {resp.status_code} {resp.text[:200]}"
                )
            payload = resp.json()
            if "error" in payload:
                raise RuntimeError(f"Carto SQL error: {payload['error']}")
            rows = payload.get("rows", []) or []
            if not rows:
                break
            page_df = pd.DataFrame.from_records(rows)
            pages.append(page_df)
            self.log.info(
                "fetched page: rows=%d offset=%d (since=%s until=%s)",
                len(page_df), offset, since, until,
            )
            if len(page_df) < self.page_limit:
                break
            offset += self.page_limit
            if self.throttle_seconds:
                time.sleep(self.throttle_seconds)
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError("Use per-city subclass")


class PhiladelphiaAdapter(CartoSQLAdapter):
    """Philadelphia PD — Carto SQL `incidents_part1_part2`.

    Source schema (verified 2026-05-17):
      objectid              int     ArcGIS-like PK
      dispatch_date_time    date    occurrence + dispatch (city-local naive ISO)
      dispatch_date         string
      dispatch_time         string
      dc_key                int     case key
      dc_dist, psa          string  district / police service area
      location_block        string  hundred-block address
      ucr_general           string  UCR Part I/II code (100-2700)
      text_general_code     string  30 distinct narrative labels (MAPPING KEY)
      point_x, point_y      number  WGS84 (note: point_x = longitude, point_y = latitude;
                                     and Philadelphia publishes 0,0 sentinel for
                                     geocode failures — must filter)

    Mapping: `mappings/phi_offense_to_unified.csv` keyed on text_general_code.

    Anonymization: hundred-block rounding per OpenDataPhilly. spatial_uncertainty_m=100.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = CARTO_PAGE_DEFAULT,
        carto_table: str | None = None,
        mapping_csv_path: Path | None = None,
        throttle_seconds: float = 0.5,
    ) -> None:
        super().__init__(config, page_limit, carto_table, throttle_seconds)
        self._code_to_unified = _load_phi_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["text_general_code"] = out["text_general_code"].astype("string").fillna("").str.strip()

        # 1. type_unified via text_general_code mapping
        out["type_unified"] = out["text_general_code"].map(self._code_to_unified)
        out["type_local"] = out["text_general_code"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "text_general_code"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped text_general_code rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: dispatch_date_time is an ISO string (city-local naive).
        # Carto returns it as date type which may already have tz, depending on
        # how the SQL serializes — use to_utc which handles both cases.
        out["occurred_at"] = to_utc(out["dispatch_date_time"], self.config.city_local_tz)
        # No separate report timestamp in PHI Carto feed; dispatch ≈ report
        out["reported_at"] = out["occurred_at"]

        # 3. lat/lng (PHI: point_x = longitude, point_y = latitude)
        out["lat"] = pd.to_numeric(out["point_y"], errors="coerce")
        out["lng"] = pd.to_numeric(out["point_x"], errors="coerce")
        invalid = (
            out["lat"].isna() | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info(
                "normalize: dropping %d rows with invalid lat/lng "
                "(PHI publishes 0,0 sentinel for geocode failures)",
                int(invalid.sum()),
            )
        out = out.loc[~invalid].copy()

        bad_ts = out["occurred_at"].isna()
        if bad_ts.any():
            self.log.info("normalize: dropping %d rows with no parseable timestamp",
                          int(bad_ts.sum()))
            out = out.loc[~bad_ts].copy()

        # 4. H3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id from dc_key (PHI case key); fall back to objectid
        for col in ("dc_key", "objectid"):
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
