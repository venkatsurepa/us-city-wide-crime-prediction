"""Phase 2.5 D1 fixture test for BulkCSVAdapter.

Two-mode test:
  A. Synthetic CSV in-memory: 6 rows in / 4 rows out (mapped, unmapped,
     U-geocode-fail, partial-final-month edge cases exercised).
  B. CSV-bytes monkeypatch fixture: replaces http_get_with_retry with a
     local-file reader to exercise the full fetch -> concat -> filter
     path without network access.

Run:
    python3 -m pipelines.us.adapters._test_d1_bulk_csv
"""

from __future__ import annotations

import io
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from pipelines.us.adapters.base import AdapterConfig, UNIFIED_EVENTS_DTYPES  # noqa: E402
from pipelines.us.adapters import bulk_csv as bc  # noqa: E402
from pipelines.us.adapters.bulk_csv import SanDiegoAdapter, PerYearBulkCSVAdapter, BulkCSVAdapter  # noqa: E402


SYNTHETIC_CSV = """objectid,nibrs_uniq,case_number,occured_on,approved_on,day_of_week,month,year,code_section,group_type,ibr_category,crime_against,ibr_offense,ibr_offense_description,pd_offense_category,violent_crime,property_crime,beat,neighborhood,service_area,division_number,division,block_addr,city,state,zip,geocode_status,geocode_score,latitude,longitude
1,uniq_001,C24-001,2024-06-15,2024-06-16,2,6,2024,664/187 PC,A,ASSAULT OFFENSES,PE,13A,Aggravated Assault,Aggravated Assault,1,0,713,Otay Mesa,710,7,Southern,4600 Park LN,SD,CA,92101,M,100,32.71,-117.16
2,uniq_002,C24-002,2024-07-01,2024-07-02,1,7,2024,484 PC,A,LARCENY/THEFT,PR,23H,All Other Larceny,Larceny,0,1,510,Downtown,510,5,Central,100 Main ST,SD,CA,92101,M,100,32.72,-117.15
3,uniq_003,C24-003,2024-07-15,2024-07-16,2,7,2024,488 PC,A,LARCENY/THEFT,PR,23H,All Other Larceny,Larceny,0,1,510,Downtown,510,5,Central,200 Main ST,SD,CA,92101,U,0,,
4,uniq_004,C24-004,2024-08-01,2024-08-02,5,8,2024,VC 23152,B,GROUP B OFFENSES,SO,90D,Driving Under the Influence,Alcohol Violations,0,0,610,Mission Hills,610,6,Western,300 Oak ST,SD,CA,92101,M,100,32.74,-117.17
5,uniq_005,C24-005,2024-09-01,2024-09-02,5,9,2024,470 PC,A,COUNTERFEITING/FORGERY,PR,250,Counterfeiting/Forgery,Fraud/Counterfeiting,0,1,820,La Jolla,820,8,Mid-City,400 Pine ST,SD,CA,92101,M,100,32.85,-117.27
6,uniq_006,C24-006,2024-10-01,2024-10-02,2,10,2024,210 PC,A,ROBBERY,PE,120,Robbery,Robbery,1,0,510,Downtown,510,5,Central,500 Cedar ST,SD,CA,92101,M,100,32.73,-117.14
"""


def make_san_config() -> AdapterConfig:
    return AdapterConfig(
        city_id="SAN",
        platform="bulk_csv",
        endpoint_url="https://seshat.datasd.org/police_nibrs/",
        schema_mapping_file="san_offense_to_unified.csv",
        spatial_uncertainty_m=80,
        time_range_start="2020-01-01",
        source_license="ODC-PDDL",
        source_system="seshat.datasd.org:pd_nibrs",
        anonymization_scheme="block-centroid",
        refresh_cadence="weekly",
        freshness_sla_seconds=1209600,
        city_local_tz="America/Los_Angeles",
        date_field="occured_on",
    )


def test_a_synthetic_normalize() -> None:
    """Test A: SanDiegoAdapter.normalize against synthetic 6-row input."""
    print("\n=== Test A: SanDiegoAdapter.normalize on synthetic 6 rows ===")
    df = pd.read_csv(io.StringIO(SYNTHETIC_CSV), low_memory=False)
    assert len(df) == 6, f"synthetic CSV must have 6 rows, got {len(df)}"

    cfg = make_san_config()
    adapter = SanDiegoAdapter(cfg)
    out = adapter.normalize(df)
    print(f"  normalized: {len(out)} rows (from 6 in)")
    print(f"  type_unified counts: {dict(out['type_unified'].value_counts())}")
    print(f"  unmapped summary: {adapter._unmapped_codes_summary}")

    # Expected pipeline:
    #   row 1 (2024-06-15 aggravated_assault) -> kept
    #   row 2 (2024-07-01 larceny_theft 23H) -> kept
    #   row 3 (2024-07-15 23H but U-geocode) -> dropped (empty lat/lng)
    #   row 4 (2024-08-01 NIBRS 90D Group B) -> dropped (OOS_admin via SAN overlay)
    #   row 5 (2024-09-01 NIBRS 250) -> dropped (OOS_spec_omit via NIBRS v2 mapping)
    #   row 6 (2024-10-01 robbery) -> partial-final-month drop (Oct 2024 has 1-day span)
    # = 2 rows expected after pipeline
    assert len(out) == 2, f"expected 2 rows after partial-bin filter, got {len(out)}"
    assert set(out["type_unified"].astype(str)) == {"aggravated_assault", "larceny_theft"}

    # Validate schema columns
    for col in UNIFIED_EVENTS_DTYPES:
        assert col in out.columns, f"missing column {col}"
    print("  Test A PASS")


