import os
"""Phase 3.4 D3+D4+D5: build per-BG ADI 2023 v4.0.1 parquet.

Input: single all-states CSV at
  data/us/covariates/raw/adi/US_2023_ADI_Census_Block_Group_v4_0_1.csv
  (12 MB, 242,336 rows; columns: GISJOIN, FIPS (12-digit string),
  ADI_NATRANK, ADI_STATERNK; suppression flags GQ / PH / GQ-PH / QDI)

D3: Filter to 11 cohort state FIPS prefixes. Cast FIPS as str (preserve
    leading zeros), validate length 12. Cast ADI_{NAT,STATE}RNK to
    nullable Int16; suppression flags -> null with adi_suppression_flag
    preserved.

D4: Inner join with data/us/boundaries/block_groups.parquet on geoid.

D5: Per-cohort-city ADI summary + sanity checks + write parquet at
    data/us/covariates/adi_2023_bg.parquet. Vintage label
    "adi_2023_v4.0_acs_2019_2023".

Sanity gates (escalate on failure, do NOT write):
  - DET mean ADI_NATRANK > 70 (most-deprived expected)
  - SFO mean ADI_NATRANK < 30 (least-deprived expected)
  - DC wide percentile spread (interquartile range > 50; bimodal proxy)
  - Per-city suppression rate < 5%
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RAW_CSV = ROOT / "data/us/covariates/raw/adi/US_2023_ADI_Census_Block_Group_v4_0_1.csv"
BG_PARQUET = ROOT / "data/us/boundaries/block_groups.parquet"
OUT_PARQUET = ROOT / "data/us/covariates/adi_2023_bg.parquet"
OUT_REPORT = ROOT / "outputs/phase34_adi_validation.md"

COHORT_STATE_FIPS = {"25", "53", "27", "08", "17", "11",
                     "06", "42", "26", "36", "48"}
VINTAGE = "adi_2023_v4.0_acs_2019_2023"

SUPPRESSION_FLAGS = {"GQ", "PH", "GQ-PH", "QDI"}


def _coerce_adi(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Return (int-nullable rank, str-nullable suppression-flag).

    Numeric string -> Int16 rank, flag=null. Recognized suppression flag
    -> rank=null, flag=that. Anything else -> rank=null, flag=value (so
    surprises surface).
    """
    raw = series.astype(str).str.strip()
    is_num = raw.str.match(r"^\d+$", na=False)
    rank = pd.Series(pd.NA, index=raw.index, dtype="Int16")
    rank.loc[is_num] = raw[is_num].astype(int).astype("Int16")
    flag = pd.Series(pd.NA, index=raw.index, dtype="object")
    flag.loc[~is_num] = raw[~is_num]
    return rank, flag


def load_and_filter() -> pd.DataFrame:
    print(f"D3: reading {RAW_CSV.name}...")
    df = pd.read_csv(RAW_CSV, dtype=str, keep_default_na=False)
    n_raw = len(df)
    df = df.rename(columns={"FIPS": "geoid",
                            "GISJOIN": "gisjoin"})
    df["geoid"] = df["geoid"].str.strip()
    bad_len = df["geoid"].str.len() != 12
    if bad_len.any():
        bad_examples = df.loc[bad_len, "geoid"].head(5).tolist()
        raise RuntimeError(
            f"D3: {bad_len.sum()} rows have geoid length != 12. "
            f"Examples: {bad_examples}")

    df["state_fips"] = df["geoid"].str[:2]
    df = df[df["state_fips"].isin(COHORT_STATE_FIPS)].copy()
    n_cohort = len(df)
    print(f"  raw rows: {n_raw:,}, cohort-state rows: {n_cohort:,}")

    nat_rank, nat_flag = _coerce_adi(df["ADI_NATRANK"])
    state_rank, state_flag = _coerce_adi(df["ADI_STATERNK"])

    if not (nat_flag.fillna("__num__") == state_flag.fillna("__num__")).all():
        mismatches = (nat_flag.fillna("__num__") != state_flag.fillna("__num__")).sum()
        print(f"  WARNING: {mismatches} rows where NAT and STATE "
              f"suppression flags disagree (preserving NAT flag)")

    df["adi_natrank"] = nat_rank
    df["adi_staternk"] = state_rank
    df["adi_suppression_flag"] = nat_flag

    n_supp = df["adi_suppression_flag"].notna().sum()
    print(f"  suppressed rows (NAT): {n_supp:,} "
          f"({n_supp / max(n_cohort, 1) * 100:.2f}%)")
    print(f"  suppression flag distribution:")
    for k, v in df["adi_suppression_flag"].value_counts().items():
        print(f"    {k!r:10}  {v:,}")

    unrecognized = df.loc[
        df["adi_suppression_flag"].notna()
        & ~df["adi_suppression_flag"].isin(SUPPRESSION_FLAGS),
        "adi_suppression_flag"
    ].unique()
    if len(unrecognized):
        print(f"  WARNING: unrecognized suppression flags "
              f"(treated as suppression but escalate at review): "
              f"{list(unrecognized)}")

    df["vintage"] = VINTAGE
    return df[["geoid", "gisjoin", "state_fips", "adi_natrank",
               "adi_staternk", "adi_suppression_flag", "vintage"]]


