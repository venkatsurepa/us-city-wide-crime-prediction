"""
Bulk CSV adapter for US crime portals.

Phase 2.5 production implementation (replaces non-existent Phase 0 stub).

Cities served by this adapter (post-Phase 2.4 cohort, 2 of 13):
    San Diego (SAN) — Pattern A (per-year CSVs)
    Atlanta   (ATL) — Pattern B (single rotating bulk CSV); DEFERRED at
                      Phase 2.5 because the canonical bulk-CSV URL is
                      not discoverable from Hetzner — APD publishes via
                      a JS-rendered Hub Page (opendata.atlantapd.org)
                      and atlantapd.org/documents/* paths return 403.
                      Pattern B is implemented for future use once a
                      stable URL or headless-browser fetch path is in
                      place.

Two source patterns:

Pattern A: Per-year CSV files at predictable URLs
  - Source URLs constructed from a base + year template (e.g.
    https://seshat.datasd.org/police_nibrs/pd_nibrs_{year}_datasd.csv).
  - fetch() iterates over the years that overlap the requested window,
    downloads each CSV, filters by date_field on the parsed DataFrame.

Pattern B: Single rotating bulk CSV at a stable URL
  - Source URL is a single CSV that contains a rolling historical
    window. fetch() downloads once and filters by date_field.

Both patterns share the same normalize()/validate() contract with the
rest of the adapter framework. Per-city subclasses (e.g.
SanDiegoAdapter) implement normalize() against the per-source schema.
"""

from __future__ import annotations

import io
import logging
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


def _load_san_mapping(mapping_csv_path: Path | None = None) -> dict[str, str]:
    """Load mappings/san_offense_to_unified.csv -> {ibr_offense -> slug}.

    OOS_admin / OOS_spec_omit map to None (drop in normalize).
    """
    if mapping_csv_path is None:
        mapping_csv_path = _MAPPINGS_DIR_DEFAULT / "san_offense_to_unified.csv"
    df = pd.read_csv(mapping_csv_path, comment="#", keep_default_na=False)
    out: dict[str, str] = {}
    for _, r in df.iterrows():
        code = str(r["san_ibr_offense"]).strip()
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


