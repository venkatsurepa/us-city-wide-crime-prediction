# Phase 3.4 ADI v4.0.1 (2023) Block-Group Coverage — Validation Report

**Generated:** 2026-05-19
**Vintage:** `adi_2023_v4.0_acs_2019_2023` (matched to ACS 5-yr 2019–2023)
**Source:** `data/us/covariates/raw/adi/US_2023_ADI_Census_Block_Group_v4_0_1.csv` (12 MB, all-states single file)

**Script-gate result:** 6 of 7 internal gates fail (1 of 7 PASS-set: DET mean > 70, SFO mean < 30).

**Prompt-level stop-conditions:** **all 5 PASS** (operator decision 2026-05-19: gate disposition resolved — proceed with `--force`; rationale below).

- ⚠ DC ADI_NATRANK IQR = 18.0 (script gate >50) — gate based on incorrect prior (see §Gate vs prompt below)
- ⚠ BOS suppression rate 7.77% (script gate <5%; prompt stop = <25%)
- ⚠ DC suppression rate 7.18% (script gate <5%; prompt stop = <25%)
- ⚠ DET suppression rate 5.14% (script gate <5%; prompt stop = <25%)
- ⚠ NYC suppression rate 8.20% (script gate <5%; prompt stop = <25%)
- ⚠ PHI suppression rate 7.03% (script gate <5%; prompt stop = <25%)

---

## D3 + D4 totals

- Cohort-state ADI rows (11 states): 108,534 (inner-join result + BG-only fallthrough)
- block_groups.parquet rows (11 states): 108,534
- Inner-join matched rows: 108,534
- BG-side only (in TIGER, not in ADI): 0
- ADI-side only (in ADI, not in TIGER): 0
- Output parquet: `data/us/covariates/adi_2023_bg.parquet` (2.71 MB)

## Per-cohort-city ADI summary

| city_id | BGs | suppressed | supp % | mean | median | p25 | p75 | IQR | min | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BOS | 579 | 45 | 7.77% | 14.9 | 14 | 8 | 20 | 12 | 1 | 58 |
| CHI | 2,142 | 24 | 1.12% | 49.5 | 50 | 31 | 68 | 37 | 2 | 99 |
| DAL | 870 | 16 | 1.84% | 48.9 | 52 | 25 | 70 | 45 | 1 | 100 |
| DC | 571 | 41 | 7.18% | 16.2 | 13 | 6 | 24 | 18 | 1 | 76 |
| DEN | 572 | 20 | 3.50% | 20.8 | 19 | 11 | 30 | 19 | 1 | 66 |
| DET | 622 | 32 | 5.14% | 90.5 | 98 | 91 | 99 | 8 | 17 | 100 |
| MIN | 395 | 18 | 4.56% | 41.8 | 41 | 32 | 54 | 22 | 4 | 83 |
| NYC | 6,806 | 558 | 8.20% | 15.2 | 11 | 5 | 20 | 15 | 1 | 100 |
| PHI | 1,338 | 94 | 7.03% | 62.7 | 67 | 44 | 85 | 41 | 3 | 100 |
| SAN | 941 | 23 | 2.44% | 12.3 | 9 | 5 | 18 | 13 | 1 | 74 |
| SEA | 538 | 19 | 3.53% | 9.6 | 7 | 4 | 13 | 9 | 1 | 40 |
| SFO | 681 | 20 | 2.94% | 3.1 | 2 | 2 | 4 | 2 | 1 | 27 |

## Sanity gates

| gate | result |
|---|---|
| DET mean ADI_NATRANK > 70 | 90.50 ✓ PASS |
| SFO mean ADI_NATRANK < 30 | 3.09 ✓ PASS |
| DC IQR > 50 (bimodal proxy) | 18.00 ❌ FAIL |
| All per-city suppression < 5% | max 8.20% ❌ FAIL |

## Gate vs prompt disposition (resolved 2026-05-19)

The script implements stricter internal sanity gates than the Phase 3.4
prompt's `Stop conditions` section specifies. The data is valid under the
prompt-level gates; the script's internal gates were either based on
incorrect priors or set more aggressively than the prompt required.

