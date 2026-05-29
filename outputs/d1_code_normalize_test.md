# D1-code — Boston CKAN adapter normalize() fixture test

**Date:** 2026-05-15
**Script:** `pipelines/us/adapters/_test_d1_code_boston.py`
**Adapter:** `pipelines/us/adapters/ckan.py` :: CKANAdapter.normalize
**Mapping CSV:** `mappings/boston_rms_to_unified.csv`

## Test A — synthetic minimal CKAN-shape input

Five hand-built rows mimicking what `datastore_search` returns. Covers: (1) two mapped offense codes producing distinct unified slugs, (2) one unmapped code (`9999`) confirming the unmapped-drop branch, (3) one (0,0) lat/lng confirming `validate_latlng` drops the geocode-fail sentinel.

Result:
```
{
  "rows_in": 7,
  "rows_out": 5,
  "rows_dropped_unmapped": 1,
  "rows_dropped_invalid_latlng": 1,
  "expected_rows_out": 5,
  "schema_match": true
}
```

Output sample row (first non-dropped):
```json
{
  "incident_id": "I000001",
  "city_id": "BOS",
  "type_unified": "larceny_theft",
  "type_local": "613",
  "occurred_at": "2024-01-15T18:45:00+00:00",
  "reported_at": "NaT",
  "lat": 42.36011,
  "lng": -71.05892,
  "spatial_uncertainty": 30.0,
  "h3_r9": "892a3066037ffff",
  "h3_r8": "882a306603fffff",
  "source_system": "data.boston.gov:crime-incident-reports",
  "source_license": "Analyze Boston Open Data",
  "ingested_at": "2026-05-15T18:28:23.749735+00:00"
}
```

Output dtypes:
```
             incident_id  string
                 city_id  string
            type_unified  string
              type_local  string
             occurred_at  datetime64[ns, UTC]
             reported_at  datetime64[ns, UTC]
                     lat  float64
                     lng  float64
     spatial_uncertainty  float32
                   h3_r9  string
                   h3_r8  string
           source_system  string
          source_license  string
             ingested_at  datetime64[ns, UTC]
```

Test A verdict: PASS

## Test B — four-city paper Boston parquet as input fixture

**Source:** `../data/boston/events.parquet` (115,532 rows, 58 unique aggregated categories).

**Fixture caveat (important):** the four-city paper Boston parquet is *not* the raw RMS payload — its `original_category` column has already been aggregated from the raw BPD offense descriptions into ~60 buckets. The mapping CSV (`boston_rms_to_unified.csv`) keys on granular OFFENSE_CODE values, of which there are 341 in the CSV (Phase 0 lookup vintage). To exercise the adapter's OFFENSE_CODE→unified path, the test synthesizes an OFFENSE_CODE per fixture row by prefix-matching the parquet's aggregated description against the CSV's granular descriptions.

**Coverage in this fixture:** 27 / 58 aggregated categories prefix-matched against a CSV row, covering 73.69% of input rows. Unmappable categories (no CSV row starts with the parquet's aggregated text):

- `AFFRAY`
- `ANIMAL ABUSE`
- `BREAKING AND ENTERING (B&E) MOTOR VEHICLE`
- `DISTURBING THE PEACE/ DISORDERLY CONDUCT/ GATHERING CAUSING ANNOYANCE/ NOISY PAR`
- `DRUGS - POSSESSION/ SALE/ MANUFACTURING/ USE`
- `EMBEZZLEMENT`
- `EVADING FARE`
- `EXTORTION OR BLACKMAIL`
- `FORGERY / COUNTERFEITING`
- `FRAUD - CREDIT CARD / ATM FRAUD`

**Why these are unmappable in the fixture:** they exist in the CSV *at finer granularity* (e.g. parquet `BURGLARY - COMMERICAL` corresponds to CSV rows like `BURGLARY - COMMERICAL - FORCE` / `... - NO FORCE` / `... - ATTEMPT`). Prefix-match would succeed if we matched in the other direction (CSV starts-with parquet) — which it does for most rows but not for the ones above, where the CSV description has a different word order, punctuation, or spelling. In practice at D1-exec time the operator's data.boston.gov payload will carry the *granular* descriptions (e.g. `DRUGS - POSSESSION`, code 1815), which match the CSV directly via OFFENSE_CODE lookup — eliminating this artificial fixture gap.

Result:
```
{
  "rows_in": 115532,
  "rows_out": 84559,
  "unique_categories_in_fixture": 58,
  "categories_mappable_via_prefix": 27,
  "categories_unmappable": 31,
  "rows_unmappable_in_fixture": 30397,
  "fixture_coverage_pct": 73.69,
  "schema_validation_errors_in_sample500": 0,
  "first_validation_error": null,
  "all_columns_match_spec": true,
  "h3_r9_resolution_sample": 9,
  "occurred_at_tz_is_utc": true
}
```

Test B verdict: PASS

## Stop-condition gate

Fixture-observed unmapped rate: **26.31%**.

Operator brief: >5% unmapped -> document; does not block Phase 1.
Real D1-exec time unmapped rate must be re-measured on the actual data.boston.gov payload, where OFFENSE_CODE is a first-class column. The fixture rate above is dominated by description-aggregation in the four-city paper parquet (artificial), not by Mark43-era code novelty.

## fetch() implementation note

`CKANAdapter.fetch` is wired to the CKAN `package_show` + `datastore_search` endpoints per data.boston.gov docs. From Hetzner the live call is Cloudflare-403'd (per D1 split). Code review only — no live execution from this environment. D1-exec (Windows residential IP) is the live run path.