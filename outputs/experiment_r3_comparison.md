# Experiment R3 — Cross-architecture comparison
**Status:** R3.a Poisson GLM + R3.b hierarchical Bayesian Poisson trained on the same per-(city, band) frame as v15f. All comparisons hold the data, split (E3.b interleaved year-3, train=18 mo / test=12 mo), and feature set (5 fairness axes + adi_suppressed) constant.
## Convergence + runtime
- **R3.a (Poisson GLM, statsmodels):** 68/68 cells converged in 7.6s.
- **R3.b (hierarchical Bayesian, numpyro SVI):** True all bands converged in 429.0s (30000 steps × 8 bands; max tail ELBO rel-std 0.0006).

## D3.1 Per-(city, band) calibration ratio agreement
Across 68 trained (city, band) cells:
- All three architectures calibrated (∈ [0.85, 1.15]): **37** (54.4%).
- All three off (< 0.80 or > 1.25): **7** (10.3%).
- Soft-flagged ∪ off across all three: **11** (v15f-only soft/off: 0).
- **Property-crime cluster (MV-theft + burglary + property-destruction): 9 of 29 cells are non-calibrated under all three architectures.**

Full per-cell table (excerpt; full parquet at `outputs/experiment_r3_compare/d3_1_calibration_three_way.parquet`):

| city | band | v15f | r3a (GLM) | r3b (Bayes) | agree calibrated? |
|---|---|---|---|---|---|
| bos | larceny_theft | 0.989 | 0.967 | 0.958 | yes |
| bos | property_destruction_vandalism | 1.006 | 0.937 | 0.932 | yes |
| bos | simple_assault | 0.957 | 0.877 | 0.888 | yes |
| chi | aggravated_assault | 0.934 | 0.872 | 0.867 | yes |
| chi | burglary | 1.411 | 1.451 | 1.449 | no — all off |
| chi | drug_weapon_public_order | 0.936 | 0.922 | 0.908 | yes |
| chi | larceny_theft | 0.950 | 0.914 | 0.912 | yes |
| chi | motor_vehicle_theft | 0.911 | 0.772 | 0.772 | mixed |
| chi | property_destruction_vandalism | 0.995 | 0.917 | 0.919 | yes |
| chi | robbery | 0.700 | 0.594 | 0.598 | no — all off |
| chi | simple_assault | 1.004 | 0.957 | 0.953 | yes |
| dal | burglary | 1.016 | 0.924 | 0.921 | yes |
| dal | drug_weapon_public_order | 1.216 | 1.220 | 1.209 | mixed |
| dal | larceny_theft | 1.080 | 0.968 | 0.978 | yes |
| dal | motor_vehicle_theft | 0.825 | 0.625 | 0.618 | mixed |
| dal | property_destruction_vandalism | 0.946 | 0.822 | 0.821 | mixed |
| dal | simple_assault | 0.906 | 0.831 | 0.848 | mixed |
| dc | larceny_theft | 0.901 | 0.814 | 0.808 | mixed |
| dc | motor_vehicle_theft | 0.653 | 0.518 | 0.504 | no — all off |
| den | burglary | 0.915 | 0.885 | 0.894 | yes |
| den | drug_weapon_public_order | 0.976 | 0.980 | 0.977 | yes |
| den | larceny_theft | 1.021 | 0.964 | 0.966 | yes |
| den | motor_vehicle_theft | 0.691 | 0.537 | 0.541 | no — all off |
| den | property_destruction_vandalism | 0.985 | 0.905 | 0.913 | yes |
| den | simple_assault | 1.117 | 1.169 | 1.161 | mixed |
| det | aggravated_assault | 0.994 | 0.975 | 1.006 | yes |
| det | burglary | 0.917 | 0.971 | 0.935 | yes |
| det | drug_weapon_public_order | 1.018 | 0.981 | 1.045 | yes |
| det | larceny_theft | 1.012 | 1.021 | 0.993 | yes |
| det | motor_vehicle_theft | 0.825 | 0.786 | 0.806 | mixed |
| det | property_destruction_vandalism | 0.943 | 0.903 | 0.892 | yes |
| det | simple_assault | 1.016 | 1.006 | 1.011 | yes |
| min | larceny_theft | 1.012 | 0.979 | 0.979 | yes |
| min | motor_vehicle_theft | 0.914 | 0.831 | 0.827 | mixed |
| nyc | aggravated_assault | 0.967 | 0.911 | 0.912 | yes |
| nyc | burglary | 0.889 | 0.841 | 0.843 | mixed |
| nyc | drug_weapon_public_order | 0.947 | 0.962 | 0.968 | yes |
| nyc | larceny_theft | 0.966 | 0.882 | 0.882 | yes |
| nyc | motor_vehicle_theft | 0.907 | 0.830 | 0.828 | mixed |
| nyc | property_destruction_vandalism | 0.889 | 0.785 | 0.786 | mixed |
| nyc | robbery | 0.916 | 0.834 | 0.828 | mixed |
| nyc | sexual_assault | 0.916 | 0.895 | nan | mixed |
| nyc | simple_assault | 0.976 | 0.908 | 0.913 | yes |
| phi | aggravated_assault | 0.977 | 0.931 | 0.925 | yes |
| phi | burglary | 0.899 | 0.845 | 0.845 | mixed |
| phi | drug_weapon_public_order | 1.001 | 0.973 | 0.977 | yes |
| phi | larceny_theft | 0.988 | 0.933 | 0.934 | yes |
| phi | motor_vehicle_theft | 1.026 | 0.848 | 0.839 | mixed |
| phi | property_destruction_vandalism | 0.939 | 0.863 | 0.854 | yes |
| phi | robbery | 0.861 | 0.783 | 0.786 | mixed |
| phi | simple_assault | 1.024 | 1.032 | 1.040 | yes |
| san | aggravated_assault | 0.963 | 0.957 | 0.952 | yes |
| san | drug_weapon_public_order | 1.000 | 1.151 | 1.180 | mixed |
| san | larceny_theft | 0.993 | 0.973 | 0.979 | yes |
| san | motor_vehicle_theft | 0.793 | 0.663 | 0.657 | no — all off |
| san | property_destruction_vandalism | 0.900 | 0.867 | 0.865 | yes |
| san | simple_assault | 0.984 | 0.974 | 0.975 | yes |
| sea | burglary | 0.984 | 0.923 | 0.917 | yes |
| sea | larceny_theft | 0.971 | 0.993 | 0.986 | yes |
| sea | motor_vehicle_theft | 0.830 | 0.715 | 0.718 | mixed |
| sea | property_destruction_vandalism | 0.922 | 0.864 | 0.850 | mixed |
| sea | simple_assault | 0.889 | 0.767 | 0.758 | mixed |
| sfo | burglary | 0.795 | 0.665 | 0.672 | no — all off |
| sfo | drug_weapon_public_order | 1.087 | 1.223 | 1.245 | mixed |
| sfo | larceny_theft | 0.939 | 0.649 | 0.648 | mixed |
| sfo | motor_vehicle_theft | 0.658 | 0.484 | 0.487 | no — all off |
| sfo | property_destruction_vandalism | 0.861 | 0.699 | 0.690 | mixed |
| sfo | simple_assault | 1.000 | 0.893 | 0.871 | yes |

