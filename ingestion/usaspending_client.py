"""
USAspending API client — fetches federal contract awards and loads to staging.

API reference: https://api.usaspending.gov/api/v2/search/spending_by_award/
No auth required.

Usage (standalone):
    python usaspending_client.py --start-date 2024-01-01 --end-date 2024-03-31

Usage (from Airflow DAG):
    from ingestion.usaspending_client import run_ingestion
    run_ingestion(start_date="2024-01-01", end_date="2024-03-31", batch_id="dag_run_xyz")
"""

import argparse
import logging
import time
import uuid
from datetime import datetime

import psycopg2
import requests
from psycopg2.extras import execute_values

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
log = logging.getLogger("usaspending_client")

# ── Constants ──────────────────────────────────────────────────────────────────
API_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
PAGE_SIZE = 100        # max allowed by USAspending
MAX_PAGES = 100        # safety cap (~10 000 records per run)
RETRY_LIMIT = 3
RETRY_BACKOFF = 5      # seconds

# Fields we request from the API
FIELDS = [
    "Award ID",
    "Award Type",
    "Type Description",
    "Category",
    "Start Date",
    "End Date",
    "Last Date to Order",
    "Award Amount",
    "Total Outlays",
    "Description",
    "def_codes",
    "COVID-19 Obligations",
    "COVID-19 Outlays",
    "Infrastructure Obligations",
    "Infrastructure Outlays",
    "Awarding Agency",
    "Awarding Sub Agency",
    "Awarding Office",
    "Funding Agency",
    "Funding Sub Agency",
    "Recipient Name",
    "Recipient UEI",
    "Recipient DUNS",
    "recipient_id",
    "Recipient Parent Name",
    "Recipient Parent DUNS",
    "Recipient Parent UEI",
    "Recipient Location",
    "Primary Place of Performance",
    "Action Date",
    "Date Signed",
    "Accounts Funding This Award",
    "Base Obligation Date",
    "NAICS Code",
    "NAICS Description",
    "PSC Code",
    "PSC Description",
    "Generated Unique Award ID",
    "Base and All Options Value",
    "Total Obligation",
    "Business Types",
]


def _build_payload(start_date: str, end_date: str, page: int) -> dict:
    return {
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],  # definitive contracts
            "time_period": [
                {"start_date": start_date, "end_date": end_date}
            ],
        },
        "fields": FIELDS,
        "page": page,
        "limit": PAGE_SIZE,
        "sort": "Award Amount",
        "order": "desc",
        "subawards": False,
    }


def _fetch_page(start_date: str, end_date: str, page: int) -> dict | None:
    payload = _build_payload(start_date, end_date, page)
    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            resp = requests.post(API_URL, json=payload, timeout=60)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as exc:
            log.warning("Page %d attempt %d failed: %s", page, attempt, exc)
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_BACKOFF * attempt)
    log.error("Page %d failed after %d attempts — skipping", page, RETRY_LIMIT)
    return None


def _extract_str(record: dict, key: str) -> str | None:
    val = record.get(key)
    if val is None:
        return None
    return str(val).strip() or None


def _extract_location(loc: dict | None, field: str) -> str | None:
    if not loc:
        return None
    return loc.get(field) or None


def _extract_amount(record: dict, key: str) -> float | None:
    val = record.get(key)
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


