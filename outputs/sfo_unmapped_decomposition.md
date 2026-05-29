# SFO — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T00:59:29.079457+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** data.sfgov.org:wg3w-h783 (Socrata)

**Platform note:** incident_category top-level mapping; subcategory overrides for (Assault, Aggravated Assault) and (Sex Offense, Prostitution) applied in adapter normalize

**Mapping CSV:** `mappings/sfo_offense_to_unified.csv` (50 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 327,636 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 191,457 | 58.44% |
| **Out-of-scope (decomposed below)** | **127,580** | **38.94%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 113,163 | 34.54% |
| B | operator-spec OMIT | 14,417 | 4.40% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 327,636)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (11 of 11):** homicide, sexual_assault, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (0 of 11):** (none — full participation)

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 143 |
| sexual_assault | 440 |
| robbery | 7,022 |
| aggravated_assault | 8,455 |
| simple_assault | 15,426 |
| burglary | 16,687 |
| larceny_theft | 71,968 |
| motor_vehicle_theft | 18,890 |
| arson | 988 |
| property_destruction_vandalism | 21,864 |
| drug_weapon_public_order | 29,574 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| incident_category | Count | Rationale |
|---|---:|---|
| Other Miscellaneous | 22,153 | non-classifiable / catch-all |
| Warrant | 14,769 | administrative |
| Recovered Vehicle | 13,070 | recovery event not a crime |
| Non-Criminal | 12,473 | SFPD label for non-crime incident |
| Lost Property | 10,537 | non-crime report |
| Missing Person | 7,682 | non-crime report |
| Suspicious Occ | 7,082 | SFPD investigative tag not a crime |
| Miscellaneous Investigation | 5,878 | non-crime investigative |
| Offences Against The Family And Children | 4,809 | family-court referrals not part of incident-level scope |
| Other | 3,068 | non-classifiable |
| Other Offenses | 2,859 | non-classifiable subcategorization |
| Traffic Violation Arrest | 2,834 | traffic |
| Case Closure | 1,226 | administrative |
| Traffic Collision | 1,170 | traffic |
| Courtesy Report | 1,122 | administrative |

## Top 15 — Bucket B (operator-spec OMIT)

| incident_category | Count | Rationale |
|---|---:|---|
| Fraud | 11,019 | operator-spec OMIT (financial fraud) |
| Stolen Property | 1,550 | operator-spec OMIT (NIBRS 280) |
| Forgery And Counterfeiting | 1,476 | operator-spec OMIT (NIBRS 250) |
| Embezzlement | 346 | operator-spec OMIT (NIBRS 270) |
| Human Trafficking (A), Commercial Sex Acts | 16 | operator-spec OMIT (NIBRS 64A) |
| Human Trafficking, Commercial Sex Acts | 7 | operator-spec OMIT (NIBRS 64A) alt label |
| Human Trafficking (B), Involuntary Servitude | 3 | operator-spec OMIT (NIBRS 64B) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
