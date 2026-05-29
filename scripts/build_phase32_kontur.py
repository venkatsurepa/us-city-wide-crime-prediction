import os
"""Phase 3.2 — Kontur Population r8 → r9 disaggregation (12 cohort cities).

D1: city bboxes from block_groups.parquet (1km buffer)
D2: clip Kontur r8 cells via h3-centroid bbox filter to 12 city bboxes
D3: r8 → r9 even-split disaggregation (integer-preserving)
D4: per-city coverage stats (r9 count + total pop within cohort BGs)

Outputs:
- data/us/covariates/raw/kontur_clipped_r8.parquet
- data/us/covariates/kontur_population_r9.parquet
- outputs/phase32_kontur_validation.md (written separately)
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import pyogrio


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
KONTUR_GPKG = ROOT / "data/us/covariates/raw/kontur_population_US_20231101.gpkg"
KONTUR_CLIPPED_R8 = ROOT / "data/us/covariates/raw/kontur_clipped_r8.parquet"
KONTUR_R9 = ROOT / "data/us/covariates/kontur_population_r9.parquet"
CITY_BBOX_JSON = ROOT / "data/us/covariates/tmp_city_bboxes.json"

COHORT = ["BOS", "SEA", "MIN", "DEN", "CHI", "DC", "SFO", "PHI", "DET", "NYC", "DAL", "SAN"]


def compute_city_bboxes(buffer_m: float = 1000.0) -> dict[str, tuple[float, float, float, float]]:
    bg = gpd.read_parquet(BG_PARQUET)
    out: dict[str, tuple[float, float, float, float]] = {}
    for c in COHORT:
        sub = bg[bg["city_id"] == c]
        if len(sub) == 0:
            raise RuntimeError(f"no BGs assigned to city {c}")
        minx, miny, maxx, maxy = sub.total_bounds
        lat_buf = buffer_m / 111320.0
        lon_buf = buffer_m / (111320.0 * math.cos(math.radians((miny + maxy) / 2)))
        out[c] = (minx - lon_buf, miny - lat_buf, maxx + lon_buf, maxy + lat_buf)
    return out


def union_bbox(bboxes: dict[str, tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    minx = min(b[0] for b in bboxes.values())
    miny = min(b[1] for b in bboxes.values())
    maxx = max(b[2] for b in bboxes.values())
    maxy = max(b[3] for b in bboxes.values())
    return (minx, miny, maxx, maxy)


def step_d2_clip_r8(bboxes: dict[str, tuple[float, float, float, float]]) -> pd.DataFrame:
    t0 = time.time()
    print(f"[D2] reading Kontur gpkg (4.2M rows, no geometry)...", flush=True)
    df = pyogrio.read_dataframe(str(KONTUR_GPKG), read_geometry=False)
    df = df.rename(columns={"h3": "h3_r8"})
    print(f"[D2]   loaded {len(df):,} rows in {time.time()-t0:.1f}s", flush=True)

    t1 = time.time()
    print(f"[D2] computing r8 centroids (lat/lng) via h3.cell_to_latlng...", flush=True)
    cells = df["h3_r8"].to_numpy()
    centroids = np.array([h3.cell_to_latlng(c) for c in cells], dtype=np.float64)
    df["lat"] = centroids[:, 0]
    df["lng"] = centroids[:, 1]
    print(f"[D2]   centroids in {time.time()-t1:.1f}s", flush=True)

    # Global pre-filter: union bbox of all 12 cities
    ub = union_bbox(bboxes)
    pre_mask = (
        (df["lng"] >= ub[0]) & (df["lng"] <= ub[2]) & (df["lat"] >= ub[1]) & (df["lat"] <= ub[3])
    )
    pre = df[pre_mask].copy()
    print(f"[D2]   pre-filter (union-bbox) kept {len(pre):,} rows", flush=True)

    # Per-city bbox tags: list of cohort city_ids whose bbox contains this cell's centroid
    t2 = time.time()
    bbox_city_ids: list[list[str]] = []
    lat_arr = pre["lat"].to_numpy()
    lng_arr = pre["lng"].to_numpy()
    # initialize empty lists
    tags: list[list[str]] = [[] for _ in range(len(pre))]
    for c, (minx, miny, maxx, maxy) in bboxes.items():
        mask = (lng_arr >= minx) & (lng_arr <= maxx) & (lat_arr >= miny) & (lat_arr <= maxy)
        idxs = np.flatnonzero(mask)
        for i in idxs:
            tags[i].append(c)
    pre["bbox_city_ids"] = tags
    # Drop cells with no city tag (defensive — shouldn't happen post-union-bbox)
    pre = pre[pre["bbox_city_ids"].apply(len) > 0].reset_index(drop=True)
    print(f"[D2]   per-city tagging in {time.time()-t2:.1f}s; final {len(pre):,} r8 cells", flush=True)

    # Cast population to int64 (preserves total exactly when source values are integral)
    # Kontur values are stored as float64 but in practice represent counts; round to nearest
    raw_pop = pre["population"].astype(float)
    pop_int = np.rint(raw_pop).astype(np.int64)
    # Sanity: report rounding loss
    delta = (raw_pop - pop_int).abs().sum()
    print(f"[D2]   pop float→int rounding total |delta|: {delta:.4f}", flush=True)
    pre["population"] = pop_int
    pre = pre[["h3_r8", "population", "bbox_city_ids", "lat", "lng"]]
    return pre


def step_d3_disaggregate(r8: pd.DataFrame) -> pd.DataFrame:
    """Even-split, integer-preserving r8 → r9.

    r9_pop = floor(r8_pop / 7); first (r8_pop mod 7) children get +1
    so that sum_{r9 children}(r9_pop) == r8_pop exactly.
    """
    t0 = time.time()
    print(f"[D3] disaggregating {len(r8):,} r8 cells → {7*len(r8):,} r9 cells...", flush=True)

    # Vectorize: compute all children at once
    r8_idx = r8["h3_r8"].to_numpy()
    r8_pop = r8["population"].to_numpy().astype(np.int64)
    r8_bbox_tags = r8["bbox_city_ids"].tolist()

    # h3.cell_to_children returns a list per cell; the order is canonical per H3 spec
    parents_out: list[str] = []
    children_out: list[str] = []
    pop_out: list[int] = []
    bbox_tags_out: list[list[str]] = []

    base = (r8_pop // 7).astype(np.int64)  # floor share
    rem = (r8_pop % 7).astype(np.int64)    # remainder count

    for i, p in enumerate(r8_idx):
        kids = h3.cell_to_children(p, 9)
        if len(kids) != 7:
            raise RuntimeError(f"r8 {p} produced {len(kids)} children, expected 7")
        b = int(base[i])
        r = int(rem[i])
        # First r children get b+1, rest get b
        pops = [b + 1 if j < r else b for j in range(7)]
        parents_out.extend([p] * 7)
        children_out.extend(kids)
        pop_out.extend(pops)
        tag = r8_bbox_tags[i]
        bbox_tags_out.extend([tag] * 7)

    r9 = pd.DataFrame(
        {
            "h3_r9": children_out,
            "h3_r8": parents_out,
            "population": np.array(pop_out, dtype=np.int64),
            "bbox_city_ids": bbox_tags_out,
        }
    )
    r9["disaggregation_method"] = "even_split"
    print(f"[D3]   wrote {len(r9):,} r9 rows in {time.time()-t0:.1f}s", flush=True)

    # Sum-preservation sanity
    t1 = time.time()
    s_r8 = int(r8_pop.sum())
    s_r9 = int(r9["population"].sum())
    print(f"[D3]   sum check: r8 total={s_r8:,} r9 total={s_r9:,} delta={s_r9 - s_r8}", flush=True)
    if s_r8 != s_r9:
        raise RuntimeError("disaggregation sum mismatch (global)")

    # Per-parent sum check
    per_parent = r9.groupby("h3_r8")["population"].sum().rename("r9_sum").reset_index()
    merged = r8[["h3_r8", "population"]].merge(per_parent, on="h3_r8", how="left", validate="1:1")
    bad = merged[merged["population"] != merged["r9_sum"]]
    print(f"[D3]   per-parent sum check: {len(bad)} mismatched (must be 0); {time.time()-t1:.1f}s", flush=True)
    if len(bad) > 0:
        print(bad.head(20))
        raise RuntimeError("per-parent disaggregation sum mismatch")
    return r9


def main():
    print("[D1] computing city bboxes from block_groups.parquet (1km buffer)...", flush=True)
    bboxes = compute_city_bboxes(1000.0)
    with open(CITY_BBOX_JSON, "w") as f:
        json.dump(bboxes, f, indent=2)
    for c, b in bboxes.items():
        print(f"[D1]   {c}: ({b[0]:.4f}, {b[1]:.4f}, {b[2]:.4f}, {b[3]:.4f})", flush=True)

    r8 = step_d2_clip_r8(bboxes)
    # bbox_city_ids list -> store as Python lists in parquet (pyarrow handles native)
    KONTUR_CLIPPED_R8.parent.mkdir(parents=True, exist_ok=True)
    r8_to_save = r8.copy()
    # pyarrow can write list<string> columns natively; drop lat/lng (debug-only)
    r8_to_save = r8_to_save.drop(columns=["lat", "lng"])
    r8_to_save.to_parquet(KONTUR_CLIPPED_R8, index=False)
    print(f"[D2] wrote {KONTUR_CLIPPED_R8} ({KONTUR_CLIPPED_R8.stat().st_size/1024/1024:.1f} MB)", flush=True)

    r9 = step_d3_disaggregate(r8)
    KONTUR_R9.parent.mkdir(parents=True, exist_ok=True)
    r9.to_parquet(KONTUR_R9, index=False)
    print(f"[D3] wrote {KONTUR_R9} ({KONTUR_R9.stat().st_size/1024/1024:.1f} MB)", flush=True)

    print()
    print("=" * 60)
    print("Per-r8-bbox-city summary (cells tagged by bbox membership)")
    print("=" * 60)
    # explode bbox_city_ids for per-city stats
    exploded = r8.explode("bbox_city_ids").rename(columns={"bbox_city_ids": "city_id"})
    bbox_pop = exploded.groupby("city_id")["population"].agg(["count", "sum"]).rename(
        columns={"count": "r8_cells", "sum": "r8_pop_bbox"}
    )
    print(bbox_pop)


if __name__ == "__main__":
    main()
