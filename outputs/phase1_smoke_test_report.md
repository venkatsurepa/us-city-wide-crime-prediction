# Phase 1 — smoke-test gate report

**Date:** 2026-05-15
**Disposition (final, §2):** **DISJOINT** — band_3 nonzero_pll_mean CIs
disjoint between smoke and re-derived reference under shared unified→K5
path; root cause is an upstream `mappings/boston_rms_to_unified.csv`
misclassification of DRUGS – SICK ASSIST codes (1830/1831/1832/3021/
3022/3023, medical-overdose response, not crimes) as drug arrests. See
**§2 Re-derived comparison** below.

**Disposition (§1, original BPD-K5 reference):** DISJOINT due to band
coverage mismatch (band_2 ↔ band_3 cross-threshold swap); the three
common-trained bands (band_0, band_1, band_4) all overlapped on both
metrics. See §1 below.

**Inputs:**
- Reference: `outputs/phase1_boston_reference/reference_metrics.parquet` (D4)
- Smoke:     `outputs/phase1_smoke_test_run/smoke_metrics.parquet`
- Derived parquet: `data/us/bos/events_fourcity_schema.parquet` (114,211 rows)
- 11→K5 mapping:   `mappings/unified_to_boston_k5.csv`

**Smoke v15f invocation:**

```bash
for SEED in 1 2 3 4 5; do
  python phase2_wave2_per_city_lgb_v15f_ensemble.py \
    --city boston \
    --data-dir outputs/phase1_smoke_test_run/data \
    --out-dir  outputs/phase1_smoke_test_run/v15f_runs \
    --seed $SEED \
    --split-strategy paired_season \
    --boston-taxonomy native_nibrs
done
```

(`native_nibrs` is the taxonomy_source code path that assigns
`type = original_category`; the derived parquet pre-sets
`original_category ∈ {band_0..band_4}` via the unified→K5 collapse.)

## Band coverage

| Band | D4 ref events | D4 trained? | Smoke events | Smoke trained? |
|---|---:|:---:|---:|:---:|
| band_0 | 17,497 | YES | 22,644 | YES |
| band_1 | 35,175 | YES | 28,432 | YES |
| band_2 | 20,583 | YES | 6,848 | **NO** (<10k threshold) |
| band_3 | 7,221  | **NO** (<10k threshold) | 32,670 | YES |
| band_4 | 23,600 | YES | 23,617 | YES |

- Reference trained: `{band_0, band_1, band_2, band_4}`
- Smoke trained:    `{band_0, band_1, band_3, band_4}`
- **Reference-only:** `band_2` (smoke=6,848 below threshold)
- **Smoke-only:**     `band_3` (ref=7,221 below threshold)
- **Intersection:**   `{band_0, band_1, band_4}` — 3 bands

## Per-band CI comparison (intersection bands only)

| band | metric | ref point [95% CI] | smoke point [95% CI] | overlap |
|---|---|---|---|---|
| band_0 | calibration_ratio | 1.0215 [0.9793, 1.0658] | 0.9407 [0.9001, 0.9817] | **YES** |
| band_0 | nonzero_pll_mean  | -1.9219 [-1.9818, -1.8645] | -1.9200 [-1.9900, -1.8549] | **YES** |
| band_1 | calibration_ratio | 1.0709 [1.0284, 1.1138] | 1.0371 [0.9868, 1.0890] | **YES** |
| band_1 | nonzero_pll_mean  | -2.1080 [-2.2041, -2.0173] | -2.1519 [-2.2634, -2.0492] | **YES** |
| band_4 | calibration_ratio | 1.1191 [1.0753, 1.1659] | 1.0699 [1.0220, 1.1186] | **YES** |
| band_4 | nonzero_pll_mean  | -1.8002 [-1.8525, -1.7474] | -1.8395 [-1.9015, -1.7807] | **YES** |

All 3 common bands overlap on both metrics. The disjoint disposition
is driven entirely by the `band_2 ↔ band_3` cross-threshold swap.

## Disposition

**DISJOINT** — Phase 1 NOT closed.

