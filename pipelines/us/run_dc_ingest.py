"""Phase 2.2 — DC MPD Crime Incidents 36-month ingest.

FeatureServer per-year URLs (resolved at T-DC, 2026-05-17 via DCAT):
    2022 -> https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/4
    2023 -> https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/5
    2024 -> https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/6
    2025 -> https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/7
    2026 -> https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/41

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01. The 36-month window
spans 2023, 2024, 2025, and (partial) 2026 layers; we union them and
filter on REPORT_DAT in the SQL predicate.

date_field = REPORT_DAT (epoch_ms in DC's FS) — also used by the
adapter normalize() as the reported_at field with START_DATE preferred
for occurred_at.

Outputs:
    data/us/dc/events.parquet
    data/us/dc/events_raw_arcgis.parquet
    outputs/dc_unmapped_offense_codes.log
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
from pipelines.us.adapters.arcgis_fs import DCAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("dc_ingest")

FS_BASE = "https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer"
FS_URLS_PER_YEAR: dict[int, str] = {
    2022: f"{FS_BASE}/4",
    2023: f"{FS_BASE}/5",
    2024: f"{FS_BASE}/6",
    2025: f"{FS_BASE}/7",
    2026: f"{FS_BASE}/41",
}


def _dc_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    dc = next(c for c in cities["cities"] if c["city_id"] == "DC")
    return AdapterConfig(
        city_id=dc["city_id"],
        platform=dc["platform"],
        endpoint_url=FS_BASE,
        schema_mapping_file="dc_offense_to_unified.csv",
        spatial_uncertainty_m=dc["spatial_uncertainty_m"],
        time_range_start=dc["time_range_start"],
        source_license=dc["source_license"],
        source_system="opendata.dc.gov:FEEDS/MPD",
        anonymization_scheme=dc["anonymization_scheme"],
        refresh_cadence=dc["refresh_cadence"],
        freshness_sla_seconds=dc["freshness_sla_seconds"],
        city_local_tz="America/New_York",
        date_field="REPORT_DAT",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "dc"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "dc_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    # Pick per-year layers that overlap the window
    needed_years = set(range(since.year, until.year + 1))
    needed_urls = [FS_URLS_PER_YEAR[y] for y in sorted(needed_years) if y in FS_URLS_PER_YEAR]
    LOG.info("layers selected: %s", needed_urls)

    cfg = _dc_config()
    adapter = DCAdapter(cfg, feature_server_urls=needed_urls)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("ArcGIS-FS returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_arcgis.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_off = (
        raw["OFFENSE"].astype("string").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct OFFENSE in raw: %d", len(distinct_off))
    for off, n in sorted(distinct_off.items(), key=lambda kv: -kv[1]):
        LOG.info("  OFFENSE=%-30s n=%d", off, n)

    normalized = adapter.normalize(raw)
    LOG.info("normalized rows: %d", len(normalized))

    if not normalized.empty:
        sample = normalized.sample(n=min(500, len(normalized)), random_state=0)
        errs = validate_events_dataframe(sample)
        if errs:
            LOG.error("validation errors on sample500: %d  first=%s", len(errs), errs[0])
            return 3
        LOG.info("schema validation: 500-row sample passed")

    adapter.write_unified_parquet(normalized, out_dir / "events.parquet")

    unmapped = adapter._unmapped_codes_summary
    lines = [
        "# DC MPD unmapped OFFENSE inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# FeatureServer base: {FS_BASE}",
        f"# Layers fetched: {needed_urls}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw OFFENSE values: {len(distinct_off)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw OFFENSE inventory (counts):",
        "offense,raw_count,status",
    ]
    mapped_codes = set(adapter._offense_to_unified.keys())
    for code, n in sorted(distinct_off.items(), key=lambda kv: -kv[1]):
        if pd.isna(code) or code == "":
            continue
        status = "MAPPED" if code in mapped_codes else "UNMAPPED_OR_OOS"
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
