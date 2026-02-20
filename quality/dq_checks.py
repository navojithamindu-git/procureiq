"""
Data quality checks for staging.stg_contracts.

Each check function queries the DB and returns a list of DQ issues.
The run_checks() function executes all checks, logs issues to quality.dq_issues,
and raises an exception if any ERROR-severity issues are found.

Usage from Airflow:
    from quality.dq_checks import run_checks
    run_checks(batch_id="abc123", db_conn=conn)
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg2
import psycopg2.extras

log = logging.getLogger("dq_checks")


@dataclass
class DQIssue:
    check_name: str
    severity: str          # 'ERROR' | 'WARN'
    table_name: str
    column_name: str
    record_count: int
    sample_value: str | None = None


# ── Individual check functions ─────────────────────────────────────────────────

def check_null_award_id(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*) FROM staging.stg_contracts
        WHERE batch_id = %s AND award_id IS NULL
        """,
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count > 0:
        return [DQIssue("null_award_id", "ERROR", "staging.stg_contracts",
                        "award_id", count, None)]
    return []


def check_null_recipient_name(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*) FROM staging.stg_contracts
        WHERE batch_id = %s AND recipient_name IS NULL
        """,
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count > 0:
        return [DQIssue("null_recipient_name", "WARN", "staging.stg_contracts",
                        "recipient_name", count, None)]
    return []


def check_negative_award_amount(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*), MIN(award_amount)::TEXT
        FROM staging.stg_contracts
        WHERE batch_id = %s AND award_amount < 0
        """,
        (batch_id,),
    )
    row = cursor.fetchone()
    count, min_val = row
    if count > 0:
        return [DQIssue("negative_award_amount", "WARN", "staging.stg_contracts",
                        "award_amount", count, min_val)]
    return []


def check_zero_award_amount(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*) FROM staging.stg_contracts
        WHERE batch_id = %s AND (award_amount IS NULL OR award_amount = 0)
        """,
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count > 0:
        return [DQIssue("zero_or_null_award_amount", "WARN", "staging.stg_contracts",
                        "award_amount", count, None)]
    return []


def check_invalid_action_date(cursor, batch_id: str) -> list[DQIssue]:
    """Flag rows where action_date can't be parsed as a date."""
    cursor.execute(
        """
        SELECT COUNT(*), MAX(action_date)
        FROM staging.stg_contracts
        WHERE batch_id = %s
          AND action_date IS NOT NULL
          AND action_date !~ '^\\d{4}-\\d{2}-\\d{2}$'
        """,
        (batch_id,),
    )
    row = cursor.fetchone()
    count, sample = row
    if count > 0:
        return [DQIssue("invalid_action_date_format", "ERROR", "staging.stg_contracts",
                        "action_date", count, sample)]
    return []


def check_null_awarding_agency(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*) FROM staging.stg_contracts
        WHERE batch_id = %s AND awarding_agency_name IS NULL
        """,
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count > 0:
        return [DQIssue("null_awarding_agency", "WARN", "staging.stg_contracts",
                        "awarding_agency_name", count, None)]
    return []


def check_duplicate_award_id(cursor, batch_id: str) -> list[DQIssue]:
    cursor.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT award_id
            FROM staging.stg_contracts
            WHERE batch_id = %s AND award_id IS NOT NULL
            GROUP BY award_id
            HAVING COUNT(*) > 1
        ) dups
        """,
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count > 0:
        # get a sample duplicate
        cursor.execute(
            """
            SELECT award_id FROM staging.stg_contracts
            WHERE batch_id = %s AND award_id IS NOT NULL
            GROUP BY award_id HAVING COUNT(*) > 1
            LIMIT 1
            """,
            (batch_id,),
        )
        sample_row = cursor.fetchone()
        sample = sample_row[0] if sample_row else None
        return [DQIssue("duplicate_award_id", "WARN", "staging.stg_contracts",
                        "award_id", count, sample)]
    return []


