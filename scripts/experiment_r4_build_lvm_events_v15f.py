import os
#!/usr/bin/env python3
"""Experiment R4 D3 prep — build LVMPD events_v15f.parquet.

Reads data/us/lvm/events.parquet (R4 D1 output, unified-schema events)
and produces data/us/lvm/events_v15f.parquet in the v15f-expected schema:
  h3_cell   string
  timestamp datetime64[ns, UTC]
  type      string  (unified slug)
  split     string  (train / val / test)

**Window adaptation for LVMPD.** LVMPD's Reported NIBRS Crimes dataset
(Weekly_Public_Crimes/FeatureServer/0) only publishes data from
2025-01-01 onward (verified empirically — ReportedOn < 2025-01-01 returns
0 rows). The cohort's 36-month canonical window (2023-05..2026-05)
therefore does not match LVMPD's data availability.

R4 design choice: use LVMPD's 16-month window (2025-01..2026-04). The
v15f train/val/test split is adapted from the cohort E3.b (18/6/12) to
LVMPD's shorter window with a 12/2/2 ratio:

  train (12 mo): 2025-01..2025-12  — bins 0-11
  val   ( 2 mo): 2026-01..2026-02  — bins 12-13 (LightGBM early-stopping)
  test  ( 2 mo): 2026-03..2026-04  — bins 14-15

This adaptation is documented in §7.6 of the R4 report. The cohort's
year-3 12-month test window (2025-05..2026-04) is preserved for R4.c
cross-cohort transfer evaluation (separate file).
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
SRC = ROOT / "data/us/lvm/events.parquet"
OUT = ROOT / "data/us/lvm/events_v15f.parquet"

WINDOW_START = pd.Timestamp("2025-01-01", tz="UTC")
WINDOW_END = pd.Timestamp("2026-05-01", tz="UTC")

VAL_BUCKETS = {202601, 202602}  # 2-month early-stopping val
TEST_BUCKETS = {202603, 202604}  # 2-month held-out test

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4_events_v15f")


def assign_split(ts: pd.Series) -> pd.Series:
    year_bucket = ts.dt.year * 100 + ts.dt.month
    s = pd.Series("train", index=ts.index)
    s[year_bucket.isin(VAL_BUCKETS)] = "val"
    s[year_bucket.isin(TEST_BUCKETS)] = "test"
    return s


def main():
    df = pd.read_parquet(SRC)
    log.info("loaded %d rows from %s", len(df), SRC.name)
    df = df[(df["occurred_at"] >= WINDOW_START) & (df["occurred_at"] < WINDOW_END)].copy()
    log.info("rows in canonical window: %d", len(df))

    out = pd.DataFrame({
        "h3_cell": df["h3_r9"].astype("string"),
        "timestamp": pd.to_datetime(df["occurred_at"], utc=True),
        "type": df["type_unified"].astype("string"),
    })
    out["split"] = assign_split(out["timestamp"])
    log.info("split counts: %s", out["split"].value_counts().to_dict())
    log.info("type counts: %s", out["type"].value_counts().to_dict())

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT, index=False)
    log.info("wrote %d rows to %s", len(out), OUT)


if __name__ == "__main__":
    main()
