"""Extend chi_iucr_to_unified.csv with the 22 c7ck-438e gap codes.

Operator-specified dispositions (6):
  710 -> larceny_theft
  760 -> burglary
  1581 -> OOS_spec_omit
  1187 -> OOS_spec_omit
  1192 -> OOS_spec_omit
  2896 -> drug_weapon_public_order

Matrix application for the remaining 16 (rules from prior CHI audit):
  Rule 1: spec-OMIT keyword
  Rule 2: admin qualifier
  Rule 3: BATTERY/ASSAULT default
  Rule 4: CHILDREN/SEX (extended to SEX OFFENSE primary)
  Rule 5: residual OTHER OFFENSE catchall

Output:
  mappings/chi_iucr_to_unified.csv  (v3, +22 rows, CHANGELOG appended)
  outputs/chi_iucr_audit_v2.md      (all 22 dispositions + rule citations)
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CSV_PATH = REPO / "mappings" / "chi_iucr_to_unified.csv"
AUDIT_PATH = REPO / "outputs" / "chi_iucr_audit_v2.md"

UNIFIED_LABELS = {
    "homicide": "Homicide",
    "sexual_assault": "Sexual assault",
    "robbery": "Robbery",
    "aggravated_assault": "Aggravated assault",
    "simple_assault": "Simple assault",
    "burglary": "Burglary",
    "larceny_theft": "Larceny / theft",
    "motor_vehicle_theft": "Motor vehicle theft",
    "arson": "Arson",
    "property_destruction_vandalism": "Property destruction / vandalism",
    "drug_weapon_public_order": "Drug / weapon / public order",
    "OOS_admin": "OOS_admin",
    "OOS_spec_omit": "OOS_spec_omit",
}

# Matrix from apply_chi_audit_matrix.py (Phase 2.1 follow-up)
RULE1_KEYWORDS = re.compile(
    r"\b(FRAUD|FORGERY|COUNTERFEIT|EMBEZZLE|"
    r"STOLEN\s*PROPERTY|"
    r"KIDNAP|FALSE\s*IMPRISONMENT|EXTORTION|"
    r"HUMAN\s*TRAFFICK|TRAFFICKING|"
    r"BRIBERY|"
    r"ANIMAL\s*(?:ABUSE|CRUELTY|FIGHT)|"
    r"FINANCIAL\s*IDENTITY\s*THEFT|"
    r"DECEPTIVE\s*PRACTICE)\b",
    re.IGNORECASE,
)
RULE2_ADMIN = re.compile(
    r"\b(INVESTIGATE|WELFARE\s*CHECK|ASSIST\s*OTHER\s*AGENCY|"
    r"FOUND.*PROPERTY|LOST\s*PROPERTY|"
    r"MISSING\s*PERSON\s*LOCATED|"
    r"SICK\s*ASSIST|MEDICAL|TOWED|WARRANT\s*SERVICE|"
    r"ACCIDENTAL|SUDDEN\s*DEATH|SUICIDE|"
    r"REGISTRATION\s*VIOLATION|FAIL\s*TO\s*REGISTER|"
    r"DUTY\s*TO\s*REPORT|DUTY\s*TO\s*REGISTER|"
    r"PROHIBITED\s*ZONE|SMOKING\s*BAN|HARBOR\s*RUNAWAY|"
    r"CONTRIBUTE\s*TO|CHILD\s*ABANDONMENT|"
    r"SALE\s*OF\s*TRAVEL\s*TICKET|CRIMINAL\s*ABORTION)\b",
    re.IGNORECASE,
)
RULE4_SEXUAL = re.compile(r"\b(SEXUAL|PORN|SOLICITATION\s*OF\s*A?\s*CHILD)\b", re.IGNORECASE)


# All 22 gap codes (operator dispositions for 6; matrix for 16)
GAP_CODES = [
    # (iucr, primary, secondary, n_obs)
    ("710",  "THEFT",                       "THEFT FROM MOTOR VEHICLE",                                    10019),
    ("760",  "BURGLARY",                    "BURGLARY FROM MOTOR VEHICLE",                                  6647),
    ("1581", "SEX OFFENSE",                 "NON-CONSENSUAL DISSEMINATION OF PRIVATE SEXUAL IMAGES",         919),
    ("1187", "DECEPTIVE PRACTICE",          "STATE BENEFITS FRAUD",                                          433),
    ("1192", "DECEPTIVE PRACTICE",          "WIC FRAUD",                                                     169),
    ("2896", "PUBLIC PEACE VIOLATION",      "TIRE DEFLATION DEVICE DEPLOYMENT",                              165),
    ("1573", "SEX OFFENSE",                 "CRIMINAL SEXUAL ABUSE - SEXUAL PENETRATION",                     33),
    ("1518", "OBSCENITY",                   "POST GRAPHIC INFO PORGNOGRAPHIC INTERNET OR POSS GRAPHIC INF",   30),
    ("1101", "DECEPTIVE PRACTICE",          "PUBLIC AID WIRE/MAIL FRAUD - VIA MAIL/PACKAGE/DELIVERY SYS",     29),
    ("1599", "SEX OFFENSE",                 "AGG CRIM SEX ABUSE - VIC 13-16 YOA - OFF 5 YR OLDER PENETRAT",   19),
    ("1726", "OFFENSE INVOLVING CHILDREN",  "MINOR DISSEMINATE INDECENT DEPICT ANOTHER MINOR ELEC DEVICE",    19),
    ("1262", "DECEPTIVE PRACTICE",          "UNAUTH VIDEO RECORD/TRANSMIT LIVE VIDEO UNDER/THRU CLOTHES",     19),
    ("1504", "SEX OFFENSE",                 "SOLICITATION OF A SEXUAL ACT",                                   16),
    ("1102", "DECEPTIVE PRACTICE",          "PBLC AID WIRE AND MAIL FRAUD- UNLAW OBT PBLC AID",               15),
    ("1197", "DECEPTIVE PRACTICE",          "FALSE INFO - CERTIFICATION, LICENSING CRIMINAL BACKGROUND EM",   14),
    ("1577", "SEX OFFENSE",                 "CRIM SEX ABUSE-PENETRATE - OFF < 5 YRS OLDER - VIC 13-16 YOA",   14),
    ("1263", "DECEPTIVE PRACTICE",          "PLACE VIDEO RECORD/TRANSMIT DEVICE - RESTROOM/TAN SALON/CHNG",   13),
    ("1519", "OFFENSE INVOLVING CHILDREN",  "DISTRIBUTION PHOTOGRAPH DEPICTING SEX ORGANS OF CHILD",          12),
    ("1199", "DECEPTIVE PRACTICE",          "PUBLIC AIR WIRE AND MAIL FRAUD - VIA WIRE, RADIO, TELEVISION",    7),
    ("1147", "OTHER OFFENSE",               "INTERNET OFFENSES - ELECTRONIC FENCING",                          6),
    ("3961", "INTIMIDATION",                "INTIMIDATION OF LAW ENFORCEMENT OFFICIAL",                        3),
    ("1145", "OTHER OFFENSE",               "INTENT OF ONLINE SALE OF STOLEN PROPERTY",                        1),
]

OPERATOR_DISPOSITIONS = {
    "710":  ("larceny_theft", "Operator-specified: THEFT FROM MOTOR VEHICLE → larceny/theft"),
    "760":  ("burglary", "Operator-specified: BURGLARY FROM MOTOR VEHICLE → burglary"),
    "1581": ("OOS_spec_omit", "Operator-specified: revenge porn → OOS_spec_omit"),
    "1187": ("OOS_spec_omit", "Operator-specified: STATE BENEFITS FRAUD → OOS_spec_omit (fraud family)"),
    "1192": ("OOS_spec_omit", "Operator-specified: WIC FRAUD → OOS_spec_omit (fraud family)"),
    "2896": ("drug_weapon_public_order", "Operator-specified: tire-deflation device deployment → public-order"),
}


def apply_matrix(iucr: str, primary: str, secondary: str) -> tuple[str, str, str]:
    """Return (slug, rationale, ambiguity_flag).

    ambiguity_flag is non-empty for matrix-ambiguous rows surfaced for operator
    review; the disposition shown is provisional (from CSV precedent or v0 logic).
    """
    full = f"{primary} {secondary}"

    # Rule 1: operator-spec OMIT
    m1 = RULE1_KEYWORDS.search(full)
    if m1:
        return "OOS_spec_omit", f"Rule 1: spec-OMIT keyword '{m1.group(0)}'", ""

    # Rule 2: admin qualifier
    m2 = RULE2_ADMIN.search(full)
    if m2:
        return "OOS_admin", f"Rule 2: admin qualifier '{m2.group(0)}'", ""

    # Rule 4: SEX OFFENSE primary (extended) OR OFFENSE INVOLVING CHILDREN
    if primary == "SEX OFFENSE":
        if RULE4_SEXUAL.search(secondary) or "ABUSE" in secondary.upper() \
                or "PENETRATE" in secondary.upper() or "PENETRATION" in secondary.upper() \
                or "SOLICITATION" in secondary.upper():
            return "sexual_assault", \
                   f"Rule 4 (ext SEX OFFENSE): '{secondary}'", ""
        return "sexual_assault", \
               f"Rule 4 (ext SEX OFFENSE) default: primary=SEX OFFENSE", ""

    if primary == "OFFENSE INVOLVING CHILDREN":
        # Matrix Rule 4: child sexual offenses -> sexual_assault.
        # BUT v2-CSV-precedent treats PORN/INDECENT DEPICT/SEX ORGANS as
        # OOS_spec_omit (porn-family OMIT, consistent with IUCR 1537, 1582).
        # Matrix doesn't explicitly enumerate porn -> ambiguous. Surface.
        if "PORN" in secondary.upper() or "INDECENT DEPICT" in secondary.upper() \
                or "SEX ORGANS" in secondary.upper():
            return "OOS_spec_omit", \
                   "Rule 4 ambiguous: child-porn-family — v2-CSV-precedent " \
                   "(IUCR 1537/1582) treats porn as OOS_spec_omit; matrix Rule 4 " \
                   "strict reading would say sexual_assault. Provisional: " \
                   "OOS_spec_omit per precedent.", \
                   "matrix-ambiguous: child-porn vs sexual_assault — confirm OOS_spec_omit"
        if RULE4_SEXUAL.search(secondary):
            return "sexual_assault", \
                   f"Rule 4 (CHILDREN): sexual content '{secondary}'", ""
        # Other CHILDREN family — falls to admin
        return "OOS_admin", "Rule 4 (CHILDREN): no sexual/abuse keyword", ""

    # Rule 5: residual OTHER OFFENSE
    if primary == "OTHER OFFENSE":
        sec_upper = secondary.upper()
        if "WEAPONS VIOLATION" in sec_upper:
            return "drug_weapon_public_order", \
                   "Rule 5: OTHER WEAPONS VIOLATION -> weapons content", ""
        if "ARSON" in sec_upper or "EXPLOSIVE INCIDENT" in sec_upper:
            return "arson", "Rule 5: OTHER ARSON / EXPLOSIVE INCIDENT", ""
        # 1147 ELECTRONIC FENCING — strict Rule 5 = OOS_admin; semantically
        # stolen-property trafficking. v2-CSV-precedent: STOLEN PROPERTY ->
        # OOS_spec_omit. Surface as ambiguous.
        if "FENCING" in sec_upper or "STOLEN PROPERTY" in sec_upper:
            return "OOS_spec_omit", \
                   "Rule 5 ambiguous: matrix strict would say OOS_admin; " \
                   "v2-CSV-precedent for STOLEN PROPERTY says OOS_spec_omit. " \
                   "Provisional: OOS_spec_omit per precedent.", \
                   "matrix-ambiguous: FENCING/STOLEN-PROP-residual " \
                   "— confirm OOS_spec_omit"
        return "OOS_admin", f"Rule 5: OTHER OFFENSE residual '{secondary}'", ""

    # Special: OBSCENITY primary (no matrix rule; v0 mapping puts OBSCENITY ->
    # drug_weapon_public_order; v2 spec_omit regex includes PORNOGRAPH).
    # Note: CPD data has misspelling "PORGNOGRAPHIC" — match P*RNOGR and PORGN.
    if primary == "OBSCENITY":
        sec_u = secondary.upper()
        porn_match = ("PORN" in sec_u or "PORG" in sec_u  # PORGNOGRAPHIC typo
                      or "PORNOGR" in sec_u or "PORGNOGR" in sec_u
                      or "OBSCENE" in sec_u or "GRAPHIC" in sec_u)
        if porn_match:
            return "OOS_spec_omit", \
                   "Matrix-ambiguous: OBSCENITY not in operator matrix. " \
                   "v0-CSV-precedent: PORNOGRAPH keyword -> OOS_spec_omit. " \
                   "Provisional: OOS_spec_omit per v0 precedent " \
                   "(CPD-data 'PORGNOGRAPHIC' misspelling matched).", \
                   "matrix-ambiguous: OBSCENITY/PORN — confirm OOS_spec_omit"
        return "drug_weapon_public_order", \
               "OBSCENITY primary -> public-order (v0 default)", ""

    # Special: INTIMIDATION primary (no matrix rule; v0 mapping -> simple_assault)
    if primary == "INTIMIDATION":
        return "simple_assault", \
               "Matrix-ambiguous: INTIMIDATION not in operator matrix. " \
               "v0-CSV-precedent: INTIMIDATION primary -> simple_assault " \
               "(threat-based). Provisional: simple_assault per v0 precedent.", \
               "matrix-ambiguous: INTIMIDATION primary — confirm simple_assault"

    # Fall-through
    return "OOS_admin", "No matrix rule matched", "matrix-ambiguous: surface for operator"


def main() -> int:
    # Build the 22 new rows with dispositions
    new_rows = []
    matrix_clean = []
    matrix_ambiguous = []
    operator_specified = []

    for iucr, primary, secondary, n_obs in GAP_CODES:
        if iucr in OPERATOR_DISPOSITIONS:
            slug, rationale = OPERATOR_DISPOSITIONS[iucr]
            ambiguity = ""
            operator_specified.append((iucr, primary, secondary, n_obs, slug, rationale))
        else:
            slug, rationale, ambiguity = apply_matrix(iucr, primary, secondary)
            if ambiguity:
                matrix_ambiguous.append((iucr, primary, secondary, n_obs, slug, rationale, ambiguity))
            else:
                matrix_clean.append((iucr, primary, secondary, n_obs, slug, rationale))
        new_rows.append({
            "iucr": iucr,
            "primary_description": primary,
            "secondary_description": secondary,
            "index_code": "",  # not in c7ck-438e lookup
            "active": "True",
            "unified_category": UNIFIED_LABELS[slug],
            "unified_slug": slug,
            "rationale": rationale,
            "review_after_first_ingest": "true" if ambiguity else "",
        })

    # Load existing CSV (preserve all rows + header). Drop any prior versions
    # of the 22 gap codes — new rows are authoritative (idempotent on re-run).
    gap_iucr_set = {iucr for iucr, _, _, _ in GAP_CODES}
    existing_rows = []
    dropped_prior = 0
    with CSV_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            if row["iucr"] in gap_iucr_set:
                dropped_prior += 1
                continue
            existing_rows.append(row)
    print(f"Existing CSV rows (excl. prior gap-code attempts): {len(existing_rows)} "
          f"(dropped {dropped_prior} prior gap-code rows)")
    print(f"New rows to add: {len(new_rows)}")

    all_rows = existing_rows + new_rows
    print(f"Total after extension: {len(all_rows)}")
    # Sanity-check dedup
    seen_iucr = set()
    dedup_rows = []
    for r in all_rows:
        if r["iucr"] in seen_iucr:
            print(f"UNEXPECTED DUPLICATE iucr={r['iucr']}")
            continue
        seen_iucr.add(r["iucr"])
        dedup_rows.append(r)
    print(f"After dedup: {len(dedup_rows)}")
    # Sort by IUCR for readability
    dedup_rows.sort(key=lambda r: r["iucr"])

    # Build v3 header — add CHANGELOG entry for v3
    header_lines = [
        "# CHANGELOG",
        "# 2026-05-16  Phase 2.1 closure FOLLOW-UP — c7ck-438e gap-code extension:",
        "#   v3 adds 22 IUCR codes observed in raw CPD Crimes dataset but absent",
        "#   from the c7ck-438e IUCR lookup (lookup is stale relative to data feed;",
        "#   see outputs/chi_unmapped_decomposition.md v1 for original discovery).",
        "#",
        "#   Operator-specified dispositions (6 codes):",
        "#     710  THEFT FROM MOTOR VEHICLE        -> larceny_theft",
        "#     760  BURGLARY FROM MOTOR VEHICLE     -> burglary",
        "#     1581 NON-CONSENSUAL DISSEM. SEX IMG  -> OOS_spec_omit",
        "#     1187 STATE BENEFITS FRAUD             -> OOS_spec_omit",
        "#     1192 WIC FRAUD                        -> OOS_spec_omit",
        "#     2896 TIRE DEFLATION DEVICE DEPLOY     -> drug_weapon_public_order",
        "#",
        "#   Matrix-applied dispositions (16 codes via Phase 2.1 5-rule matrix):",
        "#     Rule 1 spec-OMIT: 1101, 1102, 1199, 1262, 1263, 1197, 1145 (FRAUD/DECEPTIVE PRACTICE/STOLEN PROPERTY)",
        "#     Rule 4 SEX OFFENSE: 1573, 1599, 1504, 1577 (sexual_assault)",
        "#     Matrix-ambiguous (provisional from v0/v2 precedent, surfaced for review):",
        "#       1518 OBSCENITY/PORNOGRAPH -> OOS_spec_omit (review_after_first_ingest=true)",
        "#       1726 OFFENSE INVOLVING CHILDREN/INDECENT DEPICT -> OOS_spec_omit (review)",
        "#       1519 OFFENSE INVOLVING CHILDREN/SEX ORGANS -> OOS_spec_omit (review)",
        "#       1147 OTHER OFFENSE/FENCING -> OOS_spec_omit (review)",
        "#       3961 INTIMIDATION/OF LAW ENFORCEMENT -> simple_assault (review)",
        "#   See outputs/chi_iucr_audit_v2.md for full rule citations.",
        "#",
        "# 2026-05-16  Phase 2.1 closure — operator final dispositions applied:",
        "#   v0 (2026-05-16): initial mapping built from c7ck-438e IUCR lookup, 410 codes.",
        "#                    34 audit candidates surfaced (outputs/chi_iucr_audit_v0.md).",
        "#   v1 (2026-05-16): operator-supplied 5-rule matrix applied to all 34 candidates.",
        "#                    33/34 matrix-matched (rules 1=13, 2=10, 3=3, 4=4, 5=3);",
        "#                    1 truly-ambiguous code (IUCR 1780). 2 disposition changes",
        "#                    from v0: IUCR 5003 OOS_admin -> arson; IUCR 5007 OOS_admin",
        "#                    -> drug_weapon_public_order. See outputs/chi_iucr_audit_v1.md.",
        "#   v2 (2026-05-16): operator-confirmed final disposition for IUCR 1780",
        "#                    = OOS_admin with review_after_first_ingest=true annotation.",
        "#                    STATUS gate removed. Mapping authorized for first ingest.",
        "#",
        "# Chicago IUCR -> unified 11-category taxonomy",
        "# Date: 2026-05-16",
        "# Phase 2.1 — chi_iucr_to_unified.csv v3 (c7ck-438e gap-code extended; 432 rows)",
        "#",
        "# Source: Chicago Police Department - Illinois Uniform Crime Reporting (IUCR) Codes",
        "#   Socrata dataset id: c7ck-438e",
        "#   Endpoint: https://data.cityofchicago.org/resource/c7ck-438e.json",
        "#   Records pulled: 410 active+inactive codes on 2026-05-16",
        "#   +22 gap codes observed in raw CPD Crimes dataset (ijzp-q8t2) but",
        "#   absent from c7ck-438e at pull time. See outputs/chi_iucr_audit_v2.md.",
        "#",
        "# Unified 11-category taxonomy (us_16city_ingestion_plan_v2 §4):",
        "#   Homicide / Sexual assault / Robbery / Aggravated assault / Simple assault /",
        "#   Burglary / Larceny / theft / Motor vehicle theft / Arson /",
        "#   Property destruction / vandalism / Drug / weapon / public order",
        "# Plus OOS_admin (admin/operational) and OOS_spec_omit (operator-spec exclusions).",
        "#",
        "# Lookup-key normalization (IUCR 4-char zero-padded in raw CPD Crimes dataset,",
        "# 3-char-or-alphanumeric in IUCR lookup): both sides lstrip('0') before match.",
        "#",
        "# review_after_first_ingest=true: matrix-ambiguous codes with provisional",
        "# dispositions; revisit if any volume-driven concern. v2 codes: 1780.",
        "# v3 codes: 1518, 1726, 1519, 1147, 3961.",
        "",
    ]

    fields = ["iucr", "primary_description", "secondary_description",
              "index_code", "active", "unified_category", "unified_slug",
              "rationale", "review_after_first_ingest"]
    with CSV_PATH.open("w", newline="") as fh:
        for line in header_lines:
            fh.write(line + "\n")
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in dedup_rows:
            w.writerow({k: r.get(k, "") for k in fields})
    print(f"Wrote v3 CSV: {CSV_PATH} ({len(dedup_rows)} rows)")

    # Emit audit MD
    lines = [
        "# Chicago IUCR Mapping Audit (v2) — c7ck-438e gap-code extension",
        "",
        "**Date:** 2026-05-16",
        "**CSV:** `mappings/chi_iucr_to_unified.csv` (v3, gap-extended)",
        "**Trigger:** Bucket C investigation surfaced 22 IUCR codes in raw CPD",
        "Crimes dataset (`ijzp-q8t2`) absent from the canonical IUCR lookup",
        "(`c7ck-438e`); see outputs/chi_unmapped_decomposition.md v1.",
        "",
        "## Operator-specified dispositions (6 codes)",
        "",
        "| IUCR | Count (36mo) | Primary | Secondary | Disposition | Rationale |",
        "|---|---:|---|---|---|---|",
    ]
    for iucr, primary, secondary, n_obs, slug, rationale in operator_specified:
        lines.append(f"| {iucr} | {n_obs:,} | {primary} | {secondary} | {UNIFIED_LABELS[slug]} | {rationale} |")
    lines.extend([
        "",
        "## Matrix-applied dispositions (11 codes, no ambiguity)",
        "",
        "| IUCR | Count | Primary | Secondary | Disposition | Rule + rationale |",
        "|---|---:|---|---|---|---|",
    ])
    for iucr, primary, secondary, n_obs, slug, rationale in matrix_clean:
        lines.append(f"| {iucr} | {n_obs:,} | {primary} | {secondary} | {UNIFIED_LABELS[slug]} | {rationale} |")
    lines.extend([
        "",
        "## Matrix-ambiguous (5 codes) — provisional dispositions; operator review requested",
        "",
        "These codes do not match a single matrix rule cleanly. The provisional",
        "disposition below derives from v0/v2 CSV precedent for analogous codes;",
        "each is flagged with `review_after_first_ingest=true` in the CSV so any",
        "volume-driven concern surfaces in the next decomposition.",
        "",
        "| IUCR | Count | Primary | Secondary | Provisional | Ambiguity | Rationale |",
        "|---|---:|---|---|---|---|---|",
    ])
    for iucr, primary, secondary, n_obs, slug, rationale, amb in matrix_ambiguous:
        lines.append(f"| {iucr} | {n_obs:,} | {primary} | {secondary} | "
                     f"{UNIFIED_LABELS[slug]} | {amb} | {rationale} |")
    lines.extend([
        "",
        "## Disposition counts",
        "",
        "| Bucket | Codes | Total events (36mo) |",
        "|---|---:|---:|",
    ])
    from collections import Counter
    cat_count = Counter()
    cat_events = Counter()
    for iucr, primary, secondary, n_obs in GAP_CODES:
        row = next(r for r in new_rows if r["iucr"] == iucr)
        slug = row["unified_slug"]
        cat_count[slug] += 1
        cat_events[slug] += n_obs
    for slug in ["homicide","sexual_assault","robbery","aggravated_assault",
                 "simple_assault","burglary","larceny_theft","motor_vehicle_theft",
                 "arson","property_destruction_vandalism","drug_weapon_public_order",
                 "OOS_admin","OOS_spec_omit"]:
        if cat_count[slug]:
            lines.append(f"| {UNIFIED_LABELS[slug]} | {cat_count[slug]} | {cat_events[slug]:,} |")
    lines.extend([
        "",
        "## Projected impact on re-ingest",
        "",
        f"- 22 gap codes covered, {sum(n for _,_,_,n in GAP_CODES):,} previously-Bucket-C events now classified",
        f"- Larceny/theft + burglary + drug_weapon_public_order + sexual_assault MAPPED: ~{cat_events['larceny_theft']+cat_events['burglary']+cat_events['drug_weapon_public_order']+cat_events['sexual_assault']:,} events recovered into final parquet",
        f"- OOS_spec_omit (Bucket B): +{cat_events['OOS_spec_omit']:,} events",
        "- Bucket C expected to drop from 2.44% to <0.5% (only post-extension new codes remain)",
        "",
        "## Next steps",
        "",
        "1. Re-run Chicago ingest with v3 mapping (overwrites data/us/chi/events.parquet)",
        "2. Re-emit outputs/chi_unmapped_decomposition.md (overwrites prior v1)",
        "3. Gate verdict: PASS if Bucket C < 5% (expected near zero)",
    ])
    AUDIT_PATH.write_text("\n".join(lines) + "\n")
    print(f"Wrote audit: {AUDIT_PATH}")

    print()
    print(f"  Operator-specified: {len(operator_specified)}")
    print(f"  Matrix-clean:       {len(matrix_clean)}")
    print(f"  Matrix-ambiguous:   {len(matrix_ambiguous)} (surfaced for review)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
