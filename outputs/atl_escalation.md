# Atlanta (ATL) — Phase 2.1 Escalation

**Date:** 2026-05-16
**Status:** BLOCKED — operator decision required before any ATL ingest work

## TL;DR

The Atlanta Police Department open data portal does **not expose a queryable
ArcGIS Feature Service**. The v2 §6 cohort-matrix classification of ATL as
`arcgis_fs` is incorrect. Atlanta publishes crime data only as **weekly bulk
CSV/XLSX downloads** on the APD public website, plus a dashboard
visualization (Power BI / Tableau-style). No SODA, no Carto SQL, no CKAN,
no FeatureServer.

Per the operator's Phase 1 protocol ("if Atlanta uses Socrata or another
platform, this is a v2 §2.2 documentation error — escalate, do not silently
re-classify"), Phase 2.1 ATL ingest is halted pending operator decision.

## Evidence (collected 2026-05-16 from Hetzner)

### 1. opendata.atlantapd.org DCAT catalog
- Endpoint: `https://opendata.atlantapd.org/api/feed/dcat-us/1.1.json`
- HTTP 200, 5 datasets total
- ALL 5 datasets have **Web Page format only**; no FeatureServer / CSV /
  GeoJSON distributions
- The "Crime Data Download" item (`5964db3e01f14de2be9c6bc1700c929c`) is
  type `Hub Page` with `url: null` — it is a landing page, not a layer

### 2. ArcGIS REST item probe
```
https://www.arcgis.com/sharing/rest/content/items/5964db3e01f14de2be9c6bc1700c929c?f=json
→ {
  "title": "Crime Data Download",
  "type": "Hub Page",
  "url": null,
  "typeKeywords": ["Hub", "hubPage", "JavaScript", "Map", "Mapping Site",
                   "Online Map", "OpenData", "selfConfigured",
                   "state:hasUnpublishedChanges", "Web Map"]
}
```

### 3. ArcGIS Online search for Atlanta-owned Feature Services
Owner-name searches across all plausible patterns returned ZERO hits:
- `owner:atlantapd type:"Feature Service"` → 0
- `owner:AtlantaPD type:"Feature Service"` → 0
- `owner:APDOpenData type:"Feature Service"` → 0
- `owner:atlantapd_admin type:"Feature Service"` → 0
- `owner:City_of_Atlanta_GIS type:"Feature Service"` → 0
- `owner:City_of_Atlanta type:"Feature Service"` → 0

### 4. APD direct website crime-downloads page
- URL: `https://www.atlantapd.org/i-want-to/crime-data-downloads`
- HTTP 200 but page body is 10 lines and contains no extractable
  CSV/XLSX/ZIP download URLs — appears to be JavaScript-rendered
  (likely needs headless browser to surface the weekly CSV links)

### 5. Cross-reference with audit (`outputs/us_data_audit_v1.md` §15)

The audit row for Atlanta already noted:
> Source Format: CSV bulk + ArcGIS dashboard
> ADAPTER_REQUIRED (COBRA local schema; weekly CSV not API; site stability variable)

The v2 §1 platform table classified ATL as "ArcGIS Feature Service",
which conflicts with the audit's "CSV bulk + ArcGIS dashboard"
(dashboard ≠ queryable FeatureServer). The conflict was not surfaced
during Phase 0 because direct portal fetch failed at Phase 0 (registry
note: "spatial_uncertainty defaulted to 100m (NOT VERIFIED at Phase 0 —
direct portal fetch failed; revise at Phase 4 start)"). Phase 4 was
never reached; Phase 2.1 expansion is the first contact with the ATL
endpoint.

## Implications

1. **`atl_cobra_to_unified.csv` cannot be built without the schema.**
   The COBRA schema is not exposed via any queryable endpoint reachable
   from Hetzner. A headless-browser scrape of weekly CSV files would
   yield the schema but adds substantial engineering scope.

2. **`arcgis_fs.py` adapter does not apply to ATL.** A new
   `bulk_csv` adapter (or extension of `ckan.py`'s
   download-fetch-extract pattern) would be needed.

3. **Weekly cadence ≠ daily-refresh** (consistent with audit's 21-day
   freshness SLA classification).

## Recommended operator decisions (one of)

A. **Build a `bulk_csv` adapter** scoped to APD's weekly CSV publication.
   Engineering scope estimate: ~1 week (URL discovery via Selenium/Playwright,
   CSV schema reverse-engineering, archive-once + delta-fetch like Denver,
   COBRA mapping construction from observed inventory).

B. **Drop Atlanta from cohort** (analogous to Phoenix and Austin Phase 0
   drops). Cohort becomes 13 cities (NYC, BOS, CHI, SFO, PHI, SEA, DC, SAN,
   DEN, DET, DAL, MIN, CIN). Update §1, §6, §9 of v2 plan; document in
   cohort-fatal table.

C. **Defer Atlanta to a Phase 2.2+ "bulk-CSV adapter" wave**, in parallel
   with Philadelphia Carto SQL (the other one-off platform), with
   explicit acknowledgment that the v2 §1 platform classification was
   incorrect.

The Phase 1 methodology paper draft cites Atlanta as part of the
ArcGIS-FS proof-of-generalization; if option B is chosen, that paragraph
needs revision before submission.

