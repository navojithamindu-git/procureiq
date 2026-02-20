# ProcureIQ

A procurement spend data warehouse and Power BI semantic model built on US federal contract data.

Built to demonstrate end-to-end data engineering skills aligned with the **Sysco LABS Data Engineer** role:
orchestrated ETL, dimensional modelling, data quality, and self-service BI.

---

## Architecture

```
USAspending.gov API
       │
       ▼
  Python ETL (ingestion/)
       │  usaspending_client.py
       ▼
  PostgreSQL 15
  ├── staging.stg_contracts      ← raw landing zone
  └── warehouse/                 ← star schema
      ├── dim_date               (26 163 rows)
      ├── dim_supplier           (5 060 rows)
      ├── dim_agency             (role-playing dim)
      ├── dim_location           (2 582 rows)
      ├── dim_award_type         (2 rows — definitive contracts)
      └── fact_spend_awards      (8 827 rows)
       │
       ▼
  Apache Airflow 2.9.2           ← orchestration
       │  dags/procureiq_pipeline.py
       ▼
  Power BI Desktop               ← semantic model + reports
```

**Runtime:** Docker Compose on WSL2 (Ubuntu 24.04) on Windows 11.

---

## Tech Stack

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.12 | ETL scripts |
| Apache Airflow | 2.9.2 | Pipeline orchestration |
| PostgreSQL | 15 | Staging + warehouse |
| Docker Compose | — | Runs Airflow + PostgreSQL |
| WSL2 Ubuntu | 24.04 | Linux on Windows |
| GitHub Actions | — | CI: lint + schema apply |
| Power BI Desktop | latest | Semantic model + reports |

---

## Quick Start

### 1. Prerequisites

- Docker Desktop with WSL2 integration enabled
- Python 3.12 (inside WSL2)
- Power BI Desktop (Windows)

### 2. Start the Docker stack

```bash
cd ~/procureiq
docker compose up -d
```

Services:
- **Airflow UI:** http://localhost:8082 (admin / admin)
- **PostgreSQL:** localhost:5432 / db: `procureiq` / user: `postgres` / password: `procureiq123`

### 3. Initialise the database schema

```bash
docker exec -i procureiq-postgres-1 psql -U postgres -d procureiq \
  < sql/init/01_init.sql
```

Run remaining schema files in order:
```bash
for f in sql/staging/*.sql sql/warehouse/0*.sql sql/quality/*.sql sql/powerbi/*.sql; do
  docker exec -i procureiq-postgres-1 psql -U postgres -d procureiq < "$f"
done
```

### 4. Activate the Python environment

```bash
source ~/procureiq/.venv/bin/activate
```

### 5. Trigger the pipeline

Open the Airflow UI at http://localhost:8082, enable the `procureiq_pipeline` DAG, and trigger a run.

Or run the ingestion directly:

```bash
python -m ingestion.usaspending_client
```

### 6. Connect Power BI

See [powerbi/SETUP.md](powerbi/SETUP.md) for full instructions.

---

## Project Structure

```
~/procureiq/
├── dags/
│   └── procureiq_pipeline.py     # Airflow DAG
├── ingestion/
│   └── usaspending_client.py     # USAspending.gov API client + staging loader
├── quality/
│   └── dq_checks.py              # Data quality checks
├── warehouse/
│   └── build_dims.py             # Dimension + fact builder
├── sql/
│   ├── init/01_init.sql          # Schema creation
│   ├── staging/stg_contracts.sql # Staging table DDL
│   ├── warehouse/                # dim_* and fact DDLs
│   ├── quality/dq_tables.sql     # DQ result tables
│   └── powerbi/01_pbi_views.sql  # Role-playing agency views
├── powerbi/
│   ├── measures.dax              # All DAX measures (source of truth)
│   ├── SETUP.md                  # Step-by-step Power BI setup guide
│   └── procureiq.pbix            # Power BI report file
├── .github/workflows/ci.yml      # GitHub Actions CI
├── .env                          # Environment variables (not committed)
└── docker-compose.yml
```

