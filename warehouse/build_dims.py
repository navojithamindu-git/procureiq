"""
Warehouse dimension and fact builder.

Reads from staging.stg_contracts and upserts into warehouse.dim_* tables,
then populates warehouse.fact_spend_awards.

Usage from Airflow:
    from warehouse.build_dims import run_warehouse_load
    run_warehouse_load(batch_id="abc123", db_conn=conn)
"""

import logging

log = logging.getLogger("warehouse_builder")


# ── Date dimension population ──────────────────────────────────────────────────

POPULATE_DIM_DATE_SQL = """
INSERT INTO warehouse.dim_date (
    date_key, full_date, year, quarter, quarter_label,
    month, month_name, month_short, week_of_year,
    day_of_month, day_of_week, day_name,
    is_weekend, fiscal_year, fiscal_quarter
)
SELECT DISTINCT
    TO_CHAR(d, 'YYYYMMDD')::INTEGER,
    d,
    EXTRACT(YEAR FROM d)::SMALLINT,
    EXTRACT(QUARTER FROM d)::SMALLINT,
    'Q' || EXTRACT(QUARTER FROM d)::TEXT || ' FY' ||
        CASE WHEN EXTRACT(MONTH FROM d) >= 10
             THEN (EXTRACT(YEAR FROM d) + 1)::TEXT
             ELSE EXTRACT(YEAR FROM d)::TEXT END,
    EXTRACT(MONTH FROM d)::SMALLINT,
    TO_CHAR(d, 'Month'),
    TO_CHAR(d, 'Mon'),
    EXTRACT(WEEK FROM d)::SMALLINT,
    EXTRACT(DAY FROM d)::SMALLINT,
    EXTRACT(ISODOW FROM d)::SMALLINT,
    TO_CHAR(d, 'Day'),
    EXTRACT(ISODOW FROM d) IN (6, 7),
    CASE WHEN EXTRACT(MONTH FROM d) >= 10
         THEN (EXTRACT(YEAR FROM d) + 1)::SMALLINT
         ELSE EXTRACT(YEAR FROM d)::SMALLINT END,
    CASE WHEN EXTRACT(MONTH FROM d) IN (10, 11, 12) THEN 1
         WHEN EXTRACT(MONTH FROM d) IN (1, 2, 3)    THEN 2
         WHEN EXTRACT(MONTH FROM d) IN (4, 5, 6)    THEN 3
         ELSE 4 END::SMALLINT
FROM (
    SELECT GENERATE_SERIES(
        MIN(period_of_performance_start_date::DATE),
        MAX(period_of_performance_current_end_date::DATE),
        '1 day'::INTERVAL
    )::DATE AS d
    FROM staging.stg_contracts
    WHERE batch_id = %(batch_id)s
      AND period_of_performance_start_date ~ '^\\d{4}-\\d{2}-\\d{2}$'
) dates
ON CONFLICT (date_key) DO NOTHING;
"""

UPSERT_DIM_SUPPLIER_SQL = """
INSERT INTO warehouse.dim_supplier (
    recipient_uei, recipient_duns, supplier_name,
    parent_name, parent_uei, business_types,
    state_code, state_name, city_name, zip5, country_code
)
SELECT DISTINCT ON (COALESCE(recipient_uei, recipient_name))
    recipient_uei,
    recipient_unique_id,
    recipient_name,
    recipient_parent_name,
    recipient_parent_uei,
    business_types_description,
    recipient_location_state_code,
    recipient_location_state_name,
    recipient_location_city_name,
    recipient_location_zip5,
    recipient_location_country_code
FROM staging.stg_contracts
WHERE batch_id = %(batch_id)s
  AND recipient_name IS NOT NULL
ORDER BY COALESCE(recipient_uei, recipient_name), stg_id DESC
ON CONFLICT (recipient_uei)
    WHERE recipient_uei IS NOT NULL
DO NOTHING;
"""

UPSERT_DIM_AGENCY_SQL = """
INSERT INTO warehouse.dim_agency (agency_name, sub_agency_name, office_name, agency_type)
SELECT DISTINCT
    awarding_agency_name,
    awarding_sub_agency_name,
    awarding_office_name,
    'AWARDING'
FROM staging.stg_contracts
WHERE batch_id = %(batch_id)s AND awarding_agency_name IS NOT NULL
UNION
SELECT DISTINCT
    funding_agency_name,
    funding_sub_agency_name,
    NULL,
    'FUNDING'
FROM staging.stg_contracts
WHERE batch_id = %(batch_id)s AND funding_agency_name IS NOT NULL
ON CONFLICT (agency_name,
             COALESCE(sub_agency_name,''),
             COALESCE(office_name,''),
             agency_type)
DO NOTHING;
"""

UPSERT_DIM_LOCATION_SQL = """
INSERT INTO warehouse.dim_location (
    state_code, state_name, city_name, zip5,
    congressional_code, country_code
)
SELECT DISTINCT
    pop_state_code,
    pop_state_name,
    pop_city_name,
    pop_zip5,
    pop_congressional_code,
    pop_country_code
FROM staging.stg_contracts
WHERE batch_id = %(batch_id)s
ON CONFLICT (
    COALESCE(state_code,''),
    COALESCE(city_name,''),
    COALESCE(zip5,''),
    COALESCE(country_code,'')
) DO NOTHING;
"""