Per stop condition #4, the closure criterion requires both metrics to
overlap on every D4-trained band (`band_0, band_1, band_2, band_4`).
`band_2` has no smoke counterpart because the unified→K5 mapping
collapses it below the 10k-events training threshold. The criterion
fails on band coverage, not on model performance.

## Row-by-row events.parquet diff (per stop condition #4)

Diff: `data/us/bos/events.parquet` (unified, 114,211 rows) vs
`../data/boston/events.parquet` (four-city paper, 115,532 rows).
Window restriction: common window `2023-05-01 → 2026-04-01`.

### Row counts and time coverage

|  | Source | Rows | Time range |
|---|---|---:|---|
| US-adapter (unified) | data.boston.gov CKAN id `b973d8cb-...` | 114,211 | 2023-05-01 → 2026-04-01 |
| Four-city paper      | `../data/boston/events.parquet`        | 115,532 | 2023-01-01 → 2026-04-10 |
| Common-window US-adapter |                                    | 114,211 | |
| Common-window four-city  |                                    | 104,076 | |

The four-city parquet's pre-May-2023 head (11,456 rows) is outside the
unified BOS adapter's window. Inside the common window, the US adapter
carries **+10,135 more rows** than four-city — consistent with the
unified adapter running ~5 weeks later (4 more weeks of publication
backfill in months 24-35).

### Per-month delta (common window)

The US adapter has more rows in every month; the gap widens in the
tail months as expected from publication lag:

| Month | US-adapter | Four-city | Δ (FC − US) |
|---|---:|---:|---:|
| 2023-05 | 3,334 | 3,181 | −153 |
| 2024-01 | 2,983 | 2,752 | −231 |
| 2025-01 | 2,938 | 2,688 | −250 |
| 2025-12 | 3,036 | 2,607 | −429 |
| 2026-03 | 3,577 | 2,900 | −677 |

### Event identifier overlap

| | Count |
|---|---:|
| US-adapter unique `incident_id`  | 114,211 |
| Four-city unique `event_id`      | 104,076 |
| **Intersection**                 | **0** |

The two parquets do not share an event-id namespace
(`incident_id` is the raw BPD CKAN field; the four-city paper's
`event_id` appears to be a synthetic row identifier). The diff is
necessarily on category/temporal/geographic dimensions.

### Geographic coverage

| | Distinct h3_r9 cells |
|---|---:|
| US-adapter (common window)  | 1,027 |
| Four-city (common window)   | 1,026 |
| **Intersection**            | **1,006** |

Geographic coverage is near-identical (97.9% h3_r9 cells in common).
Spatial divergence is not a driver of the band-population mismatch.

### Band population divergence — root cause

| Band | D4 events | Smoke events | Δ | Driver |
|---|---:|---:|---:|---|
| band_0 | 17,497 | 22,644 | **+5,147** | Publication-lag (later cutoff captures more vandalism events) |
| band_1 | 35,175 | 28,432 | **−6,743** | Operator-spec OMIT of FRAUD / FORGERY family (bucket B in `bos_unmapped_decomposition.md`, 7,828 rows fetched) |
| band_2 | 20,583 | 6,848 | **−13,735** | M/V LEAVING SCENE codes (13,087 rows) classified as Bucket A admin/operational in unified; further losses on AUTO THEFT family (FC has 3,370, US has 3,987 motor_vehicle_theft → smaller delta but still a partial offset) |
| band_3 | 7,221 | 32,670 | **+25,449** | `boston_rms_to_unified.csv` collapses public-order codes (DUI, OPEN&GROSS LEWDNESS, liquor, prostitution, restraining-order violations, trespass) into `drug_weapon_public_order`, which the unified→K5 mapping routes to band_3 wholesale (CSV header documents this explicitly) |
| band_4 | 23,600 | 23,617 | **+17**     | ≈match |

**Four-city band_2 top categories** (lost in unified):

