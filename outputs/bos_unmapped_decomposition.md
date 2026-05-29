# Boston D1-EXEC — unmapped OFFENSE_CODE decomposition

**Run timestamp:** 2026-05-16T02:52:49.030011+00:00

**Window:** `[2023-05-01, 2026-05-15)` (36 contiguous months prior to 2026-05-15, before 28-day partial-bin filter)

**Resource:** `b973d8cb-eeb2-4e7e-99da-c92938efc9c0` (Crime Incident Reports — 2023 to Present)

**Mapping CSV:** `mappings/boston_rms_to_unified.csv` (2017 vintage, 253 unique codes resolve to a unified-category slug)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 262,213 | — |
| Window-filtered `[2023-05-01, 2026-05-15)` | 237,827 | 100.00% |
| Mapped (kept) | 97,174 | 40.86% |
| **Unmapped (decomposed below)** | **140,653** | **59.14%** |

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 125,095 | 52.60% |
| B | operator-spec OMIT (fraud/forgery/kidnap/embezzle/...) | 7,828 | 3.29% |
| **C** | **genuine taxonomy gap** | **7,730** | **3.25%** |

## SCP gate

**Threshold:** bucket C < 5% of window-filtered events  
**Observed:** bucket C = **3.25%** (7,730 of 237,827)  
**Decision:** **PASS — bucket C < 5%, SCP authorized**

## Top 10 — Bucket A (admin/operational)

| Code | Count | Description | In-taxonomy keyword |
|---:|---:|---|---|
| 3115 | 24,110 | INVESTIGATE PERSON | — |
| 1831 | 21,850 | SICK ASSIST | — |
| 3410 | 10,849 | TOWED MOTOR VEHICLE | — |
| 3114 | 10,290 | INVESTIGATE PROPERTY | — |
| 3201 | 8,317 | PROPERTY - LOST/ MISSING | — |
| 3301 | 5,763 | VERBAL DISPUTE | — |
| 3802 | 5,437 | M/V ACCIDENT - PROPERTY DAMAGE | DAMAGE |
| 3801 | 5,011 | M/V ACCIDENT - OTHER | — |
| 3502 | 3,587 | MISSING PERSON - LOCATED | — |
| 3207 | 2,973 | PROPERTY - FOUND | — |

## Top 10 — Bucket B (operator-spec OMIT)

| Code | Count | Description | In-taxonomy keyword |
|---:|---:|---|---|
| 1102 | 2,814 | FRAUD - FALSE PRETENSE / SCHEME | — |
| 1106 | 1,408 | FRAUD - CREDIT CARD / ATM FRAUD | — |
| 1001 | 978 | FORGERY / COUNTERFEITING | — |
| 1109 | 749 | FRAUD - WIRE | — |
| 1107 | 618 | FRAUD - IMPERSONATION | — |
| 1300 | 497 | STOLEN PROPERTY - BUYING / RECEIVING / POSSESSING | — |
| 2604 | 396 | EXTORTION OR BLACKMAIL | — |
| 1201 | 140 | EMBEZZLEMENT | — |
| 1108 | 128 | FRAUD - WELFARE | — |
| 2613 | 69 | ANIMAL ABUSE | — |

## Top 20 — Bucket C (genuine gap)

| Code | Count | Description | In-taxonomy keyword |
|---:|---:|---|---|
| 2905 | 3,638 | VAL - VIOLATION OF AUTO LAW | — |
| 3106 | 764 | PROPERTY - ACCIDENTAL DAMAGE | DAMAGE |
| 2662 | 584 | BALLISTICS EVIDENCE/FOUND | BALLISTIC |
| 3119 | 542 | FIREARM/WEAPON - FOUND OR CONFISCATED | WEAPON,FIREARM |
| 3205 | 460 | M/V PLATES - LOST | — |
| 3130 | 366 | SEARCH WARRANT | — |
| 2657 | 299 | VIOLATION - CITY ORDINANCE | — |
| 2914 | 174 | VAL - OPERATING W/O AUTHORIZATION LAWFUL | — |
| 3116 | 148 | HARBOR INCIDENT / VIOLATION | — |
| 2619 | 122 | FUGITIVE FROM JUSTICE | — |
| 3008 | 108 | SUICIDE / SUICIDE ATTEMPT | — |
| 3625 | 101 | DANGEROUS OR HAZARDOUS CONDITION | — |
| 2401 | 96 | AFFRAY | — |
| 2660 | 90 | OTHER OFFENSE | — |
| 2632 | 73 | EVADING FARE | — |
| 3004 | 61 | INJURY BICYCLE NO M/V INVOLVED | — |
| 2642 | 45 | TRUANCY / RUNAWAY | — |
| 3203 | 22 | FIREARM/WEAPON - LOST | WEAPON,FIREARM |
| 2608 | 18 | CHILD REQUIRING ASSISTANCE (FOMERLY CHINS) | — |
| 3016 | 13 | FIREARM/WEAPON - ACCIDENTAL INJURY / DEATH | WEAPON,FIREARM |

## Bucket C — codes flagged with in-taxonomy crime keywords

**6 distinct codes / 1,926 rows (0.81% of fetched) flagged as plausibly in-taxonomy:**

| Code | Count | Description | Keyword(s) |
|---:|---:|---|---|
| 3106 | 764 | PROPERTY - ACCIDENTAL DAMAGE | DAMAGE |
| 2662 | 584 | BALLISTICS EVIDENCE/FOUND | BALLISTIC |
| 3119 | 542 | FIREARM/WEAPON - FOUND OR CONFISCATED | WEAPON,FIREARM |
| 3203 | 22 | FIREARM/WEAPON - LOST | WEAPON,FIREARM |
| 3016 | 13 | FIREARM/WEAPON - ACCIDENTAL INJURY / DEATH | WEAPON,FIREARM |
| 990 | 1 | Justifiable Homicide | HOMICIDE |

## Classification rules (deterministic)

Bucket B is matched first (BPD 1001 + 1100-1199 by code range, plus FRAUD/FORGERY/COUNTERFEIT/KIDNAP/EMBEZZLE/BRIBERY/TRAFFICKING/ANIMAL ABUSE/STOLEN PROPERTY/IDENTITY THEFT/EXTORTION/BLACKMAIL by description keyword). Bucket A is matched on description keyword (INVESTIGATE, TOWED, M/V ACCIDENT, PROPERTY-LOST/FOUND, MISSING PERSON, SICK/INJURED/MEDICAL, VERBAL DISPUTE, WARRANT ARREST, ASSIST OTHER AGENCY, SUDDEN DEATH, LANDLORD-TENANT, FIRE REPORT, ANIMAL INCIDENT, LICENSE PREMISE, LEAVING SCENE, etc.). Everything else falls to Bucket C. Rule order matters: a row with `FRAUD - CREDIT CARD` lands in B (FRAUD keyword) not A.
