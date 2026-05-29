# DC D2 — unmapped OFFENSE decomposition

**Run timestamp:** 2026-05-16T23:25:53.918388+00:00

**Window:** `[2023-04-11, 2026-05-01)` (36 contiguous months prior to 2026-05-01, before 28-day partial-bin filter)

**FeatureServer base:** `https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/`

**Per-year layers fetched:** `/5` (2023), `/6` (2024), `/7` (2025), `/41` (2026)

**Mapping CSV:** `mappings/dc_offense_to_unified.csv` (v0, built 2026-05-17; 9 OFFENSE values covered)

## Totals

| Stage | Rows | % of window-filtered |
|---|---:|---:|
| Raw fetched | 85,233 | 100.00% |
| Mapped (kept after normalize + 28-day partial-bin) | 85,233 | 100.00% |
| **Out-of-scope (decomposed below)** | **0** | **0.00%** |

Note: the gap between (Mapped + OOS) and Raw fetched is the union of (a) 28-day partial-bin drop, (b) invalid lat/lng drops, (c) NaT timestamp drops. DC ingest at 2026-05-17 showed no rows in that gap — the window ended 2026-05-01 with April 2026 fully observed.

## Bucket decomposition

| Bucket | Definition | Rows | % of fetched |
|---|---|---:|---:|
| A | admin / operational (non-crime, correct to drop) | 0 | 0.00% |
| B | operator-spec OMIT | 0 | 0.00% |
| **C** | **genuine taxonomy gap** | **0** | **0.00%** |

## SCP gate

**Threshold:** bucket C < 5% of window-filtered events  
**Observed:** bucket C = **0.00%** (0 of 85,233)  
**Decision:** **PASS — bucket C < 5%**

## §4 keyword scan

**0 distinct codes / 0 rows flagged via §4 keyword scan.**

(none — Bucket C is empty)

## Bucket C — full inventory

(empty — every OFFENSE in raw is covered by the mapping CSV)

## Source-side filtering (Phase 2.2 methodology candidate)

DC's `FEEDS/MPD/FeatureServer` publishes only nine OFFENSE values:
HOMICIDE, SEX ABUSE, ROBBERY, ASSAULT W/DANGEROUS WEAPON, BURGLARY,
THEFT/OTHER, THEFT F/AUTO, MOTOR VEHICLE THEFT, ARSON. These map
to seven unified-11 categories: homicide, sexual_assault, robbery,
aggravated_assault, burglary, larceny_theft, motor_vehicle_theft, arson.
Four unified-11 categories are absent from the source: **simple_assault,
drug_weapon_public_order, property_destruction_vandalism, and arson is
near-empty (13 records over 36 months)**.

This is **source-side filtering**, methodologically distinct from
either kind of unmapped-code coverage gap (§4 cross-version drift
or §8.5 lookup-table staleness). The §3 bucket framework cannot
detect it: Bucket A/B/C decomposition is conditional on the source
presenting the row in the first place. Here MPD publishes only Part-I
(plus ADW) on this feed; everything else lives in separate (unpublished
to FeatureServer) feeds.

MIN exhibits the same property in a slightly different form (UCR Part-I
only, 10 categories, no drug/weapon/public-order). DC and MIN both
produce informative-but-truncated cohort participation: their per-type
Dirichlet posteriors will be empty on the four unrepresented categories,
and any cross-city analysis that touches those categories has to account
for it. **Methodology paper §8.6 candidate**: differential publication
scope is a noise-floor confound on the §7 transfer-test framework
distinct from spatial-uncertainty heterogeneity (§7a) — and should be
explicitly reported in the per-city participation matrix.

## Classification rules

Bucket A / Bucket B: no qualifying OFFENSE values exist in the source.
Every published OFFENSE maps directly to a unified-11 slug.

Bucket C only contains OFFENSE values observed in the raw fetch that
lack an entry in `mappings/dc_offense_to_unified.csv`. The mapping
CSV was built from groupBy stats inventory across all five per-year
FeatureServer layers (4, 5, 6, 7, 41) on 2026-05-17 — a new OFFENSE
value would land in Bucket C only if MPD added a new code post-build.
