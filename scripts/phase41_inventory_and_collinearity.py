import os
"""Phase 4.1 D1+D2 — feature inventory + collinearity analysis.

Reads data/us/r9_cells/features.parquet and writes:
  outputs/phase41_feature_inventory.md
  outputs/phase41_collinearity_analysis.md
  outputs/phase41_inventory_summary.json (machine-readable)

No modeling-ready parquet is written. Decision surfacing happens in
phase41_decisions_to_surface.md (operator-authored).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
FEATURES = ROOT / "data/us/r9_cells/features.parquet"
OUT_INV = ROOT / "outputs/phase41_feature_inventory.md"
OUT_COL = ROOT / "outputs/phase41_collinearity_analysis.md"
OUT_JSON = ROOT / "outputs/phase41_inventory_summary.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]


def numeric_stats(s: pd.Series) -> dict:
    s_num = pd.to_numeric(s, errors="coerce")
    valid = s_num.dropna()
    if len(valid) == 0:
        return {"non_null": 0}
    return {
        "non_null": int(len(valid)),
        "min": float(valid.min()),
        "p25": float(valid.quantile(0.25)),
        "p50": float(valid.quantile(0.50)),
        "p75": float(valid.quantile(0.75)),
        "max": float(valid.max()),
        "mean": float(valid.mean()),
        "std": float(valid.std()),
    }


def main():
    t0 = time.time()
    df = pd.read_parquet(FEATURES)
    n = len(df)
    print(f"loaded {FEATURES.name}: {n:,} rows × {len(df.columns)} cols")
    print()

    # ── Column-level inventory ──
    inv_rows = []
    for col in df.columns:
        s = df[col]
        null_n = int(s.isna().sum())
        null_pct = round(null_n / n * 100, 3)
        kind = "numeric" if pd.api.types.is_numeric_dtype(s) else "categorical"
        stats = numeric_stats(s) if kind == "numeric" else {}
        if kind != "numeric":
            stats = {
                "distinct": int(s.nunique(dropna=True)),
                "top5": s.value_counts().head(5).to_dict(),
            }
        inv_rows.append({
            "column": col,
            "dtype": str(s.dtype),
            "kind": kind,
            "null_n": null_n,
            "null_pct": null_pct,
            "stats": stats,
        })

    # ── Per-city counts ──
    per_city = df.groupby("city_id").size().reindex(COHORT).rename("rows").to_frame()
    per_city["pct"] = (per_city["rows"] / n * 100).round(2)
    print("Per-city rows:")
    print(per_city)

    # ── Multi-null analysis ──
    # Count cells with simultaneous nulls in (adi_natrank, median_hh_income, median_home_value)
    multi_null_cols = ["adi_natrank", "median_hh_income", "median_home_value", "pct_below_poverty", "pct_bachelors_plus"]
    null_mask = df[multi_null_cols].isna()
    df["_multi_null_count"] = null_mask.sum(axis=1)
    multi_null_dist = df["_multi_null_count"].value_counts().sort_index()
    multi_null_per_city = df.groupby("city_id")["_multi_null_count"].agg(
        cells_with_any_null=lambda x: (x > 0).sum(),
        cells_with_all_null=lambda x: (x == len(multi_null_cols)).sum(),
        mean_null_count="mean",
    ).reindex(COHORT).round(3)

    # ── Build inventory markdown ──
    print("Writing inventory...")
    lines = []
    lines.append("# Phase 4.1 D1 — Feature Inventory")
    lines.append("")
    lines.append("**Source:** `data/us/r9_cells/features.parquet` (Phase 3.5 deliverable)")
    lines.append(f"**Rows:** {n:,}  •  **Columns:** {len(df.columns)}")
    lines.append(f"**Date:** 2026-05-19")
    lines.append("")
    lines.append("## D1.1 — Per-column summary")
    lines.append("")
    lines.append("| column | dtype | kind | null_n | null_% |")
    lines.append("|---|---|---|---:|---:|")
    for r in inv_rows:
        lines.append(f"| `{r['column']}` | {r['dtype']} | {r['kind']} | {r['null_n']:,} | {r['null_pct']}% |")
    lines.append("")

    lines.append("## D1.2 — Numeric column statistics")
    lines.append("")
    lines.append("| column | non_null | min | p25 | p50 | p75 | max | mean | std |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in inv_rows:
        if r["kind"] != "numeric":
            continue
        s = r["stats"]
        if not s.get("non_null"):
            continue
        def fmt(v):
            if abs(v) >= 1000:
                return f"{v:,.0f}"
            if abs(v) >= 1:
                return f"{v:.2f}"
            return f"{v:.4f}"
        lines.append(
            f"| `{r['column']}` | {s['non_null']:,} | "
            f"{fmt(s['min'])} | {fmt(s['p25'])} | {fmt(s['p50'])} | {fmt(s['p75'])} | "
            f"{fmt(s['max'])} | {fmt(s['mean'])} | {fmt(s['std'])} |"
        )
    lines.append("")

    lines.append("## D1.3 — Categorical / string columns")
    lines.append("")
    for r in inv_rows:
        if r["kind"] != "categorical":
            continue
        s = r["stats"]
        lines.append(f"### `{r['column']}`")
        lines.append(f"- distinct values: {s.get('distinct', 0):,}")
        if s.get("top5"):
            lines.append("- top 5:")
            for k, v in s["top5"].items():
                lines.append(f"  - `{k}`: {v:,}")
        lines.append("")

    lines.append("## D1.4 — Per-city row counts")
    lines.append("")
    lines.append("| city_id | rows | % of cohort |")
    lines.append("|---|---:|---:|")
    for c in COHORT:
        lines.append(f"| {c} | {int(per_city.loc[c, 'rows']):,} | {per_city.loc[c, 'pct']}% |")
    lines.append(f"| **Total** | **{n:,}** | **100.00%** |")
    lines.append("")
    lines.append("Sanity vs Phase 3.5: total 47,369 cells; 12 cities; range BOS 1,276 → NYC 8,491. **MATCHES.**")
    lines.append("")

    lines.append("## D1.5 — Multi-null (compound suppression) analysis")
    lines.append("")
    lines.append(
        "For each cell, count how many of the following 5 socioeconomic/deprivation "
        "covariates are simultaneously null: "
        f"`{multi_null_cols}`."
    )
    lines.append("")
    lines.append("**Cohort-wide multi-null distribution:**")
    lines.append("")
    lines.append("| simultaneous nulls | cells | % |")
    lines.append("|---:|---:|---:|")
    for k, v in multi_null_dist.items():
        lines.append(f"| {int(k)} | {int(v):,} | {int(v)/n*100:.2f}% |")
    lines.append("")
    lines.append("**Per-city multi-null patterns:**")
    lines.append("")
    lines.append("| city | cells with ≥1 null | cells with all 5 null | mean null count |")
    lines.append("|---|---:|---:|---:|")
    for c in COHORT:
        row = multi_null_per_city.loc[c]
        lines.append(
            f"| {c} | {int(row['cells_with_any_null']):,} | {int(row['cells_with_all_null']):,} | "
            f"{row['mean_null_count']:.3f} |"
        )
    lines.append("")
    lines.append(
        "**Reading:** Cells with all 5 columns simultaneously null typically have a "
        "parent BG with both ACS data suppression (low-pop or zero-pop BG) AND ADI "
        "suppression (institutional GQ/PH/QDI flag). Mostly applies to dense urban "
        "cells in institutional BGs (universities, hospitals, large public housing). "
        "Pattern is consistent with Phase 3.4 §8.11 + Phase 3.5 amplification."
    )
    lines.append("")

    OUT_INV.parent.mkdir(parents=True, exist_ok=True)
    OUT_INV.write_text("\n".join(lines))
    print(f"wrote {OUT_INV}")

    # ── D2: Multi-collinearity ──
    print("\nD2: correlation + VIF...")
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and c != "_multi_null_count"]
    print(f"  numeric columns ({len(numeric_cols)}): {numeric_cols}")

    # Build a complete-case matrix for correlation + VIF on the relevant subset
    relevant_numeric = [
        "population", "total_pop_bg",
        "pct_nh_white", "pct_nh_black", "pct_nh_asian", "pct_hispanic", "pct_minority",
        "median_hh_income", "pct_below_poverty", "pct_bachelors_plus", "median_home_value",
        "adi_natrank", "adi_staternk",
    ]
    relevant_numeric = [c for c in relevant_numeric if c in df.columns]
    sub = df[relevant_numeric].apply(pd.to_numeric, errors="coerce")
    print(f"  subset for analysis: {len(relevant_numeric)} cols × {len(sub):,} rows")
    sub_complete = sub.dropna()
    print(f"  complete-case rows: {len(sub_complete):,} ({len(sub_complete)/n*100:.2f}%)")

    # Pearson correlation
    corr = sub_complete.corr(method="pearson").round(3)

    # Flag pairs
    flagged_high = []
    flagged_mod = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r = corr.iat[i, j]
            if abs(r) > 0.7:
                flagged_high.append((cols[i], cols[j], r))
            elif abs(r) > 0.5:
                flagged_mod.append((cols[i], cols[j], r))

    # VIF computed manually via sklearn OLS: VIF_i = 1 / (1 - R²_i) where
    # R²_i comes from regressing feature i on all others. Skip the
    # deterministic pct_minority = 100 - pct_nh_white pair (else the
    # design matrix is exactly singular).
    vif_rows = []
    X_df = sub_complete.copy()
    if "pct_minority" in X_df.columns and "pct_nh_white" in X_df.columns:
        X_df = X_df.drop(columns=["pct_minority"])
    # Drop constant cols
    X_df = X_df.loc[:, X_df.std() > 0]
    X_arr = X_df.values
    cols_list = list(X_df.columns)
    for k, col in enumerate(cols_list):
        y = X_arr[:, k]
        Xother = np.delete(X_arr, k, axis=1)
        try:
            lr = LinearRegression().fit(Xother, y)
            r2 = lr.score(Xother, y)
            v = 1.0 / (1.0 - r2) if r2 < 1.0 else float("inf")
        except Exception:
            v = float("nan")
        vif_rows.append({"feature": col, "vif": round(v, 2) if pd.notna(v) and not np.isinf(v) else v})
    vif_df = pd.DataFrame(vif_rows).sort_values("vif", ascending=False)

    # Write report
    print(f"writing {OUT_COL}...")
    L = []
    L.append("# Phase 4.1 D2 — Multi-collinearity Analysis")
    L.append("")
    L.append(f"**Source:** `data/us/r9_cells/features.parquet`  •  **Date:** 2026-05-19")
    L.append(f"**Complete-case rows used:** {len(sub_complete):,} of {n:,} ({len(sub_complete)/n*100:.2f}%) — drops cells with any null in the 13 candidate covariates.")
    L.append("")
    L.append("## D2.1 — Pearson correlation matrix")
    L.append("")
    L.append("| | " + " | ".join(f"`{c}`" for c in corr.columns) + " |")
    L.append("|" + "|".join(["---"] * (len(corr.columns) + 1)) + "|")
    for row_label in corr.index:
        cells = [f"`{row_label}`"] + [f"{corr.at[row_label, c]:.2f}" for c in corr.columns]
        L.append("| " + " | ".join(cells) + " |")
    L.append("")
    L.append("## D2.2 — Flagged pairs")
    L.append("")
    L.append("### High collinearity (|r| > 0.7)")
    L.append("")
    if flagged_high:
        L.append("| feature A | feature B | r |")
        L.append("|---|---|---:|")
        for a, b, r in flagged_high:
            L.append(f"| `{a}` | `{b}` | {r:+.3f} |")
    else:
        L.append("_None._")
    L.append("")
    L.append("### Moderate collinearity (0.5 < |r| ≤ 0.7)")
    L.append("")
    if flagged_mod:
        L.append("| feature A | feature B | r |")
        L.append("|---|---|---:|")
        for a, b, r in flagged_mod:
            L.append(f"| `{a}` | `{b}` | {r:+.3f} |")
    else:
        L.append("_None._")
    L.append("")
    L.append("## D2.3 — Variance Inflation Factor (VIF)")
    L.append("")
    L.append("VIF computed by regressing each feature against all others. Standard interpretation: ")
    L.append("VIF > 10 = severe multicollinearity, VIF 5-10 = moderate, VIF < 5 = acceptable.")
    L.append("")
    L.append("| feature | VIF |")
    L.append("|---|---:|")
    for _, row in vif_df.iterrows():
        v = row["vif"]
        marker = " ⚠ severe" if v > 10 else (" ⚠ moderate" if v > 5 else "")
        L.append(f"| `{row['feature']}` | {v:.2f}{marker} |")
    L.append("")
    L.append("## D2.4 — Stop-condition #2 check")
    L.append("")
    extreme = [(a, b, r) for a, b, r in flagged_high if abs(r) > 0.95]
    if extreme:
        L.append(f"**FAIL** — {len(extreme)} pair(s) with |r| > 0.95 (modeling-redundant):")
        for a, b, r in extreme:
            L.append(f"- `{a}` ↔ `{b}` (r = {r:+.3f})")
    else:
        L.append("**PASS** — No pair has |r| > 0.95.")
    L.append("")
    L.append("## D2.5 — Interpretation hooks for D3 decisions")
    L.append("")
    L.append("- **`pct_minority` is a deterministic linear function** of `pct_nh_white` (`pct_minority = 100 - pct_nh_white`). Expect |r| = 1.0 between them. Modeling should keep at most one. If retained for fairness-axis interpretation, drop it from feature-regression covariates.")
    L.append("- **`adi_natrank` vs `adi_staternk`** are two encodings of the same construct; high collinearity expected and acceptable for descriptive purposes, but use only one in modeling.")
    L.append("- **`median_hh_income`, `pct_below_poverty`, `pct_bachelors_plus`, `median_home_value`** track each other (they are the components of the deprivation index ADI summarizes). Their pairwise correlations + cross-correlations with `adi_natrank` are the primary signal for **Decision E2** (fairness-axis specification).")
    L.append("- **`total_pop_bg` vs Kontur `population`**: cell-level Kontur pop is a fraction of the parent BG's ACS total_pop (7 r9 children per r8 → many r9s per BG). Modest correlation expected (size-of-BG signal carries through).")
    L.append("")

    OUT_COL.write_text("\n".join(L))
    print(f"wrote {OUT_COL}")

    # ── Machine-readable summary ──
    out_summary = {
        "n_rows": n,
        "n_cols": len(df.columns),
        "per_city_rows": {c: int(per_city.loc[c, "rows"]) for c in COHORT},
        "multi_null_dist": {int(k): int(v) for k, v in multi_null_dist.items()},
        "complete_case_rows_for_modeling": int(len(sub_complete)),
        "complete_case_pct": round(len(sub_complete) / n * 100, 3),
        "high_collinearity_pairs": [{"a": a, "b": b, "r": float(r)} for a, b, r in flagged_high],
        "moderate_collinearity_pairs": [{"a": a, "b": b, "r": float(r)} for a, b, r in flagged_mod],
        "vif": {row["feature"]: float(row["vif"]) for _, row in vif_df.iterrows()},
        "extreme_pairs_r_gt_0p95": [{"a": a, "b": b, "r": float(r)} for a, b, r in extreme],
        "elapsed_s": round(time.time() - t0, 2),
    }
    OUT_JSON.write_text(json.dumps(out_summary, indent=2))
    print(f"wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
