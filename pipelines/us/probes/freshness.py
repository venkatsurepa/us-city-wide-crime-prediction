"""
Per-platform freshness probes for the US 16-city pipeline.

Each probe answers: "what is the timestamp of the most-recent record on the
upstream portal, and has the SLA for this city been breached?"

Probe signature (uniform across platforms):

    probe(city_config: AdapterConfig) -> tuple[datetime, datetime, bool]
        return (last_record_timestamp_utc, current_timestamp_utc, sla_breached)

Phase 0 scaffolding: URL-construction logic is implemented inline; the actual
HTTP call is `raise NotImplementedError("Phase 1")`. Phase 7 wires these
probes into a `monitor.scheduled_adapters` analog (per audit §9) with one row
per city and a per-portal max-age SLA threshold.

SLA thresholds (v2 §5 Phase 7 freshness table):
    Daily refresh (7-day SLA):       BOS, SFO, DC, DET, MIN, CIN, SEA, NYC
    Daily-but-lagged (14-day SLA):   CHI, PHI, SAN, PHX, DEN
    Weekly/bi-weekly (21-day SLA):   ATL, DAL, AUS
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urlencode

from ..adapters.base import AdapterConfig

LOG = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class PlatformProbe:
    """Single probe result."""

    city_id: str
    platform: str
    last_record_at: datetime
    probed_at: datetime
    sla_breached: bool
    sla_seconds: int
    probe_url: str
    notes: str = ""


# ---------------------------------------------------------------------------
# Socrata: SODA `$select=max(:date_field)`
# ---------------------------------------------------------------------------

def probe_socrata(config: AdapterConfig) -> tuple[datetime, datetime, bool]:
    """Socrata SODA freshness probe.

    URL pattern:
        <endpoint>?$select=max(<date_field>) as max_dt

    Optionally a HEAD on the dataset endpoint to confirm reachability (the
    HEAD is purely a connectivity check; the SoQL $select max(...) is the
    canonical answer to "what is the most recent record?").

    Phase 1 implementation:
        url = config.endpoint_url
        params = {"$select": f"max({config.date_field}) as max_dt"}
        if api_token := os.environ.get("SOCRATA_APP_TOKEN"):
            headers = {"X-App-Token": api_token}
        else:
            headers = {}
        resp = http_get_with_retry(url, params=params, headers=headers)
        rows = resp.json()
        last_dt = pd.to_datetime(rows[0]["max_dt"]).tz_localize("UTC") \
            if rows else None
        if last_dt is None:
            raise RuntimeError(f"{config.city_id}: Socrata probe returned no rows")
        now = datetime.now(timezone.utc)
        breached = (now - last_dt).total_seconds() > config.freshness_sla_seconds
        return (last_dt, now, breached)
    """
    probe_url = f"{config.endpoint_url}?{urlencode({'$select': f'max({config.date_field}) as max_dt'})}"
    LOG.debug("[Phase 1 stub] socrata probe URL: %s", probe_url)
    raise NotImplementedError("Phase 1")


# ---------------------------------------------------------------------------
# ArcGIS Feature Service: returnCountOnly=true with recent date filter
# ---------------------------------------------------------------------------

def probe_arcgis_fs(config: AdapterConfig) -> tuple[datetime, datetime, bool]:
    """ArcGIS-FS freshness probe.

    URL pattern (return-count probe scoped to last N hours equal to SLA):
        <endpoint>/query?where=<date_field> >= TIMESTAMP '<cutoff>'
                         &returnCountOnly=true
                         &f=json

    A non-zero count within `freshness_sla_seconds` means the SLA holds.
    For the actual last_record_at we additionally issue:
        <endpoint>/query?outFields=<date_field>
                         &orderByFields=<date_field> DESC
                         &resultRecordCount=1
                         &f=json

    Phase 1 implementation:
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=config.freshness_sla_seconds))
        count_params = {
            "where": f"{config.date_field} >= TIMESTAMP '{cutoff.isoformat()}'",
            "returnCountOnly": "true",
            "f": "json",
        }
        count = http_get_with_retry(f"{config.endpoint_url}/query", params=count_params).json().get("count", 0)
        latest_params = {
            "where": "1=1",
            "outFields": config.date_field,
            "orderByFields": f"{config.date_field} DESC",
            "resultRecordCount": 1,
            "f": "json",
        }
        latest = http_get_with_retry(f"{config.endpoint_url}/query", params=latest_params).json()
        epoch_ms = latest["features"][0]["attributes"][config.date_field]
        last_dt = pd.to_datetime(epoch_ms, unit="ms", utc=True)
        now = datetime.now(timezone.utc)
        breached = (now - last_dt).total_seconds() > config.freshness_sla_seconds
        return (last_dt, now, breached)
    """
    probe_url = f"{config.endpoint_url}/query?returnCountOnly=true&f=json"
    LOG.debug("[Phase 1 stub] arcgis_fs probe URL: %s", probe_url)
    raise NotImplementedError("Phase 1")


# ---------------------------------------------------------------------------
# CKAN: dataset metadata last_resource_modified
# ---------------------------------------------------------------------------

def probe_ckan(config: AdapterConfig) -> tuple[datetime, datetime, bool]:
    """CKAN freshness probe.

    URL pattern:
        <portal>/api/3/action/package_show?id=<package_id>

    The response includes a `resources` array; each resource has a
    `last_modified` (or `revision_timestamp`) ISO timestamp. The maximum
    across resources is the freshness signal.

    Phase 1 implementation:
        package_id = config.extra["package_id"]
        url = f"{config.endpoint_url}/api/3/action/package_show"
        resp = http_get_with_retry(url, params={"id": package_id})
        pkg = resp.json().get("result", {})
        timestamps = [r.get("last_modified") or r.get("revision_timestamp")
                      for r in pkg.get("resources", [])]
        timestamps = [pd.to_datetime(t, utc=True) for t in timestamps if t]
        if not timestamps:
            raise RuntimeError(f"{config.city_id}: CKAN package has no resources")
        last_dt = max(timestamps)
        now = datetime.now(timezone.utc)
        breached = (now - last_dt).total_seconds() > config.freshness_sla_seconds
        return (last_dt, now, breached)
    """
    probe_url = f"{config.endpoint_url}/api/3/action/package_show"
    LOG.debug("[Phase 1 stub] ckan probe URL: %s", probe_url)
    raise NotImplementedError("Phase 1")


# ---------------------------------------------------------------------------
# Carto SQL: SELECT max(date_field) FROM table
# ---------------------------------------------------------------------------

def probe_carto_sql(config: AdapterConfig) -> tuple[datetime, datetime, bool]:
    """Carto SQL freshness probe.

    URL pattern:
        <endpoint>?q=SELECT max(<date_field>) AS max_dt FROM <table>&format=json

    Phase 1 implementation:
        table = config.extra["carto_table"]
        sql = f"SELECT max({config.date_field}) AS max_dt FROM {table}"
        resp = http_get_with_retry(config.endpoint_url, params={"q": sql, "format": "json"})
        rows = resp.json().get("rows", [])
        if not rows:
            raise RuntimeError(f"{config.city_id}: Carto probe returned no rows")
        last_dt = pd.to_datetime(rows[0]["max_dt"], utc=True)
        now = datetime.now(timezone.utc)
        breached = (now - last_dt).total_seconds() > config.freshness_sla_seconds
        return (last_dt, now, breached)
    """
    table_hint = "<carto_table>"  # filled at Phase 1 from config.extra
    probe_url = (
        f"{config.endpoint_url}?"
        + urlencode({"q": f"SELECT max({config.date_field}) AS max_dt FROM {table_hint}",
                     "format": "json"})
    )
    LOG.debug("[Phase 1 stub] carto_sql probe URL: %s", probe_url)
    raise NotImplementedError("Phase 1")


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

_PROBE_REGISTRY: dict[str, Callable[[AdapterConfig], tuple[datetime, datetime, bool]]] = {
    "socrata": probe_socrata,
    "arcgis_fs": probe_arcgis_fs,
    "ckan": probe_ckan,
    "carto_sql": probe_carto_sql,
}


def select_probe(platform: str) -> Callable[[AdapterConfig], tuple[datetime, datetime, bool]]:
    """Return the probe function for a given platform string."""
    if platform not in _PROBE_REGISTRY:
        raise ValueError(f"Unknown platform '{platform}'. Known: {sorted(_PROBE_REGISTRY)}")
    return _PROBE_REGISTRY[platform]
