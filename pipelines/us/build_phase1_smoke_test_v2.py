"""Phase 1 smoke-test re-run (v2) — uses the corrected unified Boston
parquet (post-audit-CSV application: SICK ASSIST + FIREARM admin
reclassifications cleared upstream). Identical derivation, training,
and CI-overlap logic as build_phase1_smoke_test.py, but with paths
pointed at outputs/phase1_smoke_test_run_v2/ and the comparison
made against the re-derived unified reference at
outputs/phase1_boston_reference_unified/reference_metrics_unified.parquet.

Entry points: derive / postprocess / compare. Run order:
  derive -> (operator-side v15f 5 seeds) -> postprocess -> compare.
"""

from __future__ import annotations

import sys
from pathlib import Path

US_PAPER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(US_PAPER / "pipelines" / "us"))

import build_phase1_smoke_test as base


SMOKE_OUT_V2 = US_PAPER / "outputs" / "phase1_smoke_test_run_v2"
SMOKE_DATA_V2 = SMOKE_OUT_V2 / "data"
SMOKE_RUNS_V2 = SMOKE_OUT_V2 / "v15f_runs"
SMOKE_METRICS_V2 = SMOKE_OUT_V2 / "smoke_metrics.parquet"
SMOKE_POINT_V2 = SMOKE_OUT_V2 / "per_seed_point_estimates.parquet"
REFERENCE_METRICS_UNIFIED = (
    US_PAPER / "outputs" / "phase1_boston_reference_unified"
    / "reference_metrics_unified.parquet"
)
SMOKE_REPORT_V2 = US_PAPER / "outputs" / "phase1_smoke_test_report_v2.md"

# Override base-module globals so the helpers write to v2 paths.
base.SMOKE_OUT = SMOKE_OUT_V2
base.SMOKE_DATA = SMOKE_DATA_V2
base.SMOKE_RUNS = SMOKE_RUNS_V2
base.SMOKE_METRICS = SMOKE_METRICS_V2
base.SMOKE_POINT = SMOKE_POINT_V2
base.REFERENCE_METRICS = REFERENCE_METRICS_UNIFIED
base.SMOKE_REPORT = SMOKE_REPORT_V2


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in {"derive", "postprocess", "compare"}:
        print(
            "usage: build_phase1_smoke_test_v2.py {derive|postprocess|compare}",
            file=sys.stderr,
        )
        return 2
    return base.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
