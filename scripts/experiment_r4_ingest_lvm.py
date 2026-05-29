import os
#!/usr/bin/env python3
"""Experiment R4 D1 — LVMPD NIBRS event ingestion.

Source: opendata.lvmpd.com Reported NIBRS Crimes dataset
        (Weekly_Public_Crimes/FeatureServer/0, hosted at
         services.arcgis.com/jjSk6t82vIntwDbs)

Window: 2023-05-01 → 2026-05-01 UTC (canonical cohort 36-month window).

Outputs:
  data/us/lvm/events.parquet            unified-schema events
  data/us/lvm/events_raw_arcgis.parquet raw fetched rows
  outputs/lvm_unmapped_decomposition.md Bucket A/B/C decomposition
  outputs/lvm_ingest_summary.json       row counts + decomposition stats
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import h3
import pandas as pd
import requests


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RAW_OUT = ROOT / "data/us/lvm/events_raw_arcgis.parquet"
EVENTS_OUT = ROOT / "data/us/lvm/events.parquet"
MAPPING_CSV = ROOT / "mappings/lvm_offense_to_unified.csv"
DECOMP_MD = ROOT / "outputs/lvm_unmapped_decomposition.md"
SUMMARY_JSON = ROOT / "outputs/lvm_ingest_summary.json"

FS_URL = (
    "https://services.arcgis.com/jjSk6t82vIntwDbs/arcgis/rest/services/"
    "Weekly_Public_Crimes/FeatureServer/0"
)
PAGE_LIMIT = 2000
WINDOW_START = datetime(2023, 5, 1, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 5, 1, tzinfo=timezone.utc)

UNIFIED_LABEL_TO_SLUG: dict[str, str] = {
    "Homicide": "homicide",
    "Sexual assault": "sexual_assault",
    "Robbery": "robbery",
    "Aggravated assault": "aggravated_assault",
    "Simple assault": "simple_assault",
    "Burglary": "burglary",
    "Larceny / theft": "larceny_theft",
    "Motor vehicle theft": "motor_vehicle_theft",
    "Arson": "arson",
    "Property destruction / vandalism": "property_destruction_vandalism",
    "Drug / weapon / public order": "drug_weapon_public_order",
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("r4_ingest")


def load_mapping() -> pd.DataFrame:
    """Return DataFrame with code, unified_category, unified_slug, bucket."""
    df = pd.read_csv(MAPPING_CSV, comment="#", dtype=str).fillna("")
    df["nibrs_offense_code"] = df["nibrs_offense_code"].str.strip()
    df["unified_category"] = df["unified_category"].str.strip()
    df["unified_slug"] = df["unified_category"].map(UNIFIED_LABEL_TO_SLUG)
    # Bucket: A = OOS_admin; B = OOS_spec_omit; C = in-taxonomy
    def _bucket(c: str) -> str:
        if c == "OOS_admin":
            return "A"
        if c == "OOS_spec_omit":
            return "B"
        return "C"
    df["bucket"] = df["unified_category"].map(_bucket)
    return df


def fetch_window() -> pd.DataFrame:
    """Page through the LVMPD NIBRS layer in the 36-month window."""
    since = WINDOW_START.strftime("%Y-%m-%d %H:%M:%S")
    until = WINDOW_END.strftime("%Y-%m-%d %H:%M:%S")
    log.info("fetching LVMPD %s → %s", since, until)
    pages = []
    offset = 0
    sess = requests.Session()
    while True:
        params = {
            "where": (
                f"ReportedOn >= TIMESTAMP '{since}' "
                f"AND ReportedOn < TIMESTAMP '{until}'"
            ),
            "outFields": "*",
            "outSR": "4326",
            "f": "json",
            "returnGeometry": "true",
            "resultRecordCount": PAGE_LIMIT,
            "resultOffset": offset,
        }
        t0 = time.time()
        resp = sess.get(f"{FS_URL}/query", params=params, timeout=120)
        if resp.status_code != 200:
            raise RuntimeError(f"GET {offset}: HTTP {resp.status_code} {resp.text[:200]}")
        data = resp.json()
        if "error" in data:
            raise RuntimeError(f"ArcGIS error at offset {offset}: {data['error']}")
        feats = data.get("features", [])
        if not feats:
            break
        rows = []
        for f in feats:
            a = dict(f.get("attributes") or {})
            g = f.get("geometry") or {}
            a["_lng"] = g.get("x")
            a["_lat"] = g.get("y")
            rows.append(a)
        pages.append(pd.DataFrame(rows))
        log.info("  offset=%d  rows=%d  dt=%.1fs", offset, len(feats), time.time() - t0)
        if not data.get("exceededTransferLimit", False) and len(feats) < PAGE_LIMIT:
            break
        offset += PAGE_LIMIT
    if not pages:
        return pd.DataFrame()
    return pd.concat(pages, ignore_index=True)


def normalize(raw: pd.DataFrame, mapping: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Convert raw → unified schema; compute Bucket A/B/C decomposition."""
    if raw.empty:
        return pd.DataFrame(), {}

    df = raw.copy()
    df["NIBRSOffenseCode"] = df["NIBRSOffenseCode"].astype(str).str.strip()

    code_to_slug = dict(zip(mapping["nibrs_offense_code"], mapping["unified_slug"]))
    code_to_bucket = dict(zip(mapping["nibrs_offense_code"], mapping["bucket"]))
    code_to_unified = dict(zip(mapping["nibrs_offense_code"], mapping["unified_category"]))

    df["type_unified"] = df["NIBRSOffenseCode"].map(code_to_slug)
    df["bucket"] = df["NIBRSOffenseCode"].map(code_to_bucket)
    df["unified_category"] = df["NIBRSOffenseCode"].map(code_to_unified)

    # Bucket C = unknown to mapping (Bucket C must = 0% by spec)
    unmapped_mask = df["bucket"].isna()
    unmapped_codes = df.loc[unmapped_mask, "NIBRSOffenseCode"].value_counts().to_dict()

    n_total = len(df)
    n_a = int((df["bucket"] == "A").sum())
    n_b = int((df["bucket"] == "B").sum())
    n_c_unknown = int(unmapped_mask.sum())
    n_in_taxonomy = int((df["bucket"] == "C").sum())

    summary = {
        "n_raw_rows": int(n_total),
        "n_bucket_a_admin": n_a,
        "n_bucket_b_spec_omit": n_b,
        "n_bucket_c_unknown": n_c_unknown,
        "n_in_taxonomy": n_in_taxonomy,
        "pct_bucket_a": round(100 * n_a / max(n_total, 1), 3),
        "pct_bucket_b": round(100 * n_b / max(n_total, 1), 3),
        "pct_bucket_c": round(100 * n_c_unknown / max(n_total, 1), 3),
        "pct_in_taxonomy": round(100 * n_in_taxonomy / max(n_total, 1), 3),
        "per_code_counts": df["NIBRSOffenseCode"].value_counts().to_dict(),
        "unmapped_codes": unmapped_codes,
    }

    # Keep in-taxonomy (Bucket C) rows for downstream modeling.
    keep = df[df["bucket"] == "C"].copy()

    # timestamp (ReportedOn is epoch millis UTC)
    occ_ms = pd.to_numeric(keep["ReportedOn"], errors="coerce")
    keep["occurred_at"] = pd.to_datetime(occ_ms, unit="ms", utc=True, errors="coerce")
    keep["reported_at"] = keep["occurred_at"]  # LVMPD: only one timestamp

    # lat/lng (prefer explicit columns, fallback to geometry)
    keep["lat"] = pd.to_numeric(keep.get("Latitude"), errors="coerce")
    keep["lng"] = pd.to_numeric(keep.get("Longitude"), errors="coerce")
    keep["lat"] = keep["lat"].fillna(pd.to_numeric(keep["_lat"], errors="coerce"))
    keep["lng"] = keep["lng"].fillna(pd.to_numeric(keep["_lng"], errors="coerce"))

    # Drop invalid lat/lng
    bad_geo = (
        keep["lat"].isna() | keep["lng"].isna()
        | ((keep["lat"] == 0) & (keep["lng"] == 0))
        | ~keep["lat"].between(-90, 90)
        | ~keep["lng"].between(-180, 180)
    )
    # Restrict to LVMPD service area: Clark County NV roughly 35.0-36.7 N, -116.0 to -114.0 W.
    in_clark = keep["lat"].between(35.0, 37.0) & keep["lng"].between(-116.5, -114.0)
    drop = bad_geo | ~in_clark
    n_drop_geo = int(drop.sum())
    summary["n_drop_invalid_geo"] = n_drop_geo
    keep = keep[~drop].copy()

    # Drop invalid timestamps
    bad_ts = keep["occurred_at"].isna()
    summary["n_drop_invalid_ts"] = int(bad_ts.sum())
    keep = keep[~bad_ts].copy()

    # H3 r9 / r8
    keep["h3_r9"] = [h3.latlng_to_cell(la, ln, 9) for la, ln in zip(keep["lat"], keep["lng"])]
    keep["h3_r8"] = [h3.cell_to_parent(c, 8) for c in keep["h3_r9"]]

    keep["incident_id"] = keep["Event_Number"].astype(str)
    keep["city_id"] = "LVM"
    keep["type_local"] = keep["NIBRSOffenseCode"]
    keep["spatial_uncertainty"] = 30.0  # WGS84 derived from incident street centroid
    keep["source_system"] = "arcgis_fs:opendata.lvmpd.com/Weekly_Public_Crimes/0"
    keep["source_license"] = "LVMPD Open Data (public)"
    keep["ingested_at"] = pd.Timestamp.now(tz=timezone.utc)

    # Unified schema column order (match cohort)
    cols = [
        "incident_id", "city_id", "type_unified", "type_local",
        "occurred_at", "reported_at", "lat", "lng",
        "spatial_uncertainty", "h3_r9", "h3_r8",
        "source_system", "source_license", "ingested_at",
    ]
    unified = keep[cols].copy()

    summary["n_unified_after_geo_ts"] = int(len(unified))
    summary["type_unified_counts"] = unified["type_unified"].value_counts().to_dict()
    summary["window_start"] = WINDOW_START.isoformat()
    summary["window_end"] = WINDOW_END.isoformat()
    return unified, summary


