"""Phase 2.3 — generic Bucket A/B/C + §8.6 category participation builder.

Usage:
    python3 scripts/build_phase23_decomposition.py {sfo,phi,det}

Pattern: parallel to outputs/{bos,den,chi,dc}_unmapped_decomposition.md.

Bucket definitions (§3 of methodology paper):
  A: admin / operational (non-crime, correct to drop)
  B: operator-spec OMIT (mapping CSV row has unified_category=OOS_spec_omit)
  C: genuine taxonomy gap (in-scope events with no unified-category mapping)

§8.6 addition (Phase 2.2 methodology candidate): emit a per-city
category participation line showing which of the 11 unified categories
the city's data exposes after normalize.

Gate threshold: Bucket C < 5% of fetched events.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]

UNIFIED_CATEGORIES_11 = (
    "homicide", "sexual_assault", "robbery", "aggravated_assault",
    "simple_assault", "burglary", "larceny_theft", "motor_vehicle_theft",
    "arson", "property_destruction_vandalism", "drug_weapon_public_order",
)

# Per-city wiring: (mapping_csv, raw_parquet_filename, raw_code_column,
#                   final_parquet_filename, mapping_code_column, source_label)
CITY_SPECS: dict[str, dict] = {
    "sfo": {
        "mapping_csv": "sfo_offense_to_unified.csv",
        "raw_parquet": "events_raw_socrata.parquet",
        "raw_code_column": "incident_category",
        "mapping_code_column": "sfo_incident_category",
        "source_label": "data.sfgov.org:wg3w-h783 (Socrata)",
        "platform_note": "incident_category top-level mapping; subcategory overrides for (Assault, Aggravated Assault) and (Sex Offense, Prostitution) applied in adapter normalize",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "criminal-mischief", "narcotic", "vandal"),
    },
    "phi": {
        "mapping_csv": "phi_offense_to_unified.csv",
        "raw_parquet": "events_raw_carto.parquet",
        "raw_code_column": "text_general_code",
        "mapping_code_column": "phi_text_general_code",
        "source_label": "phl.carto.com:incidents_part1_part2 (Carto SQL)",
        "platform_note": "text_general_code is unique-per-row; ucr_general is broader (300 covers Robbery No Firearm + Robbery Firearm; 500 covers Burglary Residential + Non-Residential).",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "vandal", "narcotic"),
    },
    "det": {
        "mapping_csv": "det_offense_to_unified.csv",
        "raw_parquet": "events_raw_arcgis.parquet",
        "raw_code_column": "offense_category",
        "mapping_code_column": "det_offense_category",
        "source_label": "services2.arcgis.com:RMS_Crime_Incidents_YYYY (ArcGIS-FS)",
        "platform_note": "offense_category top-level mapping; state_offense_code (4-digit MICR) is also published but not used as primary key per Phase 2.1 lesson (NIBRS-aligned agency != publishes NIBRS Group A codes).",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "vandal", "narcotic"),
    },
    "dal": {
        "mapping_csv": "dal_offense_to_unified.csv",
        "raw_parquet": "events_raw_socrata.parquet",
        "raw_code_column": "nibrs_code",
        "mapping_code_column": "dal_nibrs_code",
        "source_label": "dallasopendata.com:qv6i-rri7 (Socrata)",
        "platform_note": "nibrs_code is raw NIBRS Group A (Phase 2.4 discovery; parallel to SEA's nibrs_offense_code). Group B 90A-Z and 999 admin sentinel exist at incident level here (cohort divergence; treated as OOS_admin for consistency with SEA/SAN). Null/empty nibrs_code rows (2,943 in window) recoded to 999 sentinel before bucketing.",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "vandal", "narcotic"),
        "empty_code_recode": "999",
    },
    "san": {
        "mapping_csv": "san_offense_to_unified.csv",
        "raw_parquet": "events_raw_bulkcsv.parquet",
        "raw_code_column": "ibr_offense",
        "mapping_code_column": "san_ibr_offense",
        "source_label": "seshat.datasd.org:pd_nibrs_YYYY_datasd.csv (bulk_csv per-year)",
        "platform_note": "ibr_offense is raw NIBRS Group A (and Group B 90A-Z at incident level). Mapping CSV is a thin per-city overlay over NIBRS v2: same Group A dispositions; Group B and empty/null treated as OOS_admin for cohort consistency (DAL Phase 2.4 precedent, §8.9 candidate). Spatial: geocode_status M/T/U; U-status rows have empty lat/lng and are dropped in normalize.",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "vandal", "narcotic"),
    },
    "nyc": {
        "mapping_csv": "nyc_offense_to_unified.csv",
        "raw_parquet": "events_raw_socrata.parquet",
        "raw_code_column": "ky_cd",
        "mapping_code_column": "nyc_ky_cd",
        "source_label": "data.cityofnewyork.us:qgea-i56i+5uac-w243 (Socrata historic+YTD union)",
        "platform_note": "ky_cd is NYPD's 3-digit numeric top-level offense key code (NYS PL + Admin Code + Other State Laws + NYC Health Code). Mapping is keyed on stringified ky_cd; raw nibrs_code (5-digit federal NIBRS submission code, not Group A) is also exposed but not used as primary.",
        "audit_keywords": ("theft", "weapon", "drug", "burglar", "robbery",
                           "arson", "homicide", "murder", "assault", "damage",
                           "vandal", "narcotic"),
    },
}


def load_dispositions(mapping_path: Path, code_col: str) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    with mapping_path.open() as fh:
        reader = csv.DictReader(
            line for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            code = (row[code_col] or "").strip()
            out[code] = ((row["unified_category"] or "").strip(),
                         (row.get("rationale", "") or "").strip())
    return out


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in CITY_SPECS:
        print("Usage: python3 build_phase23_decomposition.py {sfo,phi,det}")
        return 2

    city_id = sys.argv[1]
    spec = CITY_SPECS[city_id]

    raw_path = REPO / "data" / "us" / city_id / spec["raw_parquet"]
    final_path = REPO / "data" / "us" / city_id / "events.parquet"
    mapping_path = REPO / "mappings" / spec["mapping_csv"]
    out_path = REPO / "outputs" / f"{city_id}_unmapped_decomposition.md"

    raw = pd.read_parquet(raw_path)
    final = pd.read_parquet(final_path)
    print(f"raw rows: {len(raw):,}")
    print(f"final unified rows: {len(final):,}")

    window_filtered_n = len(raw)
    mapped_n = len(final)

    raw_codes = raw[spec["raw_code_column"]].astype("string").fillna("").str.strip()
    # Strip trailing .0 for numeric codes coerced to string (NYC ky_cd, etc.)
    raw_codes = raw_codes.str.replace(r"\.0+$", "", regex=True)
    # Per-city empty-code recode (matches what the adapter does in normalize)
    null_recode = spec.get("empty_code_recode")
    if null_recode is not None:
        raw_codes = raw_codes.where(raw_codes != "", null_recode)
    raw_counts = raw_codes.value_counts().to_dict()

    dispositions = load_dispositions(mapping_path, spec["mapping_code_column"])

    bucket_counts: Counter = Counter()
    bucket_codes: dict[str, list[tuple[str, int, str]]] = {"A": [], "B": [], "C": []}

    for code, n in raw_counts.items():
        if pd.isna(code):
            code = ""
        disp = dispositions.get(code)
        if disp is None:
            bucket_counts["C"] += n
            bucket_codes["C"].append((code, n, "(not in mapping CSV)"))
            continue
        unified, rationale = disp
        if unified == "OOS_admin":
            bucket_counts["A"] += n
            bucket_codes["A"].append((code, n, rationale))
        elif unified == "OOS_spec_omit":
            bucket_counts["B"] += n
            bucket_codes["B"].append((code, n, rationale))
        # else MAPPED -- not counted in A/B/C

    a_n = bucket_counts["A"]
    b_n = bucket_counts["B"]
    c_n = bucket_counts["C"]
    total_oos = a_n + b_n + c_n

    pct_c = 100.0 * c_n / max(window_filtered_n, 1)
    gate_pass = pct_c < 5.0

    # §8.6 category participation
    final_categories = (
        final["type_unified"].astype("string").value_counts().to_dict()
        if not final.empty else {}
    )
    participation = {cat: int(final_categories.get(cat, 0)) for cat in UNIFIED_CATEGORIES_11}
    participated = [cat for cat, n in participation.items() if n > 0]
    not_participated = [cat for cat, n in participation.items() if n == 0]

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)

    flagged_c = []
    for code, n, rat in bucket_codes["C"]:
        for kw in spec["audit_keywords"]:
            if kw in code.lower():
                flagged_c.append((code, n, kw))
                break

    lines = [
        f"# {city_id.upper()} — Phase 2.3 Bucket A/B/C decomposition",
        "",
        f"**Run timestamp:** {datetime.now(timezone.utc).isoformat()}",
        "",
        f"**Window:** `[{since.date()}, {until.date()})` "
        f"(36 contiguous months, pre-28d-partial-bin)",
        "",
        f"**Source:** {spec['source_label']}",
        "",
        f"**Platform note:** {spec['platform_note']}",
        "",
        f"**Mapping CSV:** `mappings/{spec['mapping_csv']}` "
        f"({len(dispositions)} codes total)",
        "",
        "## Totals",
        "",
        "| Stage | Rows | % of window-filtered |",
        "|---|---:|---:|",
        f"| Raw fetched | {window_filtered_n:,} | 100.00% |",
        f"| Mapped (kept post-normalize + 28d partial-bin) | {mapped_n:,} | "
        f"{100.0*mapped_n/max(window_filtered_n,1):.2f}% |",
        f"| **Out-of-scope (decomposed below)** | **{total_oos:,}** | "
        f"**{100.0*total_oos/max(window_filtered_n,1):.2f}%** |",
        "",
        "Gap = (1 - Mapped/Raw - OOS/Raw) accounts for invalid-lat/lng drops, "
        "NaT-timestamp drops, and 28-day partial-final-month drops.",
        "",
        "## Bucket decomposition",
        "",
        "| Bucket | Definition | Rows | % of fetched |",
        "|---|---|---:|---:|",
        f"| A | admin / operational (non-crime, correct to drop) | {a_n:,} | "
        f"{100.0*a_n/max(window_filtered_n,1):.2f}% |",
        f"| B | operator-spec OMIT | {b_n:,} | "
        f"{100.0*b_n/max(window_filtered_n,1):.2f}% |",
        f"| **C** | **genuine taxonomy gap** | **{c_n:,}** | "
        f"**{pct_c:.2f}%** |",
        "",
        "## SCP gate",
        "",
        "**Threshold:** Bucket C < 5% of window-filtered events  ",
        f"**Observed:** Bucket C = **{pct_c:.2f}%** "
        f"({c_n:,} of {window_filtered_n:,})  ",
        f"**Decision:** **{'PASS' if gate_pass else 'FAIL'} — Bucket C "
        f"{'<' if gate_pass else '>='} 5%**",
        "",
        "## §8.6 category participation (Phase 2.2 candidate)",
        "",
        f"**Participated ({len(participated)} of 11):** "
        f"{', '.join(participated)}",
        "",
        f"**Absent from source ({len(not_participated)} of 11):** "
        f"{', '.join(not_participated) if not_participated else '(none — full participation)'}",
        "",
        "| Unified category | Post-normalize row count |",
        "|---|---:|",
    ]
    for cat in UNIFIED_CATEGORIES_11:
        n = participation[cat]
        marker = "" if n > 0 else " ⚠️ (zero events)"
        lines.append(f"| {cat} | {n:,}{marker} |")

    lines.extend([
        "",
        "## §4 keyword scan on Bucket C",
        "",
        f"**{len(flagged_c)} distinct codes / "
        f"{sum(n for _, n, _ in flagged_c):,} rows flagged via §4 keyword scan.**",
        "",
    ])
    if flagged_c:
        lines.append(f"| {spec['raw_code_column']} | Count | Keyword |")
        lines.append("|---|---:|---|")
        for code, n, kw in sorted(flagged_c, key=lambda x: -x[1]):
            lines.append(f"| {code} | {n:,} | {kw} |")
    else:
        lines.append("(none — Bucket C is empty or contains no in-taxonomy keyword matches)")

    lines.extend([
        "",
        "## Top 15 — Bucket A (admin/operational)",
        "",
        f"| {spec['raw_code_column']} | Count | Rationale |",
        "|---|---:|---|",
    ])
    for code, n, rat in sorted(bucket_codes["A"], key=lambda x: -x[1])[:15]:
        lines.append(f"| {code} | {n:,} | {rat} |")

    lines.extend([
        "",
        "## Top 15 — Bucket B (operator-spec OMIT)",
        "",
        f"| {spec['raw_code_column']} | Count | Rationale |",
        "|---|---:|---|",
    ])
    for code, n, rat in sorted(bucket_codes["B"], key=lambda x: -x[1])[:15]:
        lines.append(f"| {code} | {n:,} | {rat} |")

    lines.extend([
        "",
        "## Bucket C — full inventory",
        "",
    ])
    if bucket_codes["C"]:
        lines.append(f"| {spec['raw_code_column']} | Count | Rationale |")
        lines.append("|---|---:|---|")
        for code, n, rat in sorted(bucket_codes["C"], key=lambda x: -x[1]):
            lines.append(f"| {code} | {n:,} | {rat} |")
    else:
        lines.append("(empty — every code in raw is covered by the mapping CSV)")

    out_path.write_text("\n".join(lines) + "\n")
    print(f"Wrote {out_path}")
    print()
    print(f"Bucket A: {a_n:,} ({100.0*a_n/window_filtered_n:.2f}%)")
    print(f"Bucket B: {b_n:,} ({100.0*b_n/window_filtered_n:.2f}%)")
    print(f"Bucket C: {c_n:,} ({pct_c:.2f}%)")
    print(f"Gate: {'PASS' if gate_pass else 'FAIL'} (threshold C < 5%)")
    print(f"Category participation: {len(participated)} of 11")
    return 0 if gate_pass else 1


if __name__ == "__main__":
    sys.exit(main())
