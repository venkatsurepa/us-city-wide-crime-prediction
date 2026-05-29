import os
"""Phase 3.5 D2 — build events_monthly.parquet.

For all 12 cohort cities, stack events.parquet → filter to 36-month
canonical window [2023-05-01, 2026-05-01) → aggregate to
(h3_r9, city_id, year_month, type_unified) → sparse (event_count > 0).

Output: data/us/r9_cells/events_monthly.parquet
"""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]
WINDOW_START = pd.Timestamp("2023-05-01", tz="UTC")
WINDOW_END = pd.Timestamp("2026-05-01", tz="UTC")
OUT_PARQUET = ROOT / "data/us/r9_cells/events_monthly.parquet"
FEATURES = ROOT / "data/us/r9_cells/features.parquet"


def main():
    t0 = time.time()
    print(f"[D2] window: [{WINDOW_START.date()}, {WINDOW_END.date()})", flush=True)

    # Load features cohort cells for filtering
    feats = pd.read_parquet(FEATURES, columns=["h3_r9", "city_id"])
    cohort_cell_set = set(feats["h3_r9"])
    print(f"[D2] cohort r9 cells: {len(cohort_cell_set):,}", flush=True)

    raw_totals = {}
    in_window_totals = {}
    in_cohort_totals = {}
    parts = []
    for c in COHORT:
        path = ROOT / "data/us" / c.lower() / "events.parquet"
        t1 = time.time()
        df = pd.read_parquet(path, columns=["h3_r9", "occurred_at", "type_unified", "city_id"])
        n0 = len(df)
        # Filter window
        dt = df["occurred_at"]
        in_window = (dt >= WINDOW_START) & (dt < WINDOW_END)
        df = df[in_window].copy()
        n1 = len(df)
        # Filter to cohort cells
        cohort_mask = df["h3_r9"].isin(cohort_cell_set)
        df_cohort = df[cohort_mask].copy()
        n2 = len(df_cohort)

        raw_totals[c] = n0
        in_window_totals[c] = n1
        in_cohort_totals[c] = n2

        # Convert occurred_at → year_month
        ym = df_cohort["occurred_at"].dt.strftime("%Y-%m")
        df_cohort = df_cohort.assign(year_month=ym)

        # Aggregate
        agg = (
            df_cohort.groupby(["h3_r9", "city_id", "year_month", "type_unified"], dropna=False)
            .size()
            .reset_index(name="event_count")
        )
        parts.append(agg)
        elapsed = time.time() - t1
        print(
            f"  {c:4} raw={n0:>10,} in-window={n1:>10,} in-cohort-cells={n2:>10,} "
            f"agg-rows={len(agg):>9,}  {elapsed:.1f}s",
            flush=True,
        )

    print(f"[D2] concatenating + writing...", flush=True)
    out = pd.concat(parts, ignore_index=True)
    out["event_count"] = out["event_count"].astype("int32")
    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_PARQUET, index=False)
    sz = OUT_PARQUET.stat().st_size
    print(f"\n[D2] wrote {OUT_PARQUET} ({sz/1024/1024:.2f} MB, {len(out):,} rows)", flush=True)

    # ── Per-city totals + drop diagnostics ──
    print(f"\n[D2] per-city totals:")
    print(f"{'city':4} {'raw':>10} {'in-window':>10} {'in-cohort':>10} {'win-drop':>9} {'cell-drop':>10}")
    sum_raw = sum_win = sum_coh = 0
    for c in COHORT:
        r, w, k = raw_totals[c], in_window_totals[c], in_cohort_totals[c]
        win_drop_pct = (r - w) / r * 100 if r else 0
        cell_drop_pct = (w - k) / w * 100 if w else 0
        print(f"  {c:4} {r:>10,} {w:>10,} {k:>10,}  {win_drop_pct:>7.2f}%  {cell_drop_pct:>8.2f}%")
        sum_raw += r; sum_win += w; sum_coh += k
    print(f"  {'SUM':4} {sum_raw:>10,} {sum_win:>10,} {sum_coh:>10,}")

    print(f"\n[D2] sum of event_count in parquet: {int(out['event_count'].sum()):,}", flush=True)
    print(f"[D2] elapsed: {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