class BulkCSVAdapter(BaseAdapter):
    """Generic bulk-CSV adapter, base class for per-city subclasses.

    Subclasses provide:
      - normalize(df) -> unified-schema DataFrame
      - csv_urls(since, until) -> list[str] of URLs to download

    Pattern A (per-year files) is implemented via PerYearBulkCSVAdapter.
    Pattern B (single rotating file) is implemented via
    SingleFileBulkCSVAdapter.

    Both flow through the same fetch() machinery: download each URL,
    parse as CSV with pandas, concat, and date-filter against the
    [since, until) window in the source's local timezone.
    """

    def __init__(
        self,
        config: AdapterConfig,
        read_csv_kwargs: dict | None = None,
        http_timeout: int = 600,
    ) -> None:
        super().__init__(config)
        self.read_csv_kwargs = read_csv_kwargs or {}
        self.http_timeout = http_timeout

    def csv_urls(self, since: datetime, until: datetime) -> list[str]:
        """Return the URLs to download for the [since, until) window.

        Per-city subclass MUST override.
        """
        raise NotImplementedError("Per-city subclass must override csv_urls")

    def _filter_window(
        self, df: pd.DataFrame, since: datetime, until: datetime
    ) -> pd.DataFrame:
        """Filter raw DataFrame to [since, until) on config.date_field.

        date_field is parsed as city-local naive string. The boundaries
        are converted to city-local naive for comparison.
        """
        if df.empty:
            return df
        date_col = self.config.date_field
        if date_col not in df.columns:
            self.log.warning("date column %r not in CSV; skipping filter", date_col)
            return df
        ts = pd.to_datetime(df[date_col], errors="coerce")
        # Strip tz if present, compare naive
        if ts.dt.tz is not None:
            ts = ts.dt.tz_convert(None)
        since_naive = pd.Timestamp(since).tz_convert(None) if pd.Timestamp(since).tz else pd.Timestamp(since)
        until_naive = pd.Timestamp(until).tz_convert(None) if pd.Timestamp(until).tz else pd.Timestamp(until)
        mask = ts.between(since_naive, until_naive, inclusive="left")
        out = df.loc[mask].copy()
        self.log.info(
            "_filter_window: %d -> %d rows after [%s, %s) filter on %s",
            len(df), len(out), since_naive, until_naive, date_col,
        )
        return out

    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Download each URL from csv_urls(), parse, concat, window-filter."""
        urls = self.csv_urls(since, until)
        self.log.info("fetch: %d URL(s) to download", len(urls))
        frames: list[pd.DataFrame] = []
        for url in urls:
            self.log.info("downloading %s", url)
            resp = http_get_with_retry(url, timeout=self.http_timeout)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"bulk_csv GET failed: {resp.status_code} {url}"
                )
            df = pd.read_csv(io.BytesIO(resp.content), **self.read_csv_kwargs)
            self.log.info("  parsed %d rows / %d cols", len(df), len(df.columns))
            frames.append(df)
        if not frames:
            return pd.DataFrame()
        raw = pd.concat(frames, ignore_index=True)
        self.log.info("fetched %d total raw rows (pre-window-filter)", len(raw))
        return self._filter_window(raw, since, until)

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError("Per-city subclass must override normalize")


class PerYearBulkCSVAdapter(BulkCSVAdapter):
    """Pattern A: per-year CSV URL template.

    Configure via:
      - url_template: str  Python-format-string with {year}, e.g.
            "https://seshat.datasd.org/police_nibrs/pd_nibrs_{year}_datasd.csv"
      - year_range_inclusive: tuple[int, int] | None
            If provided, restrict to these years (clamped against the
            since/until window's year range).
    """

    def __init__(
        self,
        config: AdapterConfig,
        url_template: str,
        year_range_inclusive: tuple[int, int] | None = None,
        read_csv_kwargs: dict | None = None,
        http_timeout: int = 600,
    ) -> None:
        super().__init__(config, read_csv_kwargs, http_timeout)
        self.url_template = url_template
        self.year_range_inclusive = year_range_inclusive

    def csv_urls(self, since: datetime, until: datetime) -> list[str]:
        y_lo = since.year
        y_hi = until.year if (until.month != 1 or until.day != 1) else until.year - 1
        # until is exclusive; so 2026-05-01 -> need up to 2026, 2026-01-01 -> only 2025
        if until.month == 1 and until.day == 1:
            y_hi = until.year - 1
        else:
            y_hi = until.year
        if self.year_range_inclusive is not None:
            y_lo = max(y_lo, self.year_range_inclusive[0])
            y_hi = min(y_hi, self.year_range_inclusive[1])
        return [self.url_template.format(year=y) for y in range(y_lo, y_hi + 1)]


class SingleFileBulkCSVAdapter(BulkCSVAdapter):
    """Pattern B: single rotating bulk CSV at a stable URL.

    Configure via:
      - url: the single CSV URL.

    Pattern B is implemented for future ATL use; not exercised in
    Phase 2.5 because the ATL bulk-CSV URL is not discoverable from
    Hetzner (Phase 2.5 ATL escalation extension; see
    outputs/atl_escalation_phase25.md).
    """

    def __init__(
        self,
        config: AdapterConfig,
        url: str,
        read_csv_kwargs: dict | None = None,
        http_timeout: int = 600,
    ) -> None:
        super().__init__(config, read_csv_kwargs, http_timeout)
        self.url = url

    def csv_urls(self, since: datetime, until: datetime) -> list[str]:
        return [self.url]


class SanDiegoAdapter(PerYearBulkCSVAdapter):
    """San Diego PD NIBRS — per-year bulk CSVs on seshat.datasd.org.

    Source schema (verified Phase 2.2 + Phase 2.5):
      objectid           int      sequential PK
      nibrs_uniq         string   per-offense unique id (PK)
      case_number        string   per-incident SDPD case number
      occured_on         string   occurrence date "YYYY-MM-DD" [sic: occured]
      approved_on        string   report approval timestamp
      day_of_week        int
      month, year        int
      code_section       string   CA Penal Code citation text
      group_type         string   "A" or "B"
      ibr_category       string   NIBRS category name
      crime_against      string   PE/PR/SO
      ibr_offense        string   NIBRS Group A code (MAPPING KEY)
      ibr_offense_description string  NIBRS offense name
      pd_offense_category string   SDPD agency category
      violent_crime, property_crime int (0/1 flags)
      beat, neighborhood, service_area, division_number, division string/int
      block_addr         string   block-rounded address
      city, state, zip   string
      query_run_date     string
      geocode_status     string   M/T/U
      geocode_score      float
      latitude, longitude float   WGS84 (empty when geocode_status=U)

    Mapping: `mappings/san_offense_to_unified.csv` — a thin per-city
    overlay over the NIBRS v2 CSV (no NIBRS CSV edits) adding
    SAN-specific OOS_admin rows for Group B 90A-Z and empty/null
    ibr_offense (parallel to DAL Phase 2.4 pattern, §8.9 candidate).

    URL pattern: pd_nibrs_{year}_datasd.csv on seshat.datasd.org
    (per-year CSVs, last_modified daily ~14:06 UTC).

    Spatial: per-record geocode_status (M=matched / T=tied / U=unmatched).
    U-status rows have empty latitude/longitude — filtered to no-geo or
    dropped (here: dropped; SAN does not have a per-category no-geo
    policy like SEA).
    """

    def __init__(
        self,
        config: AdapterConfig,
        url_template: str = "https://seshat.datasd.org/police_nibrs/pd_nibrs_{year}_datasd.csv",
        year_range_inclusive: tuple[int, int] | None = None,
        mapping_csv_path: Path | None = None,
        http_timeout: int = 600,
    ) -> None:
        super().__init__(
            config, url_template, year_range_inclusive,
            read_csv_kwargs={"low_memory": False},
            http_timeout=http_timeout,
        )
        self._ibr_to_unified = _load_san_mapping(mapping_csv_path)
        self._unmapped_codes_summary: dict[str, int] = {}

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(columns=list(UNIFIED_EVENTS_DTYPES.keys()))

        out = df.copy()
        out["ibr_offense"] = out["ibr_offense"].astype("string").fillna("").str.strip()

        out["type_unified"] = out["ibr_offense"].map(self._ibr_to_unified)
        out["type_local"] = out["ibr_offense"]

        unmapped_mask = out["type_unified"].isna()
        unmapped_n = int(unmapped_mask.sum())
        unmapped_codes = (
            out.loc[unmapped_mask, "ibr_offense"].value_counts().to_dict()
            if unmapped_n else {}
        )
        self._unmapped_codes_summary = unmapped_codes
        if unmapped_n:
            top_10 = dict(list(sorted(
                unmapped_codes.items(), key=lambda kv: -kv[1]
            )[:10]))
            self.log.info(
                "normalize: dropping %d / %d (%.2f%%) unmapped ibr_offense rows; "
                "top-10: %s",
                unmapped_n, len(out), 100.0 * unmapped_n / max(len(out), 1),
                top_10,
            )
        out = out.loc[~unmapped_mask].copy()

        # 2. occurred_at from occured_on (YYYY-MM-DD date-only string),
        # approved_on as reported_at.
        out["occurred_at"] = to_utc(out["occured_on"], self.config.city_local_tz)
        if "approved_on" in out.columns:
            out["reported_at"] = to_utc(out["approved_on"], self.config.city_local_tz)
        else:
            out["reported_at"] = pd.Series(
                pd.NaT, index=out.index, dtype="datetime64[ns, UTC]"
            )

        # 3. lat/lng — strings in source CSV (empty when geocode_status=U)
        out["lat"] = pd.to_numeric(out["latitude"], errors="coerce")
        out["lng"] = pd.to_numeric(out["longitude"], errors="coerce")
        invalid = (
            out["lat"].isna() | out["lng"].isna()
            | ((out["lat"] == 0.0) & (out["lng"] == 0.0))
            | ~out["lat"].between(-90.0, 90.0)
            | ~out["lng"].between(-180.0, 180.0)
        )
        if invalid.any():
            self.log.info(
                "normalize: dropping %d rows with invalid/empty lat/lng "
                "(geocode_status=U)", int(invalid.sum()),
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

        # 5. incident_id from nibrs_uniq (per-offense unique)
        out["incident_id"] = out["nibrs_uniq"].astype("string")

        # 6. Common fields
        out = self.stamp_common_fields(out)

        # 7. Partial-bin filter
        out = _drop_partial_final_month(
            out, min_days=28, tz=self.config.city_local_tz, log=self.log
        )

        # 8. Dtype cast
        cols = list(UNIFIED_EVENTS_DTYPES.keys())
        out = out[cols].copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            try:
                out[col] = out[col].astype(dtype)
            except (TypeError, ValueError) as exc:
                self.log.error("normalize: dtype cast failed for %s: %s", col, exc)
                raise
        return out
