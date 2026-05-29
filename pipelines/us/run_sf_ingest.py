"""Phase 2.3 — San Francisco PD wg3w-h783 36-month ingest.

Socrata endpoint: data.sfgov.org/resource/wg3w-h783.json
date_field: incident_datetime (occurrence dt, city-local naive)

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01.

Outputs:
    data/us/sfo/events.parquet
    data/us/sfo/events_raw_socrata.parquet
    outputs/sfo_unmapped_offense_codes.log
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
from pipelines.us.adapters.socrata import SFOAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("sf_ingest")


def _sf_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    sfo = next(c for c in cities["cities"] if c["city_id"] == "SFO")
    return AdapterConfig(
        city_id=sfo["city_id"],
        platform=sfo["platform"],
        endpoint_url=sfo["endpoint_url"],
        schema_mapping_file="sfo_offense_to_unified.csv",
        spatial_uncertainty_m=sfo["spatial_uncertainty_m"],
        time_range_start=sfo["time_range_start"],
        source_license=sfo["source_license"],
        source_system="data.sfgov.org:wg3w-h783",
        anonymization_scheme=sfo["anonymization_scheme"],
        refresh_cadence=sfo["refresh_cadence"],
        freshness_sla_seconds=sfo["freshness_sla_seconds"],
        city_local_tz="America/Los_Angeles",
        date_field="incident_datetime",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "sfo"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "sfo_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    cfg = _sf_config()
    adapter = SFOAdapter(cfg)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("Socrata returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_socrata.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_cat = (
        raw["incident_category"].astype("string").fillna("").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct incident_category in raw: %d", len(distinct_cat))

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
        "# SFO SFPD unmapped incident_category inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Endpoint: {cfg.endpoint_url}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw incident_category values: {len(distinct_cat)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct categories: {len(unmapped)}",
        "",
        "# Raw incident_category inventory (counts):",
        "incident_category,raw_count,status",
    ]
    mapped_codes = set(adapter._category_to_unified.keys())
    for code, n in sorted(distinct_cat.items(), key=lambda kv: -kv[1]):
        if pd.isna(code):
            code = ""
        status = "MAPPED" if code in mapped_codes else "UNMAPPED_OR_OOS"
        # CSV-quote the code to handle commas in labels
        if "," in code:
            code = f'"{code}"'
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
