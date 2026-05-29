# Figure Assembly Pass — Deliverable Manifest

**Generated:** 2026-05-21 • **Generator:** `scripts/make_figures.py` (read-only
from existing parquet / appendix outputs; no modeling, no parquets modified).
**Renderer:** matplotlib 3.10.9 + seaborn 0.13.2 (Agg backend), pandas 3.0.2,
numpy 2.4.4, networkx 3.6.1 (not required — diagrams use matplotlib Patches).

8 figures (5 empirical + 3 methodology) × 2 formats (PNG @ 300 dpi raster +
PDF vector) = **16 files**. All files < 5 MB (largest 274 KB).

---

## Style / venue-formatting specification

| Property | Value |
|---|---|
| Color palette (categorical) | seaborn **`colorblind`** (colorblind-safe) |
| Palette (sequential, E.5 bar intensity) | seaborn **`crest`** |
| Heatmap diverging (E.3 bias) | matplotlib **`RdBu_r`** (centered at 0) |
| Heatmap discrete (E.4 difficulty 0/1/2/3+) | green→yellow→orange→red (`#1a9850`/`#fee08b`/`#fc8d59`/`#d73027`) |
| Font family | DejaVu Sans (only sans-serif on host; substitute Helvetica/Arial at venue stage) |
| Base font size | 8 pt (titles 9–10, ticks 6–7) |
| DPI | 300 (PNG raster + figure) |
| PDF font embedding | TrueType (`pdf.fonttype = 42`) — text remains editable/selectable |
| Single-column width | ~3.5–5 in | 
| Full-width | ~7 in |

---

## File manifest (size + SHA-256 prefix)

| Figure | Format | Bytes | SHA-256 (first 16) |
|---|---|---:|---|
| fig_e1_calibration_forest | PNG | 231,223 | `e45d81e94808a334` |
| fig_e1_calibration_forest | PDF | 33,290 | `67e26d2e2c133711` |
| fig_e2_per_axis_overall | PNG | 66,299 | `4e9721ce9beb136a` |
| fig_e2_per_axis_overall | PDF | 13,222 | `46b0f65ace2e7d58` |
| fig_e3_mv_theft_axis_heatmap | PNG | 215,159 | `ea5aa8f978b8443a` |
| fig_e3_mv_theft_axis_heatmap | PDF | 36,452 | `f97ddef50144f1f8` |
| fig_e4_transfer_difficulty_heatmap | PNG | 178,948 | `06fe2ea904879e56` |
| fig_e4_transfer_difficulty_heatmap | PDF | 19,874 | `9c10cd24095155f1` |
| fig_e5_per_target_ranking | PNG | 77,451 | `9173a3d03c0e3802` |
| fig_e5_per_target_ranking | PDF | 21,060 | `35d8a3be4410f5dd` |
| fig_m1_bucket_abc_per_city | PNG | 109,731 | `e7be27876184bdac` |
| fig_m1_bucket_abc_per_city | PDF | 23,898 | `189449066ab991d7` |
| fig_m2_adapter_quality_flow | PNG | 169,922 | `76f03f91d35011bd` |
| fig_m2_adapter_quality_flow | PDF | 16,452 | `f5b2a947433d14f2` |
| fig_m3_taxonomy_harmonization | PNG | 274,453 | `43a783be7b44848e` |
| fig_m3_taxonomy_harmonization | PDF | 27,299 | `16cf25ca74dbe63d` |

---

## Per-figure source + dimensions + design verification

### Empirical paper

**Fig E.1 — Per-(City, Band) Calibration Ratio Forest Plot**
- Source: `outputs/phase52_full_cohort_run/smoke_metrics.parquet` (68 trained cells)
- Dimensions: 7 × 9 in (full-width vertical)
- Shows: small-multiple facets, **one panel per trained band**. Each panel:
  12 fixed alphabetical city rows; point estimate + 95% bootstrap CI whiskers;
  dashed reference at ratio = 1.0. Soft-flagged cells outside **[0.80, 1.25]**
  in red (CHI & SFO burglary, DC/DEN/SAN motor_vehicle_theft, CHI & PHI
  robbery); untrained (below-10K / zero-event) cells as gray "—" markers so
  coverage gaps are visible.
- **Spec deviation (noted):** spec anticipated "11 panels"; the parquet has
  **9 trained bands**, so 9 panels are drawn (no empty/degenerate panels).

**Fig E.2 — Per-Axis Overall Bias Coefficient Plot**
- Source: `outputs/phase6_fairness_audit_overall.parquet` (5 axes)
- Dimensions: 5 × 3 in (single-column)
- Shows: horizontal bars (bias_slope) sorted by |slope| descending →
  `pct_hispanic` (−0.051) and `adi_natrank` (−0.048) at top; 95% bootstrap CI
  error bars; reference at x = 0. Significant axes (CI excludes 0) in solid
  blue, non-significant in light blue. Matches verified 2/5-significant headline.

