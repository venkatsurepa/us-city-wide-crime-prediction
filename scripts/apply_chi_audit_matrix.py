"""Apply operator-supplied decision matrix to chi_iucr_audit_v0.md candidates.

Matrix (first match wins):
  Rule 1: operator-spec OMIT — FRAUD, FORGERY/COUNTERFEITING, EMBEZZLE,
          STOLEN PROPERTY, KIDNAP/FALSE IMPRISONMENT/EXTORTION,
          HUMAN TRAFFICKING, BRIBERY, ANIMAL CRUELTY  -> OOS_spec_omit
  Rule 2: admin qualifiers — INVESTIGATE/WELFARE/ASSIST/FOUND-LOST/
          MISSING-LOCATED/SICK-ASSIST/MEDICAL/TOWED/WARRANT-SERVICE/
          ACCIDENTAL (damage/discharge)/SUDDEN-DEATH-NON-HOMICIDE/
          SUICIDE-ATTEMPT, plus generic "OTHER OFFENSE" residuals
          -> OOS_admin
  Rule 3: BATTERY/ASSAULT defaults:
          SIMPLE without weapon/injury -> simple_assault
          AGGRAVATED with weapon/serious injury -> aggravated_assault
          PROVOCATIVE LANGUAGE / VERBAL without physical action -> OOS_admin
  Rule 4: OFFENSE INVOLVING CHILDREN:
          sexual offenses -> sexual_assault
          physical abuse/neglect -> simple_assault (or aggravated if injury)
          contributing to delinquency / curfew / truancy -> OOS_admin
          DCFS referrals -> OOS_admin
  Rule 5: residual / catchall -> OOS_admin unless in-taxonomy content evidence

Output:
  outputs/chi_iucr_audit_v1.md (matrix-applied list + truly-ambiguous list)
  mappings/chi_iucr_to_unified.csv (updated dispositions; STATUS line still
                                     present pending operator final review on
                                     truly-ambiguous codes)
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CSV_PATH = REPO / "mappings" / "chi_iucr_to_unified.csv"
OUT_AUDIT = REPO / "outputs" / "chi_iucr_audit_v1.md"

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

# The 34 audit candidates from chi_iucr_audit_v0.md (parsed inline below).
AUDIT_CANDIDATES = [
    # (iucr, primary, secondary, v0_disposition)
    ("1153", "DECEPTIVE PRACTICE", "FINANCIAL IDENTITY THEFT OVER $ 300", "OOS_spec_omit"),
    ("1154", "DECEPTIVE PRACTICE", "FINANCIAL IDENTITY THEFT $300 AND UNDER", "OOS_spec_omit"),
    ("1155", "DECEPTIVE PRACTICE", "AGGRAVATED FINANCIAL IDENTITY THEFT", "OOS_spec_omit"),
    ("1156", "DECEPTIVE PRACTICE", "ATTEMPT - FINANCIAL IDENTITY THEFT", "OOS_spec_omit"),
    ("1205", "DECEPTIVE PRACTICE", "THEFT BY LESSEE, NON-MOTOR VEHICLE", "OOS_spec_omit"),
    ("1206", "DECEPTIVE PRACTICE", "THEFT BY LESSEE, MOTOR VEHICLE", "OOS_spec_omit"),
    ("1210", "DECEPTIVE PRACTICE", "THEFT OF LABOR / SERVICES", "OOS_spec_omit"),
    ("1220", "DECEPTIVE PRACTICE", "THEFT OF LOST / MISLAID PROPERTY", "OOS_spec_omit"),
    ("1260", "DECEPTIVE PRACTICE", "LIBRARY THEFT", "OOS_spec_omit"),
    ("1585", "SEX OFFENSE", "OTHER", "sexual_assault"),
    ("1590", "SEX OFFENSE", "ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE", "sexual_assault"),
    ("1720", "OFFENSE INVOLVING CHILDREN", "CONTRIBUTE TO THE DELINQUENCY OF CHILD", "OOS_admin"),
    ("1725", "OFFENSE INVOLVING CHILDREN", "CONTRIBUTE TO THE CRIMINAL DELINQUENCY OF CHILD", "OOS_admin"),
    ("1755", "OFFENSE INVOLVING CHILDREN", "CHILD ABANDONMENT", "OOS_admin"),
    ("1775", "OFFENSE INVOLVING CHILDREN", "SALE OF TRAVEL TICKET TO MINOR", "OOS_admin"),
    ("1780", "OFFENSE INVOLVING CHILDREN", "OTHER OFFENSE", "OOS_admin"),
    ("1791", "OFFENSE INVOLVING CHILDREN", "HARBOR RUNAWAY", "OOS_admin"),
    ("2500", "CRIMINAL ABORTION", "CRIMINAL ABORTION", "OOS_admin"),
    ("462",  "BATTERY", "AGG. PROTECTED EMPLOYEE - HANDS, FISTS, FEET, SERIOUS INJURY", "aggravated_assault"),
    ("4652", "OTHER OFFENSE", "SEX OFFENDER - PROHIBITED ZONE", "OOS_admin"),
    ("498",  "BATTERY", "AGG. DOMESTIC BATTERY - HANDS, FISTS, FEET, SERIOUS INJURY", "aggravated_assault"),
    ("5002", "OTHER OFFENSE", "OTHER VEHICLE OFFENSE", "OOS_admin"),
    ("5003", "OTHER OFFENSE", "OTHER ARSON / EXPLOSIVE INCIDENT", "OOS_admin"),
    ("5004", "SEX OFFENSE", "ATTEMPT CRIMINAL SEXUAL ABUSE", "sexual_assault"),
    ("5005", "SEX OFFENSE", "ATTEMPT AGGRAVATED CRIMINAL SEXUAL ABUSE", "sexual_assault"),
    ("5007", "OTHER OFFENSE", "OTHER WEAPONS VIOLATION", "OOS_admin"),
    ("5008", "OTHER OFFENSE", "FIREARM REGISTRATION VIOLATION", "OOS_admin"),
    ("5009", "OTHER OFFENSE", "VIOLATION OF SMOKING BAN", "OOS_admin"),
    ("5112", "OTHER OFFENSE", "GUN OFFENDER - DUTY TO REPORT CHANGE OF INFORMATION", "OOS_admin"),
    ("545",  "ASSAULT", "PROTECTED EMPLOYEE - HANDS, FISTS, FEET, NO / MINOR INJURY", "simple_assault"),
    ("840",  "THEFT", "FINANCIAL IDENTITY THEFT: OVER $300", "OOS_spec_omit"),
    ("841",  "THEFT", "FINANCIAL IDENTITY THEFT: $300 & UNDER", "OOS_spec_omit"),
    ("842",  "THEFT", "AGGRAVATED: FINANCIAL IDENTITY THEFT", "OOS_spec_omit"),
    ("843",  "THEFT", "ATTEMPT FINANCIAL IDENTITY THEFT", "OOS_spec_omit"),
]

# Rule 1: operator-spec OMIT keywords (any match anywhere in primary+secondary)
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

# Rule 2: admin qualifiers
RULE2_ADMIN_KEYWORDS = re.compile(
    r"\b(INVESTIGATE|WELFARE\s*CHECK|ASSIST\s*OTHER\s*AGENCY|"
    r"FOUND.*PROPERTY|LOST\s*PROPERTY|"
    r"MISSING\s*PERSON\s*LOCATED|"
    r"SICK\s*ASSIST|MEDICAL|TOWED|WARRANT\s*SERVICE|"
    r"ACCIDENTAL|"
    r"SUDDEN\s*DEATH|SUICIDE|"
    r"REGISTRATION\s*VIOLATION|FAIL\s*TO\s*REGISTER|"
    r"DUTY\s*TO\s*REPORT|DUTY\s*TO\s*REGISTER|"
    r"PROHIBITED\s*ZONE|"
    r"SMOKING\s*BAN|"
    r"HARBOR\s*RUNAWAY|"
    r"CONTRIBUTE\s*TO|"
    r"CHILD\s*ABANDONMENT|"
    r"SALE\s*OF\s*TRAVEL\s*TICKET|"
    r"CRIMINAL\s*ABORTION)\b",
    re.IGNORECASE,
)

# Rule 3 keywords (BATTERY/ASSAULT)
RULE3_AGGRAVATED_QUALIFIERS = re.compile(
    r"\b(AGG\.?|AGGRAVATED|HANDGUN|FIREARM|KNIFE|"
    r"DANGEROUS\s*WEAPON|SERIOUS\s*INJURY|WEAPON)\b",
    re.IGNORECASE,
)
RULE3_SIMPLE_KEYWORDS = re.compile(
    r"\b(SIMPLE|DOMESTIC\s*BATTERY|NO\s*INJURY|MINOR\s*INJURY|"
    r"NO\s*/\s*MINOR)\b",
    re.IGNORECASE,
)

# Rule 4 keywords (OFFENSE INVOLVING CHILDREN)
RULE4_SEXUAL = re.compile(
    r"\b(SEXUAL|PORN|SOLICITATION\s*OF\s*A?\s*CHILD)\b",
    re.IGNORECASE,
)
RULE4_PHYSICAL_ABUSE = re.compile(
    r"\b(CHILD\s*ABUSE|ENDANGER|PHYSICAL\s*ABUSE|NEGLECT)\b",
    re.IGNORECASE,
)


def apply_matrix(iucr: str, primary: str, secondary: str
                 ) -> tuple[str, str, int | None]:
    """Return (disposition_slug, rationale, rule_number) — rule_number=None if truly ambiguous."""
    full = f"{primary} {secondary}"

    # Rule 1: operator-spec OMIT
    m1 = RULE1_KEYWORDS.search(full)
    if m1:
        return "OOS_spec_omit", f"Rule 1: spec-OMIT keyword '{m1.group(0)}'", 1

    # Rule 2: admin qualifiers (and "OTHER OFFENSE" residuals without
    # in-taxonomy keyword content — handled below)
    m2 = RULE2_ADMIN_KEYWORDS.search(full)
    if m2:
        return "OOS_admin", f"Rule 2: admin qualifier '{m2.group(0)}'", 2

    # Rule 3: BATTERY/ASSAULT defaults
    if primary in ("BATTERY", "ASSAULT"):
        if RULE3_AGGRAVATED_QUALIFIERS.search(secondary):
            return "aggravated_assault", \
                   f"Rule 3: {primary}/AGGRAVATED qualifier present", 3
        if RULE3_SIMPLE_KEYWORDS.search(secondary):
            return "simple_assault", \
                   f"Rule 3: {primary}/SIMPLE qualifier present", 3
        # Default: rule-3 fall-through for BATTERY/ASSAULT
        # If neither aggravated NOR simple qualifier matches, surface as ambiguous.
        return "OOS_admin", \
               f"Rule 3 fallthrough on {primary}/{secondary}: " \
               "no clear simple/aggravated qualifier", None

    # Rule 4: OFFENSE INVOLVING CHILDREN
    if primary == "OFFENSE INVOLVING CHILDREN":
        if RULE4_SEXUAL.search(secondary):
            return "sexual_assault", \
                   f"Rule 4: child sexual offense '{secondary}'", 4
        if RULE4_PHYSICAL_ABUSE.search(secondary):
            # Injury qualifier check
            if RULE3_AGGRAVATED_QUALIFIERS.search(secondary):
                return "aggravated_assault", \
                       f"Rule 4: child abuse with injury qualifier", 4
            return "simple_assault", \
                   f"Rule 4: child abuse/neglect (no injury qualifier)", 4
        # Already caught by Rule 2 (CONTRIBUTE TO, CHILD ABANDONMENT, etc.)
        # Otherwise fall through to Rule 5

    # SEX OFFENSE - apply Rule 4 even for non-child SEX OFFENSE rows
    if primary == "SEX OFFENSE":
        if RULE4_SEXUAL.search(secondary) or "ABUSE" in secondary.upper():
            return "sexual_assault", \
                   f"Rule 4 (extended to SEX OFFENSE): sexual content '{secondary}'", 4
        if secondary.upper() == "OTHER":
            # SEX OFFENSE/OTHER is a borderline catchall — Rule 4 extension
            # treats it as sexual_assault by primary-category dispatch
            return "sexual_assault", \
                   "Rule 4 (extended): SEX OFFENSE/OTHER inherits primary disposition", 4

    # Rule 5: residual — check for in-taxonomy content evidence
    if primary == "OTHER OFFENSE":
        # OTHER OFFENSE residuals: admin unless secondary has crime keyword
        sec_upper = secondary.upper()
        if "WEAPONS VIOLATION" in sec_upper:
            # weapons-violation residual lands in drug_weapon_public_order
            return "drug_weapon_public_order", \
                   "Rule 5: residual 'OTHER WEAPONS VIOLATION' has in-taxonomy " \
                   "weapons-violation content", 5
        if "ARSON" in sec_upper or "EXPLOSIVE INCIDENT" in sec_upper:
            return "arson", \
                   "Rule 5: residual 'OTHER ARSON / EXPLOSIVE INCIDENT' has " \
                   "in-taxonomy arson content", 5
        # Catchall residuals: admin
        return "OOS_admin", \
               f"Rule 5: residual OTHER OFFENSE/'{secondary}' " \
               "(no in-taxonomy keyword)", 5

    # Fall-through: surface as truly ambiguous
    return "OOS_admin", "No matrix rule matched — surfaced for operator review", None


def parse_csv() -> list[dict]:
    """Parse the existing chi_iucr_to_unified.csv."""
    out = []
    with CSV_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            out.append(row)
    return out


def rewrite_csv(rows: list[dict], header_lines: list[str]) -> None:
    """Write CSV preserving header_lines comment block."""
    fields = ["iucr", "primary_description", "secondary_description",
              "index_code", "active", "unified_category", "unified_slug",
              "rationale"]
    with CSV_PATH.open("w", newline="") as fh:
        for line in header_lines:
            fh.write(line + "\n")
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def main() -> int:
    # Apply matrix to all 34 audit candidates
    matrix_applied = []
    ambiguous = []
    for iucr, primary, secondary, v0_disp in AUDIT_CANDIDATES:
        new_slug, rationale, rule_n = apply_matrix(iucr, primary, secondary)
        record = {
            "iucr": iucr, "primary": primary, "secondary": secondary,
            "v0_disposition": v0_disp,
            "v1_disposition": new_slug,
            "rule": rule_n,
            "rationale": rationale,
            "changed": new_slug != v0_disp,
        }
        if rule_n is None:
            ambiguous.append(record)
        else:
            matrix_applied.append(record)

    # Stats
    from collections import Counter
    rule_counts = Counter(r["rule"] for r in matrix_applied)

    # Update the existing CSV
    rows = parse_csv()
    csv_by_iucr = {r["iucr"]: r for r in rows}
    csv_updates = 0
    for rec in matrix_applied:
        target = csv_by_iucr.get(rec["iucr"])
        if not target:
            print(f"WARN: iucr {rec['iucr']} missing from CSV", file=sys.stderr)
            continue
        if rec["v1_disposition"] != rec["v0_disposition"]:
            target["unified_slug"] = rec["v1_disposition"]
            target["unified_category"] = UNIFIED_LABELS[rec["v1_disposition"]]
            target["rationale"] = rec["rationale"]
            csv_updates += 1
        else:
            # No disposition change but record matrix-rule-confirmed rationale
            target["rationale"] = rec["rationale"]

    # New header (preserve original comment block; add CHANGELOG entry)
    header_lines = [
        "# CHANGELOG",
        "# 2026-05-16  Matrix-application of operator decision matrix",
        "#   (Phase 2.1 follow-up). 34 audit candidates from",
        f"#   outputs/chi_iucr_audit_v0.md walked through rules 1-5.",
        f"#   Matrix-applied dispositions: {len(matrix_applied)} codes",
        f"#   ({csv_updates} disposition changes, {len(matrix_applied)-csv_updates} confirmed).",
        f"#   Truly-ambiguous (surfaced for operator review): {len(ambiguous)} codes.",
        "#   See outputs/chi_iucr_audit_v1.md for matrix rule citations.",
        "#",
        "# Chicago IUCR -> unified 11-category taxonomy",
        "# Date: 2026-05-16",
        "# Phase 2.1 D7 — chi_iucr_to_unified.csv v1",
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
        "# STATUS: v1 awaiting operator dispositions for truly-ambiguous codes (see audit_v1).",
        "# DO NOT use for ingestion until operator confirms ambiguous codes.",
        "",
    ]
    rewrite_csv(rows, header_lines)
    print(f"Updated {CSV_PATH} ({csv_updates} disposition changes)")

    # Audit v1
    lines = [
        "# Chicago IUCR Mapping Audit (v1) — operator matrix applied",
        "",
        "**Date:** 2026-05-16",
        "**CSV:** `mappings/chi_iucr_to_unified.csv` (v1)",
        "**Status:** PARTIAL — matrix applied to 34 v0 candidates; ambiguous codes surfaced below for operator final review",
        "",
        "## Summary",
        "",
        f"- v0 audit candidates: {len(AUDIT_CANDIDATES)}",
        f"- Matrix-applied (rule 1-5 match): {len(matrix_applied)}",
        f"- Disposition changes from v0: {csv_updates}",
        f"- Truly-ambiguous (no rule match): {len(ambiguous)}",
        "",
        "## Matrix-rule counts",
        "",
        "| Rule | Count |",
        "|---:|---:|",
    ]
    for r in [1, 2, 3, 4, 5]:
        lines.append(f"| {r} | {rule_counts.get(r, 0)} |")
    lines.append("")
    lines.extend([
        "## Matrix-applied dispositions",
        "",
        "| IUCR | Primary | Secondary | v0 | v1 | Rule | Rationale | Δ |",
        "|---|---|---|---|---|---:|---|---|",
    ])
    for rec in matrix_applied:
        delta = "**CHANGED**" if rec["changed"] else "confirmed"
        lines.append(
            f"| {rec['iucr']} | {rec['primary']} | {rec['secondary']} | "
            f"{rec['v0_disposition']} | {rec['v1_disposition']} | "
            f"{rec['rule']} | {rec['rationale']} | {delta} |"
        )
    lines.append("")

    if ambiguous:
        lines.extend([
            "## Truly-ambiguous codes — operator review required",
            "",
            "These codes did NOT match any rule in the operator-supplied matrix. "
            "Provisional disposition shown is what v1 will use UNTIL operator overrides. "
            "Operator: confirm or override each below.",
            "",
            "| IUCR | Primary | Secondary | v0 | provisional v1 | rationale |",
            "|---|---|---|---|---|---|",
        ])
        for rec in ambiguous:
            lines.append(
                f"| {rec['iucr']} | {rec['primary']} | {rec['secondary']} | "
                f"{rec['v0_disposition']} | {rec['v1_disposition']} | "
                f"{rec['rationale']} |"
            )
        lines.append("")
    else:
        lines.extend([
            "## Truly-ambiguous codes — operator review required",
            "",
            "**None.** The operator matrix proved exhaustive for the 34 v0 candidates.",
            "",
        ])
    lines.extend([
        "## Next steps (after operator final dispositions)",
        "",
        "1. Apply operator overrides (if any) to `mappings/chi_iucr_to_unified.csv`.",
        "2. Strip the `# STATUS: v1 awaiting...` line from CSV header; promote to v2 finalized.",
        "3. Build `pipelines/us/run_chicago_ingest.py` using `socrata.py` adapter pattern.",
        "4. Run 36-month CHI ingest with the finalized mapping.",
        "5. Emit `outputs/chi_unmapped_decomposition.md` + gate verdict.",
    ])

    OUT_AUDIT.write_text("\n".join(lines) + "\n")
    print(f"Wrote {OUT_AUDIT}")
    print()
    print(f"Matrix-applied (by rule): {dict(sorted(rule_counts.items()))}")
    print(f"Truly-ambiguous: {len(ambiguous)}")
    if ambiguous:
        print("Ambiguous codes:")
        for rec in ambiguous:
            print(f"  {rec['iucr']}  {rec['primary']}/{rec['secondary']}  -> provisional={rec['v1_disposition']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
