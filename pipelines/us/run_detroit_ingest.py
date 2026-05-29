"""Phase 2.3 — Detroit DPD RMS_Crime_Incidents 36-month ingest.

ArcGIS-FS per-year layers on services2.arcgis.com/qvkbeam7Wirps6zC:
    RMS_Crime_Incidents_2023 / 2024 / 2025 / 2026 (each /FeatureServer/0)

date_field: incident_occurred_at (epoch_ms UTC).

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01.

Outputs:
    data/us/det/events.parquet
    data/us/det/events_raw_arcgis.parquet
    outputs/det_unmapped_offense_codes.log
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
from pipelines.us.adapters.arcgis_fs import DetroitAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("detroit_ingest")

FS_BASE = "https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services"
FS_URLS_PER_YEAR: dict[int, str] = {
    2023: f"{FS_BASE}/RMS_Crime_Incidents_2023/FeatureServer/0",
    2024: f"{FS_BASE}/RMS_Crime_Incidents_2024/FeatureServer/0",
    2025: f"{FS_BASE}/RMS_Crime_Incidents_2025/FeatureServer/0",
    2026: f"{FS_BASE}/RMS_Crime_Incidents_2026/FeatureServer/0",
}


def _det_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    det = next(c for c in cities["cities"] if c["city_id"] == "DET")
    return AdapterConfig(
        city_id=det["city_id"],
        platform=det["platform"],
        endpoint_url=FS_BASE,
        schema_mapping_file="det_offense_to_unified.csv",
        spatial_uncertainty_m=det["spatial_uncertainty_m"],
        time_range_start=det["time_range_start"],
        source_license=det["source_license"],
        source_system="services2.arcgis.com:RMS_Crime_Incidents",
        anonymization_scheme=det["anonymization_scheme"],
        refresh_cadence=det["refresh_cadence"],
        freshness_sla_seconds=det["freshness_sla_seconds"],
        city_local_tz="America/Detroit",
        date_field="incident_occurred_at",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "det"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "det_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    needed_years = set(range(since.year, until.year + 1))
    needed_urls = [FS_URLS_PER_YEAR[y] for y in sorted(needed_years) if y in FS_URLS_PER_YEAR]
    LOG.info("layers selected: %s", needed_urls)

    cfg = _det_config()
    adapter = DetroitAdapter(cfg, page_limit=2000, feature_server_urls=needed_urls)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("ArcGIS-FS returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_arcgis.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_cat = (
        raw["offense_category"].astype("string").fillna("").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct offense_category in raw: %d", len(distinct_cat))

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
        "# Detroit DPD unmapped offense_category inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# FeatureServer base: {FS_BASE}",
        f"# Layers fetched: {needed_urls}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw offense_category values: {len(distinct_cat)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct categories: {len(unmapped)}",
        "",
        "# Raw offense_category inventory (counts):",
        "offense_category,raw_count,status",
    ]
    mapped_codes = set(adapter._offense_to_unified.keys())
    for code, n in sorted(distinct_cat.items(), key=lambda kv: -kv[1]):
        if pd.isna(code):
            code = ""
        status = "MAPPED" if code in mapped_codes else "UNMAPPED_OR_OOS"
        if "," in code:
            code = f'"{code}"'
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
