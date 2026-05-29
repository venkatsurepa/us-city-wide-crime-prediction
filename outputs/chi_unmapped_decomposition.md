# Chicago D2 — unmapped IUCR decomposition

**Run timestamp:** 2026-05-16T20:27:39.059319+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months prior to 2026-05-01, before 28-day partial-bin filter)

**Endpoint:** `https://data.cityofchicago.org/resource/ijzp-q8t2.json`

**Mapping CSV:** `mappings/chi_iucr_to_unified.csv` (v2 FINAL, built 2026-05-16; 432 IUCRs covered)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 762,841 | 100.00% |
| Mapped (kept after normalize + 28-day partial-bin) | 690,504 | 90.52% |
| **Out-of-scope (decomposed below)** | **68,815** | **9.02%** |

Gap between (Mapped + OOS) and Raw = invalid-latlng drops + NaT-timestamp drops + 28-day partial-bin drop.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime) | 18,420 | 2.41% |
| B | operator-spec OMIT (fraud/forgery/kidnap/...) | 50,395 | 6.61% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** bucket C < 5% of window-filtered events  
**Observed:** bucket C = **0.00%** (0 of 762,841)  
**Decision:** **PASS — bucket C < 5%**

## Top 15 — Bucket A (admin/operational)

| IUCR | Count | Primary | Secondary | Rationale |
|---|---:|---|---|---|
| 502P | 4,086 | OTHER OFFENSE | FALSE / STOLEN / ALTERED TRP | OTHER/FALSE-TRP -> admin (vehicle plates) |
| 5002 | 2,482 | OTHER OFFENSE | OTHER VEHICLE OFFENSE | Rule 5: residual OTHER OFFENSE/'OTHER VEHICLE OFFENSE' (no in-taxonomy keyword) |
| 502R | 2,199 | OTHER OFFENSE | VEHICLE TITLE / REGISTRATION OFFENSE | admin/operational keyword match in 'OTHER OFFENSE VEHICLE TITLE / REGISTRATION OFFENSE' |
| 5000 | 1,356 | OTHER OFFENSE | OTHER CRIME AGAINST PERSON | admin/operational keyword match in 'OTHER OFFENSE OTHER CRIME AGAINST PERSON' |
| 5011 | 1,256 | OTHER OFFENSE | LICENSE VIOLATION | admin/operational keyword match in 'OTHER OFFENSE LICENSE VIOLATION' |
| 5111 | 1,137 | OTHER OFFENSE | GUN OFFENDER - ANNUAL REGISTRATION | admin/operational keyword match in 'OTHER OFFENSE GUN OFFENDER - ANNUAL REGISTRATION' |
| 4650 | 841 | OTHER OFFENSE | SEX OFFENDER - FAIL TO REGISTER | admin/operational keyword match in 'OTHER OFFENSE SEX OFFENDER - FAIL TO REGISTER' |
| 5001 | 825 | OTHER OFFENSE | OTHER CRIME INVOLVING PROPERTY | admin/operational keyword match in 'OTHER OFFENSE OTHER CRIME INVOLVING PROPERTY' |
| 1780 | 824 | OFFENSE INVOLVING CHILDREN | OTHER OFFENSE | OFF-INV-CHILDREN/OTHER OFFENSE |
| 4651 | 639 | OTHER OFFENSE | SEX OFFENDER - FAIL TO REGISTER NEW ADDRESS | admin/operational keyword match in 'OTHER OFFENSE SEX OFFENDER - FAIL TO REGISTER NEW ADDRESS' |
| 2250 | 459 | LIQUOR LAW VIOLATION | LIQUOR LICENSE VIOLATION | admin/operational keyword match in 'LIQUOR LAW VIOLATION LIQUOR LICENSE VIOLATION' |
| 5110 | 382 | OTHER OFFENSE | GUN OFFENDER - DUTY TO REGISTER | admin/operational keyword match in 'OTHER OFFENSE GUN OFFENDER - DUTY TO REGISTER' |
| 1478 | 308 | CONCEALED CARRY LICENSE VIOLATION | PROHIBITED PLACES | admin/operational keyword match in 'CONCEALED CARRY LICENSE VIOLATION PROHIBITED PLACES' |
| 4389 | 298 | OTHER OFFENSE | VIOLATION GPS MONITORING DEVICE | admin/operational keyword match in 'OTHER OFFENSE VIOLATION GPS MONITORING DEVICE' |
| 1480 | 236 | CONCEALED CARRY LICENSE VIOLATION | OTHER | admin/operational keyword match in 'CONCEALED CARRY LICENSE VIOLATION OTHER' |

