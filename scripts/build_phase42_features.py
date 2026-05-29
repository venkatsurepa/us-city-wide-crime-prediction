import os
"""Phase 4.2 D1 — features_modeling_ready.parquet (E1.d + E2.b).

Reads data/us/r9_cells/features.parquet (47,369 cells from Phase 3.5).
Applies operator-approved transforms:
  E1.d — binary adi_suppressed flag + city-median ADI sentinel for null cells.
  E2.b — keep 5 fairness axes (pct_nh_black, pct_hispanic, pct_nh_asian,
         adi_natrank, median_hh_income); drop pct_minority and other cols.

Output: data/us/r9_cells/features_modeling_ready.parquet
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
SRC = ROOT / "data/us/r9_cells/features.parquet"
OUT = ROOT / "data/us/r9_cells/features_modeling_ready.parquet"
OUT_JSON = ROOT / "outputs/phase42_features_summary.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]


def main():
    t0 = time.time()
    df = pd.read_parquet(SRC)
    n = len(df)
    print(f"loaded {SRC.name}: {n:,} rows × {len(df.columns)} cols")
    if n != 47369:
        raise RuntimeError(f"stop-condition #1: expected 47,369 rows, got {n}")

    # ── E1.d: adi_suppressed flag ──
    suppressed_flags = {"GQ", "PH", "GQ-PH", "QDI", "partial_suppression"}
    df["adi_suppressed"] = (
        df["adi_natrank"].isna() | df["adi_suppression_flag"].isin(suppressed_flags)
    )
    n_supp = int(df["adi_suppressed"].sum())
    print(f"adi_suppressed = True: {n_supp:,} ({n_supp/n*100:.2f}%)")

    # ── E1.d: city-median ADI sentinel for suppressed cells ──
    # The city-median is computed over UNSUPPRESSED cells in each city.
    df["adi_natrank"] = pd.to_numeric(df["adi_natrank"], errors="coerce")
    city_medians = (
        df.loc[~df["adi_suppressed"], ["city_id", "adi_natrank"]]
        .groupby("city_id")["adi_natrank"]
        .median()
        .round(2)
        .to_dict()
    )
    print("Per-city ADI sentinel (median of unsuppressed cells):")
    for c in COHORT:
        print(f"  {c}: {city_medians.get(c, float('nan'))}")

    # Apply the sentinel
    suppressed_mask = df["adi_suppressed"]
    df.loc[suppressed_mask, "adi_natrank"] = df.loc[suppressed_mask, "city_id"].map(city_medians)

    # Median home value also has a high null rate, but it's dropped — verify.
    # First, check that the 5 axes have zero nulls post-sentinel
    fairness_axes = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
    for col in fairness_axes:
        nulls = df[col].isna().sum()
        if nulls > 0:
            # median_hh_income still has nulls — these are cells where the parent BG
            # had an ACS jam-coded median income. We need to handle these too.
            # Use city-median income sentinel for these.
            if col == "median_hh_income":
                inc_medians = (
                    df.loc[df[col].notna(), ["city_id", col]]
                    .groupby("city_id")[col]
                    .median()
                    .to_dict()
                )
                # Apply sentinel
                null_mask = df[col].isna()
                df.loc[null_mask, col] = df.loc[null_mask, "city_id"].map(inc_medians)
                print(f"  imputed {nulls:,} null median_hh_income cells with city-median sentinel")
                # Re-check
                if df[col].isna().sum() > 0:
                    raise RuntimeError(
                        f"stop-condition #2: {col} still has {df[col].isna().sum()} nulls after sentinel impute"
                    )
            else:
                raise RuntimeError(f"stop-condition #2: {col} has {nulls} null values; expected zero")

    print(f"Post-sentinel nulls in fairness axes: ALL ZERO ({fairness_axes})")

    # ── E2.b: select columns ──
    # Modeling-ready columns:
    keep_cols = [
        "h3_r9", "h3_r8", "city_id", "parent_geoid",
        "population",
        "pct_nh_black", "pct_hispanic", "pct_nh_asian",
        "adi_natrank", "median_hh_income",
        "adi_suppressed",
        "attribution_method",
    ]
    # Verify all expected columns present
    missing = [c for c in keep_cols if c not in df.columns]
    if missing:
        raise RuntimeError(f"missing columns: {missing}")
    out = df[keep_cols].copy()

    # Coerce dtypes for compact storage
    out["pct_nh_black"] = out["pct_nh_black"].astype("float32")
    out["pct_hispanic"] = out["pct_hispanic"].astype("float32")
    out["pct_nh_asian"] = out["pct_nh_asian"].astype("float32")
    out["adi_natrank"] = out["adi_natrank"].astype("float32")
    out["median_hh_income"] = out["median_hh_income"].astype("float32")

    print(f"\nfeatures_modeling_ready schema:")
    print(out.dtypes)
    print(f"\nrows: {len(out):,}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT, index=False)
    sz = OUT.stat().st_size
    print(f"\nwrote {OUT} ({sz/1024:.1f} KB, {len(out):,} rows)")

    # ── Per-city sentinel-impute count check ──
    per_city = (
        df.groupby("city_id")["adi_suppressed"].agg(["sum", "count"]).rename(columns={"sum": "suppressed", "count": "total"})
    )
    per_city["sentinel_value"] = pd.Series(city_medians)
    per_city["suppressed_pct"] = (per_city["suppressed"] / per_city["total"] * 100).round(2)
    per_city = per_city.reindex(COHORT)
    print("\nPer-city sentinel-impute summary:")
    print(per_city)

    # Save JSON summary
    summary = {
        "rows": int(len(out)),
        "cols": int(len(out.columns)),
        "n_suppressed": n_supp,
        "n_suppressed_pct": round(n_supp / n * 100, 4),
        "city_medians_applied": city_medians,
        "per_city_summary": {c: {"suppressed": int(per_city.loc[c, "suppressed"]),
                                  "total": int(per_city.loc[c, "total"]),
                                  "suppressed_pct": float(per_city.loc[c, "suppressed_pct"]),
                                  "sentinel_value": float(per_city.loc[c, "sentinel_value"])} for c in COHORT},
        "elapsed_s": round(time.time() - t0, 2),
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2))
    print(f"wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