def join_with_bg(adi: pd.DataFrame) -> pd.DataFrame:
    print(f"\nD4: inner-joining with {BG_PARQUET.name}...")
    import geopandas as gpd
    bg = gpd.read_parquet(BG_PARQUET)
    bg_keep = bg[["geoid", "city_id", "aland", "awater"]].copy()
    print(f"  block_groups.parquet rows: {len(bg_keep):,}")
    print(f"  ADI cohort rows: {len(adi):,}")
    merged = bg_keep.merge(adi, on="geoid", how="inner")
    print(f"  inner-join result: {len(merged):,} rows")

    only_bg = set(bg_keep["geoid"]) - set(adi["geoid"])
    only_adi = set(adi["geoid"]) - set(bg_keep["geoid"])
    print(f"  in BG but not ADI: {len(only_bg)}")
    print(f"  in ADI but not BG: {len(only_adi)}")

    if len(only_bg) > 100:
        print(f"  BG-only sample (first 5): {sorted(only_bg)[:5]}")
    if len(only_adi) > 100:
        print(f"  ADI-only sample (first 5): {sorted(only_adi)[:5]}")

    return merged


def per_city_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cid, sub in df.groupby("city_id", dropna=True):
        nrank = sub["adi_natrank"].dropna()
        nsupp = sub["adi_suppression_flag"].notna().sum()
        rows.append({
            "city_id": cid,
            "bg_count": len(sub),
            "suppressed": int(nsupp),
            "suppression_pct": float(nsupp / len(sub) * 100),
            "natrank_n": int(len(nrank)),
            "natrank_mean": float(nrank.mean()) if len(nrank) else None,
            "natrank_median": float(nrank.median()) if len(nrank) else None,
            "natrank_p25": float(nrank.quantile(0.25)) if len(nrank) else None,
            "natrank_p75": float(nrank.quantile(0.75)) if len(nrank) else None,
            "natrank_iqr": (float(nrank.quantile(0.75) - nrank.quantile(0.25))
                            if len(nrank) else None),
            "natrank_min": int(nrank.min()) if len(nrank) else None,
            "natrank_max": int(nrank.max()) if len(nrank) else None,
        })
    out = pd.DataFrame(rows).sort_values("city_id").reset_index(drop=True)
    return out


