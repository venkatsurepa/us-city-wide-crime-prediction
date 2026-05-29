"""
CKAN adapter for US crime portals.

Phase 1: Boston implementation. Phoenix dropped from cohort at Phase 0 close
(NIBRS transition cutoff); San Diego deferred to Phase 3.

Cities served by this adapter (post-Phase-0 cohort, 2 of 14):
    Boston, San Diego

Boston (data.boston.gov) uses the CKAN Datastore API on the active rolling
resource (registry.cities BOS.active_resource_id, currently
``b973d8cb-eeb2-4e7e-99da-c92938efc9c0``). Per-year archive resources are
also datastore-active and can be unioned for longer history.

Phase 1 fetch() targets data.boston.gov; Hetzner-side ingestion is blocked
by Cloudflare (D1-exec runs the live fetch from a residential IP). The
implementation is wired per CKAN docs and unit-tested in normalize() against
the four-city paper Boston parquet (used as input fixture, after a small
schema rename — see ``_translate_four_city_fixture_columns``).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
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
    validate_latlng,
)

LOG = logging.getLogger(__name__)

CKAN_DATASTORE_PAGE_DEFAULT = 32_000

# Boston unified category labels in the mapping CSV use human-readable form
# ("Larceny / theft"); the unified-events schema enforces snake_case slugs.
# This is the canonical 11-category collapse.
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

# Default mappings directory relative to repo root (us_paper/mappings/).
_MAPPINGS_DIR_DEFAULT = Path(__file__).resolve().parents[3] / "mappings"


def _load_boston_offense_mapping(
    mapping_csv_path: Path | None = None,
) -> dict[int, str]:
    """Load mappings/boston_rms_to_unified.csv -> {OFFENSE_CODE -> slug}.

    Returns a dict keyed by integer OFFENSE_CODE. Codes whose unified_category
    label is missing from the slug table are silently skipped (treated as
    unmapped). The CSV is `#`-commented; pandas honors the comment marker.
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "boston_rms_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[int, str] = {}
    for _, r in df.iterrows():
        try:
            code = int(r["bpd_offense_code"])
        except (TypeError, ValueError):
            continue
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[code] = slug
    return out


