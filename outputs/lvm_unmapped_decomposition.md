# LVMPD (Las Vegas Metro PD) Unmapped Decomposition — Phase R4 D1

**Source:** `https://services.arcgis.com/jjSk6t82vIntwDbs/arcgis/rest/services/Weekly_Public_Crimes/FeatureServer/0`
**Window:** 2023-05-01T00:00:00+00:00 → 2026-05-01T00:00:00+00:00 UTC
**Raw rows fetched:** 181,602

## Bucket decomposition

- **Bucket A** (OOS_admin: Group B codes + LVMPD admin drops): 37,822 (20.83%)
- **Bucket B** (OOS_spec_omit: NIBRS codes outside cohort 11-taxonomy): 10,414 (5.74%)
- **Bucket C** (unmapped — must be 0% for gate PASS): 0 (0.00%)
- **In-taxonomy (mapped to one of 11 unified categories):** 133,366 (73.44%)

## Per-(unified) event counts after geo + timestamp filtering

- `simple_assault`: 36,409
- `larceny_theft`: 34,889
- `drug_weapon_public_order`: 18,249
- `property_destruction_vandalism`: 13,762
- `motor_vehicle_theft`: 11,192
- `burglary`: 8,884
- `aggravated_assault`: 5,571
- `sexual_assault`: 2,423
- `robbery`: 1,205
- `arson`: 231
- `homicide`: 141

## Geometry/timestamp drops

- Dropped invalid/out-of-Clark-County geo: 410
- Dropped unparseable timestamps: 0

## Unified rows written

`data/us/lvm/events.parquet` rows: 132,956
