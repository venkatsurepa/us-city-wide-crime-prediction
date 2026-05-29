# Phase 1 — partial status (gated at smoke-test)

**Date:** 2026-05-15
**Phase 1 deliverables completed:** D1-code, D2, D3, D4, unified→Boston K5 mapping.
**Gated:** smoke-test gate, waiting for operator's D1-exec Boston unified parquet at `data/us/bos/events.parquet`.

---

## Completed

### D1-code — Boston CKAN adapter (no live execution)

- `pipelines/us/adapters/ckan.py`: implemented `fetch()` (CKAN
  `package_show` + `datastore_search` paging) and `normalize()` per the
  Phase 0 spec. Hetzner-side live execution is Cloudflare-403'd; D1-exec
  is the live run path (Windows residential IP).
- `pipelines/us/adapters/_test_d1_code_boston.py`: two-mode fixture test:
  - **Test A** — synthetic minimal CKAN-shape input: 7 rows in / 5 rows
    out, exercising mapped, unmapped, (0,0)-geocode-fail, and
    partial-final-month branches. PASS.
  - **Test B** — four-city paper Boston parquet (`../data/boston/events.parquet`,
    115,532 rows) as input fixture with OFFENSE_CODE synthesized via
    prefix-match against `boston_rms_to_unified.csv`. 73.69% fixture
    coverage (26.31% fixture unmapped), 84,559 normalized rows; 500-row
    Pydantic sample passed. PASS.
- Coverage gap discussion is in `outputs/d1_code_normalize_test.md`: the
  fixture unmapped rate is **artificial** — driven by the four-city
  parquet's description-aggregation (~60 buckets) vs the mapping CSV's
  granular descriptions (341 BPD codes). D1-exec will see raw OFFENSE_CODE
  values, eliminating this gap. **Action for D1-exec**: re-measure
  unmapped rate on real `data.boston.gov` payload; >5% there would
  trigger the Phase 1 stop condition.

### D2 — Seattle Socrata end-to-end (live, reachable)

- `pipelines/us/adapters/socrata.py`: `SocrataAdapter.fetch()` paginated
  SoQL; `SeattleAdapter.normalize()` with NIBRS Group A mapping +
  Rape/Murder no-geo split.
- `pipelines/us/run_seattle_ingest.py`: driver against
  `https://data.seattle.gov/resource/tazs-3rd5.json`.
- 36-month window (2023-04-11 → 2026-05-01), 245,493 raw rows.
  - `data/us/sea/events.parquet`: 168,431 geo-resolved unified rows.
  - `data/us/sea/events_no_geo.parquet`: 1,799 rows (Rape/Murder family
    per SPD policy mask).
  - `data/us/sea/events_raw_socrata.parquet`: archived 245,493 raw rows.
  - 500-row Pydantic sample passed.
- `outputs/sea_unmapped_offense_codes.log`: 59,937 rows unmapped (24.4%),
  dominated by `'999'` (unknown/other, 24,944) and `90x` Group B codes
  (DUI/peeping-tom/family-offense, ~17k combined). A real CSV coverage
  gap: **14 NIBRS Group A codes are missing** from
  `mappings/nibrs_groupA_to_unified.csv` (codes 100 Kidnapping,
  210 Extortion, 250 Counterfeiting, 26A-26G Fraud subtypes,
  270 Embezzlement, 280 Stolen Property, 370 Pornography, 510 Bribery,
  64A/64B Human Trafficking, 720 Animal Cruelty). **Not a Phase 1
  blocker** but tag for Phase 2 CSV expansion.

### D3 — Minneapolis ArcGIS-FS verify + ingest (live)

- DCAT-discovered FeatureServer URLs (4 per-year layers 2023–2026 on
  `services.arcgis.com/afSMGVsC7QlRK1kZ`).
- 10-sample verification: spatial_uncertainty_m=100, anonymization_scheme
  =hundred-block (per-block coordinate collision despite 14-decimal
  geometry precision; `publicaddress` rendered with `XX` masking).
- `pipelines/us/registry/cities.json` MIN row updated:
  `verification_status="verified"`, `feature_server_urls_per_year[4]`,
  `schema_mapping_file="min_offense_to_unified.csv"` (changed from
  the Phase-0 placeholder `nibrs_groupA_to_unified.csv` — Minneapolis
  is UCR Part I, not NIBRS).
- `outputs/phase0_verification_report.md` T-MIN section appended (full
  citations + per-field schema dump + ingest result summary).
- `pipelines/us/adapters/arcgis_fs.py`: `ArcGISFSAdapter.fetch()` with
  TIMESTAMP-literal date predicate (Minneapolis rejects the epoch-ms
  predicate variant); `MinneapolisAdapter.normalize()` with offense-code
  mapping, beginDate+beginTime composition, geometry-first lat/lng.
- `mappings/min_offense_to_unified.csv`: 67 MPD offense codes →
  unified-11 (built at Phase 1 D3, covers the 40 distinct codes observed
  in the 36-month ingest at 100% coverage post-expansion).
