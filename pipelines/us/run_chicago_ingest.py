"""Phase 2.1 — Chicago CPD Crimes 36-month ingest via Socrata `ijzp-q8t2`.

Window: most recent 36 contiguous months prior to first-of-current-month.
At 2026-05-16, count(*) in window = 762,767 records — 3-5x Seattle scale.

CPD publishes block-centroid lat/lng (hundred-block anonymization).
spatial_uncertainty_m = 100, anonymization_scheme = block-centroid.

IUCR mapping: mappings/chi_iucr_to_unified.csv (v2, finalized 2026-05-16).
Lookup-key normalization handles 4-char zero-padded raw vs 3-char/alphanumeric lookup.

Outputs:
    data/us/chi/events.parquet               unified
    data/us/chi/events_raw_socrata.parquet   raw fetch
    outputs/chi_unmapped_offense_codes.log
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
from pipelines.us.adapters.socrata import ChicagoAdapter  # noqa: E402
from pipelines.us.validators.unified_schema import validate_events_dataframe  # noqa: E402

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s"
)
LOG = logging.getLogger("chicago_ingest")


def _chi_config() -> AdapterConfig:
    cities = json.loads(
        (REPO / "pipelines" / "us" / "registry" / "cities.json").read_text()
    )
    chi = next(c for c in cities["cities"] if c["city_id"] == "CHI")
    return AdapterConfig(
        city_id=chi["city_id"],
        platform=chi["platform"],
        endpoint_url=chi["endpoint_url"],
        schema_mapping_file=chi["schema_mapping_file"],
        spatial_uncertainty_m=chi["spatial_uncertainty_m"],
        time_range_start=chi["time_range_start"],
        source_license=chi["source_license"],
        source_system="data.cityofchicago.org:ijzp-q8t2",
        anonymization_scheme=chi["anonymization_scheme"],
        refresh_cadence=chi["refresh_cadence"],
        freshness_sla_seconds=chi["freshness_sla_seconds"],
        city_local_tz="America/Chicago",
        date_field="date",
    )


def main() -> int:
    out_dir = REPO / "data" / "us" / "chi"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = REPO / "outputs" / "chi_unmapped_offense_codes.log"

    cfg = _chi_config()
    # Chicago page_limit 50k = ~16 pages for the 762k window
    adapter = ChicagoAdapter(cfg, page_limit=50_000)

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)
    LOG.info("window: %s -> %s", since.isoformat(), until.isoformat())

    raw = adapter.fetch(since, until)
    LOG.info("raw rows: %d", len(raw))
    if raw.empty:
        LOG.error("SODA returned empty; aborting")
        return 2

    raw_path = out_dir / "events_raw_socrata.parquet"
    raw.to_parquet(raw_path, index=False)
    LOG.info("wrote raw -> %s (%d cols, %d rows)", raw_path, len(raw.columns), len(raw))

    distinct_iucr = (
        raw["iucr"].astype("string").map(lambda c: (c or "").strip().lstrip("0"))
        .value_counts().to_dict()
    )
    LOG.info("distinct IUCR codes in raw: %d", len(distinct_iucr))

    normalized = adapter.normalize(raw)
    LOG.info("normalized rows: %d", len(normalized))

    if not normalized.empty:
        sample = normalized.sample(n=min(500, len(normalized)), random_state=0)
        errs = validate_events_dataframe(sample)
        if errs:
            LOG.error("validation errors on sample500: %d  first=%s",
                      len(errs), errs[0])
            return 3
        LOG.info("schema validation: 500-row sample passed")

    adapter.write_unified_parquet(normalized, out_dir / "events.parquet")

    unmapped = adapter._unmapped_codes_summary
    lines = [
        "# Chicago CPD unmapped IUCR code inventory",
        f"# Window: {since.isoformat()} -> {until.isoformat()}",
        f"# Endpoint: {cfg.endpoint_url}",
        f"# Total raw rows: {len(raw):,}",
        f"# Normalized unified rows: {len(normalized):,}",
        f"# Distinct raw IUCR codes: {len(distinct_iucr)}",
        f"# Unmapped row count: {sum(unmapped.values()):,}",
        f"# Unmapped distinct codes: {len(unmapped)}",
        "",
        "# Raw IUCR inventory (normalized form, counts):",
        "iucr_norm,raw_count,status",
    ]
    mapped_codes = set(adapter._iucr_lookup.keys())
    for code, n in sorted(distinct_iucr.items(), key=lambda kv: -kv[1]):
        if pd.isna(code) or code == "":
            continue
        status = "MAPPED" if code in mapped_codes else "UNMAPPED_OR_OOS"
        lines.append(f"{code},{n},{status}")
    log_path.write_text("\n".join(lines) + "\n")
    LOG.info("wrote unmapped log -> %s", log_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