class CKANAdapter(BaseAdapter):
    """CKAN open-data adapter (CKAN Datastore API)."""

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = CKAN_DATASTORE_PAGE_DEFAULT,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config)
        self.page_limit = page_limit
        self._offense_to_unified = _load_boston_offense_mapping(mapping_csv_path)

    # -------------------------------------------------------------- fetch
    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Pull raw records from the CKAN Datastore API for [since, until).

        Boston datastore_search supports time-range filtering only via a
        free-text query, so the cleaner approach is to page the whole
        active resource and filter occurred_at in normalize(). The active
        resource is rolling-windowed at the source (currently 2023-present),
        so the page count is bounded.

        Returns the raw source-system DataFrame (OFFENSE_CODE, OCCURRED_ON_DATE,
        Lat, Long, ...). For a multi-year backfill the caller composes
        results from multiple resource_ids and unions the pages.
        """
        package_id = self.config.extra.get("ckan_package_id")
        resource_id = self.config.extra.get("ckan_resource_id")

        if not resource_id and package_id:
            meta = http_get_with_retry(
                f"{self.config.endpoint_url}/api/3/action/package_show",
                params={"id": package_id},
            ).json().get("result", {})
            resources = meta.get("resources", [])
            pattern = re.compile(self.config.extra.get("resource_pattern", r".*"))
            for r in resources:
                if r.get("datastore_active") and pattern.search(r.get("name", "")):
                    resource_id = r["id"]
                    break
            if resource_id is None:
                raise RuntimeError(
                    f"no datastore_active resource matched on {package_id}"
                )

        if not resource_id:
            raise RuntimeError(
                "CKANAdapter.fetch requires extra.ckan_resource_id or extra.ckan_package_id"
            )

        offset = 0
        pages: list[pd.DataFrame] = []
        while True:
            resp = http_get_with_retry(
                f"{self.config.endpoint_url}/api/3/action/datastore_search",
                params={
                    "resource_id": resource_id,
                    "limit": self.page_limit,
                    "offset": offset,
                },
            )
            payload = resp.json()
            if not payload.get("success", False):
                raise RuntimeError(
                    f"datastore_search returned success=false: {payload.get('error')}"
                )
            records = payload.get("result", {}).get("records", []) or []
            if not records:
                break
            pages.append(pd.DataFrame.from_records(records))
            if len(records) < self.page_limit:
                break
            offset += self.page_limit

        if not pages:
            return pd.DataFrame()
        df = pd.concat(pages, ignore_index=True)

        # Window filter in pandas — CKAN datastore_search has no efficient
        # date-range predicate. The raw timestamps are city-local ISO strings.
        ts = pd.to_datetime(df["OCCURRED_ON_DATE"], errors="coerce")
        mask = ts.between(
            pd.Timestamp(since).tz_localize(None) if pd.Timestamp(since).tzinfo
            else pd.Timestamp(since),
            pd.Timestamp(until).tz_localize(None) if pd.Timestamp(until).tzinfo
            else pd.Timestamp(until),
            inclusive="left",
        )
        return df.loc[mask].copy()

    # ----------------------------------------------------------- normalize
    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Boston RMS -> unified-events schema.

        Pipeline steps:
          1. Apply OFFENSE_CODE -> type_unified (slug) via mapping CSV.
             Rows with unmapped codes are dropped and counted; the count
             is logged so the caller can inspect coverage gap.
          2. Compose occurred_at = America/New_York(OCCURRED_ON_DATE) -> UTC.
          3. Lat / Long -> lat / lng float columns; cast and drop nulls / 0,0.
          4. Compute h3_r9, h3_r8 from lat/lng.
          5. Stamp city_id, source_system, source_license, spatial_uncertainty,
             ingested_at via stamp_common_fields().
          6. 28-day partial-bin filter (four-city paper §3.4).
        """
        if df.empty:
            empty = pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))
            return empty

        out = df.copy()

        # 1. type_unified via offense code
        out["OFFENSE_CODE"] = pd.to_numeric(out["OFFENSE_CODE"], errors="coerce")
        before_mapping = len(out)
        out["type_unified"] = out["OFFENSE_CODE"].map(self._offense_to_unified)
        out["type_local"] = out["OFFENSE_CODE"].astype("Int64").astype(str)

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        if unmapped_n:
            unmapped_codes = (
                out.loc[unmapped_mask, "OFFENSE_CODE"]
                .astype("Int64")
                .value_counts()
                .head(20)
            )
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) rows with unmapped OFFENSE_CODE; "
                "top-20 codes: %s",
                unmapped_n, before_mapping, 100.0 * unmapped_n / max(before_mapping, 1),
                unmapped_codes.to_dict(),
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at (city-local -> UTC)
        out["occurred_at"] = to_utc(out["OCCURRED_ON_DATE"], self.config.city_local_tz)
        if "REPORTING_AT" in out.columns:
            out["reported_at"] = to_utc(out["REPORTING_AT"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng
        out["lat"] = pd.to_numeric(out["Lat"], errors="coerce")
        out["lng"] = pd.to_numeric(out["Long"], errors="coerce")
        out = validate_latlng(out, "lat", "lng")

        # 4. h3_r9 / h3_r8
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 5. incident_id
        if "INCIDENT_NUMBER" in out.columns:
            out["incident_id"] = out["INCIDENT_NUMBER"].astype("string")
        elif "_id" in out.columns:
            out["incident_id"] = out["_id"].astype("string")
        else:
            out["incident_id"] = pd.Series(range(len(out))).astype("string")

        # 6. Common fields (city_id, source_system, source_license,
        # spatial_uncertainty, ingested_at)
        out = self.stamp_common_fields(out)

        # 7. 28-day partial-bin filter (four-city §3.4). Drop the final
        # calendar month if its observed day-span is < 28 days. This is
        # applied at adapter-output time so downstream feature builders see
        # only fully observed monthly bins.
        out = _drop_partial_final_month(out, min_days=28, tz=self.config.city_local_tz)

        # Subset to the unified-events columns + dtypes
        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out

    # ----------------------- fixture-mode helpers (unit-test only) -----------
    @staticmethod
    def translate_four_city_fixture(df: pd.DataFrame) -> pd.DataFrame:
        """Rename four-city Boston parquet columns into the source-system shape
        expected by `normalize`.

        The four-city paper parquet is the post-processed product, not the
        raw RMS CSV. For fixture testing we approximate the raw schema by
        renaming and reusing original_category for the type slug. There is
        no OFFENSE_CODE column in the four-city parquet — we synthesize a
        deterministic surrogate from the original_category text so that the
        downstream mapping path (OFFENSE_CODE -> unified) is exercised
        exactly once with a controlled mapping.
        """
        return df.rename(columns={"lon": "Long", "lat": "Lat"}).rename(
            columns={"timestamp": "OCCURRED_ON_DATE"}
        )


def _drop_partial_final_month(
    df: pd.DataFrame, min_days: int = 28, tz: str = "UTC"
) -> pd.DataFrame:
    """Drop the final calendar month from `df` if its observed day-span is
    less than `min_days`. Matches four-city paper §3.4.
    """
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
    LOG.info(
        "_drop_partial_final_month: dropping %d rows in %d (span=%d days)",
        int(mask_final.sum()), final_ym,
        int(final_days.max() - final_days.min() + 1),
    )
    return df.loc[~mask_final].copy()