## D3.2 Per-axis overall bias agreement
Overall residual-on-axis bias slope (residual = observed − predicted), with city + band fixed effects. v15f from `outputs/phase6_fairness_audit_overall.parquet`; R3.a + R3.b computed on the same Phase-6 OLS methodology applied to the new architectures' test residuals. **Axis is z-scored within sample**, so the slope is the change in residual (in raw event-count units) per 1 SD increase in axis.

| axis | v15f slope | R3.a slope | R3.b slope | all same sign? | all sig? |
|---|---|---|---|---|---|
| pct_nh_black | -0.0155 | -0.1029 * | -0.1143 * | yes | no |
| pct_hispanic | -0.0509 * | -0.1323 * | -0.1286 * | yes | yes |
| pct_nh_asian | -0.0088 | -0.0920 * | -0.0868 * | yes | no |
| adi_natrank | -0.0481 * | -0.0940 * | -0.0986 * | yes | yes |
| median_hh_income | +0.0142 | +0.0782 * | +0.0828 * | yes | no |

**2 of 5 axes significant in the same direction across all three architectures. 5 of 5 share direction (sign) across all three.**

## D3.3 Per-band mean |bias slope| ranking
Per-band cohort residual bias slope magnitude, averaged across the 5 fairness axes, then ranked descending. Rank 1 = most-biased band under the architecture. v15f from `outputs/phase6_fairness_audit_cohort_band.parquet`; R3.a + R3.b computed identically on the new architectures' test residuals.

| band | v15f mean\|slope\| (rank) | R3.a mean\|slope\| (rank) | R3.b mean\|slope\| (rank) |
|---|---|---|---|
| motor_vehicle_theft | 0.0770 (#1) | 0.1843 (#2) | 0.1934 (#1) |
| larceny_theft | 0.0719 (#2) | 0.1943 (#1) | 0.1817 (#2) |
| burglary | 0.0382 (#3) | 0.0725 (#7) | 0.0739 (#7) |
| property_destruction_vandalism | 0.0352 (#4) | 0.1278 (#4) | 0.1319 (#4) |
| drug_weapon_public_order | 0.0258 (#5) | 0.0596 (#9) | 0.0640 (#8) |
| simple_assault | 0.0245 (#6) | 0.1532 (#3) | 0.1360 (#3) |
| aggravated_assault | 0.0243 (#7) | 0.1166 (#5) | 0.1177 (#5) |
| robbery | 0.0131 (#8) | 0.0819 (#6) | 0.0816 (#6) |
| sexual_assault | — | 0.0656 (#8) | — |

**Property-crime cluster (MV theft, burglary, property destruction) v15f ranks: [1, 3, 4]; R3.a ranks: [2, 4, 7]; R3.b ranks: [1, 4, 7].**

**Motor-vehicle theft ranks: v15f #1, R3.a #2, R3.b #1.**
