# San Diego (SAN) — Phase 2.2 Escalation

**Date:** 2026-05-17
**Status:** ESCALATE — platform misclassification + bulk-CSV-only

## TL;DR

San Diego is **not** a queryable CKAN portal. The v2 §6 cohort-matrix
classification of SAN as `ckan` is incorrect, parallel to the Phase 2.1
ATL platform-misclassification finding. `data.sandiego.gov` is a static
S3-backed site (the `404 NoSuchKey` payload from the `api/3/action/...`
path confirms the underlying object-store: no CKAN service is listening).

SAN publishes per-year **bulk CSV** files at fixed predictable URLs on
`seshat.datasd.org`. This is fundamentally the same access pattern as
Atlanta, but materially **easier** to ingest than Atlanta (direct HTTP
2xx, well-defined schema, no JavaScript rendering, no DCAT Hub Page
indirection).

Per Phase 2.2 stop conditions #2 (platform-misclassification) and #4
(bulk-CSV-only city — would resolve the ATL amortization question),
this triggers an escalation gate. SAN is **not ingested** in Phase 2.2.

## Evidence (collected 2026-05-17 from Hetzner)

### 1. CKAN API absence
```
GET https://data.sandiego.gov/api/3/action/package_show?id=police-nibrs
→ HTTP 404, body:
  <Code>NoSuchKey</Code>
  <Message>The specified key does not exist.</Message>
  <Key>api/3/action/package_show</Key>
  <RequestId>T4KZMNRMKGQ23XZ9</RequestId>

GET https://data.sandiego.gov/api/3/action/package_list
→ HTTP 404 (same S3 NoSuchKey)
```

The portal is served by an S3-fronted static-site stack, not a CKAN
instance. CKAN's `package_show` / `datastore_search` endpoints do not
exist; the `extra.ckan_package_id="police-nibrs"` configuration recorded
at Phase 0 close in cities.json is inert.

### 2. Bulk-CSV publication pattern

`https://data.sandiego.gov/datasets/police-nibrs/` is a static HTML
landing page (HTTP 200, 37 KB) rendering a download table that points
to per-year flat-file URLs on the `seshat.datasd.org` host:

```
https://seshat.datasd.org/police_nibrs/pd_nibrs_2020_datasd.csv
https://seshat.datasd.org/police_nibrs/pd_nibrs_2021_datasd.csv
https://seshat.datasd.org/police_nibrs/pd_nibrs_2022_datasd.csv
https://seshat.datasd.org/police_nibrs/pd_nibrs_2023_datasd.csv  HTTP 200, 31,428,801 bytes, modified 2026-05-16
https://seshat.datasd.org/police_nibrs/pd_nibrs_2024_datasd.csv  HTTP 200, 31,476,352 bytes, modified 2026-05-16
https://seshat.datasd.org/police_nibrs/pd_nibrs_2025_datasd.csv  HTTP 200, 30,031,458 bytes, modified 2026-05-16
https://seshat.datasd.org/police_nibrs/pd_nibrs_2026_datasd.csv  HTTP 200, 10,186,348 bytes, modified 2026-05-16
https://seshat.datasd.org/police_nibrs/pd_nibrs_dictionary.csv   schema dictionary
```

All HEAD requests returned 2xx from Hetzner. No Cloudflare interstitial,
no JS rendering, no auth required. Total ~103 MB for years 2023–2026
(the 36-month window).

### 3. Schema (from dictionary CSV)

Pre-mapped, friendly schema for unified-11 attribution:

| Field | Type | Purpose |
|---|---|---|
| `nibrs_uniq` | String | Per-offense PK |
| `case_number` | String | Per-incident grouping |
| `occured_on` | String | Occurrence date (city-local) |
| `approved_on` | String | Report-side approval timestamp |
| **`ibr_offense`** | String | **NIBRS Group A code (e.g. `09A`, `11A`, `220`)** |
| `ibr_offense_description` | String | NIBRS Group A description verbatim |
| `pd_offense_category` | String | SDPD agency category (26 values) |
| `crime_against` | String | PE/PR/SO (persons/property/society) |
| `group_type` | String | A or B (NIBRS Group) |
| `violent_crime`, `property_crime` | Integer | FBI-standard flags |
| `latitude`, `longitude` | Float | WGS84 (EPSG:4326), block-rounded |
| `geocode_status` | String | M / T / U |
| `block_addr` | String | Block-rounded address |
| `beat`, `division`, `neighborhood` | various | Geographic metadata |

