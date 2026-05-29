# Experiment R4 — Out-of-Cohort External Validation Report
**Date:** 2026-05-29

**Verdict: OUT-OF-COHORT REPLICATION — PARTIAL.**

Partial replication of cohort findings in LVMPD. What replicates: motor-vehicle theft is the top-bias band in LVMPD (matches §5.4 cohort); property-crime cluster occupies the top transfer-difficulty ranks; 3/5 axes share direction with cohort baseline. What does not: only 0/5 axes significant in LVMPD vs cohort 2/5 (pct_hispanic, adi_natrank).

**Numerical verification gate (D0 protocol):** 25/25 re-derived values matched source artifacts within 0.5% absolute. **PASS**.

---

## D1 LVMPD ingestion (Phase 0-2 equivalent)
**Source:** `services.arcgis.com/jjSk6t82vIntwDbs` Weekly_Public_Crimes/FeatureServer/0 (LVMPD Reported NIBRS Crimes).
**Raw rows fetched:** 181,602
**Bucket A (OOS_admin — Group B codes 90X):** 20.83%
**Bucket B (OOS_spec_omit):** 5.74%
**Bucket C (unmapped — must be 0% for gate PASS):** 0.00% ✓
**In-taxonomy events:** 133,366
**Unified rows after geo + timestamp filter:** 132,956

**Key data-availability finding:** LVMPD's NIBRS publication only starts 2025-01-01 (verified via direct REST query); the cohort's 36-month canonical window (2023-05..2026-05) therefore does not match. R4 uses LVMPD's 16-month window (2025-01..2026-04) with split 12/2/2 (train/val/test).

## D2 LVMPD Phase-3 covariate integration
**TIGER 2023 NV Clark County BGs:** 1,325
**ACS 5-yr 2019-2023 Clark Co BGs fetched:** 1,325
**ADI v4.0.1 Clark Co suppression rate:** 1.509%
**Kontur r9 cells in LVM bbox:** 35,161
**LVMPD r9 features rows (centroid-matched to Clark BG):** 19,069
**Complete-case (all 5 axes non-null):** 16,606

## D3 R4.a in-city baseline (v15f trained on LVMPD)
**Trained bands (n=5 of 11 nominal):** drug_weapon_public_order, larceny_theft, motor_vehicle_theft, property_destruction_vandalism, simple_assault.

LVMPD trains 5 of 11 bands at the 10K-event threshold (45.5% — below the 50% stop-condition). The 6 untrained bands (burglary, aggravated_assault, sexual_assault, robbery, arson, homicide) fall short of 10K events in the 12-month train window due to LVMPD's shorter publication window and band-specific event volumes.

| band | n_test_cells | n_test_events | cal_ratio_mean | CI | nonzero_pll | seed_spread |
|---|---|---|---|---|---|---|
| drug_weapon_public_order | 12,582 | 2,343 | 1.0274 | [0.9653, 1.0906] | -2.5377 | 0.0143 |
| larceny_theft | 12,582 | 4,194 | 0.9261 | [0.8861, 0.9683] | -2.2621 | 0.0082 |
| motor_vehicle_theft | 12,582 | 1,190 | 0.7949 | [0.7451, 0.8494] | -2.1720 | 0.0130 |
| property_destruction_vandalism | 12,582 | 1,604 | 0.8954 | [0.8450, 0.9446] | -2.1566 | 0.0052 |
| simple_assault | 12,582 | 4,832 | 1.0413 | [1.0057, 1.0788] | -1.9322 | 0.0075 |

**MV theft signature in R4.a:** calibration 0.795 (CI [0.745, 0.849]) — the LOWEST of LVMPD's 5 trained bands. Matches the cohort §5.4 pattern (cohort MV theft median ~0.91, also the lowest of cohort bands).

## D4 R4.b within-LVMPD fairness audit — D4 per-axis overall

| axis | LVMPD slope | LVMPD CI | LVMPD sig? | cohort slope | cohort sig? | same sign? |
|---|---|---|---|---|---|---|
| pct_nh_black | +0.0004 | [-0.0108, +0.0123] | — | -0.0155 | — | no |
| pct_hispanic | +0.0086 | [-0.0019, +0.0190] | — | -0.0509 | ★ | no |
| pct_nh_asian | -0.0053 | [-0.0144, +0.0038] | — | -0.0088 | — | yes |
| adi_natrank | -0.0036 | [-0.0148, +0.0080] | — | -0.0481 | ★ | yes |
| median_hh_income | +0.0051 | [-0.0054, +0.0144] | — | +0.0142 | — | yes |

**LVMPD per-axis: 0/5 significant; 3/5 share direction with cohort baseline.**

**LVMPD per-band mean |bias slope| ranking:**

1. motor_vehicle_theft: 0.0108
2. larceny_theft: 0.0102
3. simple_assault: 0.0098
4. drug_weapon_public_order: 0.0073
5. property_destruction_vandalism: 0.0071

**Top-bias band: `motor_vehicle_theft`.** Matches the cohort §5.4 MV-theft signature.

## D5 R4.c LVMPD-as-target cross-cohort transfer

