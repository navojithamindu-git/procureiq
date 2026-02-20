-- dim_agency: awarding + funding agency hierarchy

CREATE TABLE IF NOT EXISTS warehouse.dim_agency (
    agency_key          SERIAL PRIMARY KEY,
    agency_name         VARCHAR(500) NOT NULL,
    sub_agency_name     VARCHAR(500),
    office_name         VARCHAR(500),
    agency_type         VARCHAR(20) NOT NULL  -- 'AWARDING' | 'FUNDING'
);

-- Unknown sentinel
INSERT INTO warehouse.dim_agency
    (agency_key, agency_name, sub_agency_name, office_name, agency_type)
VALUES
    (-1, 'Unknown Agency', NULL, NULL, 'AWARDING')
ON CONFLICT DO NOTHING;

CREATE UNIQUE INDEX IF NOT EXISTS uidx_dim_agency_natural
    ON warehouse.dim_agency(agency_name, COALESCE(sub_agency_name,''), COALESCE(office_name,''), agency_type);