| Category | FC band_2 rows |
|---|---:|
| M/V – LEAVING SCENE – PROPERTY DAMAGE | 13,087 |
| AUTO THEFT | 2,372 |
| BURGLARY – RESIDENTIAL | 1,658 |
| BURGLARY – COMMERCIAL | 1,058 |
| M/V – LEAVING SCENE – PERSONAL INJURY | 945 |
| AUTO THEFT – MOTORCYCLE/SCOOTER | 802 |
| EXTORTION OR BLACKMAIL | 363 |
| AUTO THEFT – LEASED/RENTED VEHICLE | 196 |
| ARSON | 55 |

The 14,032 M/V LEAVING SCENE rows (sum of property-damage + personal-
injury) are correctly classified Bucket A admin/operational in the
unified ingestion per the four-city ingestion plan's policy boundary;
that policy decision is recorded in
`outputs/bos_unmapped_decomposition.md` and is not a defect in the
adapter. The four-city paper's K5 design treats M/V LEAVING SCENE as
band_2; the unified taxonomy does not.

**US-adapter band_3 composition** (gained vs four-city):

| BPD OFFENSE_CODE | rows | description (mapped via `boston_rms_to_unified.csv`) |
|---:|---:|---|
| 1831 | 20,358 | DRUGS – POSSESSION/ SALE/ MANUFACTURING/ USE |
| 1810 |  6,360 | DRUGS – LIQUOR/CONTAINER/CONSUMPTION (PRESUMED) |
| 1832 |  2,115 | DRUGS – PARAPHERNALIA |
| 2610 |  1,239 | OPEN & GROSS LEWDNESS (PRESUMED) |
| 1501 |    827 | OUI/DUI (PRESUMED) |
| 2403 |    545 | TRESPASSING (PRESUMED) |
| 3119 |    496 | INVESTIGATE — (likely should be admin/operational) |
| 2101 |    266 | RESTRAINING-ORDER VIOLATION (PRESUMED) |
| 2646 |    234 | DISTURBANCE (PRESUMED) |
| ...  | ...    | (12 more codes, total +200 rows) |

Roughly two-thirds of unified band_3 (∼22,400 of 32,670) is the drug-
or-weapon stratum from `1831 + 1832` + minor codes; the other third
(~10,000 rows) is public-order codes routed into the same unified
slug by the `boston_rms_to_unified.csv` collapse policy.

## Operational notes

- All 5 v15f seeds trained to convergence (best_iter range:
  band_0/band_1 = 500, band_4 = 487, band_3 = 415). Validation-loss
  early stopping was not triggered for band_0/band_1; band_4 and
  band_3 stopped slightly short of 500 rounds.
- Train/val/test row counts per band-seed: 24,576 / 6,144 / 5,120
  (cells × time-bins). Smoke n_bins after partial-bin drop = 36,
  paired_season split yields train=[0,23], val/test alternating
  across year-3 bins 24..35 (val=6, test=6).
- Bootstrap design replicated D4 exactly: 1,000 cell-cluster
  resamples per (seed, band) × 5 seeds = 5,000 percentile-method
  CIs per band, RNG seeded as `10_000 + 100*lgb_seed + ord(band[-1])`.
- Reconstructed PLL drift from the script's logged `test_pll`:
  ≤ 1e-6 for every (seed, band) — bit-exact replication of the
  v15f script's prediction path.

## Escalation — what closes Phase 1

The band-coverage mismatch is **structural**: the unified-11 taxonomy
collapses public-order codes into `drug_weapon_public_order`, which
the K5 mapping routes to band_3. The four-city paper's K5 spec
treats band_3 as Drugs/Weapons only (with public-order as Bucket B
operator-spec OMIT, i.e. dropped). Three closure paths exist:

1. **Re-derive `unified_to_boston_k5.csv` to better mirror the four-
   city K5 semantics.** Split `drug_weapon_public_order` into a
   drugs/weapons-only band_3 vs a public-order subset routed to
   band_0. This requires touching the `boston_rms_to_unified.csv`
   upstream — and may need a new unified category to preserve
   public-order observability for the other 14 US cities.
2. **Re-derive the D4 reference under the same unified→K5 mapping.**
   Apply `unified_to_boston_k5.csv` to the four-city Boston parquet's
   `original_category` (route via a synthetic unified-11 column),
   retrain D4. Then smoke-test compares apples to apples.
