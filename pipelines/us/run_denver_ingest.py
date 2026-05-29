"""Phase 2.1 — Denver DPD CRIME_OFFENSES_P 36-month ingest.

FeatureServer URL (resolved at T-DEN, 2026-05-16 via DCAT):
    https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324

Window: most recent 36 contiguous months prior to first-of-current-month,
intersected with DPD's rolling 5y window (DPD retains only rolling 5y).
At 2026-05-16, 36mo = ~198k records.

Filters applied at fetch: IS_CRIME=1 AND IS_TRAFFIC=0.

Outputs:
    data/us/den/events.parquet
    data/us/den/events_raw_arcgis.parquet
    outputs/den_unmapped_offense_codes.log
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
from pipelines.us.adapters.arcgis_fs import DenverAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("denver_ingest")

FS_URL = (
    "https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/"
    "ODC_CRIME_OFFENSES_P/FeatureServer/324"
)


def _den_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    den = next(c for c in cities["cities"] if c["city_id"] == "DEN")
    return AdapterConfig(
        city_id=den["city_id"],
        platform=den["platform"],
        endpoint_url=FS_URL,
        # schema_mapping_file overridden — den_offense_to_unified.csv replaces nibrs
        schema_mapping_file="den_offense_to_unified.csv",
        spatial_uncertainty_m=den["spatial_uncertainty_m"],
        time_range_start=den["time_range_start"],
        source_license=den["source_license"],
        source_system="opendata.denvergov.org:ODC_CRIME_OFFENSES_P",
        anonymization_scheme=den["anonymization_scheme"],
        refresh_cadence=den["refresh_cadence"],
        freshness_sla_seconds=den["freshness_sla_seconds"],
        city_local_tz="America/Denver",
        date_field="REPORTED_DATE",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "den"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "den_unmapped_offense_codes.log"

    cfg = _den_config()
    adapter = DenverAdapter(cfg, feature_server_urls=[FS_URL])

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

    distinct_off = (
        raw["OFFENSE_TYPE_ID"].astype("string").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct OFFENSE_TYPE_ID in raw: %d", len(distinct_off))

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
        "# Denver DPD unmapped OFFENSE_TYPE_ID inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# FeatureServer: {FS_URL}",
        f"# Filters applied at fetch: IS_CRIME=1 AND IS_TRAFFIC=0",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw OFFENSE_TYPE_IDs: {len(distinct_off)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw OFFENSE_TYPE_ID inventory (counts):",
        "offense_type_id,raw_count,status",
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
