"""Phase 2.2 — DC Bucket A/B/C decomposition + gate verdict.

Pattern: parallel to outputs/den_unmapped_decomposition.md (Phase 2.1).

Bucket definitions (from §3 of methodology paper):
  A: admin / operational (non-crime, correct to drop)
  B: operator-spec OMIT
  C: genuine taxonomy gap (in-scope events with no unified-category mapping)

Gate threshold: Bucket C < 5% of fetched events.

DC-specific note: MPD publishes only Part-I-equivalent offenses on
FEEDS/MPD/FeatureServer — there are no admin (Bucket A) or spec-omit
(Bucket B) codes in the source feed at all. Every OFFENSE value is
in-taxonomy for unified-11.

This is a methodologically distinct outcome from CHI / DEN: it's not
that the mapping CSV is complete, it's that the source feed is itself
pre-filtered upstream. The §3 bucket decomposition is informative
about adapter quality but cannot detect source-side filtering. This
gets surfaced explicitly in the report as a candidate §8.6 methodology
paper insight.

Inputs:
  data/us/dc/events.parquet (final unified)
  data/us/dc/events_raw_arcgis.parquet (raw fetch, for bucket counting)
  mappings/dc_offense_to_unified.csv
  outputs/dc_unmapped_offense_codes.log

Outputs:
  outputs/dc_unmapped_decomposition.md
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]

RAW_PATH = REPO / "data" / "us" / "dc" / "events_raw_arcgis.parquet"
FINAL_PATH = REPO / "data" / "us" / "dc" / "events.parquet"
MAPPING_PATH = REPO / "mappings" / "dc_offense_to_unified.csv"
OUT_PATH = REPO / "outputs" / "dc_unmapped_decomposition.md"


def load_dispositions() -> dict[str, tuple[str, str]]:
    """Return {OFFENSE -> (unified_category_string, rationale)}."""
    out: dict[str, tuple[str, str]] = {}
    with MAPPING_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            off = row["dc_offense"].strip()
            out[off] = (row["unified_category"].strip(), row["rationale"].strip())
    return out


def main() -> int:
    raw = pd.read_parquet(RAW_PATH)
    final = pd.read_parquet(FINAL_PATH)
    print(f"raw rows: {len(raw):,}")
    print(f"final unified rows: {len(final):,}")

    window_filtered_n = len(raw)
    mapped_n = len(final)

    raw_counts = (
        raw["OFFENSE"].astype("string").str.strip().value_counts().to_dict()
    )

    dispositions = load_dispositions()

    bucket_counts = Counter()
    bucket_codes: dict[str, list[tuple[str, int, str]]] = {"A": [], "B": [], "C": []}

    for off, n in raw_counts.items():
        if not off or pd.isna(off):
            continue
        disp = dispositions.get(off)
        if disp is None:
            bucket_counts["C"] += n
            bucket_codes["C"].append((off, n, "(not in mapping CSV)"))
            continue
        unified, rationale = disp
        if unified == "OOS_admin":
            bucket_counts["A"] += n
            bucket_codes["A"].append((off, n, rationale))
        elif unified == "OOS_spec_omit":
            bucket_counts["B"] += n
            bucket_codes["B"].append((off, n, rationale))
        # else MAPPED -- not part of A/B/C decomp

    a_n = bucket_counts["A"]
    b_n = bucket_counts["B"]
    c_n = bucket_counts["C"]
    total_oos = a_n + b_n + c_n

    pct_c_of_fetched = 100.0 * c_n / max(window_filtered_n, 1)
    gate_pass = pct_c_of_fetched < 5.0

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)

    # In-taxonomy keyword scan on Bucket C codes (§4 framework)
    AUDIT_KW = ("theft", "weapon", "drug", "burglar", "robbery", "arson",
                "homicide", "murder", "assault", "damage", "vandal",
                "narcotic")
    flagged_c = []
    for off, n, rat in bucket_codes["C"]:
        for kw in AUDIT_KW:
            if kw in off.lower():
                flagged_c.append((off, n, kw))
                break

    lines = [
        "# DC D2 — unmapped OFFENSE decomposition",
        "",
        f"**Run timestamp:** {datetime.now(timezone.utc).isoformat()}",
        "",
        f"**Window:** `[{since.date()}, {until.date()})` "
        f"(36 contiguous months prior to {until.date()}, before 28-day partial-bin filter)",
        "",
        "**FeatureServer base:** "
        "`https://maps2.dcgis.dc.gov/dcgis/rest/services/FEEDS/MPD/FeatureServer/`",
        "",
        "**Per-year layers fetched:** "
        "`/5` (2023), `/6` (2024), `/7` (2025), `/41` (2026)",
        "",
        f"**Mapping CSV:** `mappings/dc_offense_to_unified.csv` "
        f"(v0, built 2026-05-17; {len(dispositions)} OFFENSE values covered)",
        "",
        "## Totals",
        "",
        "| Stage | Rows | % of window-filtered |",
        "|---|---:|---:|",
        f"| Raw fetched | {window_filtered_n:,} | 100.00% |",
        f"| Mapped (kept after normalize + 28-day partial-bin) | {mapped_n:,} | "
        f"{100.0*mapped_n/max(window_filtered_n,1):.2f}% |",
        f"| **Out-of-scope (decomposed below)** | **{total_oos:,}** | "
        f"**{100.0*total_oos/max(window_filtered_n,1):.2f}%** |",
        "",
        "Note: the gap between (Mapped + OOS) and Raw fetched is the union of "
        "(a) 28-day partial-bin drop, (b) invalid lat/lng drops, (c) NaT timestamp drops. "
        "DC ingest at 2026-05-17 showed no rows in that gap — the window ended "
        "2026-05-01 with April 2026 fully observed.",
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
        f"**{100.0*c_n/max(window_filtered_n,1):.2f}%** |",
        "",
        "## SCP gate",
        "",
        f"**Threshold:** bucket C < 5% of window-filtered events  ",
        f"**Observed:** bucket C = **{pct_c_of_fetched:.2f}%** "
        f"({c_n:,} of {window_filtered_n:,})  ",
        f"**Decision:** **{'PASS' if gate_pass else 'FAIL'} — bucket C "
        f"{'<' if gate_pass else '>='} 5%**",
        "",
        "## §4 keyword scan",
        "",
        f"**{len(flagged_c)} distinct codes / "
        f"{sum(n for _, n, _ in flagged_c):,} rows flagged via §4 keyword scan.**",
        "",
    ]
    if flagged_c:
        lines.append("| OFFENSE | Count | Keyword |")
        lines.append("|---|---:|---|")
        for off, n, kw in sorted(flagged_c, key=lambda x: -x[1]):
            lines.append(f"| {off} | {n:,} | {kw} |")
    else:
        lines.append("(none — Bucket C is empty)")

    lines.extend([
        "",
        "## Bucket C — full inventory",
        "",
    ])
    if bucket_codes["C"]:
        lines.append("| OFFENSE | Count | Rationale |")
        lines.append("|---|---:|---|")
        for off, n, rat in sorted(bucket_codes["C"], key=lambda x: -x[1]):
            lines.append(f"| {off} | {n:,} | {rat} |")
    else:
        lines.append("(empty — every OFFENSE in raw is covered by the mapping CSV)")

    lines.extend([
        "",
        "## Source-side filtering (Phase 2.2 methodology candidate)",
        "",
        "DC's `FEEDS/MPD/FeatureServer` publishes only nine OFFENSE values:",
        "HOMICIDE, SEX ABUSE, ROBBERY, ASSAULT W/DANGEROUS WEAPON, BURGLARY,",
        "THEFT/OTHER, THEFT F/AUTO, MOTOR VEHICLE THEFT, ARSON. These map",
        "to seven unified-11 categories: homicide, sexual_assault, robbery,",
        "aggravated_assault, burglary, larceny_theft, motor_vehicle_theft, arson.",
        "Four unified-11 categories are absent from the source: **simple_assault,",
        "drug_weapon_public_order, property_destruction_vandalism, and arson is",
        "near-empty (13 records over 36 months)**.",
        "",
        "This is **source-side filtering**, methodologically distinct from",
        "either kind of unmapped-code coverage gap (§4 cross-version drift",
        "or §8.5 lookup-table staleness). The §3 bucket framework cannot",
        "detect it: Bucket A/B/C decomposition is conditional on the source",
        "presenting the row in the first place. Here MPD publishes only Part-I",
        "(plus ADW) on this feed; everything else lives in separate (unpublished",
        "to FeatureServer) feeds.",
        "",
        "MIN exhibits the same property in a slightly different form (UCR Part-I",
        "only, 10 categories, no drug/weapon/public-order). DC and MIN both",
        "produce informative-but-truncated cohort participation: their per-type",
        "Dirichlet posteriors will be empty on the four unrepresented categories,",
        "and any cross-city analysis that touches those categories has to account",
        "for it. **Methodology paper §8.6 candidate**: differential publication",
        "scope is a noise-floor confound on the §7 transfer-test framework",
        "distinct from spatial-uncertainty heterogeneity (§7a) — and should be",
        "explicitly reported in the per-city participation matrix.",
        "",
        "## Classification rules",
        "",
        "Bucket A / Bucket B: no qualifying OFFENSE values exist in the source.",
        "Every published OFFENSE maps directly to a unified-11 slug.",
        "",
        "Bucket C only contains OFFENSE values observed in the raw fetch that",
        "lack an entry in `mappings/dc_offense_to_unified.csv`. The mapping",
        "CSV was built from groupBy stats inventory across all five per-year",
        "FeatureServer layers (4, 5, 6, 7, 41) on 2026-05-17 — a new OFFENSE",
        "value would land in Bucket C only if MPD added a new code post-build.",
    ])

    OUT_PATH.write_text("\n".join(lines) + "\n")
    print(f"Wrote {OUT_PATH}")
    print()
    print(f"Bucket A: {a_n:,} ({100.0*a_n/window_filtered_n:.2f}%)")
    print(f"Bucket B: {b_n:,} ({100.0*b_n/window_filtered_n:.2f}%)")
    print(f"Bucket C: {c_n:,} ({pct_c_of_fetched:.2f}%)")
    print(f"Gate: {'PASS' if gate_pass else 'FAIL'} (threshold C < 5%)")
    return 0 if gate_pass else 1


if __name__ == "__main__":
    sys.exit(main())
