-- =============================================================
-- ProcureIQ — Power BI Optimisation Views
-- Run once against the procureiq database before importing
-- tables into Power BI Desktop.
--
-- Why views?
--   dim_agency is a role-playing dimension: it serves as both
--   Awarding Agency and Funding Agency in the fact table.
--   Power BI only allows ONE active relationship per table pair,
--   so we expose two filtered views that each get their own
--   active relationship in the semantic model.
-- =============================================================


-- ── 1. Awarding Agency (active relationship target) ───────────
CREATE OR REPLACE VIEW warehouse.vw_pbi_awarding_agency AS
SELECT
    agency_key,
    agency_name        AS awarding_agency,
    sub_agency_name    AS awarding_sub_agency,
    office_name        AS awarding_office
FROM warehouse.dim_agency
WHERE agency_type = 'AWARDING';


-- ── 2. Funding Agency (active relationship target) ────────────
CREATE OR REPLACE VIEW warehouse.vw_pbi_funding_agency AS
SELECT
    agency_key,
    agency_name        AS funding_agency,
    sub_agency_name    AS funding_sub_agency
FROM warehouse.dim_agency
WHERE agency_type = 'FUNDING';


-- ── 3. Flat fact view (optional — useful for quick ad-hoc) ────
--   Pre-joins the most commonly sliced dim attributes so analysts
--   can explore without building relationships manually.
CREATE OR REPLACE VIEW warehouse.vw_pbi_spend_flat AS
SELECT
    f.award_key,
    f.award_id,

    -- Date attributes (using start_date as primary calendar axis)
    dd_start.full_date          AS start_date,
    dd_start.year               AS start_year,
    dd_start.fiscal_year        AS fiscal_year,
    dd_start.fiscal_quarter     AS fiscal_quarter,
    dd_start.quarter_label      AS fiscal_quarter_label,
    dd_start.month              AS start_month,
    dd_start.month_short        AS start_month_short,

    -- Supplier
    s.supplier_name,
    s.parent_name               AS supplier_parent,
    s.state_code                AS supplier_state,
    s.country_code              AS supplier_country,
    s.business_types,

    -- Awarding agency
    aa.awarding_agency,
    aa.awarding_sub_agency,
    aa.awarding_office,

    -- Funding agency
    fa.funding_agency,
    fa.funding_sub_agency,

    -- Place of performance
    loc.state_code              AS pop_state_code,
    loc.state_name              AS pop_state_name,
    loc.city_name               AS pop_city,
    loc.country_code            AS pop_country,
    loc.congressional_code,

    -- Award classification
    at.award_type_code,
    at.award_type_description,
    at.category                 AS award_category,
    at.naics_code,
    at.naics_description,
    at.psc_code,
    at.psc_description,

    -- Measures
    f.award_amount,
    f.total_obligation,
    f.base_and_all_options

FROM warehouse.fact_spend_awards f

LEFT JOIN warehouse.dim_date          dd_start ON f.start_date_key      = dd_start.date_key
LEFT JOIN warehouse.dim_supplier      s        ON f.supplier_key         = s.supplier_key
LEFT JOIN warehouse.vw_pbi_awarding_agency aa  ON f.awarding_agency_key = aa.agency_key
LEFT JOIN warehouse.vw_pbi_funding_agency  fa  ON f.funding_agency_key  = fa.agency_key
LEFT JOIN warehouse.dim_location      loc      ON f.pop_location_key     = loc.location_key
LEFT JOIN warehouse.dim_award_type    at       ON f.award_type_key       = at.award_type_key

-- Exclude sentinel "Unknown" rows from the flat view
WHERE f.supplier_key != -1
  AND f.awarding_agency_key != -1;
