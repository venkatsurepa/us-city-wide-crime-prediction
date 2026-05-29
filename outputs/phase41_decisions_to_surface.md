# Phase 4.1 D3 — Decisions to Surface for Operator Review

**Status:** awaiting operator review. No modeling-ready parquet has been
written; no method has been committed. This document lists 3 open
methodological decisions (E1, E2, E3) with the data evidence assembled
in Phase 4.1 (D1 + D2 + D4), pros/cons of each option, and a
recommended default for each.

**Date:** 2026-05-19
**Source data:** `data/us/r9_cells/features.parquet` (47,369 cells × 19 cols)
+ `data/us/r9_cells/events_monthly.parquet` (1.88M sparse rows)
+ inventory at `outputs/phase41_feature_inventory.md`
+ collinearity at `outputs/phase41_collinearity_analysis.md`
+ split preview at `outputs/phase41_split_preview.md`

---

## Decision E1 — ADI suppression handling for modeling

### Evidence assembled

- Cohort-wide ADI suppression: **15.25% of r9 cells** (Phase 3.5).
- Per-city range: **DAL 4.64%** → **NYC 32.75%** (BOS 27.59%, PHI 23.58% also above 20%).
- Structurally non-random: clusters in institutional BGs (universities, hospitals, large public-housing complexes, Tier-1 medical centers) per Phase 3.4 §8.11 + Phase 3.5 amplification.
- 5-flag taxonomy already on cells: `GQ` (Group Quarters), `PH` (Partial Housing), `GQ-PH` (both), `QDI` (Quality Data Issue), `partial_suppression` (area-weighted edge cells where some contributing BGs were suppressed but rank was imputed from non-suppressed contributors).
- Compound suppression (multi-null analysis): **4,564 cells (9.6%)** have ALL 5 socioeconomic + deprivation columns simultaneously null. These are cells in BGs where ACS itself failed to produce stable estimates (low-pop BGs) AND ADI was suppressed — typically zero-pop / pure-institutional cells.

### Options

| ID | Description | Pros | Cons |
|---|---|---|---|
| **E1.a** | Drop suppressed cells from modeling | Clean covariate; no imputation noise; no model-side decision about treatment | Loses 15.25% of urban cells (cohort), 32.75% in NYC; systematically removes institutional BGs (fairness concern — disparate impact on transient/student/patient populations); **violates Phase 3.5 D-1** (zero-event cells as first-class citizens) since institutional cells often have unusual event patterns worth modeling |
| **E1.b** | k-NN ADI imputation from r9 neighbors (h3.grid_disk, k=5–10) | Preserves all cells; spatial smoothness; standard approach | Imputation noise; **neighbors may also be suppressed** (institutional BGs cluster spatially — Harvard/MIT campuses adjoin each other; Columbia/Mt Sinai cluster on Upper West Side); requires fallback policy when neighbors are all suppressed |
| **E1.c** | City-mean ADI impute (replace null with city's pop-weighted mean) | Simple; preserves cells; deterministic | Loses within-city spatial granularity (a Cambridge MIT cell gets the same ADI imputation as a Roxbury cell — model can't tell them apart on the deprivation axis); biases downstream stratification |
| **E1.d** | Binary suppression flag + sentinel ADI value (e.g., `-1`) | Preserves cell; suppression effect modeled explicitly; tree-based learners can split on the flag | Linear learners need careful sentinel choice; adds an interactional feature; downstream interpretability suffers if the flag is correlated with other covariates |
| **E1.e** | Stratify modeling by suppression flag (separate models for suppressed vs non-suppressed) | Suppressed cells get their own model with appropriate covariate set; fairness-honest | Reduces effective sample size per stratum (BOS 27% / NYC 33% can support it; smaller cities cannot); doubles the v15f training cost; harder to compare predictions across strata |

### Recommendation

**E1.d (binary flag + sentinel) — recommended default.**

Rationale:
1. **Preserves Phase 3.5 D-1**: zero-event cells remain first-class.
2. **Matches the v15f gradient-boosted-tree (LightGBM) modeling lineage**
   from the UK paper — LightGBM handles `NaN` natively as a split path,
   so the sentinel-vs-flag distinction is partly cosmetic. A new boolean
   covariate `adi_suppressed` is the cleanest representation.
3. **Doesn't lose institutional cells** (E1.a's fairness problem) and
   doesn't conflate them with residential neighbors (E1.c's bias).
4. **Avoids the spatial-neighbor cascade** (E1.b's failure mode when
   institutional BGs cluster).
5. **Single-model, single-prediction** keeps Phase 6 fairness audit and
   Phase 7 ensemble simpler than E1.e's split-stratum approach.

