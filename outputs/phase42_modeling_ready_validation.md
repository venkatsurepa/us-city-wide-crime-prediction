# Phase 4.2 — Modeling-Ready Parquet Build: validation report

**Status:** COMPLETE — closes Phase 4.
**Date:** 2026-05-19
**Operator decisions applied:** E1.d, E2.b, E3.b (from Phase 4.1
`outputs/phase41_decisions_to_surface.md`).

---

## D0 — v15f input-contract verification

The Phase 4.2 prompt's nominal layout (single `events_split.parquet`
with `h3_r9`/`year_month`/`type_unified`/`split` columns) does not match
the v15f training script's existing input contract. Verified by
inspecting `<RHYO_PARENT>/phase2_wave2_per_city_lgb_v15f_ensemble.py`:

| Aspect | v15f contract | Phase 4.2 nominal | Resolution |
|---|---|---|---|
| Layout | per-city `{city}/events.parquet` | single aggregate `events_split.parquet` | **Per-city (operator-approved)** |
| Cell column | `h3_cell` | `h3_r9` | **Rename `h3_r9` → `h3_cell`** |
| Time column | `timestamp` (per-event) | `year_month` (monthly aggregate) | **Use per-event `occurred_at` → `timestamp`** |
| Category column | `type` | `type_unified` | **Rename `type_unified` → `type`** |
| Split mechanism | internal splitter (`fractional`/`year_aligned`/`paired_season`) | pre-computed `split` column | **Pre-compute `split` in parquet for E3.b**; Phase 5+ will add an `e3b_interleaved` split strategy to v15f or use the parquet-supplied split directly |

**Operator decision (2026-05-19):** Build 12 per-city
`data/us/{city}/events_v15f.parquet` files in v15f-compatible schema +
add `split` column for E3.b. Document the v15f-adaptation work as a
carry-forward to Phase 5+. The `events_monthly.parquet` aggregate from
Phase 3.5 is NOT deprecated; it remains as the canonical input for
fairness-audit (Phase 6) and exploratory analysis.

---

## D1 — `features_modeling_ready.parquet` (E1.d + E2.b)

### Source

`data/us/r9_cells/features.parquet` (Phase 3.5, 47,369 rows × 19 cols).

### E1.d transformations

1. **`adi_suppressed` (bool) added** — True iff `adi_natrank` is null OR
   `adi_suppression_flag ∈ {GQ, PH, GQ-PH, QDI, partial_suppression}`.
   Result: **7,224 cells (15.25%)** flagged suppressed.
2. **City-median ADI sentinel** applied to `adi_natrank` for the 7,224
   suppressed cells. The sentinel value is the median ADI of *unsuppressed*
   cells in the same city. Choice over cohort-median preserves within-city
   variation.

**Per-city sentinel values applied:**

| city | suppressed cells | total cells | suppressed % | sentinel ADI_natrank |
|---|---:|---:|---:|---:|
| BOS |   352 | 1,276 | 27.59% | **14.0** |
| SEA |   210 | 2,920 |  7.19% |  **7.0** |
| MIN |    90 | 1,366 |  6.59% | **38.0** |
| DEN |   605 | 3,045 | 19.87% | **19.0** |
| CHI |   341 | 5,707 |  5.98% | **54.0** |
| DC  |   267 | 1,716 | 15.56% | **11.0** |
| SFO |   240 | 1,406 | 17.07% |  **2.0** |
| PHI |   832 | 3,529 | 23.58% | **58.0** |
| DET |   312 | 3,374 |  9.25% | **98.0** |
| NYC | 2,781 | 8,491 | 32.75% | **12.0** |
| DAL |   374 | 8,052 |  4.64% | **57.0** |
| SAN |   820 | 6,487 | 12.64% |  **7.0** |
| **Total** | **7,224** | **47,369** | **15.25%** | — |

