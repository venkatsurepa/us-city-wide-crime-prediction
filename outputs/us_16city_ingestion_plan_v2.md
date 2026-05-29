# US 16-City Ingestion Plan — H3 r9 Cohort (v2)

**Supersedes v1.** Changes from v1 enumerated at the bottom (§10).

**Author context:** Rhyo Security Solutions research program, paper-3 track.
**Derived from:** `./outputs/us_data_audit_v1.md` + cohort lock (NYC + Dallas in, LA + Baltimore + Houston + Portland out) + v1 reviewer-flagged corrections.
**Resolution:** H3 r9 (~0.105 km² / cell), locked. Matches UK 22-city paper directly.

---

## 1. Cohort by platform

The 16 cities cluster on 4 portal platforms. Adapter typology is determined by platform.

| Platform | Count | Cities |
|----------|------:|--------|
| Socrata SODA | 7 | NYC, Chicago, SF, Seattle, Austin, Dallas, Cincinnati |
| ArcGIS Feature Service | 5 | DC, Denver, Detroit, Atlanta, Minneapolis |
| CKAN | 3 | Boston, Phoenix, San Diego |
| Carto SQL API | 1 | Philadelphia |

## 2. Unified events schema

```
incident_id          string
city_id              string    # NYC, BOS, CHI, SFO, PHI, SEA, DC, SAN, PHX, DEN,
                                 DET, ATL, AUS, DAL, MIN, CIN
type_unified         string    # one of 11 unified categories (§4)
type_local           string    # source-system label, verbatim
occurred_at          timestamp # incident-time (city-local TZ → UTC)
reported_at          timestamp # report-time, nullable
lat                  float64   # WGS84
lng                  float64   # WGS84
spatial_uncertainty  float32   # meters, per-city (§7)
h3_r9                string
h3_r8                string
source_system        string
source_license       string    # CC0, ODC-PDDL, city-custom, etc. — for attribution
ingested_at          timestamp
```

`source_license` added at v2 to carry per-city attribution through derived artifacts.

## 3. Demographics schema

Per-cell parquet, 5-axis fairness restructure:

```
h3_r9                string
population           int32     # ACS B01003_001E, area-weighted from block group
pct_black            float32   # B03002_004 / B03002_001 (not-Hispanic Black alone)
pct_hispanic         float32   # B03002_012 / B03002_001 (Hispanic of any race)
pct_asian            float32   # B03002_006 / B03002_001 (not-Hispanic Asian alone)
pct_minority         float32   # (B03002_001 - B03002_003) / B03002_001
adi_score            float32   # ADI national percentile, area-weighted
adi_decile           int8      # recomputed AFTER score aggregation (1-10)
```

**Note on 5-axis collinearity:** pct_minority is structurally a sum of its constituents (pct_black + pct_hispanic + pct_asian + other minorities). Per-axis DIR is marginal and computes fine; the score-sum step (HIGH/EXTREME counts) mechanically co-flags pct_minority whenever any constituent flags. UK paper has the same property at one axis less (4-axis). US score is mechanically more conservative than UK score by construction. Document explicitly in methods; let the 0-vs-≥2 boundary re-calibrate empirically on the US cohort rather than porting UK thresholds.

ADI replaces English IMD 2019. SVI explicitly rejected (Theme 3 = Minority Status & Language = self-foul; audit §4).

## 4. Crime taxonomy — unified 11 categories

1. Homicide
2. Sexual assault
3. Robbery
4. Aggravated assault
5. Simple assault
6. Burglary
7. Larceny / theft
8. Motor vehicle theft
9. Arson
10. Property destruction / vandalism
11. Drug / weapon / public order

### Mapping files (9 total — built in Phase 0, not Phase 1)

