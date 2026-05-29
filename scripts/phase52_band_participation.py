import os
"""Phase 5.2 D3 — cohort-wide band participation analysis.

For each of the 11 unified categories, document per-city event count
(in canonical 36-mo window) and trained-vs-filtered status (above/below
10K threshold).

Output: outputs/phase52_band_participation.md + .json
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]
THRESHOLD = 10_000
WINDOW_START = pd.Timestamp("2023-05-01", tz="UTC")
WINDOW_END = pd.Timestamp("2026-05-01", tz="UTC")
OUT_MD = ROOT / "outputs/phase52_band_participation.md"
OUT_JSON = ROOT / "outputs/phase52_band_participation.json"


def main():
    rows = []
    for c in COHORT:
        path = ROOT / "data/us" / c.lower() / "events_v15f.parquet"
        df = pd.read_parquet(path, columns=["type", "timestamp"])
        df = df[(df["timestamp"] >= WINDOW_START) & (df["timestamp"] < WINDOW_END)]
        counts = df.groupby("type").size()
        for band, n in counts.items():
            rows.append({"city_id": c, "band": band, "n_events": int(n), "trained": bool(n >= THRESHOLD)})
    long_df = pd.DataFrame(rows)
    # Pivot: rows=band, cols=city, values=event_count
    pivot = long_df.pivot(index="band", columns="city_id", values="n_events").fillna(0).astype(int)
    pivot = pivot.reindex(columns=COHORT, fill_value=0)
    # Band ordering by total events (large → small)
    band_order = pivot.sum(axis=1).sort_values(ascending=False).index.tolist()
    pivot = pivot.loc[band_order]

    # Trained-vs-skipped count per band
    band_part = []
    for band in band_order:
        trained_cities = [c for c in COHORT if pivot.loc[band, c] >= THRESHOLD]
        skipped_cities = [c for c in COHORT if 0 < pivot.loc[band, c] < THRESHOLD]
        zero_cities = [c for c in COHORT if pivot.loc[band, c] == 0]
        band_part.append({
            "band": band,
            "total_events": int(pivot.loc[band].sum()),
            "n_trained_cities": len(trained_cities),
            "trained_cities": trained_cities,
            "n_skipped_cities": len(skipped_cities),
            "skipped_cities": skipped_cities,
            "n_zero_cities": len(zero_cities),
            "zero_cities": zero_cities,
        })

    # Per-city trained band count
    per_city = []
    for c in COHORT:
        trained_bands = [b for b in band_order if pivot.loc[b, c] >= THRESHOLD]
        skipped_bands = [b for b in band_order if 0 < pivot.loc[b, c] < THRESHOLD]
        zero_bands = [b for b in band_order if pivot.loc[b, c] == 0]
        per_city.append({
            "city_id": c,
            "total_events": int(pivot[c].sum()),
            "n_trained_bands": len(trained_bands),
            "trained_bands": trained_bands,
            "n_skipped_bands": len(skipped_bands),
            "skipped_bands": skipped_bands,
            "n_zero_bands": len(zero_bands),
        })

    # Markdown
    lines = []
    lines.append("# Phase 5.2 D3 — Cohort-wide band participation")
    lines.append("")
    lines.append(f"**Threshold:** {THRESHOLD:,} events per (city, band) — at or below = skipped by v15f.")
    lines.append(f"**Window:** [{WINDOW_START.date()}, {WINDOW_END.date()}) UTC")
    lines.append(f"**Cohort:** 12 cities × 11 bands = 132 (city, band) cells.")
    lines.append("")
    lines.append("## Per-(band, city) event counts (band sorted by total)")
    lines.append("")
    header = ["band"] + COHORT + ["total"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join(["---"] * len(header)) + "|")
    for band in band_order:
        cells = [band]
        for c in COHORT:
            n = int(pivot.loc[band, c])
            marker = "" if n >= THRESHOLD else (" ⚠" if 0 < n < THRESHOLD else "")
            cells.append(f"{n:,}{marker}")
        cells.append(f"**{int(pivot.loc[band].sum()):,}**")
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("⚠ = below 10K threshold (v15f will skip in training).")
    lines.append("")
    lines.append("## Per-band trained-city counts")
    lines.append("")
    lines.append("| band | total events | trained / 12 | trained cities | skipped cities |")
    lines.append("|---|---:|---:|---|---|")
    for r in band_part:
        skipped_str = ", ".join(r["skipped_cities"]) if r["skipped_cities"] else "—"
        trained_str = ", ".join(r["trained_cities"]) if r["trained_cities"] else "—"
        lines.append(
            f"| `{r['band']}` | {r['total_events']:,} | **{r['n_trained_cities']}/12** | "
            f"{trained_str} | {skipped_str} |"
        )
    lines.append("")
    lines.append("## Per-city trained-band counts")
    lines.append("")
    lines.append("| city | total events | trained / 11 | trained bands | skipped bands |")
    lines.append("|---|---:|---:|---|---|")
    for r in per_city:
        trained_str = ", ".join(r["trained_bands"]) if r["trained_bands"] else "—"
        skipped_str = ", ".join(r["skipped_bands"]) if r["skipped_bands"] else "—"
        lines.append(
            f"| {r['city_id']} | {r['total_events']:,} | **{r['n_trained_bands']}/11** | "
            f"{trained_str} | {skipped_str} |"
        )
    lines.append("")
    lines.append("## 10K-threshold disposition data (deferred operator decision)")
    lines.append("")
    n_trained_cells = sum(1 for c in COHORT for b in band_order if pivot.loc[b, c] >= THRESHOLD)
    n_skipped_cells = sum(1 for c in COHORT for b in band_order if 0 < pivot.loc[b, c] < THRESHOLD)
    n_zero_cells = sum(1 for c in COHORT for b in band_order if pivot.loc[b, c] == 0)
    lines.append(f"- **Cells trained:** {n_trained_cells} of 132 ({n_trained_cells/132*100:.1f}%)")
    lines.append(f"- **Cells skipped (1–9999 events):** {n_skipped_cells}")
    lines.append(f"- **Cells empty (0 events):** {n_zero_cells}")
    for low in [1_000, 2_500, 5_000, 7_500]:
        n = sum(1 for c in COHORT for b in band_order if low <= pivot.loc[b, c] < THRESHOLD)
        lines.append(f"- Cells in [{low:,}, 10,000) — would be added by lowering threshold to {low:,}: **+{n}**")
    lines.append("")

    OUT_MD.write_text("\n".join(lines))
    OUT_JSON.write_text(json.dumps({
        "threshold": THRESHOLD,
        "pivot": pivot.to_dict(),
        "per_band": band_part,
        "per_city": per_city,
        "summary": {
            "n_trained_cells": n_trained_cells,
            "n_skipped_cells": n_skipped_cells,
            "n_zero_cells": n_zero_cells,
        },
    }, indent=2, default=str))
    print(f"wrote {OUT_MD}")
    print(f"wrote {OUT_JSON}")
    print()
    print(f"Trained cells: {n_trained_cells}/132  •  skipped: {n_skipped_cells}  •  zero: {n_zero_cells}")


if __name__ == "__main__":
    main()
