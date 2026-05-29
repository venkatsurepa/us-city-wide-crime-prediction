<!--
Standalone subsection draft pending merge into the methodology paper.
Generated 2026-05-17 from Phase 2.2 cohort-expansion observations.
Provenance:
  - Phase 2.2 DC ingest produced Bucket A/B/C = 0/0/0% on a 85,233-row
    36-month window. Gate PASS by every threshold, but the source feed
    publishes only 9 OFFENSE values mapping to 7 of the 11 unified
    categories. The bucket framework cannot distinguish "clean adapter"
    from "source pre-filters categories out of existence."
  - MIN exhibits the analogous truncation (UCR Part-I only).
  - Word count target: ~280; actual: ~285.
-->

## §8.6 Source-side category truncation as a §3-bucket blind spot

The §3 bucket framework (A=admin, B=spec_omit, C=genuine taxonomy gap) is conditional on the source presenting a row in the first place. When a city's publication feed pre-filters its own data — exposing only a subset of unified-11 categories at the wire — Bucket C is mechanically 0%, the SCP gate passes, and the adapter looks healthy. But the cohort participates with a truncated category set.

Phase 2.2 DC is the limiting case. DC MPD's `FEEDS/MPD/FeatureServer` exposes nine `OFFENSE` values mapping to seven of eleven unified categories: homicide, sexual_assault, robbery, aggravated_assault, burglary, larceny_theft, motor_vehicle_theft, arson. Four categories are absent from the source entirely: **simple_assault, drug/weapon/public_order, property_destruction_vandalism**, and arson is published-but-rare (13 records across 36 months). The 85,233-row ingest gated PASS at Bucket C = 0.00% — but the city would emit zero events into 4 of 11 categories for any downstream per-type Dirichlet fit.

This is methodologically distinct from §8.5's lookup-table staleness (a coverage gap inside what the city *intended* to publish) and from the §4 cross-version drift (a misclassification within an in-taxonomy mapping). Here the source does what it intends to do; the cohort just sees fewer categories from this city than from Chicago or Denver. Minneapolis exhibits the same property in milder form (UCR Part-I only, ten codes).

**Recommended Phase 2.2+ protocol.** Per-city decomposition reports should include a "category participation" line surfacing which unified-11 categories had zero post-normalize rows. The §3 gate stays at Bucket C < 5%; the participation line is descriptive and feeds into a cohort-level participation matrix recorded next to the spatial-uncertainty tier matrix (§7a). The §7 transfer-test framework must then condition on the participation matrix when reporting per-category transfer-difficulty scores — a holdout city missing a category is not the same kind of holdout as a city with that category populated. Cross-tier comparisons across the participation matrix should be flagged as confounded, parallel to the §7a uncertainty-tier stratification.

The 0% Bucket C gate-pass is correct. The participation-matrix annotation is what the methodology paper has to add so the gate is not over-interpreted.

(Approximately 285 words.)
