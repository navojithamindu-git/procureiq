"""
ProcureIQ daily pipeline DAG.

Schedule: daily at 06:00 UTC.
Tasks:
  1. ingest        — fetch from USAspending API → staging.stg_contracts
  2. dq_check      — run data quality checks; fail pipeline on ERROR severity
  3. warehouse_load — upsert dims + load fact_spend_awards
"""

from datetime import datetime, timedelta

import psycopg2
from airflow import DAG
from airflow.operators.python import PythonOperator

from ingestion.usaspending_client import run_ingestion
from quality.dq_checks import run_checks
from warehouse.build_dims import run_warehouse_load

# ── Default args ───────────────────────────────────────────────────────────────
default_args = {
    "owner": "procureiq",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
    "email_on_failure": False,
}

# ── DB connection factory (inside container, postgres is the hostname) ─────────
def _get_conn():
    return psycopg2.connect(
        host="postgres",
        port=5432,
        dbname="procureiq",
        user="postgres",
        password="procureiq123",
    )


# ── Task callables ─────────────────────────────────────────────────────────────
def ingest(dag_run_id: str, logical_date: datetime, **_):
    """Fetch one month of contracts ending on the logical_date."""
    end_date = logical_date.strftime("%Y-%m-%d")
    start_date = (logical_date - timedelta(days=30)).strftime("%Y-%m-%d")
    batch_id = dag_run_id

    conn = _get_conn()
    try:
        result = run_ingestion(
            start_date=start_date,
            end_date=end_date,
            batch_id=batch_id,
            db_conn=conn,
        )
    finally:
        conn.close()

    print(f"Ingestion done: {result}")
    return result


def dq_check(dag_run_id: str, **_):
    batch_id = dag_run_id
    conn = _get_conn()
    try:
        result = run_checks(
            batch_id=batch_id,
            db_conn=conn,
            dag_run_id=dag_run_id,
            raise_on_error=True,
        )
    finally:
        conn.close()
    print(f"DQ result: {result}")
    return result


def warehouse_load(dag_run_id: str, **_):
    batch_id = dag_run_id
    conn = _get_conn()
    try:
        result = run_warehouse_load(batch_id=batch_id, db_conn=conn)
    finally:
        conn.close()
    print(f"Warehouse load done: {result}")
    return result


# ── DAG definition ─────────────────────────────────────────────────────────────
with DAG(
    dag_id="procureiq_pipeline",
    default_args=default_args,
    description="USAspending → Staging → DQ → Warehouse daily pipeline",
    schedule="0 6 * * *",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=["procureiq", "etl"],
) as dag:

    t_ingest = PythonOperator(
        task_id="ingest",
        python_callable=ingest,
        op_kwargs={
            "dag_run_id": "{{ run_id }}",
            "logical_date": "{{ logical_date }}",
        },
    )

    t_dq = PythonOperator(
        task_id="dq_check",
        python_callable=dq_check,
        op_kwargs={"dag_run_id": "{{ run_id }}"},
    )

    t_warehouse = PythonOperator(
        task_id="warehouse_load",
        python_callable=warehouse_load,
        op_kwargs={"dag_run_id": "{{ run_id }}"},
    )

    t_ingest >> t_dq >> t_warehouse
