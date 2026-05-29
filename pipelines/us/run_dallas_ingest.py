"""Phase 2.4 — Dallas PD qv6i-rri7 36-month ingest.

Socrata endpoint: www.dallasopendata.com/resource/qv6i-rri7.json
date_field: date1 (occurrence date string, city-local naive)

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01.

Outputs:
    data/us/dal/events.parquet
    data/us/dal/events_raw_socrata.parquet
    outputs/dal_unmapped_offense_codes.log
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
from pipelines.us.adapters.socrata import DallasAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("dallas_ingest")


def _dal_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    dal = next(c for c in cities["cities"] if c["city_id"] == "DAL")
    return AdapterConfig(
        city_id=dal["city_id"],
        platform=dal["platform"],
        endpoint_url=dal["endpoint_url"],
        schema_mapping_file="dal_offense_to_unified.csv",
        spatial_uncertainty_m=dal["spatial_uncertainty_m"],
        time_range_start=dal["time_range_start"],
        source_license=dal["source_license"],
        source_system="dallasopendata.com:qv6i-rri7",
        anonymization_scheme=dal["anonymization_scheme"],
        refresh_cadence=dal["refresh_cadence"],
        freshness_sla_seconds=dal["freshness_sla_seconds"],
        city_local_tz="America/Chicago",
        date_field="date1",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "dal"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "dal_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    cfg = _dal_config()
    # dallasopendata.com Socrata is slow at default page_limit=50000;
    # 13s/10k rows in T-DAL probe. Use 10000 per page for ~3min total fetch.
    adapter = DallasAdapter(cfg, page_limit=10000)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("Socrata returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_socrata.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_codes = (
        raw["nibrs_code"].astype("string").fillna("").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct nibrs_code in raw: %d", len(distinct_codes))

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
        "# Dallas PD unmapped nibrs_code inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Endpoint: {cfg.endpoint_url}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw nibrs_code values: {len(distinct_codes)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw nibrs_code inventory (counts):",
        "nibrs_code,raw_count,status",
    ]
    mapped_codes = set(adapter._nibrs_to_unified.keys())
    for code, n in sorted(distinct_codes.items(), key=lambda kv: -kv[1]):
        if pd.isna(code):
            code = ""
        status = "MAPPED" if code in mapped_codes else "UNMAPPED_OR_OOS"
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