def test_b_per_year_template() -> None:
    """Test B: PerYearBulkCSVAdapter.csv_urls year-range computation."""
    print("\n=== Test B: PerYearBulkCSVAdapter.csv_urls ===")
    cfg = make_san_config()
    adapter = SanDiegoAdapter(cfg)

    # 36-month window 2023-05 -> 2026-05 should yield 2023, 2024, 2025, 2026
    urls = adapter.csv_urls(
        datetime(2023, 5, 1, tzinfo=timezone.utc),
        datetime(2026, 5, 1, tzinfo=timezone.utc),
    )
    print(f"  2023-05 -> 2026-05 yields {len(urls)} urls: {urls}")
    assert len(urls) == 4

    # Window ending on Jan 1 should NOT include that year
    urls = adapter.csv_urls(
        datetime(2024, 1, 1, tzinfo=timezone.utc),
        datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    print(f"  2024-01 -> 2025-01 yields {len(urls)} urls: {urls}")
    assert len(urls) == 1  # 2024 only

    # year_range_inclusive clamp
    cfg2 = make_san_config()
    adapter2 = SanDiegoAdapter(cfg2, year_range_inclusive=(2024, 2025))
    urls = adapter2.csv_urls(
        datetime(2023, 5, 1, tzinfo=timezone.utc),
        datetime(2026, 5, 1, tzinfo=timezone.utc),
    )
    print(f"  clamped 2024-2025 from window 2023-05->2026-05: {urls}")
    assert len(urls) == 2

    print("  Test B PASS")


def test_c_fetch_via_monkeypatch() -> None:
    """Test C: full fetch path via http_get_with_retry monkeypatch."""
    print("\n=== Test C: BulkCSVAdapter.fetch via http_get_with_retry monkeypatch ===")

    class _FakeResp:
        def __init__(self, content: bytes, status_code: int = 200) -> None:
            self.content = content
            self.status_code = status_code

    fake_responses = {
        "https://example.com/2024.csv": _FakeResp(SYNTHETIC_CSV.encode()),
        "https://example.com/2025.csv": _FakeResp(b"objectid,nibrs_uniq,case_number,occured_on,approved_on,day_of_week,month,year,code_section,group_type,ibr_category,crime_against,ibr_offense,ibr_offense_description,pd_offense_category,violent_crime,property_crime,beat,neighborhood,service_area,division_number,division,block_addr,city,state,zip,geocode_status,geocode_score,latitude,longitude\n"),
    }

    def fake_http_get(url, params=None, headers=None, timeout=30, **kwargs):
        if url in fake_responses:
            return fake_responses[url]
        raise RuntimeError(f"unexpected url: {url}")

    orig = bc.http_get_with_retry
    bc.http_get_with_retry = fake_http_get
    try:
        cfg = make_san_config()
        adapter = SanDiegoAdapter(
            cfg,
            url_template="https://example.com/{year}.csv",
        )
        # Fetch 2024-01 to 2025-12; expect both URLs
        raw = adapter.fetch(
            datetime(2024, 6, 1, tzinfo=timezone.utc),
            datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
        print(f"  fetched {len(raw)} rows (post-window-filter)")
        # 2024 CSV has 6 rows, but window filter requires occured_on >= 2024-06-01
        # and < 2025-01-01. All 6 synthetic rows are 2024-06 through 2024-10 -> all match.
        # 2025 CSV is empty (header only).
        assert len(raw) == 6, f"expected 6 raw rows, got {len(raw)}"
        out = adapter.normalize(raw)
        print(f"  normalized: {len(out)} rows")
        # Same partial-bin filter behavior as Test A
        assert len(out) == 2
        print("  Test C PASS")
    finally:
        bc.http_get_with_retry = orig


def main() -> int:
    test_a_synthetic_normalize()
    test_b_per_year_template()
    test_c_fetch_via_monkeypatch()
    print("\nAll BulkCSVAdapter fixture tests PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