## Top 15 — Bucket B (operator-spec OMIT)

| IUCR | Count | Primary | Secondary | Rationale |
|---|---:|---|---|---|
| 1153 | 10,362 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT OVER $ 300 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1130 | 8,054 | DECEPTIVE PRACTICE | FRAUD OR CONFIDENCE GAME | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE FRAUD OR CONFIDENCE GAME' |
| 1150 | 7,276 | DECEPTIVE PRACTICE | CREDIT CARD FRAUD | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE CREDIT CARD FRAUD' |
| 1152 | 3,794 | DECEPTIVE PRACTICE | ILLEGAL USE CASH CARD | DECEPTIVE PRACTICE (FRAUD family) per operator spec |
| 1154 | 3,353 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT $300 AND UNDER | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1120 | 3,012 | DECEPTIVE PRACTICE | FORGERY | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE FORGERY' |
| 1220 | 2,084 | DECEPTIVE PRACTICE | THEFT OF LOST / MISLAID PROPERTY | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1210 | 1,951 | DECEPTIVE PRACTICE | THEFT OF LABOR / SERVICES | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1242 | 1,511 | DECEPTIVE PRACTICE | COMPUTER FRAUD | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE COMPUTER FRAUD' |
| 1156 | 1,469 | DECEPTIVE PRACTICE | ATTEMPT - FINANCIAL IDENTITY THEFT | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1206 | 1,080 | DECEPTIVE PRACTICE | THEFT BY LESSEE, MOTOR VEHICLE | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1581 | 919 | SEX OFFENSE | NON-CONSENSUAL DISSEMINATION OF PRIVATE SEXUAL IMAGES | Operator-specified: revenge porn → OOS_spec_omit |
| 1110 | 768 | DECEPTIVE PRACTICE | BOGUS CHECK | DECEPTIVE PRACTICE (FRAUD family) per operator spec |
| 501A | 572 | OTHER OFFENSE | ANIMAL ABUSE / NEGLECT | OTHER/ANIMAL -> operator-spec animal cruelty |
| 1121 | 571 | DECEPTIVE PRACTICE | COUNTERFEITING DOCUMENT | DECEPTIVE PRACTICE (FRAUD family) per operator spec |

## Bucket C — codes flagged with in-taxonomy crime keywords

**0 distinct codes / 0 rows flagged via §4 keyword scan:**

(none — Bucket C codes do not surface in-taxonomy keyword matches)

## Bucket C — full inventory

(empty — every IUCR in raw is covered by the mapping CSV)

## review_after_first_ingest=true — first-ingest volume check

| IUCR | Count | Primary | Secondary | Disposition (provisional) |
|---|---:|---|---|---|
| 1780 | 824 | OFFENSE INVOLVING CHILDREN | OTHER OFFENSE | Bucket A (OOS_admin) |
| 1518 | 30 | OBSCENITY | POST GRAPHIC INFO PORGNOGRAPHIC INTERNET OR POSS GRAPHIC INF | Bucket B (OOS_spec_omit) |
| 1726 | 19 | OFFENSE INVOLVING CHILDREN | MINOR DISSEMINATE INDECENT DEPICT ANOTHER MINOR ELEC DEVICE | Bucket B (OOS_spec_omit) |
| 1519 | 12 | OFFENSE INVOLVING CHILDREN | DISTRIBUTION PHOTOGRAPH DEPICTING SEX ORGANS OF CHILD | Bucket B (OOS_spec_omit) |
| 1147 | 6 | OTHER OFFENSE | INTERNET OFFENSES - ELECTRONIC FENCING | Bucket B (OOS_spec_omit) |

Operator: revisit if any review_after_first_ingest=true code shows volume disproportionate to its admin/OMIT classification.