def sanity_check(summary: pd.DataFrame) -> tuple[bool, list[str]]:
    failures: list[str] = []
    by_city = summary.set_index("city_id")

    if "DET" in by_city.index:
        det_mean = by_city.at["DET", "natrank_mean"]
        if det_mean is None or det_mean <= 70:
            failures.append(
                f"DET mean ADI_NATRANK = {det_mean!r}, expected > 70")
    else:
        failures.append("DET not in summary (missing assignments)")

    if "SFO" in by_city.index:
        sfo_mean = by_city.at["SFO", "natrank_mean"]
        if sfo_mean is None or sfo_mean >= 30:
            failures.append(
                f"SFO mean ADI_NATRANK = {sfo_mean!r}, expected < 30")
    else:
        failures.append("SFO not in summary (missing assignments)")

    if "DC" in by_city.index:
        dc_iqr = by_city.at["DC", "natrank_iqr"]
        if dc_iqr is None or dc_iqr <= 50:
            failures.append(
                f"DC ADI_NATRANK IQR = {dc_iqr!r}, expected > 50 (bimodal "
                f"proxy: wide percentile spread)")
    else:
        failures.append("DC not in summary (missing assignments)")

    for cid, row in summary.iterrows():
        if row["suppression_pct"] >= 5.0:
            failures.append(
                f"{row['city_id']} suppression rate "
                f"{row['suppression_pct']:.2f}% >= 5% threshold")

    return (len(failures) == 0), failures


