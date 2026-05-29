# Cincinnati (CIN) — Phase 2.2 Escalation

**Date:** 2026-05-17
**Status:** ESCALATE — RMS-change cohort fatality per Phase 0 Phoenix precedent

## TL;DR

Cincinnati Police Department migrated its RMS on **2024-06-03**. The two
sides of that cutoff are published as **separate Socrata datasets with
incompatible schemas**:

- **`k59e-2pvf`** — "PDI (Police Data Initiative) Crime Incidents", coverage 2010 to 2024-06-02 inclusive (CLOSED)
- **`7aqy-xrv9`** — "Reported Crime (STARS Category Offenses) on or after 6/3/2024", coverage 2024-06-03 onward

A 36-month window ending 2026-05-01 (`since=2023-05-01`) straddles the
cutoff:

- Pre-RMS portion: **~13 months** (2023-05 to 2024-06)
- Post-RMS portion: **~23 months** (2024-06 to 2026-05)

This matches the Phase 0 Phoenix precedent (mechanical NIBRS-transition
cutoff falling inside the 36-month analysis window, with documented
schema discontinuity producing a per-city mechanical regime change).
Per `outputs/phase0_phoenix_decision.md` §3, Phoenix was DROPPED.
The same disposition is the default for CIN.

Per Phase 2.2 stop condition #5 ("Cincinnati's mapping CSV reveals
codebook drift requiring substantive rework → escalate"), this triggers
an escalation gate. CIN is **not ingested** in Phase 2.2.

## Evidence (collected 2026-05-17 from Hetzner)

### 1. Pre-RMS dataset `k59e-2pvf` is closed

```
GET https://data.cincinnati-oh.gov/api/views/k59e-2pvf.json
→ HTTP 200, description excerpt:

  "Note: Due to the RMS change for CPS, this data set stops on 6/2/2024.
   For records beginning on 6/3/2024, please see the dataset at this link:
   https://data.cincinnati-oh.gov/safety/Reported-Crime-STARS-Category-Offenses-/7aqy-xrv9/"
```

`rowsUpdatedAt` epoch on the metadata response: 1778953187 (2026-05-13
UTC); the dataset is still being re-published but its time-coverage
ended 2024-06-02.

### 2. Schema drift between the two datasets

Pre-RMS (`k59e-2pvf`) — 39 columns including:
- `incident_no`, `date_reported`, `date_from`, `date_to`
- **`ucr`** — UCR code (NIBRS-aligned reporting backbone)
- **`offense`** — narrative offense description
- **`ucr_group`** — Part I / Part II distinction
- **`theft_code`** — sub-classification for larceny
- **`weapons`** — weapon type used
- Victim / suspect demographics (age, race, ethnicity, gender, total)
- `hate_bias`, `clsd` (cleared/closed status)
- `cpd_neighborhood`, `sna_neighborhood`, `community_council_neighborhood`
- `latitude_x`, `longitude_x`, `address_x`, `floor`, `side`, `opening`

Post-RMS (`7aqy-xrv9`) — 17 columns including:
- `incident_no`, `datereported`, `datefrom`, `dateto`
- **`stars_category`** — CPD-specific category (NOT documented as
  NIBRS-aligned; the STARS taxonomy is a CPD-internal categorization
  layered on top of the new RMS)
- `type` (undocumented)
- `cpd_neighborhood`, `sna_neighborhood`, `cc_neighborhood`
- `latitude_x`, `longitude_x`, `address_x`
- **Dropped**: `ucr`, `ucr_group`, `offense`, `theft_code`, `weapons`,
  ALL victim / suspect demographics, `hate_bias`, `clsd`, `dst` (district),
  `beat`, `dayofweek`

The schemas share `incident_no`, `datereported/date_reported`,
`datefrom/date_from`, `dateto/date_to`, `latitude_x`, `longitude_x`,
neighborhood columns. The offense-classification field replacement
(`ucr + offense + ucr_group` → `stars_category + type`) is a **lossy
schema change**: the post-RMS dataset does not carry a UCR/NIBRS code
at all. Per the audit, the pre-RMS NIBRS-alignment claim (audit row 49)
does not hold for the post-RMS feed.

### 3. STARS categorization is undocumented at the portal

