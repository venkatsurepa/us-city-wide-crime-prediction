# DAL — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T02:04:44.575308+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** dallasopendata.com:qv6i-rri7 (Socrata)

**Platform note:** nibrs_code is raw NIBRS Group A (Phase 2.4 discovery; parallel to SEA's nibrs_offense_code). Group B 90A-Z and 999 admin sentinel exist at incident level here (cohort divergence; treated as OOS_admin for consistency with SEA/SAN). Null/empty nibrs_code rows (2,943 in window) recoded to 999 sentinel before bucketing.

**Mapping CSV:** `mappings/dal_offense_to_unified.csv` (63 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 411,321 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 264,230 | 64.24% |
| **Out-of-scope (decomposed below)** | **145,282** | **35.32%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 135,345 | 32.90% |
| B | operator-spec OMIT | 9,937 | 2.42% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 411,321)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (10 of 11):** homicide, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (1 of 11):** sexual_assault

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 341 |
| sexual_assault | 0 ⚠️ (zero events) |
| robbery | 6,614 |
| aggravated_assault | 7,379 |
| simple_assault | 14,551 |
| burglary | 17,596 |
| larceny_theft | 79,065 |
| motor_vehicle_theft | 83,755 |
| arson | 423 |
| property_destruction_vandalism | 24,788 |
| drug_weapon_public_order | 29,718 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| nibrs_code | Count | Rationale |
|---|---:|---|
| 999 | 101,042 | DPD MISCELLANEOUS sentinel + TRAFFIC VIOLATION variants; administrative |
| 90Z | 23,151 | NIBRS Group B all-other-offenses catch-all; covers DPD MISCELLANEOUS + PUBLIC INTOXICATION sub-buckets at incident level |
| 90D | 3,888 | NIBRS Group B (DUI); same rationale |
| 90J | 3,733 | NIBRS Group B (trespass of real property); same rationale |
| 90C | 1,758 | NIBRS Group B (disorderly conduct); same rationale |
| 90F | 1,721 | NIBRS Group B (family offenses nonviolent); same rationale |
| 90G | 47 | NIBRS Group B (liquor law); same rationale |
| 90B | 5 | NIBRS Group B (curfew/loitering/vagrancy); same rationale |

## Top 15 — Bucket B (operator-spec OMIT)

| nibrs_code | Count | Rationale |
|---|---:|---|
| 26A | 4,457 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 280 | 1,345 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26F | 966 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26B | 873 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 270 | 713 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 250 | 577 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26E | 373 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 720 | 341 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 100 | 111 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26G | 50 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26C | 48 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 26D | 32 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 210 | 30 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 370 | 12 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |
| 510 | 6 | operator-spec OMIT (NIBRS v2 expansion 2026-05-17) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