def check_total_record_count(cursor, batch_id: str) -> list[DQIssue]:
    """Warn if a batch loaded suspiciously few records."""
    cursor.execute(
        "SELECT COUNT(*) FROM staging.stg_contracts WHERE batch_id = %s",
        (batch_id,),
    )
    count = cursor.fetchone()[0]
    if count == 0:
        return [DQIssue("empty_batch", "ERROR", "staging.stg_contracts",
                        "*", 0, None)]
    if count < 10:
        return [DQIssue("low_record_count", "WARN", "staging.stg_contracts",
                        "*", count, str(count))]
    return []


# ── Orchestrator ───────────────────────────────────────────────────────────────

ALL_CHECKS = [
    check_total_record_count,
    check_null_award_id,
    check_null_recipient_name,
    check_negative_award_amount,
    check_zero_award_amount,
    check_invalid_action_date,
    check_null_awarding_agency,
    check_duplicate_award_id,
]


def run_checks(
    batch_id: str,
    db_conn,
    dag_run_id: str | None = None,
    raise_on_error: bool = True,
) -> dict:
    """
    Run all DQ checks for a given batch_id.
    Writes results to quality.dq_run and quality.dq_issues.
    Returns: {run_id, total_records, failed_records, status, issues}
    """
    cursor = db_conn.cursor()

    # Count records in batch
    cursor.execute(
        "SELECT COUNT(*) FROM staging.stg_contracts WHERE batch_id = %s",
        (batch_id,),
    )
    total_records = cursor.fetchone()[0]

    # Open a DQ run record
    cursor.execute(
        """
        INSERT INTO quality.dq_run (batch_id, dag_run_id, total_records, status)
        VALUES (%s, %s, %s, 'RUNNING')
        RETURNING run_id
        """,
        (batch_id, dag_run_id, total_records),
    )
    run_id = cursor.fetchone()[0]
    db_conn.commit()

    all_issues: list[DQIssue] = []
    for check_fn in ALL_CHECKS:
        try:
            issues = check_fn(cursor, batch_id)
            all_issues.extend(issues)
        except Exception as exc:
            log.error("Check %s raised exception: %s", check_fn.__name__, exc)
            all_issues.append(DQIssue(
                check_name=check_fn.__name__,
                severity="ERROR",
                table_name="staging.stg_contracts",
                column_name="*",
                record_count=0,
                sample_value=str(exc),
            ))

    # Write issues
    if all_issues:
        psycopg2.extras.execute_values(
            cursor,
            """
            INSERT INTO quality.dq_issues
                (run_id, batch_id, table_name, column_name,
                 check_name, severity, record_count, sample_value)
            VALUES %s
            """,
            [
                (run_id, batch_id, i.table_name, i.column_name,
                 i.check_name, i.severity, i.record_count, i.sample_value)
                for i in all_issues
            ],
        )

    error_count = sum(1 for i in all_issues if i.severity == "ERROR")
    status = "FAILED" if error_count > 0 else "PASSED"

    cursor.execute(
        """
        UPDATE quality.dq_run
        SET finished_at = NOW(),
            failed_records = %s,
            status = %s
        WHERE run_id = %s
        """,
        (error_count, status, run_id),
    )
    db_conn.commit()
    cursor.close()

    log.info(
        "DQ run %d | batch=%s | total=%d | issues=%d | errors=%d | status=%s",
        run_id, batch_id, total_records, len(all_issues), error_count, status,
    )

    for issue in all_issues:
        log.warning(
            "[%s] %s on %s.%s — %d records (sample: %s)",
            issue.severity, issue.check_name,
            issue.table_name, issue.column_name,
            issue.record_count, issue.sample_value,
        )

    result = {
        "run_id": run_id,
        "batch_id": batch_id,
        "total_records": total_records,
        "failed_records": error_count,
        "status": status,
        "issues": [(i.check_name, i.severity, i.record_count) for i in all_issues],
    }

    if raise_on_error and error_count > 0:
        raise ValueError(
            f"DQ run {run_id} FAILED — {error_count} ERROR-severity checks. "
            f"See quality.dq_issues where run_id={run_id}."
        )

    return result
