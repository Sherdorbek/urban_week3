"""T1-T2: find the POS files of a business day and decide whether enough stores have arrived."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
import re
import csv

def list_sales_files(landing_dir, business_date: dt.date) -> dict[str, Path]:
    """T1. {store_id: path} of the files that count for this business day (DATASET.md §2)."""
    folder = Path(landing_dir) / "sales" / business_date.isoformat()

    if not folder.exists() or not folder.is_dir():
        return {}

    files = {}
    versions = {}
    for item in folder.iterdir():
        m = re.fullmatch(r"(S\d+)(?:_V(\d+))?\.CSV", item.name, re.IGNORECASE)
        if m is None or not item.is_file() or item.stat().st_size == 0:
            continue

        key = m.group(1).upper()
        value = int(m.group(2) or 1)

        if key in versions and value < versions[key]:
            continue
        versions[key] = value
        files[key] = item

    return files


def expected_stores(landing_dir, business_date: dt.date) -> list[str]:
    """T2. Sorted ids of the stores that are open on this business day (landing/stores.csv)."""
    result = []
    fp = Path(landing_dir) / "stores.csv"
    with open(fp, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            opened = dt.date.fromisoformat(row["opened_on"])
            closed = row["closed_on"]

            if opened <= business_date and (closed == "" or business_date < dt.date.fromisoformat(closed)):
                result.append(row["store_id"])
    return sorted(result)


def sales_ready(landing_dir, business_date: dt.date, min_share: float) -> bool:
    """T2. True when files from at least `min_share` of the expected stores have arrived."""
    expected = expected_stores(landing_dir, business_date)
    if not expected:
        return True

    found = list_sales_files(landing_dir, business_date)
    arrived = 0
    for store in expected:
        if store in found:
            arrived += 1

    return arrived / len(expected) >= min_share
