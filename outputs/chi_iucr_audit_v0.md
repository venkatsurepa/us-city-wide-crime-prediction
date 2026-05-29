# Chicago IUCR Mapping Audit (v0)

**Date:** 2026-05-16
**CSV:** `mappings/chi_iucr_to_unified.csv` (v0)
**Status:** AWAITING OPERATOR REVIEW — Chicago ingest blocked until dispositions confirmed

## Summary

- Total IUCR codes mapped: 410
- Operator-spec OMIT (Bucket B): 54
- Admin/operational (Bucket A): 53
- In-taxonomy mappings: 303
- **Audit candidates surfaced:** 34

## Per-category breakdown

| Unified category | Count |
|---|---:|
| Homicide | 4 |
| Sexual assault | 28 |
| Robbery | 14 |
| Aggravated assault | 45 |
| Simple assault | 23 |
| Burglary | 4 |
| Larceny / theft | 10 |
| Motor vehicle theft | 12 |
| Arson | 4 |
| Property destruction / vandalism | 8 |
| Drug / weapon / public order | 151 |
| OOS_admin | 53 |
| OOS_spec_omit | 54 |

## §4 keyword-scan audit candidates

Surfaced via in-taxonomy keyword regex (DAMAGE/WEAPON/FIREARM/BALLISTIC/
HOMICIDE/ASSAULT/ROBBERY/BURGLAR/THEFT/ARSON/NARCOTIC/DRUG/HEROIN/COCAINE/
METHAMPHET/CANNABIS/SEXUAL/RAPE/MURDER/MANSLAUGHTER) on rows whose
disposition is OOS_*, OR default-fallback dispositions where no exact
rule matched, OR ambiguous SEX OFFENSE / OFFENSE INVOLVING CHILDREN rows.

