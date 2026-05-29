"""
Base adapter for US 16-city crime ingestion pipeline.

Phase 0 scaffolding. Concrete HTTP-issuing logic is deferred to Phase 1.

The unified-events schema produced by every adapter is defined in
`us_16city_ingestion_plan_v2.md` §2 (with adjustment #1 from the Phase 0 spec
adding `source_license`):

    incident_id          string
    city_id              string
    type_unified         string   # one of 11 unified categories (v2 §4)
    type_local           string
    occurred_at          timestamp (UTC)
    reported_at          timestamp (UTC, nullable)
    lat                  float64  (WGS84, -90..90)
    lng                  float64  (WGS84, -180..180)
    spatial_uncertainty  float32  meters, >= 0
    h3_r9                string   (set downstream after lat/lng validation)
    h3_r8                string   (set downstream)
    source_system        string
    source_license       string
    ingested_at          timestamp (UTC)

All adapters are responsible for `incident_id..source_system`, `source_license`,
and `ingested_at`. The H3 columns are populated by a downstream join step.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import requests

LOG = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration & dataclasses
# ---------------------------------------------------------------------------

@dataclass
class AdapterConfig:
    """Per-city adapter configuration.

    Sourced from `pipelines/us/registry/cities.json`.
    """

    city_id: str
    platform: str
    endpoint_url: str
    schema_mapping_file: str
    spatial_uncertainty_m: float
    time_range_start: str | None
    source_license: str
    source_system: str
    anonymization_scheme: str
    refresh_cadence: str
    freshness_sla_seconds: int
    city_local_tz: str = "UTC"
    date_field: str = "occurred_at"
    api_token_env: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Unified-events schema reference (column → pandas dtype)
# ---------------------------------------------------------------------------

UNIFIED_EVENTS_DTYPES: dict[str, str] = {
    "incident_id": "string",
    "city_id": "string",
    "type_unified": "string",
    "type_local": "string",
    "occurred_at": "datetime64[ns, UTC]",
    "reported_at": "datetime64[ns, UTC]",
    "lat": "float64",
    "lng": "float64",
    "spatial_uncertainty": "float32",
    "h3_r9": "string",
    "h3_r8": "string",
    "source_system": "string",
    "source_license": "string",
    "ingested_at": "datetime64[ns, UTC]",
}

REQUIRED_NON_NULL_COLUMNS: tuple[str, ...] = (
    "incident_id",
    "city_id",
    "type_unified",
    "occurred_at",
    "lat",
    "lng",
    "spatial_uncertainty",
    "source_system",
    "source_license",
    "ingested_at",
)


# ---------------------------------------------------------------------------
# HTTP helper (retry/backoff)
# ---------------------------------------------------------------------------

def http_get_with_retry(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    max_attempts: int = 3,
    backoff_base: float = 1.5,
) -> requests.Response:
    """GET with exponential backoff. Retries on 5xx and connection errors.

    4xx returned as-is (caller decides — 404 may be expected on probe paths).
    """
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code < 500:
                return resp
            LOG.warning(
                "HTTP %s on attempt %d/%d for %s",
                resp.status_code, attempt, max_attempts, url,
            )
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_exc = exc
            LOG.warning(
                "Connection error on attempt %d/%d for %s: %s",
                attempt, max_attempts, url, exc,
            )
        if attempt < max_attempts:
            time.sleep(backoff_base ** attempt)
    if last_exc is not None:
        raise last_exc
    # Last response after retries — return so caller can inspect
    return resp


# ---------------------------------------------------------------------------
# Timezone / coordinate helpers
# ---------------------------------------------------------------------------

def to_utc(series: pd.Series, source_tz: str) -> pd.Series:
    """Convert a tz-naive datetime Series (city-local clock) to UTC.

    If the Series already has tz, it is converted directly. Tz-naive timestamps
    are localized to `source_tz` first.
    """
    s = pd.to_datetime(series, errors="coerce")
    if s.dt.tz is None:
        s = s.dt.tz_localize(ZoneInfo(source_tz), nonexistent="NaT", ambiguous="NaT")
    return s.dt.tz_convert("UTC")


def validate_latlng(df: pd.DataFrame, lat_col: str = "lat", lng_col: str = "lng") -> pd.DataFrame:
    """Drop rows with null or out-of-range lat/lng.

    Returns the filtered DataFrame and logs the drop count.
    """
    before = len(df)
    mask = (
        df[lat_col].notna()
        & df[lng_col].notna()
        & df[lat_col].between(-90.0, 90.0)
        & df[lng_col].between(-180.0, 180.0)
        & ~((df[lat_col] == 0.0) & (df[lng_col] == 0.0))  # explicit 0,0 geocode fail
    )
    out = df.loc[mask].copy()
    dropped = before - len(out)
    if dropped:
        LOG.info("validate_latlng: dropped %d / %d rows with invalid coords", dropped, before)
    return out


# ---------------------------------------------------------------------------
# BaseAdapter
# ---------------------------------------------------------------------------

class BaseAdapter(ABC):
    """Abstract base for all US city adapters."""

    def __init__(self, config: AdapterConfig) -> None:
        self.config = config
        self.log = logging.getLogger(f"{self.__class__.__name__}.{config.city_id}")

    # ---------------------------------------------------------------- fetch
    @abstractmethod
    def fetch(self, since: datetime, until: datetime) -> pd.DataFrame:
        """Pull raw records for the time window [since, until).

        Returns a DataFrame in the source-system's native schema. Phase-1
        concrete implementations live in the platform-specific subclasses.
        """
        raise NotImplementedError("Implemented by platform subclass")

    # ------------------------------------------------------------ normalize
    @abstractmethod
    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Transform source-schema rows into the unified-events schema.

        The contract: every row in the output must satisfy
        `validators.unified_schema.validate_events_dataframe`. Adapters MUST:
          - apply schema mapping (source code → type_unified)
          - timezone-normalize occurred_at / reported_at to UTC
          - drop invalid lat/lng
          - stamp source_system, source_license, ingested_at
          - set spatial_uncertainty from config
        """
        raise NotImplementedError("Implemented by platform subclass")

    # ------------------------------------------------- write_unified_parquet
    def write_unified_parquet(self, df: pd.DataFrame, path: str | Path) -> None:
        """Write a unified-schema DataFrame to parquet.

        Enforces dtype alignment with `UNIFIED_EVENTS_DTYPES` before write.
        Does not validate semantics — that is the validator's job.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        out = df.copy()
        for col, dtype in UNIFIED_EVENTS_DTYPES.items():
            if col not in out.columns:
                # Allow missing optional cols (h3_r9/h3_r8 set downstream); fill nullable
                out[col] = pd.Series([pd.NA] * len(out), dtype=dtype)
            else:
                try:
                    out[col] = out[col].astype(dtype)
                except (TypeError, ValueError) as exc:
                    self.log.error("Dtype cast failed for %s -> %s: %s", col, dtype, exc)
                    raise
        out = out[list(UNIFIED_EVENTS_DTYPES.keys())]
        out.to_parquet(path, index=False, compression="zstd")
        self.log.info("Wrote %d rows to %s", len(out), path)

    # ----------------------------------------------------- run convenience
    def stamp_common_fields(self, df: pd.DataFrame) -> pd.DataFrame:
        """Populate the common (non-source-specific) unified-schema fields."""
        out = df.copy()
        out["city_id"] = self.config.city_id
        out["source_system"] = self.config.source_system
        out["source_license"] = self.config.source_license
        out["spatial_uncertainty"] = float(self.config.spatial_uncertainty_m)
        out["ingested_at"] = pd.Timestamp.now(tz=timezone.utc)
        return out
