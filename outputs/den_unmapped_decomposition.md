# Denver D2 — unmapped OFFENSE_TYPE_ID decomposition

**Run timestamp:** 2026-05-16T17:01:56.359689+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months prior to 2026-05-01, before 28-day partial-bin filter)

**FeatureServer:** `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324`

**Filters applied at fetch:** `IS_CRIME=1 AND IS_TRAFFIC=0`

**Mapping CSV:** `mappings/den_offense_to_unified.csv` (v0, built 2026-05-16; 173 OFFENSE_TYPE_IDs covered)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched (= window-filtered after fetch-side filters) | 198,186 | 100.00% |
| Mapped (kept after normalize + 28-day partial-bin) | 185,596 | 93.65% |
| **Out-of-scope (decomposed below)** | **12,589** | **6.35%** |

Note: the gap between (Mapped + OOS) and Raw fetched is the union of (a) 28-day partial-bin drop, (b) invalid lat/lng drops, (c) NaT timestamp drops.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 8,435 | 4.26% |
| B | operator-spec OMIT (fraud/forgery/kidnap/embezzle/...) | 4,154 | 2.10% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** bucket C < 5% of window-filtered events  
**Observed:** bucket C = **0.00%** (0 of 198,186)  
**Decision:** **PASS — bucket C < 5%**

## Top 15 — Bucket A (admin/operational)

| OFFENSE_TYPE_ID | Count | Rationale |
|---|---:|---|
| violation-of-court-order | 2,581 | admin pattern 'violation-of-court-order' |
| public-order-crimes-other | 2,132 | admin pattern 'public-order-crimes-other' |
| violation-of-restraining-order | 1,665 | admin pattern 'violation-of-restraining-order' |
| sex-off-fail-to-register | 746 | admin pattern 'sex-off-fail-to-register' |
| police-false-information | 690 | admin pattern 'police-false-information' |
| illegal-dumping | 186 | admin pattern 'illegal-dumping' |
| police-disobey-lawful-order | 87 | admin pattern 'police-disobey-lawful-order' |
| violation-of-custody-order | 75 | admin pattern 'violation-of-custody-order' |
| police-making-a-false-rpt | 67 | admin pattern 'police-making-a-false-rpt' |
| property-crimes-other | 57 | admin pattern 'property-crimes-other' |
| curfew | 31 | admin pattern 'curfew' |
| escape | 25 | admin pattern 'escape' |
| accessory-conspiracy-to-crime | 21 | admin pattern 'accessory-conspiracy-to-crime' |
| littering | 18 | admin pattern 'littering' |
| other-enviornment-animal-viol | 14 | admin pattern 'other-enviornment-animal-viol' |

## Top 15 — Bucket B (operator-spec OMIT)

| OFFENSE_TYPE_ID | Count | Rationale |
|---|---:|---|
| fraud-by-telephone | 1,291 | operator-spec OMIT pattern 'fraud-' |
| fraud-by-use-of-computer | 926 | operator-spec OMIT pattern 'fraud-' |
| extortion | 320 | operator-spec OMIT pattern 'extortion' |
| false-imprisonment | 318 | operator-spec OMIT pattern 'false-imprisonment' |
| forgery-checks | 275 | operator-spec OMIT pattern 'forgery-' |
| fraud-criminal-impersonation | 245 | operator-spec OMIT pattern 'fraud-' |
| kidnap-adult-victim | 149 | operator-spec OMIT pattern 'kidnap-' |
| forgery-posses-forge-device | 128 | operator-spec OMIT pattern 'forgery-' |
| fraud-nsf-closed-account | 76 | operator-spec OMIT pattern 'fraud-' |
| forgery-other | 73 | operator-spec OMIT pattern 'forgery-' |
| stolen-property-buy-sell-rec | 71 | operator-spec OMIT pattern 'stolen-property-buy' |
| animal-cruelty-to | 67 | operator-spec OMIT pattern 'animal-cruelty' |
| theft-embezzle | 51 | operator-spec OMIT pattern 'embezzle' |
| forgery-poss-of-forged-inst | 38 | operator-spec OMIT pattern 'forgery-' |
| drug-fraud-to-obtain | 36 | operator-spec OMIT pattern 'fraud-' |

## Bucket C — codes flagged with in-taxonomy crime keywords

**0 distinct codes / 0 rows flagged via §4 keyword scan:**

(none — Bucket C codes do not surface in-taxonomy keyword matches)

## Bucket C — full inventory

(empty — every OFFENSE_TYPE_ID in raw is covered by the mapping CSV)

## Classification rules (deterministic)

Bucket B matched on slug substring (fraud-, forgery-, kidnap-, embezzle, extortion, animal-cruelty, stolen-property-buy, false-imprisonment, trafficking, obscene-material, money-laundering, pawn-broker, identity-theft).
Bucket A matched on admin slug list (violation-of-court-order, violation-of-restraining-order, sex-off-fail-to-register, probation/parole-violation, accessory-/conspiracy-to-crime, escape, homicide-conspiracy/solicitation/accessory/negligent, bigamy, wiretapping/eavesdropping, fireworks-possession, etc.). Everything else flows to the unified taxonomy via slug-prefix dispatch.

Bucket C only contains OFFENSE_TYPE_IDs observed in the raw fetch that lack an entry in `mappings/den_offense_to_unified.csv` (the mapping CSV was built from a 5y groupBy stats inventory — a new code appearing in the 36-month window but not in the 5y stats would land in Bucket C).
