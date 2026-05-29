# NYC — Phase 2.3 Bucket A/B/C decomposition

**Run timestamp:** 2026-05-17T01:28:44.966607+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months, pre-28d-partial-bin)

**Source:** data.cityofnewyork.us:qgea-i56i+5uac-w243 (Socrata historic+YTD union)

**Platform note:** ky_cd is NYPD's 3-digit numeric top-level offense key code (NYS PL + Admin Code + Other State Laws + NYC Health Code). Mapping is keyed on stringified ky_cd; raw nibrs_code (5-digit federal NIBRS submission code, not Group A) is also exposed but not used as primary.

**Mapping CSV:** `mappings/nyc_offense_to_unified.csv` (69 codes total)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 1,683,184 | 100.00% |
| Mapped (kept post-normalize + 28d partial-bin) | 1,452,331 | 86.28% |
| **Out-of-scope (decomposed below)** | **230,548** | **13.70%** |

Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, NaT-timestamp drops, and 28-day partial-final-month drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 179,333 | 10.65% |
| B | operator-spec OMIT | 51,215 | 3.04% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** Bucket C < 5% of window-filtered events  
**Observed:** Bucket C = **0.00%** (0 of 1,683,184)  
**Decision:** **PASS — Bucket C < 5%**

## §8.6 category participation (Phase 2.2 candidate)

**Participated (11 of 11):** homicide, sexual_assault, robbery, aggravated_assault, simple_assault, burglary, larceny_theft, motor_vehicle_theft, arson, property_destruction_vandalism, drug_weapon_public_order

**Absent from source (0 of 11):** (none — full participation)

| Unified category | Post-normalize row count |
|---|---:|
| homicide | 1,028 |
| sexual_assault | 30,943 |
| robbery | 47,250 |
| aggravated_assault | 86,483 |
| simple_assault | 438,058 |
| burglary | 38,130 |
| larceny_theft | 493,773 |
| motor_vehicle_theft | 48,511 |
| arson | 1,566 |
| property_destruction_vandalism | 113,462 |
| drug_weapon_public_order | 153,127 |

## §4 keyword scan on Bucket C

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty or contains no in-taxonomy keyword matches)

## Top 15 — Bucket A (admin/operational)

| ky_cd | Count | Rationale |
|---|---:|---|
| 348 | 73,547 | Vehicle and Traffic Laws (traffic infractions) |
| 126 | 54,799 | Miscellaneous Penal Law (catch-all) |
| 359 | 25,879 | Offenses Against Public Administration (bribery/obstruction/perjury/official misconduct) |
| 125 | 8,457 | Other State Laws / NYS Laws Unclassified Felony / Vehicle & Traffic Laws (residual) |
| 675 | 8,036 | Administrative Code (alt ky_cd) |
| 364 | 2,295 | Other State Laws (Non Penal Law) / Agriculture & Markets Law |
| 678 | 1,836 | Miscellaneous Penal Law (alt ky_cd) |
| 365 | 1,768 | Administrative Code |
| 231 | 1,394 | Burglar's Tools (NYS PL 140.35 — possession; preparatory) |
| 677 | 618 | Other State Laws / NYS Laws Unclassified Violation |
| 120 | 302 | Child Abandonment / Non Support / Endangering Welfare (family-court referrals) |
| 237 | 157 | Escape 3 (NYS PL 205.05) |
| 345 | 112 | Offenses Related to Children / Endangering Welfare residual |
| 354 | 93 | Anticipatory Offenses (conspiracy/attempt residual) |
| 676 | 18 | NYC Health Code (alt ky_cd) |

## Top 15 — Bucket B (operator-spec OMIT)

| ky_cd | Count | Rationale |
|---|---:|---|
| 113 | 19,048 | Forgery (NIBRS 250 equivalent) |
| 112 | 8,697 | Theft-Fraud (financial fraud family) |
| 358 | 7,950 | Offenses Involving Fraud |
| 340 | 7,839 | Frauds (financial fraud family) |
| 111 | 4,258 | Possession of Stolen Property (NIBRS 280 equivalent) |
| 232 | 2,782 | Possession of Stolen Property (alt ky_cd) |
| 124 | 434 | Kidnapping & Related (NIBRS 100 equivalent) |
| 238 | 207 | Fraudulent Accosting (NYS PL 165.30 — fraud-adjacent) |

## Bucket C — full inventory

(empty — every code in raw is covered by the mapping CSV)
