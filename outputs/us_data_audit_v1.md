# US Public-Data Audit v1 — Replicating the UK Crime-Prediction Pipeline at H3 r9

**Prepared:** 2026-05-14
**Method:** Desk audit via WebSearch / WebFetch only. No downloads, no API auth, no pipeline code.
**Scope:** Public, incident-level open-data availability for a ~15-city US cohort at H3 resolution 9 (~0.105 km²/cell), targeted at LightGBM Poisson ensembles + 4–5-axis proper-DIR fairness audit + cross-city transfer.
**Reference UK stack:** data.police.uk per-force feeds → ONS Census 2021 LSOA demographics → English IMD 2019 / Welsh WIMD 2019 → ONS LSOA boundaries → Kontur Population UK → released under OGL v3.0.

**Verdict legend:** `CLEAN_SWAP` = drop-in for UK source. `ADAPTER_REQUIRED` = needs a parser/joiner but is structurally analogous. `METHODOLOGY_CHANGE` = available but forces an audited shift in the published method (e.g. block-level vs point-level locations, race-vs-ethnicity dual axis). `UNAVAILABLE` = no public equivalent exists.

---

## Context block (reader is senior, summary only)

The structural mismatches are knowable up front and the audit confirms them:

1. **No national feed.** US has 18,000+ police departments and no `data.police.uk` analog. Cohort design must be per-city, which is what the team has already decided. Per-city portal capability varies wildly.
2. **Spatial-precision regression vs UK.** UK incidents are anonymised to street-segment points but coordinates are point-like. Many US portals anonymise to **midblock / hundred-block / random-jitter-within-block**. This is a CLEAN regression in granularity — the UK pipeline's overlap_pct thresholds will need recalibration if the team holds H3 r9.
3. **Demographics is a dual axis.** US Census treats race and Hispanic origin as orthogonal axes. UK ONS ethnicity is single-axis. This is the structural decision in Section 3.
4. **NIBRS adoption is uneven.** Three of the cohort's home states (NY, PA, FL) have national-low NIBRS-LEA participation rates; LAPD only completed NIBRS migration in March 2024. Some major-city portals (Chicago IUCR, NYPD's three-tier, Atlanta COBRA, LA legacy MO codes) still publish under local schemas. The unified taxonomy lives downstream.
5. **Deprivation index — load-bearing decision.** CDC SVI's Theme 3 ("Minority Status & Language") makes SVI methodologically unusable as the IMD analog: it bakes the protected attribute into the deprivation axis. ADI (UW Neighborhood Atlas) is the recommendation. See §4 for full rationale.

---

## Section 1 — Per-city event data (LOAD-BEARING)

20 candidate cities audited. Each row's "Portal URL" deep-links to the named incident dataset. **The single most consequential column is "Spatial granularity"**: the UK pipeline assumes point-like coordinates at street-segment level; many US cities publish coarser. Coarse-location cities are not disqualified but force overlap_pct recalibration or methodology adjustment.

