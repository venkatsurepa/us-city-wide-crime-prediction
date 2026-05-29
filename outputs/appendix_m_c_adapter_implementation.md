# Appendix M-C — Adapter Implementation Notes per Platform

Five adapter platforms cover the 12-city cohort. Each is a concrete
subclass family in `pipelines/us/adapters/`. Notes below cover endpoint
specifics, auth, rate limiting/pagination, freshness, and known quirks.

---

## CKAN — `pipelines/us/adapters/ckan.py`

**Cities:** BOS. **Endpoint:** `data.boston.gov` CKAN DataStore
(`datastore_search` / `datastore_search_sql`). The Boston portal exposes
a per-resource datastore keyed by resource id; the active crime-incidents
resource rotates annually, so the adapter resolves the current resource
id from the package metadata rather than hard-coding it. **Auth:** none.
**Pagination:** CKAN `limit`/`offset`; the adapter pages at 32k rows.
**Freshness:** daily. **Quirks:** Boston's CKAN is the only true CKAN
portal in the cohort — San Diego's `data.sandiego.gov`, despite
appearing CKAN-like, is an S3-fronted static site and is handled by
BulkCSV instead. Resource-id rotation is the main maintenance burden:
a stale id silently returns 404, so the adapter validates the
package-show response before paging. BPD Mark43 RMS schema is the
cleanest in the cohort (point-precision lat/long, 30 m uncertainty).

## Socrata SODA — `pipelines/us/adapters/socrata.py`

**Cities:** SEA, CHI, SFO, NYC, DAL (5 — the largest family). **Endpoint:**
SODA 2.x `resource/{id}.json`. **Auth:** none required, but an app token
raises throttling limits; the cohort runs token-free within limits.
**Pagination:** `$limit`/`$offset`; default 50k/page. **Quirks:** deep
`$offset` (≥ 50,000) triggers 60 s ReadTimeouts on slower hosts —
**DallasAdapter overrides the base fetch with month-chunked queries** (36
calendar-month chunks, no deep offset) to avoid this. **NYCAdapter unions
two datasets** (historic `qgea-i56i` + YTD `5uac-w243`) since the historic
table ends at the prior calendar year. CHI uses IUCR codes (city-specific,
codebook drift required a v3 mapping). Concrete subclasses: SeattleAdapter,
ChicagoAdapter, SFOAdapter, NYCAdapter, DallasAdapter.

## ArcGIS Feature Service — `pipelines/us/adapters/arcgis_fs.py`

**Cities:** MIN, DEN, DC, DET (4). **Endpoint:** Esri FeatureServer
`/query` (f=json, `resultOffset`/`resultRecordCount`). **Auth:** none.
**Pagination:** `resultOffset` + `resultRecordCount` (typ. 2k/page);
`exceededTransferLimit` flag drives the paging loop. **Freshness:** daily;
several cities use **per-year layers** (DET `RMS_Crime_Incidents_YYYY`,
DC layer ids 4/5/6/7) resolved at runtime via the **Hub DCAT catalog**
(`api/feed/dcat-us/1.1.json`) rather than hard-coded URLs. **Quirks:**
AGOL CDN edge filters occasionally cache stale layer metadata; the
adapter resolves layer ids fresh from DCAT each run. DEN uses a rolling
5-year window → archive-once + delta-fetch. Concrete subclasses:
MinneapolisAdapter, DenverAdapter, DCAdapter, DetroitAdapter.

## Carto SQL — `pipelines/us/adapters/carto_sql.py`

**Cities:** PHI (1). **Endpoint:** `phl.carto.com/api/v2/sql` SQL
passthrough against table `incidents_part1_part2`. **Auth:** none.
**Pagination:** SQL `LIMIT`/`OFFSET` in the query string; the adapter
pages at 50k. **Freshness:** daily. **Quirks:** Carto SQL returns
GeoJSON-style rows; the adapter flattens `the_geom` to lat/long. The
PPD `text_general_code` field is free-text-ish (31 distinct values in
window) and required a hand-built 30-code mapping. PhiladelphiaAdapter
is the only concrete subclass; the base class is generic for any Carto
SQL source (none other in the cohort).

## BulkCSV — `pipelines/us/adapters/bulk_csv.py`

**Cities:** SAN (1). **Endpoint:** `seshat.datasd.org` per-year bulk CSVs
at fixed URLs (S3-fronted static site). **Auth:** none. **Pagination:**
none — whole-file download per year, then concat + window-filter.
**Freshness:** weekly. **Quirks:** This platform exists because San
Diego's `data.sandiego.gov` *looks* like a CKAN portal but is actually
a static-file host — a Phase 2.2 misclassification that drove the
Phase 2.5 BulkCSVAdapter build. Two patterns: `PerYearBulkCSVAdapter`
(SAN — `{year}` URL template) and `SingleFileBulkCSVAdapter` (built for
ATL, never exercised — ATL dropped after its assumed bulk path returned
404). SAN's `ibr_offense` is raw NIBRS; geocode-status flag (M/T/U) with
U-rows (empty lat/long) dropped at normalize. Concrete subclass:
SanDiegoAdapter.

---

## Platform → city map

| Platform | Adapter file | Cities | Concrete subclasses |
|---|---|---|---|
| CKAN | `ckan.py` | BOS | CKANAdapter |
| Socrata SODA | `socrata.py` | SEA, CHI, SFO, NYC, DAL | Seattle/Chicago/SFO/NYC/Dallas |
| ArcGIS FS | `arcgis_fs.py` | MIN, DEN, DC, DET | Minneapolis/Denver/DC/Detroit |
| Carto SQL | `carto_sql.py` | PHI | Philadelphia |
| BulkCSV | `bulk_csv.py` | SAN | SanDiego (PerYear); SingleFile base (unused) |