| Mapping file | Cities served | Source schema | Build priority |
|--------------|---------------|---------------|----------------|
| `nibrs_groupA_to_unified.csv` | Detroit, Denver, Cincinnati, San Diego (2021+), Minneapolis, Phoenix (post-transition; date TBD Phase 0), Seattle | NIBRS Group A | **First** — serves 7 of 16 cities |
| `ucr_partI_II_to_unified.csv` | Philadelphia, Austin | Legacy UCR Part I / II | Second |
| `nyc_kycd_to_unified.csv` | NYC | NYPD KY_CD / PD_CD (~70 codes) | Third |
| `chi_iucr_to_unified.csv` | Chicago | Illinois UCR (~400 codes; lookup exists) | Fourth |
| `dc_mpd_to_unified.csv` | DC | MPD custom (~20 published categories) | Fifth |
| `atl_cobra_to_unified.csv` | Atlanta | COBRA + UCR Part 1 | Sixth |
| `dal_rms_to_unified.csv` | Dallas | DPD RMS custom (~100 codes) | Seventh |
| `boston_rms_to_unified.csv` | Boston | BPD RMS (four-city paper §2.4 precedent) | Eighth — leverage existing K5↔HO14 work |
| `sf_incident_to_unified.csv` | SF | SFPD Incident Category | Last |

**Phoenix mapping resolution:** v1 was internally inconsistent here (§4 said NIBRS post-transition, §6 said phx_ucr_to_unified). v2 corrects: Phoenix uses `nibrs_groupA_to_unified` for post-transition data only. The pre-transition cutoff date is a **Phase 0 verification task** (§5). If the transition is recent (LAPD March-2024 style), Phoenix becomes cohort-fatal under "data dictates" and gets re-evaluated.

## 5. Phase plan (12 weeks, single dev)

### Phase 0 — Infrastructure + verification (Week 1)

Promoted to Phase 0 from later phases:
- **Direct portal verification of coordinate precision** for 8 cities flagged TBD in the audit: Phoenix, Denver, Atlanta, Austin, Dallas, Minneapolis, Boston, SF. Sample 100 records per city, inspect lat/lng precision, populate `spatial_uncertainty_m` in registry.cities.
- **NIBRS transition date verification** for Phoenix (San Diego is confirmed 2021+). If Phoenix transition is later than 2023-01-01, escalate to user for cohort re-evaluation.
- **Construction of all 9 mapping CSV files** before adapter builds begin. NIBRS mapping built first (7-city reuse); custom mappings second (one per affected city).

Standard Phase 0 deliverables:
- Adapter base class hierarchy: `BaseAdapter` → `SocrataAdapter`, `ArcGISFSAdapter`, `CKANAdapter`, `CartoSQLAdapter`
- Unified-schema parquet validator (enforces §2 + §3 columns)
- `registry.cities` table populated: 16 rows with platform, endpoint URL, schema_mapping_file, freshness_sla_seconds, spatial_uncertainty_m, time_range_start, source_license
- Freshness probe scaffolding

Output: `pipelines/us/adapters/{base,socrata,arcgis_fs,ckan,carto_sql}.py` + `mappings/*.csv` (9 files)

### Phase 1 — Clean tier + Boston v15f reference (Weeks 2–3)

Three smoke-test cities, one per platform reused later:
- **Boston (CKAN, methodological anchor)** — additional deliverable: re-run Boston under v15f_ensemble (5-seed) with UK pipeline conventions to produce the validation reference for Phase 7. The four-city paper Boston is single-seed v15b; that's confounded by pipeline version and can't serve as the US-adapter validation reference. v15f Boston reference is built here.
- Seattle (Socrata)
- Minneapolis (ArcGIS-FS)

End-to-end through portal → adapter → unified parquet → H3 r9 assignment → demographics join, on all three.

### Phase 2 — Socrata adapter (Weeks 4–5)

NYC, Chicago, SF, Austin, Dallas, Cincinnati. Pattern locked from Seattle Phase 1. Custom-schema cities (NYC, Chicago, Dallas) consume the Phase-0-built mapping files.

### Phase 3 — CKAN adapter (Week 6)

Phoenix, San Diego (Boston done in Phase 1). Both NIBRS-aligned. San Diego restricted to 2021+. Phoenix restricted to post-transition date verified in Phase 0.

### Phase 4 — ArcGIS FS adapter (Weeks 7–8)

DC, Denver, Detroit, Atlanta (Minneapolis done in Phase 1).

**Denver rolling-window fix (from v1 reviewer):** Denver retains only a rolling 5-year window. Archive strategy is "archive once at first ingestion (captures full 5-year backbook), then delta-fetch new records on subsequent runs." NOT daily snapshots of the full window. Delta-fetch identifies new records by `record_id NOT IN snapshot` per run.

### Phase 5 — Carto SQL adapter (Week 9)

Philadelphia, one-off. UCR Part I/II mapping shared with Austin.

