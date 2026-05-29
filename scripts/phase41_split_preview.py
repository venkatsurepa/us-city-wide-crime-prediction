import os
"""Phase 4.1 D4 — split preview tables (NO commit).

Reads features.parquet + events_monthly.parquet and produces:
  outputs/phase41_split_preview.md
  outputs/phase41_split_preview.json
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
FEATURES = ROOT / "data/us/r9_cells/features.parquet"
EVENTS = ROOT / "data/us/r9_cells/events_monthly.parquet"
OUT_MD = ROOT / "outputs/phase41_split_preview.md"
OUT_JSON = ROOT / "outputs/phase41_split_preview.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]


def main():
    t0 = time.time()
    feats = pd.read_parquet(FEATURES, columns=["h3_r9", "city_id"])
    em = pd.read_parquet(EVENTS)
    n_cells = len(feats)
    n_events_rows = len(em)
    em["event_count"] = em["event_count"].astype(int)
    print(f"loaded: {n_cells:,} cells | {n_events_rows:,} sparse event rows")

    # Parse year/month
    em[["year", "month"]] = em["year_month"].str.split("-", expand=True).astype(int)
    print(f"year range: {em['year'].min()}–{em['year'].max()}")

    # ── Per-(city, year, month) totals ──
    cym = (
        em.groupby(["city_id", "year_month"])["event_count"]
        .sum()
        .unstack(fill_value=0)
        .reindex(COHORT)
    )
    # Drop year_month columns that are entirely zero
    cym = cym.loc[:, (cym.sum(axis=0) > 0)]
    print(f"\ncym shape: {cym.shape} (cities × months)")
    print(cym.head(2))

    # Per-(year) totals per city
    cy = em.groupby(["city_id", "year"])["event_count"].sum().unstack(fill_value=0).reindex(COHORT)
    print("\nPer-(city, year) event totals:")
    print(cy)

    # ── Per-(city, h3_r9) intensity histogram ──
    cell_total = em.groupby(["city_id", "h3_r9"])["event_count"].sum().reset_index()
    # Need to include ZERO-event cells (Phase 3.5 D-1 methodology)
    all_cells = feats[["city_id", "h3_r9"]].copy()
    all_cells = all_cells.merge(cell_total, on=["city_id", "h3_r9"], how="left")
    all_cells["event_count"] = all_cells["event_count"].fillna(0).astype(int)
    # Bins: 0, 1-9, 10-99, 100-999, 1000-9999, 10000+
    bins = [-0.5, 0.5, 9.5, 99.5, 999.5, 9999.5, 1e12]
    labels = ["0", "1–9", "10–99", "100–999", "1k–9999", "10k+"]
    all_cells["bin"] = pd.cut(all_cells["event_count"], bins=bins, labels=labels)
    histo = all_cells.groupby(["city_id", "bin"], observed=True).size().unstack(fill_value=0).reindex(COHORT)
    # Ensure all bin labels present
    for lab in labels:
        if lab not in histo.columns:
            histo[lab] = 0
    histo = histo[labels]
    histo["total_cells"] = histo.sum(axis=1)
    print("\nCell-intensity histogram (per-city):")
    print(histo)

    # ── Per-band (type_unified) summary ──
    band = (
        em.groupby("type_unified")["event_count"]
        .agg(["sum", "count"])
        .rename(columns={"sum": "events", "count": "sparse_rows"})
        .sort_values("events", ascending=False)
    )
    print("\nPer-band totals:")
    print(band)

    # Per-(city, band) for the cross-table
    cb = em.groupby(["city_id", "type_unified"])["event_count"].sum().unstack(fill_value=0).reindex(COHORT)
    # Reorder columns by total
    cb = cb[band.index.tolist()]
    print("\nPer-(city, band):")
    print(cb)

    # ── Write report ──
    print(f"\nwriting {OUT_MD}...")
    L = []
    L.append("# Phase 4.1 D4 — Split Preview (NO COMMIT)")
    L.append("")
    L.append(f"**Source:**")
    L.append(f"- `data/us/r9_cells/features.parquet` ({n_cells:,} cohort cells)")
    L.append(f"- `data/us/r9_cells/events_monthly.parquet` ({n_events_rows:,} sparse event rows)")
    L.append(f"")
    L.append(f"**Date:** 2026-05-19")
    L.append(f"**Window:** 2023-05 → 2026-04 (36 months canonical)")
    L.append(f"")
    L.append("This document previews what the candidate splits (E3.a, E3.b, E3.c) would look like, **without writing any modeling-ready parquet**. The actual split materialization is deferred to Phase 4.2 after operator approval of Decision E3.")
    L.append("")

    # Month totals
    L.append("## D4.1 — Per-(city, year-month) event totals")
    L.append("")
    L.append("Cells are summed event counts (all 11 unified-taxonomy categories combined). Years partial at start/end of cohort window.")
    L.append("")
    months = list(cym.columns)
    header = ["city"] + months
    L.append("| " + " | ".join(header) + " |")
    L.append("|" + "|".join(["---"] * len(header)) + "|")
    for c in COHORT:
        row = [c] + [f"{int(cym.loc[c, m]):,}" for m in months]
        L.append("| " + " | ".join(row) + " |")
    L.append("")

    # Per-year (cleaner summary)
    L.append("## D4.2 — Per-(city, year) event totals")
    L.append("")
    years = [y for y in cy.columns if cy[y].sum() > 0]
    L.append("| city | " + " | ".join(str(y) for y in years) + " | total |")
    L.append("|" + "|".join(["---"] * (len(years) + 2)) + "|")
    for c in COHORT:
        cells = [c] + [f"{int(cy.loc[c, y]):,}" for y in years] + [f"**{int(cy.loc[c].sum()):,}**"]
        L.append("| " + " | ".join(cells) + " |")
    L.append("")

    # Cell intensity histogram
    L.append("## D4.3 — Per-(city, h3_r9) cell-intensity distribution")
    L.append("")
    L.append("Per-cell event total across the full 36-month window, then binned. Zero-event cells (Phase 3.5 D-1) are counted explicitly.")
    L.append("")
    L.append("| city | 0 events | 1–9 | 10–99 | 100–999 | 1k–9999 | 10k+ | total cells |")
    L.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for c in COHORT:
        row = histo.loc[c]
        L.append(
            f"| {c} | {int(row['0']):,} | {int(row['1–9']):,} | {int(row['10–99']):,} | "
            f"{int(row['100–999']):,} | {int(row['1k–9999']):,} | {int(row['10k+']):,} | "
            f"**{int(row['total_cells']):,}** |"
        )
    L.append("")
    L.append("**Observations:**")
    zero_pct = histo["0"] / histo["total_cells"] * 100
    L.append("- Zero-event-cell share per city (informs the Phase 3.5 D-1 zero-handling decision):")
    for c in COHORT:
        L.append(f"  - {c}: {int(histo.loc[c, '0']):,} cells ({zero_pct[c]:.1f}%)")
    L.append("- Cohort-wide zero-event-cell share: " + f"{histo['0'].sum() / histo['total_cells'].sum() * 100:.2f}% — these MUST appear in the modeling-ready parquet (Phase 3.5 D-1 methodology).")
    L.append("")

    # Per-band totals
    L.append("## D4.4 — Per-band (type_unified) summary")
    L.append("")
    L.append("| band | total events | sparse rows | events / row |")
    L.append("|---|---:|---:|---:|")
    for b in band.index:
        evt = int(band.loc[b, "events"])
        rows = int(band.loc[b, "sparse_rows"])
        L.append(f"| `{b}` | {evt:,} | {rows:,} | {evt/rows:.2f} |")
    L.append("")

    # Per-(city, band)
    L.append("## D4.5 — Per-(city, band) event totals")
    L.append("")
    L.append("| city | " + " | ".join(cb.columns) + " |")
    L.append("|" + "|".join(["---"] * (len(cb.columns) + 1)) + "|")
    for c in COHORT:
        cells = [c] + [f"{int(cb.loc[c, b]):,}" for b in cb.columns]
        L.append("| " + " | ".join(cells) + " |")
    L.append("")

    # E3 candidate split mechanics preview
    L.append("## D4.6 — Candidate split mechanics (E3 options)")
    L.append("")
    L.append("Below previews how each of the three E3 candidates would carve the 36-month panel. NO split is committed.")
    L.append("")
    L.append("### E3.a — Sequential train (months 1-24) / val (25-30) / test (31-36)")
    L.append("")
    months_sorted = sorted(months)
    train_months = months_sorted[:24]
    val_months = months_sorted[24:30]
    test_months = months_sorted[30:36]
    train_evt = sum(cym[m].sum() for m in train_months if m in cym.columns)
    val_evt = sum(cym[m].sum() for m in val_months if m in cym.columns)
    test_evt = sum(cym[m].sum() for m in test_months if m in cym.columns)
    total_evt = train_evt + val_evt + test_evt
    L.append(f"- Train: {train_months[0]} → {train_months[-1]} | {int(train_evt):,} events ({train_evt/total_evt*100:.1f}%)")
    L.append(f"- Val: {val_months[0]} → {val_months[-1]} | {int(val_evt):,} events ({val_evt/total_evt*100:.1f}%)")
    L.append(f"- Test: {test_months[0]} → {test_months[-1]} | {int(test_evt):,} events ({test_evt/total_evt*100:.1f}%)")
    L.append("")
    L.append("### E3.b — UK interleaved year-3 convention")
    L.append("")
    L.append("Train: yrs 1+2 minus the two Q4 quarters that fall in the val set.")
    L.append("Val: Q4 of yr 1 + Q4 of yr 2 (Oct-Dec of each pre-year-3 year).")
    L.append("Test: all of year 3.")
    L.append("")
    # Year 1 = 2023-05..2024-04 (months 1-12); Year 2 = 2024-05..2025-04 (months 13-24); Year 3 = 2025-05..2026-04 (months 25-36)
    y1_months = [m for m in months_sorted if m.startswith("2023") and m >= "2023-05"] + [m for m in months_sorted if m.startswith("2024") and m < "2024-05"]
    y2_months = [m for m in months_sorted if m.startswith("2024") and m >= "2024-05"] + [m for m in months_sorted if m.startswith("2025") and m < "2025-05"]
    y3_months = [m for m in months_sorted if m.startswith("2025") and m >= "2025-05"] + [m for m in months_sorted if m.startswith("2026") and m < "2026-05"]
    # Q4 = Oct/Nov/Dec
    val_b = [m for m in (y1_months + y2_months) if m[-2:] in ["10", "11", "12"]]
    train_b = [m for m in (y1_months + y2_months) if m not in val_b]
    test_b = y3_months
    train_b_evt = sum(cym[m].sum() for m in train_b if m in cym.columns)
    val_b_evt = sum(cym[m].sum() for m in val_b if m in cym.columns)
    test_b_evt = sum(cym[m].sum() for m in test_b if m in cym.columns)
    L.append(f"- Train (yrs 1+2 ex-Q4): {len(train_b)} months | {int(train_b_evt):,} events ({train_b_evt/total_evt*100:.1f}%)")
    L.append(f"- Val (Q4 of yrs 1+2): {len(val_b)} months ({', '.join(val_b)}) | {int(val_b_evt):,} events ({val_b_evt/total_evt*100:.1f}%)")
    L.append(f"- Test (yr 3): {len(test_b)} months ({test_b[0] if test_b else '?'} → {test_b[-1] if test_b else '?'}) | {int(test_b_evt):,} events ({test_b_evt/total_evt*100:.1f}%)")
    L.append("")
    L.append("### E3.c — Random stratified by month")
    L.append("")
    L.append(f"All 36 months × 11 bands × 47,369 cells × 12 cities → cell-month-band rows are shuffled and partitioned 70/15/15. Loses temporal structure (cell sees its own future in train) but is the default CV. Per-fold event share ≈ 70%/15%/15% of total {int(total_evt):,}.")
    L.append("")

    OUT_MD.write_text("\n".join(L))
    print(f"wrote {OUT_MD}")

    # ── JSON summary ──
    out = {
        "n_cells": int(n_cells),
        "n_events_rows": int(n_events_rows),
        "per_year_per_city": {c: {int(y): int(cy.loc[c, y]) for y in years} for c in COHORT},
        "cell_intensity_histogram": {c: {l: int(histo.loc[c, l]) for l in labels + ["total_cells"]} for c in COHORT},
        "per_band_totals": {b: int(band.loc[b, "events"]) for b in band.index},
        "split_e3a": {"train_events": int(train_evt), "val_events": int(val_evt), "test_events": int(test_evt)},
        "split_e3b": {"train_events": int(train_b_evt), "val_events": int(val_b_evt), "test_events": int(test_b_evt),
                      "val_months": val_b, "test_months": test_b},
        "elapsed_s": round(time.time() - t0, 2),
    }
    OUT_JSON.write_text(json.dumps(out, indent=2))
    print(f"wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