UPSERT_DIM_AWARD_TYPE_SQL = """
INSERT INTO warehouse.dim_award_type (
    award_type_code, award_type_description, category,
    naics_code, naics_description,
    psc_code, psc_description
)
SELECT DISTINCT
    award_type,
    type_description,
    category,
    naics_code,
    naics_description,
    product_or_service_code,
    product_or_service_description
FROM staging.stg_contracts
WHERE batch_id = %(batch_id)s
ON CONFLICT (
    COALESCE(award_type_code,''),
    COALESCE(naics_code,''),
    COALESCE(psc_code,'')
) DO NOTHING;
"""

LOAD_FACT_SQL = """
WITH deduped AS (
    -- Pick the highest stg_id (latest loaded) for each award_id
    SELECT DISTINCT ON (award_id) *
    FROM staging.stg_contracts
    WHERE batch_id = %(batch_id)s
      AND award_id IS NOT NULL
    ORDER BY award_id, stg_id DESC
)
INSERT INTO warehouse.fact_spend_awards (
    award_id, generated_unique_award_id,
    action_date_key, signed_date_key,
    start_date_key, end_date_key,
    supplier_key,
    awarding_agency_key, funding_agency_key,
    pop_location_key, award_type_key,
    award_amount, total_obligation, base_and_all_options,
    batch_id
)
SELECT
    s.award_id,
    s.generated_unique_award_id,

    -- action_date key (falls back to start_date when action_date is empty)
    COALESCE(
        CASE WHEN s.action_date ~ '^\\d{4}-\\d{2}-\\d{2}$'
             THEN (SELECT date_key FROM warehouse.dim_date WHERE full_date = s.action_date::DATE LIMIT 1)
        END,
        (SELECT date_key FROM warehouse.dim_date
         WHERE full_date = s.period_of_performance_start_date::DATE LIMIT 1),
        -1),

    -- signed_date key (falls back to start_date when date_signed is empty)
    COALESCE(
        CASE WHEN s.date_signed ~ '^\\d{4}-\\d{2}-\\d{2}$'
             THEN (SELECT date_key FROM warehouse.dim_date WHERE full_date = s.date_signed::DATE LIMIT 1)
        END,
        (SELECT date_key FROM warehouse.dim_date
         WHERE full_date = s.period_of_performance_start_date::DATE LIMIT 1),
        -1),

    -- start_date key
    COALESCE(
        (SELECT date_key FROM warehouse.dim_date
         WHERE full_date = s.period_of_performance_start_date::DATE LIMIT 1), -1),

    -- end_date key
    COALESCE(
        (SELECT date_key FROM warehouse.dim_date
         WHERE full_date = s.period_of_performance_current_end_date::DATE LIMIT 1), -1),

    -- supplier key
    COALESCE(
        (SELECT supplier_key FROM warehouse.dim_supplier
         WHERE recipient_uei = s.recipient_uei LIMIT 1),
        (SELECT supplier_key FROM warehouse.dim_supplier
         WHERE supplier_name = s.recipient_name LIMIT 1),
        -1),

    -- awarding agency key
    COALESCE(
        (SELECT agency_key FROM warehouse.dim_agency
         WHERE agency_name = s.awarding_agency_name
           AND COALESCE(sub_agency_name,'') = COALESCE(s.awarding_sub_agency_name,'')
           AND agency_type = 'AWARDING' LIMIT 1), -1),

    -- funding agency key
    COALESCE(
        (SELECT agency_key FROM warehouse.dim_agency
         WHERE agency_name = s.funding_agency_name
           AND agency_type = 'FUNDING' LIMIT 1), -1),

    -- place of performance location key
    COALESCE(
        (SELECT location_key FROM warehouse.dim_location
         WHERE COALESCE(state_code,'') = COALESCE(s.pop_state_code,'')
           AND COALESCE(city_name,'')  = COALESCE(s.pop_city_name,'')
           AND COALESCE(zip5,'')       = COALESCE(s.pop_zip5,'')
           AND COALESCE(country_code,'') = COALESCE(s.pop_country_code,'') LIMIT 1), -1),

    -- award type key
    COALESCE(
        (SELECT award_type_key FROM warehouse.dim_award_type
         WHERE COALESCE(award_type_code,'') = COALESCE(s.award_type,'')
           AND COALESCE(naics_code,'') = COALESCE(s.naics_code,'')
           AND COALESCE(psc_code,'')   = COALESCE(s.product_or_service_code,'') LIMIT 1), -1),

    s.award_amount,
    s.total_obligation,
    s.base_and_all_options_value,
    s.batch_id

FROM deduped s

ON CONFLICT (award_id) DO UPDATE SET
    total_obligation    = EXCLUDED.total_obligation,
    base_and_all_options = EXCLUDED.base_and_all_options,
    loaded_at           = NOW();
"""


def run_warehouse_load(batch_id: str, db_conn) -> dict:
    """
    Upsert all dimension tables then load fact_spend_awards for a given batch.
    Returns row counts for each table touched.
    """
    cursor = db_conn.cursor()
    params = {"batch_id": batch_id}
    counts = {}

    steps = [
        ("dim_date",       POPULATE_DIM_DATE_SQL),
        ("dim_supplier",   UPSERT_DIM_SUPPLIER_SQL),
        ("dim_agency",     UPSERT_DIM_AGENCY_SQL),
        ("dim_location",   UPSERT_DIM_LOCATION_SQL),
        ("dim_award_type", UPSERT_DIM_AWARD_TYPE_SQL),
        ("fact_spend_awards", LOAD_FACT_SQL),
    ]

    for table, sql in steps:
        log.info("Loading %s ...", table)
        cursor.execute(sql, params)
        counts[table] = cursor.rowcount
        db_conn.commit()
        log.info("  → %d rows affected", cursor.rowcount)

    cursor.close()
    log.info("Warehouse load complete for batch %s: %s", batch_id, counts)
    return counts
