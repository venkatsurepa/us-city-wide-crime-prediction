# SAN — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T02:35:09.556738+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** seshat.datasd.org:pd_nibrs_YYYY_datasd.csv (bulk_csv per-year)

**Platform note:** ibr_offense is raw NIBRS Group A (and Group B 90A-Z at incident level). Mapping CSV is a thin per-city overlay over NIBRS v2: same Group A dispositions; Group B and empty/null treated as OOS_admin for cohort consistency (DAL Phase 2.4 precedent, §8.9 candidate). Spatial: geocode_status M/T/U; U-status rows have empty lat/lng and are dropped in normalize.

**Mapping CSV:** `mappings/san_offense_to_unified.csv` (64 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 240,252 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 157,381 | 65.51% |
| **Out-of-scope (decomposed below)** | **77,968** | **32.45%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 64,962 | 27.04% |
| B | operator-spec OMIT | 13,006 | 5.41% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 240,252)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (11 of 11):** homicide, sexual_assault, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (0 of 11):** (none — full participation)

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 135 |
| sexual_assault | 2,303 |
| robbery | 3,162 |
| aggravated_assault | 13,352 |
| simple_assault | 23,994 |
| burglary | 7,248 |
| larceny_theft | 48,011 |
| motor_vehicle_theft | 15,504 |
| arson | 426 |
| property_destruction_vandalism | 18,897 |
| drug_weapon_public_order | 24,349 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| ibr_offense | Count | Rationale |
|---|---:|---|
| 90Z | 50,211 | NIBRS Group B all-other-offenses catch-all |
| 90C | 6,458 | NIBRS Group B (Disorderly Conduct); cohort-consistency policy |
| 90D | 4,630 | NIBRS Group B (DUI); cohort-consistency policy |
| 90E | 1,341 | NIBRS Group B (Drunkenness); cohort-consistency policy |
| 90B | 1,020 | NIBRS Group B (Curfew/Loitering/Vagrancy); cohort-consistency policy |
| 90J | 999 | NIBRS Group B (Trespass of Real Property); cohort-consistency policy |
| 90G | 269 | NIBRS Group B (Liquor Law); cohort-consistency policy |
| 90H | 25 | NIBRS Group B (Peeping Tom); cohort-consistency policy |
| 90F | 9 | NIBRS Group B (Family Offenses Nonviolent); cohort-consistency policy |

## Top 15 — Bucket B (operator-spec OMIT)

| ibr_offense | Count | Rationale |
|---|---:|---|
| 26C | 5,721 | operator-spec OMIT (NIBRS Group A; Fraud-Impersonation) |
| 280 | 2,340 | operator-spec OMIT (NIBRS Group A; Stolen Property Offenses) |
| 26A | 1,214 | operator-spec OMIT (NIBRS Group A; Fraud-False Pretenses) |
| 26F | 966 | operator-spec OMIT (NIBRS Group A; Fraud-Identity) |
| 100 | 694 | operator-spec OMIT (NIBRS Group A; Kidnapping/Abduction) |
| 26B | 587 | operator-spec OMIT (NIBRS Group A; Fraud-Credit Card) |
| 250 | 552 | operator-spec OMIT (NIBRS Group A; Counterfeiting/Forgery) |
| 270 | 431 | operator-spec OMIT (NIBRS Group A; Embezzlement) |
| 210 | 203 | operator-spec OMIT (NIBRS Group A; Extortion/Blackmail) |
| 370 | 84 | operator-spec OMIT (NIBRS Group A; Pornography/Obscene Material) |
| 720 | 82 | operator-spec OMIT (NIBRS Group A; Animal Cruelty) |
| 64A | 74 | operator-spec OMIT (NIBRS Group A; Human Trafficking-Commercial Sex) |
| 64B | 28 | operator-spec OMIT (NIBRS Group A; Human Trafficking-Servitude) |
| 26G | 23 | operator-spec OMIT (NIBRS Group A; Fraud-Hacking) |
| 26D | 5 | operator-spec OMIT (NIBRS Group A; Fraud-Welfare) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