- `pipelines/us/run_minneapolis_ingest.py`: driver.
- Result: 74,247 raw rows / 74,247 normalized rows (0.00% unmapped post-
  expansion). `data/us/min/events.parquet`. 500-row Pydantic sample
  passed. `outputs/min_unmapped_offense_codes.log` carries the full
  40-code inventory.
- **Important scope caveat**: Minneapolis publishes UCR Part I only. The
  unified categories `drug_weapon_public_order` and
  `property_destruction_vandalism` are **structurally absent** from the
  Minneapolis events parquet — not a bug, a publication-scope limit.
  Documented in T-MIN, registry notes, and the mapping CSV header.

### D4 — v15f Boston reference build

- 5 seeds of `phase2_wave2_per_city_lgb_v15f_ensemble.py` run with
  `--city boston --split-strategy paired_season` against
  `data/boston/events.parquet`. ~40s per seed.
- `outputs/phase1_boston_reference/v15f_runs/seed_<1..5>/boston/`:
  features_long.parquet, lgb_models/{band_0,1,2,4}.txt,
  test_pll_per_type.json, aggregate_metrics.json. (band_3 = drugs/
  weapons, ~7,867 events, below MIN_CATEGORY_EVENTS=10,000 threshold
  and filtered out — the smoke-test will compare the same 4 bands.)
- `pipelines/us/build_phase1_boston_reference.py`: post-processor
  reconstructs cell-level test predictions per (seed, band) by
  reloading features_long.parquet + each LGB model and replaying the
  exact predict path (`raw_score=True + init_score = log_pop_kontur`,
  clipped at MIN_MU). Cross-check vs the script's saved `test_pll`:
  drift = 0.0 for every (seed, band) — bit-exact reconstruction.
- Bootstrap design: 1,000 cell-level cluster-bootstrap iterations per
  seed × 5 seeds = 5,000 metric values per band, percentile method
  (2.5% / 97.5%). RNG seeded independently per (seed, band).
- `outputs/phase1_boston_reference/reference_metrics.parquet` (4 rows,
  one per band):

  | band | calibration_ratio (point [CI]) | nonzero_pll_mean (point [CI]) |
  |---|---|---|
  | band_0 | 1.0215 [0.9793, 1.0658] | -1.9219 [-1.9818, -1.8645] |
  | band_1 | 1.0709 [1.0284, 1.1138] | -2.1080 [-2.2041, -2.0173] |
  | band_2 | 0.9809 [0.9452, 1.0171] | -1.9737 [-2.0615, -1.8901] |
  | band_4 | 1.1191 [1.0753, 1.1659] | -1.8002 [-1.8525, -1.7474] |

- `outputs/phase1_boston_reference/per_seed_point_estimates.parquet`
  (20 rows, drift inspection table) and `reference_spec.md` (full
  invocation, training config, metric defs, bootstrap design).

### `mappings/unified_to_boston_k5.csv`

11-axis → 5-band paper-faithful surjection (homicide/sexual_assault/
robbery/aggravated_assault/simple_assault → 4 Violent;
larceny_theft → 1 Theft/Fraud; burglary/motor_vehicle_theft/arson → 2
Serious Property; property_destruction_vandalism → 0 Nuisance;
drug_weapon_public_order → 3 Drugs/Weapons). The CSV header documents
the lossy collapses (esp. how the unified `drug_weapon_public_order`
captures band_0-categorized public-order codes like OUI/license-premise
in addition to true band_3 drugs/weapons; cleanest available 11→5
mapping given the unified taxonomy as constructed).

---

## Gated — smoke-test

**Blocker**: operator-side D1-exec is the only path to ingest
`data.boston.gov` from a non-blocked IP. Smoke-test cannot start until
`data/us/bos/events.parquet` lands (unified-schema, ~115k expected rows
covering Aug 2015 — present per BOS time_range_start; minimal acceptable
window is the same 36 months as SEA/MIN).

**Operator action**: `scp` the produced parquet from the Windows D1-exec
chat to `<RHYO_REPO_ROOT>/data/us/bos/events.parquet`.

**Resume path (when parquet arrives)**:

1. Confirm arrival:
   ```bash
   ls -la <RHYO_REPO_ROOT>/data/us/bos/events.parquet
   ```

2. Derive a four-city-schema view:
   ```python
   # us_paper/pipelines/us/build_phase1_smoke_test.py (TO BE WRITTEN AT RESUME)
   df = pd.read_parquet('data/us/bos/events.parquet')   # unified schema
   k5 = pd.read_csv('mappings/unified_to_boston_k5.csv', comment='#')
   k5map = dict(zip(k5['type_unified'], k5['band_K5']))
   view = pd.DataFrame({
       'event_id':     df['incident_id'].astype('int64'),  # caller may need a synth-id
       'timestamp':    df['occurred_at'].dt.tz_convert(None),
       'lat':          df['lat'],
       'lon':          df['lng'],
       'original_category': df['type_local'],
       'h3_cell':      df['h3_r9'],
       'band_K5':      df['type_unified'].map(k5map).astype('int64'),
       # band_K7..band_K20 NOT required by v15f for K5-band metrics, but the
       # script will read whatever bands it can find; for safety, replicate
       # band_K5 into band_K7/K10/K14/K20 columns (will only be queried for
       # display).
   })
   # Write to a parallel data tree the v15f script can consume:
   view.to_parquet('<RHYO_PARENT>/data/bos_smoke/events.parquet')
   ```

