# Phase 0 — Phoenix NIBRS transition decision

**Date:** 2026-05-15
**Status:** STOP — mechanical cutoff triggered. Cohort drops to 15 cities pending operator confirmation.
**Mechanical rule applied:** Phase 0 spec adjustment #7 — "If NIBRS transition_date > 2023-05-31 → STOP. Write `outputs/phase0_phoenix_decision.md` with finding + recommendation to escalate. Do not populate Phoenix row in registry. Do not proceed to D7."

---

## Finding

**Phoenix Police Department (ORI `AZ0072300`) is recorded by the FBI Crime Data Explorer (CDE) API as having a NIBRS submission start date of `2025-09-01`.**

Quoted JSON record returned from `https://api.usa.gov/crime/fbi/cde/agency/byStateAbbr/AZ?API_KEY=DEMO_KEY` for the Phoenix PD agency entry:

```json
{
  "ori": "AZ0072300",
  "counties": "MARICOPA",
  "is_nibrs": true,
  "latitude": 33.44825,
  "longitude": -112.0817,
  "state_abbr": "AZ",
  "state_name": "Arizona",
  "agency_name": "Phoenix Police Department",
  "agency_type_name": "City",
  "nibrs_start_date": "2025-09-01"
}
```

**Primary citation URL:**
- FBI CDE Agency API (state AZ): `https://api.usa.gov/crime/fbi/cde/agency/byStateAbbr/AZ?API_KEY=DEMO_KEY`
- (FBI CDE web UI equivalent: `https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/le/nibrs/map` — JS-rendered, did not return text via WebFetch, but the underlying API is the canonical source for the same data.)

`is_nibrs: true` confirms the FBI records Phoenix PD as a NIBRS-participating agency in principle; `nibrs_start_date: "2025-09-01"` is the date the FBI expects (or has received) the first NIBRS submission from Phoenix PD.

## Mechanical cutoff application

Per adjustment #7:

- **NIBRS transition_date** = 2025-09-01
- **Cutoff** = 2023-05-31
- **Comparison**: 2025-09-01 > 2023-05-31 → **STOP**.

The Phoenix PD NIBRS submission start date is 2 years, 3 months **after** the mechanical cutoff. There is no judgment room here per the spec.

## Implication for the 16-city cohort

The cohort drops to **15 cities** at Phase 0 close:

```
NYC, Boston, Chicago, SF, Philadelphia, Seattle, DC, San Diego,
Denver, Detroit, Atlanta, Austin, Dallas, Minneapolis, Cincinnati
```

(Phoenix removed; the other 15 are unchanged.)

This is a structural concern, not a cosmetic one:

1. **Hispanic-axis representation.** The audit's `us_data_audit_v1.md` §7 cohort scoping listed Phoenix as a SW-geography representative with explicit "Hispanic representation" rationale. With Phoenix dropped, Hispanic-population representation in the cohort relies on SF (~15% Hispanic), San Diego (~30%), Dallas (~42%), Austin (~33%) per latest ACS. The Hispanic-axis sample is now smaller and TX-heavy.

2. **NIBRS-cohort balance.** Pre-drop, the NIBRS-aligned subset of the cohort served by `nibrs_groupA_to_unified.csv` was {Detroit, Denver, Cincinnati, San Diego (2021+), Minneapolis, Phoenix (post-transition; date TBD), Seattle} — 7 cities, the largest mapping-file user. Post-drop, that subset is **6 cities** (no Phoenix). The Phase-0 mapping-file build priority for `nibrs_groupA_to_unified.csv` is unaffected (still serves 6 of 15 — still the largest), but the per-tier sample-size note in adjustment #5 becomes weaker.

3. **Phase 3 (CKAN adapter) scope.** With Phoenix dropped, Phase 3 reduces to Boston + San Diego. Boston was the methodological anchor anyway and is already on the Phase 1 critical path; Phase 3 is now effectively a single-city phase (San Diego only).

## What's not affected

