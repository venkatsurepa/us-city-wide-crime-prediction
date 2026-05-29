# Mapping CSV audit — Phase 1 pre-fix sweep

**Date:** 2026-05-16
**Status:** Audit-only. **NO CSV modifications applied.** Wait for
operator review before patching.

## Why this audit

The Phase 1 smoke-test gate's §2 re-derivation revealed band_3
nonzero_pll_mean disjoint with the re-derived reference. Root cause
was 22,473 DRUGS – SICK ASSIST events (medical-overdose-response, not
crimes) routed to `drug_weapon_public_order` by
`mappings/boston_rms_to_unified.csv`. This audit sweeps **all three
adapter mapping CSVs** for analogous misclassifications before the
operator patches and re-runs the gate.

## Audit method

Per-CSV, regex sweep over `bpd_offense_description` /
`nibrs_offense_name` / `description_hint` for service-call patterns:

| Pattern family | Examples |
|---|---|
| Medical-response | SICK ASSIST, MEDICAL, SUICIDE-ATTEMPT |
| Investigation-stage | INVESTIGATE, INVESTIGATION, SEARCH WARRANT |
| Service / agency-assist | ASSIST OTHER AGENCY, WELFARE CHECK |
| Custody / recovery | FOUND, LOST, TOWED, CONFISCATED |
| Person-status | LOCATED, MISSING PERSON, SUDDEN DEATH |
| Accidental | ACCIDENTAL DAMAGE, ACCIDENTAL DISCHARGE |
| Operational | REPORT, HARBOR INCIDENT, FIRE REPORT |
| Synthetic / placeholder | UCR ABSORPTION VARIANCE, ADMIN, TBD |
| Animal | ANIMAL CONTROL (distinct from animal-cruelty crime) |
| Warrant-service | WARRANT (admin) vs warrant-related crime |

Each pattern hit was hand-classified against the original BPD/MPD/
NIBRS scope and the `bos_unmapped_decomposition.md` Bucket A/B rules.
Event counts taken from current per-city events.parquet files.

---

## §1 Boston — `mappings/boston_rms_to_unified.csv`

**File:** 341 mapping rows (BPD OFFENSE_CODE → unified 11 slugs).
**Proposed changes:** 17 row reclassifications (16 → `OOS_admin`,
1 → `drug_weapon_public_order`).
**Total estimated event-count impact:** **23,719 events** of the
114,211-row current `data/us/bos/events.parquet` (20.8%).

### Per-row proposed changes

| BPD code | Description | Current slug | Proposed slug | Events in BOS | Rationale |
|---:|---|---|---|---:|---|
| 1830 | DRUGS – SICK ASSIST – HEROIN | Drug / weapon / public order | OOS_admin | 0 | Medical first-responder event (overdose), not drug arrest |
| **1831** | **DRUGS – SICK ASSIST – OTHER NARCOTIC** | Drug / weapon / public order | OOS_admin | **20,358** | Medical first-responder event (overdose), not drug arrest |
| 1832 | DRUGS – SICK ASSIST – OTHER HARMFUL DRUG | Drug / weapon / public order | OOS_admin | 2,115 | Medical first-responder event (overdose), not drug arrest |
| 1875 | DRUGS – SICK ASSIST – METH | Drug / weapon / public order | OOS_admin | 0 | Medical first-responder event (overdose), not drug arrest |
| 3021 | DRUGS – SICK ASSIST – HEROIN | Drug / weapon / public order | OOS_admin | 0 | Medical first-responder event (overdose), not drug arrest (3xxx-renumbered duplicate of 1830) |
| 3022 | DRUGS – SICK ASSIST – OTHER NARCOTICS | Drug / weapon / public order | OOS_admin | 0 | Medical first-responder event (overdose), not drug arrest (3xxx-renumbered duplicate of 1831) |
| 3023 | DRUGS – SICK ASSIST – HARMFUL DRUG | Drug / weapon / public order | OOS_admin | 0 | Medical first-responder event (overdose), not drug arrest (3xxx-renumbered duplicate of 1832) |
| 3106 | PROPERTY – ACCIDENTAL DAMAGE | Property destruction / vandalism | OOS_admin | 720 | Accidental damage (not intentional vandalism) — administrative log entry |
| 3016 | FIREARM/WEAPON – ACCIDENTAL INJURY / DEATH | Drug / weapon / public order | OOS_admin | 11 | Accidental firearm discharge — administrative/medical event, not weapon-law violation |
| 3017 | FIREARM/WEAPON – ACCIDENTAL DEATH | Drug / weapon / public order | OOS_admin | 0 | Accidental firearm discharge fatality — administrative/medical event, not weapon-law violation |
| 3119 | FIREARM/WEAPON – FOUND OR CONFISCATED | Drug / weapon / public order | OOS_admin | 496 | Police-recovered weapon (administrative custody event), not a possessor-charged offense |
| 3203 | FIREARM/WEAPON – LOST | Drug / weapon / public order | OOS_admin | 19 | Citizen-reported lost weapon (administrative log), not a possessor-charged offense |
| 3204 | FIREARM/WEAPON – LOST THEN LOCATED | Drug / weapon / public order | OOS_admin | 0 | Lost-weapon recovery (administrative log), not a possessor-charged offense |
| 1843 | DRUGS – PRESENT AT HEROIN | Drug / weapon / public order | OOS_admin | 0 | Witness/situational tag (not a possessor-charged offense); zero events observed, classification fix for correctness |
| 1730 | SEXUAL ASSAULT INVESTIGATION | Sexual assault | OOS_admin | 0 | Investigation-process event (admin), not the underlying offense |
| 1723 | SEARCH WARRANT – RAPE INVESTIGATION | Sexual assault | OOS_admin | 0 | Warrant-service / investigation event (admin), not the underlying offense |
| 1711 | OPEN & GROSS LEWDNESS | Sexual assault | drug_weapon_public_order | 0 | Exposure/lewdness is a public-order misdemeanor (Mass. ch. 272 § 16), not a sexual assault per NIBRS/FBI taxonomy convention. Zero events observed in BOS parquet but worth fixing for correctness and for future cities with non-zero counts. |