`stars_category` does not appear in any FBI / state-aggregate codebook
that the SODA endpoint exposes. The 7aqy-xrv9 description references a
"Banner Statements for Reported Crime" insights story at
`https://insights.cincinnati-oh.gov/stories/s/tcg6-ci6n/` but does not
publish a STARS → NIBRS / UCR crosswalk in any machine-readable form.

Building a `cin_stars_to_unified.csv` mapping would require:
1. Inventorying the STARS category space (likely 10–20 categories;
   not yet probed at Phase 2.2)
2. Hand-mapping each STARS bucket to a unified-11 slug using the
   "Banner Statements" story or correspondence with the CPD data team
3. Validating the mapping against the unmapped-after-build inventory

This is the "substantive rework" Phase 2.2 stop condition #5
anticipated.

## Comparison to Phoenix (Phase 0 precedent)

| Attribute | PHX (Phase 0, DROPPED) | CIN (Phase 2.2) |
|---|---|---|
| NIBRS transition date | 2025-09-01 (FBI-reported) | 2024-06-03 (CPD-reported) |
| Falls inside 36-month window? | Yes (window ends 2026-04-01) | Yes (window 2023-05 → 2026-05) |
| Schema continuous across transition? | No (NIBRS Group A new) | No (STARS category replaces UCR) |
| Audit-stage classification | NIBRS-aligned post-transition | NIBRS-aligned (audit row 49) |
| Disposition | DROP | (operator decides; recommend DROP) |

## Operator decision required

**(a) DROP Cincinnati** — match Phoenix precedent.

Pros: Schema discontinuity is identical-in-kind to Phoenix's NIBRS
transition. Avoids a per-city splice methodology that has no exact
parallel elsewhere in the cohort (other cities either changed schemas
before the analysis window or after). Cohort shrinks 14 → 13.

Cons: Reduces transfer-test sample for the §7a uncertainty-tier
stratification. Cincinnati was the second city in the `random-jitter`
anonymization tier (along with Detroit's `systematic-jitter` and
Minneapolis's `hundred-block`).

**(b) RESTRICT CIN to post-RMS window only**, building
`cin_stars_to_unified.csv` from inventory + the Banner Statements story.

Pros: Preserves cohort city count. Post-RMS coverage from
2024-06-03 to 2026-05-01 is ~23 months — close to the 36-month target
once the partial-bin filter is applied.

Cons: 23 months ≠ 36 months. Breaks the cross-city window-equality
property of the four-city / UK-paper precedent. STARS taxonomy is
undocumented; mapping build cost + audit risk are high.

**(c) RESTRICT CIN to pre-RMS window only.**

Pros: Pre-RMS feed has the richer NIBRS-aligned schema; mapping
follows the existing audit row 49 NIBRS classification.

Cons: 13-month window is too short for the 36-month analysis. Hard
no-go.

## Recommendation

**Option (a) — DROP Cincinnati.**

Phoenix established the cohort-fatality precedent for mid-window RMS
transitions. Cincinnati's case is qualitatively the same (schema
discontinuity inside the analysis window) and quantitatively worse
(taxonomy replacement, not just code-system replacement). The
operational and methodological cost of a per-city splice + STARS
mapping construction is high for one city, and the cohort-level
precedent argues against the splice path even before that cost is
priced in.

If (a) is approved, the cohort drops 14 → **13 cities**: NYC, BOS, CHI,
SFO, PHI, SEA, DC, SAN (per its own escalation), DEN, DET, ATL (per
its existing deferral), DAL, MIN. With SAN's escalation outcome
pending, the cohort could be as low as 12 if both SAN and CIN drop.

## Phase-state implications

- CIN row in `pipelines/us/registry/cities.json`: add
  `verification_status: "dropped"`, `phase2_disposition: "dropped"`,
  `phase2_rationale: "RMS-change cohort fatality 2024-06-03 per Phoenix
  precedent — see outputs/cin_escalation.md"`.
- Methodology paper §8.4 (Phase 2.1 insights draft) gets a fifth bullet:
  **"NIBRS-alignment at audit time is not stable across the analysis
  window."** The audit row classifying CIN as NIBRS (data audit v1
  row 49) was correct at desk-audit time but no longer holds for the
  post-RMS dataset. Mid-window RMS changes can disqualify a city from
  the cohort even when both halves of the change are NIBRS-aligned in
  some sense — the schema-continuity criterion is the binding one.
