<!--
Standalone subsection draft pending merge into us_phase1_methodology_paper_draft.md.
Generated 2026-05-16 from Phase 2.1 closure follow-up (CHI re-ingest after
c7ck-438e gap discovery). Word count target: ~250; actual: ~255.
-->

## §8.5 Lookup-table staleness as a distinct class of adapter error

The §4 keyword-scan audit framework was designed around *cross-version codebook drift*: an in-taxonomy keyword (WEAPON, ASSAULT) appearing on an OOS_* row, signaling that the operator-spec OMIT or admin regex misclassified content. Phase 2.1 Chicago ingest surfaced a fourth class of Bucket C signal that is mechanically distinct: **lookup-table staleness**.

The Chicago mapping was built from the canonical IUCR lookup at Socrata resource `c7ck-438e` (last `rowsUpdatedAt` 2021-12-07). The first 36-month ingest of the live Crimes feed (`ijzp-q8t2`) surfaced 22 IUCR codes — including 710 (THEFT FROM MOTOR VEHICLE, 10,019 events) and 760 (BURGLARY FROM MOTOR VEHICLE, 6,647 events) — published in the live feed but absent from the lookup. The dictionary is roughly five years out of date relative to the feed; CPD has expanded the IUCR code-space without re-publishing it.

This is distinct from §4 drift: the rows' `primary_type` / `description` fields are sensibly populated, and the miss is a **coverage gap from documentation lag**, not a misclassification. The §4 keyword scan does not detect it, because that scan presumes a row was offered for classification and rejected — here the IUCR was never a lookup key at all.

**Detection mechanism (recommended Phase 2.2+ protocol):** post-ingest, for every city, perform a manual decomposition pass over Bucket C codes that cross-references the raw `primary_type` / `description` against the mapping CSV. This should be routine after every first ingest, not only triggered when Bucket C exceeds the 5% gate threshold. A stale-lookup gap can sit silently below the threshold across many cities, eroding effective sample size without producing a single gate failure. Phase 2.1 Chicago is informative: the gate passed at 2.44%, but ~17,300 of ~18,600 Bucket C events were trivially recoverable once the 22-code extension was applied.
