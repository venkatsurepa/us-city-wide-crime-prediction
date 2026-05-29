# PHI — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T00:59:29.485989+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** phl.carto.com:incidents_part1_part2 (Carto SQL)

**Platform note:** text_general_code is unique-per-row; ucr_general is broader (300 covers Robbery No Firearm + Robbery Firearm; 500 covers Burglary Residential + Non-Residential).

**Mapping CSV:** `mappings/phi_offense_to_unified.csv` (31 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 483,869 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 392,202 | 81.06% |
| **Out-of-scope (decomposed below)** | **77,388** | **15.99%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 46,986 | 9.71% |
| B | operator-spec OMIT | 30,402 | 6.28% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 483,869)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (11 of 11):** homicide, sexual_assault, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (0 of 11):** (none — full participation)

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 787 |
| sexual_assault | 4,648 |
| robbery | 12,263 |
| aggravated_assault | 23,916 |
| simple_assault | 79,343 |
| burglary | 14,524 |
| larceny_theft | 142,895 |
| motor_vehicle_theft | 48,099 |
| arson | 1,934 |
| property_destruction_vandalism | 41,797 |
| drug_weapon_public_order | 21,996 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| text_general_code | Count | Rationale |
|---|---:|---|
| All Other Offenses | 45,978 | UCR 2600 Part-II catch-all / non-specific |
| Offenses Against Family and Children | 1,008 | family-court referrals (UCR 2000) |

## Top 15 — Bucket B (operator-spec OMIT)

| text_general_code | Count | Rationale |
|---|---:|---|
| Fraud | 25,545 | operator-spec OMIT (UCR 1100) |
| Receiving Stolen Property | 3,871 | operator-spec OMIT (UCR 1300) |
| Embezzlement | 566 | operator-spec OMIT (UCR 1200) |
| Forgery and Counterfeiting | 420 | operator-spec OMIT (UCR 1000) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
