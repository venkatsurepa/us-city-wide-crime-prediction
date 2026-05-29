"""Phase 2.1 closure — CHI Bucket A/B/C decomposition + gate verdict.

Pattern: parallel to outputs/{bos,den}_unmapped_decomposition.md.

Bucket definitions (§3 of methodology paper):
  A: admin / operational (non-crime, correct to drop)
  B: operator-spec OMIT (fraud/forgery/kidnap/extortion/animal-cruelty/...)
  C: genuine taxonomy gap (in-scope events with no unified-category mapping)

Gate threshold: Bucket C < 5% of window-filtered events.

Inputs:
  data/us/chi/events.parquet (final unified)
  data/us/chi/events_raw_socrata.parquet (raw, for bucket counting)
  mappings/chi_iucr_to_unified.csv (v2 finalized)

Outputs:
  outputs/chi_unmapped_decomposition.md
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RAW_PATH = REPO / "data" / "us" / "chi" / "events_raw_socrata.parquet"
FINAL_PATH = REPO / "data" / "us" / "chi" / "events.parquet"
MAPPING_PATH = REPO / "mappings" / "chi_iucr_to_unified.csv"
OUT_PATH = REPO / "outputs" / "chi_unmapped_decomposition.md"


def _normalize_iucr(code: str) -> str:
    return (code or "").strip().lstrip("0")


def load_dispositions() -> dict[str, dict]:
    """Return {normalized_iucr -> {unified, rationale, primary, secondary}}."""
    out: dict[str, dict] = {}
    with MAPPING_PATH.open() as fh:
        reader = csv.DictReader(
            line for line in fh
            if line.strip() and not line.lstrip().startswith("#")
        )
        for row in reader:
            iucr = _normalize_iucr(row.get("iucr", ""))
            if not iucr:
                continue
            out[iucr] = {
                "unified": row.get("unified_category", "").strip(),
                "rationale": row.get("rationale", "").strip(),
                "primary": row.get("primary_description", "").strip(),
                "secondary": row.get("secondary_description", "").strip(),
                "review_after_first_ingest":
                    row.get("review_after_first_ingest", "").strip(),
            }
    return out


def categorize(unified: str) -> str:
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

    window_filtered_n = len(raw)
    mapped_n = len(final)

    # Per-IUCR counts (normalized form)
    raw_iucr = raw["iucr"].astype("string").map(_normalize_iucr)
    raw_counts = raw_iucr.value_counts().to_dict()

    # For Bucket C enrichment: capture primary_type + description per raw IUCR
    raw_meta: dict[str, tuple[str, str]] = {}
    raw_with_iucr = raw.copy()
    raw_with_iucr["iucr_norm"] = raw_iucr
    for iucr in raw_counts.keys():
        if not iucr or pd.isna(iucr):
            continue
        sub = raw_with_iucr[raw_with_iucr["iucr_norm"] == iucr]
        if not len(sub):
            continue
        pt = str(sub["primary_type"].iloc[0]) if "primary_type" in sub.columns else ""
        # Use mode of description
        desc_counts = sub["description"].value_counts() if "description" in sub.columns else None
        desc = str(desc_counts.index[0]) if desc_counts is not None and len(desc_counts) else ""
        raw_meta[iucr] = (pt, desc)

    dispositions = load_dispositions()

    bucket_counts = Counter()
    bucket_codes: dict[str, list[dict]] = {"A": [], "B": [], "C": []}

    for iucr, n in raw_counts.items():
        if not iucr or pd.isna(iucr):
            continue
        disp = dispositions.get(iucr)
        if disp is None:
            pt, desc = raw_meta.get(iucr, ("(unknown)", ""))
            bucket_counts["C"] += n
            bucket_codes["C"].append({
                "iucr": iucr, "n": n,
                "primary": pt,
                "secondary": desc,
                "rationale": "IUCR present in raw but not in c7ck-438e lookup "
                             "(unanticipated coverage gap)",
            })
            continue
        bucket = categorize(disp["unified"])
        if bucket == "MAPPED":
            continue
        bucket_codes[bucket].append({
            "iucr": iucr, "n": n,
            "primary": disp["primary"],
            "secondary": disp["secondary"],
            "rationale": disp["rationale"],
            "review_after_first_ingest": disp["review_after_first_ingest"],
        })
        bucket_counts[bucket] += n

    a_n = bucket_counts["A"]
    b_n = bucket_counts["B"]
    c_n = bucket_counts["C"]
    total_oos = a_n + b_n + c_n
    pct_c = 100.0 * c_n / max(window_filtered_n, 1)
    gate_pass = pct_c < 5.0

    today = datetime.now(timezone.utc)
    until = datetime(today.year, today.month, 1, tzinfo=timezone.utc)
    since = until - timedelta(days=36 * 31)

    AUDIT_KW = ("THEFT", "WEAPON", "DRUG", "BURGLAR", "ROBBERY",
                "ARSON", "HOMICIDE", "MURDER", "MANSLAUGHTER",
                "ASSAULT", "BATTERY", "DAMAGE", "NARCOTIC", "SEXUAL")
    flagged_c = []
    for rec in bucket_codes["C"]:
        full = f"{rec['primary']} {rec['secondary']}".upper()
        for kw in AUDIT_KW:
            if kw in full:
                flagged_c.append({**rec, "kw": kw})
                break

    review_flagged = [r for r in bucket_codes["A"] + bucket_codes["B"]
                      if r.get("review_after_first_ingest") == "true"]

    lines = [
        "# Chicago D2 — unmapped IUCR decomposition",
        "",
        f"**Run timestamp:** {datetime.now(timezone.utc).isoformat()}",
        "",
        f"**Window:** `[{since.date()}, {until.date()})` "
        f"(36 contiguous months prior to {until.date()}, before 28-day partial-bin filter)",
        "",
        "**Endpoint:** `https://data.cityofchicago.org/resource/ijzp-q8t2.json`",
        "",
        f"**Mapping CSV:** `mappings/chi_iucr_to_unified.csv` (v2 FINAL, built 2026-05-16; "
        f"{len(dispositions)} IUCRs covered)",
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
        "Gap between (Mapped + OOS) and Raw = invalid-latlng drops + NaT-timestamp drops + 28-day partial-bin drop.",
        "",
        "## Bucket decomposition",
        "",
        "| Bucket | Definition | Rows | % of fetched |",
        "|---|---|---:|---:|",
        f"| A | admin / operational (non-crime) | {a_n:,} | "
        f"{100.0*a_n/max(window_filtered_n,1):.2f}% |",
        f"| B | operator-spec OMIT (fraud/forgery/kidnap/...) | {b_n:,} | "
        f"{100.0*b_n/max(window_filtered_n,1):.2f}% |",
        f"| **C** | **genuine taxonomy gap** | **{c_n:,}** | **{pct_c:.2f}%** |",
        "",
        "## SCP gate",
        "",
        f"**Threshold:** bucket C < 5% of window-filtered events  ",
        f"**Observed:** bucket C = **{pct_c:.2f}%** ({c_n:,} of {window_filtered_n:,})  ",
        f"**Decision:** **{'PASS' if gate_pass else 'FAIL'} — bucket C "
        f"{'<' if gate_pass else '>='} 5%**",
        "",
        "## Top 15 — Bucket A (admin/operational)",
        "",
        "| IUCR | Count | Primary | Secondary | Rationale |",
        "|---|---:|---|---|---|",
    ]
    for r in sorted(bucket_codes["A"], key=lambda x: -x["n"])[:15]:
        lines.append(f"| {r['iucr']} | {r['n']:,} | {r['primary']} | {r['secondary']} | {r['rationale']} |")
    lines.extend([
        "",
        "## Top 15 — Bucket B (operator-spec OMIT)",
        "",
        "| IUCR | Count | Primary | Secondary | Rationale |",
        "|---|---:|---|---|---|",
    ])
    for r in sorted(bucket_codes["B"], key=lambda x: -x["n"])[:15]:
        lines.append(f"| {r['iucr']} | {r['n']:,} | {r['primary']} | {r['secondary']} | {r['rationale']} |")
    lines.extend([
        "",
        "## Bucket C — codes flagged with in-taxonomy crime keywords",
        "",
        f"**{len(flagged_c)} distinct codes / "
        f"{sum(r['n'] for r in flagged_c):,} rows flagged via §4 keyword scan:**",
        "",
    ])
    if flagged_c:
        lines.append("| IUCR | Count | Primary | Secondary | Keyword |")
        lines.append("|---|---:|---|---|---|")
        for r in sorted(flagged_c, key=lambda x: -x["n"]):
            lines.append(f"| {r['iucr']} | {r['n']:,} | {r['primary']} | {r['secondary']} | {r['kw']} |")
    else:
        lines.append("(none — Bucket C codes do not surface in-taxonomy keyword matches)")
    lines.extend([
        "",
        "## Bucket C — full inventory",
        "",
    ])
    if bucket_codes["C"]:
        lines.append("| IUCR | Count | Primary | Secondary | Rationale |")
        lines.append("|---|---:|---|---|---|")
        for r in sorted(bucket_codes["C"], key=lambda x: -x["n"]):
            lines.append(f"| {r['iucr']} | {r['n']:,} | {r['primary']} | {r['secondary']} | {r['rationale']} |")
    else:
        lines.append("(empty — every IUCR in raw is covered by the mapping CSV)")

    lines.extend([
        "",
        "## review_after_first_ingest=true — first-ingest volume check",
        "",
    ])
    if review_flagged:
        lines.append("| IUCR | Count | Primary | Secondary | Disposition (provisional) |")
        lines.append("|---|---:|---|---|---|")
        for r in review_flagged:
            disp_label = "Bucket A (OOS_admin)" if r in bucket_codes["A"] else "Bucket B (OOS_spec_omit)"
            lines.append(f"| {r['iucr']} | {r['n']:,} | {r['primary']} | {r['secondary']} | {disp_label} |")
        lines.append("")
        lines.append("Operator: revisit if any review_after_first_ingest=true code shows volume disproportionate to its admin/OMIT classification.")
    else:
        lines.append("(no review_after_first_ingest=true codes observed in raw)")
    lines.append("")

    OUT_PATH.write_text("\n".join(lines) + "\n")
    print(f"Wrote {OUT_PATH}")
    print()
    print(f"Bucket A: {a_n:,} ({100.0*a_n/window_filtered_n:.2f}%)")
    print(f"Bucket B: {b_n:,} ({100.0*b_n/window_filtered_n:.2f}%)")
    print(f"Bucket C: {c_n:,} ({pct_c:.2f}%)")
    print(f"Gate: {'PASS' if gate_pass else 'FAIL'} (threshold C < 5%)")
    return 0 if gate_pass else 1


if __name__ == "__main__":
    sys.exit(main())