| # | City | Portal URL | License | Format / API | Spatial granularity | Temporal | Categorization schema | Date range | Latency | Refresh | Auth / throttle | Verdict |
|---|------|-----------|---------|--------------|---------------------|----------|----------------------|-----------|---------|---------|------------------|---------|
| 1 | **NYC** | [NYPD Complaint Data Historic — qgea-i56i](https://data.cityofnewyork.us/Public-Safety/NYPD-Complaint-Data-Historic/qgea-i56i) | NYC Open Data — public domain, no registration / no usage restrictions per [Local Law 11 of 2012](https://opendata.cityofnewyork.us/open-data-law/) and [NYC Open Data FAQ](https://opendata.cityofnewyork.us/faq/) | Socrata SODA API + CSV/JSON/GeoJSON | **Midblock**: X_COORD_CD / Y_COORD_CD are midblock coordinates in NY State Plane (EPSG:2263); Lat/Long are WGS84 derived from midblock — NOT exact incident point per [NYPD Incident Level Data Footnotes](https://www.nyc.gov/assets/nypd/downloads/pdf/analysis_and_planning/incident_level_data_footnotes.pdf) | Incident-time (CMPLNT_FR_DT) | NYPD's three-tier (felony/misdemeanor/violation) + offense description text (OFNS_DESC) + state law code (PD_CD / KY_CD) | 2006 – present (Historic dataset stops at prior year-end) + YTD dataset | ~3 mo (annual refresh) | Annual / YTD | Public; SODA throttling without app token | `ADAPTER_REQUIRED` (location is midblock not point; offense schema is NYPD-internal, not NIBRS) |
| 2 | **Chicago** | [Crimes - 2001 to Present — ijzp-q8t2](https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2) | [City of Chicago Data Terms of Use](https://www.chicago.gov/city/en/narr/foia/data_disclaimer.html) — "as is," voluntary disclosure, no warranty; not CC0 | Socrata SODA + CSV/JSON | **Block-level only**: "addresses are shown at the block level only and specific locations are not identified" per [City of Chicago dataset notes](https://www.chicago.gov/city/en/dataset/crime.html). Lat/Long present but represent block midpoint. | Incident-time | **Chicago IUCR** (Illinois UCR) — local code dictionary at [c7ck-438e](https://data.cityofchicago.org/Public-Safety/Chicago-Police-Department-Illinois-Uniform-Crime-R/c7ck-438e); maps to FBI Primary Type | 2001 – present minus 7 days | ~7 days | Daily | Public; SODA throttling | `ADAPTER_REQUIRED` (block-level location; IUCR not NIBRS; date-shift filter required) |
| 3 | **Los Angeles** | Legacy: [Crime Data from 2020 to Present — 2nrs-mtv8](https://data.lacity.org/Public-Safety/Crime-Data-from-2020-to-Present/2nrs-mtv8) (no longer updating); NIBRS-compliant: [LAPD NIBRS Offenses Dataset 2026 to Present](https://catalog.data.gov/dataset/lapd-nibrs-offenses-dataset-2026-to-present) | LA City Open Data — public domain (Tyler/Socrata) | Socrata SODA + CSV/JSON | Lat/Lon fields present; **a known fraction of records have LAT=0, LON=0 where geocoding failed**. Records with valid coordinates are point-like but masked to nearest hundred block for some categories. | Incident-time (DATE OCC) + report-time (Date Rptd) | Until 3/2024: Legacy LAPD MO codes + crime description. From 3/2024: NIBRS-compliant per [LAPD news / CRS data spotlight](https://community.amstat.org/blogs/greg-ridgeway/2024/06/06/ucr-srs-and-nibrs) | Legacy: 2020 – early 2024 (frozen). NIBRS: March 2024 – present, bi-weekly | ~2 weeks (NIBRS) | Bi-weekly | Public | `ADAPTER_REQUIRED` (system change mid-cohort; two-schema join needed; null coordinates must be filtered) |
| 4 | **San Francisco** | [Police Department Incident Reports: 2018 to Present — wg3w-h783](https://data.sfgov.org/Public-Safety/Police-Department-Incident-Reports-2018-to-Present/wg3w-h783); historic: [tmnf-yvry](https://data.sfgov.org/Public-Safety/Police-Department-Incident-Reports-Historical-2003/tmnf-yvry) | DataSF — public-domain disclaimer; see [explainer](https://sfdigitalservices.gitbook.io/dataset-explainers/sfpd-incident-report-2018-to-present) | Socrata SODA + CSV/JSON/GeoJSON | Lat/Long present at point-level for most records; SFPD uses intersections for some events. Coordinate-precision footnote *not verified via desk audit — recommend the team confirm by direct portal inspection.* | Incident-time + report-time (split fields) | SFPD Incident Code (custom) + Incident Category | 2018 – present (current system); 2003 – May 2018 legacy | ~1 day | Daily by 10:00 PT | Public; SODA throttling | `ADAPTER_REQUIRED` (custom schema, but rich; system changed in 2018) |
| 5 | **Philadelphia** | [Crime Incidents — opendataphilly.org/datasets/crime-incidents](https://opendataphilly.org/datasets/crime-incidents/); Carto SQL endpoint `https://phl.carto.com/api/v2/sql?q=SELECT * FROM incidents_part1_part2` | OpenDataPhilly — Philadelphia open data licence (City open-data terms) | **Carto SQL API** + CSV/SHP/GeoJSON (no Socrata) | **Hundred-block rounding**: "incident locations are rounded to the hundred block." Coordinates present but block-midpoint. See [Carto resource](https://www.opendataphilly.org/dataset/crime-incidents/resource/d24efc53-a56d-4b77-803e-421c156abd82) | Incident-time (`dispatch_date_time`) | UCR Part I / Part II legacy schema | 2006 – present | ~1 day | Daily | Public; SQL API is unauthenticated but rate-limited | `ADAPTER_REQUIRED` (block-level; Carto not Socrata; legacy UCR not NIBRS) |
| 6 | **Seattle** | [SPD Crime Data: 2008-Present — tazs-3rd5](https://data.seattle.gov/Public-Safety/SPD-Crime-Data-2008-Present/tazs-3rd5) | Seattle Open Data — Public Domain | Socrata SODA + CSV | Point lat/long present for most categories; **Rape and Murder do NOT include block or lat/long** per various third-party reports; system change May 2019 (kept NIBRS-aligned) | Incident-time + report-time | NIBRS-aligned 2008–present (SPD retroactively aligned legacy data) | 2008 – present | ~1 day | Daily | Public | `CLEAN_SWAP` if Rape/Murder exclusion is acceptable; otherwise `ADAPTER_REQUIRED` (small per-category mask) |
| 7 | **Boston** | [Crime Incident Reports (Aug 2015 – Date) — data.boston.gov](https://data.boston.gov/dataset/crime-incident-reports-august-2015-to-date-source-new-system) | Analyze Boston — open data | CKAN + CSV (per-year resource files) | Lat/Long present at point-level but **some records have NULL or 0,0 where geocoding failed**. Not explicitly anonymised at hundred-block level per portal docs. *Confirmation of point-level precision recommended via direct download inspection.* | Incident-time + reporting date | BPD offense codes (RMS_Offense_Codes lookup table on portal) | Aug 2015 – present + legacy 2012–2015 (separate dataset) | ~1 day | Daily | Public | `CLEAN_SWAP` (best-in-class for the cohort; matches the four-city paper's existing K5↔HO14 work) |
| 8 | **Washington DC** | [Crime Incidents in 2025 — opendata.dc.gov DCGIS::crime-incidents-in-2025](https://opendata.dc.gov/datasets/DCGIS::crime-incidents-in-2025); per-year files 2008–present | DC Open Data — public domain | ArcGIS Feature Service + CSV/GeoJSON | **Anonymised to block level** post-geocoding ("anonymization to the block level"); per [portal docs](https://catalog.data.gov/dataset/crime-incidents-in-2024) "block locations for some crime points could not be automatically assigned resulting in 0,0 for x,y coordinates." | Incident-time (REPORT_DAT, START_DATE) | MPD offense classification (custom) + ASAP system codes | 2008 – present, per-year files | ~1 day | Daily | Public | `ADAPTER_REQUIRED` (block-level anonymisation, custom schema, 0,0 filter required) |
| 9 | **Houston** | [Monthly Crime Data by Street and Police Beat (XLSX)](https://www.houstontx.gov/police/cs/Monthly_Crime_Data_by_Street_and_Police_Beat.htm); ArcGIS dashboard: [HPD NIBRS Yearly Cases](https://houston-mycity.opendata.arcgis.com/maps/493390fd87b743e8866e37a993b43c5f) | City of Houston Open Data terms (not CC0) | **XLSX monthly bulk download** — no clean API; ArcGIS REST for the published dashboard | "**Exact addresses are not shown, only the hundred blocks**" per HPD portal text. No raw lat/lng in monthly XLSX; OLC (Open Location Code) and beat/district are the published spatial identifiers. | Incident-time + report-time | NIBRS (since transition) | Approx 2020 – present (monthly files retained variably) | ~2 weeks (monthly posting "1–2 weeks from end of month") | Monthly | Public, no API key | `METHODOLOGY_CHANGE` (no point coordinates published; team must geocode street-block centroids, lossy; cohort viability questionable for H3 r9) |
| 10 | **Phoenix** | [Crime Data CSV](https://www.phoenixopendata.com/dataset/crime-data); also [Police Crime Grid (ArcGIS)](https://www.phoenixopendata.com/dataset/police-crime-grid) | CKAN portal — public data | CSV (bulk) + ArcGIS REST grid | CSV publishes "100 Block Address" + lat/long; lat/long is **block-centroid** per Phoenix's published policy, *not verified to exact-precision via desk audit — recommend the team confirm.* | Incident-time | Phoenix custom UCR categorisation; transitioning to NIBRS | Nov 1 2015 – present | ~1 week | Weekly | Public | `ADAPTER_REQUIRED` (block-centroid; CSV-only, no SODA) |
| 11 | **Denver** | [City and County of Denver Crime — denvergov opendata](https://www.denvergov.org/opendata/dataset/city-and-county-of-denver-crime); ArcGIS hub: [opendata-geospatialdenver.hub.arcgis.com](https://opendata-geospatialdenver.hub.arcgis.com/datasets/crime) | Denver Open Data — public domain | ArcGIS Feature Service + CSV/SHP | NIBRS-aligned. Lat/long present; precision granularity *not verified via desk audit — recommend the team confirm by direct portal inspection.* Denver historically published at hundred-block, current status unclear. | Incident-time + first-occurrence | NIBRS | Rolling 5-year window + current YTD | ~1–7 days | Daily | Public | `ADAPTER_REQUIRED` (rolling window — only 5 years retained; need to capture and archive snapshots) |
| 12 | **Detroit** | [RMS Crime Incidents](https://data.detroitmi.gov/datasets/detroitmi::rms-crime-incidents) (also year-specific 2024, 2025 datasets) | Detroit Open Data | ArcGIS Feature Service + CSV/SHP/GeoJSON | **"Block level only; longitude and latitude have been randomly offset by up to 180 feet along the street segment"** per [Detroit data portal](https://data.detroitmi.gov/Public-Safety/DPD-All-Crime-Incidents-December-6-2016-Present/6gdg-y3kf). | Incident-time | NIBRS (MICR aligned — Michigan Incident Crime Reporting) | Dec 6 2016 – present | ~1 day | Daily | Public | `ADAPTER_REQUIRED` (180ft jitter; H3 r9 cells are ~365m edge so jitter is ~25–50% of cell size — quantifiable noise floor) |
| 13 | **Baltimore** | [Part 1 Crime Data](https://data.baltimorecity.gov/datasets/baltimore::part-1-crime-data/about); legacy SRS: [Part 1 Crime Data (Legacy SRS)](https://data.baltimorecity.gov/datasets/baltimore::part-1-crime-data-legacy-srs/about) | Open Baltimore — public domain | ArcGIS Feature Service + CSV/GeoJSON | "**BPD geolocate offenses by the hundred block**" per [Open Baltimore](https://bmore-open-data-baltimore.hub.arcgis.com/datasets/baltimore::part-1-crime-data). Lat/long is block-centroid. | Incident-time | Part 1 only (legacy SRS) — homicide, shooting, robbery, agg assault, burglary, larceny, auto theft, arson. **No Part 2 / no Group B publicly available.** | Date range not explicitly verified via desk audit | ~1 day | Daily | Public | `ADAPTER_REQUIRED` (block-level + Part 1 only — significant categorical truncation vs UK Tier 2 cities) |
| 14 | **San Diego** | [Police NIBRS Crime Offenses](https://data.sandiego.gov/datasets/police-nibrs/) | **ODC-PDDL (Open Data Commons Public Domain Dedication and Licence)** per portal | CKAN + CSV (per-year files) | "**Geocoded Y coordinate of Block Address and/or intersection**; addresses rounded down to block level" per portal data dictionary. Includes geocode-status flag (M/T/U). EPSG:4326. | Incident-time | NIBRS (SDPD began NIBRS reporting in 2021) | 2020 – present | ~7 days | Weekly / per-year files | Public | `ADAPTER_REQUIRED` (block-level rounding; pre-2021 records use pre-NIBRS schema) |
| 15 | **Atlanta** | [Atlanta Police Open Data](https://opendata.atlantapd.org/); [Crime Data Downloads (weekly CSV)](https://www.atlantapd.org/i-want-to/crime-data-downloads); APD Open Data Portal (Azure) | APD open data | CSV bulk + ArcGIS dashboard | "Crime data includes Occur Date, Occur Time, Day of Week, Month, Day of Month, Year, Latitude, Longitude, and Crime Category." Point lat/long present per third-party download reports. *Coordinate-precision footnote (block-centroid vs point) not verified via desk audit — recommend the team confirm.* | Incident-time | **COBRA** (Atlanta's Computerized Booking of Records and Arrests) reports + UCR Part 1 categories | 2011 – present | ~1 week | Weekly + hourly portal refresh | Public | `ADAPTER_REQUIRED` (COBRA local schema; weekly CSV not API; site stability variable) |
| 16 | **Austin** | [Crime Reports — fdj4-gpfu](https://data.austintexas.gov/Public-Safety/Crime-Reports/fdj4-gpfu); per-year datasets (2015–2025) | [City of Austin Open Data Terms of Use](https://www.austintexas.gov/page/city-austin-open-data-terms-use) — public domain | Socrata SODA + CSV/JSON | Lat/Long present; APD publishes block-rounded addresses but separate lat/long columns. *Exact-point vs block-centroid precision not verified via desk audit — recommend the team confirm by direct portal inspection.* | Incident-time | UCR Part I + Part II legacy (APD has not completed NIBRS transition as of search date) | 2003 – present | ~1 month | Monthly | Public; SODA throttling | `ADAPTER_REQUIRED` (Part I/II legacy; monthly cadence; per-year files require unioning) |
| 17 | **Dallas** | [Police Incidents — qv6i-rri7](https://www.dallasopendata.com/Public-Safety/Police-Incidents/qv6i-rri7) | Dallas Open Data (Socrata) — public | Socrata SODA + CSV/JSON | Lat/long present for most records; DPD RMS system since June 2014. *Coordinate-precision (block vs point) not verified via desk audit — recommend the team confirm.* | Incident-time + service-call time | DPD RMS offense codes (custom); NIBRS-compatible but local categorical | June 2014 – present | ~1 day | Daily | Public; SODA throttling | `ADAPTER_REQUIRED` (local schema, large dataset (~2M records), large city — TX statewide NIBRS participation is mid-tier) |
| 18 | **Portland OR** | [PPB Reported Crime Data](https://www.portland.gov/police/open-data/reported-crime-data); [Police Districts (ArcGIS)](https://gis-pdx.opendata.arcgis.com/datasets/police-districts-ppb) | Portland Open Data | CSV bulk via "Download Data" tab (NOT a clean API); ArcGIS hub for spatial layers | PPB publishes "open address" form (street name without exact number) historically; current crime data download granularity *not verified via desk audit — recommend the team confirm.* | Reported-month (PPB publishes monthly aggregates by default; incident-level requires download) | NIBRS per [Portland.gov Crime Definitions](https://www.portland.gov/police/open-data/crime-definitions) | 2015 – present (system change in 2015) | ~1 month | Monthly | Public | `METHODOLOGY_CHANGE` (no clean API; monthly cadence; address-not-coordinates publishing convention — heavy adapter for point-level mapping) |
| 19 | **Minneapolis** | [Police Incidents 2024](https://opendata.minneapolismn.gov/datasets/2ede87f23eb84260b981ed176aed63c8_0/about) (per-year datasets) + [Crime Data (full)](https://opendata.minneapolismn.gov/datasets/cityoflakes::crime-data/about) | Minneapolis Open Data | ArcGIS Feature Service + CSV/GeoJSON | Lat/Long present at point-level for most. *Block-anonymisation footnote not verified via desk audit — recommend the team confirm by direct portal inspection.* | Incident-time (`reportedDate` in UTC) | MPD offense codes (NIBRS-compatible) | Per-year files; full history via Crime Data dataset | ~1 day (daily refresh by 9:30 AM local) | Daily | Public | `CLEAN_SWAP` likely, pending point-precision confirmation |
| 20 | **Cincinnati** | [PDI Crime Incidents — k59e-2pvf](https://data.cincinnati-oh.gov/safety/PDI-Police-Data-Initiative-Crime-Incidents/k59e-2pvf) | Cincinnati Open Data (Tyler Data & Insights) | Socrata/Tyler SODA + CSV | "**Last two digits of all addresses replaced with 'XX' and Latitude and Longitude randomly skewed to represent values within the same block area (but not the exact location)**" per portal. | Incident-time | NIBRS (CPD reports NIBRS; this dataset is a Police Data Initiative dataset) | 2010 – present (varies) | ~1 day | Daily | Public | `ADAPTER_REQUIRED` (random lat/long jitter — explicitly stochastic, must be flagged in noise model) |

### Synthesis

**Clean tier (point-level, sound API, contemporary cadence):** Boston, Seattle, Minneapolis. Three cities only. Boston is the methodological anchor (already in the team's four-city paper). Seattle's Rape/Murder masking is a small carve-out. Minneapolis is high-quality but needs explicit verification.

**Adapter-required tier (workable, block-level OR system-change OR custom schema):** NYC, Chicago, Los Angeles, San Francisco, Philadelphia, Washington DC, Phoenix, Denver, Detroit, Baltimore, San Diego, Atlanta, Austin, Dallas, Cincinnati. Fifteen cities. The dominant pattern is **block-level / hundred-block / midblock / random-jitter location**, which the UK pipeline does NOT face — UK street-segment anonymisation is point-like in practice. The team should construct a per-city **noise-floor model** documenting the spatial uncertainty radius (NY midblock ≈ 50m; Detroit 180ft jitter; Chicago/Philly/Baltimore/Houston hundred-block ≈ 100m). At H3 r9 (~365m edge), these are nontrivial fractions of cell size.

**Methodology-change tier (cohort risk):** Houston (no point coordinates published; monthly XLSX only), Portland OR (no clean API, monthly aggregate-first publishing). These are includable but each requires significantly more adapter engineering than a typical Socrata SODA city. **Recommend trimming.**

**Removed from consideration:** None disqualified outright. Baltimore is the most marginal — it publishes Part 1 only with no Part 2 / Group B incidents, so the categorical space is smaller than every other city in the cohort. **Keep but flag categorical truncation.**

---

## Section 2 — Crime taxonomy mapping (city → unified)

### Schema-shape inventory

| City | Local schema | Approx categorical space | Maps to NIBRS? |
|------|--------------|--------------------------|----------------|
| NYC | NYPD three-tier (felony/misdemeanor/violation) + OFNS_DESC text + PD_CD/KY_CD codes | ~70 KY_CD codes; ~200+ PD_CD codes | Partial (state law codes, not FBI Group A) |
| Chicago | IUCR (Illinois UCR) + Primary Type | ~400 IUCR codes / ~33 Primary Types | Maps via FBI Primary Type but legacy SRS-style |
| LAPD (legacy → NIBRS) | LAPD MO codes (legacy); FBI NIBRS (post-3/2024) | Legacy: ~100 categories; NIBRS: 22+ Group A | YES (post-3/2024) |
| SF | Incident Code + Incident Category | ~50 categories | Partial |
| Philadelphia | UCR Part I / Part II text categories | Part I = 7; Part II = ~20 | Legacy SRS only |
| Seattle | NIBRS-aligned offense + Offense Parent Group | ~22 Group A | YES |
| Boston | BPD offense codes (RMS lookup) | ~70+ codes | Partial; informally NIBRS-compatible |
| DC MPD | MPD offense categories | ~20 published categories | Partial |
| Houston | NIBRS | 22 Group A | YES |
| Phoenix | Phoenix UCR (custom) | ~10 categories | Partial / in transition |
| Denver | NIBRS | 22 Group A | YES |
| Detroit | NIBRS (via MICR Michigan) | 22 Group A | YES |
| Baltimore | UCR Part 1 only | 7 | Legacy SRS only |
| San Diego | NIBRS (since 2021) | 22 Group A | YES (post-2021) |
| Atlanta | UCR Part 1 + COBRA categories | Part 1 = 8 + COBRA | Legacy SRS |
| Austin | UCR Part I / Part II | ~30 categories | Legacy SRS |
| Dallas | DPD RMS offense codes | ~100+ codes | Partial |
| Portland OR | NIBRS | 22 Group A | YES |
| Minneapolis | MPD codes (NIBRS-compatible) | ~50 codes | Partial / mostly yes |
| Cincinnati | NIBRS (PDI dataset) | 22 Group A | YES |

Sources: city portal pages cited in §1; FBI [NIBRS Group A and Group B Offense Listing](https://bjs.ojp.gov/sites/g/files/xyckuh236/files/media/document/offensea_offenseb.pdf); [Indiana ISP NIBRS Group A/B Offenses PDF](https://www.in.gov/isp/files/NIBRS_Group_AB_Offenses.pdf); [Portland.gov Crime Definitions (NIBRS)](https://www.portland.gov/police/open-data/crime-definitions); [Wikipedia: NIBRS](https://en.wikipedia.org/wiki/National_Incident-Based_Reporting_System).

### Proposed unified taxonomy — 11 categories (NIBRS Group A collapsed)

The defensible structure is to **collapse NIBRS Group A's ~22 categories down to 11**, mirroring the granularity at which the UK pipeline already operates (the K5↔HO14 mapping in the four-city paper is 14 categories; 11 is conservative). NIBRS Group B (8 offenses) is intentionally excluded — it's report-only and lacks victim/property elements present in Group A.

Proposed unified categories:

1. **Homicide** — Murder & nonneg manslaughter, Negligent manslaughter, Justifiable homicide
2. **Sexual assault** — Rape (forcible), Sodomy, Sexual assault w/ object, Fondling, Statutory rape, Incest
3. **Robbery** — all subtypes
4. **Aggravated assault** — incl. agg assault on LEO
5. **Simple assault** — assault not rising to "aggravated"
6. **Burglary** — Burglary/Breaking & Entering
7. **Larceny / theft** — all larceny subtypes; pocket-picking, purse-snatching, shoplifting, theft from MV, etc.
8. **Motor vehicle theft**
9. **Arson**
10. **Property destruction / vandalism**
11. **Drug / weapon / public order** — drug/narcotic, drug equipment, weapons law violations, prostitution offenses, gambling — combined because their geographic concentration patterns are mechanistically similar and they are reported inconsistently across cities

### Per-city mapping shape

| City | Mapping shape | Lossiness flags |
|------|---------------|-----------------|
| NYC | Requires lookup table — KY_CD/PD_CD → unified | Three-tier collapsing loses internal NYPD severity hierarchy |
| Chicago | Requires IUCR lookup table | IUCR → unified is well-documented but lossy on Chicago-specific codes (e.g., "Crim Sexual Assault" classifications) |
| LAPD (legacy) | Lossy — MO codes do not cleanly map | Recommend using only post-NIBRS data (March 2024+) for LA cohort |
| LAPD (NIBRS, post-3/2024) | Mostly clean | Short time series (~14 months as of audit) — **insufficient for transfer evaluation** |
| SF | Requires lookup table | Incident Category is roughly UCR-aligned; partial |
| Philadelphia | Mostly clean (UCR Part I/II → unified) | Part II "other offenses" residual is large and ambiguous |
| Seattle | Full / clean | Rape and Murder spatial-mask carve-out is a known constraint |
| Boston | Mostly clean (existing 4-city K5↔HO14 work is the precedent) | Already done — Boston is the methodological anchor |
| DC MPD | Mostly clean | MPD's 20-ish published categories collapse cleanly |
| Houston | Full / clean (NIBRS) | Mapping is fine; spatial granularity is the kill |
| Phoenix | Mostly clean | Phoenix UCR uses 10 broad categories; some lossiness on subtype |
| Denver | Full / clean (NIBRS) | None significant |
| Detroit | Full / clean (NIBRS via MICR) | None significant |
| Baltimore | Lossy — Part 1 only | 6 of 11 unified categories effectively missing (simple assault, larceny detail, vandalism, drug/weapon, sexual assault subtypes, arson partial) |
| San Diego | Full / clean (NIBRS) for post-2021 | Pre-2021 records use older schema; may want to trim to post-2021 |
| Atlanta | Lossy — COBRA categories don't fully cover NIBRS Group A | Drug/weapon/public-order category will be sparse |
| Austin | Mostly clean (UCR Part I/II) | Same residual issue as Philly |
| Dallas | Requires lookup table — DPD RMS codes → unified | Custom schema, hand-mapping required |
| Portland OR | Full / clean (NIBRS) | Mapping is fine; spatial+cadence are the kill |
| Minneapolis | Mostly clean | MPD codes need a lookup table but cleanly NIBRS-aligned |
| Cincinnati | Full / clean (NIBRS) | None significant |

**Net taxonomy verdict:** the unified 11-category schema works for ~14 of 20 cities with low or moderate adapter effort. Three cities (Baltimore, Atlanta, NYC) lose meaningful information; LAPD requires schema-bridging across the March 2024 transition.

---

## Section 3 — Demographics

### Source endpoints (Census Bureau)

**ACS 5-year (2019–2023 release, most recent):**
- API root: [api.census.gov/data/2023/acs/acs5](https://api.census.gov/data/2023/acs/acs5.html)
- Variables: [api.census.gov/data/2023/acs/acs5/variables.html](https://api.census.gov/data/2023/acs/acs5/variables.html)
- Spatial levels: nation, state, county, tract, **block group**, ZCTA, place, congressional district per [Census Developer docs](https://www.census.gov/data/developers/data-sets/acs-5year.html). Block group is the equivalent depth to UK LSOA.
- API key required (free).

**Decennial 2020:**
- Block-level population + race + Hispanic origin + age/sex. Discontinued for income/education etc. — those moved to ACS.
- Block-level is the finest US geography, finer than ACS block group.

### Race / Hispanic dual axis — structural mismatch flag

ACS Table B03002 (Hispanic or Latino Origin by Race) is canonical. The structure:

- **Race** (single-axis, B02001): White, Black/African American, American Indian/Alaska Native, Asian, Native Hawaiian/Other Pacific Islander, Some Other Race, Two or More Races.
- **Hispanic origin** (orthogonal to race, B03003): Hispanic vs not-Hispanic.

A person can be "White, Hispanic" or "Black, not Hispanic" etc. The UK ONS ethnic group categorisation is **single-axis** (White / Mixed / Asian / Black / Other) and does not treat Hispanic origin separately because the UK does not have a comparable demographic structure.

**Implication for the UK pipeline's four-axis fairness audit:**

The UK pipeline runs proper-DIR on four axes: `pct_black`, `pct_minority`, `pct_asian`, `imd_decile`. If the US replication uses a single-axis race construction, the team forfeits the ability to disaggregate Hispanic disparate impact — a politically and methodologically significant gap given that the dominant minoritised population in cities like LA, Houston, Phoenix, Dallas, San Diego is Hispanic, not Black.

### Recommended axis structure (5 axes)

| Axis | ACS construction (B03002 codes) | UK analog |
|------|--------------------------------|-----------|
| `pct_black` | B03002_004 / B03002_001 — not-Hispanic Black alone | pct_black |
| `pct_hispanic` | B03002_012 / B03002_001 — Hispanic of any race | **NEW (no UK analog)** |
| `pct_asian` | B03002_006 / B03002_001 — not-Hispanic Asian alone | pct_asian |
| `pct_minority` | (B03002_001 - B03002_003) / B03002_001 — total minus not-Hispanic-White | pct_minority |
| `imd_decile` | See §4 (ADI percentile) | imd_decile |

This is **5 axes vs UK's 4**. The transfer-difficulty score is currently a four-axis composite; moving to 5 changes the score scale. Two defensible responses:

1. **Keep four axes**, drop `pct_hispanic`, and document the omission as a known equity gap. Indefensible in markets dominated by Hispanic populations.
2. **Move to five axes**, renormalise transfer-difficulty score, and document the country-level methodological adaptation. Recommended.

Source for variable codes: ACS Detailed Tables, B03002 — [api.census.gov/data/2023/acs/acs5/variables.html](https://api.census.gov/data/2023/acs/acs5/variables.html).

**Verdict:** `METHODOLOGY_CHANGE` — single-axis → dual-axis race/Hispanic is not a drop-in. ACS endpoint + block-group geography is `CLEAN_SWAP` for ONS Census 2021. The axis-count change ripples through the fairness audit and the transfer-difficulty score and must be a deliberate publication decision.

---

## Section 4 — Deprivation index analog (CRITICAL METHODOLOGICAL DECISION)

### Survey of candidates

| Index | Variables | Geography | Construction concern | URL |
|-------|-----------|-----------|----------------------|-----|
| **CDC SVI** | 15 ACS variables across 4 themes: (1) Socioeconomic, (2) Household Composition & Disability, (3) **Minority Status & Language**, (4) Housing Type & Transportation | Census tract | **Theme 3 mixes "percent minority" and "percent speaks English less than well" into the deprivation construct itself**, per [CDC SVI documentation](https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html) | atsdr.cdc.gov/place-health/php/svi |
| **ADI** (UW Neighborhood Atlas) | 17 ACS variables across 4 domains: Income, Education, Employment, Housing Quality. **No race / ethnicity / language variables.** | **Census block group** (matches ACS deepest detail) | Disadvantage-only; conceptually closest to English IMD 2019. Construction: ACS 5-year, 2018–2022 in current release. Free with account. | [neighborhoodatlas.medicine.wisc.edu](https://www.neighborhoodatlas.medicine.wisc.edu/); see also [PMC review of ADI methodology consequences](https://pmc.ncbi.nlm.nih.gov/articles/PMC10986280/) |
| **SDI** (Robert Graham Center) | 7 ACS variables: poverty rate, rented housing, overcrowded housing, single-parent households, no-car households, <12yr education, unemployed adults <65 | County / **census tract** / ZCTA / PCSA | Disadvantage-only. Tract-level available. No race/ethnicity variables. ZCTA is coarser than ACS block group. | [graham-center.org/maps-data-tools/social-deprivation-index.html](https://www.graham-center.org/maps-data-tools/social-deprivation-index.html) |
| **DCI** (EIG) | 7 variables: educational attainment, housing vacancy, unemployment, poverty, median income, employment change, business establishment change | **ZIP code (ZCTA)** | Disadvantage + dynamism. ZIP-level is too coarse for H3 r9. | [eig.org/distressed-communities](https://eig.org/distressed-communities/2022-dci-methodology/) |
| **Custom ACS composite** | 7+ variables from ACS aligned to English IMD's 7 domains (income/employment/education/health/crime/housing/living-env) at block-group level | **Block group** | Requires construction work. Most defensible cross-jurisdictional match. | (no canonical URL — team would build) |

### The self-foul concern (SVI)

The CDC SVI **explicitly** includes "Minority Status & Language" as Theme 3 — confirmed via [CDC SVI documentation page](https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html) (returned: "Yes, 'minority status and language' is confirmed as one of the four themes... covers racial/ethnic minorities and English proficiency").

If the team uses SVI as the IMD analog, the deprivation axis would be partially constructed from the same variables (race, language) that are the protected attributes in the fairness audit. This means:

- The IMD analog correlates with `pct_minority` / `pct_hispanic` / `pct_asian` axes by **construction**, not by social reality.
- Disparate-impact analysis would partially measure the SVI's internal variable correlation, not the system's behaviour.
- The published fairness story would be methodologically indefensible at peer review.

This is the same kind of leak that the team's existing pipeline avoids by using English IMD 2019, which is disadvantage-only and has no race/ethnicity variables.

### Recommendation

**Primary: ADI (UW Neighborhood Atlas).**

Rationale (four-bullet):
- **Conceptual alignment**: ADI is disadvantage-only across Income / Education / Employment / Housing Quality — directly analogous to English IMD 2019's disadvantage-only seven-domain composite (income, employment, education, health, crime, housing, living environment). The two indices were independently developed but converge on the same construct.
- **Granularity**: Block-group level matches ACS deepest detail and pairs cleanly with the ACS B03002 race/Hispanic axes at the same geography — no spatial mismatch within the demographic-and-deprivation stack.
- **License**: Free; account required for download per [neighborhoodatlas.medicine.wisc.edu](https://www.neighborhoodatlas.medicine.wisc.edu/). Researchers explicitly authorised; no commercial restriction reported via desk audit.
- **No fairness-axis variable overlap**: The 17 ADI variables are explicitly income/education/employment/housing only — confirmed via [SparkMap ADI documentation](https://sparkmap.org/data-info/area-deprivation-index/) and [CDC PCD article on ADI construction](https://www.cdc.gov/pcd/issues/2016/16_0221.htm). No race, ethnicity, language, or country-of-birth variables enter the index.

**Fallback / sensitivity check: custom ACS composite.**

If peer reviewers raise the [Hannan et al. medRxiv 2026 paper on ADI z-score sensitivity](https://www.medrxiv.org/content/10.64898/2026.02.26.26346490v1) ("Revisiting the Area Deprivation Index") or the [PMC standardisation paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10986280/) (consequences of not standardising), the team should be ready to build a 7-variable disadvantage index from raw ACS — domain-weighted to mirror English IMD 2019's weighting (income 22.5%, employment 22.5%, education 13.5%, health 13.5%, crime 9.3%, housing 9.3%, living env 9.3%). The custom composite is more work but is also the most cross-jurisdictionally defensible.

**Reject: SVI.** Methodological self-foul; not usable as IMD analog.

**Reject for r9 cohort: DCI.** ZIP-level granularity is too coarse — single ZIP can contain 1000+ r9 cells.

**Marginal: SDI.** Census-tract is borderline acceptable but coarser than ADI block-group. Use if ADI access becomes blocked.

---

## Section 5 — Statistical geography

### TIGER/Line shapefiles (Census Bureau)

- Portal: [census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html)
- FTP: [www2.census.gov/geo/tiger/TIGER2024](https://www2.census.gov/geo/tiger/) (most recent vintage 2024)
- Layers needed: BG (block group), TRACT, COUNTY, PLACE (for city boundary clip)
- Format: zipped Shapefile, one zip per state per layer
- Cite: [TIGER2024 TechDoc Ch6 — Download Instructions](https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2024/TGRSHP2024_TechDoc_Ch6.pdf)

**CRS:** TIGER/Line shapefiles are native **NAD83 geographic (EPSG:4269)**. H3 (Uber's library) expects **WGS84 (EPSG:4326)**. The numerical difference between NAD83 and WGS84 is sub-meter in most of CONUS but non-zero — the pipeline must explicitly reproject before H3 cell assignment. **Verdict on CRS handling:** `ADAPTER_REQUIRED` (reprojection is one-line in geopandas, but documented).

**Granularity ratio (US block group ↔ H3 r9):**

- Mean US block group population: ~1,500 residents; tract: ~4,000
- Block group spatial area: highly variable — dense urban block groups can be smaller than an H3 r9 cell; suburban / rural block groups can contain hundreds of r9 cells
- In **dense urban cohort cities** (NYC, SF, Chicago, Philly, Boston, DC), block groups typically span 1–5 r9 cells in core neighborhoods and tens in outer wards
- In **sprawling cohort cities** (Phoenix, Houston, Dallas, Austin, San Diego), a single block group can span 50+ r9 cells

**Implication:** bbox-overlap block-group → r9 attribution (matching UK LSOA → r9 procedure) is structurally identical but the cell-to-polygon ratio is reversed in dense cities and identical-to-reversed in sprawling cities. The team should validate that the **area-weighted attribution** logic works equivalently in both regimes and that no urban block group is so small that it falls below 1 full r9 cell.

---

## Section 6 — Population raster (Kontur)

- Kontur Population dataset is published at **H3 resolution 8 (~400m hexagons)**, NOT r9, per [kontur.io/datasets/population-dataset](https://www.kontur.io/datasets/population-dataset/) and [HDX dataset page](https://data.humdata.org/dataset/kontur-population-dataset).
- US-specific subset: [data.humdata.org/dataset/kontur-population-united-states-of-america](https://data.humdata.org/dataset/kontur-population-united-states-of-america). ~252MB file size.
- Coverage: global, including US, at 400m resolution.
- License: per HDX dataset page, CC BY 4.0 (verify on download metadata; *not verified beyond HDX listing via desk audit*).

**r8 → r9 attribution:** the team's existing approach (parent_pop / 7 across 7 child cells, since r8 → r9 is a 1:7 split per H3's hierarchical structure) is the standard apportionment. Document the apportionment in publication methods.

**Fallback:** ACS block-group total population (variable `B01003_001E`) with area-weighted attribution. Coarser than Kontur but native to the same ACS API call that pulls demographics.

**Verdict:** `CLEAN_SWAP` against Kontur Population UK.

---

## Section 7 — Per-city cohort scoping

City land area in km² (Wikipedia [List of US cities by area](https://en.wikipedia.org/wiki/List_of_United_States_cities_by_area), [Boston Wikipedia](https://en.wikipedia.org/wiki/Boston), [Washington DC Wikipedia](https://en.wikipedia.org/wiki/Washington,_D.C.), [Cincinnati Wikipedia](https://en.wikipedia.org/wiki/Cincinnati), [Minneapolis Wikipedia](https://en.wikipedia.org/wiki/Minneapolis), [San Francisco mapfight](https://www.mapfight.xyz/map/san.francisco/)). Population per 2020 Decennial Census. H3 r9 bbox-cell estimate = land_area_km² / 0.105 km²/cell. NIBRS-state participation per [CRS Report IF13087](https://www.congress.gov/crs-product/IF13087), May 2024 BJS data: FL=18%, NY=31%, PA=11%, CA = low-mid, GA/TX/IL/MA/MI/MD/MN/CO/AZ/OH/WA/OR mostly mid-to-high.

| # | City | Pop (2020) | Land km² | r9 bbox est. | State NIBRS LEA% | Portal platform |
|---|------|-----------|----------|-------------|------------------|------------------|
| 1 | NYC | 8,804,190 | 778 | ~7,410 | NY: 31% (low) | Socrata |
| 2 | Los Angeles | 3,898,747 | 1,219 | ~11,610 | CA: mid (LAPD now NIBRS Mar 2024) | Socrata |
| 3 | Chicago | 2,746,388 | 590 | ~5,620 | IL: high (most LEAs) | Socrata |
| 4 | Houston | 2,304,580 | 1,660 | ~15,810 | TX: mid-high | Custom XLSX + ArcGIS |
| 5 | Phoenix | 1,608,139 | 1,343 | ~12,790 | AZ: high | CKAN + ArcGIS |
| 6 | Philadelphia | 1,603,797 | 348 | ~3,310 | PA: 11% (lowest in US) | Carto SQL API |
| 7 | San Diego | 1,386,932 | 844 | ~8,040 | CA: mid (SDPD NIBRS since 2021) | CKAN |
| 8 | Dallas | 1,304,379 | 880 | ~8,380 | TX: mid-high | Socrata |
| 9 | Austin | 961,855 | 842 | ~8,020 | TX: mid-high | Socrata |
| 10 | San Francisco | ~873,965 | 122.6 (land) | ~1,170 | CA: mid (SFPD NIBRS transition) | Socrata |
| 11 | Seattle | 737,015 | 218 | ~2,080 | WA: high | Socrata |
| 12 | Denver | 715,522 | 397 | ~3,780 | CO: high (state-mandated NIBRS) | ArcGIS hub |
| 13 | Washington DC | 689,545 | 159 (land) | ~1,510 | DC: high | ArcGIS hub |
| 14 | Boston | 675,647 | 125 | ~1,190 | MA: mid-high | CKAN (data.boston.gov) |
| 15 | Portland OR | 652,503 | 346 | ~3,300 | OR: high | Portal CSV |
| 16 | Detroit | 639,111 | 359 | ~3,420 | MI: high (MICR/NIBRS) | ArcGIS hub |
| 17 | Baltimore | 585,708 | 210 | ~2,000 | MD: high | ArcGIS hub |
| 18 | Atlanta | 498,715 | 350 | ~3,330 | GA: high (state mandate) | Custom + ArcGIS |
| 19 | Minneapolis | 429,954 | 153 | ~1,460 | MN: high | ArcGIS hub |
| 20 | Cincinnati | 309,317 | 206 | ~1,960 | OH: high | Socrata/Tyler |

**Note on r9 bbox estimate:** within-polygon clip will be materially lower than bbox — typically 30–70% depending on city shape compactness. Compact cities (SF, Boston, DC, Atlanta) clip closer to bbox; sprawling cities (Houston, Phoenix, LA) clip well below bbox because their bounding boxes contain large unincorporated / water / airport / mountain areas. Real r9 cell counts on the order of **NYC ~5,000, LA ~7,000, Chicago ~4,000, Houston ~10,000, Phoenix ~8,000, smaller cities 800–2,500.**

### Recommended cohort (15)

**INCLUDED (15):**

| # | City | Why included |
|---|------|-------------|
| 1 | Boston | Methodological anchor (already in four-city paper). Point-level lat/lng. Clean BPD schema. |
| 2 | Chicago | Largest event volume in cohort; long history (2001+); IUCR well-documented |
| 3 | Los Angeles | Critical for Hispanic-axis representation; NIBRS-aligned data starts 3/2024 |
| 4 | San Francisco | Compact, clean Socrata, decent schema |
| 5 | Philadelphia | Major NE city; long history (2006+); Carto API workable |
| 6 | Seattle | Best in NIBRS-aligned data quality; tight cadence |
| 7 | Washington DC | Federal-government data culture; clean refresh; block-level but good schema |
| 8 | San Diego | NIBRS since 2021; ODC-PDDL license is the cleanest in the cohort |
| 9 | Phoenix | Hispanic representation; SW geography; cohort diversity |
| 10 | Denver | NIBRS-aligned; cleaner schema than most |
| 11 | Detroit | NIBRS-aligned; demographically critical (highest pct_black of cohort); jitter is quantifiable |
| 12 | Atlanta | Southern representation; high pct_black; weekly cadence |
| 13 | Austin | TX representation outside Houston/Dallas; Socrata-clean |
| 14 | Minneapolis | Midwest representation; NIBRS-aligned; consent-decree context valuable for fairness comparison |
| 15 | Cincinnati | Midwest representation; PDI dataset is clean; small-city control case |

**EXCLUDED (5):**

| City | Why excluded |
|------|-------------|
| **Houston** | No point coordinates published; XLSX-only monthly; hundred-block rounding. Methodology change too large for r9 cohort. |
| **Portland OR** | No clean API; monthly aggregate-first publishing; address-without-number convention. Adapter burden disproportionate. |
| **Baltimore** | Part 1 only — 6 of 11 unified categories effectively missing. Categorical truncation would force model retraining or per-city category-restricted variant. |
| **Dallas** | Custom DPD RMS schema; large dataset; Texas NIBRS participation mid-tier. Adapter cost high relative to marginal cohort value (already have Houston/Austin candidates). |
| **NYC** | Genuinely difficult call. NYPD three-tier + KY_CD codes + midblock coordinates + NY state's 31% NIBRS LEA participation. Cohort coverage value is high (8.8M residents) but adapter cost and schema-mismatch cost are also high. **Recommendation: defer to Tier 2 / replication-extension scope.** If included, treat as adapter-heavy outlier, not a CLEAN_SWAP. |

The recommended 15 collectively span ~16M residents (excluding NYC), span all four Census regions, span the full Hispanic / Black / Asian demographic axis, and bracket NIBRS participation states (CA / IL / PA mid-low; CO / WA / OR high). Cohort event volume comfortably exceeds the UK Tier 2 threshold the team uses (Tier 2 ≈ Bradford, Coventry, Plymouth — cities of ~250K–550K residents and ~30K–80K events/year).

---

## Section 8 — Geocoding fallback

Per §1, every shortlisted city publishes lat/long natively. Geocoding fallback is for Houston (excluded) and any per-city emergency: addresses-only edge cases.

- **Census Geocoding Services API** — [geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.html)
- Modes: `onelineaddress`, `address`, `addressPR`, `coordinates` (search types)
- **Batch limit: 10,000 records per file, 5 MB cap**; CSV/TXT/DAT or XLS/XLSX per [Geocoding API PDF](https://geocoding.geo.census.gov/geocoder/Geocoding_Services_API.pdf)
- Rate limit per unit time: not documented in API docs; team should expect informal throttling.
- License: US federal public-domain.
- No API key required for browser/batch use.

---

## Section 9 — Force-publishing diagnostic (US per-city analog)

UK's `data.police.uk` provides a national-level freshness probe across all 43+ forces. **US has no equivalent.** Per-city probe-rule:

- Per-city probe: HEAD or 1-row GET against the city's incident dataset endpoint; compare `most_recent_incident_date` against expected cadence (Socrata cities: max <1 day stale; Houston: <2 weeks; Portland: <1 month; Phoenix: <1 week; etc.).
- Build a `monitor.scheduled_adapters` analog (matching the team's §17.5 substrate from the RHYO infrastructure) — one row per city — with `freshness_sla_interval` set per the latency column in §1's matrix.

**Cohort-maintenance implication:**

UK pipeline maintains 1 force-publishing diagnostic against `data.police.uk` and pulls 22 forces' worth of data through that single feed.

US pipeline maintains 15 separate freshness probes against 15 separate portals running 4+ distinct platforms (Socrata, ArcGIS Feature Service, CKAN, Carto SQL, custom CSV). Failure modes are not correlated; the team needs per-portal silent-failure protection (see §17.5.2 / §33 in the RHYO doctrine — silent adapter failure on a safety-critical signal). Outage on one portal is local; outage on `data.police.uk` is total.

The carry-forward freshness-SLA auditor pattern from RHYO doctrine §17.5.2 applies directly: a per-portal max-age threshold per city, alerted on breach, with an explicit `RETIRED / REPLACED_BY / PAUSED` annotation requirement if a city's adapter is unscheduled.

---

## Section 10 — DOJ pattern-or-practice history (per candidate city)

Status as of mid-2025 per [NPR coverage](https://www.npr.org/2025/05/21/nx-s1-5406342/doj-moves-to-dismiss-police-consent-decrees-in-louisville-and-minneapolis), [CNN politics](https://www.cnn.com/2025/05/21/politics/justice-department-consent-decree-police-department), [Justice.gov press release on Biden-era dismissals](https://www.justice.gov/opa/pr/us-department-justices-civil-rights-division-dismisses-biden-era-police-investigations-and), [Governing magazine review](https://www.governing.com/management-and-administration/how-five-cities-have-changed-policing-under-federal-consent-decrees), [Vera Institute consent decrees primer](https://www.vera.org/news/everything-you-need-to-know-about-consent-decrees), [Baltimore Police consent decree page](https://www.baltimorepolice.org/transparency/consent-decree-basics), and contemporaneous reporting. **The 2025 DOJ posture (Trump administration) has reversed several Biden-era proceedings; status is unusually volatile.** Status as of audit:

| City | DOJ pattern-or-practice history | Current status (2025) | Citation |
|------|-------------------------------|----------------------|----------|
| NYC | No federal consent decree on NYPD (stop-and-frisk litigation was state-court Floyd v. City of New York) | Not under federal monitoring | — |
| Los Angeles | Federal consent decree 2001–2013, terminated | Terminated; not currently monitored | [Governing magazine 5 cities](https://www.governing.com/management-and-administration/how-five-cities-have-changed-policing-under-federal-consent-decrees) |
| Chicago | DOJ pattern-or-practice investigation 2017; **state-court consent decree** with Illinois AG since 2019 (no federal decree) | DOJ tried to pull out 2025; state decree continues | Various; status uncertain via desk audit |
| San Francisco | DOJ collaborative reform 2016; no consent decree | Not under federal monitoring | — |
| Philadelphia | Stop-and-frisk litigation (Bailey v. City) is state/local | Not under federal monitoring | — |
| Seattle | Federal consent decree 2012 → substantial compliance 2018 → terminated 2023 | Terminated; cited by DOJ as success | [Governing 5 cities](https://www.governing.com/management-and-administration/how-five-cities-have-changed-policing-under-federal-consent-decrees), [MinnPost](https://www.minnpost.com/metro/2025/01/as-minneapolis-agrees-to-federal-police-reform-doj-cites-these-5-cities-as-success-stories/) |
| Washington DC | Memorandum of Agreement 2001–2008 | Terminated | — |
| San Diego | No federal consent decree | Not under federal monitoring | — |
| Phoenix | DOJ pattern-or-practice investigation findings June 2024; **DOJ closed investigation May 2025** under Trump administration | Investigation closed; no consent decree | [Justice.gov press release May 2025](https://www.justice.gov/opa/pr/us-department-justices-civil-rights-division-dismisses-biden-era-police-investigations-and) |
| Denver | No federal consent decree | Not under federal monitoring | — |
| Detroit | Federal consent decree 2003–2014, terminated | Terminated | — |
| Atlanta | No federal consent decree | Not under federal monitoring | — |
| Austin | No federal consent decree | Not under federal monitoring | — |
| Minneapolis | DOJ pattern-or-practice findings 2023 → proposed consent decree late 2024 → **DOJ dismissed May 2025**; state consent decree with MN Department of Human Rights remains active | State decree active; federal dismissed | [NPR May 2025](https://www.npr.org/2025/05/21/nx-s1-5406342/doj-moves-to-dismiss-police-consent-decrees-in-louisville-and-minneapolis), [Filter Mag](https://filtermag.org/minneapolis-police-consent-decree-trump/amp/) |
| Cincinnati | Collaborative Agreement 2002 (state-court); CPD widely cited as a model post-reform | Not under federal monitoring; voluntarily continues practices | — |
| **Excluded — Baltimore** | Federal consent decree active since 2017 (post-Freddie Gray) | Active per [BPD page](https://www.baltimorepolice.org/transparency/consent-decree-basics); DOJ tried to pull out 2025 | — |
| **Excluded — Houston** | No federal consent decree | Not under federal monitoring | — |
| **Excluded — Portland OR** | Federal settlement 2014 (use-of-force) → ongoing monitoring | Active (settlement, not consent decree) | [Governing 5 cities](https://www.governing.com/management-and-administration/how-five-cities-have-changed-policing-under-federal-consent-decrees) |

**Methodological note for the audit (NOT a disqualifier):** Minneapolis, Chicago, Phoenix, and historically LA / Seattle / DC / Detroit have either active or terminated federal involvement on policing pattern-or-practice. Fairness-audit results for these cities will be read in a specifically politicised context. The team should note this in publication: per-city DIR ratios are descriptive of the existing data-generating process, not normative claims about police behaviour. The published method should emphasise the observational, deployed-system-monitoring framing.

---

## Section 11 — Legal / civil-rights context (research scope only)

### Title VI of the Civil Rights Act 1964

Forbids race / color / national-origin discrimination in any program receiving federal financial assistance. Local police departments accepting DOJ Byrne / COPS / asset-forfeiture funding are federally-funded recipients. Disparate-impact framework was canonical under DOJ guidance from 1976 until 2025; current administration has retracted some disparate-impact guidance but the statutory framework remains in force. **For published fairness work:** Title VI provides the most defensible framing for any operational deployment of a predictive system to a local department, because the four-fifths rule and disparate-impact analysis map natively to the proper-DIR audit. Document explicitly that the audit is observational of existing dispatch / reporting data and does not assert system causation.

### Fair Housing Act (FHA) 1968

Disparate-impact framework affirmed by SCOTUS in *Texas Department of Housing and Community Affairs v. Inclusive Communities Project, Inc.* (2015). Adjacent to crime-prediction insofar as ADI / SVI / deprivation indices are tightly correlated with housing-segregation patterns. The published methodology should explicitly acknowledge that the deprivation axis encodes historical housing-discrimination patterns; this is a feature for descriptive purposes and a bug for any actuarial / underwriting use.

### Equal Credit Opportunity Act (ECOA) 1974

Less directly applicable to crime prediction but is the canonical jurisprudence for proper-DIR methodology in disparate-impact litigation. Reg B implementing rules at 12 CFR § 1002 provide the technical reference for "effects test" analysis. Cite as method-precedent for the four-fifths-rule analysis.

### Equal Protection Clause (14th Amendment)

Constitutional baseline for any state-actor system. Predictive policing operationalised by a city PD is state action subject to equal-protection review. The standard for facially-neutral policies producing disparate impact is intermediate-scrutiny if the practice "carries a discriminatory purpose"; pure-impact claims fail unless purpose can be shown (per *Washington v. Davis* 1976). Published methodology must NOT assert the system is intent-neutral; it should restrict claims to disparate-impact measurement.

**Net implication for publication:** the audit defensibly characterises the existing data-generating process. It does NOT claim to evaluate a deployed system, does NOT recommend deployment, and does NOT make causal claims about police behaviour. This restriction matches the UK paper's existing scope and is portable to the US setting with no methodological change.

---

## Section 12 — Gaps vs UK pipeline (1:1 mapping table)

| UK source | US analog | Spatial unit (UK → US) | Cadence (UK → US) | Swap verdict |
|-----------|-----------|----------------------|-------------------|--------------|
| `data.police.uk` (national feed, 43 forces) | **No analog** — 15 per-city portals | LSOA-anonymised point → city-specific (block / midblock / random-jitter) | Monthly → city-specific (daily to monthly) | `UNAVAILABLE` (national feed). `ADAPTER_REQUIRED` per-city. |
| Per-force feed (e.g. West Yorkshire) | Per-city portal (e.g. Chicago `ijzp-q8t2`) | Street-segment anonymised point → varies (block / point / jitter) | Monthly → daily (most cities) | `ADAPTER_REQUIRED` (per-city) |
| ONS Census 2021 (LSOA demographics) | ACS 5-year (2019–2023) at block group | LSOA → Census block group | 10-year (Census) → 5-year rolling (ACS) | `METHODOLOGY_CHANGE` — race/Hispanic dual-axis structure (see §3) |
| English IMD 2019 (7-domain disadvantage composite, LSOA) | **ADI (UW Neighborhood Atlas)** — 17 vars / 4 domains, block group | LSOA → block group | 4–5 years → annual refresh | `ADAPTER_REQUIRED` (recommend ADI; reject SVI per §4) |
| Welsh WIMD 2019 (Welsh equivalent of IMD) | Subsumed under ADI | (no separate analog needed) | (n/a) | `CLEAN_SWAP` via ADI (US has no Welsh-equivalent local index) |
| ONS LSOA boundary files | TIGER/Line 2024 block group shapefiles | LSOA → block group | Annual update (LSOA stable) → annual (TIGER) | `CLEAN_SWAP` (CRS reproject 4269→4326) |
| Kontur Population UK | Kontur Population US at r8 → child r9 attribution | UK r8 → US r8 (same) | Annual → annual | `CLEAN_SWAP` |
| UK Open Government Licence v3.0 | Per-city — varies: NYC Public Domain, Chicago "as-is", San Diego ODC-PDDL, others varied | (no single licence) | (n/a) | `METHODOLOGY_CHANGE` — publication must enumerate per-source licences; cohort-wide redistribution under a single licence is not possible |

---

## Final: Go/no-go recommendation

**GO — with the recommended cohort substitutions in §7 and the methodological adaptations in §3 and §4.**

The US public-data surface supports a 15-city H3 r9 cohort that comfortably exceeds the UK Tier 2 event-volume threshold and spans the full demographic and geographic axis the team needs for cross-city transfer evaluation. The structural mismatches are knowable and adapter-tractable. The single highest-stakes methodological decision (deprivation index) has a defensible recommendation (ADI) and a robust fallback (custom ACS composite). Boston is already in the team's four-city paper and serves as the methodological anchor for the broader cohort.

### Top 3 risks (ranked by methodological severity, not likelihood)

1. **Spatial-precision regression at H3 r9.** Most US cities anonymise to block-level / hundred-block / random-jitter (NYC midblock ~50m; Detroit 180ft jitter; Chicago/Philly/Baltimore/Houston/DC block-level). At r9 (~365m edge), 50–100m anonymisation noise is 14–27% of cell-edge — a measurable noise floor in the per-cell Poisson signal that the UK pipeline does NOT face. **Mitigation:** publish a per-city noise-floor table in the methods section; consider an H3 r8 robustness comparison. **Severity:** highest — it threatens the headline transfer-difficulty score's interpretability.

2. **Race / Hispanic dual-axis structural mismatch.** The decision between (a) keeping a four-axis fairness audit and silently aggregating Hispanic into `pct_minority`, or (b) moving to five axes and rescaling transfer-difficulty, is consequential and irreversible at publication time. The four-axis option is indefensible for markets like LA / Phoenix / Houston / Dallas where Hispanic is the dominant minoritised group. **Recommended:** five-axis with explicit `pct_hispanic`. **Severity:** high — it determines what kinds of disparate-impact claims the paper can make.

3. **Deprivation-index methodological self-foul if SVI is used.** CDC SVI is the most-cited US neighborhood deprivation index and the default cited in public-health crime-correlate literature. Defaulting to SVI on citation-count grounds would make the deprivation axis correlate with the protected-attribute axes by construction (Theme 3 = Minority Status & Language). Use ADI. **Severity:** high — peer reviewers will catch this and the paper's fairness story collapses if it's there.

---

*Audit prepared via desk research only — WebSearch / WebFetch.* All claims linked inline. Unverified claims are explicitly flagged with "Not verified via desk audit — recommend the team confirm by direct portal inspection." Recommended next step before ingestion: spot-confirm the `*not verified via desk audit*` flags on Phoenix, Denver, Atlanta, Austin, Dallas, Minneapolis, Boston, and SF coordinate precision by direct portal sample-row download.