### Phase 6 — Demographics + IMD + geography (Weeks 10–11)

Pre-step: **Compute per-axis DIR covariance on the calibration set** to confirm proper-DIR identifiability under 5-axis structure (one-time sanity check, ~30 min). Per §3, rank deficiency isn't expected (per-axis DIR is marginal) but the score-sum mechanical co-flagging should be characterized.

ACS 5-year (2019-2023):
- B03002, B01003, B19013, B15003, B25003, B01001 per cohort city at block-group level
- 14 states to cover: NY, MA, IL, CA, PA, WA, DC, TX, AZ, CO, MI, GA, MN, OH
- Output: `data/us/<city_id>/demographics_blockgroup.parquet`

ADI (UW Neighborhood Atlas):
- 14 state files, joined on block-group GEOID
- Output: `data/us/adi/national_blockgroup_adi.csv`

TIGER/Line block-group boundaries:
- 14 state shapefiles, vintage 2024, CRS EPSG:4269 → reproject to EPSG:4326
- Output: `data/us/boundaries/<state>_bg_2024.gpkg`

r9 cell construction per city:
- City polygon (TIGER PLACE) ∩ block-group polygons → r9 cells
- Demographics: area-weighted attribution
- ADI: area-weighted score → re-decile across city's cell set
- Output: `data/us/<city_id>/cells.parquet`

Kontur Population:
- US subset (~252 MB GPKG) at H3 r8 → r9 via parent_pop/7
- Output: `data/us/kontur/r8_population.parquet`

### Phase 7 — Validation + freshness probes (Week 12)

