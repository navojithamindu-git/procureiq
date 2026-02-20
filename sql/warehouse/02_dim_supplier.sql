-- dim_supplier: one row per unique recipient (supplier/vendor)
-- SCD Type 1 (overwrite on change — suits portfolio demo)

CREATE TABLE IF NOT EXISTS warehouse.dim_supplier (
    supplier_key        SERIAL PRIMARY KEY,
    recipient_uei       VARCHAR(20),       -- Unique Entity Identifier (modern)
    recipient_duns      VARCHAR(50),       -- legacy DUNS
    supplier_name       VARCHAR(500) NOT NULL,
    parent_name         VARCHAR(500),
    parent_uei          VARCHAR(20),
    business_types      VARCHAR(1000),     -- pipe-delimited
    state_code          VARCHAR(5),
    state_name          VARCHAR(100),
    city_name           VARCHAR(200),
    zip5                VARCHAR(10),
    country_code        VARCHAR(5),
    updated_at          TIMESTAMP DEFAULT NOW()
);

-- Unknown sentinel
INSERT INTO warehouse.dim_supplier
    (supplier_key, recipient_uei, recipient_duns, supplier_name,
     parent_name, parent_uei, business_types,
     state_code, state_name, city_name, zip5, country_code)
VALUES
    (-1, 'UNKNOWN', 'UNKNOWN', 'Unknown Supplier',
     NULL, NULL, NULL,
     NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

CREATE UNIQUE INDEX IF NOT EXISTS uidx_dim_supplier_uei
    ON warehouse.dim_supplier(recipient_uei)
    WHERE recipient_uei IS NOT NULL;
