# Appendix M-A — Mapping CSV Audit Reports per City

Per-city offense-code → unified-taxonomy mapping audit for the 12-city
cohort. Bucket definitions: **A** = mapped-then-dropped (administrative /
non-crime), **B** = OOS_spec_omit (Group-B-style incident-level codes
held out of the unified taxonomy), **C** = unmapped (must be 0 to pass
the SCP gate). Source: `pipelines/us/registry/cities.json` +
`mappings/*.csv` + Phase 0-2 verification records.

| Field | Meaning |
|---|---|
| Platform | adapter family used to ingest |
| Code system | source offense-code taxonomy |
| Mapping CSV | `mappings/` file |
| Normalized rows | events in 36-month window after normalization |
| A% / B% / C% | per-bucket share of fetched rows |

---

### BOS — Boston

- **Platform:** CKAN (`data.boston.gov`) • **Code system:** BPD Mark43 RMS codes • **Mapping:** `boston_rms_to_unified.csv`
- **License:** Analyze Boston Open Data • **Spatial uncertainty:** 30 m (point) • **Cadence:** daily
- **Notes:** Methodological anchor (four-city-paper precedent). Mark43 RMS from Sep 2019. The "17 most material" audit-revised mappings established the unified-taxonomy crosswalk reference used by all later cities. Bucket C 0.00% at Phase 1.

### CHI — Chicago

- **Platform:** Socrata (`ijzp-q8t2`) • **Code system:** IUCR (city-specific, NOT NIBRS) • **Mapping:** `chi_iucr_to_unified.csv` (v3, post c7ck-438e gap extension)
- **License:** City of Chicago Data Terms • **Spatial uncertainty:** 100 m (block-level) • **Cadence:** daily (7-day lag)
- **Normalized:** 690,504 • **C%:** 0.00% • **Notes:** IUCR codebook drift required a v3 mapping extension after the Phase 2.1 gap audit; addresses block-level only.

### DAL — Dallas

- **Platform:** Socrata (`qv6i-rri7`) • **Code system:** raw NIBRS Group A (`nibrs_code`) + DPD RMS custom schema (~88 fields) • **Mapping:** `dal_offense_to_unified.csv` (63 codes)
- **License:** Dallas Open Data • **Spatial uncertainty:** 30 m (9-decimal lat/long) • **Cadence:** daily
- **Normalized:** 264,230 • **A% / B% / C%:** 32.90 / 2.42 / 0.00 • **Notes:** Group B 90A-Z + 999 DPD sentinel + null nibrs_code (~2,943 rows) → OOS_admin. **`sexual_assault` filtered at source** (§8.10) — zero events. Month-chunked fetch (deep-`$offset` ReadTimeouts).

### DC — Washington

- **Platform:** ArcGIS Feature Service (`maps2.dcgis.dc.gov`) • **Code system:** MPD custom OFFENSE field (Part-I-equivalent only) • **Mapping:** `dc_offense_to_unified.csv` (9 codes, 1:1 in-taxonomy)
- **License:** DC Public Domain • **Spatial uncertainty:** 80 m (block-level) • **Cadence:** daily
- **Normalized:** 85,233 • **A% / B% / C%:** 0.00 / 0.00 / 0.00 • **Notes:** Per-year FeatureServer layers (DCAT layer ids 4/5/6/7). UCR Part-I-only publisher → 7/11 category participation (§8.6). 2 of 11 bands trainable at 10K.

### DEN — Denver

- **Platform:** ArcGIS Feature Service (`ODC_CRIME_OFFENSES_P`) • **Code system:** DPD OFFENSE_TYPE_ID slugs (173 distinct) • **Mapping:** `den_offense_to_unified.csv`
- **License:** Denver Open Data • **Spatial uncertainty:** 100 m • **Cadence:** daily (rolling 5-yr window → archive-once + delta-fetch)
- **Normalized:** 185,596 • **C%:** 0.00% • **Notes:** Consolidated city-county; FeatureServer URL resolved via Hub DCAT.

### DET — Detroit

- **Platform:** ArcGIS Feature Service (`RMS_Crime_Incidents_YYYY`) • **Code system:** MICR/NIBRS via Michigan State Police • **Mapping:** `det_offense_to_unified.csv` (32 codes)
- **License:** Detroit Open Data • **Spatial uncertainty:** 55 m (180-ft random street-segment offset) • **Cadence:** daily
- **Normalized:** 216,961 • **A% / B% / C%:** 5.98 / 12.56 / 0.00 • **Notes:** Per-year FS items from DCAT; endpoint migrated from data.detroitmi.gov.

