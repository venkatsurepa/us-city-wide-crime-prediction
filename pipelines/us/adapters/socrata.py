"""
Socrata (SODA) adapter for US crime portals.

Phase 1: Seattle implementation. Other Socrata cities (NYC, Chicago, SF,
Dallas, Cincinnati) are Phase 2.

Cities served by this adapter (post-Phase-0 cohort, 6 of 14):
    NYC, Chicago, SF, Seattle, Dallas, Cincinnati  (Austin dropped at Phase 0).

Endpoint pattern:
    https://<portal>/resource/<dataset-id>.json?$limit=N&$offset=M&$where=...

Auth: optional Socrata app token via env var SOCRATA_APP_TOKEN. Without it
the API still works but is throttled more aggressively (per page tokens
allowed, no concurrency).
"""

from __future__ import annotations

import logging
import os
import re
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
    validate_latlng,
)

LOG = logging.getLogger(__name__)

SOCRATA_PAGE_LIMIT_DEFAULT = 50_000

# NIBRS codes whose Seattle SPD policy is "no spatial publication"
# (Rape/Murder family — small per-category mask).
# Per us_data_audit_v1.md row 5: "Rape/Murder excluded from spatial".
_SEATTLE_NO_GEO_NIBRS_CODES: frozenset[str] = frozenset({
    "09A",  # Murder & Nonnegligent Manslaughter
    "09B",  # Negligent Manslaughter
    "09C",  # Justifiable Homicide
    "11A",  # Rape
    "11B",  # Sodomy
    "11C",  # Sexual Assault With An Object
    "11D",  # Fondling
    "36A",  # Incest
    "36B",  # Statutory Rape
})

# Maps the NIBRS mapping CSV's human-readable unified_category label to the
# snake_case slug enforced by the unified-events validator.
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


def _load_nibrs_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/nibrs_groupA_to_unified.csv -> {nibrs_code -> slug}."""
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "nibrs_groupA_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        code = str(r["nibrs_offense_code"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[code] = slug
    return out


def _normalize_iucr(code: str) -> str:
    """Normalize an IUCR code for lookup matching.

    CPD raw dataset publishes 4-char zero-padded IUCR (e.g. '0460', '031A').
    IUCR lookup table publishes 3-char-or-alphanumeric (e.g. '460', '031A').
    Strip leading zeros on both sides. Empty string after strip = invalid.
    """
    s = (code or "").strip().lstrip("0")
    return s


def _load_dal_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/dal_offense_to_unified.csv -> {nibrs_code -> slug}.

    OOS_admin / OOS_spec_omit map to None (drop in normalize).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "dal_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#", keep_default_na=False)
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        code = str(r["dal_nibrs_code"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[code] = slug
    return out


def _load_nyc_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/nyc_offense_to_unified.csv -> {ky_cd_str -> slug}.

    Key is stringified ky_cd (numeric NYPD key code).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "nyc_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#", keep_default_na=False)
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        # ky_cd is numeric; normalize as string (strip any decimal artifacts)
        raw = str(r["nyc_ky_cd"]).strip()
        if "." in raw:
            raw = raw.split(".")[0]
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[raw] = slug
    return out


def _load_sfo_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/sfo_offense_to_unified.csv -> {incident_category -> slug}.

    OOS_admin / OOS_spec_omit map to None (drop in normalize).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "sfo_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#", keep_default_na=False)
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        cat = str(r["sfo_incident_category"]).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(str(r["unified_category"]).strip())
        if slug:
            out[cat] = slug
    return out


def _load_chi_iucr_mapping(mapping_csv_path: Path | None = None) -> tuple[
    dict[str, str], dict[tuple[str, str], str]
]:
    """Load mappings/chi_iucr_to_unified.csv.

    Returns (iucr_lookup, desc_lookup).
      iucr_lookup: {normalized_iucr -> slug or None for OOS}
      desc_lookup: {(primary_desc_upper, secondary_desc_upper) -> slug or None}

    OOS_admin and OOS_spec_omit map to None (drop row in normalize).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "chi_iucr_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#")
    iucr_lookup: dict[str, str] = {}
    desc_lookup: dict[tuple[str, str], str] = {}
    for _, r in df.iterrows():
        iucr = _normalize_iucr(str(r.get("iucr", "")))
        primary = str(r.get("primary_description", "")).strip().upper()
        secondary = str(r.get("secondary_description", "")).strip().upper()
        unified = str(r.get("unified_category", "")).strip()
        slug = _UNIFIED_LABEL_TO_SLUG.get(unified)
        if slug:
            if iucr:
                iucr_lookup[iucr] = slug
            desc_lookup[(primary, secondary)] = slug
        # OOS_* rows not added — normalize() drops them
    return iucr_lookup, desc_lookup


