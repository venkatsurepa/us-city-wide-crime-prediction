"""Finalize chi_iucr_to_unified.csv after operator's matrix-application closure.

- Strip the STATUS line; add CHANGELOG closure entry per Phase 1 audit precedent
- Add review_after_first_ingest column; set "true" only on IUCR 1780
- Preserve all existing rows + dispositions
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CSV_PATH = REPO / "mappings" / "chi_iucr_to_unified.csv"


def main() -> int:
    # Parse current CSV
    rows = []
    with CSV_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            rows.append(row)

    print(f"Loaded {len(rows)} rows")

    # Annotate IUCR 1780 with review_after_first_ingest=true
    for r in rows:
        r["review_after_first_ingest"] = (
            "true" if r.get("iucr", "").strip() == "1780" else ""
        )

    # Rewrite header — final form, no STATUS line, full CHANGELOG
    header_lines = [
        "# CHANGELOG",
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
        "# Phase 2.1 D7 — chi_iucr_to_unified.csv v2 (FINAL for first ingest)",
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
        "# Lookup-key normalization (IUCR 4-char zero-padded in raw CPD Crimes dataset,",
        "# 3-char-or-alphanumeric in IUCR lookup): both sides lstrip('0') before match.",
        "#",
        "# review_after_first_ingest=true: code observed to be truly-ambiguous at v1",
        "# audit; provisional disposition retained for first ingest; revisit if Bucket A/B/C",
        "# decomposition surfaces volume-driven concern. IUCR 1780 only.",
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
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})

    print(f"Finalized {CSV_PATH}")
    print(f"  rows with review_after_first_ingest=true: "
          f"{sum(1 for r in rows if r['review_after_first_ingest']=='true')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