**v15f Boston reference comparison (replaces v1's plucked thresholds):** train v15f_ensemble on Boston using the US-adapter pipeline. Compare to the v15f Boston reference built in Phase 1. Validation criterion: overlapping 95% bootstrap CIs on calibration_ratio and nonzero_pll_mean. No magic numerical thresholds. If CIs disjoint, adapter has a bug.

16 per-city freshness probes deployed (per-platform pattern):
- Socrata: HEAD + max(occurred_at) SoQL probe
- ArcGIS-FS: returnCountOnly=true with recent-date filter
- CKAN: dataset metadata `last_resource_modified`
- Carto: SQL count with date filter

Freshness SLA thresholds (per audit §1 latency column):

| Tier | Cities | SLA |
|------|--------|----:|
| Daily refresh | Boston, SF, DC, Detroit, Minneapolis, Cincinnati, Seattle, NYC | 7 days |
| Daily-but-lagged | Chicago (7-day source lag), Philadelphia, San Diego, Phoenix, Denver | 14 days |
| Weekly / bi-weekly | Atlanta, Dallas, Austin | 21 days |

## 6. Per-city adapter spec matrix

| city_id | platform | endpoint pattern | schema mapping | time_range_start | refresh | spatial_uncertainty_m | source_license | notes |
|---------|----------|------------------|----------------|------------------|---------|----------------------:|----------------|-------|
| NYC | Socrata | data.cityofnewyork.us/resource/qgea-i56i.json | nyc_kycd_to_unified | 2006-01-01 | annual | 50 | NYC Public Domain | midblock; YTD dataset separate |
| CHI | Socrata | data.cityofchicago.org/resource/ijzp-q8t2.json | chi_iucr_to_unified | 2001-01-01 | daily (7d lag) | 100 | Chicago Data ToU | block-level; IUCR |
| SFO | Socrata | data.sfgov.org/resource/wg3w-h783.json | sf_incident_to_unified | 2018-01-01 | daily | **VERIFY Ph0** | DataSF public domain | system change 2018 |
| SEA | Socrata | data.seattle.gov/resource/tazs-3rd5.json | nibrs_groupA_to_unified | 2008-01-01 | daily | 30 | Seattle Public Domain | Rape/Murder excluded from spatial |
| AUS | Socrata | data.austintexas.gov/resource/fdj4-gpfu.json | ucr_partI_II_to_unified | 2003-01-01 | monthly | **VERIFY Ph0** | Austin ODT | per-year files; legacy UCR |
| DAL | Socrata | dallasopendata.com/resource/qv6i-rri7.json | dal_rms_to_unified | 2014-06-01 | daily | **VERIFY Ph0** | Dallas Open Data | DPD RMS custom |
| CIN | Socrata | data.cincinnati-oh.gov/resource/k59e-2pvf.json | nibrs_groupA_to_unified | 2010-01-01 | daily | 100 | Cincinnati Open Data | random block jitter; explicitly stochastic |
| BOS | CKAN | data.boston.gov dataset crime-incident-reports | boston_rms_to_unified | 2015-08-01 | daily | **VERIFY Ph0** | Analyze Boston | methodological anchor |
| PHX | CKAN | phoenixopendata.com dataset crime-data | nibrs_groupA_to_unified | **VERIFY Ph0** | weekly | **VERIFY Ph0** | Phoenix Open Data | NIBRS transition date pending |
| SAN | CKAN | data.sandiego.gov/datasets/police-nibrs | nibrs_groupA_to_unified | 2021-01-01 | weekly | 80 | ODC-PDDL | NIBRS since 2021 |
| DC | ArcGIS-FS | opendata.dc.gov FS Crime_Incidents_in_YYYY | dc_mpd_to_unified | 2008-01-01 | daily | 80 | DC Public Domain | block-level anonymization |
| DEN | ArcGIS-FS | denvergov opendata Crime FS | nibrs_groupA_to_unified | rolling 5y | daily | **VERIFY Ph0** | Denver Open Data | archive-once + delta-fetch |
| DET | ArcGIS-FS | data.detroitmi.gov FS RMS-Crime-Incidents | nibrs_groupA_to_unified | 2016-12-06 | daily | 55 | Detroit Open Data | 180ft systematic jitter (MICR/NIBRS) |
| ATL | ArcGIS-FS | opendata.atlantapd.org FS | atl_cobra_to_unified | 2011-01-01 | weekly | **VERIFY Ph0** | APD Open Data | COBRA + UCR Part 1 |
| MIN | ArcGIS-FS | opendata.minneapolismn.gov FS Police-Incidents | nibrs_groupA_to_unified | per-year files | daily | **VERIFY Ph0** | Minneapolis Open Data | mostly clean MPD codes |
| PHI | Carto SQL | phl.carto.com/api/v2/sql incidents_part1_part2 | ucr_partI_II_to_unified | 2006-01-01 | daily | 100 | OpenDataPhilly | hundred-block rounding |

`VERIFY Ph0` rows are direct-portal-inspection tasks in Phase 0 before registry.cities is populated. PHX has two pending verifications: precision AND transition date.

## 7. Risks (revised from v1)

### 7a. Cohort-level spatial-uncertainty heterogeneity as transfer-test confound (NEW in v2)

UK 22-city paper had a single anonymization convention across all cities (data.police.uk snap-to-point, 100-200m displacement, uniform). US 16-city cohort does not: Seattle 30m, Cincinnati 100m random jitter, Detroit 55m systematic jitter, NYC 50m midblock, hundred-block cities at ~100m. At r9 (~325m edge length), these are meaningful shares of cell-edge.

When wave10c trains a transfer model with low-uncertainty cities as donors and high-uncertainty cities as holdouts (or vice versa), the holdout's transfer-difficulty score reflects partly anonymization-scheme differences and partly true epidemiological differences. The UK paper does not face this; the US paper does, mechanically. "Down-weight optionally" was the v1 mitigation and it doesn't work — by the time you're transferring, the weighting choice has already moved the score's interpretability.

Mitigations (all three applied, not alternatives):

1. **Stratify reporting.** Transfer-difficulty score reported within uncertainty tiers (low: 30–55m; mid: 80m; high: 100m), not across them. Cross-tier comparisons reported separately and explicitly flagged as confounded.

2. **Characterize the noise floor.** Pre-publication: apply each US city's anonymization scheme to UK data (snap UK incidents to comparable block-level / midblock / jitter conventions per city) and measure the induced shift in UK transfer-difficulty scores. This characterizes the per-uncertainty-tier noise floor on the US claims. Done once, cited as methods reference.

3. **Disclose in methods.** Dedicated methods subsection. The US version of the cross-jurisdictional generalization paper has to own this as a known confound, not paper over it.

This is the biggest substantive change from v1. The v1 framing ("per-city noise issue, mitigate optionally") was wrong.

### 7b. ADI vs SVI

ADI is the IMD analog. SVI Theme 3 = Minority Status & Language correlates the IMD analog with the protected attribute by construction. **Mitigation:** ADI hardcoded; SVI explicitly rejected with rationale in methods section.

### 7c. NIBRS-transition handling per city

| City | Transition status | v2 decision |
|------|-------------------|-------------|
| Boston | Informally NIBRS-compatible throughout | Use full window 2015-08+ |
| San Diego | NIBRS since 2021-01 | Restrict to 2021+ |
| Phoenix | "Transitioning" — date TBD | **Verify in Phase 0; if recent (>2023), re-evaluate cohort inclusion** |
| Seattle | NIBRS-aligned 2008+ (retroactive) | Use full window |
| Denver | NIBRS-aligned | Use rolling 5y |
| Detroit | NIBRS via MICR | Use full window 2016-12+ |
| Cincinnati | NIBRS (PDI dataset) | Use full window |
| Minneapolis | NIBRS-compatible | Use full window |
| Others (NYC, CHI, PHI, AUS, DAL, ATL, SFO, DC) | Non-NIBRS local schemas | Mapping handles; no transition cut |

LAPD's March-2024 transition was the cohort-fatal precedent. Phoenix is the only remaining cohort city where the transition date is unverified.

## 8. Out of scope

Federal NIBRS bulk extraction. State fusion-center feeds. MoU/DPA/commercial. The four excluded cities (LA, Houston, Portland, Baltimore).

## 9. Build order summary

```
W1:  Phase 0 — infra + 8-city precision verify + Phoenix transition date verify
                + all 9 mapping CSVs built
W2:  Phase 1 — Boston (CKAN + v15f reference build), Seattle (Socrata)
W3:  Phase 1 — Minneapolis (ArcGIS-FS) + smoke test all three
W4:  Phase 2 — NYC + Chicago Socrata
W5:  Phase 2 — SF + Austin + Dallas + Cincinnati Socrata
W6:  Phase 3 — Phoenix + San Diego CKAN
W7:  Phase 4 — DC + Denver ArcGIS-FS (Denver: archive-once + delta-fetch)
W8:  Phase 4 — Detroit + Atlanta ArcGIS-FS
W9:  Phase 5 — Philadelphia Carto SQL
W10: Phase 6 — pre-step: 5-axis DIR covariance check;
                ACS + ADI + TIGER ingestion for 16 cities
W11: Phase 6 — r9 cell construction + Kontur
W12: Phase 7 — v15f Boston US-adapter vs Phase-1 reference (overlapping bootstrap CIs);
                16 freshness probes deployed
```

## 10. Changes from v1 (review-driven)

1. **§4 Phoenix mapping**: removed nonexistent `phx_ucr_to_unified`; Phoenix now uses `nibrs_groupA_to_unified` with Phase 0 transition-date verification.
2. **§7a new**: dedicated subsection on spatial-uncertainty heterogeneity as transfer-test confound. Replaces v1's "down-weight optionally" with stratified reporting + UK-anonymization characterization + methods disclosure.
3. **§3 collinearity note**: 5-axis pct_minority structurally sums constituents (UK precedent at one axis less). Per-axis DIR fine; score-sum mechanically co-flags. Documented; not a blocker.
4. **Phase 1 v15f Boston reference**: re-run Boston under v15f_ensemble with UK conventions to build the validation reference. Phase 7 then compares US-adapter Boston to this reference via overlapping bootstrap CIs. Replaces v1's plucked 0.05 / 0.10 thresholds.
5. **Phase 0 expanded**: TBD-verify (8 cities, coordinate precision + Phoenix transition date) + all 9 mapping CSV files now built in Phase 0 before adapter builds begin. Was scattered across phases in v1.
6. **§5 Phase 4 Denver**: archive-once + delta-fetch (NOT daily snapshots of the rolling 5-year window).
7. **§2 schema**: added `source_license` column to events parquet for attribution propagation. Audit §11 licensing heterogeneity now surfaces in derived artifacts.
8. **§7c NIBRS transition table**: explicit per-city decision matrix. Discard pre-transition (SAN, Phoenix-pending) or use full window (all others).
9. **§6 matrix**: VERIFY Ph0 markers replace TBD verify for all 8 cities + Phoenix transition date.
10. **Phase 6 pre-step**: 5-axis DIR covariance check (one-time, ~30 min) before training to confirm proper-DIR identifiability.
