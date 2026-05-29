# Denver Offense Mapping Audit (v0)

**Date:** 2026-05-16
**CSV:** `mappings/den_offense_to_unified.csv` (v0)
**Inventory:** 173 OFFENSE_TYPE_IDs, 360,740 records in 5y window

## Per-category breakdown

| Unified category | distinct codes | rows (5y window) |
|---|---:|---:|
| Homicide | 3 | 335 |
| Sexual assault | 1 | 529 |
| Robbery | 6 | 6,127 |
| Aggravated assault | 5 | 12,952 |
| Simple assault | 7 | 22,238 |
| Burglary | 12 | 26,013 |
| Larceny / theft | 16 | 118,250 |
| Motor vehicle theft | 4 | 55,964 |
| Arson | 5 | 834 |
| Property destruction / vandalism | 3 | 45,269 |
| Drug / weapon / public order | 57 | 52,768 |
| OOS_admin | 30 | 12,827 |
| OOS_spec_omit | 24 | 6,634 |

## Audit candidates

Surfaced via (a) default-to-admin fall-through or (b) in-taxonomy keyword on OOS row.

| OFFENSE_TYPE_ID | 5y count | Disposition | Rationale | Flag(s) |
|---|---:|---|---|---|
| theft-embezzle | 82 | OOS_spec_omit | operator-spec OMIT pattern 'embezzle' | in-taxonomy keyword 'theft' on OOS row |
| drug-fraud-to-obtain | 60 | OOS_spec_omit | operator-spec OMIT pattern 'fraud-' | in-taxonomy keyword 'drug' on OOS row |
| drug-forgery-to-obtain | 14 | OOS_spec_omit | operator-spec OMIT pattern 'forgery-' | in-taxonomy keyword 'drug' on OOS row |
| homicide-accessory-to | 3 | OOS_admin | admin pattern 'homicide-accessory-to' | in-taxonomy keyword 'homicide' on OOS row |
| homicide-conspiracy | 2 | OOS_admin | admin pattern 'homicide-conspiracy' | in-taxonomy keyword 'homicide' on OOS row |
| homicide-negligent | 2 | OOS_admin | admin pattern 'homicide-negligent' | in-taxonomy keyword 'homicide' on OOS row |
| fraud-identity-theft | 1 | OOS_spec_omit | operator-spec OMIT pattern 'fraud-' | in-taxonomy keyword 'theft' on OOS row |
| homicide-solicitation | 1 | OOS_admin | admin pattern 'homicide-solicitation' | in-taxonomy keyword 'homicide' on OOS row |

