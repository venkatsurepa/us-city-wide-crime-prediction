# Appendix E-D — Empirical Paper Reproducibility Statement

## Compute environment

| Component | Value |
|---|---|
| Server | Hetzner dedicated |
| OS | Ubuntu 24.04.3 LTS (Noble Numbat) |
| CPU | 20 logical cores |
| RAM | 62 GiB |
| Python | 3.12.3 |

### Modeling library versions

| Library | Version |
|---|---|
| lightgbm | 4.6.0 |
| pandas | 3.0.2 |
| numpy | 2.4.4 |
| scipy | 1.17.1 |
| scikit-learn | 1.8.0 |
| statsmodels | 0.14.6 |
| pyarrow | 24.0.0 |
| h3 | 4.4.2 |
| geopandas | 1.1.3 |
| shapely | 2.1.2 |
| pyogrio | 0.12.1 |

## Per-phase wall-clock (modeling + analysis phases)

| Phase | Task | Wall-clock |
|---|---|---|
| 5.1 | v15f US-adapter + BOS smoke (5 seeds × 3 bands) | ~50 s |
| 5.2 | full 11-city training (55 city-seed runs) | 28 min |
| 6 | 5-axis fairness audit (3-level OLS + bootstrap) | 35 min |
| 7 | cross-city transfer (560 pairs + difficulty + axis corr) | ~10 min |
| Verification | V1-V6 read-only extraction | < 1 min |
| E1 | per-band feature importance | < 1 min |

Phase 5.2 + 6 dominate; total modeling+analysis wall-clock ≈ 75 min.
All single-machine, no GPU.

## SHA-256 hash manifest (key outputs)

| Artifact | SHA-256 |
|---|---|
| `data/us/r9_cells/features_modeling_ready.parquet` | `4fad1211dc352afbc47bc6abe73f79a951f6c6bc79157c2b2ad7727a95554925` |
| `data/us/nyc/events_v15f.parquet` (example city) | `c652ad7dcb22d9b3e22be5ef2c1c7861b083c9b4670a0c3ee9da8a974c1f5bfc` |
| `outputs/phase52_full_cohort_run/.../nyc/lgb_models/larceny_theft.txt` (example model, seed 1) | `3539816572e21ee4d94f0e0c66c384c86cd9bcb5ff8f0cb8d98d60cf7486ff14` |
| `outputs/phase6_fairness_audit_overall.parquet` | `dddd72333246bc083caf58705a49516c871536808c5ee1d952dc6b5bbdcbe919` |
| `outputs/phase7_transfer_difficulty.parquet` | `c521063ebca8d8c52600093559af7d109428f6562678f4697bf2df7f775507cc` |

(Per-city `events_v15f.parquet` SHAs in Phase 4.2 validation report;
per-(target, band) transfer matrix SHAs in Phase 7 validation report.)

## Public data sources for re-fetching

### Per-city open-data portals

| City | Platform | Endpoint |
|---|---|---|
| BOS | CKAN | `https://data.boston.gov` |
| CHI | Socrata | `https://data.cityofchicago.org/resource/ijzp-q8t2.json` |
| DAL | Socrata | `https://www.dallasopendata.com/resource/qv6i-rri7.json` |
| DC | ArcGIS FS | `https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer` |
| DEN | ArcGIS FS | `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324` |
| DET | ArcGIS FS | `https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services` (per-year RMS_Crime_Incidents_YYYY) |
| MIN | ArcGIS FS | `https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_<YYYY>/FeatureServer/0` |
| NYC | Socrata | `https://data.cityofnewyork.us/resource/qgea-i56i.json` (+ YTD `5uac-w243`) |
| PHI | Carto SQL | `https://phl.carto.com/api/v2/sql` (table `incidents_part1_part2`) |
| SAN | BulkCSV | `https://seshat.datasd.org/police_nibrs/` (per-year CSVs) |
| SEA | Socrata | `https://data.seattle.gov/resource/tazs-3rd5.json` |
| SFO | Socrata | `https://data.sfgov.org/resource/wg3w-h783.json` |

### Covariate sources

| Source | URL | Auth |
|---|---|---|
| Census ACS 5-yr 2019-2023 | `https://api.census.gov/data/2023/acs/acs5` | API key required (free) |
| Kontur Population (US, r8, 2023-11-01) | `https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_US_20231101.gpkg.gz` | none |
| UW Neighborhood Atlas ADI v4.0.1 (2023) | `https://www.neighborhoodatlas.medicine.wisc.edu/` | free account registration |
| TIGER/Line 2023 block groups | `https://www2.census.gov/geo/tiger/TIGER2023/BG/` | none |

## Modeling conventions (for exact reproduction)

- **Window:** 36 months, 2023-05-01 → 2026-05-01 UTC.
- **Split (E3.b):** train = years 1+2 minus calendar-Q4 of each; val = Q4 of years 1+2; test = year 3.
- **Threshold:** bands with ≥ 10,000 events in window are trained (68 of 132 cells).
- **Model:** LightGBM Poisson, `log_pop_kontur` init-score offset, 5-seed ensemble (seeds 1-5).
- **Fairness axes (E2.b):** pct_nh_black, pct_hispanic, pct_nh_asian, adi_natrank, median_hh_income.
- **ADI suppression (E1.d):** binary flag + city-median sentinel for null ADI.
- **Bootstrap:** 1000 cell-level resamples × 5 seeds = 5000 pooled values per metric CI.

Driver scripts: `scripts/run_v15f_us.py` (training adapter),
`scripts/phase6_run_fairness_audit.py` (fairness),
`scripts/phase7_transfer_matrix.py` (transfer).