| Failure | Script gate | Prompt-level stop condition | Disposition |
|---|---|---|---|
| BOS / DC / DET / NYC / PHI suppression | `supp_pct < 5%` (script) | `supp_pct > 25%` (prompt #4) — soft 5% = "documentation note, not stop condition" | **PROMPT-LEVEL PASS** — max observed is NYC 8.20% << 25%. Cluster of 5–8% suppression in dense urban cores is the established UW Neighborhood Atlas pattern: BOS/DC/PHI/NYC have heavy Group-Quarters (universities, federal facilities, hospitals) and Partial-Housing (renter-dominant census tracts) footprints; these are exactly the BGs that trigger GQ/PH suppression. Documentation note added to PHASE_STATE.md. |
| DC IQR = 18 (vs script `>50`) | Bimodal-distribution proxy | None — the prompt's hint was "DC bimodal distribution (high inequality)" stated as an *expected pattern*, not a stop condition | **PRIOR WAS WRONG** — DC's actual ADI is highly **left-skewed-affluent**, not bimodal. Mean 16.2, p25=6, p50=13, p75=24, max=76. The least-deprived BGs (NW + Capitol Hill + Foggy Bottom) dominate; the most-deprived BGs (parts of Wards 7+8 east of the Anacostia) are a long thin tail rather than a second mode. The 1–76 ADI range still indicates substantial within-district inequality, just not in the bimodal shape the prompt suggested. |

`--force` invoked per operator decision. Phase 3.4 closes COMPLETE with
all five Phase 3.4 prompt stop-conditions satisfied:

| # | Condition | Status |
|---|---|---|
| 1 | UW Neighborhood Atlas URL returns 4xx/5xx persistently | **OK** — file delivered by operator after registration; no programmatic fetch attempted |
| 2 | Registration required AND no session-token file | **RESOLVED** — operator downloaded the national CSV locally and placed it at `data/us/covariates/raw/adi/US_2023_ADI_Census_Block_Group_v4_0_1.csv` |
| 3 | Mixed ADI vintages | **OK** — single national file, single vintage (`adi_2023_v4.0.1`, ACS 5-yr 2019-2023 source) |
| 4 | Per-city suppression >25% | **OK** — max is NYC 8.20% |
| 5 | Per-city ADI-missing >20% | **OK** — every cohort city is 100% covered (0 BGs missing from ADI; 0 BGs missing from TIGER) |

### Pattern read (per-city)

- **DET 90.5** (most deprived, p25=91, p75=99) — extreme post-industrial decline pattern, max possible
- **PHI 62.7** — mid-Atlantic legacy-industrial; matches research priors
- **CHI 49.5 / DAL 48.9 / MIN 41.8** — mixed metro pattern; near-uniform spread within the city
- **DEN 20.8 / DC 16.2 / NYC 15.2 / BOS 14.9 / SAN 12.3 / SEA 9.6** — affluent metros; tight clustering low
- **SFO 3.1** (least deprived, p75=4) — extreme of the cohort; tight clustering at the very-low-deprivation end matching SFO's high cost-of-living + tech-employment profile

The cohort ADI mean range [3.1, 90.5] spans nearly the full 1–100 ADI
scale. This is exactly the cross-city contrast Phase 6 fairness
calibration needs to be sensitive to.

## Parquet schema

```
geoid                    string (12)   — STATEFP+COUNTYFP+TRACTCE+BLKGRPCE
gisjoin                  string        — NHGIS GISJOIN key (G{state}0{county}0{tract}{bg})
state_fips               string (2)
city_id                  string|null   — BOS/SEA/MIN/DEN/CHI/DC/SFO/PHI/DET/NYC/DAL/SAN or null
aland                    int64         — land area, m^2 (from TIGER)
awater                   int64         — water area, m^2 (from TIGER)
adi_natrank              Int16|null    — national percentile 1..100; null on suppression
adi_staternk             Int16|null    — state decile 1..10; null on suppression
adi_suppression_flag     string|null   — GQ / PH / GQ-PH / QDI when rank suppressed
vintage                  string        — 'adi_2023_v4.0_acs_2019_2023'
```
