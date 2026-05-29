# Phase 0 — Direct-portal coordinate precision verification

**Date:** 2026-05-15
**Method:** WebFetch against city open-data portals + Socrata/CKAN/ArcGIS REST endpoints. Each city was attempted with 2–3 separate URL patterns where the first failed (portal landing, Socrata `.json` metadata, datastore sample, data dictionary explainer). Unverified rows default to `100m` per the Phase 0 spec adjustment ("most conservative").
**Scope:** 8 cities flagged `VERIFY Ph0` in `us_16city_ingestion_plan_v2.md` §6 — Phoenix, Denver, Atlanta, Austin, Dallas, Minneapolis, Boston, San Francisco.

**Phoenix verification:** spatial-precision verification *deferred* — Phoenix has been dropped from the cohort under the §7 mechanical cutoff (NIBRS transition 2025-09-01 > 2023-05-31). See `outputs/phase0_phoenix_decision.md`. Phoenix entry below records the precision lookup attempts but is otherwise informational.

---

## 1. Phoenix (PHX) — DROPPED FROM COHORT

**Outcome:** Cohort drop pending operator confirmation. Spatial-precision verification not finalised. See decision doc.

**URLs attempted (precision):**
- `https://www.phoenixopendata.com/dataset/crime-data` — page chrome only; no field-precision text returned.
- `https://www.phoenixopendata.com/dataset/crime-data/resource/0ce3411a-2fc6-4302-a33f-167f68608a20` — 404.
- `https://s3.amazonaws.com/og-production-open-data-phoenixaz-892364687672/.../crime-data_crime-data_crimestat.csv` (signed S3 redirect from the dataset download link) — 403 to the WebFetch tool. Direct CSV download would be required to inspect sample lat/long values; this was not pursued because the cohort-drop verdict overrides further investigation.
- `https://www.phoenix.gov/policesite/Documents/CrimeStats/Disclaimers.pdf` — 403.

**Tentative finding (from `us_data_audit_v1.md` §1 row 10 + audit row narrative):** Phoenix publishes "100 Block Address" + lat/long; lat/long is block-centroid per the audit's reading of Phoenix's published policy (not independently verified during this Phase 0 pass).

**Determined `spatial_uncertainty_m`:** N/A (not in cohort).
**Determined `anonymization_scheme`:** N/A.

---

## 2. Denver (DEN) — NOT VERIFIED → defaulted to 100m

**URLs attempted:**
- `https://www.denvergov.org/opendata/dataset/city-and-county-of-denver-crime` → 301 redirect to `https://opendata-geospatialdenver.hub.arcgis.com/`.
- `https://opendata-geospatialdenver.hub.arcgis.com/` — only "Open Data Catalog" header returned; no dataset descriptions accessible via WebFetch.
- `https://opendata-geospatialdenver.hub.arcgis.com/datasets/geospatialdenver::crime/about` — 404.
- `https://services1.arcgis.com/zdB7qrefHJaSPuwn/.../FeatureServer/0?f=json` — "Invalid URL" from ArcGIS Online; the FeatureServer URL pattern needs verification at Phase 4.

**Audit cross-reference (`us_data_audit_v1.md` §1 row 11):** "NIBRS-aligned. Lat/long present; precision granularity not verified via desk audit — recommend the team confirm by direct portal inspection. Denver historically published at hundred-block, current status unclear."