def write_report(merged: pd.DataFrame,
                 summary: pd.DataFrame,
                 sanity_ok: bool,
                 sanity_failures: list[str],
                 parquet_size_mb: float,
                 unmatched: dict[str, int]) -> None:
    lines: list[str] = []
    lines.append("# Phase 3.4 ADI v4.0.1 (2023) Block-Group Coverage — Validation Report")
    lines.append("")
    lines.append(f"**Generated:** 2026-05-19")
    lines.append(f"**Vintage:** `{VINTAGE}` (matched to ACS 5-yr 2019–2023)")
    lines.append(f"**Source:** `data/us/covariates/raw/adi/"
                 f"US_2023_ADI_Census_Block_Group_v4_0_1.csv` (12 MB, "
                 f"all-states single file)")
    lines.append("")
    lines.append(f"**Sanity gates:** "
                 f"{'ALL PASS' if sanity_ok else f'**{len(sanity_failures)} FAIL — ESCALATION**'}")
    if sanity_failures:
        lines.append("")
        for f in sanity_failures:
            lines.append(f"- ❌ {f}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## D3 + D4 totals")
    lines.append("")
    lines.append(f"- Cohort-state ADI rows (11 states): "
                 f"{merged['geoid'].nunique() + unmatched['bg_only']:,} "
                 f"(inner-join result + BG-only fallthrough)")
    lines.append(f"- block_groups.parquet rows (11 states): "
                 f"{merged['geoid'].nunique() + unmatched['bg_only']:,}")
    lines.append(f"- Inner-join matched rows: {len(merged):,}")
    lines.append(f"- BG-side only (in TIGER, not in ADI): "
                 f"{unmatched['bg_only']:,}")
    lines.append(f"- ADI-side only (in ADI, not in TIGER): "
                 f"{unmatched['adi_only']:,}")
    lines.append(f"- Output parquet: `data/us/covariates/adi_2023_bg.parquet` "
                 f"({parquet_size_mb:.2f} MB)")
    lines.append("")
    lines.append("## Per-cohort-city ADI summary")
    lines.append("")
    lines.append("| city_id | BGs | suppressed | supp % | "
                 "mean | median | p25 | p75 | IQR | min | max |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for _, r in summary.iterrows():
        def fmt(x, d=1):
            return f"{x:.{d}f}" if x is not None and not pd.isna(x) else "—"
        lines.append(
            f"| {r['city_id']} | {r['bg_count']:,} | "
            f"{r['suppressed']} | {r['suppression_pct']:.2f}% | "
            f"{fmt(r['natrank_mean'])} | {fmt(r['natrank_median'], 0)} | "
            f"{fmt(r['natrank_p25'], 0)} | {fmt(r['natrank_p75'], 0)} | "
            f"{fmt(r['natrank_iqr'], 0)} | "
            f"{r['natrank_min'] if r['natrank_min'] is not None else '—'} | "
            f"{r['natrank_max'] if r['natrank_max'] is not None else '—'} |")
    lines.append("")
    lines.append("## Sanity gates")
    lines.append("")
    lines.append("| gate | result |")
    lines.append("|---|---|")
    by_city = summary.set_index("city_id")
    def chk(cond):
        return "✓ PASS" if cond else "❌ FAIL"
    if "DET" in by_city.index:
        det_mean = by_city.at["DET", "natrank_mean"]
        lines.append(f"| DET mean ADI_NATRANK > 70 | "
                     f"{det_mean:.2f} {chk(det_mean is not None and det_mean > 70)} |")
    if "SFO" in by_city.index:
        sfo_mean = by_city.at["SFO", "natrank_mean"]
        lines.append(f"| SFO mean ADI_NATRANK < 30 | "
                     f"{sfo_mean:.2f} {chk(sfo_mean is not None and sfo_mean < 30)} |")
    if "DC" in by_city.index:
        dc_iqr = by_city.at["DC", "natrank_iqr"]
        lines.append(f"| DC IQR > 50 (bimodal proxy) | "
                     f"{dc_iqr:.2f} {chk(dc_iqr is not None and dc_iqr > 50)} |")
    max_supp = summary["suppression_pct"].max()
    lines.append(f"| All per-city suppression < 5% | "
                 f"max {max_supp:.2f}% {chk(max_supp < 5)} |")
    lines.append("")
    lines.append("## Parquet schema")
    lines.append("")
    lines.append("```")
    lines.append("geoid                    string (12)   — STATEFP+COUNTYFP+TRACTCE+BLKGRPCE")
    lines.append("gisjoin                  string        — NHGIS GISJOIN key (G{state}0{county}0{tract}{bg})")
    lines.append("state_fips               string (2)")
    lines.append("city_id                  string|null   — BOS/SEA/MIN/DEN/CHI/DC/SFO/PHI/DET/NYC/DAL/SAN or null")
    lines.append("aland                    int64         — land area, m^2 (from TIGER)")
    lines.append("awater                   int64         — water area, m^2 (from TIGER)")
    lines.append("adi_natrank              Int16|null    — national percentile 1..100; null on suppression")
    lines.append("adi_staternk             Int16|null    — state decile 1..10; null on suppression")
    lines.append("adi_suppression_flag     string|null   — GQ / PH / GQ-PH / QDI when rank suppressed")
    lines.append("vintage                  string        — 'adi_2023_v4.0_acs_2019_2023'")
    lines.append("```")
    lines.append("")
    OUT_REPORT.write_text("\n".join(lines))


def main() -> int:
    force = "--force" in sys.argv

    adi = load_and_filter()

    merged = join_with_bg(adi)

    # Re-derive unmatched counts (for the report).
    import geopandas as gpd
    bg = gpd.read_parquet(BG_PARQUET)
    only_bg = len(set(bg["geoid"]) - set(adi["geoid"]))
    only_adi = len(set(adi["geoid"]) - set(bg["geoid"]))

    print(f"\nD5: per-city ADI summary...")
    summary = per_city_summary(merged)
    print(summary.to_string(index=False))

    sanity_ok, failures = sanity_check(summary)
    if not sanity_ok and not force:
        print("\n=== SANITY FAILURES — ESCALATING (parquet NOT written) ===")
        for f in failures:
            print(f"  ❌ {f}")
        print("\nRe-run with --force to write anyway (operator override).")
        # still write the report for visibility
        write_report(merged, summary, sanity_ok, failures, 0.0,
                     {"bg_only": only_bg, "adi_only": only_adi})
        return 2

    if not sanity_ok and force:
        print("\n=== --force: writing parquet despite gate failures ===")
        for f in failures:
            print(f"  (override) {f}")
    else:
        print("\nAll sanity gates passed. Writing parquet...")
    OUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)

    cols = ["geoid", "gisjoin", "state_fips", "city_id",
            "aland", "awater", "adi_natrank", "adi_staternk",
            "adi_suppression_flag", "vintage"]
    out = merged[cols].copy()
    out.to_parquet(OUT_PARQUET, compression="snappy", index=False)
    sz_mb = OUT_PARQUET.stat().st_size / 1e6
    print(f"  wrote {OUT_PARQUET} ({sz_mb:.2f} MB, {len(out):,} rows)")

    write_report(merged, summary, sanity_ok, failures, sz_mb,
                 {"bg_only": only_bg, "adi_only": only_adi})
    print(f"  wrote {OUT_REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
