"""Phase 2.5 — San Diego PD NIBRS 36-month ingest.

Source: per-year bulk CSVs at seshat.datasd.org/police_nibrs/
URL template: pd_nibrs_{YYYY}_datasd.csv
date_field: occured_on (occurrence date, YYYY-MM-DD string)

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 -> 2026-05-01.

Expected scale: ~100MB total across 4 CSVs (2023, 2024, 2025, 2026
partial). Each ~30MB except 2026 partial ~10MB.

Outputs:
    data/us/san/events.parquet
    data/us/san/events_raw_bulkcsv.parquet
    outputs/san_unmapped_offense_codes.log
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
from pipelines.us.adapters.bulk_csv import SanDiegoAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("san_diego_ingest")

URL_TEMPLATE = "https://seshat.datasd.org/police_nibrs/pd_nibrs_{year}_datasd.csv"


def _san_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    san = next(c for c in cities["cities"] if c["city_id"] == "SAN")
    return AdapterConfig(
        city_id=san["city_id"],
        platform="bulk_csv",  # corrected from registry "ckan"
        endpoint_url="https://seshat.datasd.org/police_nibrs/",
        schema_mapping_file="san_offense_to_unified.csv",
        spatial_uncertainty_m=san["spatial_uncertainty_m"],
        time_range_start=san["time_range_start"],
        source_license=san["source_license"],
        source_system="seshat.datasd.org:pd_nibrs",
        anonymization_scheme=san["anonymization_scheme"],
        refresh_cadence=san["refresh_cadence"],
        freshness_sla_seconds=san["freshness_sla_seconds"],
        city_local_tz="America/Los_Angeles",
        date_field="occured_on",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "san"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "san_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    cfg = _san_config()
    adapter = SanDiegoAdapter(cfg, url_template=URL_TEMPLATE)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("bulk_csv returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_bulkcsv.parquet"
    # Coerce object/mixed columns to string before parquet write
    raw_str = raw.copy()
    for col in raw_str.columns:
        if raw_str[col].dtype == object:
            raw_str[col] = raw_str[col].astype("string")
    raw_str.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_codes = (
        raw["ibr_offense"].astype("string").fillna("").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct ibr_offense in raw: %d", len(distinct_codes))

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
        "# San Diego PD unmapped ibr_offense inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Source: {URL_TEMPLATE}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw ibr_offense values: {len(distinct_codes)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw ibr_offense inventory (counts):",
        "ibr_offense,raw_count,status",
    ]
    mapped_codes = set(adapter._ibr_to_unified.keys())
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