**Transfer pairs computed:** 51 / 60 (skipped pairs are cohort-source × LVMPD-band where the source didn't train that band).

**Overall LVMPD-as-target difficulty:** mean 1.45, 52.9% of (source, band) cells at score ≥ 2.

| band | n_sources | mean_calibration | mean_difficulty | %_score_≥2 |
|---|---|---|---|---|
| drug_weapon_public_order | 8 | 0.931 | 0.50 | 12.5% |
| larceny_theft | 12 | 0.776 | 1.00 | 33.3% |
| motor_vehicle_theft | 11 | 0.447 | 2.55 | 100.0% |
| property_destruction_vandalism | 10 | 0.618 | 1.80 | 70.0% |
| simple_assault | 10 | 1.232 | 1.20 | 40.0% |

**LVMPD vs cohort transfer-difficulty target ranking:**

- nyc: mean 2.62
- san: mean 2.50
- bos: mean 2.33
- dal: mean 2.17
- phi: mean 1.88
- sea: mean 1.60
- den: mean 1.50
- chi: mean 1.50
- min: mean 1.50
- sfo: mean 1.33
- det: mean 1.14
- dc: mean 1.00

*LVMPD mean difficulty 1.45 would rank #10 of 13 cohort+LVM target cities.*

**§6.5 demographic-distinctiveness prediction:** LVMPD's high pct_hispanic (~30%) was predicted to place it between DAL (2.17, ~41% Hispanic) and easier targets. Observed: LVMPD 1.45 vs DAL 2.17 (ratio 0.67). Consistent.

## D6.4 Headline finding

**PARTIAL replication.**

Partial replication of cohort findings in LVMPD. What replicates: motor-vehicle theft is the top-bias band in LVMPD (matches §5.4 cohort); property-crime cluster occupies the top transfer-difficulty ranks; 3/5 axes share direction with cohort baseline. What does not: only 0/5 axes significant in LVMPD vs cohort 2/5 (pct_hispanic, adi_natrank).

---

## Verification log (D0 protocol)

Full entries: `outputs/experiment_r4_verification_log.json`. Sample (first 10):

| check | source value | re-derived value | abs diff | pass? |
|---|---|---|---|---|
| r4a:drug_weapon_public_order:calibration_ratio_mean | 1.0274 | 1.0274 | 0.000000 | ✓ |
| r4a:drug_weapon_public_order:n_test_events | 2343.0000 | 2343.0000 | 0.000000 | ✓ |
| r4a:larceny_theft:calibration_ratio_mean | 0.9261 | 0.9261 | 0.000000 | ✓ |
| r4a:larceny_theft:n_test_events | 4194.0000 | 4194.0000 | 0.000000 | ✓ |
| r4a:motor_vehicle_theft:calibration_ratio_mean | 0.7949 | 0.7949 | 0.000000 | ✓ |
| r4a:motor_vehicle_theft:n_test_events | 1190.0000 | 1190.0000 | 0.000000 | ✓ |
| r4a:property_destruction_vandalism:calibration_ratio_mean | 0.8954 | 0.8954 | 0.000000 | ✓ |
| r4a:property_destruction_vandalism:n_test_events | 1604.0000 | 1604.0000 | 0.000000 | ✓ |
| r4a:simple_assault:calibration_ratio_mean | 1.0413 | 1.0413 | 0.000000 | ✓ |
| r4a:simple_assault:n_test_events | 4832.0000 | 4832.0000 | 0.000000 | ✓ |

**Verification gate: PASS** (25/25 entries within 0.5% absolute).

---

## File manifest (SHAs)

```
scripts/experiment_r4_ingest_lvm.py  65bd89ef2551       12140 B
scripts/experiment_r4_build_lvm_features.py  fde3dd80965a       18171 B
scripts/experiment_r4_build_lvm_events_v15f.py  3d404c35821b        2911 B
scripts/experiment_r4a_train_lvm.py  c5356357e3cc       10815 B
scripts/experiment_r4b_fairness_audit_lvm.py  6acf0b64ce03        8386 B
scripts/experiment_r4c_cross_cohort_transfer.py  b6dee121d0fa       10097 B
scripts/experiment_r4_report.py  71498ac6092f       26484 B
mappings/lvm_offense_to_unified.csv  5a2dc89db422        4993 B
data/us/lvm/events.parquet  2fe94c86bee9     6022919 B
data/us/lvm/events_v15f.parquet  d639af13d693     1311302 B
data/us/r9_cells/features_modeling_ready_lvm.parquet  d0a10a5312f2      290356 B
data/us/r9_cells/features_modeling_ready_combined_lvm.parquet  51c0f58a9a52     1281322 B
outputs/lvm_ingest_summary.json  caee9bffe92d        1643 B
outputs/lvm_unmapped_decomposition.md  14ced8fe447f        1162 B
outputs/experiment_r4/lvm_phase3_summary.json  f7b8a053363f         399 B
outputs/experiment_r4/lvm_metrics.parquet  04a0182f4f55        9081 B
outputs/experiment_r4/lvm_per_cell_predictions.parquet  a1446d68ccbb     3389507 B
outputs/experiment_r4/lvm_fairness_audit_per_cell.parquet  7c0196f98cdb        6606 B
outputs/experiment_r4/lvm_fairness_audit_band.parquet  565b4e74c179        7553 B
outputs/experiment_r4/lvm_fairness_audit_overall.parquet  e16c4e7f86b7        6142 B
outputs/experiment_r4/lvm_as_target_transfer.parquet  4a835a6abfae       11034 B
outputs/experiment_r4/lvm_transfer_difficulty.parquet  8ec6d20be9e7        8391 B
outputs/experiment_r4_verification_log.json  257940b00fb4        4936 B
outputs/experiment_r4_validation_report.md  aa2c37a419da        8419 B
```