### Per-slug movement summary

| From slug | To slug | Events moved |
|---|---|---:|
| Drug / weapon / public order | OOS_admin | **22,999** |
| Property destruction / vandalism | OOS_admin | **720** |
| Sexual assault | OOS_admin | 0 |
| Sexual assault | drug_weapon_public_order | 0 |
| **Total → OOS_admin** | — | **23,719** |
| **Total reclassified (non-OOS → non-OOS)** | — | 0 |

### Expected band-population impact (after fix)

Re-applying `mappings/unified_to_boston_k5.csv` to the corrected
unified categories yields the projected smoke-test band_K5 counts:

| Band | Current (pre-fix) | Projected (post-fix) | Δ |
|---|---:|---:|---:|
| band_0 (Nuisance) | 22,644 | 21,924 | −720 (PROPERTY-ACCIDENTAL drop) |
| band_1 (Theft/Fraud) | 28,432 | 28,432 | 0 |
| band_2 (Serious Property) | 6,848 | 6,848 | 0 |
| band_3 (Drugs/Weapons/Public Order) | 32,670 | 9,671 | **−22,999** (SICK ASSIST + firearm-admin drop) |
| band_4 (Violent) | 23,617 | 23,617 | 0 |
| **Total in-scope** | 114,211 | 90,492 | −23,719 |

band_3 post-fix population (9,671) falls **below the 10k training
threshold**, mirroring what the original BPD-K5 D4 reference saw
(band_3 = 7,221 events, also <10k). This means after the fix:
- Smoke trains: `{band_0, band_1, band_4}`
- Re-derived ref still trains: `{band_0, band_1, band_3, band_4}`
  (re-derived ref band_3 = 11,744 events, above threshold)

The band coverage *will not exactly match* — re-derived ref will
train band_3, smoke won't. **Operator decision needed**: is the
threshold-crossing acceptable, or should the closure criterion be
relaxed to "intersection bands overlap on both metrics"?
Alternatively, lowering MIN_CATEGORY_EVENTS to ~9,500 (just below
projected smoke band_3) would force training of band_3 in both
pipelines — but that's a script change, not a CSV change.

---

## §2 Seattle — `mappings/nibrs_groupA_to_unified.csv`

**File:** 34 mapping rows (NIBRS Group A code → unified 11 slugs).
**Proposed changes:** **None.**

### Audit findings

NIBRS Group A is FBI-standardized as crime-only by design — the Group
B codes (DUI, peeping-tom, family-offense, fugitive, vagrancy, etc.)
contain the admin/non-crime equivalents and are **already excluded**
from the Seattle mapping per the D2 normalization scope. The 24.4%
unmapped rate in `outputs/sea_unmapped_offense_codes.log` is dominated
by `'999'` (24,944 rows = unknown/other) plus Group B codes (~17k) —
all correctly dropped.