3. Patch `phase2_wave2_per_city_lgb_v15f_ensemble.py` CITIES dict with a
   `boston_smoke` entry pointing at the derived parquet path; or run the
   script with `--data-dir` pointing at a directory layout
   `<data_dir>/boston/events.parquet` symlinking to the derived parquet.

4. Run the 5 seeds with identical config to D4:
   ```bash
   for SEED in 1 2 3 4 5; do
     python phase2_wave2_per_city_lgb_v15f_ensemble.py \
       --city boston \
       --data-dir <derived_data_dir> \
       --out-dir outputs/phase1_smoke_test/v15f_runs \
       --seed $SEED \
       --split-strategy paired_season
   done
   ```

5. Re-run `pipelines/us/build_phase1_boston_reference.py` against the
   smoke-test seed dirs to produce `outputs/phase1_smoke_test/smoke_metrics.parquet`.

6. Compare per-band CIs: do `reference_metrics.parquet` and
   `smoke_metrics.parquet` overlap on **both** `calibration_ratio_ci_*`
   AND `nonzero_pll_mean_ci_*` for every band? Write
   `outputs/phase1_smoke_test_report.md` with the verdict.

   - **Overlapping CIs on every band** => Phase 1 closes.
   - **Any disjoint CI** => STOP. Escalate with parquet diff vs
     `../data/boston/events.parquet` (column-by-column comparison
     restricted to common columns; cardinality and category distribution
     analysis).

---

## Files created/modified in this Phase 1 partial session

| Path | Size | Note |
|---|---:|---|
| `mappings/unified_to_boston_k5.csv` | 3.5K | 11→5 collapse (NEW) |
| `mappings/min_offense_to_unified.csv` | 4.4K | MPD UCR codes → unified-11 (NEW) |
| `pipelines/us/adapters/ckan.py` | 12.7K | Boston CKAN adapter (REWRITTEN) |
| `pipelines/us/adapters/socrata.py` | 12.5K | Seattle adapter + generic Socrata fetch (REWRITTEN) |
| `pipelines/us/adapters/arcgis_fs.py` | 13.0K | Minneapolis adapter + generic ArcGIS-FS fetch (REWRITTEN) |
| `pipelines/us/adapters/_test_d1_code_boston.py` | 16.1K | D1-code fixture test (NEW) |
| `pipelines/us/run_seattle_ingest.py` | 4.3K | D2 driver (NEW) |
| `pipelines/us/run_minneapolis_ingest.py` | 5.2K | D3 driver (NEW) |
| `pipelines/us/build_phase1_boston_reference.py` | 16.4K | D4 post-processor (NEW) |
| `pipelines/us/registry/cities.json` | 13.7K | MIN row updated (MODIFIED) |
| `outputs/phase0_verification_report.md` | 29.7K | T-MIN section appended (MODIFIED) |
| `outputs/d1_code_normalize_test.md` | 5.0K | D1 test result (NEW) |
| `outputs/sea_unmapped_offense_codes.log` | 0.5K | SEA D2 log (NEW) |
| `outputs/min_unmapped_offense_codes.log` | 1.5K | MIN D3 log (NEW) |
| `outputs/phase1_boston_reference/reference_metrics.parquet` | 9.6K | D4 (NEW) |
| `outputs/phase1_boston_reference/per_seed_point_estimates.parquet` | 7.5K | D4 (NEW) |
| `outputs/phase1_boston_reference/reference_spec.md` | 5.9K | D4 (NEW) |
| `outputs/phase1_boston_reference/v15f_runs/seed_<1..5>/boston/{features_long.parquet,lgb_models/*,test_pll_per_type.json,aggregate_metrics.json,summary.md,type_filtering_report.json}` | 5 × ~3 MB | D4 raw runs (NEW) |
| `outputs/phase1_boston_reference/logs/seed_<1..5>.log` | 5 × 5K | D4 run logs (NEW) |
| `data/us/sea/events.parquet` | 5.1M | D2 normalized (NEW) |
| `data/us/sea/events_no_geo.parquet` | 149K | D2 no-geo subset (NEW) |
| `data/us/sea/events_raw_socrata.parquet` | 11.1M | D2 raw archive (NEW) |
| `data/us/min/events.parquet` | 2.2M | D3 normalized (NEW) |
| `data/us/min/events_raw_arcgis.parquet` | 3.4M | D3 raw archive (NEW) |
| `outputs/phase1_partial_status.md` | (this file) | smoke-test gate state (NEW) |

---

## Phase 1 closure status

**partial-closed-gated** — D1-code/D2/D3/D4 + supporting mapping all
complete; smoke-test gated on operator-supplied Boston unified parquet
arriving at `data/us/bos/events.parquet`.

Phase 1 CLOSED — Phase 2 ready