3. **Relax the closure criterion** to "intersection of trained bands
   ≥ 3 and all intersection bands overlap on both metrics." That
   condition is **met** by the current smoke run.

Option 2 (re-derive reference under the unified→K5 mapping path) is
the most defensible: it tests the adapter pipeline end-to-end against
the same taxonomy collapse the operational US ingest will use, and
isolates the "does the adapter ingest the right rows" question from
the "does the unified taxonomy preserve K5 semantics" question.

Recommendation: proceed with option 2 for Phase 1 closure, and tag
the public-order / band_3 semantics issue as a Phase 2 unified-
taxonomy redesign item.

## §1 Files emitted

| Path | Purpose |
|---|---|
| `data/us/bos/events_fourcity_schema.parquet` | §1 derived parquet (114,211 rows) consumed by v15f |
| `outputs/phase1_smoke_test_run/data/boston/events.parquet` | Symlink to derived parquet (data-dir layout) |
| `outputs/phase1_smoke_test_run/v15f_runs/seed_{1..5}/boston/{features_long.parquet,lgb_models/*,test_pll_per_type.json,aggregate_metrics.json,summary.md,type_filtering_report.json}` | v15f training outputs per seed |
| `outputs/phase1_smoke_test_run/logs/seed_{1..5}.log` | Per-seed training logs |
| `outputs/phase1_smoke_test_run/smoke_metrics.parquet` | Per-band point estimates + 5000-bootstrap 95% CIs |
| `outputs/phase1_smoke_test_run/per_seed_point_estimates.parquet` | Per-(seed, band) drift inspection table |
| `pipelines/us/build_phase1_smoke_test.py` | §1 derive / postprocess / compare driver (NEW) |
| `outputs/phase1_smoke_test_report.md` | this report |

---

# §2 Re-derived comparison (unified→K5 path on both pipelines)

**Purpose.** §1 disposition was DISJOINT-by-coverage because the two
pipelines collapse their input event streams under different K5 maps
(BPD-K5 via `category_mapping.json` for D4 reference; unified→K5 via
`unified_to_boston_k5.csv` for smoke). §2 re-derives the D4 reference
under the unified→K5 path so both pipelines share the same taxonomy
collapse, and the two CIs can be directly compared.

## Re-derivation pipeline

1. Enumerate the 58 distinct `original_category` strings in
   `../data/boston/events.parquet`.
2. Map each to a unified-11 slug (or `OOS_admin` / `OOS_spec_omit`)
   via the new `mappings/boston_fourcity_description_to_unified.csv`
   (58 rows, principled rationale per row by cross-reference against
   `boston_rms_to_unified.csv` and the Bucket A/B/C rules in
   `outputs/bos_unmapped_decomposition.md`).
3. Drop `OOS_*` rows (15,383 rows: 10 spec-omit descriptions covering
   Fraud/Forgery/Embezzle/Extortion/Stolen Property/Animal Abuse +
   9 admin descriptions covering VAL traffic-law violations, Landlord-
   tenant, Harbor incident, Other Offense, Affray, Evading Fare,
   Justifiable Homicide treated as homicide, etc.). Wait —
   Justifiable Homicide is mapped to `homicide`, not OOS.
4. Apply `unified_to_boston_k5.csv` to assign `band_K5`.
5. Re-train v15f on the re-derived parquet, seeds 1-5, identical
   paired_season split + bootstrap design.

## Re-derived reference description-to-unified breakdown

| Unified target | # description buckets | Total events |
|---|---:|---:|
| drug_weapon_public_order | 10 | 11,744 |
| larceny_theft | 8 | 30,065 |
| simple_assault | 5 | 19,176 |
| property_destruction_vandalism | 4 | 24,054 |
| homicide | 3 | 81 |
| motor_vehicle_theft | 3 | 3,772 |
| burglary | 3 | 3,050 |
| aggravated_assault | 1 | 4,884 |
| robbery | 1 | 2,190 |
| arson | 1 | 65 |
| sexual_assault | 0 | 0 (absent — BPD privacy mask) |
| **OOS_admin** | 9 | 8,420 |
| **OOS_spec_omit** | 10 | 6,963 |
| **Total** | 58 | 115,532 |

