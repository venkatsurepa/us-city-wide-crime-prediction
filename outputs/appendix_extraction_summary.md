# Appendix Extraction Pass — Combined Deliverable Manifest

**Date:** 2026-05-21  •  **Mode:** read-only (no parquets or modeling-ready files modified).

## File manifest (8 appendices)

| Appendix | File | Size | SHA-256 (16) | Rows / scope |
|---|---|---:|---|---|
| **E-A** | `appendix_e_a_per_city_band_metrics.md` | 13.5 KB | `4ca2e45630718526` | 132 (city, band) cells (68 trained / 56 below / 8 zero) |
| **E-B** | `appendix_e_b_per_cell_bias_coefficients.md` | 33.4 KB | `564da697b02fd51c` | 340 (city, band, axis) bias coeffs |
| **E-C** | `appendix_e_c_transfer_matrix.md` | 76.5 KB | `3084cb9ac8ead656` | E-C.1 628 rows (560 cross + 68 self) / E-C.2 67 difficulty / E-C.3 40 axis-band + 5 pooled |
| **E-D** | `appendix_e_d_reproducibility.md` | 4.6 KB | `be8628097d0647ce` | env + lib versions + timings + 5 SHAs + 16 data URLs |
| **M-A** | `appendix_m_a_mapping_audit_reports.md` | 7.6 KB | `468bfa4624ed5ee8` | 12-city mapping audit (1 section/city) |
| **M-B** | `appendix_m_b_taxonomy_spec.md` | 3.6 KB | `211866e1c60d5c8d` | 11-category taxonomy spec + 12-city counts |
| **M-C** | `appendix_m_c_adapter_implementation.md` | 4.9 KB | `1bf6623f3f4e704c` | 5-platform adapter notes |
| **M-D** | `appendix_m_d_reproducibility.md` | 4.5 KB | `fb73c82869a6dade` | ingestion + covariate pipeline reproducibility |

## Row-count verification (stop conditions)

| Check | Expected | Observed | Status |
|---|---|---|---|
| E-A total cells | 132 | 132 | PASS |
| E-A trained / below / zero | 68 / 56 / 8 | 68 / 56 / 8 | **PASS (stop #2)** |
| E-B (city, band, axis) rows | 340 | 340 | **PASS (stop #3)** |
| E-C.1 transfer matrix rows | 560 + 68 self | 628 | PASS |
| E-C.2 difficulty cells | 67 | 67 | PASS |
| E-C.3 axis-band rows | 40 (+5 pooled) | 40 + 5 | PASS |
| M-B taxonomy categories | 11 | 11 | PASS |

## Cross-reference: paper section → appendix → source parquet

| Paper | Section | Appendix | Source |
|---|---|---|---|
| Empirical | §4 calibration results | E-A | `phase52_full_cohort_run/smoke_metrics.parquet` |
| Empirical | §5 fairness audit | E-B | `phase6_fairness_audit_per_cell.parquet` |
| Empirical | §6 cross-city transfer | E-C | `phase7_transfer_matrix_with_cis.parquet`, `phase7_transfer_difficulty.parquet`, `phase7_axis_correlation.parquet` |
| Empirical | Appendix D reproducibility | E-D | env + Phase 4-7 hashes + registry URLs |
| Methodology | mapping audit | M-A | `cities.json` + `mappings/*.csv` + Phase 0-2 records |
| Methodology | Appendix B taxonomy | M-B | `mappings/*.csv` + `phase52_band_participation.json` |
| Methodology | adapter implementation | M-C | `pipelines/us/adapters/*.py` |
| Methodology | reproducibility | M-D | ingestion + Phase 3 covariate scripts |

## Caveats / known gaps

1. **E-C.1 self-pairs** are sourced from the Phase 5.2 in-city diagonal
   (`smoke_metrics.parquet`), not re-predicted — they reuse the same
   5-seed-ensemble metrics. The `Self` column flags them (68 rows).
2. **E-C.3** lists the 40 per-(axis, band) rows that the Phase 7 audit
   produced (8 transfer-eligible bands × 5 axes); the 3 `robbery`
   correlations are statistically degenerate (n=3 targets, perfect rank
   correlation) and are flagged in the Phase 7 report — they appear in
   the table but should not be interpreted.
3. **M-A bucket percentages** are drawn from Phase 0-2 verification
   records (PHASE_STATE per-city closure table). BOS A/B/C were not
   re-decomposed at Phase 1 in the same A/B/C frame as later cities
   (it predates the bucket convention); shown as "—" where unavailable.
4. **M-B NIBRS/UCR crosswalk** column is the conceptual backbone
   (representative codes), not an exhaustive code list — the exhaustive
   per-code mapping lives in `mappings/*.csv`.
5. **No new modeling.** Every number traces to an existing Phase 0-7
   parquet or registry file; this pass is pure extraction + formatting.
