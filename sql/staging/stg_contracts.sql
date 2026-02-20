-- Staging table: raw USAspending contract awards
-- Loaded as-is from the API; no type coercion, everything varchar except amounts.

CREATE TABLE IF NOT EXISTS staging.stg_contracts (
    -- surrogate key for dedup tracking
    stg_id              BIGSERIAL PRIMARY KEY,

    -- USAspending API natural keys
    award_id            VARCHAR(100),
    generated_unique_award_id VARCHAR(200),

    -- Award basics
    award_type          VARCHAR(50),
    type_description    VARCHAR(200),
    category            VARCHAR(50),

    -- Dates (stored as text; parsed in warehouse layer)
    period_of_performance_start_date  VARCHAR(20),
    period_of_performance_current_end_date VARCHAR(20),
    date_signed         VARCHAR(20),
    action_date         VARCHAR(20),

    -- Amounts
    award_amount        NUMERIC(18,2),
    total_obligation    NUMERIC(18,2),
    base_and_all_options_value NUMERIC(18,2),

    -- Supplier / recipient
    recipient_name      VARCHAR(500),
    recipient_unique_id VARCHAR(50),    -- DUNS / UEI
    recipient_uei       VARCHAR(20),
    recipient_parent_name VARCHAR(500),
    recipient_parent_uei  VARCHAR(20),

    -- Business types (pipe-delimited list from API)
    business_types_description VARCHAR(1000),

    -- Agency
    awarding_agency_name       VARCHAR(500),
    awarding_sub_agency_name   VARCHAR(500),
    awarding_office_name       VARCHAR(500),
    funding_agency_name        VARCHAR(500),
    funding_sub_agency_name    VARCHAR(500),

    -- Location
    recipient_location_state_code   VARCHAR(5),
    recipient_location_state_name   VARCHAR(100),
    recipient_location_city_name    VARCHAR(200),
    recipient_location_zip5         VARCHAR(10),
    recipient_location_congressional_code VARCHAR(10),
    recipient_location_country_code VARCHAR(5),
    pop_state_code          VARCHAR(5),     -- place of performance
    pop_state_name          VARCHAR(100),
    pop_city_name           VARCHAR(200),
    pop_zip5                VARCHAR(10),
    pop_congressional_code  VARCHAR(10),
    pop_country_code        VARCHAR(5),

    -- NAICS / PSC codes
    naics_code          VARCHAR(20),
    naics_description   VARCHAR(500),
    product_or_service_code     VARCHAR(20),
    product_or_service_description VARCHAR(500),

    -- ETL metadata
    api_page_fetched    INTEGER,
    batch_id            VARCHAR(50),
    loaded_at           TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stg_contracts_award_id
    ON staging.stg_contracts(award_id);

CREATE INDEX IF NOT EXISTS idx_stg_contracts_batch_id
    ON staging.stg_contracts(batch_id);