| IUCR | Primary | Secondary | Disposition | Rationale | Flag(s) |
|---|---|---|---|---|---|
| 1153 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT OVER $ 300 | OOS_spec_omit | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE FINANCIAL IDENTITY THEFT OVER $ 300' | in-taxonomy keyword 'THEFT' on OOS row |
| 1154 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT $300 AND UNDER | OOS_spec_omit | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE FINANCIAL IDENTITY THEFT $300 AND UNDER' | in-taxonomy keyword 'THEFT' on OOS row |
| 1155 | DECEPTIVE PRACTICE | AGGRAVATED FINANCIAL IDENTITY THEFT | OOS_spec_omit | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE AGGRAVATED FINANCIAL IDENTITY THEFT' | in-taxonomy keyword 'THEFT' on OOS row |
| 1156 | DECEPTIVE PRACTICE | ATTEMPT - FINANCIAL IDENTITY THEFT | OOS_spec_omit | operator-spec OMIT keyword match in 'DECEPTIVE PRACTICE ATTEMPT - FINANCIAL IDENTITY THEFT' | in-taxonomy keyword 'THEFT' on OOS row |
| 1205 | DECEPTIVE PRACTICE | THEFT BY LESSEE, NON-MOTOR VEHICLE | OOS_spec_omit | DECEPTIVE PRACTICE (FRAUD family) per operator spec | in-taxonomy keyword 'THEFT' on OOS row |
| 1206 | DECEPTIVE PRACTICE | THEFT BY LESSEE, MOTOR VEHICLE | OOS_spec_omit | DECEPTIVE PRACTICE (FRAUD family) per operator spec | in-taxonomy keyword 'THEFT' on OOS row |
| 1210 | DECEPTIVE PRACTICE | THEFT OF LABOR / SERVICES | OOS_spec_omit | DECEPTIVE PRACTICE (FRAUD family) per operator spec | in-taxonomy keyword 'THEFT' on OOS row |
| 1220 | DECEPTIVE PRACTICE | THEFT OF LOST / MISLAID PROPERTY | OOS_spec_omit | DECEPTIVE PRACTICE (FRAUD family) per operator spec | in-taxonomy keyword 'THEFT' on OOS row |
| 1260 | DECEPTIVE PRACTICE | LIBRARY THEFT | OOS_spec_omit | DECEPTIVE PRACTICE (FRAUD family) per operator spec | in-taxonomy keyword 'THEFT' on OOS row |
| 1585 | SEX OFFENSE | OTHER | sexual_assault | SEX OFFENSE/OTHER | SEX OFFENSE secondary-description ambiguous — confirm |
| 1590 | SEX OFFENSE | ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | sexual_assault | SEX OFFENSE/ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | SEX OFFENSE secondary-description ambiguous — confirm |
| 1720 | OFFENSE INVOLVING CHILDREN | CONTRIBUTE TO THE DELINQUENCY OF CHILD | OOS_admin | admin/operational keyword match in 'OFFENSE INVOLVING CHILDREN CONTRIBUTE TO THE DELINQUENCY OF CHILD' | Child-related; verify OOS_admin not OOS_spec_omit |
| 1725 | OFFENSE INVOLVING CHILDREN | CONTRIBUTE TO THE CRIMINAL DELINQUENCY OF CHILD | OOS_admin | admin/operational keyword match in 'OFFENSE INVOLVING CHILDREN CONTRIBUTE TO THE CRIMINAL DELINQUENCY OF CHILD' | Child-related; verify OOS_admin not OOS_spec_omit |
| 1755 | OFFENSE INVOLVING CHILDREN | CHILD ABANDONMENT | OOS_admin | admin/operational keyword match in 'OFFENSE INVOLVING CHILDREN CHILD ABANDONMENT' | Child-related; verify OOS_admin not OOS_spec_omit |
| 1775 | OFFENSE INVOLVING CHILDREN | SALE OF TRAVEL TICKET TO MINOR | OOS_admin | OFF-INV-CHILDREN/SALE OF TRAVEL TICKET TO MINOR | Child-related; verify OOS_admin not OOS_spec_omit |
| 1780 | OFFENSE INVOLVING CHILDREN | OTHER OFFENSE | OOS_admin | OFF-INV-CHILDREN/OTHER OFFENSE | Child-related; verify OOS_admin not OOS_spec_omit |
| 1791 | OFFENSE INVOLVING CHILDREN | HARBOR RUNAWAY | OOS_admin | admin/operational keyword match in 'OFFENSE INVOLVING CHILDREN HARBOR RUNAWAY' | Child-related; verify OOS_admin not OOS_spec_omit |
| 2500 | CRIMINAL ABORTION | CRIMINAL ABORTION | OOS_admin | CRIMINAL ABORTION default to admin (rare, legal-context offense) | default-disposition fallback (no exact rule match) |
| 462 | BATTERY | AGG. PROTECTED EMPLOYEE - HANDS, FISTS, FEET, SERIOUS INJURY | aggravated_assault | BATTERY default to aggravated (battery is contact-based) | default-disposition fallback (no exact rule match) |
| 4652 | OTHER OFFENSE | SEX OFFENDER - PROHIBITED ZONE | OOS_admin | OTHER/SEX OFFENDER - PROHIBITED ZONE default to admin | default-disposition fallback (no exact rule match) |
| 498 | BATTERY | AGG. DOMESTIC BATTERY - HANDS, FISTS, FEET, SERIOUS INJURY | aggravated_assault | BATTERY default to aggravated (battery is contact-based) | default-disposition fallback (no exact rule match) |
| 5002 | OTHER OFFENSE | OTHER VEHICLE OFFENSE | OOS_admin | OTHER/OTHER VEHICLE OFFENSE default to admin | default-disposition fallback (no exact rule match) |
| 5003 | OTHER OFFENSE | OTHER ARSON / EXPLOSIVE INCIDENT | OOS_admin | OTHER/OTHER ARSON / EXPLOSIVE INCIDENT default to admin | in-taxonomy keyword 'ARSON' on OOS row; default-disposition fallback (no exact rule match) |
| 5004 | SEX OFFENSE | ATTEMPT CRIMINAL SEXUAL ABUSE | sexual_assault | SEX OFFENSE/ATTEMPT CRIMINAL SEXUAL ABUSE | SEX OFFENSE secondary-description ambiguous — confirm |
| 5005 | SEX OFFENSE | ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | sexual_assault | SEX OFFENSE/ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | SEX OFFENSE secondary-description ambiguous — confirm |
| 5007 | OTHER OFFENSE | OTHER WEAPONS VIOLATION | OOS_admin | OTHER/OTHER WEAPONS VIOLATION default to admin | default-disposition fallback (no exact rule match) |
| 5008 | OTHER OFFENSE | FIREARM REGISTRATION VIOLATION | OOS_admin | admin/operational keyword match in 'OTHER OFFENSE FIREARM REGISTRATION VIOLATION' | in-taxonomy keyword 'FIREARM' on OOS row |
| 5009 | OTHER OFFENSE | VIOLATION OF SMOKING BAN | OOS_admin | OTHER/VIOLATION OF SMOKING BAN default to admin | default-disposition fallback (no exact rule match) |
| 5112 | OTHER OFFENSE | GUN OFFENDER - DUTY TO REPORT CHANGE OF INFORMATION | OOS_admin | OTHER/GUN OFFENDER - DUTY TO REPORT CHANGE OF INFORMATION default to admin | default-disposition fallback (no exact rule match) |
| 545 | ASSAULT | PROTECTED EMPLOYEE - HANDS, FISTS, FEET, NO / MINOR INJURY | simple_assault | ASSAULT default to simple | default-disposition fallback (no exact rule match) |
| 840 | THEFT | FINANCIAL IDENTITY THEFT: OVER $300 | OOS_spec_omit | operator-spec OMIT keyword match in 'THEFT FINANCIAL IDENTITY THEFT: OVER $300' | in-taxonomy keyword 'THEFT' on OOS row |
| 841 | THEFT | FINANCIAL IDENTITY THEFT: $300 & UNDER | OOS_spec_omit | operator-spec OMIT keyword match in 'THEFT FINANCIAL IDENTITY THEFT: $300 & UNDER' | in-taxonomy keyword 'THEFT' on OOS row |
| 842 | THEFT | AGGRAVATED: FINANCIAL IDENTITY THEFT | OOS_spec_omit | operator-spec OMIT keyword match in 'THEFT AGGRAVATED: FINANCIAL IDENTITY THEFT' | in-taxonomy keyword 'THEFT' on OOS row |
| 843 | THEFT | ATTEMPT FINANCIAL IDENTITY THEFT | OOS_spec_omit | operator-spec OMIT keyword match in 'THEFT ATTEMPT FINANCIAL IDENTITY THEFT' | in-taxonomy keyword 'THEFT' on OOS row |

## Operator decisions requested

Per each audit row above, confirm or override the proposed disposition.
After operator sign-off:
1. Apply any reclassification edits to `mappings/chi_iucr_to_unified.csv`
2. Strip the `# STATUS: v0 awaiting operator review` line from the CSV header
3. Proceed with Chicago 36-month ingest (run_chicago_ingest.py — not yet built)

## Out of scope for this audit

- Phase 0 mapping_csv_audit.md style row-by-row gate audit (deferred to
  post-ingest, when unmapped-codes log can be cross-referenced)
- Bucket A/B/C decomposition (only produceable after ingest)
- Chicago-specific freshness probe (deferred to Phase 7)
