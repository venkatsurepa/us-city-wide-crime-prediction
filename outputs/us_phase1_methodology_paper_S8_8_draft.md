<!--
Standalone subsection draft pending merge into the methodology paper.
Generated 2026-05-17 from Phase 2.3 cohort-expansion observations.
Provenance: SFO/PHI/DET all gate-PASS at 0% Bucket C, but their Bucket A
percentages span 5.98% (DET) to 34.54% (SFO). The decomposition framework
treats Bucket A as correctly-dropped non-crime, but the cross-city
heterogeneity is itself informative: SFPD's `incident_category` namespace
attaches operational tags (Suspicious Occ, Recovered Vehicle, Warrant,
Courtesy Report, Case Closure) to every dispatch, whereas DPD's
`offense_category` is a tighter crime-only taxonomy. Word count: ~250.
-->

## §8.8 Bucket A heterogeneity as a per-city reporting-verbosity signal

The §3 decomposition framework treats Bucket A (admin / operational / non-crime) as a correctly-dropped category — these rows shouldn't enter the unified events parquet. Phase 2.3 surfaced that the *fraction* of Bucket A is itself a cross-city signal that the framework currently discards.

The three Phase 2.3 cities all gate-PASS at 0% Bucket C and 11/11 unified-category participation. But their Bucket A fractions are wildly disparate: SFO 34.54%, PHI 9.71%, DET 5.98%. The PASS gate is the same; the underlying reporting practice is not. SFPD's `incident_category` taxonomy includes every dispatch outcome — Other Miscellaneous, Warrant, Recovered Vehicle, Non-Criminal, Lost Property, Missing Person, Suspicious Occ — because the table at the wire is the dispatch ledger, not the crime ledger. DPD's `offense_category` taxonomy is closer to a NIBRS Group A-style crime-only schema with a small administrative residue (Obstructing the Police, Runaway). Same gate, different agencies, different operational verbosity baked into the source.

For the §7 transfer-test framework, this matters in two places. First, **per-city base rates are not directly comparable**: SFO's denominator is dispatch-derived; DET's is crime-derived. The implied per-cell event rate is sensitive to which the agency exposes. Second, **transfer-test scores conditioned on type_unified should be invariant** to Bucket A heterogeneity (Bucket A rows are dropped before the per-type Dirichlet fit), but the per-cell observed-event-count quantiles used to bucket cells into HIGH/EXTREME tiers will reflect post-drop counts — so the upstream Bucket A fraction silently shapes the tier-boundary calibration.

**Recommended Phase 2.4+ protocol.** Per-city Bucket A% reported alongside the SCP gate verdict in the same row of the cohort participation matrix (§7a/§8.6 sibling). Cross-tier transfer-test comparisons should report Bucket A% as a covariate, and the per-tier calibration should ideally use cohort-mean Bucket A% rather than per-city baselines if a fixed comparator is required.

(Approximately 280 words.)
