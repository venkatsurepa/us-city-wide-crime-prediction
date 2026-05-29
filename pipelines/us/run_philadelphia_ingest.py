"""Phase 2.3 — Philadelphia PD incidents_part1_part2 36-month ingest.

Carto SQL endpoint: https://phl.carto.com/api/v2/sql
Table: incidents_part1_part2
date_field: dispatch_date_time (occurrence + dispatch, city-local naive)

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-17, that is 2023-05-01 → 2026-05-01.

Total raw rows expected: ~481k.

Outputs:
    data/us/phi/events.parquet
    data/us/phi/events_raw_carto.parquet
    outputs/phi_unmapped_offense_codes.log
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
from pipelines.us.adapters.carto_sql import PhiladelphiaAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("philadelphia_ingest")


def _phi_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    phi = next(c for c in cities["cities"] if c["city_id"] == "PHI")
    return AdapterConfig(
        city_id=phi["city_id"],
        platform=phi["platform"],
        endpoint_url=phi["endpoint_url"],
        schema_mapping_file="phi_offense_to_unified.csv",
        spatial_uncertainty_m=phi["spatial_uncertainty_m"],
        time_range_start=phi["time_range_start"],
        source_license=phi["source_license"],
        source_system="phl.carto.com:incidents_part1_part2",
        anonymization_scheme=phi["anonymization_scheme"],
        refresh_cadence=phi["refresh_cadence"],
        freshness_sla_seconds=phi["freshness_sla_seconds"],
        city_local_tz="America/New_York",
        date_field="dispatch_date_time",
        extra={"carto_table": phi.get("carto_table", "incidents_part1_part2")},
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "phi"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "phi_unmapped_offense_codes.log"

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    cfg = _phi_config()
    adapter = PhiladelphiaAdapter(cfg, carto_table=cfg.extra["carto_table"])

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("Carto SQL returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_carto.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_codes = (
        raw["text_general_code"].astype("string").fillna("").str.strip().value_counts().to_dict()
    )
    LOG.info("distinct text_general_code in raw: %d", len(distinct_codes))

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
        "# Philadelphia PD unmapped text_general_code inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Endpoint: {cfg.endpoint_url}",
        f"# Carto table: {cfg.extra['carto_table']}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw text_general_code values: {len(distinct_codes)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw text_general_code inventory (counts):",
        "text_general_code,raw_count,status",
    ]
    mapped_codes = set(adapter._code_to_unified.keys())
    for code, n in sorted(distinct_codes.items(), key=lambda kv: -kv[1]):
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
