<!--
Standalone subsection draft pending merge into us_phase1_methodology_paper_draft.md
(operator's chat-side artifact). Generated 2026-05-16 from Phase 2.1 agent
observations. Phase 2.1 closure confirmed this file is the canonical archive
location until the parent draft is reconciled with the on-disk state.

Provenance:
  - Phase 2.1 cohort expansion: DEN ingested end-to-end (PASS, C=0%); ATL
    deferred pending bulk_csv amortization; CHI mapping finalized + ingested
    at Phase 2.1 closure.
  - Three insights below distilled from runtime experience with each of the
    three sentinel cities. Each insight is action-relevant for either
    Phase 0 protocol redesign (insights a, b) or §7 transfer-test framing
    (insight c).
  - Word count: ~310. Intended to slot between hypothetical §§8.3 and 8.5.
-->

# §8.4 insertion draft — methodology paper §8

**STATUS:** This is a draft of the §8.4 subsection requested in the Phase
2.1 follow-up. The target file `outputs/us_phase1_methodology_paper_draft.md`
referenced in the Phase 2.1 prompt does NOT exist on disk at this writing
(2026-05-16). Operator should paste the section below into the actual
draft once located, or create the draft with this as the first §8.4 entry.

---

## §8.4 Methodology insights surfaced by Phase 2.1 cohort expansion

The Phase 2.1 expansion of the cohort beyond Phase 1's three smoke-test cities (Boston, Seattle, Minneapolis) into a second per-platform sentinel (Denver / ArcGIS-FS; Chicago / Socrata; Atlanta / ArcGIS-FS attempted) produced three methodology insights that retroactively affect Phase 0 protocol design and the per-city §6 spec matrix. We record them here rather than rewriting §§5–7, both to preserve provenance and because each surfaces a class of error that the Phase 0 design did not anticipate.

**(a) Platform-misclassification can surface only at runtime, never at desk-audit time.** The us_16city_ingestion_plan v2 §1 platform table classified Atlanta as ArcGIS Feature Service on the strength of the audit's "ArcGIS dashboard" descriptor and the existence of `opendata.atlantapd.org`. The Phase 0 verification report marked T-ATL as `defer_to_phase_start` on the same conservative grounds that flagged T-DEN — direct portal fetch failed at Phase 0. At Phase 2.1 first contact, the APD portal's DCAT catalog enumerated five datasets, all of them ArcGIS Hub Pages (landing pages, not queryable layers); the underlying ArcGIS items are non-public; the APD direct-site download path is JavaScript-rendered; and no third-party / state (GBI) / federal (FBI CDE) endpoint exposes APD incident-level point data. The platform is, in practice, **bulk-CSV download only** — a category §1 did not enumerate. The protocol lesson: `defer_to_phase_start` is too soft a flag for a city whose only known publication mode failed Phase 0 access; it should escalate to a hard cohort-fitness review with platform-class as the explicit decision axis.

**(b) "NIBRS-aligned agency" does not entail "publishes raw NIBRS Group A codes."** Both Denver (Phase 2.1) and Minneapolis (Phase 1) had `schema_mapping_file: nibrs_groupA_to_unified.csv` in the registry at Phase 0 close, on the audit's "NIBRS-aligned" classification. In execution, both publish agency-specific code spaces: Minneapolis uses MPD UCR Part I codes (10 codes); Denver uses 173 hyphen-slug `OFFENSE_TYPE_ID` strings. Neither is a NIBRS Group A taxonomy in the FBI sense. The Phase 0 schema-mapping-file assignment cannot be inferred from the agency's NIBRS-submission status; it requires direct schema inspection during T-* verification, with a default-to-build of agency-specific mapping rather than default-to-reuse of nibrs_groupA_to_unified.

**(c) Spatial-precision verification produces a range, not a point.** Denver publishes 8-decimal `GEO_LAT/GEO_LON` on hundred-block-anonymized `INCIDENT_ADDRESS` fields. A same-block uniqueness probe ("1500 BLK MARKET ST", 3 records) returned 2 distinct lat/lng pairs ~75 m apart — ruling out pure block-centroid (which would yield identical coords) but consistent with either sub-block jitter or point-level published behind anonymized addresses. Without ground truth, the verification cannot determine which, and the conservative `spatial_uncertainty_m=100` (hundred-block) is recorded. This sits in tension with §7a's transfer-test confound framing: per-city `spatial_uncertainty_m` is being recorded as a single scalar, but the empirical evidence supports an interval (50–100 m for Denver). Recommend a follow-on annotation column `spatial_uncertainty_method` (`{verified-point, verified-centroid, conservative-upper-bound, defaulted}`) so downstream uncertainty-tier stratification can distinguish "we measured 100 m" from "we capped at 100 m absent ground truth."

(Approximately 310 words.)