Regex sweep flagged 2 rows on the "ASSIST" pattern:
- `40B` "Assisting or Promoting Prostitution" → drug_weapon_public_order. **KEEP** — this is the *crime of assisting in prostitution*, not a service-call. Stays.
- `39B` "Operating/Promoting/Assisting Gambling" → drug_weapon_public_order. **KEEP** — *crime of running a gambling operation*, not a service-call. Stays.

No further admin/service-call patterns detected.

### Phase 2 expansion backlog (not a current audit issue)

Per `outputs/phase1_partial_status.md`, the SEA mapping is missing 14
NIBRS Group A codes that DO appear in Seattle data (kidnapping,
extortion, counterfeiting, fraud subtypes, embezzlement, stolen
property, pornography, bribery, human trafficking, animal cruelty).
These should be added in Phase 2 with the FRAUD-family rows routed to
`OOS_spec_omit` (per the four-city operator-spec) and the legitimate
crime additions routed to their appropriate unified slugs. This is
**addition**, not **reclassification**, so it's outside the scope of
this admin-sweep audit.

---

## §3 Minneapolis — `mappings/min_offense_to_unified.csv`

**File:** 67 mapping rows (MPD short-code → unified 11 slugs).
**Proposed changes:** **1 row.**

### Per-row proposed change

| MPD code | Description | Current slug | Proposed slug | Events in MIN | Rationale |
|---|---|---|---|---:|---|
| ABSVAR | UCR ABSORPTION VARIANCE PLACEHOLDER | Larceny / theft | OOS_admin | 8 | Synthetic admin code used by Minneapolis for UCR cross-classification back-fill of unknown/ambiguous codes; not an actual offense. The current "Larceny / theft" mapping was likely a default-fall-through choice; OOS_admin (or removal from the mapping entirely) is the principled classification. |

### Audit findings — clean otherwise

Minneapolis publishes FBI UCR Part I only — by definition, drugs/
weapons/public-order/vandalism are **structurally absent** from MPD
events. The 66 remaining rows are all explicit UCR Part I crime codes
(murder/manslaughter/rape/robbery/assault/burglary/theft/MV-theft/
arson). No SICK ASSIST, no INVESTIGATE, no WELFARE CHECK patterns
flagged. One false-positive on the TAMPERING pattern (ADLTTN =
ADULTERATION OR PRODUCT TAMPERING, 50 events): this **is** a real
crime (Minn. Stat. § 609.687), correctly mapped to Larceny / theft;
no change.

---

## Summary

| City | Mapping CSV | Total rows | Proposed reclassifications | Events affected |
|---|---|---:|---:|---:|
| Boston | `boston_rms_to_unified.csv` | 341 | 17 | **23,719** |
| Seattle | `nibrs_groupA_to_unified.csv` | 34 | 0 | 0 |
| Minneapolis | `min_offense_to_unified.csv` | 67 | 1 | 8 |
| **Total** | — | 442 | **18** | **23,727** |

## Next step (awaiting operator review)

This audit is **read-only**. Please review the 18 proposed
reclassifications above and indicate:

1. **Boston SICK ASSIST family (7 rows, 22,473 events):** approve all?
2. **Boston FIREARM admin family (5 rows, 526 events):** approve all?
3. **Boston PROPERTY – ACCIDENTAL DAMAGE (1 row, 720 events):** approve?
4. **Boston SEXUAL ASSAULT INVESTIGATION + WARRANT-SERVICE + PRESENT-AT-HEROIN (3 rows, 0 events combined):** approve for correctness?
5. **Boston OPEN & GROSS LEWDNESS reroute (Sexual assault → drug_weapon_public_order, 0 events):** approve?
6. **Minneapolis ABSVAR (1 row, 8 events):** approve?
7. **Threshold-crossing question:** after applying all Boston fixes,
   smoke band_3 falls below the 10k training threshold (projected
   9,671 events). Acceptable, or do we need to relax
   `MIN_CATEGORY_EVENTS` in the script?

Once operator approves, I'll apply the changes to the relevant CSVs,
wait for the operator-side D1-exec re-fetch of
`data/us/bos/events.parquet`, then re-run the smoke-test gate against
`outputs/phase1_boston_reference_unified/reference_metrics_unified.parquet`.
