import os
#!/usr/bin/env python3
"""Phase 5.1 — US-cohort adapter for v15f_ensemble.

Loads
`${RHYO_V15F_SRC}` (the canonical UK-paper v15f ensemble script; set via env)
as a module, applies 4 mechanical adaptations (additive, non-invasive
to UK runs), and invokes process_city() for the requested US cohort
city + seed.

Adaptations:
  1. CITIES registry extension (12 US cities).
  2. Kontur lookup bypass: read features_modeling_ready.parquet instead
     of querying PostgreSQL.
  3. Taxonomy resolution: `us_native_type` source (type column is
     already correct; pass through).
  4. Split strategy: `e3b_interleaved` — UK interleaved year-3 split
     applied to the canonical US window [2023-05, 2026-05) UTC.
  5. Features join: extend BASELINE_FEATURE_COLS with the 5 fairness
     axes + adi_suppressed (+ population_log) from features_modeling_ready.parquet.

Usage:
    python3 run_v15f_us.py --city BOS --seed 1 \
        --out-dir ${RHYO_REPO_ROOT}/outputs/phase51_smoke_test_run/v15f_runs
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


# ── Module loader ────────────────────────────────────────────────────────────
V15F_SRC = Path(os.environ.get("RHYO_V15F_SRC", str(Path(__file__).resolve().parents[2] / "phase2_wave2_per_city_lgb_v15f_ensemble.py")))
US_PAPER_ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
FEATURES_PATH = US_PAPER_ROOT / "data/us/r9_cells/features_modeling_ready.parquet"
US_DATA_DIR = US_PAPER_ROOT / "data/us"

US_CITIES = ["bos", "sea", "min", "den", "chi", "dc", "sfo", "phi", "det", "nyc", "dal", "san"]

# Canonical US window (Phase 3.5 D-5).
WINDOW_START_YEAR_MONTH = 202305  # year*100 + month
WINDOW_LEN_MONTHS = 36

# E3.b: test=year 3 (months 25-36 dense = bins 24-35);
#       val=Q4 of yrs 1+2 = bins {5,6,7, 17,18,19};
#       train=everything else (bins 0-4, 8-16, 20-23) = 18 bins.
# Bin offsets are computed deterministically from year_bucket so the
# strategy is robust to leading partial bins / trailing missing months.

US_E3B_VAL_BUCKETS = {202310, 202311, 202312, 202410, 202411, 202412}
US_E3B_TEST_BUCKETS = {
    202505, 202506, 202507, 202508, 202509, 202510,
    202511, 202512, 202601, 202602, 202603, 202604,
}


def _load_v15f():
    spec = importlib.util.spec_from_file_location("v15f", str(V15F_SRC))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── Adaptation 2 (Kontur bypass): read pre-computed per-cell features ──────
def _make_features_lookup() -> pd.DataFrame:
    """Load + cache the modeling features table once, keyed by h3_cell."""
    feats = pd.read_parquet(FEATURES_PATH)
    feats = feats.rename(columns={"h3_r9": "h3_cell"})
    # Compute log-pop (v15f init_score expects log_pop_kontur)
    feats["log_pop_kontur"] = np.log(np.maximum(feats["population"].astype(float), 1.0))
    feats["adi_suppressed_int"] = feats["adi_suppressed"].astype(np.int8)
    return feats


_FEATURES_CACHE: pd.DataFrame | None = None


def _us_compute_kontur_pop_per_cell(cells):
    """Replacement for v15f.compute_kontur_pop_per_cell.

    The original queries `rhyo.kontur_r8` over PostgreSQL; the US workflow
    pre-computed per-r9 population in features_modeling_ready.parquet at
    Phase 3.5/4.2. Returns a 2-col DataFrame with h3_cell + log_pop_kontur.
    """
    global _FEATURES_CACHE
    if _FEATURES_CACHE is None:
        _FEATURES_CACHE = _make_features_lookup()
    cells_df = pd.DataFrame({"h3_cell": list(cells)})
    merged = cells_df.merge(_FEATURES_CACHE[["h3_cell", "log_pop_kontur"]], on="h3_cell", how="left")
    merged["log_pop_kontur"] = merged["log_pop_kontur"].fillna(0.0)
    return merged[["h3_cell", "log_pop_kontur"]]


# ── Adaptation 3 (taxonomy): us_native_type passthrough ────────────────────
def _make_taxonomy_patch(orig_resolve):
    def patched(df, city, data_dir):
        # Read source from the (possibly patched) CITIES dict
        src = _v15f_mod.CITIES[city]["taxonomy_source"]
        if src == "us_native_type":
            df = df.copy()
            df["type"] = df["type"]  # already populated; ensure column exists
            n_null = df["type"].isna().sum()
            if n_null:
                df = df[df["type"].notna()].copy()
            return df
        return orig_resolve(df, city, data_dir)
    return patched


# ── Adaptation 4 (split): e3b_interleaved strategy ─────────────────────────
def _bin_to_year_bucket_canonical(bin_i: int) -> int:
    """Map dense bin index → year*100+month, assuming canonical US window
    (start = 2023-05, no middle-bin drops). Robust to trailing partial-bin
    exclusion.
    """
    total_months = (2023 * 12 + 5) + bin_i - 1  # 0-indexed from May 2023
    year = total_months // 12
    month = total_months % 12 + 1
    return year * 100 + month


def _make_split_patch(orig_split):
    def patched(max_bin, strategy=None):
        if strategy is None:
            strategy = _v15f_mod.DEFAULT_SPLIT_STRATEGY
        if strategy != "e3b_interleaved":
            return orig_split(max_bin, strategy)
        # E3.b uses calendar-month buckets, not bin offsets.
        # Prefer an explicit bin_to_bucket map (populated by add_temporal_bins
        # patch) since partial-bin exclusion may drop arbitrary bins.
        # Fall back to the canonical-window formula if map is unavailable.
        n_bins = max_bin + 1
        bin_to_bucket = _v15f_mod.__dict__.get("_us_bin_to_bucket", None)
        if bin_to_bucket is None:
            bin_to_bucket = {b: _bin_to_year_bucket_canonical(b) for b in range(n_bins)}
        val_bins = sorted(b for b, bucket in bin_to_bucket.items() if bucket in US_E3B_VAL_BUCKETS)
        test_bins = sorted(b for b, bucket in bin_to_bucket.items() if bucket in US_E3B_TEST_BUCKETS)
        train_bins = [b for b in range(n_bins) if b not in val_bins and b not in test_bins]
        if not train_bins or not val_bins or not test_bins:
            raise ValueError(
                f"e3b_interleaved produced empty split: train={len(train_bins)} val={len(val_bins)} test={len(test_bins)} from {n_bins} bins"
            )
        return {
            "strategy": "e3b_interleaved",
            "train_bins": train_bins,
            "val_bins": val_bins,
            "test_bins": test_bins,
            "n_train": len(train_bins),
            "n_val": len(val_bins),
            "n_test": len(test_bins),
            "description": (
                f"e3b_interleaved: train={len(train_bins)} bins (yrs 1+2 ex-Q4), "
                f"val={len(val_bins)} bins (Q4 yrs 1+2), test={len(test_bins)} bins (yr 3, partial OK)"
            ),
        }
    return patched


def _make_add_temporal_bins_patch(orig_add):
    def patched(df, granularity=None):
        if granularity is None:
            granularity = _v15f_mod.GRANULARITY
        out = orig_add(df, granularity=granularity)
        if "year_bucket" in out.columns and "time_bin" in out.columns:
            mapping = (
                out.drop_duplicates("time_bin")[["time_bin", "year_bucket"]]
                .set_index("time_bin")["year_bucket"]
                .to_dict()
            )
            _v15f_mod._us_bin_to_bucket = mapping
        return out
    return patched


def _make_detect_partial_bins_patch(orig_fn):
    def patched(df, min_days_in_bin=28, enable=True):
        result = orig_fn(df, min_days_in_bin=min_days_in_bin, enable=enable)
        df_after = result[0] if isinstance(result, tuple) else result
        # After potential bin-drop + future re-densify, refresh the map.
        if isinstance(df_after, _v15f_mod.pd.DataFrame) and "year_bucket" in df_after.columns and "time_bin" in df_after.columns:
            mapping = (
                df_after.drop_duplicates("time_bin")[["time_bin", "year_bucket"]]
                .set_index("time_bin")["year_bucket"]
                .to_dict()
            )
            _v15f_mod._us_bin_to_bucket = mapping
        return result
    return patched


# ── Adaptation 5 (features): build_features extension ──────────────────────
def _make_build_features_patch(orig_build):
    def patched(df_grid):
        # 1) Call original (which calls our patched compute_kontur_pop_per_cell + lag/neighbor compute)
        out = orig_build(df_grid)
        # 2) Merge the additional US covariates from features_modeling_ready
        global _FEATURES_CACHE
        if _FEATURES_CACHE is None:
            _FEATURES_CACHE = _make_features_lookup()
        cov_cols = [
            "h3_cell",
            "pct_nh_black", "pct_hispanic", "pct_nh_asian",
            "adi_natrank", "median_hh_income",
            "adi_suppressed_int",
        ]
        out = out.merge(_FEATURES_CACHE[cov_cols], on="h3_cell", how="left")
        # Fill any unmerged cells with sentinel (shouldn't happen; cohort cell set agrees)
        for col in cov_cols[1:]:
            if col == "adi_suppressed_int":
                out[col] = out[col].fillna(0).astype(np.int8)
            else:
                out[col] = out[col].fillna(0.0)
        # Build bin → year_bucket map for the e3b split strategy
        # (bins are densified per call; map captures the current densification.)
        if "year_bucket" in out.columns:
            bin_to_bucket = (
                out.drop_duplicates("time_bin")[["time_bin", "year_bucket"]]
                .set_index("time_bin")["year_bucket"]
                .to_dict()
            )
            _v15f_mod._us_bin_to_bucket = bin_to_bucket
        return out
    return patched


# Features the US adaptation *adds* on top of the 14-col v15f baseline.
US_EXTRA_FEATURES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian",
                     "adi_natrank", "median_hh_income", "adi_suppressed_int"]


# ── Setup ────────────────────────────────────────────────────────────────
def apply_us_adaptations(exclude_features: list[str] | None = None):
    """Apply the 5 adaptations to the loaded v15f module. Idempotent.

    `exclude_features`: feature columns to withhold *from training* (NOT
    appended to BASELINE_FEATURE_COLS). They are still merged into the
    features_long grid so a downstream fairness audit can regress residuals
    against them. Used by Experiment E2 (NULL model) to drop the 5 fairness
    axes + adi_suppressed_int. Default (None / empty) reproduces the exact
    canonical Phase 5.1/5.2 behaviour.
    """
    global _v15f_mod
    exclude = set(exclude_features or [])
    if getattr(_v15f_mod, "_us_adaptations_applied", False):
        return _v15f_mod

    # (1) CITIES extension
    for c in US_CITIES:
        _v15f_mod.CITIES[c] = {
            "events_path": f"{c}/events_v15f.parquet",
            "expected_h3_res": 9,
            "taxonomy_source": "us_native_type",
        }
        _v15f_mod.CITY_TYPE_DROPS.setdefault(c, {})

    # (2) Kontur bypass
    _v15f_mod.compute_kontur_pop_per_cell = _us_compute_kontur_pop_per_cell

    # (3) Taxonomy
    orig_resolve = _v15f_mod.resolve_taxonomy
    _v15f_mod.resolve_taxonomy = _make_taxonomy_patch(orig_resolve)

    # (4) Split strategy
    _v15f_mod.SPLIT_STRATEGIES = list(_v15f_mod.SPLIT_STRATEGIES) + ["e3b_interleaved"]
    orig_split = _v15f_mod.compute_split_indices
    _v15f_mod.compute_split_indices = _make_split_patch(orig_split)
    # Capture bin → year_bucket map after partial-bin exclusion / re-densification
    orig_add_tb = _v15f_mod.add_temporal_bins
    _v15f_mod.add_temporal_bins = _make_add_temporal_bins_patch(orig_add_tb)
    orig_detect = _v15f_mod.detect_and_exclude_partial_bins
    _v15f_mod.detect_and_exclude_partial_bins = _make_detect_partial_bins_patch(orig_detect)

    # (5) Features extension
    orig_build = _v15f_mod.build_features
    _v15f_mod.build_features = _make_build_features_patch(orig_build)
    # Append the 6 new modeling features to BASELINE_FEATURE_COLS, skipping
    # any in `exclude` (those stay in the grid for auditing but are not trained).
    trained_extra = [c for c in US_EXTRA_FEATURES if c not in exclude]
    for col in trained_extra:
        if col not in _v15f_mod.BASELINE_FEATURE_COLS:
            _v15f_mod.BASELINE_FEATURE_COLS.append(col)
    _v15f_mod._us_excluded_features = sorted(exclude)
    _v15f_mod._us_trained_extra = trained_extra

    _v15f_mod._us_adaptations_applied = True
    return _v15f_mod


# ── Main ────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--city", required=True, choices=US_CITIES)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--min-events", type=int, default=10_000)
    parser.add_argument("--split-strategy", default="e3b_interleaved",
                        choices=["fractional", "year_aligned", "paired_season", "e3b_interleaved"])
    parser.add_argument("--loss-objective", default="poisson")
    parser.add_argument("--data-dir", type=Path, default=US_DATA_DIR,
                        help="root for {city}/events_v15f.parquet")
    parser.add_argument("--exclude-features", default="",
                        help="comma-separated feature columns to withhold from "
                             "training (still merged for auditing). E2 NULL uses "
                             "pct_nh_black,pct_hispanic,pct_nh_asian,adi_natrank,"
                             "median_hh_income,adi_suppressed_int")
    args = parser.parse_args()

    exclude = [c.strip() for c in args.exclude_features.split(",") if c.strip()]
    # Apply adaptations BEFORE invoking process_city
    apply_us_adaptations(exclude_features=exclude)
    if exclude:
        print(f"[E2 NULL] excluding from training: {exclude}")
        print(f"[E2 NULL] BASELINE_FEATURE_COLS now {len(_v15f_mod.BASELINE_FEATURE_COLS)} cols: "
              f"{_v15f_mod.BASELINE_FEATURE_COLS}")

    out_dir = args.out_dir / f"seed_{args.seed}"
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = datetime.now()
    result = _v15f_mod.process_city(
        city=args.city,
        data_dir=args.data_dir,
        out_dir=out_dir,
        min_events=args.min_events,
        decay_lambda=0.0,
        partial_bin_exclusion=True,
        split_strategy=args.split_strategy,
        loss_objective=args.loss_objective,
        tweedie_power=1.5,
        winsorize_threshold=100.0,
        lr_overrides={},
        nb_alpha=0.5,
        global_lr=None,
        type_drops={},
        seed=args.seed,
    )

    elapsed = (datetime.now() - t0).total_seconds()
    print(f"\nDONE: {args.city} seed={args.seed} elapsed {elapsed:.1f}s")
    print(f"output: {out_dir}/{args.city}/")


# v15f module is loaded once at import time so monkey-patches stick.
_v15f_mod = _load_v15f()

if __name__ == "__main__":
    main()