## What this report is NOT

This is not a recommendation to silently re-classify Atlanta as `bulk_csv`
and proceed. The operator-spec Phase 1 protocol requires escalation on
platform-classification errors. No code changes have been made to
`cities.json`, `arcgis_fs.py`, or any adapter file pending operator
decision.

## What was attempted this session

- Hetzner-side reachability: all OK (HTTP 200, no Cloudflare block)
- DCAT enumeration: 5 datasets, all landing pages
- ArcGIS REST search across 6 owner-name patterns: 0 Feature Services
- APD website scraping (no-JS): no download URLs found

Approximately 8 minutes of diagnostic time. No data fetched; no
`data/us/atl/` directory created.

## Second-pass recon (added 2026-05-16, 20-min time-box)

Probed two alternative paths before A/B/C commitment, per operator request.

### Path 1: City of Atlanta general open-data portals

| Candidate | Result |
|---|---|
| `data.atlantaga.gov/` | DNS resolution failure (host doesn't exist) |
| `opendata.atlantaga.gov/` | SSL cert mismatch (no service at this hostname) |
| `gis.atlantaga.gov/` | HTTP 200 (390-line static page; no FeatureServer URLs in HTML scrape) |
| `datahub.atlantaga.gov/` | DNS resolution failure |
| `hub.arcgis.com/datasets/coaplangis::atlanta-police-incidents` | HTTP 200 page-shell, but Hub v3 API (`/api/v3/datasets?filter[slug]=coaplangis::atlanta-police-incidents`) returns `totalCount: 0` — dataset is private/draft/planned/cancelled, NOT publicly queryable |
| `coaplangis.hub.arcgis.com/` and 6 related Hub-host patterns | All HTTP 200 boilerplate (14-15KB empty Hub shells) |

ArcGIS REST item search by `owner:coaplangis` (City of Atlanta Planning GIS, the owner referenced in the Hub dataset slug) returned **0 items** for any item type. The hub page exists but the underlying ArcGIS item is non-public.

Broad ArcGIS Online searches: `title:"Atlanta Police Incidents" type:"Feature Service"` returned 0. `Atlanta Crime type:"Feature Service"` returned 46 items, but ALL were academic / student / 3rd-party derivative uploads from non-Atlanta-government owners (`emelineR`, `yyang24_TuftsGIS`, `SKasumova_COAmap`, `pbalakrishna3_gtmaps`, `lqi48_gtmaps`, etc.). The most-relevant ("Atlanta Police Crime Reports UCR 2009 to March 2021") is a stale academic snapshot truncated mid-2021. Not a live official feed.

### Path 2: GBI / Georgia state-level NIBRS / FBI CDE

| Candidate | Result |
|---|---|
| `gbi.georgia.gov/` | 200, generic landing page |
| `gbi.georgia.gov/services/cjis-uniform-crime-reporting` | 404 |
| `crimestats.gbi.ga.gov/` | DNS failure |
| ArcGIS owner search for `GBI / GeorgiaGIO / GeorgiaBureauOfInvestigation / GeorgiaStatePolice` | 0 items |
| FBI Crime Data Explorer (api.usa.gov/crime/fbi/cde) | APD found: **ORI = `GAAPD0000`**, agency_name="Atlanta Police Department", agency_type=City, county=DEKALB+FULTON. `nibrs_start_year` field is empty in FBI catalog — suggests no NIBRS-submission status registered. |
| FBI CDE incident-level endpoint for APD | Returns "The requested offense is missing or not a valid one" — FBI CDE publishes **summarized/aggregated NIBRS counts only**, not incident-level point records with lat/lng. Even if APD did submit NIBRS, the federal endpoint does not expose incident-level geocoded data publicly. |

### Recon conclusion

No incident-level point-precision endpoint with ≥36 months of data is reachable via any of the alternate paths. The escalation stands as originally written: APD publishes incident data only as weekly bulk CSV/XLSX downloads on its own (JS-rendered) site, and no third-party / state / federal alternative exposes the underlying records at point precision.

The operator A/B/C decision (build bulk_csv adapter / cohort drop / defer) remains the active block.

## Final disposition (2026-05-16)

**Operator decision: defer (Option C).**

- `cities.json` ATL row annotated with `phase2_disposition: "deferred_pending_amortization"` and `phase2_rationale: "bulk_csv adapter not built; pending second bulk-CSV city discovery to amortize build cost"`.
- `platform` field NOT modified (registry retains `arcgis_fs` classification until disposition resolves — recorded vs. real-state divergence is a known limitation; see §8.4 of the methodology paper draft).
- No `bulk_csv` adapter built this phase.
- No data fetched; no `data/us/atl/` directory created.

### Resolution criterion

The defer holds until **either**:
1. A second cohort city is identified that requires bulk-CSV-only ingestion (which would amortize the adapter engineering across two cities and make the build economically justified), **or**
2. APD upgrades its publication infrastructure to expose a queryable endpoint (Socrata / CKAN / ArcGIS Feature Service), **or**
3. The 16-city cohort is finalized and ATL is formally dropped at that point (analogous to the Phoenix and Austin Phase 0 drops).

Until any of (1), (2), or (3) occurs, ATL is not part of the active cohort for downstream Phase 3+ (demographics, ADI, TIGER, training).
