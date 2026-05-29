<!--
Standalone subsection draft pending merge into the methodology paper.
Generated 2026-05-17 from Phase 2.4 cohort-expansion observations.
Provenance: DAL's Socrata feed (qv6i-rri7) returns zero rows for NIBRS
codes 11A-D (rape/sodomy/sexual assault) and 36A/B (incest/statutory
rape) across the full 36-month window AND historically. DAL publishes
every other NIBRS Group A code at incident-level resolution, including
homicide (09A: 241 rows; 09C: 59 rows) — so the filter is not "violent
offenses suppressed" but specifically "sexual offenses suppressed,
homicides exposed." This is a third shape of source-side category
truncation, distinct from §8.6 (Part-level filtering) and §8.9
(Group-B-as-incident-level cohort divergence). Word count: ~290.
-->

## §8.10 Sensitive-offense category suppression as a third source-side truncation shape

Phase 2.2 (DC) surfaced §8.6 — source feeds that pre-filter by *category-broadness* (DC publishes Part-I-equivalent only on its FEEDS/MPD/FeatureServer; simple_assault, drug_weapon_public_order, and property_destruction_vandalism are not exposed). Phase 2.4 (DAL) surfaced a distinct shape: **selective sensitive-offense suppression**.

DAL's `qv6i-rri7` feed publishes every NIBRS Group A code observed in the 36-month window EXCEPT 11A-D (rape, sodomy, sexual assault with object, fondling) and 36A/B (incest, statutory rape). A direct SoQL query for these codes returns zero rows across both the analysis window and the full historical archive. Homicide (NIBRS 09A: 241 rows; 09C: 59 rows) is exposed in full — so the filter is not "violent offenses suppressed" or "victim-identifying offenses suppressed in toto." The filter is specifically the NIBRS sexual-offense family.

Compare this to Seattle's policy on the same code family: SPD publishes 11A-D and 36A/B *with NULL lat/lng coordinates* — a no-geo masking that preserves the event-level participation while denying spatial granularity. DAL's policy is a step further: the rows are excluded from the feed entirely, with no acknowledgement that they exist in the underlying RMS.

This sits alongside §8.6 (Part-level filtering, DC + MIN) and §8.9 (Group-B-as-incident-level cohort divergence, DAL) as the three distinct shapes of source-side participation-matrix asymmetry:

- §8.6: source publishes a broad subset (Part-I only). City participates in some unified categories, zero in others.
- §8.9: source publishes Group-B codes at incident level that other cities don't. Per-city Bucket A inflates by the suppressed Group-B count.
- §8.10: source suppresses specific code subfamilies (sensitive-offense). City participates in adjacent categories (homicide present) but a specific unified category is null (sexual_assault).

The §8.6 + §8.9 + §8.10 trio means cohort-level fairness in transfer-test reporting must annotate **three different participation flags**, not one. A per-city "participation rationale" column distinguishing source-filter shape would let the §7a stratification properly separate these confounds.

(Approximately 295 words.)