`ibr_offense` is the raw NIBRS Group A 3-character code (`09A`, `09B`,
`09C`, `100`, `11A` … `90Z`). The dictionary CSV explicitly enumerates
the published code-space and it matches the FBI Group A taxonomy 1:1.
**`mappings/nibrs_groupA_to_unified.csv` is directly reusable** —
no SAN-specific mapping needs to be built.

The 14 NIBRS codes that surfaced as missing from the existing CSV during
Phase 1 Seattle ingest (codes 100, 210, 250, 26A–26G, 270, 280, 370,
510, 64A/64B, 720) appear in SAN's published space too. If SAN is
ingested, the v2 mapping expansion would amortize across SEA + SAN.

## Comparison to ATL

| Attribute | ATL (Phase 2.1) | SAN (Phase 2.2) |
|---|---|---|
| Platform per v2 §6 | `arcgis_fs` | `ckan` |
| Actual platform | bulk_csv only | bulk_csv only |
| Cloudflare blocking | dashboard JS-rendered | none, direct 2xx |
| Published file format | CSV/XLSX (weekly) | CSV (per-year, modified daily) |
| Mapping CSV state | `atl_cobra_to_unified` unbuilt | `nibrs_groupA_to_unified` reusable as-is |
| Adapter build state | unbuilt | unbuilt |
| Approximate build effort | ~3–4 hours (parser + URL-discovery) | ~1–2 hours (HTTP GET + pandas + NIBRS reuse) |

SAN is materially easier to ingest than ATL was. The mapping CSV is
already built; only the bulk_csv adapter shell + ingest driver remain.

## Operator decision required

Two options:

**(a) Build `BulkCSVAdapter` now; ingest SAN + ATL together.**

Pros: Amortization is now exactly the case the Phase 2.1 ATL deferral
was waiting for. Two cohort cities unlocked in one adapter build.
Pre-built NIBRS mapping makes SAN low-risk.

Cons: Adapter is a new class of source platform (no existing scaffold).
ATL fetch path is still bulky/JS-rendered — SAN ingest doesn't validate
the ATL path. The two cities exercise different fetch mechanisms (SAN:
HEAD-able direct URLs; ATL: weekly-bulk landing-page parsing).

**(b) Defer SAN like ATL; resume both when a third bulk-CSV city
(or Houston, per the v1 audit's METHODOLOGY_CHANGE flag) appears.**

Pros: Avoids one-off build for two cities. Cohort already shrunk from 16
→ 14 (Phoenix, Austin dropped); shrinking further to 12 if SAN + ATL are
both dropped is operationally cleaner than maintaining a bulk_csv path
for a single city.

Cons: Cohort sample size loss. SAN is one of two bulk_csv sources that
**have raw NIBRS codes** — the methodology paper would benefit from a
bulk-CSV NIBRS comparator (currently only Seattle on this path).

## Recommendation

**Option (a).** SAN's reusable NIBRS mapping + clean HTTP path makes it
the lowest-risk way to validate a bulk_csv adapter. ATL ingest can
follow as a separate task using the same adapter shell once the
JS-rendered landing-page parsing layer is added on top. Building one
adapter that serves two cities, both blocked at Phase 2.1, is the
intended Phase 2.2 escalation outcome per stop condition #4.

If (a) is approved, Phase 2.2 should be re-opened with the SAN ingest
deliverables (mapping CSV reuse, decomposition, gate verdict) added.

## Phase-state implications

- SAN row in `pipelines/us/registry/cities.json`: switch `platform`
  from `"ckan"` to `"bulk_csv"`; replace `ckan_package_id` with
  `bulk_csv_urls` (list of per-year URLs); set
  `verification_status="verified"` with citation to this file.
- Methodology paper §8.4 (Phase 2.1 insights draft) gets a fourth
  bullet: **"platform misclassification at desk-audit time can produce
  a false ckan classification, not just a false arcgis_fs."** Both
  manifestations of the same audit-stage failure mode point at the
  same operational lesson: the v2 §6 platform column should be treated
  as a hypothesis, never a credential, before adapter wiring.
