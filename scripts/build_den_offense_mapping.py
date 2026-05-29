"""Build mappings/den_offense_to_unified.csv from DPD OFFENSE_TYPE_ID inventory.

Source: ODC_CRIME_OFFENSES_P FeatureServer/324, groupBy stats on
OFFENSE_TYPE_ID — 173 distinct slugs covering 360,740 records (rolling 5y).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATS_PATH = Path("/tmp/den_type_stats.json")
CSV_PATH = REPO / "mappings" / "den_offense_to_unified.csv"
AUDIT_PATH = REPO / "outputs" / "den_offense_audit_v0.md"

# Operator-spec OMIT keyword match on slug (slug → spec-omit if matches)
SPEC_OMIT_PATTERNS = [
    "fraud-", "forgery-", "extortion", "embezzle", "kidnap-", "bribery",
    "trafficking", "animal-cruelty", "money-laundering", "stolen-property-buy",
    "human-traffick", "obscene-material", "pawn-broker",
    "false-imprisonment",  # kidnap-adjacent per IUCR / NIBRS conventions
    "identity-theft",
]

# Admin/operational
ADMIN_PATTERNS = [
    "violation-of-court-order", "violation-of-restraining-order",
    "violation-of-custody-order", "sex-off-fail-to-register",
    "sex-off-registration-viol", "probation-violation", "parole-violation",
    "altering-vin-number", "other-enviornment-animal-viol",
    "littering", "curfew", "loitering", "illegal-dumping",
    "police-false-information", "police-making-a-false-rpt",
    "police-disobey-lawful-order",
    "accessory-conspiracy-to-crime",
    "homicide-accessory-to", "homicide-conspiracy", "homicide-solicitation",
    "homicide-negligent",
    "escape", "escape-aiding",  # post-event admin
    "bigamy",
    "fireworks-possession",
    "wiretapping", "eavesdropping",
    "explosive-incendiary-dev-pos",  # possession only; use is below
    "property-crimes-other",  # generic "other" bucket
    "public-order-crimes-other",  # generic "other" bucket but public-order, handled below
]

# Property destruction / vandalism slug patterns
VANDALISM_PATTERNS = [
    "criminal-mischief-",  # all variants (vehicle/other/graffiti)
]

# Drug / weapon / public-order patterns (matched after spec-omit and admin)
DRUG_WEAPON_PUBLIC_ORDER_PATTERNS = [
    "drug-", "weapon-", "explosive-incendiary-dev-use",
    "prostitution-", "liquor-", "gambling-",
    "contraband-into-prison", "contraband-possession",
    "indecent-exposure",
    "disturbing-the-peace", "public-fighting", "public-peace-other",
    "police-interference", "police-resisting-arrest",
    "police-obstruct-investigation", "obstructing-govt-operation",
    "criminal-trespassing",
    "burglary-poss-of-tools",  # NIBRS treats poss-tools as drug/weapon-adjacent
    "drug-forgery-to-obtain",
    "drug-fraud-to-obtain",
    "riot-incite",
    "disarming-a-peace-officer",  # NIBRS: weapons-related
    "impersonation-of-police",
    "pawn-broker-viol",  # OOS_spec_omit handled above; keep here for safety
]


def map_den_type(tid: str) -> tuple[str, str]:
    """Return (unified_category_slug, rationale) for an OFFENSE_TYPE_ID."""
    t = (tid or "").lower().strip()

    # 0. Operator-spec OMIT (most aggressive matching: substring)
    for pat in SPEC_OMIT_PATTERNS:
        if pat in t:
            return "OOS_spec_omit", f"operator-spec OMIT pattern '{pat}'"

    # 1. Admin
    for pat in ADMIN_PATTERNS:
        if pat == t or t.startswith(pat):
            return "OOS_admin", f"admin pattern '{pat}'"

    # 2. Homicide (after spec-omit so 'homicide-accessory' lands in admin)
    if t.startswith("homicide-"):
        return "homicide", "homicide-* family"

    # 3. Sexual assault (DPD slug 'sex-' but watch for 'sex-off-*' which is admin)
    if "harassment-sexual-in-nature" in t:
        return "sexual_assault", "DPD harassment-sexual-in-nature"
    # 'sex-off-fail-to-register' / 'sex-off-registration-viol' caught by ADMIN

    # 4. Robbery
    if t.startswith("robbery-"):
        return "robbery", "robbery-* family"

    # 5. Aggravated assault (DPD uses 'aggravated-assault', 'agg-aslt-*', 'agg-aslt-shoot')
    if t == "aggravated-assault" or t.startswith("agg-aslt-") or t.startswith("aslt-agg-"):
        return "aggravated_assault", "aggravated-assault family"
    if t == "menacing-felony-w-weap":
        return "aggravated_assault", "felony menacing with weapon"

    # 6. Simple assault (assault-simple, assault-police-simple, harassment, threats, intimidation)
    if t in ("assault-simple", "assault-police-simple"):
        return "simple_assault", "DPD assault-simple"
    if t == "harassment":
        return "simple_assault", "DPD harassment -> simple assault"
    if t == "threats-to-injure":
        return "simple_assault", "DPD threats-to-injure -> simple assault"
    if t == "intimidation-of-a-witness":
        return "simple_assault", "DPD intimidation-of-a-witness -> simple assault"
    if t == "bomb-threat":
        return "simple_assault", "bomb threat -> simple assault (threat-based)"
    if t == "reckless-endangerment":
        return "simple_assault", "reckless endangerment -> simple assault"

    # 7. Burglary (burglary-business-*, burglary-residence-*, burglary-vending-machine,
    #    burglary-safe, burglary-other, burg-auto-theft-*)
    if t.startswith("burglary-") or t.startswith("burg-auto-theft-"):
        return "burglary", "burglary-* family (incl. burg-auto-theft-* = forcible entry to vehicle)"

    # 8. Motor vehicle theft (theft-of-motor-vehicle, theft-stln-vehicle-*, theft-stln-veh-*)
    if t == "theft-of-motor-vehicle":
        return "motor_vehicle_theft", "theft-of-motor-vehicle"
    if t.startswith("theft-stln-vehicle-") or t.startswith("theft-stln-veh-"):
        return "motor_vehicle_theft", "theft-of stolen-vehicle variants"
    if t == "theft-fail-return-rent-veh":
        return "motor_vehicle_theft", "theft fail-to-return rental vehicle"

    # 9. Larceny / theft (all other theft-* variants except spec-omit / above)
    if t.startswith("theft-"):
        return "larceny_theft", "theft-* family"

    # 10. Arson
    if t.startswith("arson-"):
        return "arson", "arson-* family"

    # 11. Property destruction / vandalism
    for pat in VANDALISM_PATTERNS:
        if pat in t:
            return "property_destruction_vandalism", f"vandalism pattern '{pat}'"

    # 12. Drug / weapon / public order
    for pat in DRUG_WEAPON_PUBLIC_ORDER_PATTERNS:
        if pat in t:
            return "drug_weapon_public_order", f"drug/weapon/public-order pattern '{pat}'"

    # Public-order-crimes-other / public-peace-other already caught
    if "public-order" in t or "public-peace" in t or "public-disorder" in t:
        return "drug_weapon_public_order", "DPD public-order/public-peace/public-disorder"

    if "animal-poss-of-dangerous" in t:
        return "drug_weapon_public_order", "DPD animal-poss-of-dangerous -> public-order"

    # Default: admin (uncategorized)
    return "OOS_admin", f"UNCLASSIFIED '{t}' default to admin (review)"


def main() -> int:
    d = json.loads(STATS_PATH.read_text())
    feats = d.get("features", [])
    inventory = []
    for f in feats:
        a = f["attributes"]
        tid = a.get("OFFENSE_TYPE_ID")
        n = a.get("n", 0) or 0
        inventory.append((tid, n))
    inventory.sort(key=lambda x: x[0] or "")
    print(f"Loaded {len(inventory)} OFFENSE_TYPE_IDs ({sum(n for _, n in inventory)} total rows in 5y window)")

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

    rows = []
    for tid, n in inventory:
        if not tid:
            continue
        slug, rationale = map_den_type(tid)
        rows.append({
            "den_offense_type_id": tid,
            "raw_count_5y_window": n,
            "unified_category": UNIFIED_LABELS[slug],
            "unified_slug": slug,
            "rationale": rationale,
        })

    header_lines = [
        "# Denver DPD OFFENSE_TYPE_ID -> unified 11-category taxonomy",
        "# Date: 2026-05-16",
        "# Phase 2.1 — built at runtime from FeatureServer/324 OFFENSE_TYPE_ID groupBy stats",
        "#",
        "# Source: City and County of Denver Open Data — Crime",
        "#   FeatureServer: https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/ODC_CRIME_OFFENSES_P/FeatureServer/324",
        "#   Inventory: 173 distinct OFFENSE_TYPE_ID slugs, 360,740 IS_CRIME=1 records",
        "#   over the rolling 5-year window observed at 2026-05-16.",
        "#",
        "# Mapping discipline:",
        "# - Operator-spec OMIT matched first (fraud-/forgery-/kidnap-/false-imprisonment/",
        "#   extortion/embezzle/bribery/trafficking/animal-cruelty/stolen-property-buy/",
        "#   obscene-material/identity-theft/money-laundering/pawn-broker).",
        "# - Admin matched second (violation-of-court-order, sex-off-fail-to-register,",
        "#   probation-/parole-violation, accessory-/conspiracy-to-crime, escape,",
        "#   homicide-conspiracy/solicitation/accessory/negligent, bigamy,",
        "#   wiretapping/eavesdropping, etc.).",
        "# - Then slug-prefix dispatch:",
        "#   homicide-* (excl. conspiracy/etc.) -> homicide",
        "#   robbery-* -> robbery (street/business/bank/car-jacking/residence/purse-snatch)",
        "#   burglary-*, burg-auto-theft-* -> burglary",
        "#   theft-of-motor-vehicle, theft-stln-veh-*, theft-fail-return-rent -> motor_vehicle_theft",
        "#   theft-* (other) -> larceny_theft",
        "#   arson-* -> arson",
        "#   criminal-mischief-* -> property_destruction_vandalism",
        "#   drug-*, weapon-*, prostitution-, liquor-, gambling-, contraband-,",
        "#   indecent-exposure, disturbing-the-peace, public-fighting,",
        "#   criminal-trespassing, burglary-poss-of-tools -> drug_weapon_public_order",
        "#   aggravated-assault, agg-aslt-*, menacing-felony-w-weap -> aggravated_assault",
        "#   assault-simple, harassment, threats-to-injure, intimidation,",
        "#   bomb-threat, reckless-endangerment -> simple_assault",
        "#   harassment-sexual-in-nature -> sexual_assault",
        "# - NIBRS faithfulness: burg-auto-theft-* (vehicle entered by force) -> burglary,",
        "#   not motor_vehicle_theft. Robbery-car-jacking -> robbery (NIBRS 120).",
        "#   Burglary-poss-of-tools -> drug_weapon_public_order per NIBRS taxonomy.",
        "",
    ]

    with CSV_PATH.open("w", newline="") as fh:
        for line in header_lines:
            fh.write(line + "\n")
        w = csv.DictWriter(fh, fieldnames=[
            "den_offense_type_id", "raw_count_5y_window",
            "unified_category", "unified_slug", "rationale",
        ])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {CSV_PATH} ({len(rows)} rows)")

    # Audit
    from collections import Counter
    cat_counter = Counter()
    cat_event_counter = Counter()
    audit_rows = []
    for r in rows:
        cat_counter[r["unified_slug"]] += 1
        cat_event_counter[r["unified_slug"]] += r["raw_count_5y_window"]

        # Surface UNCLASSIFIED defaults
        if "UNCLASSIFIED" in r["rationale"]:
            audit_rows.append({
                "tid": r["den_offense_type_id"],
                "count": r["raw_count_5y_window"],
                "disposition": r["unified_slug"],
                "rationale": r["rationale"],
                "flag": "fell through all rules; default to OOS_admin",
            })

        # Surface in-taxonomy keyword on OOS rows
        ttl = r["den_offense_type_id"].lower()
        if r["unified_slug"].startswith("OOS"):
            for kw in ["theft", "weapon", "drug", "narcotic", "burglar", "robbery",
                      "arson", "homicide", "murder", "manslaught", "assault", "damage",
                      "criminal-mischief"]:
                if kw in ttl:
                    audit_rows.append({
                        "tid": r["den_offense_type_id"],
                        "count": r["raw_count_5y_window"],
                        "disposition": r["unified_slug"],
                        "rationale": r["rationale"],
                        "flag": f"in-taxonomy keyword '{kw}' on OOS row",
                    })

    # Dedupe by tid
    by_tid: dict[str, dict] = {}
    for a in audit_rows:
        if a["tid"] not in by_tid:
            by_tid[a["tid"]] = {**a, "flags": [a["flag"]]}
        else:
            by_tid[a["tid"]]["flags"].append(a["flag"])
    final_audit = sorted(by_tid.values(), key=lambda x: -x["count"])

    lines = [
        "# Denver Offense Mapping Audit (v0)",
        "",
        "**Date:** 2026-05-16",
        "**CSV:** `mappings/den_offense_to_unified.csv` (v0)",
        f"**Inventory:** 173 OFFENSE_TYPE_IDs, 360,740 records in 5y window",
        "",
        "## Per-category breakdown",
        "",
        "| Unified category | distinct codes | rows (5y window) |",
        "|---|---:|---:|",
    ]
    for slug in [
        "homicide", "sexual_assault", "robbery", "aggravated_assault",
        "simple_assault", "burglary", "larceny_theft", "motor_vehicle_theft",
        "arson", "property_destruction_vandalism", "drug_weapon_public_order",
        "OOS_admin", "OOS_spec_omit",
    ]:
        lines.append(
            f"| {UNIFIED_LABELS[slug]} | {cat_counter.get(slug, 0)} | "
            f"{cat_event_counter.get(slug, 0):,} |"
        )
    lines.append("")
    lines.extend([
        "## Audit candidates",
        "",
        "Surfaced via (a) default-to-admin fall-through or (b) in-taxonomy keyword on OOS row.",
        "",
        "| OFFENSE_TYPE_ID | 5y count | Disposition | Rationale | Flag(s) |",
        "|---|---:|---|---|---|",
    ])
    for a in final_audit:
        flags = "; ".join(a["flags"])
        lines.append(
            f"| {a['tid']} | {a['count']:,} | {a['disposition']} | "
            f"{a['rationale']} | {flags} |"
        )
    lines.append("")

    AUDIT_PATH.write_text("\n".join(lines) + "\n")
    print(f"Wrote {AUDIT_PATH} ({len(final_audit)} audit candidates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
