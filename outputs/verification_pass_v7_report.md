# V7 Verification Pass Report
**Date:** 2026-05-29

**Tolerance:** 0.5% absolute (delta > 5% → halt-flag).

**Entries:** 74 (68 PASS, 6 CORRECTED — 0 > 5%, 0 FAIL).

**Overall gate: PASS**.

## D2.1 PASS list

| claim_id | paper | re-derived | delta% |
|---|---|---|---|
| abstract:cohort_unified_events | 3969065 | 3969065 | 0.0 |
| cohort:r9_cells | 47369 | 47369 | 0.0 |
| cohort:tiger_block_groups | 108534 | 108534 | 0.0 |
| cohort:kontur_r9_cells | 119784 | 119784 | 0.0 |
| cohort:total_population_M | 19.3 | 19.312 | 0.0622 |
| p5.2:trained_cells_10K | 68 | 68 | 0.0 |
| p5.2:below_threshold_10K | 56 | 56 | 0.0 |
| p5.2:zero_event_cells | 8 | 8 | 0.0 |
| p5.2:trained_pct | 51.5 | 51.515 | 0.0291 |
| r2_5k:trained_cells | 81 | 81 | 0.0 |
| fi:Temporal_pct | 49.1 | 49.11 | 0.0204 |
| fi:Density_pct | 26.9 | 26.945 | 0.1673 |
| fi:Cross-type_pct | 15.0 | 15.046 | 0.3067 |
| e2:n_null_worse_pll | 57 | 57 | 0.0 |
| e2:n_equivalent | 11 | 11 | 0.0 |
| e2:cohort_mean_delta_pll | -0.0099 | -0.0099 | 0.0 |
| e2:cohort_delta_pll_ci_lo | -0.0124 | -0.0124 | 0.0 |
| e2:cohort_delta_pll_ci_hi | -0.0074 | -0.0074 | 0.0 |
| e2:pct_calib_shift_lt_002 | 94.1 | 94.118 | 0.0191 |
| e2:null_audit_n_sig | 5 | 5 | 0.0 |
| p6:overall_slope:pct_hispanic | -0.0509 | -0.0509 | 0.0 |
| p6:overall_slope:adi_natrank | -0.0481 | -0.0481 | 0.0 |
| p6:overall_slope:pct_nh_black | -0.0155 | -0.0155 | 0.0 |
| p6:overall_slope:pct_nh_asian | -0.0088 | -0.0088 | 0.0 |
| p6:overall_slope:median_hh_income | 0.0142 | 0.0142 | 0.0 |
| p5.4:soft_flagged_count | 7 | 7 | 0.0 |
| p5.4:mv_theft_trained_cells | 11 | 11 | 0.0 |
| s5.6:supp_high_mean_abs_slope | 0.119 | 0.1194 | 0.3361 |
| s5.6:supp_low_mean_abs_slope | 0.078 | 0.0781 | 0.1282 |
| p7:n_cells | 67 | 67 | 0.0 |
| p7:L0_count | 3 | 3 | 0.0 |
| p7:L1_count | 25 | 25 | 0.0 |
| p7:L2_count | 21 | 21 | 0.0 |
| p7:L3p_count | 18 | 18 | 0.0 |
| p7:L2plus_pct | 58.2 | 58.209 | 0.0155 |
| p7:L3plus_pct | 26.9 | 26.866 | 0.1264 |
| p7:target_mean:nyc | 2.62 | 2.625 | 0.1908 |
| p7:target_mean:san | 2.5 | 2.5 | 0.0 |
| p7:target_mean:bos | 2.33 | 2.333 | 0.1288 |
| p7:target_mean:dal | 2.17 | 2.167 | 0.1382 |
| s6.5:overall_rho:pct_hispanic | 0.318 | 0.318 | 0.0 |
| s6.5:overall_p:pct_hispanic | 0.009 | 0.009 | 0.0 |
| s6.5:overall_rho:pct_nh_asian | 0.249 | 0.249 | 0.0 |
| s6.5:overall_p:pct_nh_asian | 0.042 | 0.042 | 0.0 |
| s6.5:top3_correlations | larceny_theft×pct_nh_asian=0.716; property_destruction_vandalism×pct_hispanic=0.649; motor_vehicle_theft×pct_hispanic=0.642 | larceny_theft×pct_nh_asian=0.716; property_destruction_vandalism×pct_hispanic=0.649; motor_vehicle_theft×pct_hispanic=0.642 | 0.0 |
| s6.5:band_rho:larceny_theft:pct_nh_asian | 0.72 | 0.72 | 0.0 |
| s6.5:band_rho:property_destruction_vandalism:pct_hispanic | 0.65 | 0.65 | 0.0 |
| s6.5:band_rho:motor_vehicle_theft:pct_hispanic | 0.64 | 0.64 | 0.0 |
| r2_2_5k:L2plus_pct | 67.7 | 67.742 | 0.062 |
| r2_5k:L2plus_pct | 55.6 | 55.556 | 0.0791 |
| r3:rank:v15f:motor_vehicle_theft | 1 | 1 | 0.0 |
| r3:rank:r3a:motor_vehicle_theft | 2 | 2 | 0.0 |
| r3:rank:r3b:motor_vehicle_theft | 1 | 1 | 0.0 |
| r3:rank:v15f:larceny_theft | 2 | 2 | 0.0 |
| r3:rank:r3a:larceny_theft | 1 | 1 | 0.0 |
| r3:rank:r3b:larceny_theft | 2 | 2 | 0.0 |
| r3:rank:v15f:burglary | 3 | 3 | 0.0 |
| r3:rank:r3a:burglary | 7 | 7 | 0.0 |
| r3:rank:r3b:burglary | 7 | 7 | 0.0 |
| r3:rank:v15f:property_destruction_vandalism | 4 | 4 | 0.0 |
| r3:rank:r3a:property_destruction_vandalism | 4 | 4 | 0.0 |
| r3:rank:r3b:property_destruction_vandalism | 4 | 4 | 0.0 |
| r3:n_axes_same_sign | 5 | 5 | 0.0 |
| r3:n_axes_sig_same_sign | 2 | 2 | 0.0 |
| r4:mv_theft_cal | 0.795 | 0.795 | 0.0 |
| r4:n_trained_bands | 5 | 5 | 0.0 |
| r4:mv_theft_transfer_L2plus_pct | 100.0 | 100.0 | 0.0 |
| r4:prop_dest_transfer_L2plus_pct | 70.0 | 70.0 | 0.0 |

