# Chicago IUCR Mapping Audit (v2) — c7ck-438e gap-code extension

**Date:** 2026-05-16
**CSV:** `mappings/chi_iucr_to_unified.csv` (v3, gap-extended)
**Trigger:** Bucket C investigation surfaced 22 IUCR codes in raw CPD
Crimes dataset (`ijzp-q8t2`) absent from the canonical IUCR lookup
(`c7ck-438e`); see outputs/chi_unmapped_decomposition.md v1.

## Operator-specified dispositions (6 codes)

| IUCR | Count (36mo) | Primary | Secondary | Disposition | Rationale |
|---|---:|---|---|---|---|
| 710 | 10,019 | THEFT | THEFT FROM MOTOR VEHICLE | Larceny / theft | Operator-specified: THEFT FROM MOTOR VEHICLE → larceny/theft |
| 760 | 6,647 | BURGLARY | BURGLARY FROM MOTOR VEHICLE | Burglary | Operator-specified: BURGLARY FROM MOTOR VEHICLE → burglary |
| 1581 | 919 | SEX OFFENSE | NON-CONSENSUAL DISSEMINATION OF PRIVATE SEXUAL IMAGES | OOS_spec_omit | Operator-specified: revenge porn → OOS_spec_omit |
| 1187 | 433 | DECEPTIVE PRACTICE | STATE BENEFITS FRAUD | OOS_spec_omit | Operator-specified: STATE BENEFITS FRAUD → OOS_spec_omit (fraud family) |
| 1192 | 169 | DECEPTIVE PRACTICE | WIC FRAUD | OOS_spec_omit | Operator-specified: WIC FRAUD → OOS_spec_omit (fraud family) |
| 2896 | 165 | PUBLIC PEACE VIOLATION | TIRE DEFLATION DEVICE DEPLOYMENT | Drug / weapon / public order | Operator-specified: tire-deflation device deployment → public-order |

## Matrix-applied dispositions (11 codes, no ambiguity)

| IUCR | Count | Primary | Secondary | Disposition | Rule + rationale |
|---|---:|---|---|---|---|
| 1573 | 33 | SEX OFFENSE | CRIMINAL SEXUAL ABUSE - SEXUAL PENETRATION | Sexual assault | Rule 4 (ext SEX OFFENSE): 'CRIMINAL SEXUAL ABUSE - SEXUAL PENETRATION' |
| 1101 | 29 | DECEPTIVE PRACTICE | PUBLIC AID WIRE/MAIL FRAUD - VIA MAIL/PACKAGE/DELIVERY SYS | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1599 | 19 | SEX OFFENSE | AGG CRIM SEX ABUSE - VIC 13-16 YOA - OFF 5 YR OLDER PENETRAT | Sexual assault | Rule 4 (ext SEX OFFENSE): 'AGG CRIM SEX ABUSE - VIC 13-16 YOA - OFF 5 YR OLDER PENETRAT' |
| 1262 | 19 | DECEPTIVE PRACTICE | UNAUTH VIDEO RECORD/TRANSMIT LIVE VIDEO UNDER/THRU CLOTHES | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1504 | 16 | SEX OFFENSE | SOLICITATION OF A SEXUAL ACT | Sexual assault | Rule 4 (ext SEX OFFENSE): 'SOLICITATION OF A SEXUAL ACT' |
| 1102 | 15 | DECEPTIVE PRACTICE | PBLC AID WIRE AND MAIL FRAUD- UNLAW OBT PBLC AID | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1197 | 14 | DECEPTIVE PRACTICE | FALSE INFO - CERTIFICATION, LICENSING CRIMINAL BACKGROUND EM | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1577 | 14 | SEX OFFENSE | CRIM SEX ABUSE-PENETRATE - OFF < 5 YRS OLDER - VIC 13-16 YOA | Sexual assault | Rule 4 (ext SEX OFFENSE): 'CRIM SEX ABUSE-PENETRATE - OFF < 5 YRS OLDER - VIC 13-16 YOA' |
| 1263 | 13 | DECEPTIVE PRACTICE | PLACE VIDEO RECORD/TRANSMIT DEVICE - RESTROOM/TAN SALON/CHNG | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1199 | 7 | DECEPTIVE PRACTICE | PUBLIC AIR WIRE AND MAIL FRAUD - VIA WIRE, RADIO, TELEVISION | OOS_spec_omit | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' |
| 1145 | 1 | OTHER OFFENSE | INTENT OF ONLINE SALE OF STOLEN PROPERTY | OOS_spec_omit | Rule 1: spec-OMIT keyword 'STOLEN PROPERTY' |

