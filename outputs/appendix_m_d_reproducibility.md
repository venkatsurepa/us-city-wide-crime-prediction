# Appendix M-D — Methodology Paper Reproducibility Statement

Shares the compute environment + library versions of Appendix E-D
(Ubuntu 24.04.3 LTS, Python 3.12.3, 20 cores / 62 GiB; lightgbm 4.6.0,
pandas 3.0.2, geopandas 1.1.3, h3 4.4.2, pyogrio 0.12.1). This appendix
emphasizes the ingestion + covariate pipeline rather than modeling.

## Ingestion pipeline (Phase 0-2)

### Adapter framework — `pipelines/us/adapters/`

| File | Role |
|---|---|
| `base.py` | `BaseAdapter`, `AdapterConfig` (fetch → normalize → gate contract) |
| `ckan.py` | CKANAdapter (BOS) |
| `socrata.py` | SocrataAdapter + Seattle/Chicago/SFO/NYC/Dallas |
| `arcgis_fs.py` | ArcGISFSAdapter + Minneapolis/Denver/DC/Detroit |
| `carto_sql.py` | CartoSQLAdapter + Philadelphia |
| `bulk_csv.py` | BulkCSVAdapter + PerYear/SingleFile + SanDiego |
| `_test_d1_bulk_csv.py`, `_test_d1_code_boston.py` | fixture tests |

### Registry + mappings

- **Registry:** `pipelines/us/registry/cities.json` (14 entries: 12 cohort + ATL/CIN dropped; per-city platform, endpoint, mapping file, license, spatial-uncertainty, anonymization scheme, full Phase 0-2 verification notes).
- **Mappings:** `mappings/*.csv` — per-city offense-code → unified-taxonomy crosswalks. Shared base: `nibrs_groupA_to_unified.csv` (used by SEA, SAN, DAL). Boston anchor: `boston_rms_to_unified.csv`. 12 city-specific files total.

### Per-city normalized events (Phase 1-2 output)

`data/us/{city}/events.parquet` — 14-column unified schema (incident_id,
city_id, type_unified, type_local, occurred_at, reported_at, lat, lng,
spatial_uncertainty, h3_r9, h3_r8, source_system, source_license,
ingested_at). 12 cities, 4,377,807 total rows (full archive; 3.97M raw
in the 36-month window).

## Four-city methodology companion baseline

The Phase 1 smoke test validated the US pipeline against the four-city
methodology-paper precedent (Boston + 3 UK cities). `mappings/
boston_fourcity_description_to_unified.csv` and `unified_to_boston_k5.csv`
encode the BPD K5 ↔ unified crosswalk used for that cross-check. Phase 1
smoke test: 3 cities × 2 metrics, all 6 (band, metric) bootstrap CIs
overlapped the reference — confirming taxonomy parity.

## Covariate pipeline (Phase 3)

| Subphase | Script | Output | Vintage |
|---|---|---|---|
| 3.1 TIGER boundaries | `scripts/build_phase31_blockgroups.py` | `data/us/boundaries/block_groups.parquet` (108,534 BGs) | TIGER 2023 |
| 3.2 Kontur population | `scripts/build_phase32_kontur.py` | `data/us/covariates/kontur_population_r9.parquet` (119,784 cells) | Kontur 2023-11-01 |
| 3.3 ACS demographics | `scripts/build_phase33_acs.py` | `data/us/covariates/acs_5yr_2019_2023.parquet` (108,534 BGs) | ACS 5-yr 2019-2023 |
| 3.4 ADI | `scripts/build_phase34_adi.py` | `data/us/covariates/adi_2023_bg.parquet` (108,534 BGs) | UW ADI v4.0.1 (2023) |
| 3.5 r9 integration | `scripts/build_phase35_r9_features.py` | `data/us/r9_cells/features.parquet` (47,369 cells) | — |

### Covariate per-phase wall-clock

| Phase | Wall-clock |
|---|---|
| 3.2 Kontur clip + disaggregate | ~25 s |
| 3.3 ACS fetch (11 states, 1 call each) | 73.5 s |
| 3.4 ADI parse + join | < 30 s |
| 3.5 r9 feature build + events_monthly | ~25 s |

## Validation gates (the SCP gate)

Every adapter must pass: **Bucket C = 0.00%** (no unmapped offense codes
leak into the unified taxonomy). All 12 cohort cities pass. Per-city
A/B/C bucket decomposition in Appendix M-A.

## Public data sources

Same as Appendix E-D (per-city portals + Census ACS + Kontur + UW ADI +
TIGER). Census API requires a free key (policy changed 2024-12 — now
required for all queries, no 500/day free tier); UW Neighborhood Atlas
requires free account registration (no programmatic API — operator-
downloaded national CSV).

## Methodology §8.X catalogue (data-quality findings)

§8.4 platform misclassification • §8.5 lookup-table staleness • §8.6
source-side category-broadness truncation (MIN, DC) • §8.7 mid-window
RMS migration (CIN drop) • §8.8 Bucket A reporting verbosity • §8.9
Group-B-as-incident-level divergence (DAL, SAN) • §8.10 sensitive-offense
source-side suppression (DAL) • §8.11 covariate-coverage heterogeneity
(institutional-density ADI suppression) • §8.12 bounded-national-percentile
cohort comparability • §8.13 per-band fairness-bias hierarchy • §8.14
transfer difficulty ~ demographic distinctiveness. Consolidation sweep
recommended before submission.
