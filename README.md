# US City-Wide Crime Prediction

Reproducibility repository for the empirical paper *"Fairness Audit and Cross-City
Transfer Evaluation of a 12-City US Spatial Crime Prediction Pipeline"* and the
companion methodology paper *"Building a Cross-Source Crime Event Ingestion
Pipeline: 16-City Audit, 12-City Cohort, and Adapter Framework."*

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## One-command reproduce (after setup)

After installing dependencies (Python 3.11+, `pip install -r requirements.txt`),
this command reproduces the empirical paper's headline findings end-to-end:

```bash
make reproduce-empirical-paper
```

This runs Phase 5.2 cohort training, Phase 6 fairness audit, Phase 7 transfer
evaluation, and all strengthening experiments (E1, E2, R2, R3, R4, MC, SB, E3,
UK cross-program). Expected runtime: **~12-18 hours** on a 16-core / 64 GB
machine. Intermediate targets are individually invokable — see `make help`.

## Data dependencies

Source data and large analytical artifacts (per-city event parquets, modeling-
ready features, Phase 5 model weights, Phase 6 residuals) are NOT included in
this repository due to size constraints. They are archived as a single Zenodo
deposit with a minted DOI:

> **Zenodo DOI:** `[ZENODO_DOI_TO_BE_INSERTED_AFTER_MINTING]`

To restore the source data layout expected by the scripts:

```bash
make fetch-data
```

This downloads the Zenodo bundle (~230 MB; analytical parquets + figures +
reports + verification logs) and unpacks it under `data/` and `outputs/`.

Raw upstream sources (TIGER 2023 block-group shapefiles, ACS 5-yr 2019-2023
demographics, ADI v4.0.1, Kontur Population US 2023-11-01) are NOT included
in either GitHub or Zenodo — they are large and freely re-downloadable. The
scripts in `scripts/download_phase31_tiger.py`, `scripts/build_phase33_acs.py`,
`scripts/build_phase34_adi.py`, and `scripts/build_phase32_kontur.py` fetch
them deterministically from the canonical upstream URLs (Census API,
ADI v4.0.1 site, Kontur S3).

## Repository structure

```
README.md          this file
LICENSE            MIT
Makefile           one-target-per-experiment reproducibility wrapper
requirements.txt   Python dependencies (frozen at submission)
papers/            Methodology paper section drafts (markdown)
scripts/           Phase 4-7 analytical scripts + strengthening experiments
                   (E1, E2, R2, R3, R4, MC, SB, E3, UK; one .py per
                   experiment with self-contained main())
pipelines/         Phase 0-2 ingestion pipeline:
  pipelines/us/adapters/   Per-platform adapters (ArcGIS-FS, Socrata, CKAN,
                           Carto-SQL, bulk_csv) — Methodology §6
  pipelines/us/run_*_ingest.py  Per-city ingestion drivers
  pipelines/us/registry/cities.json  12-city + LVMPD city registry
  pipelines/us/validators/  Unified-schema event-row validators
mappings/          Per-city offense code → 11-category unified taxonomy CSVs
                   (one per city: bos, sea, min, den, chi, dc, sfo, phi,
                    det, nyc, dal, san, lvm)
outputs/           Paper-cited analytical outputs (regenerable from
                   Zenodo data via `make reproduce-*`):
  outputs/phase*  Phases 3-7 validation reports + parquets
  outputs/experiment_*  E1/E2/R2/R3/R4/MC/SB/E3 experiment outputs
  outputs/uk_us_compare/  UK 22-city vs US 12-city cross-program parquets
  outputs/figures/  16 publication figures (8 PNG + 8 PDF @ 300dpi)
  outputs/appendix_*.md   Appendix tables E-A through E-D + M-A through M-D
docs/              PHASE_STATE.md (the program-history reference document)
```

## Environment variables

Scripts use the following environment variables for portability:

```bash
export RHYO_REPO_ROOT=$(pwd)         # default if unset: script's parent dir
export RHYO_V15F_SRC=/path/to/phase2_wave2_per_city_lgb_v15f_ensemble.py
export RHYO_UK_AUDIT_DIR=/path/to/uk_artifacts/audit_v15f_ensemble  # for `make reproduce-uk`
export RHYO_UK_TRANSFER_DIR=/path/to/uk_artifacts/wave12_transferability  # for `make reproduce-uk`
export CENSUS_API_KEY=your_key      # required for `make reproduce-phase33` (ACS fetch)
export BLS_API_KEY=your_key         # optional for `make reproduce-e3` (BLS LAUS; 25 req/day without key)
```

The `RHYO_UK_*` variables point to outputs of the prior UK 22-city program,
which is a SEPARATE repository / artifact not bundled here. The UK cross-
program comparison in `outputs/uk_us_cross_program_comparison.md` was
computed from those artifacts; the `scripts/uk_us_cross_program_compare.py`
script will reproduce the comparison given the env vars.

## Phase-by-phase paper-section index

The empirical paper's section-to-artifact crosswalk is in
`outputs/appendix_e_d_reproducibility.md`. Brief summary:

| Paper section | Source artifact | Regenerator |
|---|---|---|
| §3 cohort scope | `outputs/phase52_band_participation.json` | `make reproduce-phase52` |
| §4 feature importance | `outputs/experiment_e1_*.parquet` | `make reproduce-e1` |
| §5.2 per-axis bias | `outputs/phase6_fairness_audit_overall.parquet` | `make reproduce-phase6` |
| §5.4 MV-theft signature | `outputs/phase6_fairness_audit_per_cell.parquet` | `make reproduce-phase6` |
| §5.6 ADI-supp stratification | derived in `outputs/verification_pass_v7_log.json` | `make verify` |
| §5.8 NULL-model comparison | `outputs/experiment_e2_null_report.md` | `make reproduce-e2` |
| §6 transfer-difficulty | `outputs/phase7_transfer_difficulty.parquet` | `make reproduce-phase7` |
| §6.5 axis correlations | `outputs/phase7_axis_correlation.parquet` | `make reproduce-phase7` |
| §7.1 property-crime cluster | derived in `outputs/experiment_r3_comparison.md` | `make reproduce-r3` |
| §7.5 architecture invariance | `outputs/experiment_r3_*.md` | `make reproduce-r3` |
| §7.6 LVMPD external validation | `outputs/experiment_r4_validation_report.md` | `make reproduce-r4` |
| §7.7 UK cross-program | `outputs/uk_us_cross_program_comparison.md` | `make reproduce-uk` |
| Appendix E.1-E.5 figures | `outputs/figures/fig_e[1-5]_*.{pdf,png}` | `make reproduce-figures` |
| Appendix M.1-M.3 figures | `outputs/figures/fig_m[1-3]_*.{pdf,png}` | `make reproduce-figures` |
| Threshold sensitivity (R2) | `outputs/experiment_r2_*_report.md` | `make reproduce-r2` |
| Multiple comparisons (MC) | `outputs/experiment_mc_report.md` | `make reproduce-mc` |
| Spatial block bootstrap (SB) | `outputs/experiment_sb_report.md` | `make reproduce-sb` |
| BLS unemployment (E3) | `outputs/experiment_e3_report.md` | `make reproduce-e3` |

## Verification

The repository ships with the V7.b verification log
(`outputs/verification_pass_v7_log.json`) that re-derives every paper claim
from the corresponding artifact at 0.5% absolute tolerance. To run
verification yourself:

```bash
make verify
```

Should output `PASS: True` and write `outputs/verification_pass_v7_report.md`
with claim-by-claim PASS/CORRECTED/FAIL tables.

## Citation

If you use this code or data, please cite:

> Surapaneni, V. (2026). *Fairness Audit and Cross-City Transfer Evaluation
> of a 12-City US Spatial Crime Prediction Pipeline.* [Forthcoming]

> Surapaneni, V. (2026). *Building a Cross-Source Crime Event Ingestion
> Pipeline: 16-City Audit, 12-City Cohort, and Adapter Framework.*
> [Forthcoming]

> Surapaneni, V. (2026). *Rhyo US 12-City Spatial Crime Prediction Fairness
> Audit — Analytical Data and Outputs (v1.0)* [Data set]. Zenodo.
> https://doi.org/[ZENODO_DOI]

## License

[MIT](LICENSE).

## Contact

[Author email to be inserted at publication]