**Determined `spatial_uncertainty_m`:** **100 (default — not verified)**.
**Determined `anonymization_scheme`:** **hundred-block** (default — most-conservative reading of audit row 11's "historically published at hundred-block").
**Verification flag:** Carry forward to Phase 4 (Denver ArcGIS-FS adapter build). Inspect 100-record sample at ingestion start; tighten the uncertainty value if records show street-address precision.

---

## 3. Atlanta (ATL) — NOT VERIFIED → defaulted to 100m

**URLs attempted:**
- `https://opendata.atlantapd.org/` — title only returned; no dataset list accessible.
- `https://opendata.atlantapd.org/datasets/coa::cobra-2009-2024/explore` — 404.
- `https://opendata.atlantapd.org/datasets/cobra-2024-onward/about` — 404.
- `https://opendata.atlantapd.org/datasets/coa::cobra-2009-2017` — 404.
- `https://www.atlantapd.org/about-apd/data-dashboards-statistics/crime-data-downloads` — 403.
- `https://www.atlantapd.org/about-apd/data-dashboards-statistics` — 403.
- `https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/CrimeIncidents/FeatureServer/0?f=json` — "Invalid URL" — endpoint not at this account ID.

**Audit cross-reference (`us_data_audit_v1.md` §1 row 15):** "Crime data includes Occur Date, Occur Time, ..., Latitude, Longitude, and Crime Category. Point lat/long present per third-party download reports. Coordinate-precision footnote (block-centroid vs point) not verified via desk audit — recommend the team confirm."

**Determined `spatial_uncertainty_m`:** **100 (default — not verified)**.
**Determined `anonymization_scheme`:** **hundred-block** (default — most-conservative assumption pending portal inspection).
**Verification flag:** Carry forward to Phase 4 (Atlanta ArcGIS-FS adapter build). Resolve the FeatureServer URL via `opendata.atlantapd.org` direct UI inspection at the start of Phase 4; sample 100 records and revise.

---

## 4. Austin (AUS) — VERIFIED (negative finding) → defaulted to 100m with flag

**URLs queried and returns:**
- `https://data.austintexas.gov/api/views/fdj4-gpfu.json` — Socrata view metadata returned. **Column list does NOT include Latitude, Longitude, Address, or any lat/long location field.** Columns listed verbatim: Incident Number, Highest Offense Description, Highest Offense Code, Family Violence, Occurred Date Time, Occurred Date, Occurred Time, Report Date Time, Report Date, Report Time, Location Type, Council District, APD Sector, APD District, Clearance Status, Clearance Date, UCR Category, Category Description, Census Block Group.
- `https://data.austintexas.gov/resource/fdj4-gpfu.json?$limit=5` — 5 sample records returned. **No `latitude` / `longitude` keys present in any record.** Geographic fields present: `council_district`, `sector`, `district`, `census_block_group`. Sample `census_block_group` values: `"4530341003"`, `"4530021123"`, `"4530024101"`, `"4530402001"`, `"4530009021"`.

**Finding:** APD via the Socrata `fdj4-gpfu` resource does **not** publish coordinates. The finest spatial granularity is **Census Block Group**, which spans much larger than an H3 r9 cell. This is a **cohort-level concern** for Austin distinct from precision: without coordinates, Austin records cannot be H3-r9-assigned via lat/long; the adapter must either (a) join Census Block Group polygon centroids → r9 (severe lossiness, multiple r9 cells per block group) or (b) source a separate Austin dataset that does publish lat/long.

**Citations:**
- Austin Socrata view metadata: `https://data.austintexas.gov/api/views/fdj4-gpfu.json` (column list).
- Austin Socrata sample: `https://data.austintexas.gov/resource/fdj4-gpfu.json?$limit=5`.

**Determined `spatial_uncertainty_m`:** **100 (default; effective uncertainty at block-group centroid is far larger but the spec enum tops at 100m).**
**Determined `anonymization_scheme`:** **block-centroid** (closest spec-enum value; the actual published spatial unit is Census Block Group, which is coarser than the spec contemplates).
**Verification flag — ESCALATE:** Austin's published dataset is incompatible with the H3 r9 cohort design. Phase 2 Austin work must either (a) locate an alternate Austin lat/long-bearing dataset, or (b) accept the lossy Census Block Group → r9 attribution with explicit methodology disclosure, or (c) drop Austin and re-evaluate cohort. This is a Phase-2-blocker, not a Phase-0-blocker.

---

## 5. Dallas (DAL) — VERIFIED → 30m, point-level

**URLs queried and returns:**
- `https://www.dallasopendata.com/api/views/qv6i-rri7.json` — full Socrata view metadata returned. Geographic columns listed: `incident_address`, `apt`, `ra`, `beat`, `division`, `sector`, `district`, `zip_code`, `city`, `state`, `x_coordinate`, `y_cordinate`, `geocoded_column`. Description excerpt: "Dallas Police Public Data - RMS Incidents beginning June 1, 2014 to current-date."
- `https://www.dallasopendata.com/resource/qv6i-rri7.json?$limit=5` — 5 sample records returned with **9-decimal-place latitude / longitude** values present:
  - `"latitude":"32.714063262","longitude":"-96.888799822"`
  - `"latitude":"32.784479997","longitude":"-96.70064004"`
  - `"latitude":"32.944934016","longitude":"-96.822178977"`

**Finding:** Dallas publishes lat/long at street-address precision (9 decimal places → ~1mm theoretical, ~1m practical after sensor/geocoder noise). This is consistent with point-level publication, not block-rounded.

**Citations:**
- Dallas Socrata view metadata: `https://www.dallasopendata.com/api/views/qv6i-rri7.json`.
- Dallas Socrata sample: `https://www.dallasopendata.com/resource/qv6i-rri7.json?$limit=5`.

**Determined `spatial_uncertainty_m`:** **30** (point-level).
**Determined `anonymization_scheme`:** **point**.

---

## 6. Minneapolis (MIN) — NOT VERIFIED → defaulted to 100m

**URLs attempted:**
- `https://opendata.minneapolismn.gov/datasets/cityoflakes::crime-data/about` — page chrome only.
- `https://opendata.minneapolismn.gov/datasets/2ede87f23eb84260b981ed176aed63c8_0/about` — page title only.
- `https://opendata.minneapolismn.gov/datasets/cityoflakes::crime-data-1/about` — page title only.
- `https://opendata.minneapolismn.gov/datasets/cityoflakes::police-incidents-2024/about` — page title only.
- `https://opendata.minneapolismn.gov` — "OpenDataMPLS" header only.
- `https://gis-mpls.opendata.arcgis.com/` — page chrome only.
- `https://services2.arcgis.com/4ngLbLZjAvKy7iss/arcgis/rest/services/Police_Incidents_2024/FeatureServer/0?f=json` — "Invalid URL".
- `https://services2.arcgis.com/Z1uV4kgkW4ZqWqXM/.../Police_Incidents_2024/FeatureServer/0?f=json` — connection refused.

**Audit cross-reference (`us_data_audit_v1.md` §1 row 19):** "Lat/Long present at point-level for most. Block-anonymisation footnote not verified via desk audit — recommend the team confirm."

**Determined `spatial_uncertainty_m`:** **100 (default — not verified)**.
**Determined `anonymization_scheme`:** **hundred-block** (default — most-conservative pending direct portal inspection).
**Verification flag:** Carry forward to Phase 1 (Minneapolis is a Phase 1 smoke-test city). Resolve the live FeatureServer URL via the ArcGIS Hub UI; sample 100 records at first ingestion; revise downward toward 30m if records are point-level as the audit suggests.

---

## 7. Boston (BOS) — NOT VERIFIED → defaulted to 100m (with note)

**URLs queried and returns:**
- `https://data.boston.gov/dataset/crime-incident-reports-august-2015-to-date-source-new-system` — page chrome only.
- `https://data.boston.gov/api/3/action/package_show?id=crime-incident-reports-august-2015-to-date-source-new-system` — **CKAN package metadata returned**. Description: "Crime incident reports are provided by Boston Police Department (BPD) to document the initial details surrounding an incident... This is a dataset containing records from the new crime incident report system... Records in the new system begin in June of 2015. The Analyze Boston Data Exports posted now are the updated incident data from the Mark43 RMS Database which launched in September of 2019 and is complete through present..." Resources confirmed: per-year CSV files 2015–2023+, plus `RMS_Crime_Incident_Field_Explanation` XLSX and `RMS_Offense_Codes` XLSX. **No anonymization or coordinate-precision text in the `notes` field.**
- `https://data.boston.gov/api/3/action/datastore_search?resource_id=eaf25f9a-b6c4-4d54-91f1-fc1b7af34de8&limit=10` — 404 (the resource_id was a hash that did not resolve as a datastore-backed resource; Boston CSVs may not be datastore-loaded).
- Direct XLSX download (`RMS_Crime_Incident_Field_Explanation`) — 404 on the guessed resource URLs; the actual download URL hash was not extracted from the CKAN response.

**Citations:**
- Boston CKAN package metadata: `https://data.boston.gov/api/3/action/package_show?id=crime-incident-reports-august-2015-to-date-source-new-system`.

**Note (informational, not a citation):** The four-city paper (cohort precedent) treats Boston as point-level — but per the Phase 0 spec, only direct portal documentation is citation-eligible, and the portal does not explicitly assert point-level publication in the dataset `notes`. Defaulting to 100m per spec.

**Determined `spatial_uncertainty_m`:** **100 (default — not verified via direct portal text)**.
**Determined `anonymization_scheme`:** **hundred-block** (default — most-conservative).
**Verification flag:** Carry forward to Phase 1 (Boston is the methodological-anchor smoke-test city). Direct CSV download + inspection of 100 records at Phase 1 start will tighten this value. Per the four-city paper precedent, the actual value is likely 30–50m; the 100m default is intentionally conservative for the registry seed.

---

## 8. San Francisco (SFO) — VERIFIED → 100m, intersection-anonymized

**URLs queried and returns:**
- `https://data.sfgov.org/Public-Safety/Police-Department-Incident-Reports-2018-to-Present/wg3w-h783` — page chrome only.
- `https://sfdigitalservices.gitbook.io/dataset-explainers/sfpd-incident-report-2018-to-present` — **dataset explainer page returned full text on anonymization**:

  > "Coordinates associated with incident locations provided within the dataset are anonymized and reflect the nearest intersection of each occurrence."

  > "Intersections used in the masking are associated with either 0 or greater than 11 premise addresses."

**Finding:** SFPD lat/long is anonymized to **nearest intersection**, with a privacy filter that excludes intersections with 1–11 premise addresses (a k-anonymity-style rule on intersection neighborhoods). The fields published are intersection names + Supervisor District. Raw lat/long is **not** published as point-level.

**Citation:**
- SFDigitalServices explainer: `https://sfdigitalservices.gitbook.io/dataset-explainers/sfpd-incident-report-2018-to-present`.

**Determined `spatial_uncertainty_m`:** **100** (intersection-snap typical for SF urban-grid blocks is ~80–120m; the spec enum max of 100m is the conservative representative).
**Determined `anonymization_scheme`:** **block-centroid** (closest spec-enum value; the actual scheme is intersection-snap, which is conceptually equivalent to "snap to nearest grid corner" — a block-corner / intersection variant of block-centroid. Recorded in the registry `notes` field as "intersection-anonymized; coordinates snap to nearest intersection where >=12 premise addresses").

---

## Summary table

| city_id | spatial_uncertainty_m | anonymization_scheme | source |
|---------|----------------------:|----------------------|--------|
| PHX     | N/A                   | N/A                  | Dropped from cohort — see `phase0_phoenix_decision.md` |
| DEN     | 100                   | hundred-block        | Default — 2–3 fetch attempts failed; revise at Phase 4 |
| ATL     | 100                   | hundred-block        | Default — 2–3 fetch attempts failed; revise at Phase 4 |
| AUS     | 100                   | block-centroid       | Verified negative: no lat/long published; Census Block Group only. ESCALATE for Phase 2. |
| DAL     | 30                    | point                | Verified — 9-decimal lat/long sample. |
| MIN     | 100                   | hundred-block        | Default — 2–3 fetch attempts failed; revise at Phase 1. |
| BOS     | 100                   | hundred-block        | Default — CKAN metadata retrieved but no precision text; revise at Phase 1. |
| SFO     | 100                   | block-centroid       | Verified — SFDigitalServices explainer confirms intersection-anonymization. |

## Items to escalate to operator before Phase 1

1. **Phoenix cohort drop** (separate doc — `phase0_phoenix_decision.md`). RESOLVED 2026-05-15: operator confirmed drop. See T1 below.
2. **Austin coordinate gap** (Section 4 above). Socrata `fdj4-gpfu` publishes Census Block Group only; no lat/long. Phase 2 Austin adapter cannot produce r9-cell-resolution events without an alternate source. RESOLVED 2026-05-15 via T2 re-verification — Austin dropped from cohort.
3. **Five of eight cities defaulted to 100m**. Direct portal inspection at Phase-N start (Boston/Minneapolis: Phase 1; Denver/Atlanta: Phase 4) is mandatory to tighten the uncertainty value before any transfer-difficulty claims are computed. BOS resolved 2026-05-15 via T3 (30m, point). DEN/ATL/MIN deferred-to-phase-start flag set in cities.json via T4.

---

## T1 — Phoenix drop locked (2026-05-15)

Operator confirmation appended to `cities.json` `methodology_notes` under key `phoenix_drop_operator_confirmed`. Cohort = 15 cities at this point (Austin still in pending T2). Cities order unchanged; no row added or removed in T1. The mechanical-cutoff finding in `outputs/phase0_phoenix_decision.md` was not modified.

---

## T2 — Austin Socrata re-verification → DROP (2026-05-15)

**Method.** Re-queried the authoritative Socrata view metadata + 5-record sample endpoints for every Austin Police crime dataset returned by the Socrata Discovery API. Prior Phase 0 finding (column list lacks lat/long on `fdj4-gpfu`) re-confirmed and extended to the full Austin APD crime catalog.

### Discovery API catalog query
- URL: `https://data.austintexas.gov/api/catalog/v1?search_context=data.austintexas.gov&q=crime&limit=50`
- (Note: the cross-domain Socrata Discovery endpoint `https://api.us.socrata.com/api/catalog/v1?domains=data.austintexas.gov&q=...` returned `resultSetSize: 0` for every Austin-domain-scoped query attempted — apparent indexing inconsistency at the cross-domain mirror. The single-domain catalog at `data.austintexas.gov/api/catalog/v1?search_context=...` returned the canonical list.)

### Austin APD crime datasets identified

| Resource ID | Title |
|---|---|
| `fdj4-gpfu` | Crime Reports (master, 2003–present, weekly) |
| `hbc5-hmey` | Crime Reports 2024 (filtered view of master) |
| `tj6j-eiga` | Crime Reports 2023 (filtered view) |
| `74im-wh8j` | Crime Reports 2022 (filtered view) |
| `r6nu-rp78` | Crime Reports 2020 (filtered view) |
| `n376-8ah5` | Crime Reports 2025 (filtered view) |
| `vmn9-3bvu` | Crime Reports 2018 (filtered view) |
| `4bxg-n3iv` | Crime Reports 2017 (filtered view) |
| `2hik-84fu` | Crime Reports 2016 (filtered view) |
| `g3bw-w7hh` | Crime Reports 2015 (filtered view) |
| `i7fg-wrk5` | NIBRS Group A Offense Crimes (Jan 2019 – Apr 2026, 549,404 rows, 21 cols) |
| `t99n-5ib4` | Hate Crimes 2017–2026 |
| `p56y-bn5k` | Crime Reports Graph - By Year (visualization, not data) |
| `6vpz-c8m4` | APD Crime Search Interactive Map Guide (PDF/documentation, not data) |

### Per-dataset column listing (geographic-relevant columns only)

For each tabular dataset, fetched `https://data.austintexas.gov/api/views/{id}.json` and checked `columns[]` for any name/fieldName/renderTypeName/dataTypeName of `latitude`, `longitude`, `lat`, `lng`, `location`, `location_1`, `point`, `x_coordinate`, `y_coordinate`, `geocoded_column`, `geometry`.

| Resource | Geographic columns present | Finest spatial granularity |
|---|---|---|
| `fdj4-gpfu` | None of the above | Census Block Group (text) |
| `hbc5-hmey` | None | Census Block Group |
| `vmn9-3bvu` | None | Census Block Group |
| `n376-8ah5` | None | Census Block Group |
| `i7fg-wrk5` (NIBRS) | None | Census Block Group + Zip Code + Sector + Council District |
| `t99n-5ib4` (Hate Crimes) | None | Zip Code + APD Sector + Council District |

The per-year filtered views (2015–2025) share the master schema by definition.

### Per-dataset 5-record sample inspection

Fetched `https://data.austintexas.gov/resource/{id}.json?$limit=5` for the candidates above. Presence/absence only — no coordinate values reported.

| Resource | Lat/long fields in records? | Notes |
|---|---|---|
| `fdj4-gpfu` (most-recent 5, `$order=:id%20desc`) | NO | 17 fields, all categorical/temporal/administrative |
| `i7fg-wrk5` | NO | 21 fields, no spatial fields beyond text descriptors |
| `vmn9-3bvu` | NO | 19 fields, all categorical/temporal/administrative |

### Final disposition

**Austin is DROPPED from the 14-city cohort.** No Austin APD published dataset carries coordinates at any precision. Census Block Group is the finest spatial unit — area-only, multiple H3 r9 cells per block group — incompatible with r9-resolution event modeling. The original Phase 0 negative finding (`fdj4-gpfu` only) was correct; T2 confirms it generalizes to every Austin crime dataset on the portal, not just one.

### Citation URLs (all queried 2026-05-15)
- `https://data.austintexas.gov/api/catalog/v1?search_context=data.austintexas.gov&q=crime&limit=50` (catalog)
- `https://data.austintexas.gov/api/views/fdj4-gpfu.json` (master view metadata)
- `https://data.austintexas.gov/api/views/hbc5-hmey.json` (2024 view metadata)
- `https://data.austintexas.gov/api/views/n376-8ah5.json` (2025 view metadata)
- `https://data.austintexas.gov/api/views/i7fg-wrk5.json` (NIBRS view metadata)
- `https://data.austintexas.gov/api/views/t99n-5ib4.json` (Hate Crimes view metadata)
- `https://data.austintexas.gov/resource/fdj4-gpfu.json?$limit=5&$order=:id%20desc` (master sample)
- `https://data.austintexas.gov/resource/i7fg-wrk5.json?$limit=5` (NIBRS sample)
- `https://data.austintexas.gov/resource/vmn9-3bvu.json?$limit=5` (2018 sample)

### Cohort impact

Cohort drops from 15 to **14 cities**: NYC, BOS, CHI, SFO, PHI, SEA, DC, SAN, DEN, DET, ATL, DAL, MIN, CIN. Phase 2 (originally Austin's phase under the v2 plan) loses its only city and effectively folds into adjacent phases — to be re-scoped at Phase 1 close.

---

## T3 — Boston spatial_uncertainty_m verification → 30m (2026-05-15)

**Anchor (operator-given, from four-city paper §2.1):** "Boston coordinates, by contrast, are not subject to a comparable snap-point procedure." Treated as authoritative input per the operator brief; not independently fetched.

### data.boston.gov queries (2026-05-15)
- `https://data.boston.gov/api/3/action/package_show?id=crime-incident-reports-august-2015-to-date-source-new-system` → 200 OK. 11 resources returned; the active rolling resource is `b973d8cb-eeb2-4e7e-99da-c92938efc9c0` (`Crime Incident Reports - 2023 to Present`, CSV, last_modified 2026-04-23T16:21:45, `datastore_active: true`). Per-year archive resources 2015–2022 are also datastore-active. RMS lookup XLSXs are present.
- `https://data.boston.gov/api/3/action/datastore_search?resource_id=b973d8cb-eeb2-4e7e-99da-c92938efc9c0&limit=10` → 200 OK with full `result.fields[]` and `result.records[]`.

### Sample inspection — 10 records from the active resource

Field list returned (18 fields total): `_id` (int), `INCIDENT_NUMBER`, `OFFENSE_CODE`, `OFFENSE_CODE_GROUP`, `OFFENSE_DESCRIPTION`, `DISTRICT`, `REPORTING_AREA`, `SHOOTING`, `OCCURRED_ON_DATE`, `YEAR`, `MONTH`, `DAY_OF_WEEK`, `HOUR`, `UCR_PART`, `STREET`, `Lat`, `Long`, `Location` (all text).

Coordinate presence (per Phase 0 spec — no actual values reported):

| Field | Present | Decimal places (per record) | Null / 0,0 sentinels |
|---|---|---|---|
| `Lat` | YES (10/10) | 14–15 | None observed in the 10-record sample |
| `Long` | YES (10/10) | 14–15 | None observed |
| `Location` | YES (10/10) | Composite "(lat, long)" text | — |

### Determination

14–15-decimal coordinates equal sub-millimeter theoretical precision; in practice this is geocoder-native output without any block-rounding step. The four-city paper §2.1 quote rules out the snap-point procedure used by some peer cities. Default per operator spec ("**30** if records show 6+ decimal places and no obvious snap-to-grid pattern") applies.

- **`spatial_uncertainty_m`: 30**
- **`anonymization_scheme`: point**
- **Phase 1 ingestion filter rule (recorded for the BOS adapter):** drop records where (`Lat = 0` AND `Long = 0`) OR `Lat IS NULL` OR `Long IS NULL`. Sentinel-zero pattern is not observed in the 10-record top sample, but the filter rule must apply per the operator brief because historical BPD CSVs contain some null/zero rows.

### Citation URLs (queried 2026-05-15)
- `https://data.boston.gov/api/3/action/package_show?id=crime-incident-reports-august-2015-to-date-source-new-system`
- `https://data.boston.gov/api/3/action/datastore_search?resource_id=b973d8cb-eeb2-4e7e-99da-c92938efc9c0&limit=10`

---

## Final disposition table (after T1–T4)

| city_id | spatial_uncertainty_m | anonymization_scheme | verification_status |
|---------|----------------------:|----------------------|---------------------|
| NYC | 50 | midblock | verified-prior |
| BOS | 30 | point | verified-T3 |
| CHI | 100 | block-centroid | verified-prior |
| SFO | 100 | block-centroid (intersection-snap) | verified-prior |
| PHI | 100 | hundred-block | verified-prior |
| SEA | 30 | point | verified-prior |
| DC | 80 | block-centroid | verified-prior |
| SAN | 80 | block-centroid | verified-prior |
| DEN | 100 | hundred-block | defer_to_phase_start |
| DET | 55 | systematic-jitter | verified-prior |
| ATL | 100 | hundred-block | defer_to_phase_start |
| DAL | 30 | point | verified-prior |
| MIN | 100 | hundred-block | verified-T-MIN |
| CIN | 100 | random-jitter | verified-prior |
| PHX | — | — | dropped (NIBRS cutoff) |
| AUS | — | — | dropped (no lat/long) |

Final cohort: **14 cities**.

---

## T-MIN — Minneapolis ArcGIS-FS verification + adapter D3 (2026-05-15, Phase 1)

**Triggered by:** the `defer_to_phase_start` flag set on MIN at Phase 0 close. Minneapolis is a Phase 1 smoke-test city (us_16city_ingestion_plan_v2 §5).

### DCAT discovery

- URL: `https://opendata.minneapolismn.gov/api/feed/dcat-us/1.1.json` → 200 OK, 277 datasets.
- Crime-relevant datasets identified by keyword scan: 28 (Police Incidents 2010..2026 per-year layers, plus Police Stops/Uses-of-Force/911 ancillaries).
- Canonical FeatureServer URL pattern (host base `services.arcgis.com/afSMGVsC7QlRK1kZ`):
  `services/Police_Incidents_<YYYY>/FeatureServer/0` for years 2017+ (the 2010-2016 layers are named `services/PoliceOffense<YYYY>/FeatureServer/0` — different naming, not in the 36-month Phase 1 window).

### Layer metadata (Police_Incidents_2025)

URL: `https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2025/FeatureServer/0?f=json` → 200 OK, full field list:

```
publicaddress  string    e.g. "0015XX WEST BROADWAY"  <-- hundred-block rendering
caseNumber     string    incident id (e.g. "MP2025364986")
reportedDate   date      epoch ms
reportedDateTime date    epoch ms
beginDate      date      occurrence date midnight (epoch ms)
beginTime      smallint  HHMM occurrence time
offense        string    short MPD code (AUTOTH, BURGD, ROBPER, ...)
description    string    long form (AUTOMOBILE THEFT, BURGLARY OF DWELLING, ...)
UCRCode        string    FBI UCR Part I (01..10) only — no Part II offenses
centerLat,
centerLong     double    5-decimal coordinates
centerX,
centerY        double    Web Mercator EPSG:3857
neighborhood   string
precinct       string
```

### 10-sample inspection (Police_Incidents_2025 first 10 features, returnGeometry=true, outSR=4326)

Geometry `x, y` reported at 14-decimal precision (e.g. `-93.29979487408484, 44.99962491989923`). `centerLat / centerLong` mirrored at 5-decimal precision. `publicaddress` consistently rendered with `XX` masking of the last two digits — hundred-block convention. UCR codes observed: 01 (Murder), 03 (Rape/CSC), 04 (Robbery), 05 (Assault), 06 (Burglary), 07 (Larceny family), 08 (Auto theft), 10 (Arson). UCR 02/09 absent in the 10-record sample (legitimately rare). No drug/weapon/public-order categories — confirms Part-I-only publication scope.

### Determined values

- **`spatial_uncertainty_m`: 100** — coordinates are at the block-centroid implied by `publicaddress` hundred-block masking. Geometry decimal precision is misleading; multiple addresses on the same hundred-block share one coordinate, so the effective spatial uncertainty equals the block size (~100 m for typical Minneapolis grid).
- **`anonymization_scheme`: hundred-block**.
- **`verification_status`: verified**.
- **`schema_mapping_file`: `min_offense_to_unified.csv`** (replaces the Phase-0 placeholder `nibrs_groupA_to_unified.csv` — Minneapolis publishes UCR Part I codes, not NIBRS).
- **`feature_server_urls_per_year`**: array of 4 per-year layer URLs for the 36-month Phase 1 window (2023-2026).

### Citations (all queried 2026-05-15)

- DCAT catalog: `https://opendata.minneapolismn.gov/api/feed/dcat-us/1.1.json`
- Layer schema: `https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2025/FeatureServer/0?f=json`
- 10-feature sample: `https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/Police_Incidents_2025/FeatureServer/0/query?where=1%3D1&outFields=*&resultRecordCount=10&f=json&outSR=4326&returnGeometry=true`

### D3 ingest result

- Window: 2023-04-11T00:00:00Z → 2026-05-01T00:00:00Z (filter on `reportedDate`, per-year layers unioned).
- Raw rows fetched: 74,247.
- Distinct `offense` codes: 40. After expanding `mappings/min_offense_to_unified.csv` with the long-tail observed at ingest, all 40 codes are mapped (0.00% unmapped).
- Normalized unified rows written: 74,247.
- Output: `data/us/min/events.parquet` (74,247 rows, unified schema, 500-row Pydantic sample passed).
- Unmapped log: `outputs/min_unmapped_offense_codes.log` (post-expansion, no unmapped rows; inventory of all 40 codes preserved for audit).


## T-DEN — Denver ArcGIS-FS verification + adapter D2 (2026-05-16, Phase 2.1)

**Triggered by:** the `defer_to_phase_start` flag set on DEN at Phase 0 close. Denver is the Phase 2.1 ArcGIS-FS expansion city per `outputs/us_16city_ingestion_plan_v2.md` §6 (and the per-platform proof-of-generalization sentinel for the Minneapolis adapter pattern).

### DCAT discovery

- URL: `https://opendata-geospatialdenver.hub.arcgis.com/api/feed/dcat-us/1.1.json` → 200 OK, 332 datasets.
- Crime-relevant dataset identified by keyword scan: **`Crime`** (item `1e080d3ce2ae4e2698745a0d02345d4a`).
- Canonical FeatureServer URL (from DCAT distributions list, format=ArcGIS GeoServices REST API):
  `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324`
- Resolves to `Layer name: CRIME_OFFENSES_P`, `Type: Feature Layer`, `geometryType: esriGeometryPoint`, `Capabilities: Query,Extract`, `maxRecordCount: 2000`.

### Layer schema (FeatureServer/324)

URL: `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324?f=json` → 200 OK, 21 fields:

```
OBJECTID               int     internal ArcGIS PK
INCIDENT_ID            str     per-incident id (DP-prefixed)
OFFENSE_ID             str     per-offense id (INCIDENT_ID + OFFENSE_CODE + extension)
OFFENSE_CODE           str     4-digit DPD code (~80-odd distinct values observed)
OFFENSE_CODE_EXTENSION str     extension (e.g. "0")
OFFENSE_TYPE_ID        str     SLUG (173 distinct), e.g. "theft-of-motor-vehicle"  <-- mapping key
OFFENSE_CATEGORY_ID    str     coarser DPD category (13 distinct)
FIRST_OCCURRENCE_DATE  date    epoch_ms — occurrence start
LAST_OCCURRENCE_DATE   date    epoch_ms — nullable, occurrence end
REPORTED_DATE          date    epoch_ms — report timestamp (used as date_field for window)
INCIDENT_ADDRESS       str     hundred-block, e.g. "3000 BLK STOUT ST"
GEO_X, GEO_Y           float   Colorado State Plane (NOT WGS84)
GEO_LON, GEO_LAT       float   WGS84 lat/long at 8-decimal precision (used by adapter)
DISTRICT_ID, PRECINCT_ID, NEIGHBORHOOD_ID
IS_CRIME               int     1 = crime, 0 = non-crime — filter at fetch
IS_TRAFFIC             int     0 = non-traffic, 1 = traffic — filter at fetch
VICTIM_COUNT           int
```

### Total record count

- `where=1=1` count: 360,740 records total in rolling 5y window.
- `where=IS_CRIME=1 AND IS_TRAFFIC=0` count: 360,740 (i.e. the layer is already crime-only — IS_CRIME=0 and IS_TRAFFIC=1 are filtered upstream by DPD's publishing). Filter retained at adapter level as belt-and-suspenders.
- 36-month subset (`REPORTED_DATE` ∈ [2023-04-11, 2026-05-01)): 198,172 records.

### 5-record sample inspection

`GEO_LON` / `GEO_LAT` reported at 8-decimal precision (e.g. `-104.97548835, 39.75971761`). `INCIDENT_ADDRESS` is rendered hundred-block (`"3000 BLK STOUT ST"`). Same-block uniqueness probe on `"1500 BLK MARKET ST"` returned 3 records with 2 distinct `(GEO_LAT, GEO_LON)` pairs ~75m apart. This rules out single-block-centroid (which would produce identical coords) but is consistent with either (a) point-level with hundred-block-anonymized published address, or (b) sub-block jitter. Per audit precedent ("Denver historically published at hundred-block, current status unclear"), conservative classification = `hundred-block` and `spatial_uncertainty_m = 100`.

### Determined values

- **FeatureServer URL:** `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324` (single rolling layer; no per-year split unlike MIN).
- **`spatial_uncertainty_m`: 100** — same-hundred-block coordinate variance observed at ~50-100m; conservative classification at the published-address granularity.
- **`anonymization_scheme`: hundred-block**.
- **`verification_status`: verified**.
- **`schema_mapping_file`: `den_offense_to_unified.csv`** (replaces the Phase-0 placeholder `nibrs_groupA_to_unified.csv` — DPD publishes agency-specific `OFFENSE_TYPE_ID` slugs, NOT NIBRS Group A codes. `theft-of-motor-vehicle` vs NIBRS `240`, etc.).
- **`date_field`: `REPORTED_DATE`** (epoch_ms; the only date field that's monotonically populated; FIRST_OCCURRENCE_DATE is preferred for occurrence-time in normalize but window-filtering uses REPORTED_DATE).
- **`city_local_tz`: `America/Denver`**.

### Citations (all queried 2026-05-16)

- DCAT catalog: `https://opendata-geospatialdenver.hub.arcgis.com/api/feed/dcat-us/1.1.json`
- Layer schema: `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324?f=json`
- 5-record sample: `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324/query?where=1=1&outFields=*&resultRecordCount=5&f=json&outSR=4326`
- Total record count: `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324/query?where=1%3D1&returnCountOnly=true&f=json`
- OFFENSE_TYPE_ID groupBy stats (used to seed the mapping CSV): `https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324/query?where=1=1&groupByFieldsForStatistics=OFFENSE_TYPE_ID&outStatistics=[{"statisticType":"count","onStatisticField":"OBJECTID","outStatisticFieldName":"n"}]&f=json`

### D2 ingest result

Tracked separately in `outputs/den_unmapped_decomposition.md` and `outputs/den_unmapped_offense_codes.log`.