E1.b can be added downstream as a Phase 6 robustness check ("does
imputation move the model's predictions in the suppressed cells?") but
it's not the primary covariate construction.

**Schema implication for Phase 4.2 modeling-ready parquet:**
```
adi_natrank:        float|null     (passthrough; null on suppressed cells)
adi_suppressed:     bool           (1 if adi_suppression_flag is non-null)
adi_suppression_flag: string|null  (carried for audit / Phase 6 stratification)
```

---

## Decision E2 — Fairness axis specification (5-axis)

### Evidence assembled

- UK paper used a 4-axis specification (white / non-white binary + 2
  SES axes per the documented intent).
- US cohort introduces a fifth meaningful demographic axis: **Hispanic
  ethnicity**, which is materially distinct from racial categorization
  (DAL 41.2%, CHI 30.0%, SAN 29.7%, DEN 27.7%, NYC 28.4% — see Phase
  3.3 summary).
- Race-share VIFs (computed in D2): **pct_nh_white 22.5, pct_nh_black
  24.1, pct_hispanic 15.4, pct_nh_asian 6.3** — all severe-to-moderate
  due to the fixed-sum constraint (race shares sum to ~100%). VIF
  alone doesn't disqualify them from fairness-axis use — fairness axes
  are *interpreted independently* even when correlated. But it does
  warn that using all 4 as separate covariates in feature-regression
  contexts (Phase 7) needs orthogonalization or regularization.
- **`pct_minority` = 100 - pct_nh_white** (r = -0.99 in D2) is
  deterministic; don't use it as a separate axis when pct_nh_white is
  present.
- **`median_home_value` vs `adi_natrank`** (r = -0.80) and
  **`median_hh_income` vs `pct_bachelors_plus`** (r = +0.76) confirm
  that SES axes have substantial collinearity. ADI compresses several
  SES dimensions into a single percentile; income + education are its
  components.

### Options

| ID | Axes | Rationale |
|---|---|---|
| **E2.a** | `pct_nh_black`, `pct_hispanic`, `pct_nh_asian`, `pct_minority`, `adi_natrank` | Direct extension of UK 4-axis with `pct_hispanic` added; ADI as deprivation axis. **Issue:** `pct_minority` is redundant with the per-race axes (r=-0.99 with `pct_nh_white`). |
| **E2.b** | `pct_nh_black`, `pct_hispanic`, `pct_nh_asian`, `adi_natrank`, `median_hh_income` | Drop `pct_minority`; use income as a second SES axis alongside ADI. |
| **E2.c** | `pct_nh_black`, `pct_hispanic`, `pct_nh_asian`, `pct_below_poverty`, `pct_bachelors_plus` | Demographic + concentrated-disadvantage proxies; drop ADI entirely (Phase 3.4 §8.12 bounded-percentile concern). |

### Recommendation

**E2.b — recommended default.**

Rationale:
1. **Three race/ethnicity axes are necessary** (pct_nh_black + pct_hispanic + pct_nh_asian) to characterize the US cohort cleanly. The four cohort cities with >25% Hispanic (DAL 41.2%, CHI 30.0%, SAN 29.7%, DEN 27.7%, NYC 28.4%) make Hispanic a first-class axis.
2. **Drop `pct_minority`** (E2.a's flaw): it's deterministic in `pct_nh_white` and the per-race axes already encode the disaggregated signal.
3. **Keep `adi_natrank`** rather than drop it (E2.c's choice). The bounded-percentile concern (Phase 3.4 §8.12) is real but moderate — DC's max ADI is 76 vs DET/NYC/PHI/DAL's 100. Reporting ADI bounds per city in Phase 6 alongside the axis value handles the concern; dropping ADI loses a methodologically-validated deprivation construct.
4. **Add `median_hh_income`** as the second SES axis. Income is more interpretable than `pct_bachelors_plus` for fairness audits (which typically frame disparities in dollars), and avoids the ADI ↔ education r = -0.72 collinearity (in D2). Income's collinearity with ADI is r = -0.72 — moderate but not enough to make them redundant; they capture different aspects of deprivation (income = current; ADI = neighborhood-level composite over time).
5. **The 5 axes are independently interpretable in Phase 6**: race breakdown by 3 components + neighborhood deprivation + household economic position.

**Open sub-question for Phase 6 (defer to Phase 6.1):** whether `adi_natrank` enters Phase 7 modeling directly or whether the binary `adi_suppressed` flag from E1.d is the modeling-side representation (in which case `adi_natrank` is for fairness reporting only).

---

## Decision E3 — Train / val / test split design

### Evidence assembled (from D4 split preview)

- Canonical 36-month window: **2023-05 → 2026-04** (inclusive).
- Total events in cohort: **3,864,768** (Phase 3.5 events_monthly sum).
- Year 1 (2023-05..2024-04), Year 2 (2024-05..2025-04), Year 3 (2025-05..2026-04).
- Per-year distribution (D4.2 in `phase41_split_preview.md`):
  - Year 1: ~1.27M events (33%)
  - Year 2: ~1.40M events (36%)
  - Year 3: ~1.19M events (31%)

### Options

| ID | Train | Validate | Test | Train/Val/Test event share |
|---|---|---|---|---|
| **E3.a** | Months 1–24 (yrs 1+2) | Months 25–30 (yr 3 H1) | Months 31–36 (yr 3 H2) | 69% / 17% / 14% |
| **E3.b** | Months 1–24 minus Q4 of yrs 1+2 | Q4 of yr 1 + Q4 of yr 2 | All of year 3 | 52% / 17% / 31% |
| **E3.c** | Random stratified by month | Random stratified by month | Random stratified by month | 70% / 15% / 15% (by event count) |

### Recommendation

**E3.b — UK interleaved year-3 convention — recommended default.**

Rationale:
1. **Matches the UK paper convention**, which is the modeling lineage
   this US replication is intended to extend. Reproducibility across the
   UK/US arm of the project is a first-order concern; methodological
   parity with the UK paper means downstream comparisons (Phase 7 v15f
   transfer-test, Phase 8 cross-country generalization) don't conflate
   the modeling-target choice with the city-cohort change.
2. **Test = all of year 3 (12 months, 1.19M events).** Honest
   out-of-sample evaluation: the model never sees Dec 2025 or any of
   2026 in train, and predicts the full last year. Larger and more
   diverse than E3.a's 6-month tail.
3. **Val = Q4 of yrs 1 + 2 (Oct-Nov-Dec 2023 + Oct-Nov-Dec 2024).**
   Captures Q4 seasonality patterns (holiday season + winter weather)
   that are otherwise unrepresented in the (yr-3-only) test set, while
   still being out-of-sample relative to the surrounding training
   months. The interleaved design is what differentiates this from a
   pure sequential split.
4. **Train = 24 months minus 6 Q4 months = 18 months (~52% of events).**
   Lower than E3.a/E3.c train share, but still ~2M events for a fitted
   model. Phase 7 v15f training has used similar train sizes in the UK
   work without underfitting.

**E3.a vs E3.b tradeoff:** E3.a uses more train data (24 months vs
18) but trains the model with knowledge of all Q4-2023 and Q4-2024
events, then asks it to predict a partial year-3 window. E3.b
withholds Q4 from train, sees Q4 in val (for early stopping +
hyperparameter selection), then evaluates full year-3 prediction. The
UK paper found E3.b's interleaved val gives more stable hyperparameter
selection because Q4 has distinct event patterns.

**E3.c (random stratified by month)** is rejected for the modeling-target
contract: it lets the model see its own future for each cell. Useful as
a Phase 6 sanity check ("is the model just memorizing cells?" — if E3.c
performance ≈ E3.b test performance, the model didn't learn temporal
structure) but not the primary split.

---

## Stop-condition summary

| # | Condition | Status |
|---|---|---|
| 1 | features.parquet columns/types inconsistent with Phase 3.5 schema | **PASS** — D1 inventory matches Phase 3.5 schema (19 cols, 47,369 rows, per-city counts exact) |
| 2 | Multi-collinearity reveals \|r\| > 0.95 for intended modeling covariates | **PASS w/ note** — only flagged pair is `pct_nh_white` ↔ `pct_minority` (r = -0.99), which is **deterministic by construction** (pct_minority = 100 - pct_nh_white). Documented in D2; modeling will drop `pct_minority` per E2.b recommendation. No other |r| > 0.95 pairs. |
| 3 | Decision options can't be enumerated cleanly | **PASS** — all 3 decisions (E1, E2, E3) enumerated with 3–5 options each |
| 4 | Agent has questions about scope/methodology | **PASS** — no scope-blocking ambiguity surfaced |

---

## What gets written when (Phase 4.2 deferred)

This document, alongside `phase41_feature_inventory.md`,
`phase41_collinearity_analysis.md`, and `phase41_split_preview.md`,
gives the operator the evidence to commit on E1, E2, E3. Phase 4.2
will:
1. Read the operator's E1 / E2 / E3 decisions.
2. Materialize `data/us/r9_cells/modeling.parquet` (per E1 + E2).
3. Materialize `data/us/r9_cells/{train,val,test}.parquet` (per E3).
4. Lock those products as Phase 5+ inputs.

**No modeling-ready parquet is written in Phase 4.1.**