class SocrataAdapter(BaseAdapter):
    """Socrata Open Data API (SODA) adapter, generic.

    Per-city subclasses provide normalize().
    """

    def __init__(self, config: AdapterConfig, page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT) -> None:
        super().__init__(config)
        self.page_limit = page_limit
        self.app_token = os.environ.get("SOCRATA_APP_TOKEN")

    # -------------------------------------------------------------- fetch
    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Page through the SODA endpoint using $limit + $offset.

        Filters on `config.date_field` for the [since, until) window via
        a SoQL $where clause. Returns the raw source-schema DataFrame
        (all columns the endpoint returns).
        """
        headers = {"X-App-Token": self.app_token} if self.app_token else {}
        date_field = self.config.date_field
        where = (
            f"{date_field} >= '{since.strftime('%Y-%m-%dT%H:%M:%S')}' "
            f"AND {date_field} < '{until.strftime('%Y-%m-%dT%H:%M:%S')}'"
        )
        offset = 0
        pages: list[pd.DataFrame] = []
        while True:
            params = {
                "$where": where,
                "$limit": self.page_limit,
                "$offset": offset,
                "$order": date_field,
            }
            resp = http_get_with_retry(
                self.config.endpoint_url, params=params, headers=headers, timeout=180,
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    f"SODA GET failed: {resp.status_code} {resp.text[:200]}"
                )
            records = resp.json()
            if not records:
                break
            page_df = pd.DataFrame.from_records(records)
            pages.append(page_df)
            self.log.info(
                "fetched page: rows=%d offset=%d (since=%s until=%s)",
                len(page_df), offset, since, until,
            )
            if len(page_df) < self.page_limit:
                break
            offset += self.page_limit
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    # ----------------------------------------------------------- normalize
    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError("Use a per-city subclass (e.g. SeattleAdapter)")


def _stamp_unified_columns(
    out: pd.DataFrame, log: logging.Logger
) -> pd.DataFrame:
    """Apply the unified-events dtype cast at the end of a normalize() body.

    Raises on type-coercion failure with a clear error message.
    """
    cols = list(UNIFIED_EVENTS_DTYPES.keys())
    out = out[cols].copy()
    for col, dtype in UNIFIED_EVENTS_DTYPES.items():
        try:
            out[col] = out[col].astype(dtype)
        except (TypeError, ValueError) as exc:
            log.error("normalize: dtype cast failed for %s: %s", col, exc)
            raise
    return out


class SeattleAdapter(SocrataAdapter):
    """Seattle Police Department crime reports — Socrata `tazs-3rd5`.

    Source schema (relevant columns):
      report_number, offense_id, offense_date, report_date_time,
      nibrs_offense_code, nibrs_offense_code_description, latitude, longitude
    """

    NO_GEO_NIBRS_CODES = _SEATTLE_NO_GEO_NIBRS_CODES

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit)
        self._nibrs_to_unified = _load_nibrs_mapping(mapping_csv_path)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Seattle SPD -> unified-events schema.

        Returns the geo-resolved events DataFrame. The no-geo subset is
        stored on the instance at `self.no_geo_df` for the caller to write
        separately.
        """
        if df.empty:
            self.no_geo_df = pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))
            return self.no_geo_df.copy()

        out = df.copy()
        out["nibrs_offense_code"] = out["nibrs_offense_code"].astype("string").str.strip()

        # 1. type_unified
        out["type_unified"] = out["nibrs_offense_code"].map(self._nibrs_to_unified)
        out["type_local"] = out["nibrs_offense_code"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "nibrs_offense_code"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) rows with unmapped NIBRS code; "
                "codes: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                unmapped_codes,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at / reported_at (city-local naive -> UTC)
        out["occurred_at"] = to_utc(out["offense_date"], self.config.city_local_tz)
        if "report_date_time" in out.columns:
            out["reported_at"] = to_utc(out["report_date_time"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng coercion
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
        out["lng"] = pd.to_numeric(out["longitude"], errors="coerce")

        # 4. Split: no-geo (Rape/Murder per SPD policy) vs geo-resolved
        invalid_latlng = (
            out["lat"].isna()
            | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        no_geo_mask = invalid_latlng & out["nibrs_offense_code"].isin(
            self.NO_GEO_NIBRS_CODES
        )
        no_geo = out.loc[no_geo_mask].copy()
        # Drop other invalid lat/lng rows (geocode failures NOT in the
        # no-geo policy code-list). Logged but not preserved — these are
        # geocoder errors per the operator brief, not policy redactions.
        other_invalid_n = int((invalid_latlng & ~no_geo_mask).sum())
        if other_invalid_n:
            self.log.info(
                "normalize: dropping %d rows with invalid lat/lng outside policy mask",
                other_invalid_n,
            )
        out = out.loc[~invalid_latlng].copy()

        # 5. h3_r9 / h3_r8 for geo-resolved
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 6. incident_id from offense_id (preferred — unique per offense row)
        # falling back to report_number when offense_id is null.
        for col in ("offense_id", "report_number"):
            if col in out.columns:
                src = col
                break
        out["incident_id"] = out[src].astype("string")
        if src == "offense_id" and out["incident_id"].isna().any():
            out.loc[out["incident_id"].isna(), "incident_id"] = (
                out.loc[out["incident_id"].isna(), "report_number"].astype("string")
            )

        # 7. Common fields
        out = self.stamp_common_fields(out)

        # 8. Build no-geo DataFrame in unified schema (h3 cells left empty)
        if len(no_geo):
            no_geo_unified = no_geo.copy()
            no_geo_unified["h3_r9"] = pd.NA
            no_geo_unified["h3_r8"] = pd.NA
            # Fill in placeholder lat/lng = NaN (validator forbids null lat/lng
            # so the no-geo DF is *not* expected to validate; we write it
            # alongside the geo parquet for completeness and audit).
            no_geo_unified["lat"] = pd.NA
            no_geo_unified["lng"] = pd.NA
            for col in ("incident_id",):
                if col in no_geo.columns:
                    continue
            for col in ("offense_id", "report_number"):
                if col in no_geo_unified.columns:
                    no_geo_unified["incident_id"] = no_geo_unified[col].astype("string")
                    break
            no_geo_unified = self.stamp_common_fields(no_geo_unified)
            self.no_geo_df = no_geo_unified
        else:
            self.no_geo_df = pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        # 9. Final-month partial-bin filter (four-city §3.4) on geo-resolved
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        return _stamp_unified_columns(out, self.log)


class ChicagoAdapter(SocrataAdapter):
    """Chicago Crimes — Socrata `ijzp-q8t2`. CPD IUCR-coded events 2001-present.

    Source schema (relevant columns):
      id, case_number, date (occurrence, ISO), updated_on,
      iucr (4-char zero-padded), primary_type, description,
      fbi_code, latitude, longitude, block, location_description

    Coordinate publication: block-centroid (hundred-block addresses;
    CPD policy is "addresses shown at block level only"). At Phase 2.1
    inventory the IUCR field is the primary lookup key; (primary_type,
    description) is a defensive backup match per operator instruction.

    Window: `date` field (occurrence date). 7-day publishing lag noted
    in registry (freshness_sla_seconds=1209600) but doesn't affect the
    36-month window since the 28-day partial-bin filter handles it.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit)
        self._iucr_lookup, self._desc_lookup = _load_chi_iucr_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()

        # 1. type_unified via IUCR primary lookup, (primary_type, description) backup
        out["iucr_norm"] = out["iucr"].astype("string").map(_normalize_iucr)
        out["primary_norm"] = out["primary_type"].astype("string").str.strip().str.upper()
        out["secondary_norm"] = out["description"].astype("string").str.strip().str.upper()

        # Primary: IUCR-keyed lookup
        out["type_unified"] = out["iucr_norm"].map(self._iucr_lookup)

        # Backup: where IUCR-lookup missed, try (primary, secondary) desc lookup
        miss_mask = out["type_unified"].isna()
        if miss_mask.any():
            backup = list(zip(
                out.loc[miss_mask, "primary_norm"],
                out.loc[miss_mask, "secondary_norm"],
            ))
            out.loc[miss_mask, "type_unified"] = [
                self._desc_lookup.get(key) for key in backup
            ]
            n_rescued = int(miss_mask.sum() - out["type_unified"].isna().sum())
            if n_rescued:
                self.log.info(
                    "normalize: desc-lookup rescued %d rows missed by IUCR lookup",
                    n_rescued,
                )

        out["type_local"] = out["iucr_norm"]

        # Drop unmapped (= OOS_admin / OOS_spec_omit / never-seen-IUCR)
        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        # Track per-IUCR counts for the unmapped log
        unmapped_codes = (
            out.loc[unmapped_mask, "iucr_norm"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped IUCR rows; top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: CPD `date` field is city-local naive (Chicago = America/Chicago)
        out["occurred_at"] = to_utc(out["date"], self.config.city_local_tz)
        # reported_at: CPD has `updated_on` which is when the record was last
        # updated in their RMS — closer to report-date than nothing.
        if "updated_on" in out.columns:
            out["reported_at"] = to_utc(out["updated_on"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng coercion
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
        out["lng"] = pd.to_numeric(out["longitude"], errors="coerce")

        invalid = (
            out["lat"].isna()
            | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info(
                "normalize: dropping %d rows with invalid lat/lng (CPD block-centroid; "
                "geocode-fail rows show null/0,0)", int(invalid.sum()),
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

        # 5. incident_id from CPD `id` (record-level PK, unique)
        out["incident_id"] = out["id"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        return _stamp_unified_columns(out, self.log)


def _drop_partial_final_month(
    df: pd.DataFrame, min_days: int = 28, tz: str = "UTC",
    log: logging.Logger = LOG,
) -> pd.DataFrame:
    """Drop final calendar month if its observed day-span is < `min_days`."""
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


class SFOAdapter(SocrataAdapter):
    """San Francisco Police — Socrata `wg3w-h783` (2018 to present).

    Source schema (relevant columns; verified 2026-05-17 T-SFO):
      row_id                  string
      incident_datetime       calendar_date   occurrence dt (city-local naive)
      report_datetime         calendar_date   report dt
      incident_id             string
      incident_number         string
      incident_code           string          numeric code (not the mapping key)
      incident_category       string          50 distinct vals (MAPPING KEY)
      incident_subcategory    string          aggravated split lives here
      incident_description    string          finer narrative
      latitude, longitude     number          WGS84
      point                   point           GeoJSON point (redundant)

    Phase 2.3 inventory: 50 distinct incident_category values in the
    36-month window (~323k rows pre-normalize). The category 'Assault'
    holds both Simple Assault (~42k) and Aggravated Assault (~25k)
    distinguished by incident_subcategory; the (category=Sex Offense,
    subcategory=Prostitution) tuple is also rerouted in normalize.

    Mapping: `mappings/sfo_offense_to_unified.csv`.

    Anonymization: intersection-snap (k-anonymity threshold of 12 premise
    addresses per intersection — see SFDigitalServices explainer).
    spatial_uncertainty_m=100 per registry.cities SFO.
    """

    # Subcategory rerouting tuples (incident_category, incident_subcategory) -> slug.
    # These OVERRIDE the category-level mapping when matched.
    _SUBCATEGORY_OVERRIDES: dict[tuple[str, str], str] = {
        ("Assault", "Aggravated Assault"): "aggravated_assault",
        ("Sex Offense", "Prostitution"): "drug_weapon_public_order",
    }

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit)
        self._category_to_unified = _load_sfo_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["incident_category"] = out["incident_category"].astype("string").fillna("").str.strip()
        out["incident_subcategory"] = (
            out.get("incident_subcategory", pd.Series([""] * len(out), index=out.index))
            .astype("string").fillna("").str.strip()
        )

        # 1. category-level mapping
        out["type_unified"] = out["incident_category"].map(self._category_to_unified)
        # 2. subcategory override (Aggravated Assault, Prostitution-under-Sex-Offense)
        for (cat, sub), slug in self._SUBCATEGORY_OVERRIDES.items():
            mask = (out["incident_category"] == cat) & (out["incident_subcategory"] == sub)
            if mask.any():
                out.loc[mask, "type_unified"] = slug
        out["type_local"] = out["incident_category"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "incident_category"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped incident_category rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 3. occurred_at / reported_at
        out["occurred_at"] = to_utc(out["incident_datetime"], self.config.city_local_tz)
        if "report_datetime" in out.columns:
            out["reported_at"] = to_utc(out["report_datetime"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 4. lat/lng coercion + invalid drop
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
        out["lng"] = pd.to_numeric(out["longitude"], errors="coerce")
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

        # 5. H3
        out["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(out["lat"], out["lng"])]
        out["h3_r8"] = [h3.cell_to_parent(c, 8) for c in out["h3_r9"]]

        # 6. incident_id from SFPD row_id (per-row PK, unique)
        for col in ("row_id", "incident_id", "incident_number"):
            if col in out.columns:
                out["incident_id"] = out[col].astype("string")
                break

        # 7. Common fields
        out = self.stamp_common_fields(out)

        # 8. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        return _stamp_unified_columns(out, self.log)


def _month_chunks(since: datetime, until: datetime):
    """Yield (chunk_since, chunk_until) one calendar month at a time."""
    cur = datetime(since.year, since.month, 1, tzinfo=since.tzinfo)
    while cur < until:
        if cur.month == 12:
            nxt = datetime(cur.year + 1, 1, 1, tzinfo=cur.tzinfo)
        else:
            nxt = datetime(cur.year, cur.month + 1, 1, tzinfo=cur.tzinfo)
        yield max(cur, since), min(nxt, until)
        cur = nxt


class DallasAdapter(SocrataAdapter):
    """Dallas PD — Socrata `qv6i-rri7` (Police Incidents, RMS June-2014+).

    Source schema (verified 2026-05-17 T-DAL):
      incidentnum         text     per-incident PK ("123456-2020" form)
      servnumid           text     service number id
      date1               text     occurrence date (string, "YYYY-MM-DD HH:MM:SS")
      year1, month1, day1 various  redundant date parts
      time1               text     HH:MM:SS occurrence time
      reporteddate        text     report timestamp string
      x_coordinate        number   Texas State Plane (NOT WGS84)
      y_cordinate         number   Texas State Plane (typo preserved in source)
      geocoded_column     location nested {latitude, longitude, human_address}
      nibrs_code          text     RAW NIBRS Group A code (e.g. 09A, 13B, 23F);
                                   also Group B 90A-Z, 999 admin sentinel, null
      nibrs_crime         text     NIBRS Group A name (cross-check; not mapped on)
      ucr_offense, type, offincident — other code fields (not used as primary)

    DAL is the second cohort city publishing raw NIBRS Group A codes
    (alongside SEA via nibrs_offense_code). Mapping reuses NIBRS taxonomy
    with DAL-specific OOS_admin overlays for 999 / 90A-Z / null (see
    dal_offense_to_unified.csv header).

    Spatial: 9-decimal lat/lng via geocoded_column (verified Phase 0).
    spatial_uncertainty_m = 30 (point per registry.cities DAL).

    Date field: `date1` is the occurrence date (string). The adapter
    fetches with $where on date1 and parses to UTC in normalize.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT,
        mapping_csv_path: Path | None = None,
    ) -> None:
        super().__init__(config, page_limit)
        self._nibrs_to_unified = _load_dal_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Override base fetch — dallasopendata.com Socrata is slow at deep
        $offset paging (T-DAL probe: 50k page caused 60s timeout; 10k page
        timed out after 9 pages). Chunk by calendar month: each chunk is
        ~11k rows for the 36-month window (~408k total), well under the
        page-limit threshold. No $offset usage needed at all.
        """
        headers = {"X-App-Token": self.app_token} if self.app_token else {}
        date_field = self.config.date_field
        pages: list[pd.DataFrame] = []
        for chunk_since, chunk_until in _month_chunks(since, until):
            where = (
                f"{date_field} >= '{chunk_since.strftime('%Y-%m-%dT%H:%M:%S')}' "
                f"AND {date_field} < '{chunk_until.strftime('%Y-%m-%dT%H:%M:%S')}'"
            )
            offset = 0
            chunk_rows = 0
            while True:
                params = {
                    "$where": where,
                    "$limit": self.page_limit,
                    "$offset": offset,
                    "$order": date_field,
                }
                resp = http_get_with_retry(
                    self.config.endpoint_url, params=params, headers=headers, timeout=180,
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"SODA GET failed: {resp.status_code} {resp.text[:200]}"
                    )
                records = resp.json()
                if not records:
                    break
                page_df = pd.DataFrame.from_records(records)
                pages.append(page_df)
                chunk_rows += len(page_df)
                if len(page_df) < self.page_limit:
                    break
                offset += self.page_limit
            self.log.info(
                "fetched month chunk [%s, %s): rows=%d",
                chunk_since.date(), chunk_until.date(), chunk_rows,
            )
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["nibrs_code"] = out["nibrs_code"].astype("string").fillna("").str.strip()
        # Recode null/empty nibrs_code to DPD's "999 MISCELLANEOUS" sentinel.
        # 2,943 rows in the 36-month window have nibrs_code IS NULL upstream;
        # they share the same OOS_admin disposition as the explicit 999 code
        # per the mapping CSV header note. Recoding here keeps Bucket C at
        # 0% rather than mis-classifying admin rows as taxonomy gaps.
        out["nibrs_code"] = out["nibrs_code"].where(out["nibrs_code"] != "", "999")

        out["type_unified"] = out["nibrs_code"].map(self._nibrs_to_unified)
        out["type_local"] = out["nibrs_code"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "nibrs_code"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped nibrs_code rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: date1 is "YYYY-MM-DD HH:MM:SS" naive-string
        out["occurred_at"] = to_utc(out["date1"], self.config.city_local_tz)
        if "reporteddate" in out.columns:
            out["reported_at"] = to_utc(out["reporteddate"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng — geocoded_column is nested dict {latitude, longitude}
        # Socrata serializes location-typed columns as dicts in JSON
        def _lat(v):
            if isinstance(v, dict): return v.get("latitude")
            return None
        def _lng(v):
            if isinstance(v, dict): return v.get("longitude")
            return None
        if "geocoded_column" in out.columns:
            out["lat"] = pd.to_numeric(out["geocoded_column"].map(_lat), errors="coerce")
            out["lng"] = pd.to_numeric(out["geocoded_column"].map(_lng), errors="coerce")
        else:
            out["lat"] = pd.Series(pd.NA, index=out.index)
            out["lng"] = pd.Series(pd.NA, index=out.index)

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

        # 5. incident_id from incidentnum (per-incident PK); fall back servnumid
        for col in ("incidentnum", "servnumid"):
            if col in out.columns:
                out["incident_id"] = out[col].astype("string")
                break

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        return _stamp_unified_columns(out, self.log)


class NYCAdapter(SocrataAdapter):
    """NYC NYPD Complaint Data — Socrata `qgea-i56i` (Historic) +
    `5uac-w243` (YTD). The historic dataset ends at 2025-12-31 in its
    current build; YTD covers the current calendar year.

    The adapter's fetch() takes an optional list of `dataset_ids` passed
    via `config.extra["socrata_datasets"]`; each is paged independently
    and the results are concatenated. The default endpoint_url is the
    historic dataset; the YTD dataset overrides it per-page.

    Source schema (relevant; both datasets share):
      cmplnt_num           text     per-complaint PK (MAPPING PK)
      cmplnt_fr_dt         calendar_date  occurrence date (DATE FIELD)
      cmplnt_fr_tm         text     HH:MM:SS occurrence time
      rpt_dt               calendar_date  report date
      ky_cd                number   NYPD key code (MAPPING KEY)
      ofns_desc            text     NYPD offense description (verbatim;
                                    not used as primary mapping key)
      pd_cd, pd_desc       number/text  finer NYPD codes (not used)
      latitude, longitude  number   WGS84
      lat_lon              location nested

    Mapping: `mappings/nyc_offense_to_unified.csv` keyed on ky_cd (as
    string). ~70 codes covering NYS PL + Admin Code + Other State Laws +
    NYC Health Code + traffic.

    Spatial: ~50m midblock anonymization per NYPD Incident Level Data
    Footnotes.
    """

    def __init__(
        self,
        config: AdapterConfig,
        page_limit: int = SOCRATA_PAGE_LIMIT_DEFAULT,
        mapping_csv_path: Path | None = None,
        dataset_endpoints: list[str] | None = None,
    ) -> None:
        super().__init__(config, page_limit)
        self._ky_to_unified = _load_nyc_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}
        # If multi-dataset, override fetch endpoint per call
        self.dataset_endpoints = dataset_endpoints or [config.endpoint_url]

    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Union over multiple Socrata dataset endpoints (Historic + YTD)."""
        headers = {"X-App-Token": self.app_token} if self.app_token else {}
        date_field = self.config.date_field
        where = (
            f"{date_field} >= '{since.strftime('%Y-%m-%dT%H:%M:%S')}' "
            f"AND {date_field} < '{until.strftime('%Y-%m-%dT%H:%M:%S')}'"
        )
        pages: list[pd.DataFrame] = []
        for endpoint in self.dataset_endpoints:
            self.log.info("fetching endpoint: %s", endpoint)
            offset = 0
            while True:
                params = {
                    "$where": where,
                    "$limit": self.page_limit,
                    "$offset": offset,
                    "$order": date_field,
                }
                resp = http_get_with_retry(
                    endpoint, params=params, headers=headers, timeout=120,
                )
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"SODA GET failed: {resp.status_code} {resp.text[:200]} url={endpoint}"
                    )
                records = resp.json()
                if not records:
                    break
                page_df = pd.DataFrame.from_records(records)
                pages.append(page_df)
                self.log.info(
                    "fetched page: rows=%d offset=%d endpoint=%s",
                    len(page_df), offset, endpoint,
                )
                if len(page_df) < self.page_limit:
                    break
                offset += self.page_limit
        if not pages:
            return pd.DataFrame()
        return pd.concat(pages, ignore_index=True)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        # ky_cd is numeric in source but may arrive as int/str depending on dataset
        out["ky_cd_str"] = (
            out["ky_cd"].astype("string").fillna("").str.strip()
            .str.replace(r"\.0+$", "", regex=True)
        )

        out["type_unified"] = out["ky_cd_str"].map(self._ky_to_unified)
        out["type_local"] = out["ky_cd_str"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "ky_cd_str"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped ky_cd rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at: combine cmplnt_fr_dt + cmplnt_fr_tm if both available
        # cmplnt_fr_dt is ISO date string from Socrata (e.g. "2024-01-15T00:00:00.000")
        # cmplnt_fr_tm is "HH:MM:SS" string
        dt_str = out["cmplnt_fr_dt"].astype("string").fillna("")
        # Strip time component if present, then concatenate with cmplnt_fr_tm
        dt_str = dt_str.str.replace(r"T.*$", "", regex=True)
        tm_str = (
            out.get("cmplnt_fr_tm", pd.Series([""] * len(out), index=out.index))
            .astype("string").fillna("00:00:00")
        )
        # Compose YYYY-MM-DD HH:MM:SS
        composed = dt_str + " " + tm_str
        out["occurred_at"] = to_utc(composed, self.config.city_local_tz)

        # reported_at: rpt_dt
        if "rpt_dt" in out.columns:
            out["reported_at"] = to_utc(out["rpt_dt"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
        out["lng"] = pd.to_numeric(out["longitude"], errors="coerce")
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

        # 5. incident_id from cmplnt_num
        out["incident_id"] = out["cmplnt_num"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        return _stamp_unified_columns(out, self.log)