## D2.2 CORRECTED list (n=6)

| claim_id | paper | re-derived | delta% | notes |
|---|---|---|---|---|
| fi:ADI-suppression-flag_pct | 0.13 | 0.126 | 3.0769 |  |
| r2_2_5k:trained_cells_clean_count | 93 | 91 | 2.1505 | R2 D6 report value = 93 (degenerate DC aggravated/burglary excluded) |
| r2_2_5k:trained_cells_raw | 95 | 93 | 2.1053 | PHASE_STATE.md launch value = 95 |
| fi:Spatial_pct | 1.6 | 1.619 | 1.1875 |  |
| cohort:in_cohort_events_M | 3.86 | 3.895 | 0.9067 | raw sum: 3,895,284 |
| fi:Fairness+SES_pct | 7.2 | 7.154 | 0.6389 |  |

## D2.3 FAIL list (n=0)

(none — every claim mapped to a verifiable artifact)

## D2.4 RECONCILE list

- **R2 2.5K cell count**: paper draft has 95 (PHASE_STATE.md launch value) and 93 (R2 D6 report value, excluding 2 degenerate DC cells). Re-derived raw count: 93. Clean count (DC degenerates excluded): 91.

- **Soft-flagged cells (§5.4 vs Fig E.1)**: see D3 below.

## D2.5 Reviewer-anticipation list

