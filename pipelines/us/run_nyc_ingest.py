"""Phase 2.4 — NYC NYPD Complaint Data 36-month ingest.

Two Socrata datasets unioned:
    Historic:  data.cityofnewyork.us/resource/qgea-i56i.json
       Coverage: full history through end of preceding calendar year.
       Refresh: annual (per-year batch update). At 2026-05-17, max date
       is 2025-12-31.
    YTD:       data.cityofnewyork.us/resource/5uac-w243.json
       Coverage: current calendar year to date.

The adapter's NYCAdapter.fetch() pages both endpoints independently
and concatenates. Both share the same column schema (cmplnt_num,
cmplnt_fr_dt, ky_cd, latitude, longitude, ...).

date_field: cmplnt_fr_dt (occurrence date)

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01.

Expected scale: ~1.5M from historic + ~130k from YTD = ~1.65M raw rows.
Page size 50k -> ~33 pages.

Outputs:
    data/us/nyc/events.parquet
    data/us/nyc/events_raw_socrata.parquet
    outputs/nyc_unmapped_offense_codes.log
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
from pipelines.us.adapters.socrata import NYCAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("nyc_ingest")

ENDPOINTS = [
    "https://data.cityofnewyork.us/resource/qgea-i56i.json",  # historic
    "https://data.cityofnewyork.us/resource/5uac-w243.json",  # YTD
]


def _nyc_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    nyc = next(c for c in cities["cities"] if c["city_id"] == "NYC")
    return AdapterConfig(
        city_id=nyc["city_id"],
        platform=nyc["platform"],
        endpoint_url=ENDPOINTS[0],  # historic; YTD added via dataset_endpoints
        schema_mapping_file="nyc_offense_to_unified.csv",
        spatial_uncertainty_m=nyc["spatial_uncertainty_m"],
        time_range_start=nyc["time_range_start"],
        source_license=nyc["source_license"],
        source_system="data.cityofnewyork.us:qgea-i56i+5uac-w243",
        anonymization_scheme=nyc["anonymization_scheme"],
        refresh_cadence=nyc["refresh_cadence"],
        freshness_sla_seconds=nyc["freshness_sla_seconds"],
        city_local_tz="America/New_York",
        date_field="cmplnt_fr_dt",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "nyc"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "nyc_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    cfg = _nyc_config()
    adapter = NYCAdapter(cfg, dataset_endpoints=ENDPOINTS)

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("Socrata returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_socrata.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_codes = (
        raw["ky_cd"].astype("string").fillna("").str.strip()
        .str.replace(r"\.0+$", "", regex=True).value_counts().to_dict()
    )
    LOG.info("distinct ky_cd in raw: %d", len(distinct_codes))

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
        "# NYC NYPD unmapped ky_cd inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Endpoints: {ENDPOINTS}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw ky_cd values: {len(distinct_codes)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw ky_cd inventory (counts):",
        "ky_cd,raw_count,status",
    ]
    mapped_codes = set(adapter._ky_to_unified.keys())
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