## Matrix-ambiguous (5 codes) — provisional dispositions; operator review requested

These codes do not match a single matrix rule cleanly. The provisional
disposition below derives from v0/v2 CSV precedent for analogous codes;
each is flagged with `review_after_first_ingest=true` in the CSV so any
volume-driven concern surfaces in the next decomposition.

| IUCR | Count | Primary | Secondary | Provisional | Ambiguity | Rationale |
|---|---:|---|---|---|---|---|
| 1518 | 30 | OBSCENITY | POST GRAPHIC INFO PORGNOGRAPHIC INTERNET OR POSS GRAPHIC INF | OOS_spec_omit | matrix-ambiguous: OBSCENITY/PORN — confirm OOS_spec_omit | Matrix-ambiguous: OBSCENITY not in operator matrix. v0-CSV-precedent: PORNOGRAPH keyword -> OOS_spec_omit. Provisional: OOS_spec_omit per v0 precedent (CPD-data 'PORGNOGRAPHIC' misspelling matched). |
| 1726 | 19 | OFFENSE INVOLVING CHILDREN | MINOR DISSEMINATE INDECENT DEPICT ANOTHER MINOR ELEC DEVICE | OOS_spec_omit | matrix-ambiguous: child-porn vs sexual_assault — confirm OOS_spec_omit | Rule 4 ambiguous: child-porn-family — v2-CSV-precedent (IUCR 1537/1582) treats porn as OOS_spec_omit; matrix Rule 4 strict reading would say sexual_assault. Provisional: OOS_spec_omit per precedent. |
| 1519 | 12 | OFFENSE INVOLVING CHILDREN | DISTRIBUTION PHOTOGRAPH DEPICTING SEX ORGANS OF CHILD | OOS_spec_omit | matrix-ambiguous: child-porn vs sexual_assault — confirm OOS_spec_omit | Rule 4 ambiguous: child-porn-family — v2-CSV-precedent (IUCR 1537/1582) treats porn as OOS_spec_omit; matrix Rule 4 strict reading would say sexual_assault. Provisional: OOS_spec_omit per precedent. |
| 1147 | 6 | OTHER OFFENSE | INTERNET OFFENSES - ELECTRONIC FENCING | OOS_spec_omit | matrix-ambiguous: FENCING/STOLEN-PROP-residual — confirm OOS_spec_omit | Rule 5 ambiguous: matrix strict would say OOS_admin; v2-CSV-precedent for STOLEN PROPERTY says OOS_spec_omit. Provisional: OOS_spec_omit per precedent. |
| 3961 | 3 | INTIMIDATION | INTIMIDATION OF LAW ENFORCEMENT OFFICIAL | Simple assault | matrix-ambiguous: INTIMIDATION primary — confirm simple_assault | Matrix-ambiguous: INTIMIDATION not in operator matrix. v0-CSV-precedent: INTIMIDATION primary -> simple_assault (threat-based). Provisional: simple_assault per v0 precedent. |

## Disposition counts

| Bucket | Codes | Total events (36mo) |
|---|---:|---:|
| Sexual assault | 4 | 82 |
| Simple assault | 1 | 3 |
| Burglary | 1 | 6,647 |
| Larceny / theft | 1 | 10,019 |
| Drug / weapon / public order | 1 | 165 |
| OOS_spec_omit | 14 | 1,686 |

## Projected impact on re-ingest

- 22 gap codes covered, 18,602 previously-Bucket-C events now classified
- Larceny/theft + burglary + drug_weapon_public_order + sexual_assault MAPPED: ~16,913 events recovered into final parquet
- OOS_spec_omit (Bucket B): +1,686 events
- Bucket C expected to drop from 2.44% to <0.5% (only post-extension new codes remain)

## Next steps

1. Re-run Chicago ingest with v3 mapping (overwrites data/us/chi/events.parquet)
2. Re-emit outputs/chi_unmapped_decomposition.md (overwrites prior v1)
3. Gate verdict: PASS if Bucket C < 5% (expected near zero)
