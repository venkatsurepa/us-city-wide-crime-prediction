import os
"""Generic transfer-difficulty scoring for R2. Uses the experiment's OWN
diagonal metrics parquet (not Phase 5.2) as baseline. Reuses the canonical
difficulty_score thresholds from phase7_difficulty_and_axes.py.

Usage:
  python3 exp_difficulty.py --transfer <with_cis.parquet> \
      --diag <metrics.parquet> --out <difficulty.parquet>
"""
from __future__ import annotations

import argparse
from pathlib import Path

import importlib.util
import pandas as pd

_spec = importlib.util.spec_from_file_location(
    "p7", str(Path(str(Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1])) / "scripts/phase7_difficulty_and_axes.py"))))
_p7 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p7)
difficulty_score = _p7.difficulty_score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transfer", type=Path, required=True)
    ap.add_argument("--diag", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    transfer = pd.read_parquet(args.transfer)
    diag = pd.read_parquet(args.diag).rename(columns={"city": "target_city"})
    diag_idx = diag.set_index(["target_city", "band"])

    rows = []
    for (target, band), grp in transfer.groupby(["target_city", "band"]):
        if (target, band) not in diag_idx.index:
            continue
        base_cal = float(diag_idx.loc[(target, band), "calibration_ratio_mean"])
        base_pll = float(diag_idx.loc[(target, band), "nonzero_pll_mean"])
        cal_deg = (grp["calibration_ratio"] - 1.0).abs() - abs(1.0 - base_cal)
        pll_deg = base_pll - grp["nonzero_pll_mean"]
        cal_deg_mean = float(cal_deg.mean()); pll_deg_mean = float(pll_deg.mean())
        rows.append({"target_city": target, "band": band,
                     "baseline_cal": base_cal, "baseline_pll": base_pll,
                     "n_sources": int(len(grp)),
                     "cal_degradation_mean": cal_deg_mean, "cal_degradation_max": float(cal_deg.max()),
                     "pll_degradation_mean": pll_deg_mean, "pll_degradation_max": float(pll_deg.max()),
                     "transfer_difficulty_score": difficulty_score(cal_deg_mean, pll_deg_mean)})
    diff = pd.DataFrame(rows)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    diff.to_parquet(args.out, index=False)
    print(f"wrote {args.out} ({len(diff)} cells)")
    dist = diff["transfer_difficulty_score"].value_counts().sort_index()
    print("difficulty distribution:\n" + dist.to_string())
    n = len(diff); l2 = int((diff.transfer_difficulty_score >= 2).sum())
    print(f"Level 2+: {l2}/{n} = {100*l2/n:.1f}%")


if __name__ == "__main__":
    main()
