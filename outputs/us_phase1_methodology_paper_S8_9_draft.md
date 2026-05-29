<!--
Standalone subsection draft pending merge into the methodology paper.
Generated 2026-05-17 from Phase 2.4 cohort-expansion observations.
Provenance: DAL publishes raw NIBRS Group A codes via nibrs_code AND raw
Group B codes (90A-Z) at incident level. The existing nibrs_groupA_to_unified
CSV header excludes Group B per federal-spec rationale (Group B is
arrest-level-only). DAL's Group B exposure creates a cohort divergence:
DUI / Disorderly Conduct / Trespass / Loitering — all public-order in
kind, analogous to NIBRS Group A 35A/35B/39A-C/40A-C which DO map to
drug_weapon_public_order — sit in OOS_admin for DAL and are spatially-
unobserved for SEA. This is a different shape of category-truncation
than §8.6 (where the source filters at the wire). Word count: ~290.
-->

## §8.9 Group-B-as-incident-level cohort divergence

NIBRS Group B offenses (codes 90A-Z, 500) are defined at the federal level as arrest-only — recorded only when an arrest is made, with no obligation to expose spatial granularity. The `nibrs_groupA_to_unified.csv` adopts this exclusion explicitly in its header note: Group B is omitted from the cohort because it "lack[s] the incident-level spatial granularity required for r9-cell-resolution event modeling." Seattle and Phoenix's Group A datasets (the cohort's primary NIBRS-raw-codes sources) inherit this assumption — they expose Group A only.

Phase 2.4 Dallas surfaced a counterexample. DAL publishes raw NIBRS via `nibrs_code` *including* Group B at incident-level resolution: 90D DUI (3,883 rows in the 36-month window), 90C Disorderly Conduct (1,800), 90J Trespass of Real Property (3,749), 90G Liquor Law (48), 90B Curfew/Loitering/Vagrancy (4). The Group B codes carry the same 9-decimal lat/lng as Group A in DAL's `geocoded_column`. The federal spec's "Group B is arrest-only" assumption is correct in the abstract but not enforced uniformly at the agency-publication layer.

Phase 2.4 chose to classify all DAL Group B as **OOS_admin** for cohort consistency: if DAL's DUI rows entered `drug_weapon_public_order` while Seattle's didn't (because SPD doesn't publish Group B spatially), per-city base rates for `drug_weapon_public_order` would be systematically inflated for DAL relative to the cohort. The trade-off is ~14,000 in-taxonomy-adjacent rows lost.

For the §7 transfer-test framework, this is a sibling case to §8.6 source-side category truncation but with an inverse asymmetry: **§8.6 is about a city emitting *zero* events into a unified category (because the source pre-filters at the wire); §8.9 is about a city emitting Group B events at spatial granularity that the cohort-wide methodology drops, when other cities would have done so too if their publishers exposed Group B.** Both manifest as per-city participation-matrix inhomogeneity. Both should be annotated alongside the SCP gate verdict.

Recommended Phase 2.5+ protocol: per-city Bucket A% reported with a sub-classification distinguishing "true admin" (vehicle/traffic/court-administrative) from "Group-B-spatially-publishable-but-dropped-for-cohort-consistency". The Group-B sub-bucket is the operational signal that §7a uncertainty-tier stratification should track separately from anonymization-scheme uncertainty.

(Approximately 295 words.)