def _map_record(record: dict, page_num: int, batch_id: str) -> tuple:
    loc_recip = record.get("Recipient Location") or {}
    loc_pop = record.get("Primary Place of Performance") or {}

    return (
        _extract_str(record, "Award ID"),
        _extract_str(record, "Generated Unique Award ID"),
        _extract_str(record, "Award Type"),
        _extract_str(record, "Type Description"),
        _extract_str(record, "Category"),
        _extract_str(record, "Start Date"),
        _extract_str(record, "End Date"),
        _extract_str(record, "Date Signed"),
        _extract_str(record, "Action Date"),
        _extract_amount(record, "Award Amount"),
        _extract_amount(record, "Total Obligation"),
        _extract_amount(record, "Base and All Options Value"),
        _extract_str(record, "Recipient Name"),
        _extract_str(record, "Recipient DUNS"),
        _extract_str(record, "Recipient UEI"),
        _extract_str(record, "Recipient Parent Name"),
        _extract_str(record, "Recipient Parent UEI"),
        _extract_str(record, "Business Types"),
        _extract_str(record, "Awarding Agency"),
        _extract_str(record, "Awarding Sub Agency"),
        _extract_str(record, "Awarding Office"),
        _extract_str(record, "Funding Agency"),
        _extract_str(record, "Funding Sub Agency"),
        _extract_location(loc_recip, "state_code"),
        _extract_location(loc_recip, "state_name"),
        _extract_location(loc_recip, "city_name"),
        _extract_location(loc_recip, "zip5"),
        _extract_location(loc_recip, "congressional_code"),
        _extract_location(loc_recip, "country_code"),
        _extract_location(loc_pop, "state_code"),
        _extract_location(loc_pop, "state_name"),
        _extract_location(loc_pop, "city_name"),
        _extract_location(loc_pop, "zip5"),
        _extract_location(loc_pop, "congressional_code"),
        _extract_location(loc_pop, "country_code"),
        _extract_str(record, "NAICS Code"),
        _extract_str(record, "NAICS Description"),
        _extract_str(record, "PSC Code"),
        _extract_str(record, "PSC Description"),
        page_num,
        batch_id,
    )


INSERT_SQL = """
    INSERT INTO staging.stg_contracts (
        award_id, generated_unique_award_id,
        award_type, type_description, category,
        period_of_performance_start_date, period_of_performance_current_end_date,
        date_signed, action_date,
        award_amount, total_obligation, base_and_all_options_value,
        recipient_name, recipient_unique_id, recipient_uei,
        recipient_parent_name, recipient_parent_uei,
        business_types_description,
        awarding_agency_name, awarding_sub_agency_name, awarding_office_name,
        funding_agency_name, funding_sub_agency_name,
        recipient_location_state_code, recipient_location_state_name,
        recipient_location_city_name, recipient_location_zip5,
        recipient_location_congressional_code, recipient_location_country_code,
        pop_state_code, pop_state_name, pop_city_name, pop_zip5,
        pop_congressional_code, pop_country_code,
        naics_code, naics_description,
        product_or_service_code, product_or_service_description,
        api_page_fetched, batch_id
    ) VALUES %s
    ON CONFLICT DO NOTHING
"""


def get_db_connection() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host="localhost",
        port=5432,
        dbname="procureiq",
        user="postgres",
        password="procureiq123",
    )


def run_ingestion(
    start_date: str,
    end_date: str,
    batch_id: str | None = None,
    db_conn=None,
) -> dict:
    """
    Fetch contracts from USAspending API and insert into staging.stg_contracts.

    Returns a summary dict: {batch_id, pages_fetched, records_inserted}.
    """
    if batch_id is None:
        batch_id = f"manual_{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"

    log.info("Starting ingestion | batch=%s | %s → %s", batch_id, start_date, end_date)

    close_conn = db_conn is None
    if db_conn is None:
        db_conn = get_db_connection()

    total_inserted = 0
    pages_fetched = 0

    try:
        cursor = db_conn.cursor()

        for page in range(1, MAX_PAGES + 1):
            log.info("Fetching page %d ...", page)
            data = _fetch_page(start_date, end_date, page)

            if data is None:
                log.warning("Page %d returned no data — stopping.", page)
                break

            results = data.get("results", [])
            if not results:
                log.info("No more results on page %d — done.", page)
                break

            rows = [_map_record(r, page, batch_id) for r in results]
            execute_values(cursor, INSERT_SQL, rows)
            db_conn.commit()

            total_inserted += len(rows)
            pages_fetched += 1
            log.info("Page %d: inserted %d rows (total so far: %d)", page, len(rows), total_inserted)

            # Respect the API's pagination metadata
            page_meta = data.get("page_metadata", {})
            if not page_meta.get("hasNext", False):
                log.info("API reports no more pages.")
                break

            time.sleep(0.5)  # polite delay

        cursor.close()

    finally:
        if close_conn:
            db_conn.close()

    log.info("Ingestion complete | batch=%s | pages=%d | rows=%d",
             batch_id, pages_fetched, total_inserted)

    return {
        "batch_id": batch_id,
        "pages_fetched": pages_fetched,
        "records_inserted": total_inserted,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="USAspending contract ingestion")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--batch-id", default=None)
    args = parser.parse_args()

    result = run_ingestion(
        start_date=args.start_date,
        end_date=args.end_date,
        batch_id=args.batch_id,
    )
    print(result)