**Fig E.3 — Motor-Vehicle-Theft Per-City × Per-Axis Bias Heatmap**
- Source: `outputs/phase6_fairness_audit_per_cell.parquet`, band == motor_vehicle_theft
- Dimensions: 6 × 5 in
- Shows: rows = **11 trained MV-theft cells** × 5 axes; cells colored by
  bias_slope (RdBu_r, centered at 0) annotated with value + `*` where 95% CI
  excludes 0; §5.4 signature cities (DC/DEN/SFO/SAN) outlined in orange.
- **Spec deviation (noted):** spec said "10 trained cells (BOS excluded)"; the
  parquet has **11** MV-theft cities (BOS is indeed excluded — below threshold —
  but 11 of the remaining cohort trained). All 11 plotted.

**Fig E.4 — Transfer-Difficulty Heatmap**
- Source: `outputs/phase7_transfer_difficulty.parquet` (67 cells)
- Dimensions: 7 × 5 in (full-width)
- Shows: rows = 12 target cities, columns = 8 transfer-eligible bands; discrete
  green→red color by difficulty score (0/1/2/3+) with exact-score text; "—" on
  gray for not-transfer-eligible (target, band) cells. Targets sorted by mean
  difficulty descending — hardest at top: NYC, SAN, BOS, DAL (matches §8.14).

**Fig E.5 — Per-Target-City Transfer-Difficulty Ranking**
- Source: same as E.4, aggregated per target
- Dimensions: 5 × 4 in (single-column)
- Shows: horizontal bars of mean difficulty, sorted descending (NYC 2.62 /
  SAN 2.50 / BOS 2.33 / DAL 2.17 annotated). Bar color = # trained bands
  contributing (crest), signalling that low-n cities are not necessarily "easy".
- Note: data-driven ranking; the easiest tail orders as DC/DET/SFO/DEN/MIN/CHI
  (the spec's illustrative tail order was approximate — actual values used).

### Methodology paper

**Fig M.1 — Bucket A/B/C Decomposition per City**
- Source: `outputs/appendix_m_a_mapping_audit_reports.md` per-city audit values
- Dimensions: 6 × 4 in
- Shows: horizontal stacked bars (A administrative / B OOS_spec_omit / C
  unmapped) for the 8 cities with explicit decomposition, sorted by A%
  descending (SFO 34.5 → DAL 32.9 → SAN 27.0 → NYC 10.7 → PHI 9.7 → DET 6.0 →
  MIN 0 → DC 0). **Bucket C = 0% everywhere** (gate pass — no red visible). BOS
  shown as a separate annotated row ("not decomposed at Phase 1, vintage gap").
- Note: MIN follows spec direction (0/0/0; clean UCR Part-I publisher, like DC).
  Phase-1 cities SEA/CHI/DEN were never A/B-decomposed (only C verified = 0) and
  are omitted from the bar set per spec ("others where data is available").

**Fig M.2 — Adapter-Quality Validation Flow Diagram**
- Source: pipeline phase structure (PHASE_STATE.md) — no parquet
- Dimensions: 7 × 5 in (full-width)
- Shows: vertical flow Phase 0 → Bucket A/B/C decomposition → SCP gate
  (Bucket C = 0% required) → Phase 1 smoke (BOS vs four-city ref) → Phase 2
  cohort ingestion + audit → Phase 3 covariate stack. Red side-arrows for the
  4 drops: PHX & AUS at Phase 0, CIN & ATL at Phase 2/2.5.

**Fig M.3 — Taxonomy Harmonization Diagram**
- Source: `outputs/appendix_m_b_taxonomy_spec.md` (canonical 11-category taxonomy)
- Dimensions: 7 × 6 in (full-width)
- Shows: three-column funnel — left: 4 source code systems (NIBRS Group A ~60,
  IUCR ~360, UCR Part I 10, Vendor RMS ~30–90) with edge thickness ∝ code count;
  middle: mapping CSVs (`mappings/*.csv`); right: the **11 unified categories**
  (homicide, sexual_assault, robbery, aggravated_assault, simple_assault,
  burglary, larceny_theft, motor_vehicle_theft, property_destruction_vandalism,
  drug_weapon_public_order, **arson**). Many-to-one convergence edges.

---

## Rendering anomalies / notes

- None degenerate. No empty heatmaps, no single-bar artifacts.
- All 16 files < 5 MB (PDF vector compresses to 13–37 KB; largest PNG 274 KB).
  No embedded-raster bloat in PDFs.
- Two benign **spec-vs-data count corrections** (documented above): E.1 has 9
  trained bands (not 11 anticipated panels); E.3 has 11 MV-theft cells (not 10).
  Both reflect the actual trained-cell coverage in the source parquets.
- M.3's 11th category is `arson` (per `appendix_m_b_taxonomy_spec.md`), corrected
  from an initial draft that listed a non-canonical "other_offenses".
