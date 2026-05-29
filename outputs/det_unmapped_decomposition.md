# DET — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T01:00:04.796012+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** services2.arcgis.com:RMS_Crime_Incidents_YYYY (ArcGIS-FS)

**Platform note:** offense_category top-level mapping; state_offense_code (4-digit MICR) is also published but not used as primary key per Phase 2.1 lesson (NIBRS-aligned agency != publishes NIBRS Group A codes).

**Mapping CSV:** `mappings/det_offense_to_unified.csv` (32 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 266,987 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 216,961 | 81.26% |
| **Out-of-scope (decomposed below)** | **49,514** | **18.55%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 15,971 | 5.98% |
| B | operator-spec OMIT | 33,543 | 12.56% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 266,987)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (11 of 11):** homicide, sexual_assault, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (0 of 11):** (none — full participation)

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 743 |
| sexual_assault | 4,494 |
| robbery | 3,807 |
| aggravated_assault | 24,278 |
| simple_assault | 51,987 |
| burglary | 16,734 |
| larceny_theft | 38,384 |
| motor_vehicle_theft | 23,842 |
| arson | 1,452 |
| property_destruction_vandalism | 35,585 |
| drug_weapon_public_order | 15,655 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| offense_category | Count | Rationale |
|---|---:|---|
| OBSTRUCTING THE POLICE | 5,467 | police-administrative |
| RUNAWAY | 3,144 | juvenile status / not Part-I crime |
| OBSTRUCTING JUDICIARY | 2,913 | court-administrative |
| FAMILY OFFENSE | 2,435 | family-court referrals |
| OTHER | 872 | non-classifiable catch-all |
| INVASION OF PRIVACY -OTHER | 669 | peeping-tom / invasion-of-privacy not in 11-cat |
| MISCELLANEOUS | 240 | non-classifiable |
| HEALTH AND SAFETY | 231 | health-code / not crime |

## Top 15 — Bucket B (operator-spec OMIT)

| offense_category | Count | Rationale |
|---|---:|---|
| FRAUD | 24,324 | operator-spec OMIT (NIBRS 26A-G family) |
| STOLEN PROPERTY | 7,891 | operator-spec OMIT (NIBRS 280) |
| KIDNAPPING | 565 | operator-spec OMIT (NIBRS 100) |
| FORGERY | 488 | operator-spec OMIT (NIBRS 250) |
| EXTORTION | 275 | operator-spec OMIT (NIBRS 210) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
