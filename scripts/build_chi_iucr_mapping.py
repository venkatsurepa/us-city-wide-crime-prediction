"""Build mappings/chi_iucr_to_unified.csv from Chicago IUCR lookup (c7ck-438e).

Per operator Phase 2.1 instruction: STOP for operator review after CSV +
audit are emitted. Do NOT proceed to Chicago ingest until operator approves
audit dispositions.

Outputs:
    mappings/chi_iucr_to_unified.csv
    outputs/chi_iucr_audit_v0.md
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOOKUP_PATH = Path("/tmp/chi_iucr.json")  # pulled from
# https://data.cityofchicago.org/resource/c7ck-438e.json?$limit=5000

CSV_PATH = REPO / "mappings" / "chi_iucr_to_unified.csv"
AUDIT_PATH = REPO / "outputs" / "chi_iucr_audit_v0.md"

# Per us_16city_ingestion_plan_v2 §4 — 11 unified categories.
# Plus OOS_admin / OOS_spec_omit per Boston/Minneapolis precedent.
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

# Operator-spec OMIT categories per Boston/Minneapolis CHANGELOG comment:
# Fraud, Forgery, Kidnapping, Embezzlement, Stolen Property, Bribery,
# Human Trafficking, Animal Cruelty + Group B equivalents
SPEC_OMIT_KEYWORDS = re.compile(
    r"\b(FRAUD|FORGE|FORGERY|COUNTERFEIT|EMBEZZLE|KIDNAP|BRIBERY|"
    r"TRAFFICK|ANIMAL\s*(?:ABUS|CRUELT|FIGHT)|"
    r"STOLEN\s*PROPERTY|IDENTITY\s*THEFT|EXTORTION|BLACKMAIL|"
    r"PORNOGRAPH|CHILD\s*PORN|OBSCENE\s*MATTER|MONEY\s*LAUNDER)\b",
    re.IGNORECASE,
)

# Bucket A keywords (admin/operational; correct to drop, NOT in unified taxonomy)
# Patterned on Boston decomposition Top 10: INVESTIGATE, TOWED, M/V ACCIDENT,
# PROPERTY-LOST/FOUND, MISSING PERSON, SICK/INJURED/MEDICAL, WARRANT,
# ASSIST OTHER AGENCY, etc. IUCR is leaner than BPD; admin codes here are
# the registration / violation / parole / probation family.
ADMIN_KEYWORDS = re.compile(
    r"\b(REGISTER|REGISTRATION|FAIL\s*TO\s*REGISTER|PROBATION|PAROLE|"
    r"VIOLATION\s*OF\s*BAIL|GPS\s*MONITORING|CONCEALED\s*CARRY\s*LICENSE\s*REVOCATION|"
    r"ADULTRY|FORNICATION|BIGAMY|CRIMINAL\s*TRANSMISSION\s*OF\s*HIV|"
    r"VEHICLE\s*TITLE|TAMPER\s*WITH\s*MOTOR\s*VEHICLE|"
    r"COMPOUNDING\s*A\s*CRIME|EAVESDROPPING|DESTRUCTION\s*OF\s*DRAFT\s*CARD|"
    r"OTHER\s*CRIME|FIREARM\s*REGISTRATION|LICENSE\s*VIOLATION|"
    r"SUMMARY\s*CLOSURE|HAZARDOUS\s*MATERIALS\s*VIOLATION|"
    r"DISCLOSE\s*DOMESTIC\s*VIOLENCE\s*VICTIM\s*LOCATION|"
    r"CHILD\s*ABANDONMENT|HARBOR\s*RUNAWAY|CONTRIBUTE\s*TO|"
    r"CHILD\s*ABDUCTION/STRANGER|UNLAWFUL\s*VISITATION|"
    r"NON-?CRIMINAL)\b",
    re.IGNORECASE,
)

# §4 audit keyword-scan: "in-taxonomy" keywords that should NOT show up in
# Bucket A/B rows (would flag misclassification). DAMAGE, WEAPON, FIREARM,
# BALLISTIC, HOMICIDE, ASSAULT, ROBBERY, BURGLARY, THEFT, ARSON, NARCOTIC,
# DRUG. We surface ALL rows where these keywords appear in the
# secondary_description but classification is OOS_admin or OOS_spec_omit.
AUDIT_KEYWORDS = re.compile(
    r"\b(DAMAGE|WEAPON|FIREARM|BALLISTIC|HOMICIDE|ASSAULT|ROBBERY|BURGLAR|"
    r"THEFT|ARSON|NARCOTIC|DRUG|HEROIN|COCAINE|METHAMPHET|CANNABIS|"
    r"SEXUAL|RAPE|MURDER|MANSLAUGHTER)\b",
    re.IGNORECASE,
)


def map_iucr_row(iucr: str, primary: str, secondary: str) -> tuple[str, str]:
    """Return (unified_category_slug, rationale).

    Conservative ordering: spec_omit checked first, then admin, then primary
    category dispatch. Within a primary category, secondary description
    refines aggravated/simple/specific classification.
    """
    full = f"{primary} {secondary}"

    # 1. Operator-spec OMIT first (FRAUD/KIDNAP/STOLEN PROPERTY/etc.)
    if SPEC_OMIT_KEYWORDS.search(full):
        return "OOS_spec_omit", f"operator-spec OMIT keyword match in '{full}'"

    # 2. Admin/operational
    if ADMIN_KEYWORDS.search(full):
        return "OOS_admin", f"admin/operational keyword match in '{full}'"

    # 3. Primary-category dispatch
    p = primary.upper()
    s = secondary.upper()

    if p == "HOMICIDE":
        return "homicide", "primary=HOMICIDE"
    if p == "ARSON":
        # 1030 / 1035 = POSSESSION of explosive/chemical devices -> weapon
        if "POSSESSION" in s:
            return "drug_weapon_public_order", "ARSON-family possession of device -> weapon"
        return "arson", "primary=ARSON"
    if p == "ROBBERY":
        # Includes vehicular hijacking 325/326 (NIBRS treats hijacking as robbery)
        return "robbery", "primary=ROBBERY (incl. vehicular hijacking per NIBRS)"
    if p == "BURGLARY":
        return "burglary", "primary=BURGLARY"
    if p == "MOTOR VEHICLE THEFT":
        return "motor_vehicle_theft", "primary=MOTOR VEHICLE THEFT"
    if p == "THEFT":
        return "larceny_theft", "primary=THEFT"
    if p == "CRIMINAL DAMAGE":
        return "property_destruction_vandalism", "primary=CRIMINAL DAMAGE"

    if p == "ASSAULT":
        if "SIMPLE" in s:
            return "simple_assault", "ASSAULT/SIMPLE"
        if "AGGRAVATED" in s:
            return "aggravated_assault", "ASSAULT/AGGRAVATED"
        return "simple_assault", "ASSAULT default to simple"

    if p == "BATTERY":
        if "SIMPLE" in s or "DOMESTIC BATTERY SIMPLE" in s:
            return "simple_assault", "BATTERY/SIMPLE"
        if "AGGRAVATED" in s:
            return "aggravated_assault", "BATTERY/AGGRAVATED"
        if "PROTECTED EMPLOYEE - HANDS" in s and "NO" in s:
            return "simple_assault", "BATTERY/PROTECTED-NO-INJURY -> simple"
        if "UNBORN CHILD" in s and "AGGRAVATED" not in s:
            return "simple_assault", "BATTERY/UNBORN-non-aggravated -> simple"
        return "aggravated_assault", "BATTERY default to aggravated (battery is contact-based)"

    if p == "CRIMINAL SEXUAL ASSAULT":
        return "sexual_assault", "primary=CRIMINAL SEXUAL ASSAULT"

    if p == "RITUALISM":
        # All RITUALISM codes are aggravated ritual mutilation = aggravated assault
        return "aggravated_assault", "primary=RITUALISM (aggravated mutilation)"

    if p in ("NARCOTICS", "OTHER NARCOTIC VIOLATION"):
        return "drug_weapon_public_order", f"primary={p}"
    if p == "WEAPONS VIOLATION":
        return "drug_weapon_public_order", "primary=WEAPONS VIOLATION"
    if p == "PUBLIC PEACE VIOLATION":
        return "drug_weapon_public_order", "primary=PUBLIC PEACE VIOLATION"
    if p == "GAMBLING":
        return "drug_weapon_public_order", "primary=GAMBLING"
    if p == "LIQUOR LAW VIOLATION":
        return "drug_weapon_public_order", "primary=LIQUOR LAW VIOLATION"
    if p == "CONCEALED CARRY LICENSE VIOLATION":
        return "drug_weapon_public_order", "primary=CONCEALED CARRY LICENSE VIOLATION"
    if p == "PROSTITUTION":
        return "drug_weapon_public_order", "primary=PROSTITUTION (public-order)"
    if p == "CRIMINAL TRESPASS":
        return "drug_weapon_public_order", "primary=CRIMINAL TRESPASS (public-order)"
    if p == "OBSCENITY":
        return "drug_weapon_public_order", "primary=OBSCENITY (public-order)"
    if p == "PUBLIC INDECENCY":
        return "drug_weapon_public_order", "primary=PUBLIC INDECENCY (public-order)"
    if p == "LIQUOR LAW VIOLATION":
        return "drug_weapon_public_order", "primary=LIQUOR LAW VIOLATION"

    if p == "INTERFERENCE WITH PUBLIC OFFICER":
        if "BRIBERY" in s or "OFFICIAL MISCONDUCT" in s:
            return "OOS_spec_omit", "INTERFERENCE/BRIBERY|MISCONDUCT -> operator spec omit"
        return "drug_weapon_public_order", "primary=INTERFERENCE WITH PUBLIC OFFICER (public-order)"

    if p == "INTIMIDATION":
        if "EXTORTION" in s:
            return "OOS_spec_omit", "INTIMIDATION/EXTORTION -> operator spec omit"
        return "simple_assault", "primary=INTIMIDATION -> simple assault (threat-based)"

    if p == "STALKING":
        return "simple_assault", "primary=STALKING -> simple assault (continuing threat)"

    if p == "SEX OFFENSE":
        # CRIMINAL SEXUAL ABUSE = sexual_assault; PUBLIC INDECENCY = public-order;
        # ADULTRY/FORNICATION/BIGAMY = admin (caught above); HIV = admin (caught above)
        if "PUBLIC INDECENCY" in s:
            return "drug_weapon_public_order", "SEX OFFENSE/PUBLIC INDECENCY -> public-order"
        if "ATTEMPT" in s or "SEXUAL" in s or "ABUSE" in s or "SOLICITATION" in s or s == "OTHER":
            return "sexual_assault", f"SEX OFFENSE/{s}"
        return "sexual_assault", f"SEX OFFENSE default ({s})"

    if p == "OFFENSE INVOLVING CHILDREN":
        if "PORNOGRAPH" in s or "PORN" in s:
            return "OOS_spec_omit", "OFF-INV-CHILDREN/PORNOGRAPHY"
        if "SEXUAL ASSAULT" in s or "SEXUAL ABUSE" in s:
            return "sexual_assault", f"OFF-INV-CHILDREN/{s}"
        if "ABDUCTION" in s:
            return "OOS_spec_omit", "OFF-INV-CHILDREN/ABDUCTION -> kidnapping per operator spec"
        if "ENDANGERING" in s or "CHILD ABUSE" in s:
            return "simple_assault", f"OFF-INV-CHILDREN/{s} -> simple assault"
        if "TOBACCO" in s:
            return "drug_weapon_public_order", "OFF-INV-CHILDREN/TOBACCO -> public-order"
        if "DELINQUENCY" in s or "ABANDONMENT" in s or "TRAVEL TICKET" in s or "OTHER OFFENSE" in s or "HARBOR" in s:
            return "OOS_admin", f"OFF-INV-CHILDREN/{s}"
        return "OOS_admin", f"OFF-INV-CHILDREN default ({s})"

    if p == "OTHER OFFENSE":
        # The 48-row catchall — handle by keyword on secondary
        # Generic-other rules:
        if "ANIMAL" in s:
            return "OOS_spec_omit", "OTHER/ANIMAL -> operator-spec animal cruelty"
        if "HARASSMENT" in s or "THREAT" in s:
            return "simple_assault", f"OTHER/{s} -> simple assault (threat-based)"
        if "TELEPHONE THREAT" in s or "OBSCENE TELEPHONE" in s:
            return "simple_assault", f"OTHER/{s} -> simple assault"
        if "MONEY LAUNDER" in s:
            return "OOS_spec_omit", "OTHER/MONEY LAUNDERING -> operator-spec"
        if "BURGLARY TOOLS" in s:
            return "drug_weapon_public_order", "OTHER/BURGLARY-TOOLS -> weapon-adjacent"
        if "ORDER OF PROTECTION" in s or "NO CONTACT" in s:
            return "simple_assault", f"OTHER/{s} -> simple assault (DV-related)"
        if "BODY ARMOR" in s or "BOARD PLANE WITH WEAPON" in s or "CRIMINAL FORTIFICATION" in s:
            return "drug_weapon_public_order", f"OTHER/{s} -> weapon"
        if "ABUSE / NEGLECT - CARE FACILITY" in s:
            return "simple_assault", "OTHER/care-facility-abuse -> simple assault"
        if "TAMPER WITH MOTOR VEHICLE" in s:
            return "property_destruction_vandalism", "OTHER/TAMPER-MV -> vandalism"
        if "FALSE / STOLEN / ALTERED TRP" in s:
            return "OOS_admin", "OTHER/FALSE-TRP -> admin (vehicle plates)"
        if "VEHICLE TITLE" in s:
            return "OOS_admin", "OTHER/VEHICLE-TITLE -> admin"
        if "INTERFERE WITH HIGHER EDUCATION" in s:
            return "drug_weapon_public_order", "OTHER/INTERFERE-EDU -> public-order"
        # Fall-through: probably admin
        return "OOS_admin", f"OTHER/{s} default to admin"

    if p == "CRIMINAL ABORTION":
        return "OOS_admin", "CRIMINAL ABORTION default to admin (rare, legal-context offense)"

    if p == "HUMAN TRAFFICKING":
        return "OOS_spec_omit", "HUMAN TRAFFICKING per operator spec"

    if p == "KIDNAPPING":
        return "OOS_spec_omit", "KIDNAPPING per operator spec"

    if p == "DECEPTIVE PRACTICE":
        return "OOS_spec_omit", "DECEPTIVE PRACTICE (FRAUD family) per operator spec"

    if p == "NON-CRIMINAL":
        return "OOS_admin", "NON-CRIMINAL"

    # Default
    return "OOS_admin", f"UNCLASSIFIED primary={p}; review needed"


def main() -> int:
    data = json.loads(LOOKUP_PATH.read_text())
    print(f"Loaded {len(data)} IUCR codes from {LOOKUP_PATH}")

    rows = []
    for r in data:
        iucr = (r.get("iucr") or "").strip()
        primary = (r.get("primary_description") or "").strip()
        secondary = (r.get("secondary_description") or "").strip()
        index_code = r.get("index_code", "")
        active = r.get("active", True)
        if not iucr:
            continue
        slug, rationale = map_iucr_row(iucr, primary, secondary)
        rows.append({
            "iucr": iucr,
            "primary_description": primary,
            "secondary_description": secondary,
            "index_code": index_code,
            "active": active,
            "unified_category": UNIFIED_LABELS[slug],
            "unified_slug": slug,
            "rationale": rationale,
        })

    rows.sort(key=lambda r: r["iucr"])

    # Write CSV with CHANGELOG header
    header_lines = [
        "# Chicago IUCR -> unified 11-category taxonomy",
        "# Date: 2026-05-16",
        "# Phase 2.1 D7 (deferred from Phase 0) — chi_iucr_to_unified.csv v0",
        "#",
        "# Source: Chicago Police Department - Illinois Uniform Crime Reporting (IUCR) Codes",
        "#   Socrata dataset id: c7ck-438e",
        "#   Endpoint: https://data.cityofchicago.org/resource/c7ck-438e.json",
        "#   Records pulled: 410 (402 active, 8 inactive) on 2026-05-16",
        "#",
        "# Unified 11-category taxonomy (us_16city_ingestion_plan_v2 §4):",
        "#   Homicide / Sexual assault / Robbery / Aggravated assault / Simple assault /",
        "#   Burglary / Larceny / theft / Motor vehicle theft / Arson /",
        "#   Property destruction / vandalism / Drug / weapon / public order",
        "# Plus OOS_admin (admin/operational) and OOS_spec_omit (operator-spec exclusions).",
        "#",
        "# Mapping discipline (per Boston/Minneapolis precedent):",
        "# - Operator-spec OMIT applied first (FRAUD/KIDNAP/STOLEN PROPERTY/HUMAN TRAFFICK/",
        "#   ANIMAL ABUSE/EMBEZZLE/BRIBERY/EXTORTION/PORNOGRAPHY/MONEY LAUNDER).",
        "# - Admin keyword scan applied second (REGISTER/PROBATION/PAROLE/etc.).",
        "# - Then primary-description dispatch with secondary-description refinement.",
        "# - Conservative: when multiple categories apply, more specific or more severe wins.",
        "#",
        "# Severity convention (Illinois Compiled Statutes 720 ILCS 5/12):",
        "# - AGGRAVATED -> aggravated_assault",
        "# - SIMPLE -> simple_assault",
        "# - BATTERY default -> aggravated_assault (contact-based)",
        "# - ASSAULT default -> simple_assault (threat-based)",
        "# - STALKING / INTIMIDATION / HARASSMENT / THREATS -> simple_assault",
        "# - RITUALISM (aggravated ritual mutilation) -> aggravated_assault",
        "# - PROTECTED-EMPLOYEE assault on police is AGGRAVATED per IUCR class",
        "#",
        "# NIBRS faithfulness:",
        "# - Vehicular hijacking (IUCR 325/326) -> robbery (NIBRS 120), not motor_vehicle_theft",
        "# - Possession of explosive/incendiary device (IUCR 1030/1035) -> drug_weapon_public_order",
        "#",
        "# STATUS: v0 awaiting operator review of outputs/chi_iucr_audit_v0.md",
        "# DO NOT use for ingestion until operator approves dispositions.",
        "",
    ]

    with CSV_PATH.open("w", newline="") as fh:
        for line in header_lines:
            fh.write(line + "\n")
        w = csv.DictWriter(fh, fieldnames=[
            "iucr", "primary_description", "secondary_description",
            "index_code", "active", "unified_category", "unified_slug",
            "rationale",
        ])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {CSV_PATH} ({len(rows)} rows)")

    # Audit: surface rows where (a) classification disagrees with primary-desc
    # priors, (b) keyword scan flags in-taxonomy keywords on OOS rows, (c)
    # borderline cases worth operator attention.
    audit_rows = []
    for r in rows:
        slug = r["unified_slug"]
        full = f"{r['primary_description']} {r['secondary_description']}"

        # §4 keyword-scan audit: in-taxonomy keyword appearing on OOS row
        if slug.startswith("OOS"):
            m = AUDIT_KEYWORDS.search(full)
            if m:
                audit_rows.append({
                    "iucr": r["iucr"],
                    "primary": r["primary_description"],
                    "secondary": r["secondary_description"],
                    "disposition": slug,
                    "rationale": r["rationale"],
                    "flag": f"in-taxonomy keyword '{m.group(0)}' on OOS row",
                })

        # Borderline: ASSAULT default-to-simple, BATTERY default-to-aggravated
        if "default to" in r["rationale"]:
            audit_rows.append({
                "iucr": r["iucr"],
                "primary": r["primary_description"],
                "secondary": r["secondary_description"],
                "disposition": slug,
                "rationale": r["rationale"],
                "flag": "default-disposition fallback (no exact rule match)",
            })

        # Borderline: SEX OFFENSE non-obvious
        if r["primary_description"] == "SEX OFFENSE" and slug == "sexual_assault":
            if r["secondary_description"] in ("CRIMINAL TRANSMISSION OF HIV",
                                              "ATTEMPT CRIMINAL SEXUAL ABUSE",
                                              "ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE",
                                              "OTHER"):
                audit_rows.append({
                    "iucr": r["iucr"],
                    "primary": r["primary_description"],
                    "secondary": r["secondary_description"],
                    "disposition": slug,
                    "rationale": r["rationale"],
                    "flag": "SEX OFFENSE secondary-description ambiguous — confirm",
                })

        # Borderline: OFFENSE INVOLVING CHILDREN / OTHER OFFENSE non-obvious
        if r["primary_description"] == "OFFENSE INVOLVING CHILDREN" and slug == "OOS_admin":
            audit_rows.append({
                "iucr": r["iucr"],
                "primary": r["primary_description"],
                "secondary": r["secondary_description"],
                "disposition": slug,
                "rationale": r["rationale"],
                "flag": "Child-related; verify OOS_admin not OOS_spec_omit",
            })

    # Aggregate flags per iucr (one row may match multiple criteria)
    by_iucr: dict[str, dict] = {}
    for a in audit_rows:
        if a["iucr"] not in by_iucr:
            by_iucr[a["iucr"]] = {**a, "flags": [a["flag"]]}
        else:
            by_iucr[a["iucr"]]["flags"].append(a["flag"])

    final_audit = sorted(by_iucr.values(), key=lambda x: x["iucr"])

    # Write audit MD
    lines = [
        "# Chicago IUCR Mapping Audit (v0)",
        "",
        "**Date:** 2026-05-16",
        "**CSV:** `mappings/chi_iucr_to_unified.csv` (v0)",
        "**Status:** AWAITING OPERATOR REVIEW — Chicago ingest blocked until dispositions confirmed",
        "",
        "## Summary",
        "",
        f"- Total IUCR codes mapped: {len(rows)}",
        f"- Operator-spec OMIT (Bucket B): {sum(1 for r in rows if r['unified_slug'] == 'OOS_spec_omit')}",
        f"- Admin/operational (Bucket A): {sum(1 for r in rows if r['unified_slug'] == 'OOS_admin')}",
        f"- In-taxonomy mappings: {sum(1 for r in rows if not r['unified_slug'].startswith('OOS'))}",
        f"- **Audit candidates surfaced:** {len(final_audit)}",
        "",
        "## Per-category breakdown",
        "",
        "| Unified category | Count |",
        "|---|---:|",
    ]
    from collections import Counter
    cat_counter = Counter(r["unified_slug"] for r in rows)
    for slug in [
        "homicide", "sexual_assault", "robbery", "aggravated_assault",
        "simple_assault", "burglary", "larceny_theft", "motor_vehicle_theft",
        "arson", "property_destruction_vandalism", "drug_weapon_public_order",
        "OOS_admin", "OOS_spec_omit",
    ]:
        lines.append(f"| {UNIFIED_LABELS[slug]} | {cat_counter.get(slug, 0)} |")
    lines.append("")

    lines.extend([
        "## §4 keyword-scan audit candidates",
        "",
        "Surfaced via in-taxonomy keyword regex (DAMAGE/WEAPON/FIREARM/BALLISTIC/",
        "HOMICIDE/ASSAULT/ROBBERY/BURGLAR/THEFT/ARSON/NARCOTIC/DRUG/HEROIN/COCAINE/",
        "METHAMPHET/CANNABIS/SEXUAL/RAPE/MURDER/MANSLAUGHTER) on rows whose",
        "disposition is OOS_*, OR default-fallback dispositions where no exact",
        "rule matched, OR ambiguous SEX OFFENSE / OFFENSE INVOLVING CHILDREN rows.",
        "",
        "| IUCR | Primary | Secondary | Disposition | Rationale | Flag(s) |",
        "|---|---|---|---|---|---|",
    ])
    for a in final_audit:
        flags = "; ".join(a["flags"])
        lines.append(
            f"| {a['iucr']} | {a['primary']} | {a['secondary']} | "
            f"{a['disposition']} | {a['rationale']} | {flags} |"
        )
    lines.append("")
    lines.extend([
        "## Operator decisions requested",
        "",
        "Per each audit row above, confirm or override the proposed disposition.",
        "After operator sign-off:",
        "1. Apply any reclassification edits to `mappings/chi_iucr_to_unified.csv`",
        "2. Strip the `# STATUS: v0 awaiting operator review` line from the CSV header",
        "3. Proceed with Chicago 36-month ingest (run_chicago_ingest.py — not yet built)",
        "",
        "## Out of scope for this audit",
        "",
        "- Phase 0 mapping_csv_audit.md style row-by-row gate audit (deferred to",
        "  post-ingest, when unmapped-codes log can be cross-referenced)",
        "- Bucket A/B/C decomposition (only produceable after ingest)",
        "- Chicago-specific freshness probe (deferred to Phase 7)",
    ])

    AUDIT_PATH.write_text("\n".join(lines) + "\n")
    print(f"Wrote {AUDIT_PATH} ({len(final_audit)} audit candidates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
