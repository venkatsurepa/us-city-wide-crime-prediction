# Atlanta (ATL) — Phase 2.5 escalation extension

**Date:** 2026-05-17
**Status:** EXTEND DEFERRAL — bulk-CSV URL still not discoverable from Hetzner

Supersedes the Phase 2.1 ATL escalation report
(`outputs/atl_escalation.md`) only for the URL-discovery question.
The platform classification (bulk_csv, not arcgis_fs) and the
methodology implications stand.

## TL;DR

Phase 2.5 attempted the URL discovery again with extended probes
(browser-UA, referrer-spoofed paths, ArcGIS-Online search across
plausible owner names, ArcGIS Hub `api/feed/dcat-us` walk, item-by-id
inspection of every DCAT-enumerated dataset). **All paths failed.**
The only ATL-published item containing crime data that the Hub catalog
enumerates is a PDF ("2022 Week 51 COBRA Report") from late December
2022 — pre-window and pre-CSV. The Hub Pages themselves are JS-rendered;
none of the API-side scrapes expose the download URL pattern.

Per Phase 2.5 stop condition #1, ATL stays deferred to Phase 3+. The
BulkCSVAdapter (Pattern A for per-year files, Pattern B for single
rotating files) is built and exercised by SAN. ATL would use Pattern B
once a URL is in hand.

## Phase 2.5 reconnaissance (new probes beyond Phase 2.1)

### 1. atlantapd.org direct file paths
Tested both with and without browser headers and `Referer:`
`https://opendata.atlantapd.org/`:

```
documents/Crimes.csv               -> HTTP 403
documents/COBRA-2023.csv           -> HTTP 403
documents/CrimeData.csv            -> HTTP 403
documents/COBRA-2023-2025.xlsx     -> HTTP 403
documents/2024_LFM.xlsx            -> HTTP 403
documents/CrimeStats.csv           -> HTTP 403
documents/CobraCrimeData.csv       -> HTTP 403
documents/COBRA-DATA-2025.csv      -> HTTP 403
OpenDataAPI/CrimeData/csv          -> HTTP 403
showdocument?id=1898               -> HTTP 403
i-want-to/crime-data-downloads     -> HTTP 403  (was HTTP 200 at Phase 2.1)
```

### 2. ArcGIS Online owner search
Tested with browser UA, both Hub-default and city-of-Atlanta plausible
owner names:

- `owner:RJStanionis0638` (the Hub site item owner) → 0 items
- `owner:CityofAtlantaGIS` → 0 items
- `owner:atlantapd` → 0 items (preexisting)
- `owner:City_of_Atlanta_GIS` → 0 items (preexisting)

### 3. ArcGIS Online full search for "Atlanta crime"
204 results; the most relevant is owner:`emelineR` "Atlanta Police
Crime Reports UCR 2009 to March 2020" (a hosted FeatureService whose
underlying item has subscription-canceled access AND coverage ending
March 2020 — pre-window). Not usable.

### 4. Hub DCAT catalog (api/feed/dcat-us/1.1.json)
Returns 5 items total. Only one contains crime data:
- "2022 Week 51 COBRA Report" — type=PDF, owner=RJStanionis0638,
  modified Dec 2022. Single-week PDF report, not a CSV.
The other 4 items are Hub-site infrastructure (Pages, neighborhoods,
beat polygons) — no crime-incident-level data.

### 5. APD Open Data Hub Pages
- `opendata.atlantapd.org/pages/5964db3e01f14de2be9c6bc1700c929c`
  ("Crime Data Download") → HTTP 200, but body is the Hub-Site SPA
  shell. No static-HTML CSV link. Per Phase 2.1: JS-rendered.

## Recommended Phase 3+ disposition (carry-forward)

The Phase 2.1 escalation report's recommendation A ("build bulk_csv
adapter") is now half-resolved: Pattern A is in production via
SanDiegoAdapter; Pattern B has its base class implemented but no
concrete subclass. The blocking issue is **URL discovery, not adapter
implementation**.

Two paths forward at Phase 3+:

**P1. Headless-browser fetch.** Add a small Selenium/Playwright helper
to navigate the Hub Page and resolve the download URL. The URL likely
stabilizes once resolved (most ArcGIS Hub items have stable item IDs
backing their download buttons). Scope: ~1 day. Maintenance cost: low
unless ESRI reshapes the Hub Pages frontend.

**P2. Operator-side CSV provisioning.** Ask the user to download the
weekly CSV(s) manually and place them in `data/us/atl/raw/` for the
adapter to ingest from the filesystem. This bypasses URL discovery
entirely. Adapter trivially adapted via a `file://` URL or a local-only
csv_urls() override. Scope: zero on our side.

If P1 / P2 do not materialize, ATL effectively becomes a fourth
Phase 0 cohort-fatal drop (alongside PHX, AUS, CIN). Cohort count
becomes **12 instead of 13** for the published methodology paper.

## Phase-state implications

- ATL registry entry (cities.json): no change at Phase 2.5; remains
  `verification_status: defer_to_phase_start` /
  `phase2_disposition: deferred_pending_amortization`.
  Add a note pointing to this report and noting the SAN ingest closed
  the amortization argument (Pattern A is now production).
- Cohort closure at Phase 2.5: **12 of 13 ingested.** ATL outstanding.
- Phase 2 cannot be fully closed; instead it is "closed with ATL
  carry-forward to Phase 3+".

---

## 2026-05-17 RESOLUTION

Residential-browser verification of atlantapd.org/documents/ returned
404 (not 403). The path does not exist; no scraping or proxy approach
would surface a non-published resource. ATL dropped from cohort at
Phase 2 close. Final cohort = 12 cities.
