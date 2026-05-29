"""Phase 2.1 — DEN Bucket A/B/C decomposition + gate verdict.

Pattern: parallel to outputs/bos_unmapped_decomposition.md (Phase 1 BOS audit).

Bucket definitions (from §3 of methodology paper):
  A: admin / operational (non-crime, correct to drop)
  B: operator-spec OMIT (fraud/forgery/kidnap/embezzle/extortion/animal-abuse/
     stolen-property/identity-theft/obscene-material/money-laundering)
  C: genuine taxonomy gap (in-scope events with no unified-category mapping)

Gate threshold: Bucket C < 5% of fetched events.

Inputs:
  data/us/den/events.parquet (final unified)
  data/us/den/events_raw_arcgis.parquet (raw fetch, for bucket counting)
  mappings/den_offense_to_unified.csv (slug -> unified-category dispositions)
  outputs/den_unmapped_offense_codes.log (raw-counts inventory)

Outputs:
  outputs/den_unmapped_decomposition.md
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]

RAW_PATH = REPO / "data" / "us" / "den" / "events_raw_arcgis.parquet"
FINAL_PATH = REPO / "data" / "us" / "den" / "events.parquet"
MAPPING_PATH = REPO / "mappings" / "den_offense_to_unified.csv"
OUT_PATH = REPO / "outputs" / "den_unmapped_decomposition.md"


def load_dispositions() -> dict[str, tuple[str, str]]:
    """Return {OFFENSE_TYPE_ID -> (unified_category_string, rationale)}."""
    out: dict[str, tuple[str, str]] = {}
    with MAPPING_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            tid = row["den_offense_type_id"].strip()
            out[tid] = (row["unified_category"].strip(), row["rationale"].strip())
    return out


def categorize_row(unified: str) -> str:
    """Bucket classification: A=admin, B=spec_omit, C=mapped (in-taxonomy)."""
    if unified == "OOS_admin":
        return "A"
    if unified == "OOS_spec_omit":
        return "B"
    return "MAPPED"


def main() -> int:
    raw = pd.read_parquet(RAW_PATH)
    final = pd.read_parquet(FINAL_PATH)
    print(f"raw rows: {len(raw):,}")
    print(f"final unified rows: {len(final):,}")

    # Window-filtered = raw (raw is already date-window-filtered at fetch).
    # The 28-day partial-bin filter is applied AFTER normalization, so the
    # base for A/B/C decomposition is the pre-partial-bin window-filtered raw.
    window_filtered_n = len(raw)
    mapped_n = len(final)

    # Per-OFFENSE_TYPE_ID counts in raw
    raw_counts = (
        raw["OFFENSE_TYPE_ID"].astype("string").str.strip().value_counts().to_dict()
    )

    dispositions = load_dispositions()

    bucket_counts = Counter()
    bucket_codes: dict[str, list[tuple[str, int, str]]] = {"A": [], "B": [], "C": []}
    unmapped_in_raw = []

    for tid, n in raw_counts.items():
        if not tid or pd.isna(tid):
            continue
        disp = dispositions.get(tid)
        if disp is None:
            # In raw but not in mapping CSV — Bucket C (genuine gap)
            bucket_counts["C"] += n
            bucket_codes["C"].append((tid, n, "(not in mapping CSV)"))
            unmapped_in_raw.append((tid, n))
            continue
        unified, rationale = disp
        bucket = categorize_row(unified)
        if bucket == "MAPPED":
            continue  # In-taxonomy; not part of A/B/C decomp
        bucket_counts[bucket] += n
        bucket_codes[bucket].append((tid, n, rationale))

    a_n = bucket_counts["A"]
    b_n = bucket_counts["B"]
    c_n = bucket_counts["C"]
    total_oos = a_n + b_n + c_n

    pct_c_of_fetched = 100.0 * c_n / max(window_filtered_n, 1)
    gate_pass = pct_c_of_fetched < 5.0

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)

    # In-taxonomy keyword scan on Bucket C codes (per §4 audit framework)
    AUDIT_KW = ("theft", "weapon", "drug", "burglar", "robbery", "arson",
                "homicide", "murder", "assault", "damage", "criminal-mischief",
                "narcotic")
    flagged_c = []
    for tid, n, rat in bucket_codes["C"]:
        for kw in AUDIT_KW:
            if kw in tid.lower():
                flagged_c.append((tid, n, kw))
                break

    lines = [
        "# Denver D2 — unmapped OFFENSE_TYPE_ID decomposition",
        "",
        f"**Run timestamp:** {datetime.now(timezone.utc).isoformat()}",
        "",
        f"**Window:** `[{since.date()}, {until.date()})` "
        f"(36 contiguous months prior to {until.date()}, before 28-day partial-bin filter)",
        "",
        "**FeatureServer:** "
        "`https://services1.arcgis.com/zdB7qR0BtYrg0Xpl/arcgis/rest/services/"
        "ODC_CRIME_OFFENSES_P/FeatureServer/324`",
        "",
        "**Filters applied at fetch:** `IS_CRIME=1 AND IS_TRAFFIC=0`",
        "",
        f"**Mapping CSV:** `mappings/den_offense_to_unified.csv` "
        f"(v0, built 2026-05-16; {len(dispositions)} OFFENSE_TYPE_IDs covered)",
        "",
        "## Totals",
        "",
        "| Stage | Rows | % of window-filtered |",
        "|---|---:|---:|",
        f"| Raw fetched (= window-filtered after fetch-side filters) | {window_filtered_n:,} | 100.00% |",
        f"| Mapped (kept after normalize + 28-day partial-bin) | {mapped_n:,} | "
        f"{100.0*mapped_n/max(window_filtered_n,1):.2f}% |",
        f"| **Out-of-scope (decomposed below)** | **{total_oos:,}** | "
        f"**{100.0*total_oos/max(window_filtered_n,1):.2f}%** |",
        "",
        "Note: the gap between (Mapped + OOS) and Raw fetched is the union of "
        "(a) 28-day partial-bin drop, (b) invalid lat/lng drops, (c) NaT timestamp drops.",
        "",
        "## Bucket decomposition",
        "",
        "| Bucket | Definition | Rows | % of fetched |",
        "|---|---|---:|---:|",
        f"| A | admin / operational (non-crime, correct to drop) | {a_n:,} | "
        f"{100.0*a_n/max(window_filtered_n,1):.2f}% |",
        f"| B | operator-spec OMIT (fraud/forgery/kidnap/embezzle/...) | {b_n:,} | "
        f"{100.0*b_n/max(window_filtered_n,1):.2f}% |",
        f"| **C** | **genuine taxonomy gap** | **{c_n:,}** | "
        f"**{100.0*c_n/max(window_filtered_n,1):.2f}%** |",
        "",
        "## SCP gate",
        "",
        f"**Threshold:** bucket C < 5% of window-filtered events  ",
        f"**Observed:** bucket C = **{pct_c_of_fetched:.2f}%** ({c_n:,} of {window_filtered_n:,})  ",
        f"**Decision:** **{'PASS' if gate_pass else 'FAIL'} — bucket C "
        f"{'<' if gate_pass else '>='} 5%**",
        "",
        "## Top 15 — Bucket A (admin/operational)",
        "",
        "| OFFENSE_TYPE_ID | Count | Rationale |",
        "|---|---:|---|",
    ]
    for tid, n, rat in sorted(bucket_codes["A"], key=lambda x: -x[1])[:15]:
        lines.append(f"| {tid} | {n:,} | {rat} |")
    lines.extend([
        "",
        "## Top 15 — Bucket B (operator-spec OMIT)",
        "",
        "| OFFENSE_TYPE_ID | Count | Rationale |",
        "|---|---:|---|",
    ])
    for tid, n, rat in sorted(bucket_codes["B"], key=lambda x: -x[1])[:15]:
        lines.append(f"| {tid} | {n:,} | {rat} |")
    lines.extend([
        "",
        "## Bucket C — codes flagged with in-taxonomy crime keywords",
        "",
        f"**{len(flagged_c)} distinct codes / "
        f"{sum(n for _, n, _ in flagged_c):,} rows flagged via §4 keyword scan:**",
        "",
    ])
    if flagged_c:
        lines.append("| OFFENSE_TYPE_ID | Count | Keyword |")
        lines.append("|---|---:|---|")
        for tid, n, kw in sorted(flagged_c, key=lambda x: -x[1]):
            lines.append(f"| {tid} | {n:,} | {kw} |")
    else:
        lines.append("(none — Bucket C codes do not surface in-taxonomy keyword matches)")
    lines.extend([
        "",
        "## Bucket C — full inventory",
        "",
    ])
    if bucket_codes["C"]:
        lines.append("| OFFENSE_TYPE_ID | Count | Rationale |")
        lines.append("|---|---:|---|")
        for tid, n, rat in sorted(bucket_codes["C"], key=lambda x: -x[1]):
            lines.append(f"| {tid} | {n:,} | {rat} |")
    else:
        lines.append("(empty — every OFFENSE_TYPE_ID in raw is covered by the mapping CSV)")
    lines.extend([
        "",
        "## Classification rules (deterministic)",
        "",
        "Bucket B matched on slug substring (fraud-, forgery-, kidnap-, embezzle, "
        "extortion, animal-cruelty, stolen-property-buy, false-imprisonment, "
        "trafficking, obscene-material, money-laundering, pawn-broker, identity-theft).",
        "Bucket A matched on admin slug list (violation-of-court-order, "
        "violation-of-restraining-order, sex-off-fail-to-register, "
        "probation/parole-violation, accessory-/conspiracy-to-crime, escape, "
        "homicide-conspiracy/solicitation/accessory/negligent, bigamy, "
        "wiretapping/eavesdropping, fireworks-possession, etc.). "
        "Everything else flows to the unified taxonomy via slug-prefix dispatch.",
        "",
        "Bucket C only contains OFFENSE_TYPE_IDs observed in the raw fetch that "
        "lack an entry in `mappings/den_offense_to_unified.csv` (the mapping CSV "
        "was built from a 5y groupBy stats inventory — a new code appearing in the "
        "36-month window but not in the 5y stats would land in Bucket C).",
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