def write_decomp_md(summary: dict) -> None:
    lines = []
    lines.append("# LVMPD (Las Vegas Metro PD) Unmapped Decomposition — Phase R4 D1\n\n")
    lines.append(f"**Source:** `{FS_URL}`\n")
    lines.append(f"**Window:** {summary['window_start']} → {summary['window_end']} UTC\n")
    lines.append(f"**Raw rows fetched:** {summary['n_raw_rows']:,}\n\n")
    lines.append("## Bucket decomposition\n\n")
    lines.append(f"- **Bucket A** (OOS_admin: Group B codes + LVMPD admin drops): "
                 f"{summary['n_bucket_a_admin']:,} ({summary['pct_bucket_a']:.2f}%)\n")
    lines.append(f"- **Bucket B** (OOS_spec_omit: NIBRS codes outside cohort 11-taxonomy): "
                 f"{summary['n_bucket_b_spec_omit']:,} ({summary['pct_bucket_b']:.2f}%)\n")
    lines.append(f"- **Bucket C** (unmapped — must be 0% for gate PASS): "
                 f"{summary['n_bucket_c_unknown']:,} ({summary['pct_bucket_c']:.2f}%)\n")
    lines.append(f"- **In-taxonomy (mapped to one of 11 unified categories):** "
                 f"{summary['n_in_taxonomy']:,} ({summary['pct_in_taxonomy']:.2f}%)\n\n")
    if summary["unmapped_codes"]:
        lines.append("## Bucket C unmapped codes (gate-FAIL if non-empty)\n\n")
        for code, n in summary["unmapped_codes"].items():
            lines.append(f"- `{code}` n={n}\n")
        lines.append("\n")
    lines.append("## Per-(unified) event counts after geo + timestamp filtering\n\n")
    counts = summary.get("type_unified_counts", {})
    for slug, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"- `{slug}`: {n:,}\n")
    lines.append(f"\n## Geometry/timestamp drops\n\n")
    lines.append(f"- Dropped invalid/out-of-Clark-County geo: {summary['n_drop_invalid_geo']:,}\n")
    lines.append(f"- Dropped unparseable timestamps: {summary['n_drop_invalid_ts']:,}\n")
    lines.append(f"\n## Unified rows written\n\n")
    lines.append(f"`{EVENTS_OUT.relative_to(ROOT)}` rows: {summary['n_unified_after_geo_ts']:,}\n")
    DECOMP_MD.parent.mkdir(parents=True, exist_ok=True)
    DECOMP_MD.write_text("".join(lines))


def main():
    RAW_OUT.parent.mkdir(parents=True, exist_ok=True)
    EVENTS_OUT.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_JSON.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    mapping = load_mapping()
    raw = fetch_window()
    log.info("raw fetched: %d rows (%.1fs)", len(raw), time.time() - t0)
    raw.to_parquet(RAW_OUT, index=False)

    unified, summary = normalize(raw, mapping)
    unified.to_parquet(EVENTS_OUT, index=False)
    log.info("unified rows written: %d", len(unified))

    with open(SUMMARY_JSON, "w") as fh:
        json.dump(summary, fh, indent=2, default=str)
    write_decomp_md(summary)

    log.info("done in %.1fs", time.time() - t0)
    print(json.dumps({
        "raw_rows": summary["n_raw_rows"],
        "bucket_a_pct": summary["pct_bucket_a"],
        "bucket_b_pct": summary["pct_bucket_b"],
        "bucket_c_pct": summary["pct_bucket_c"],
        "in_taxonomy_n": summary["n_in_taxonomy"],
        "unified_after_geo_ts": summary["n_unified_after_geo_ts"],
        "wall_sec": round(time.time() - t0, 1),
    }, indent=2))


if __name__ == "__main__":
    main()