### MIN — Minneapolis

- **Platform:** ArcGIS Feature Service (`Police_Incidents_<YYYY>`) • **Code system:** MPD UCR Part I (01-10) only — NOT NIBRS • **Mapping:** `min_offense_to_unified.csv`
- **License:** Minneapolis Open Data • **Spatial uncertainty:** 100 m (hundred-block) • **Cadence:** daily
- **Normalized:** 74,247 • **C%:** 0.00% • **Notes:** Drug/weapon/public-order + property-destruction NOT published (§8.6). 2 of 11 bands trainable at 10K.

### NYC — New York City

- **Platform:** Socrata (`qgea-i56i` historic + `5uac-w243` YTD union) • **Code system:** NYPD KY_CD/PD_CD • **Mapping:** `nyc_offense_to_unified.csv` (69 codes)
- **License:** NYC Public Domain • **Spatial uncertainty:** 50 m (midblock) • **Cadence:** annual (historic) + YTD
- **Normalized:** 1,452,331 • **A% / B% / C%:** 10.65 / 3.04 / 0.00 • **Notes:** Historic dataset ends prior-calendar-year-end; YTD fetched-then-unioned at adapter level. Largest cohort city; 9/11 bands trainable.

### PHI — Philadelphia

- **Platform:** Carto SQL (`incidents_part1_part2`) • **Code system:** PPD text_general_code • **Mapping:** `phi_offense_to_unified.csv` (30 codes)
- **License:** OpenDataPhilly • **Spatial uncertainty:** 100 m (hundred-block) • **Cadence:** daily
- **Normalized:** 392,202 • **A% / B% / C%:** 9.71 / 6.28 / 0.00 • **Notes:** Carto SQL passthrough; 31 distinct text codes; 8/11 bands trainable.

### SAN — San Diego

- **Platform:** BulkCSV (`seshat.datasd.org`, S3-fronted static site — NOT CKAN) • **Code system:** NIBRS `ibr_offense` • **Mapping:** `san_offense_to_unified.csv` (64 rows; thin NIBRS v2 overlay)
- **License:** ODC-PDDL • **Spatial uncertainty:** 80 m (block-level + geocode-status flag M/T/U) • **Cadence:** weekly
- **Normalized:** 157,381 • **A% / B% / C%:** 27.04 / 5.41 / 0.00 • **Notes:** Per-year bulk CSVs; U-geocode drop (4,903 rows); Group-B-as-incident-level pattern (§8.9). Bucket B highest in cohort (5.41%).

### SEA — Seattle

- **Platform:** Socrata (`tazs-3rd5`) • **Code system:** NIBRS Group A (`nibrs_offense_code`, retroactive 2008+) • **Mapping:** `nibrs_groupA_to_unified.csv` (shared base + v2 OOS_spec_omit expansion)
- **License:** Seattle Public Domain • **Spatial uncertainty:** 30 m • **Cadence:** daily
- **Normalized:** 168,431 • **Notes:** 24.4% unmapped pre-v2 (14 NIBRS codes added at v2). Rape/Murder excluded from spatial publication (small per-category mask). 5/11 bands trainable.

### SFO — San Francisco

- **Platform:** Socrata (`wg3w-h783`) • **Code system:** SFPD incident_category • **Mapping:** `sfo_offense_to_unified.csv` (50 codes)
- **License:** DataSF Public Domain • **Spatial uncertainty:** 100 m (intersection-anonymized, k≥12 premise rule) • **Cadence:** daily
- **Normalized:** 191,457 • **A% / B% / C%:** 34.54 / 4.40 / 0.00 • **Notes:** Consolidated city-county; highest Bucket A% in cohort (dispatch-ledger verbosity, §8.8); 6/11 bands trainable.

---

## Audit summary

- **Bucket C = 0.00% for all 12 cohort cities** — every adapter passes the SCP gate (no unmapped codes leak into the unified taxonomy).
- **Code-system heterogeneity:** raw NIBRS (SEA, SAN, DAL, DET via MICR), IUCR (CHI), UCR Part-I-only (MIN, DC), vendor RMS (BOS, DEN, SFO, PHI, NYC). The shared `nibrs_groupA_to_unified.csv` backbone serves SEA + SAN + DAL.
- **Two UCR Part-I-only publishers (MIN, DC)** participate in only 7/11 unified categories (§8.6) and train only 2/11 bands at the 10K threshold — the dominant per-city coverage constraint.
- **Per-city `notes`** in the registry preserve full Phase 0-2 verification provenance (DCAT discovery, schema oddities, host migrations, anonymization schemes).
