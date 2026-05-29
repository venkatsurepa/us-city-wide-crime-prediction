# Chicago IUCR Mapping Audit (v1) — operator matrix applied

**Date:** 2026-05-16
**CSV:** `mappings/chi_iucr_to_unified.csv` (v1)
**Status:** PARTIAL — matrix applied to 34 v0 candidates; ambiguous codes surfaced below for operator final review

## Summary

- v0 audit candidates: 34
- Matrix-applied (rule 1-5 match): 33
- Disposition changes from v0: 2
- Truly-ambiguous (no rule match): 1

## Matrix-rule counts

| Rule | Count |
|---:|---:|
| 1 | 13 |
| 2 | 10 |
| 3 | 3 |
| 4 | 4 |
| 5 | 3 |

## Matrix-applied dispositions

| IUCR | Primary | Secondary | v0 | v1 | Rule | Rationale | Δ |
|---|---|---|---|---|---:|---|---|
| 1153 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT OVER $ 300 | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1154 | DECEPTIVE PRACTICE | FINANCIAL IDENTITY THEFT $300 AND UNDER | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1155 | DECEPTIVE PRACTICE | AGGRAVATED FINANCIAL IDENTITY THEFT | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1156 | DECEPTIVE PRACTICE | ATTEMPT - FINANCIAL IDENTITY THEFT | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1205 | DECEPTIVE PRACTICE | THEFT BY LESSEE, NON-MOTOR VEHICLE | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1206 | DECEPTIVE PRACTICE | THEFT BY LESSEE, MOTOR VEHICLE | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1210 | DECEPTIVE PRACTICE | THEFT OF LABOR / SERVICES | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1220 | DECEPTIVE PRACTICE | THEFT OF LOST / MISLAID PROPERTY | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1260 | DECEPTIVE PRACTICE | LIBRARY THEFT | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'DECEPTIVE PRACTICE' | confirmed |
| 1585 | SEX OFFENSE | OTHER | sexual_assault | sexual_assault | 4 | Rule 4 (extended): SEX OFFENSE/OTHER inherits primary disposition | confirmed |
| 1590 | SEX OFFENSE | ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | sexual_assault | sexual_assault | 4 | Rule 4 (extended to SEX OFFENSE): sexual content 'ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE' | confirmed |
| 1720 | OFFENSE INVOLVING CHILDREN | CONTRIBUTE TO THE DELINQUENCY OF CHILD | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'CONTRIBUTE TO' | confirmed |
| 1725 | OFFENSE INVOLVING CHILDREN | CONTRIBUTE TO THE CRIMINAL DELINQUENCY OF CHILD | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'CONTRIBUTE TO' | confirmed |
| 1755 | OFFENSE INVOLVING CHILDREN | CHILD ABANDONMENT | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'CHILD ABANDONMENT' | confirmed |
| 1775 | OFFENSE INVOLVING CHILDREN | SALE OF TRAVEL TICKET TO MINOR | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'SALE OF TRAVEL TICKET' | confirmed |
| 1791 | OFFENSE INVOLVING CHILDREN | HARBOR RUNAWAY | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'HARBOR RUNAWAY' | confirmed |
| 2500 | CRIMINAL ABORTION | CRIMINAL ABORTION | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'CRIMINAL ABORTION' | confirmed |
| 462 | BATTERY | AGG. PROTECTED EMPLOYEE - HANDS, FISTS, FEET, SERIOUS INJURY | aggravated_assault | aggravated_assault | 3 | Rule 3: BATTERY/AGGRAVATED qualifier present | confirmed |
| 4652 | OTHER OFFENSE | SEX OFFENDER - PROHIBITED ZONE | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'PROHIBITED ZONE' | confirmed |
| 498 | BATTERY | AGG. DOMESTIC BATTERY - HANDS, FISTS, FEET, SERIOUS INJURY | aggravated_assault | aggravated_assault | 3 | Rule 3: BATTERY/AGGRAVATED qualifier present | confirmed |
| 5002 | OTHER OFFENSE | OTHER VEHICLE OFFENSE | OOS_admin | OOS_admin | 5 | Rule 5: residual OTHER OFFENSE/'OTHER VEHICLE OFFENSE' (no in-taxonomy keyword) | confirmed |
| 5003 | OTHER OFFENSE | OTHER ARSON / EXPLOSIVE INCIDENT | OOS_admin | arson | 5 | Rule 5: residual 'OTHER ARSON / EXPLOSIVE INCIDENT' has in-taxonomy arson content | **CHANGED** |
| 5004 | SEX OFFENSE | ATTEMPT CRIMINAL SEXUAL ABUSE | sexual_assault | sexual_assault | 4 | Rule 4 (extended to SEX OFFENSE): sexual content 'ATTEMPT CRIMINAL SEXUAL ABUSE' | confirmed |
| 5005 | SEX OFFENSE | ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE | sexual_assault | sexual_assault | 4 | Rule 4 (extended to SEX OFFENSE): sexual content 'ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE' | confirmed |
| 5007 | OTHER OFFENSE | OTHER WEAPONS VIOLATION | OOS_admin | drug_weapon_public_order | 5 | Rule 5: residual 'OTHER WEAPONS VIOLATION' has in-taxonomy weapons-violation content | **CHANGED** |
| 5008 | OTHER OFFENSE | FIREARM REGISTRATION VIOLATION | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'REGISTRATION VIOLATION' | confirmed |
| 5009 | OTHER OFFENSE | VIOLATION OF SMOKING BAN | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'SMOKING BAN' | confirmed |
| 5112 | OTHER OFFENSE | GUN OFFENDER - DUTY TO REPORT CHANGE OF INFORMATION | OOS_admin | OOS_admin | 2 | Rule 2: admin qualifier 'DUTY TO REPORT' | confirmed |
| 545 | ASSAULT | PROTECTED EMPLOYEE - HANDS, FISTS, FEET, NO / MINOR INJURY | simple_assault | simple_assault | 3 | Rule 3: ASSAULT/SIMPLE qualifier present | confirmed |
| 840 | THEFT | FINANCIAL IDENTITY THEFT: OVER $300 | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'FINANCIAL IDENTITY THEFT' | confirmed |
| 841 | THEFT | FINANCIAL IDENTITY THEFT: $300 & UNDER | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'FINANCIAL IDENTITY THEFT' | confirmed |
| 842 | THEFT | AGGRAVATED: FINANCIAL IDENTITY THEFT | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'FINANCIAL IDENTITY THEFT' | confirmed |
| 843 | THEFT | ATTEMPT FINANCIAL IDENTITY THEFT | OOS_spec_omit | OOS_spec_omit | 1 | Rule 1: spec-OMIT keyword 'FINANCIAL IDENTITY THEFT' | confirmed |

## Truly-ambiguous codes — operator review required

These codes did NOT match any rule in the operator-supplied matrix. Provisional disposition shown is what v1 will use UNTIL operator overrides. Operator: confirm or override each below.

| IUCR | Primary | Secondary | v0 | provisional v1 | rationale |
|---|---|---|---|---|---|
| 1780 | OFFENSE INVOLVING CHILDREN | OTHER OFFENSE | OOS_admin | OOS_admin | No matrix rule matched — surfaced for operator review |

## Next steps (after operator final dispositions)

1. Apply operator overrides (if any) to `mappings/chi_iucr_to_unified.csv`.
2. Strip the `# STATUS: v1 awaiting...` line from CSV header; promote to v2 finalized.
3. Build `pipelines/us/run_chicago_ingest.py` using `socrata.py` adapter pattern.
4. Run 36-month CHI ingest with the finalized mapping.
5. Emit `outputs/chi_unmapped_decomposition.md` + gate verdict.
