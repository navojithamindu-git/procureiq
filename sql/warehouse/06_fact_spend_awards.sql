-- fact_spend_awards: grain = one row per contract award
-- All FKs default to -1 (Unknown) if dim lookup fails.

CREATE TABLE IF NOT EXISTS warehouse.fact_spend_awards (
    award_key           BIGSERIAL PRIMARY KEY,

    -- Natural business key (from USAspending)
    award_id            VARCHAR(100) NOT NULL,
    generated_unique_award_id VARCHAR(200),

    -- Foreign keys → dimension tables
    action_date_key     INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_date(date_key),
    signed_date_key     INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_date(date_key),
    start_date_key      INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_date(date_key),
    end_date_key        INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_date(date_key),

    supplier_key        INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_supplier(supplier_key),

    awarding_agency_key INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_agency(agency_key),
    funding_agency_key  INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_agency(agency_key),

    pop_location_key    INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_location(location_key),

    award_type_key      INTEGER NOT NULL DEFAULT -1
        REFERENCES warehouse.dim_award_type(award_type_key),

    -- Measures
    award_amount            NUMERIC(18,2),
    total_obligation        NUMERIC(18,2),
    base_and_all_options    NUMERIC(18,2),

    -- ETL metadata
    batch_id            VARCHAR(50),
    loaded_at           TIMESTAMP DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uidx_fact_spend_awards_id
    ON warehouse.fact_spend_awards(award_id);

CREATE INDEX IF NOT EXISTS idx_fact_action_date
    ON warehouse.fact_spend_awards(action_date_key);

CREATE INDEX IF NOT EXISTS idx_fact_supplier
    ON warehouse.fact_spend_awards(supplier_key);

CREATE INDEX IF NOT EXISTS idx_fact_awarding_agency
    ON warehouse.fact_spend_awards(awarding_agency_key);

CREATE INDEX IF NOT EXISTS idx_fact_pop_location
    ON warehouse.fact_spend_awards(pop_location_key);
