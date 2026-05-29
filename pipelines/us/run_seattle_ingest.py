"""D2 — live 36-month Seattle ingestion via Socrata `tazs-3rd5`.

Outputs:
  data/us/sea/events.parquet           geo-resolved unified events
  data/us/sea/events_no_geo.parquet    Rape/Murder rows lacking lat/lng
  outputs/sea_unmapped_offense_codes.log  unmapped NIBRS codes + counts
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
from pipelines.us.adapters.socrata import SeattleAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("seattle_ingest")


def _seattle_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    sea = next(c for c in cities["cities"] if c["city_id"] == "SEA")
    return AdapterConfig(
        city_id=sea["city_id"],
        platform=sea["platform"],
        endpoint_url=sea["endpoint_url"],
        schema_mapping_file=sea["schema_mapping_file"],
        spatial_uncertainty_m=sea["spatial_uncertainty_m"],
        time_range_start=sea["time_range_start"],
        source_license="Seattle Open Data Public Domain",
        source_system="data.seattle.gov:tazs-3rd5",
        anonymization_scheme=sea["anonymization_scheme"],
        refresh_cadence=sea["refresh_cadence"],
        freshness_sla_seconds=sea["freshness_sla_seconds"],
        city_local_tz="America/Los_Angeles",
        date_field="offense_date",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "sea"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "sea_unmapped_offense_codes.log"

    cfg = _seattle_config()
    adapter = SeattleAdapter(cfg)

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)  # start of current month
    since = until - timedelta(days=36 * 31)  # 36-month nominal window
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("SODA returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_socrata.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    normalized = adapter.normalize(raw)
    LOG.info("normalized geo rows: %d  no-geo rows: %d",
             len(normalized), len(adapter.no_geo_df))

    # Schema validation on a sample
    sample = normalized.sample(n=min(500, len(normalized)), random_state=0)
    errs = validate_events_dataframe(sample)
    if errs:
        LOG.error("validation errors on sample500: %d  first=%s", len(errs), errs[0])
        return 3
    LOG.info("schema validation: 500-row sample passed")

    adapter.write_unified_parquet(normalized, out_dir / "events.parquet")
    if len(adapter.no_geo_df):
        no_geo_path = out_dir / "events_no_geo.parquet"
        adapter.no_geo_df.to_parquet(no_geo_path, index=False)
        LOG.info("wrote no-geo -> %s (%d rows)", no_geo_path, len(adapter.no_geo_df))

    # Unmapped log
    unmapped = adapter._unmapped_codes_summary
    lines = [
        f"# Seattle unmapped NIBRS offense codes",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Total raw rows: {len(raw):,}",
        f"# Geo-resolved unified rows: {len(normalized):,}",
        f"# No-geo (policy-masked Rape/Murder) rows: {len(adapter.no_geo_df):,}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "nibrs_offense_code,row_count",
    ]
    for code, n in sorted(unmapped.items(), key=lambda kv: -kv[1]):
        lines.append(f"{code},{n}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