---

## Data Source

**USAspending.gov** — US federal contracts API. Free, no authentication required.

Endpoint: `/api/v2/search/spending_by_award/` filtered to definitive contracts (award types A, B, C, D).

### Known data characteristics

| Column | Status | Notes |
|---|---|---|
| `award_amount` | Populated | Primary spend metric used in all DAX measures |
| `total_obligation` | NULL | Not returned by this endpoint |
| `base_and_all_options` | NULL | Not returned by this endpoint |
| `action_date` / `date_signed` | NULL | Fact falls back to `period_of_performance_start_date` |
| `pop_state_code` | ~5% blank | Unknown location sentinel row (-1) handles these |

---

## Star Schema

### fact_spend_awards (grain: one row per contract award)

| Column | Type | Notes |
|---|---|---|
| `award_key` | BIGSERIAL PK | Surrogate key |
| `award_id` | VARCHAR | Natural business key from USAspending |
| `action_date_key` | INTEGER FK | → dim_date (active relationship) |
| `signed_date_key` | INTEGER FK | → dim_date (inactive) |
| `start_date_key` | INTEGER FK | → dim_date (inactive) |
| `end_date_key` | INTEGER FK | → dim_date (inactive) |
| `supplier_key` | INTEGER FK | → dim_supplier |
| `awarding_agency_key` | INTEGER FK | → dim_agency (AWARDING) |
| `funding_agency_key` | INTEGER FK | → dim_agency (FUNDING) |
| `pop_location_key` | INTEGER FK | → dim_location |
| `award_type_key` | INTEGER FK | → dim_award_type |
| `award_amount` | NUMERIC | Spend measure |

All foreign keys default to `-1` (Unknown sentinel row) when a dimension lookup fails.

---

## Power BI Semantic Model

### Tables loaded (Import mode)

| Table | Rows |
|---|---|
| dim_date | 26,163 |
| dim_supplier | 5,060 |
| vw_pbi_awarding_agency | 141 |
| vw_pbi_funding_agency | 196 |
| dim_location | 2,582 |
| dim_award_type | 2 |
| fact_spend_awards | 8,827 |

`dim_agency` is exposed as two views (`vw_pbi_awarding_agency`, `vw_pbi_funding_agency`) to support two simultaneous active relationships — a standard role-playing dimension pattern.

### DAX Measures (defined in [powerbi/measures.dax](powerbi/measures.dax))

| Folder | Measures |
|---|---|
| Core Spend | Total Obligation, Award Count, Avg Award Value, Max Award Value |
| Time Intelligence | YTD Obligation, FYTD Obligation, Prior FY Obligation, YoY Growth %, Rolling 3M, Cumulative |
| Share & Ranking | % of Total Obligation, Supplier Spend Rank, Agency Spend Rank |
| Agency | Obligation by Funding Agency, Awarding vs Funding Delta |
| KPI Helpers | Total Obligation ($M), Total Obligation ($B), Avg Award Value ($K) |

### Report Pages

| Page | Key Visuals |
|---|---|
| Executive Summary | 4 KPI cards, spend trend by fiscal quarter, top agencies bar chart |
| Supplier Analysis | Top N suppliers bar chart, treemap, detail table |
| Agency Analysis | Spend by award type, agency × quarter matrix heat map |
| Geographic Spend | US state choropleth map, top 15 states bar chart |

---

## CI/CD

GitHub Actions runs on every push to `main`:
- Python lint (`flake8`)
- SQL schema apply against a test PostgreSQL container

See [.github/workflows/ci.yml](.github/workflows/ci.yml).

---

## Fiscal Year Convention

The US federal government fiscal year runs **October 1 – September 30**.

- FY2025 = Oct 2024 – Sep 2025
- `dim_date.fiscal_year` follows this convention
- `FYTD Obligation` uses the `"09-30"` year-end override in `TOTALYTD`
