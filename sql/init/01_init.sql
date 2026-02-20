-- Creates the procureiq database (separate from the airflow database)
-- This script runs automatically when the postgres container first starts
-- via the /docker-entrypoint-initdb.d mount.

CREATE DATABASE procureiq
    WITH
    OWNER = postgres
    ENCODING = 'UTF8'
    LC_COLLATE = 'en_US.utf8'
    LC_CTYPE = 'en_US.utf8'
    TEMPLATE = template0;

\c procureiq

-- Schema separation: raw staging data vs cleaned warehouse data
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS quality;

COMMENT ON SCHEMA staging  IS 'Raw ingest from USAspending API';
COMMENT ON SCHEMA warehouse IS 'Star schema — cleaned, typed, deduplicated';
COMMENT ON SCHEMA quality   IS 'Data quality issue log and run metadata';
