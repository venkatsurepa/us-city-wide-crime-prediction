"""D3 — Minneapolis Police Incidents 36-month ingest via per-year ArcGIS-FS.

DCAT-resolved FeatureServer URLs (verified at T-MIN, 2026-05-15):
    https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_<YYYY>/FeatureServer/0

The portal publishes a separate per-year FeatureServer rather than a single
rolling endpoint, so the 36-month window spans 4 layers (2023..2026).

Outputs:
    data/us/min/events.parquet
    outputs/min_unmapped_offense_codes.log
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pipelines.us.adapters.base import AdapterConfig  # noqa: E402
from pipelines.us.adapters.arcgis_fs import MinneapolisAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("minneapolis_ingest")

FS_URLS = [
    "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2023/FeatureServer/0",
    "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2024/FeatureServer/0",
    "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2025/FeatureServer/0",
    "https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2026/FeatureServer/0",
]


def _min_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    mn = next(c for c in cities["cities"] if c["city_id"] == "MIN")
    return AdapterConfig(
        city_id=mn["city_id"],
        platform=mn["platform"],
        endpoint_url=mn["endpoint_url"],
        schema_mapping_file="min_offense_to_unified.csv",
        spatial_uncertainty_m=mn["spatial_uncertainty_m"],
        time_range_start=mn["time_range_start"],
        source_license=mn["source_license"],
        source_system="opendata.minneapolismn.gov:Police_Incidents",
        anonymization_scheme=mn["anonymization_scheme"],
        refresh_cadence=mn["refresh_cadence"],
        freshness_sla_seconds=mn["freshness_sla_seconds"],
        city_local_tz="America/Chicago",
        date_field="reportedDate",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "min"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "min_unmapped_offense_codes.log"

    cfg = _min_config()
    adapter = MinneapolisAdapter(cfg, feature_server_urls=FS_URLS)

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("ArcGIS-FS returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_arcgis.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    # Inventory offense codes BEFORE normalization for the log file
    distinct_off = raw["offense"].astype("string").str.strip().value_counts().to_dict()
    LOG.info("distinct offense codes in raw: %d", len(distinct_off))

    normalized = adapter.normalize(raw)
    LOG.info("normalized rows: %d", len(normalized))

    sample = normalized.sample(n=min(500, len(normalized)), random_state=0)
    errs = validate_events_dataframe(sample)
    if errs:
        LOG.error("validation errors on sample500: %d  first=%s", len(errs), errs[0])
        return 3
    LOG.info("schema validation: 500-row sample passed")

    adapter.write_unified_parquet(normalized, out_dir / "events.parquet")

    unmapped = adapter._unmapped_codes_summary
    lines = [
        f"# Minneapolis unmapped MPD offense codes",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# FeatureServer URLs (per-year, 2023-2026):",
    ]
    for u in FS_URLS:
        lines.append(f"#   {u}")
    lines.extend([
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw offense codes: {len(distinct_off)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Mapped offense codes (inventory, counts in raw):",
        "min_offense_code,raw_count,status",
    ])
    mapped_codes = set(adapter._offense_to_unified.keys())
    for code, n in sorted(distinct_off.items(), key=lambda kv: -kv[1]):
        if pd.isna(code) or code == "":
            continue
        status = "MAPPED" if code in mapped_codes else "UNMAPPED"
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
