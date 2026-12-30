"""T7: the daily report that operations reads every morning."""
from __future__ import annotations

import datetime as dt


def build_report(conn, business_date: dt.date, expected: list[str], files: dict) -> dict:
    """T7. The report dict of DATASET.md §5."""
    try:
        report = {
            "business_date":business_date.isoformat(),
            "expected_stores": sorted(expected),
            "ignored_files": sorted(files[i].name for i in files.keys() if i not in expected),
        }

        with conn.cursor() as cur:
            cur.execute("""SELECT store_id FROM urbancart.load_audit
                               WHERE business_date = %s""", (business_date,))
            loaded = sorted(row[0] for row in cur.fetchall())

            cur.execute("""SELECT coalesce(sum(rows_loaded),0), coalesce(sum(rows_rejected),0), coalesce(sum(duplicates),0)
                           FROM urbancart.load_audit
                           WHERE business_date = %s""", (business_date,))
            row = cur.fetchone()
            cur.execute("""SELECT reason, count(*)
                           FROM urbancart.rejects
                           WHERE business_date = %s
                           GROUP BY reason""", (business_date,))
            rejects = dict(sorted(cur.fetchall()))
            cur.execute("""SELECT coalesce(sum(net_amount),0)
                           FROM urbancart.daily_store_sales
                           WHERE business_date = %s""", (business_date,))
            net_amount = cur.fetchall()[0][0]
        conn.commit()

        report["loaded_stores"] = loaded
        report["missing_stores"] = sorted(i for i in expected if i not in loaded)
        report["rows_loaded"] = row[0]
        report["rows_rejected"] = row[1]
        report["duplicates"] = row[2]
        report["rejects_by_reason"] = rejects
        report["net_amount"] = f"{net_amount:.2f}"

        return report
    except Exception:
        conn.rollback()
        raise
