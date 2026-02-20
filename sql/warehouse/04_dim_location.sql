-- dim_location: place of performance

CREATE TABLE IF NOT EXISTS warehouse.dim_location (
    location_key        SERIAL PRIMARY KEY,
    state_code          VARCHAR(5),
    state_name          VARCHAR(100),
    city_name           VARCHAR(200),
    zip5                VARCHAR(10),
    congressional_code  VARCHAR(10),
    country_code        VARCHAR(5)
);

-- Unknown sentinel
INSERT INTO warehouse.dim_location
    (location_key, state_code, state_name, city_name, zip5, congressional_code, country_code)
VALUES
    (-1, NULL, NULL, NULL, NULL, NULL, NULL)
ON CONFLICT DO NOTHING;

CREATE UNIQUE INDEX IF NOT EXISTS uidx_dim_location_natural
    ON warehouse.dim_location(
        COALESCE(state_code,''),
        COALESCE(city_name,''),
        COALESCE(zip5,''),
        COALESCE(country_code,'')
    );