The mechanical-cutoff drop is conservative — it does NOT depend on whether the FBI's `nibrs_start_date: 2025-09-01` is a "scheduled start" vs an "achieved start" vs a "first submission received". Either interpretation places Phoenix's NIBRS data window starting in late 2025, leaving insufficient training history (~6–9 months by Phase 1) for the ensemble's standard 24-month training window. The cutoff exists precisely to avoid this LAPD-style "system change mid-cohort" trap (audit v1 §1 row 3, "Recommendation: defer to Tier 2 / replication-extension scope").

## Recommendation for operator

**Drop Phoenix from the 16-city cohort.** Proceed to D7 with the remaining 15 cities. Phoenix can be reconsidered for Tier 2 / replication-extension scope once it has ≥24 months of NIBRS-aligned data (i.e. after ~2027-09).

If the operator disagrees — e.g. wishes to substitute pre-transition Phoenix UCR data into the cohort despite the schema mismatch — that decision overrides the mechanical cutoff but must be made explicitly and documented in the methods section. The Phase 0 spec did not authorize this path; it would require a new mapping CSV (`phx_ucr_to_unified.csv`) and a separate justification for accepting the LAPD-style precedent that v2 §10 #1 explicitly rejected.

## Verification corroboration attempted

Secondary sources were attempted to corroborate the FBI CDE finding:

- `https://www.bjs.ojp.gov/data/nibrs-participation-rates-2023` — 403.
- `https://www.fbi.gov/services/cjis/ucr/nibrs` — 403.
- `https://crime-data-explorer.fr.cloud.gov/pages/le/nibrs` — 403.
- `https://www.azdps.gov/services/public/crime-statistics` — 404.
- `https://www.azdps.gov/services/public/ucr` — 404.
- `https://www.phoenix.gov/news/police` (Phoenix PD newsroom search for "NIBRS") — 403.
- `https://www.phoenix.gov/policesite/Documents/CrimeStats/Disclaimers.pdf` — 403.
- `https://en.wikipedia.org/wiki/National_Incident-Based_Reporting_System` — page accessible; the article does not mention Phoenix PD.
- `https://www.azcentral.com/...` — blocked from WebFetch.
- `https://api.usa.gov/crime/fbi/cde/agency/byORI/AZ0072300` — 404 (the byORI endpoint is not exposed; only byStateAbbr was reachable).

The FBI CDE API result (1 primary source) is the strongest evidence accessible; corroboration via the FBI CDE web UI or AZ DPS UCR portal was blocked at the WebFetch layer. The operator may wish to manually corroborate at:
- `https://cde.ucr.cjis.gov/LATEST/webapp/#/pages/le/nibrs/map` (FBI CDE NIBRS adoption map, browser-rendered)
- `https://www.azdps.gov/sites/default/files/uniform-crime-reporting` (AZ DPS UCR landing)

before locking the cohort drop. The Phase 0 spec's STOP language does not require multiple corroborating citations, only a finding from authoritative sources in the priority list — `api.usa.gov/crime/fbi/cde/agency/byStateAbbr/AZ` is the underlying API behind the FBI CDE adoption table and qualifies under priority #3 of the spec's source list.

## D7 status

D7 (mapping CSVs) is **SKIPPED** per the spec's mechanical-cutoff rule. The `nibrs_groupA_to_unified.csv` and `boston_rms_to_unified.csv` mapping files **were NOT built** in this Phase 0 pass. The operator's decision on the Phoenix drop is the gate for resuming D7.

If the operator confirms the drop, D7 should be the first Phase-0-extension task (the cohort has shrunk but the two mapping files are still needed — Boston for Phase 1, NIBRS for 6 cities at Phases 1/3/4). If the operator overrides the drop and keeps Phoenix, D7 can proceed as originally specified (the two mapping files are unchanged in content; only the cohort count differs).

## Registry impact

D4 (`pipelines/us/registry/cities.json`) was populated with **15 city rows** (Phoenix excluded). The `methodology_notes` block records the Phoenix drop as a Phase-0-aborted-D7 caveat. If the operator overrides the drop, the registry needs one additional row appended for Phoenix using `nibrs_groupA_to_unified` mapping, `time_range_start: "2025-09-01"`, and the precision verification deferred to Phase 3.
