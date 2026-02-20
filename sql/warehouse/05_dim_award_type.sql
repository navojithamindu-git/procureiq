-- dim_award_type: contract/award type + NAICS/PSC classification

CREATE TABLE IF NOT EXISTS warehouse.dim_award_type (
    award_type_key          SERIAL PRIMARY KEY,
    award_type_code         VARCHAR(50),
    award_type_description  VARCHAR(200),
    category                VARCHAR(50),        -- e.g. 'contract', 'grant'
    naics_code              VARCHAR(20),
    naics_description       VARCHAR(500),
    psc_code                VARCHAR(20),
    psc_description         VARCHAR(500)
);

-- Unknown sentinel
INSERT INTO warehouse.dim_award_type
    (award_type_key, award_type_code, award_type_description, category,
     naics_code, naics_description, psc_code, psc_description)
VALUES
    (-1, 'UNK', 'Unknown', 'Unknown', NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

CREATE UNIQUE INDEX IF NOT EXISTS uidx_dim_award_type_natural
    ON warehouse.dim_award_type(
        COALESCE(award_type_code,''),
        COALESCE(naics_code,''),
        COALESCE(psc_code,'')
    );
