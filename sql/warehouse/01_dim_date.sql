-- dim_date: pre-generated calendar dimension
-- Key -1 = "Unknown / Not Applicable"

CREATE TABLE IF NOT EXISTS warehouse.dim_date (
    date_key        INTEGER PRIMARY KEY,   -- YYYYMMDD integer
    full_date       DATE NOT NULL,
    year            SMALLINT NOT NULL,
    quarter         SMALLINT NOT NULL,     -- 1-4
    quarter_label   VARCHAR(10) NOT NULL,  -- e.g. 'Q1 FY25'
    month           SMALLINT NOT NULL,     -- 1-12
    month_name      VARCHAR(10) NOT NULL,
    month_short     VARCHAR(3)  NOT NULL,
    week_of_year    SMALLINT NOT NULL,
    day_of_month    SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,     -- 1=Mon, 7=Sun (ISO)
    day_name        VARCHAR(10) NOT NULL,
    is_weekend      BOOLEAN NOT NULL,
    fiscal_year     SMALLINT NOT NULL,     -- US govt FY: Oct–Sep
    fiscal_quarter  SMALLINT NOT NULL
);

-- Unknown sentinel row
INSERT INTO warehouse.dim_date VALUES (
    -1, '1900-01-01', 1900, 1, 'Q1 FY00', 1, 'Unknown', 'Unk',
    1, 1, 1, 'Unknown', FALSE, 1900, 1
) ON CONFLICT DO NOTHING;