- §5.2 per-axis overall bias: paper currently reports point estimates (e.g., pct_hispanic -0.0509) — recommend adding 95% CI in main text (currently in appendix table only).
- §6.5 axis Spearman correlations: paper reports rho values; recommend also citing p-values inline for reviewer convenience.
- §7.1 property-crime cluster: paper notes within-cluster ranking inversion (MV theft #1 on bias-coefficient, burglary #1 on transfer-difficulty); recommend explicit mean|bias-slope| values in main text not just appendix.
- §7.6 LVMPD partial replication: paper recommends acknowledging the 16-mo window constraint may attenuate statistical power; recommend explicit power comparison note.

---

## V7.D3 Soft-flagged cell reconciliation

Re-derived soft-flagged set from `outputs/phase52_full_cohort_run/smoke_metrics.parquet` (calibration_ratio_mean outside [0.80, 1.25]):

| city | band | calibration_ratio_mean | CI |
|---|---|---|---|
| dc | motor_vehicle_theft | 0.6534 | [0.6193, 0.6843] |
| sfo | motor_vehicle_theft | 0.6578 | [0.6334, 0.6830] |
| den | motor_vehicle_theft | 0.6913 | [0.6706, 0.7118] |
| chi | robbery | 0.6995 | [0.6784, 0.7209] |
| san | motor_vehicle_theft | 0.7929 | [0.7665, 0.8207] |
| sfo | burglary | 0.7949 | [0.7632, 0.8261] |
| chi | burglary | 1.4108 | [1.3806, 1.4418] |

**Total: 7 soft-flagged cells.**

**Comparison:**

- §5.4 paper claim (DC/DEN/SFO MV theft + SAN boundary): [('dc', 'motor_vehicle_theft'), ('den', 'motor_vehicle_theft'), ('san', 'motor_vehicle_theft'), ('sfo', 'motor_vehicle_theft')] present; [] missing from re-derived set.
- Fig E.1 caption (CHI/SFO burglary, DC/DEN/SAN MV theft, CHI/PHI robbery): [('chi', 'burglary'), ('chi', 'robbery'), ('dc', 'motor_vehicle_theft'), ('den', 'motor_vehicle_theft'), ('san', 'motor_vehicle_theft'), ('sfo', 'burglary')] present; [('phi', 'robbery')] missing from re-derived set.
- Cells in re-derived set but neither paper nor E.1 claims: [].

**Verdict:** Both paper §5.4 and Fig E.1 caption diverge from re-derived set; recommend re-stating both with the verified soft-flagged list above.

---

## File manifest (SHAs)

```
scripts/verification_pass_v7.py  d6af86aa0871       34308 B
outputs/verification_pass_v7_log.json  e8bcb9710818       25053 B
outputs/verification_pass_v7_report.md  636cd214927f        9018 B
outputs/phase52_full_cohort_run/smoke_metrics.parquet  f62d8062a510       17541 B
outputs/phase52_band_participation.json  268681f16524       14989 B
outputs/phase6_fairness_audit_overall.parquet  dddd72333246        6190 B
outputs/phase6_fairness_audit_per_cell.parquet  1023ac5b26a3       21873 B
outputs/phase7_transfer_difficulty.parquet  c521063ebca8       10803 B
outputs/phase7_axis_correlation.parquet  4a3a29f48d0a        4462 B
outputs/experiment_e1_summary.json  33485fc6267a        1808 B
outputs/experiment_e2_null/comparison_summary.json  10ff2234e8f7        2031 B
outputs/experiment_e2_null/fairness_audit_overall.parquet  246b5aacbd7e        6190 B
outputs/experiment_r2_2_5k/metrics.parquet  b15cdd5cb0e2       19899 B
outputs/experiment_r2_2_5k/transfer_difficulty.parquet  e8d15fb9766d       12225 B
outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet  8adda89f3899        9019 B
outputs/experiment_r3_compare/d3_3_band_ranking.parquet  d0ae52ca5789        6078 B
outputs/experiment_r4/lvm_metrics.parquet  04a0182f4f55        9081 B
outputs/experiment_r4/lvm_transfer_difficulty.parquet  8ec6d20be9e7        8391 B
```
