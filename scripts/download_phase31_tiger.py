import os
"""Phase 3.1 D1+D2: Download TIGER 2023 block-group + PLACE shapefile ZIPs.

For 11 distinct state/district FIPS covering the 12 cohort cities.
Retries each download up to 3 times. Validates ZIP signature post-download.
Idempotent: skips files already present + valid.
"""
from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path

import requests

ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
RAW_BG = ROOT / "data/us/boundaries/raw/tiger_bg"
RAW_PLACE = ROOT / "data/us/boundaries/raw/tiger_place"

STATE_FIPS = ["25", "53", "27", "08", "17", "11", "06", "42", "26", "36", "48"]

BG_URL = "https://www2.census.gov/geo/tiger/TIGER2023/BG/tl_2023_{fips}_bg.zip"
PLACE_URL = "https://www2.census.gov/geo/tiger/TIGER2023/PLACE/tl_2023_{fips}_place.zip"

USER_AGENT = "us-paper-phase31/1.0 (REDACTED-CONTACT-AT-PUBLICATION)"


def is_valid_zip(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1024:
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
            return bad is None
    except zipfile.BadZipFile:
        return False


def download_one(url: str, dest: Path, retries: int = 3) -> tuple[bool, int]:
    if is_valid_zip(dest):
        return True, dest.stat().st_size
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, stream=True, timeout=(15, 120),
                              headers={"User-Agent": USER_AGENT}) as r:
                r.raise_for_status()
                tmp = dest.with_suffix(".zip.part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                tmp.rename(dest)
            if is_valid_zip(dest):
                return True, dest.stat().st_size
            last_err = "post-download ZIP signature invalid"
        except Exception as e:
            last_err = repr(e)
        time.sleep(2 ** attempt)
    print(f"  FAIL {url} after {retries} retries: {last_err}", file=sys.stderr)
    return False, 0


def main() -> int:
    RAW_BG.mkdir(parents=True, exist_ok=True)
    RAW_PLACE.mkdir(parents=True, exist_ok=True)

    total_bytes = 0
    failures: list[str] = []

    print("=== D1: TIGER block-group ZIPs ===")
    for fips in STATE_FIPS:
        url = BG_URL.format(fips=fips)
        dest = RAW_BG / f"tl_2023_{fips}_bg.zip"
        ok, sz = download_one(url, dest)
        status = "OK" if ok else "FAIL"
        print(f"  [{status}] FIPS {fips}  {sz/1e6:7.2f} MB  {dest.name}")
        if ok:
            total_bytes += sz
        else:
            failures.append(f"bg/{fips}")

    print()
    print("=== D2: TIGER PLACE ZIPs ===")
    for fips in STATE_FIPS:
        url = PLACE_URL.format(fips=fips)
        dest = RAW_PLACE / f"tl_2023_{fips}_place.zip"
        ok, sz = download_one(url, dest)
        status = "OK" if ok else "FAIL"
        print(f"  [{status}] FIPS {fips}  {sz/1e6:7.2f} MB  {dest.name}")
        if ok:
            total_bytes += sz
        else:
            failures.append(f"place/{fips}")

    print()
    print(f"Total downloaded: {total_bytes/1e6:.2f} MB")
    if failures:
        print(f"FAILED: {failures}")
        return 1
    print("All downloads OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
