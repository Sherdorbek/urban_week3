"""
UrbanCart daily sales pipeline (Week 3).

Every day at 06:00 Tashkent time, load yesterday's POS files into the warehouse, check the data
quality, publish the mart and write the daily report. Requirements: TASKS.md, T8-T10.

Tasks:   [wait_for_sales, create_tables] >> load_sales >> check_quality >> build_daily_summary >> write_report

Useful imports (Airflow 3):
    import pendulum
    from airflow.sdk import DAG, task, Variable
    from airflow.exceptions import AirflowFailException
    from airflow.providers.standard.sensors.python import PythonSensor
    from airflow.providers.postgres.hooks.postgres import PostgresHook

Your pipeline code is the `urbancart` package in include/ (it's on PYTHONPATH):
    
"""
from __future__ import annotations
import json
import datetime as dt
from zoneinfo import ZoneInfo
from contextlib import closing
from pathlib import Path

import pendulum
from airflow.sdk import DAG, task, Variable
# from airflow.exceptions import AirflowFailException
from airflow.sdk.exceptions import AirflowFailException
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.providers.postgres.hooks.postgres import PostgresHook
from urbancart import files, transform, warehouse, report

TZ = ZoneInfo("Asia/Tashkent")


def get_business_date(logical_date):
    return logical_date.astimezone(TZ).date() - dt.timedelta(days=1)


def get_landing_dir():
    return Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")


def get_conn():
    return PostgresHook(postgres_conn_id="urbancart_dw").get_conn()


def check_ready(logical_date=None):
    share = float(Variable.get("urbancart_min_store_share", default="0.8"))
    return files.sales_ready(get_landing_dir(), get_business_date(logical_date), share)


with DAG(
    dag_id="urbancart_daily",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 2, tz="Asia/Tashkent"),
    end_date=pendulum.datetime(2026, 12, 15, 6, tz="Asia/Tashkent"),
    catchup=True,
    max_active_runs=1,
    default_args={"owner":"data-team", "retries":2, "retry_delay": dt.timedelta(minutes=5)},
    tags=["urbancart"]
) as dag:

    wait = PythonSensor(
        task_id="wait_for_sales",
        python_callable=check_ready,
        mode="reschedule",
        poke_interval=600,
        timeout=3 * 60 * 60,
    )

    @task
    def create_tables():
        with closing(get_conn()) as conn:
            warehouse.create_tables(conn)

    @task
    def load_sales(logical_date=None):

        day = get_business_date(logical_date)
        landing = get_landing_dir()
        expected = files.expected_stores(landing, day)
        catalog = transform.load_catalog(landing)

        batches = {}
        for store, path in files.list_sales_files(landing, day).items():
            if store in expected:
                batches[store] = transform.read_sales_file(path, day, catalog)

        with closing(get_conn()) as conn:
            warehouse.load_sales(conn, day, batches)

        rows = sum(len(b.rows) for b in batches.values())
        return {"business_date": day.isoformat(), "stores": len(batches), "rows_loaded": rows}

    @task
    def check_quality(logical_date=None):

        day = get_business_date(logical_date)
        max_rate = float(Variable.get("urbancart_max_reject_rate", default="0.05"))

        with closing(get_conn()) as conn:
            problems = warehouse.check_quality(conn, day, max_rate)

        if problems:
            raise AirflowFailException(f"Quality check failed for {day}: {problems}")

    @task
    def build_daily_summary(logical_date=None):
        with closing(get_conn()) as conn:
            warehouse.build_daily_summary(conn, get_business_date(logical_date))

    @task
    def write_report(logical_date=None):

        day = get_business_date(logical_date)
        landing = get_landing_dir()
        reports_dir = Path(Variable.get("urbancart_reports_dir", default="/opt/airflow/reports"))

        with closing(get_conn()) as conn:
            data = report.build_report(
                conn,
                day,
                files.expected_stores(landing, day),
                files.list_sales_files(landing, day),
            )

        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / f"{day.isoformat()}.json").write_text(json.dumps(data, indent=2))

    tables = create_tables()
    [wait, tables] >> load_sales() >> check_quality() >> build_daily_summary() >> write_report()