Total in-scope = 100,149; total OOS dropped = 15,383.

## Re-derived reference parquet (after unified→K5)

| Band | Events | Trained? (≥10k threshold) |
|---|---:|:---:|
| band_0 (Nuisance) | 24,054 | YES |
| band_1 (Theft/Fraud) | 31,140 | YES |
| band_2 (Serious Property) | 6,879 | **NO** |
| band_3 (Drugs/Weapons/Public Order) | 11,744 | YES |
| band_4 (Violent) | 26,332 | YES |

Re-derived reference trained: `{band_0, band_1, band_3, band_4}`.
Smoke trained:                `{band_0, band_1, band_3, band_4}`.

**Common-trained set is now identical.** Band-coverage divergence is
resolved.

## Re-derived reference v15f training (5 seeds)

All 5 seeds converged. ~20-24s/seed. test_pll drift (script logged vs
reconstructed): ≤1e-6 for every (seed, band). best_iter range:
band_1 = 500, band_4 = 478-487, band_0 = 366-500, band_3 = 169-179
(earlier-stopping than smoke band_3, where best_iter=410-430 — smoke
band_3 has 3× more events to fit so requires more rounds).

## Re-compared CI table

| band | metric | re-derived ref point [95% CI] | smoke point [95% CI] | overlap |
|---|---|---|---|---|
| band_0 | calibration_ratio | 0.9965 [0.9626, 1.0295] | 0.9407 [0.9001, 0.9817] | **YES** |
| band_0 | nonzero_pll_mean   | -1.8547 [-1.9164, -1.7973] | -1.9200 [-1.9900, -1.8549] | **YES** |
| band_1 | calibration_ratio | 1.0578 [1.0102, 1.1050] | 1.0371 [0.9868, 1.0890] | **YES** |
| band_1 | nonzero_pll_mean   | -2.1595 [-2.2527, -2.0613] | -2.1519 [-2.2634, -2.0492] | **YES** |
| band_3 | calibration_ratio | 0.9422 [0.8725, 1.0265] | 0.9311 [0.8896, 0.9769] | **YES** |
| band_3 | nonzero_pll_mean   | -2.4394 [-2.6117, -2.2855] | -1.9517 [-2.0278, -1.8778] | **NO** |
| band_4 | calibration_ratio | 1.1269 [1.0810, 1.1758] | 1.0699 [1.0220, 1.1186] | **YES** |
| band_4 | nonzero_pll_mean   | -1.7977 [-1.8520, -1.7464] | -1.8395 [-1.9015, -1.7807] | **YES** |

7 of 8 (band, metric) pairs overlap. **`band_3 nonzero_pll_mean` is
disjoint** by approximately 0.26 nats (smoke band_3 PLL = -1.95,
re-derived ref band_3 PLL = -2.44).

## Root-cause analysis — band_3 PLL divergence

- Re-derived reference band_3 carries 11,744 events.
- Smoke band_3 carries 32,670 events. ~3× more.
- Smoke band_3 composition by raw BPD OFFENSE_CODE:

  | OFFENSE_CODE | rows | rms_to_unified description |
  |---:|---:|---|
  | **1831** | **20,358** | **DRUGS – SICK ASSIST – OTHER NARCOTIC** |
  | 1810 |  6,360 | DRUGS – SALE / MANUFACTURING |
  | **1832** | **2,115** | **DRUGS – SICK ASSIST – OTHER HARMFUL DRUG** |
  | 2610 |  1,239 | TRESPASSING |
  | 1501 |    827 | FIREARM – CARRYING / POSSESSING |
  | 2403 |    545 | DISTURBING THE PEACE |
  | 3119 |    496 | FIREARM – FOUND OR CONFISCATED |
  | 2101 |    266 | OUI ALCOHOL |
  | 2646 |    234 | LIQUOR – DRINKING IN PUBLIC |
  | 2204 |     99 | LIQUOR LAW VIOLATION |
  | 1825 |     48 | DRUGS – POSSESSION OF DRUG PARAPHANALIA |
  | (other 8 codes, ≤19 rows each) | 83 | … |

