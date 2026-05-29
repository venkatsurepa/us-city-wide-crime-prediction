import os
"""Phase 4.2 D2 — per-city events_v15f.parquet (12 files).

Source: data/us/{city}/events.parquet (Phase 1/2 unified ingestion).
Output: data/us/{city}/events_v15f.parquet (one per city), v15f-compatible
schema:
  - h3_cell      (string)  renamed from h3_r9
  - timestamp    (UTC ts)  renamed from occurred_at
  - type         (string)  renamed from type_unified
  - split        (string)  E3.b assignment: 'train' | 'val' | 'test'

Window: 2023-05-01 (inclusive) → 2026-05-01 (exclusive) UTC, 36 months.

E3.b split (UK interleaved year-3 convention):
  Year 1 = [2023-05, 2024-05); Year 2 = [2024-05, 2025-05); Year 3 = [2025-05, 2026-05).
  test = year 3 (12 months)
  val  = Q4 of years 1+2 (Oct/Nov/Dec 2023 + Oct/Nov/Dec 2024 = 6 months)
  train = year 1 ex-Q4 + year 2 ex-Q4 (18 months)
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]
WINDOW_START = pd.Timestamp("2023-05-01", tz="UTC")
WINDOW_END = pd.Timestamp("2026-05-01", tz="UTC")
OUT_JSON = ROOT / "outputs/phase42_events_split_summary.json"

# Year boundaries
Y1_START = pd.Timestamp("2023-05-01", tz="UTC")
Y2_START = pd.Timestamp("2024-05-01", tz="UTC")
Y3_START = pd.Timestamp("2025-05-01", tz="UTC")
Y3_END = pd.Timestamp("2026-05-01", tz="UTC")

# Q4 boundaries (calendar Q4: Oct/Nov/Dec)
Y1_Q4_START = pd.Timestamp("2023-10-01", tz="UTC")
Y1_Q4_END = pd.Timestamp("2024-01-01", tz="UTC")
Y2_Q4_START = pd.Timestamp("2024-10-01", tz="UTC")
Y2_Q4_END = pd.Timestamp("2025-01-01", tz="UTC")


def assign_split(ts: pd.Series) -> pd.Series:
    # Default to None; will fill with train/val/test
    split = pd.Series("train", index=ts.index, dtype="object")
    # test = year 3
    test_mask = (ts >= Y3_START) & (ts < Y3_END)
    split.loc[test_mask] = "test"
    # val = Q4 of yr 1 + Q4 of yr 2 (only consider events in years 1+2 here)
    val_mask = (
        ((ts >= Y1_Q4_START) & (ts < Y1_Q4_END))
        | ((ts >= Y2_Q4_START) & (ts < Y2_Q4_END))
    )
    split.loc[val_mask] = "val"
    return split


def main():
    t0 = time.time()
    print(f"[D2] window: [{WINDOW_START.date()}, {WINDOW_END.date()}) UTC, 36 months")
    print(f"[D2] E3.b: test=yr3 [{Y3_START.date()}, {Y3_END.date()}); "
          f"val=Q4 yr1+2 (Oct-Dec 2023, Oct-Dec 2024); train=rest of yrs 1+2")

    per_city_stats = {}
    cohort_total_raw = 0
    cohort_total_kept = 0
    cohort_split_counts = {"train": 0, "val": 0, "test": 0}

    for c in COHORT:
        src = ROOT / "data/us" / c.lower() / "events.parquet"
        out = ROOT / "data/us" / c.lower() / "events_v15f.parquet"
        t_city = time.time()
        df = pd.read_parquet(src, columns=["h3_r9", "occurred_at", "type_unified"])
        n_raw = len(df)
        cohort_total_raw += n_raw

        # Window filter
        in_window = (df["occurred_at"] >= WINDOW_START) & (df["occurred_at"] < WINDOW_END)
        df = df[in_window].copy()
        n_kept = len(df)
        cohort_total_kept += n_kept

        # Rename to v15f-compatible schema
        df = df.rename(columns={
            "h3_r9": "h3_cell",
            "occurred_at": "timestamp",
            "type_unified": "type",
        })

        # Assign split per E3.b
        df["split"] = assign_split(df["timestamp"])
        split_counts = df["split"].value_counts().to_dict()
        for k in ("train", "val", "test"):
            cohort_split_counts[k] += split_counts.get(k, 0)

        # Duplicate-check (per operator's validation request)
        n_dups = df.duplicated(subset=["h3_cell", "timestamp", "type"]).sum()

        # Reorder columns canonically
        df = df[["h3_cell", "timestamp", "type", "split"]]
        df.to_parquet(out, index=False)
        sz = out.stat().st_size

        per_city_stats[c] = {
            "raw": int(n_raw),
            "kept_in_window": int(n_kept),
            "train": int(split_counts.get("train", 0)),
            "val": int(split_counts.get("val", 0)),
            "test": int(split_counts.get("test", 0)),
            "dup_triples": int(n_dups),
            "size_bytes": int(sz),
        }
        print(
            f"  {c:4} raw={n_raw:>10,} kept={n_kept:>10,} "
            f"train={split_counts.get('train', 0):>10,} "
            f"val={split_counts.get('val', 0):>9,} "
            f"test={split_counts.get('test', 0):>10,} "
            f"dups={n_dups}  ({time.time()-t_city:.1f}s, {sz/1024:.1f} KB)"
        )

    # Cross-check vs Phase 4.1 preview (train~2.0M, val~669K, test~1.19M)
    expected_train, expected_val, expected_test = 2_005_156, 668_816, 1_190_796
    print()
    print("Cohort totals:")
    print(f"  raw cross-city:   {cohort_total_raw:,}")
    print(f"  kept-in-window:   {cohort_total_kept:,}")
    print(f"  train: {cohort_split_counts['train']:>10,}  (Phase 4.1 preview {expected_train:,}, delta {cohort_split_counts['train']-expected_train:+,})")
    print(f"  val:   {cohort_split_counts['val']:>10,}  (Phase 4.1 preview {expected_val:,}, delta {cohort_split_counts['val']-expected_val:+,})")
    print(f"  test:  {cohort_split_counts['test']:>10,}  (Phase 4.1 preview {expected_test:,}, delta {cohort_split_counts['test']-expected_test:+,})")
    sum_split = sum(cohort_split_counts.values())
    print(f"  sum:   {sum_split:,}")

    # Stop-condition #3 check
    for k, expected in [("train", expected_train), ("val", expected_val), ("test", expected_test)]:
        actual = cohort_split_counts[k]
        pct = abs(actual - expected) / expected * 100
        if pct > 10:
            print(f"  ⚠ STOP-CONDITION #3: {k} delta {pct:.2f}% > 10%")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(
        json.dumps(
            {
                "window": [str(WINDOW_START), str(WINDOW_END)],
                "split_definition": {
                    "train": f"[{Y1_START.date()}, {Y2_START.date()}) ∪ [{Y2_START.date()}, {Y3_START.date()}), minus Q4 of each year",
                    "val": f"Q4 of yr 1 [{Y1_Q4_START.date()}, {Y1_Q4_END.date()}) ∪ Q4 of yr 2 [{Y2_Q4_START.date()}, {Y2_Q4_END.date()})",
                    "test": f"[{Y3_START.date()}, {Y3_END.date()})",
                },
                "per_city": per_city_stats,
                "cohort_totals": {
                    "raw_cross_city": int(cohort_total_raw),
                    "kept_in_window": int(cohort_total_kept),
                    "train": int(cohort_split_counts["train"]),
                    "val": int(cohort_split_counts["val"]),
                    "test": int(cohort_split_counts["test"]),
                },
                "phase41_preview": {"train": expected_train, "val": expected_val, "test": expected_test},
                "elapsed_s": round(time.time() - t0, 2),
            },
            indent=2,
        )
    )
    print(f"\nwrote {OUT_JSON}")
    print(f"elapsed: {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
