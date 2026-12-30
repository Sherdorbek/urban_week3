"""T4: read one POS file into valid rows and rejects."""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import parsing


@dataclass
class Batch:
    """The result of reading one POS file (given: don't change it)."""
    file_name: str
    rows: list[dict] = field(default_factory=list)       # valid, de-duplicated lines
    rejects: list[tuple[int, str]] = field(default_factory=list)   # (line_number, reason)
    rows_read: int = 0
    duplicates: int = 0


def load_catalog(landing_dir) -> dict[str, str]:
    """sku -> unit ('pcs' or 'kg'). Given."""
    with open(Path(landing_dir) / "catalog" / "products.csv", newline="", encoding="utf-8") as f:
        return {r["sku"].strip().upper(): r["unit"].strip() for r in csv.DictReader(f)}


def read_sales_file(path, business_date: dt.date, catalog: dict[str, str]) -> Batch:
    """T4. Read one POS file: valid de-duplicated rows, rejects with line numbers (DATASET.md §2)."""
    path = Path(path)
    batch = Batch(file_name=path.name)
    added_rows = set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = f.readline()
        delim = ";" if ";" in header else ","
        f.seek(0)
        reader = csv.DictReader(f, delimiter=delim)
        for r in reader:
            line = reader.line_num
            batch.rows_read += 1
            newr = {}
            newr["receipt_id"] = r["receipt_id"]
            newr["line_no"] = int(r["line_no"])
            newr["payment"] = r["payment"].upper()

            try:
                newr["sold_at"] = parsing.parse_sold_at(r["sold_at"])
            except ValueError:
                batch.rejects.append((line, 'BAD_TIMESTAMP'))
                continue

            bd = parsing.business_date_of(newr["sold_at"])
            if bd != business_date:
                batch.rejects.append((line, 'WRONG_DATE'))
                continue

            newr["sku"] = r["sku"].replace(" ", "").upper()
            if newr["sku"] not in catalog:
                batch.rejects.append((line, 'UNKNOWN_SKU'))
                continue

            try:
                newr["qty"] = parsing.parse_qty(r["qty"], catalog[newr["sku"]])
            except ValueError:
                batch.rejects.append((line, 'BAD_QTY'))
                continue

            try:
                newr["unit_price"] = parsing.parse_price(r["unit_price"])
            except ValueError:
                batch.rejects.append((line, 'BAD_PRICE'))
                continue

            try:
                newr["discount"] = parsing.parse_discount(r["discount"])
            except ValueError:
                batch.rejects.append((line, 'BAD_DISCOUNT'))
                continue

            if (newr["receipt_id"], newr["line_no"]) in added_rows:
                batch.duplicates += 1
            else:
                added_rows.add((newr["receipt_id"], newr["line_no"]))
                newr["amount"] = (newr["qty"]*newr["unit_price"]*(1 - newr["discount"])).quantize(Decimal("0.01"), ROUND_HALF_UP)
                batch.rows.append(newr)

    return batch