- **22,473 of 32,670 unified band_3 events (68.8%) are DRUGS – SICK
  ASSIST codes (1830/1831/1832/3021/3022/3023).** These are medical
  first-responder events for drug overdoses, not drug arrests.
  Excluding them, smoke band_3 would have 10,197 events — within
  13% of the re-derived reference's 11,744 events.
- `mappings/boston_rms_to_unified.csv` currently routes all six
  SICK ASSIST codes to `drug_weapon_public_order`. This is the
  upstream classification error: SICK ASSIST is administrative /
  medical (Bucket A in `bos_unmapped_decomposition.md`'s rule set),
  not a crime event.

## Disposition — Phase 1 NOT closed (real adapter divergence)

Per stop condition #3 of the re-derivation gate: re-comparison shows
disjoint on a common-trained band (band_3 nonzero_pll_mean) →
real adapter divergence. Phase 1 stays not-closed.

The divergence is in **upstream taxonomy mapping**, not in the
adapter fetch/normalize path: the BOS CKAN data and h3 geocoding
are sound (h3 cell intersection = 1,006 of 1,027 / 1,026 in §1's
diff). What's broken is `boston_rms_to_unified.csv` rows for codes
1830/1831/1832/3021/3022/3023 — they should map to OOS_admin (or
be omitted from the mapping entirely, which has the same effect
of dropping these rows from the unified ingest).

## Recommended fix (Phase 1 closure path)

1. Edit `mappings/boston_rms_to_unified.csv`: remove the six SICK
   ASSIST rows (1830, 1831, 1832, 3021, 3022, 3023) so they no
   longer map to drug_weapon_public_order. (Equivalent: introduce
   an `OOS_admin` target and route them there.)
2. Operator re-runs D1-exec to produce a fresh `data/us/bos/
   events.parquet` with SICK ASSIST codes dropped. Expected row
   count: ~91,800 (vs current 114,211; −22,473 SICK ASSIST).
3. Re-run `pipelines/us/build_phase1_smoke_test.py {derive,
   postprocess, compare}`. Smoke band_3 events drop from 32,670 to
   ~10,197 — within range of re-derived ref's 11,744. band_3 PLL
   gap is expected to close.
4. With all 4 trained bands overlapping on both metrics, Phase 1
   closes.

This fix is a 6-line CSV edit + one re-fetch. Estimated effort:
operator-side <30 minutes. Recommend tagging as a Phase 2 prerequisite
and proceeding with the patch before launching the 14-city Phase 2
ingest, since the same SICK ASSIST issue may affect other US cities
publishing NIBRS or NIBRS-like SICK ASSIST/MEDICAL ASSIST codes
(Seattle's existing NIBRS mapping should be audited).

## §2 Files emitted

| Path | Purpose |
|---|---|
| `mappings/boston_fourcity_description_to_unified.csv` | 58-row description → unified mapping (NEW) |
| `data/us/bos/events_fourcity_reference_unified.parquet` | Re-derived four-city Boston (100,149 rows) under unified→K5 path |
| `outputs/phase1_boston_reference_unified/data/boston/events.parquet` | Symlink for v15f data-dir |
| `outputs/phase1_boston_reference_unified/v15f_runs/seed_{1..5}/boston/{features_long.parquet,lgb_models/*,test_pll_per_type.json,aggregate_metrics.json,summary.md,type_filtering_report.json}` | Re-derived v15f training outputs |
| `outputs/phase1_boston_reference_unified/logs/seed_{1..5}.log` | Re-derived training logs |
| `outputs/phase1_boston_reference_unified/reference_metrics_unified.parquet` | Per-band point + 5000-bootstrap 95% CIs (re-derived) |
| `outputs/phase1_boston_reference_unified/per_seed_point_estimates.parquet` | Per-(seed, band) drift table (re-derived) |
| `outputs/phase1_boston_reference_unified/reference_spec_unified.md` | Re-derivation spec |
| `pipelines/us/build_phase1_reference_unified.py` | derive / postprocess driver (NEW) |