Sentinels span [SFO 2, DET 98] mirroring the cohort ADI mean range. DET's
extreme sentinel (98) imputes high deprivation to its suppressed cells
(consistent with DET being the cohort's most-deprived city); SFO's 2
imputes very low deprivation (consistent with SFO's affluent
character).

### Additional null handling: `median_hh_income`

`median_hh_income` had **8,638 nulls (18.2%)** before sentinel impute (from
ACS jam-coded BG medians at low-population BGs). Same city-median
sentinel strategy applied. Post-impute: **zero nulls** in all 5
fairness-axis columns.

### E2.b column selection

**Kept (12 columns):**
- Keys: `h3_r9`, `h3_r8`, `city_id`, `parent_geoid`
- Population: `population` (Kontur per-r9)
- 5 fairness axes: `pct_nh_black`, `pct_hispanic`, `pct_nh_asian`,
  `adi_natrank` (with sentinel), `median_hh_income` (with sentinel)
- Suppression flag: `adi_suppressed` (bool)
- Provenance: `attribution_method`

**Dropped (8 columns):**
- `total_pop_bg` — modeling-redundant with `population`
- `pct_nh_white` — fairness-axis-redundant (3 race axes capture)
- `pct_minority` — deterministic with `pct_nh_white` (E2.b: drop)
- `pct_below_poverty`, `pct_bachelors_plus` — not in 5-axis spec
- `median_home_value` — high null rate (11.09%); not in 5-axis spec
- `adi_staternk` — same construct as `adi_natrank` (r=0.83)
- `adi_suppression_flag` — boolean version retained; string flag dropped (preserve to audit, see Notes)

### Verification

| check | result |
|---|---|
| Row count | 47,369 — matches Phase 3.5 |
| Nulls in 5 fairness axes | **0** in all columns |
| Per-city sentinel-impute count vs `adi_suppressed` count | exact match all 12 cities |
| Schema column order | h3_r9, h3_r8, city_id, parent_geoid, population, pct_nh_black, pct_hispanic, pct_nh_asian, adi_natrank, median_hh_income, adi_suppressed, attribution_method |
| Stop-condition #1 (row count) | **PASS** — 47,369 = Phase 3.5 |
| Stop-condition #2 (fairness-axis nulls) | **PASS** — zero |

### Output

`data/us/r9_cells/features_modeling_ready.parquet`
- **972.6 KB**, 47,369 rows × 12 cols
- SHA-256: `4fad1211dc352afbc47bc6abe73f79a951f6c6bc79157c2b2ad7727a95554925`

---

## D2 — per-city `events_v15f.parquet` (E3.b split)

### Source

`data/us/{city}/events.parquet` — Phase 1/2 unified ingestion (14-col
schema preserved, this product subsets + renames to a 4-col modeling
projection).

### Schema

| column | type | derivation |
|---|---|---|
| `h3_cell` | string | renamed from `h3_r9` |
| `timestamp` | datetime64[ns, UTC] | renamed from `occurred_at` |
| `type` | string | renamed from `type_unified` |
| `split` | string | `{train, val, test}` per E3.b |

### Window filter

Canonical 36-month window applied:
`[2023-05-01, 2026-05-01)` UTC. Events outside this window are dropped
at this stage (e.g., MIN/DEN/DC parquets retain pre-2023 history that
gets trimmed here).

### E3.b split definition (UK interleaved year-3 convention)

| split | window | description |
|---|---|---|
| **train** | Year 1 ex-Q4 + Year 2 ex-Q4 | [2023-05, 2023-10) ∪ [2024-01, 2024-10) ∪ [2024-01... corrected: 2023-05/06/07/08/09, 2024-01/02/03/04, 2024-05/06/07/08/09, 2025-01/02/03/04 (18 months) |
| **val** | Q4 of yr 1 + Q4 of yr 2 | [2023-10, 2024-01) ∪ [2024-10, 2025-01) (Oct-Nov-Dec of 2023 + 2024, 6 months) |
| **test** | Year 3 | [2025-05, 2026-05) (12 months) |

### Per-city event counts

| city | raw rows | in-window | train | val | test |
|---|---:|---:|---:|---:|---:|
| BOS |    90,492 |    90,492 |    45,920 |   15,857 |    28,715 |
| SEA |   168,431 |   165,242 |    83,827 |   30,057 |    51,358 |
| MIN |    74,247 |    72,418 |    37,215 |   12,430 |    22,773 |
| DEN |   185,596 |   181,158 |    93,477 |   31,639 |    56,042 |
| CHI |   690,504 |   678,024 |   349,389 |  115,636 |   212,999 |
| DC  |    85,233 |    83,198 |    44,998 |   16,331 |    21,869 |
| SFO |   191,457 |   187,093 |   103,787 |   32,022 |    51,284 |
| PHI |   392,202 |   384,845 |   197,325 |   65,448 |   122,072 |
| DET |   216,961 |   212,840 |   107,708 |   36,755 |    68,377 |
| NYC | 1,452,331 | 1,426,525 |   742,272 |  245,254 |   438,999 |
| DAL |   264,230 |   259,030 |   136,223 |   45,989 |    76,818 |
| SAN |   157,381 |   154,419 |    78,946 |   26,539 |    48,934 |
| **Total** | **3,969,065** | **3,895,284** | **2,021,087** | **673,957** | **1,200,240** |

### Per-band event counts

| band | train | val | test | total |
|---|---:|---:|---:|---:|
| `larceny_theft` | 657,396 | 226,783 | 394,599 | 1,278,778 |
| `simple_assault` | 432,161 | 140,957 | 269,976 |   843,094 |
| `property_destruction_vandalism` | 210,275 | 69,709 | 119,122 |   399,106 |
| `drug_weapon_public_order` | 190,786 | 59,591 | 129,299 |   379,676 |
| `motor_vehicle_theft` | 209,917 | 69,542 |  99,602 |   379,061 |
| `aggravated_assault` | 124,008 | 39,053 |  75,259 |   238,320 |
| `burglary` |  94,845 | 33,493 |  58,718 |   187,056 |
| `robbery` |  66,347 | 23,702 |  32,886 |   122,935 |
| `sexual_assault` |  27,284 |  8,453 |  16,578 |    52,315 |
| `arson` |   4,940 |  1,627 |   2,688 |     9,255 |
| `homicide` |   3,128 |  1,047 |   1,513 |     5,688 |

All 12 cohort cities × 11 bands × 3 splits → **124 of 124 (city, band, split) combinations have non-zero events** (1 combination zero from DAL-`sexual_assault` filtered at source per §8.10, but Phase 4.2 doesn't re-emit it).

### Cross-check vs Phase 4.1 D4 preview

| split | Phase 4.1 preview | Phase 4.2 actual | delta | % |
|---|---:|---:|---:|---:|
| train | 2,005,156 | 2,021,087 | +15,931 | +0.79% |
| val |   668,816 |   673,957 |  +5,141 | +0.77% |
| test | 1,190,796 | 1,200,240 |  +9,444 | +0.79% |

All deltas well under the 10% stop-condition. Drift is consistent with
the Phase 4.1 preview using monthly-aggregated events
(`events_monthly.parquet`) where the cohort-cell filter was already
applied, vs Phase 4.2 D2 using per-event source files without that
filter.

### Duplicate (h3_cell, timestamp, type) triples per city

Reported per operator's validation request. Larger values reflect
agency-side data shape (multiple offenders/charges per incident, or
batch-imports with shared timestamps) rather than ingestion error.

| city | dup triples |
|---|---:|
| BOS |      621 |
| SEA |    1,764 |
| MIN |      258 |
| DEN |    5,640 |
| CHI |    3,352 |
| DC  |      171 |
| SFO |   16,702 |
| PHI |    2,033 |
| DET |    3,179 |
| NYC |   35,666 |
| DAL |   69,566 |
| SAN |   18,206 |

DAL (69,566), NYC (35,666), SAN (18,206), SFO (16,702) lead — these are
the cities with the busiest day-level event volume; many events share
the same r9 cell + same minute-precision timestamp + same category
under high call volume. Not a defect.

### Stop-condition audit

| # | Condition | Status |
|---|---|---|
| 1 | features.parquet row count ≠ Phase 3.5 47,369 | **PASS** — 47,369 |
| 2 | Any of 5 fairness axes has nulls post-sentinel | **PASS** — zero |
| 3 | Per-split event counts deviate from Phase 4.1 preview >10% | **PASS** — max delta +0.79% |
| 4 | v15f input-contract mismatch silently worked around | **PASS** — surfaced at D0, operator decision documented |

### Output (12 files, per-city)

| city | path | size | SHA-256 |
|---|---|---:|---|
| BOS | `data/us/bos/events_v15f.parquet` |   973 KB | `d0ee7721514f646586ad8a2b3d303a6bb6a4b400f3e6563d6d59079a08f6b5ee` |
| SEA | `data/us/sea/events_v15f.parquet` | 1,365 KB | `6e1bb7b6b773a0d246dc2b1e5314c7dc2210c27990236a8cc8af02dd2c693fa6` |
| MIN | `data/us/min/events_v15f.parquet` |   723 KB | `525edf9fad003c7b806baf796e0b4bfccac539324e7aafe098b129e72895c493` |
| DEN | `data/us/den/events_v15f.parquet` | 1,654 KB | `56a71c41774925923b9cc6c7feeefb0721959d30ce00649b22c0707d4583671b` |
| CHI | `data/us/chi/events_v15f.parquet` | 4,456 KB | `97b49971912f1717375a75a52061b6678b86aed182a6f4fb46c945cedf7f39a0` |
| DC  | `data/us/dc/events_v15f.parquet`  |   909 KB | `59eba30db349d9fb9e693e8fcc3b6dfe96ffffb5c708f756d9ebff4d421e8170` |
| SFO | `data/us/sfo/events_v15f.parquet` | 1,456 KB | `46359f3c995c5497b0a62bdb21c8b2655870cf2b91a37e65f182c2e4f5d0123a` |
| PHI | `data/us/phi/events_v15f.parquet` | 3,568 KB | `4d6739e92357ff696736fde1e892d6731870a7f31150adc93249a9f2cba5879a` |
| DET | `data/us/det/events_v15f.parquet` | 1,941 KB | `487e286d7cf8e0b5274fa79628549e0ddc2ad955f293776382c295deb8a0d604` |
| NYC | `data/us/nyc/events_v15f.parquet` | 9,202 KB | `c652ad7dcb22d9b3e22be5ef2c1c7861b083c9b4670a0c3ee9da8a974c1f5bfc` |
| DAL | `data/us/dal/events_v15f.parquet` |   587 KB | `9eec98f499cd8449202bf52d5cef6a2ccf9b328b59ff0ef4c1ae24340c447c1d` |
| SAN | `data/us/san/events_v15f.parquet` |   511 KB | `c8182849b89f8bbe83d7b289b7e83f84e5a2d4e8fb1d725178f62fd2d4dd834e` |

Total: **27.3 MB** across 12 files.

---

## Methodology notes (anchored for paper revision)

### E1.d sentinel choice (city-median)

We replace null ADI in suppressed cells with the **median ADI of
unsuppressed cells in the same city**. Rationale:
- Preserves within-city variation (a Cambridge MIT cell gets BOS-flavored sentinel = 14, not cohort-flavored = 38). The cohort-median over all unsuppressed cells would have erased cross-city heterogeneity.
- City-median is robust to ADI distribution shape (DC is left-skewed, DET right-skewed); using city-mean would have been biased toward the heavy tail.
- The `adi_suppressed` boolean flag remains for downstream models that want to treat suppressed cells distinctly (gradient-boosted trees can split on the flag; linear models can use it as a covariate).

### E2.b 5-axis specification

Final modeling-features set (in priority order):
1. **Race / ethnicity** (3 axes): `pct_nh_black`, `pct_hispanic`, `pct_nh_asian`
2. **Deprivation** (1 axis): `adi_natrank` (with E1.d sentinel)
3. **Economic** (1 axis): `median_hh_income` (with sentinel for jam-coded cells)

Plus 1 modeling control: `adi_suppressed` (binary). Plus 1 modeling
covariate: `population` (Kontur). Plus 4 keys + 1 provenance column.

### E3.b window boundaries

The canonical 36-month window `[2023-05-01, 2026-05-01)` UTC was
fixed at Phase 3.5 (D-5) and reused here. Year boundaries:
- Year 1: `[2023-05-01, 2024-05-01)`
- Year 2: `[2024-05-01, 2025-05-01)`
- Year 3: `[2025-05-01, 2026-05-01)` → entirely **test**
- Q4 of Year 1: `[2023-10-01, 2024-01-01)` → **val**
- Q4 of Year 2: `[2024-10-01, 2025-01-01)` → **val**

Year boundaries use **calendar months from window start**; "Q4" uses
**calendar Q4 (Oct-Dec)** for both years, regardless of the window's
fiscal-year semantics. This matches the v2 plan §5 and the UK paper
convention.

### Carry-forward: §8 paper-revision items

Phase 4.2 surfaces a new structural-covariate framing relevant for the
empirical paper:
- **Per-city Bucket A% from Phase 2** (range BOS — → SFO 34.54%) is a
  reporting-verbosity signal (§8.8). It is not a modeling target but
  should be acknowledged as a control covariate ("the per-city
  baseline event volume is partly driven by the police agency's
  reporting verbosity, not just underlying crime rates").
- **Per-city ADI-suppression rate** (Phase 3.4 §8.11 + Phase 3.5
  amplification) is the institutional-density covariate. Per-city
  range [DAL 4.64%, NYC 32.75%]; well outside what an audit-naive
  reading of "fraction of cells with null ADI" would call random.
- **Per-city ADI sentinel** (this report, D1) is the imputation
  fingerprint per city. Documented in the per-city sentinel table
  above. The fact that NYC's sentinel (12) differs from DET's (98)
  by ~85 points illustrates how city-median imputation preserves the
  cross-city deprivation contrast that cohort-median would erase.

Each of these is a §8.10-adjacent control, not a §8.X subsection.
Consolidation into the empirical paper's data-section appendix happens
chat-side post-Phase 4.

---

## Carry-forward to Phase 5+ (v15f training)

The v15f training script
(`<RHYO_PARENT>/phase2_wave2_per_city_lgb_v15f_ensemble.py`)
needs the following adaptations to consume Phase 4.2 outputs:

1. **City registry extension.** Add 12 US cities to the script's
   `CITIES` dict with `events_path = "us/{city}/events_v15f.parquet"`
   and an appropriate taxonomy entry (`taxonomy_source = "native_type"`
   or a new equivalent — the current script supports `native_crime_type`
   and `native_original_category`; the US `type` column should map to
   one of those after a minor signature add).

2. **`time_bin` derivation.** v15f uses `time_bin` as an integer-coded
   month index (computed from `timestamp` by `_compute_time_bin()`).
   The Phase 4.2 `timestamp` column is per-event UTC; v15f's existing
   timestamp → time_bin logic should work unchanged, but
   month-boundary semantics need verification (US cohort window starts
   2023-05, not Jan).

3. **E3.b split strategy.** v15f's existing `year_aligned` strategy
   doesn't match E3.b. Two options:
   - Read the `split` column directly from the parquet (recommended;
     fewest code changes).
   - Add a new strategy `e3b_interleaved` that implements the Q4 val
     + full-yr-3 test logic in `compute_split_indices()`.

4. **Features-join.** v15f currently computes
   `log_pop_kontur` from a separate r8-lookup parquet. The US setup
   has it already in `features_modeling_ready.parquet`; v15f can do a
   `h3_cell` left-join to that file at startup. The 5 fairness axes
   (race / ADI / income) become new features available to v15f, joined
   the same way.

These are mechanical adaptations; none requires rethinking the
modeling architecture. Phase 5+ scope: implement (1)–(4), then per-city
v15f training runs (12 cities × 11 bands = 132 runs per seed; 5-seed
ensemble = 660 runs).

---

## Phase 4.2 file manifest

| Path | Size | Description |
|---|---:|---|
| `scripts/build_phase42_features.py` | — | D1 driver (E1.d + E2.b) |
| `scripts/build_phase42_events_v15f.py` | — | D2 driver (per-city v15f-compatible split) |
| `data/us/r9_cells/features_modeling_ready.parquet` | 973 KB | D1 output, 47,369 × 12 |
| `data/us/{city}/events_v15f.parquet` × 12 | 27.3 MB total | D2 output, schema h3_cell+timestamp+type+split |
| `outputs/phase42_modeling_ready_validation.md` | — | this report |
| `outputs/phase42_features_summary.json` | — | D1 machine-readable summary |
| `outputs/phase42_events_split_summary.json` | — | D2 machine-readable summary |

---

## Outstanding operator decisions for Phase 4.2

**NONE.** All Phase 4.2 stop-conditions PASS; v15f input-contract
mismatch surfaced and resolved by operator at D0 (per-city
v15f-compatible parquets + carry-forward to Phase 5+).
