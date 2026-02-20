# ProcureIQ — Power BI Semantic Model Setup

## Prerequisites

| Requirement | Where to get it |
|---|---|
| Power BI Desktop (latest) | Microsoft Store or powerbi.microsoft.com |
| PostgreSQL ODBC driver or npgsql | See Step 1 |
| Docker stack running | `cd ~/procureiq && docker compose up -d` |

---

## Step 1 — Install the PostgreSQL Connector

Power BI Desktop ships with a built-in PostgreSQL connector powered by **npgsql**.
If the connector is missing or you see an error, install the npgsql driver:

1. Download the latest **npgsql** `.msi` from the npgsql GitHub releases page.
2. Install with default options.
3. Restart Power BI Desktop.

---

## Step 2 — Apply the Power BI Views in PostgreSQL

Run this once before connecting Power BI. These views resolve the role-playing agency dimension.

```bash
# In WSL terminal
psql -h localhost -p 5432 -U postgres -d procureiq \
     -f ~/procureiq/sql/powerbi/01_pbi_views.sql
```

Password: `procureiq123`

Verify the views exist:
```sql
\dv warehouse.*
-- Expected: vw_pbi_awarding_agency, vw_pbi_funding_agency, vw_pbi_spend_flat
```

---

## Step 3 — Connect Power BI to PostgreSQL

1. Open Power BI Desktop → **Home → Get Data → PostgreSQL database**
2. Enter connection details:
   - **Server:** `localhost`
   - **Database:** `procureiq`
   - **Data Connectivity mode:** `Import`
3. Click **OK** → enter credentials:
   - **User:** `postgres`
   - **Password:** `procureiq123`
4. In the Navigator, expand schema `warehouse` and select all 9 objects:

| Object | Type |
|---|---|
| `dim_date` | Table |
| `dim_supplier` | Table |
| `dim_location` | Table |
| `dim_award_type` | Table |
| `fact_spend_awards` | Table |
| `vw_pbi_awarding_agency` | View |
| `vw_pbi_funding_agency` | View |

> **Do not select `dim_agency` directly** — use the two views instead.
> The flat view `vw_pbi_spend_flat` is optional (useful for ad-hoc exploration).

5. Click **Transform Data** → verify column types, then **Close & Apply**.

---

## Step 4 — Set Up Relationships

Open **Model view** (`Ctrl+Shift+1`) and create the following relationships.

### Active Relationships (enforce on all visuals by default)

| From (Many side) | To (One side) | Cardinality | Active |
|---|---|---|---|
| `fact_spend_awards[action_date_key]` | `dim_date[date_key]` | Many→One | ✅ |
| `fact_spend_awards[supplier_key]` | `dim_supplier[supplier_key]` | Many→One | ✅ |
| `fact_spend_awards[awarding_agency_key]` | `vw_pbi_awarding_agency[agency_key]` | Many→One | ✅ |
| `fact_spend_awards[funding_agency_key]` | `vw_pbi_funding_agency[agency_key]` | Many→One | ✅ |
| `fact_spend_awards[pop_location_key]` | `dim_location[location_key]` | Many→One | ✅ |
| `fact_spend_awards[award_type_key]` | `dim_award_type[award_type_key]` | Many→One | ✅ |

### Inactive Relationships (activated in DAX with `USERELATIONSHIP`)

| From | To | Active |
|---|---|---|
| `fact_spend_awards[start_date_key]` | `dim_date[date_key]` | ❌ |
| `fact_spend_awards[signed_date_key]` | `dim_date[date_key]` | ❌ |
| `fact_spend_awards[end_date_key]` | `dim_date[date_key]` | ❌ |

> Power BI allows multiple inactive relationships to the same dimension.
> Use `USERELATIONSHIP()` in DAX when you want to filter by start/signed/end date.

### Cross-filter Direction

All relationships: **Single** (Many→One direction only).
Exception: If you need bi-directional filtering for a specific visual, enable it per-visual using `CROSSFILTER()` in DAX rather than globally — avoids ambiguity.

---

## Step 5 — Mark the Date Table

1. Click `dim_date` in the Model view.
2. **Table tools → Mark as date table** → select column: `full_date`.
3. This unlocks built-in time intelligence functions (`TOTALYTD`, `DATESINPERIOD`, etc.).

---

## Step 6 — Hide Foreign Keys from Report View

Select `fact_spend_awards` → hide all `_key` columns (they are internal join columns):

Right-click each column → **Hide in report view**:
- `action_date_key`, `signed_date_key`, `start_date_key`, `end_date_key`
- `supplier_key`, `awarding_agency_key`, `funding_agency_key`
- `pop_location_key`, `award_type_key`
- `award_key`, `batch_id`, `loaded_at`

---

## Step 7 — Create a Disconnected "Top N" Slicer Table

This enables a dynamic Top-N supplier/agency slicer.

1. **Home → Enter Data** → create a table:

| N |
|---|
| 5 |
| 10 |
| 20 |
| 50 |

2. Name it `Top N Table`.
3. **Do not create any relationship** — it stays disconnected.
4. Use `N` as the slicer field; the `Is Top N Supplier` DAX measure references `SELECTEDVALUE('Top N Table'[N], 10)`.

---

## Step 8 — Add DAX Measures

1. Select `fact_spend_awards` in the Fields pane.
2. **Home → New Measure** for each measure in [`measures.dax`](measures.dax).
3. Organise into Display Folders:
   - Right-click measure → **Properties** → set **Display folder**.

Suggested folder structure:
```
fact_spend_awards/
├── Core Spend/
│   ├── Total Obligation
│   ├── Award Count
│   ├── Avg Award Value
│   ├── Max Award Value
│   └── Base & All Options Total
├── Time Intelligence/
│   ├── YTD Obligation
│   ├── FYTD Obligation
│   ├── Prior FY Obligation
│   ├── YoY Growth %
│   ├── Rolling 3M Obligation
│   ├── Cumulative Obligation
│   ├── Obligation by Start Date
│   └── Obligation by Signed Date
├── Share & Ranking/
│   ├── % of Total Obligation
│   ├── Supplier Spend Rank
│   ├── Agency Spend Rank
│   └── Is Top N Supplier
├── Agency/
│   ├── Obligation by Funding Agency
│   └── Awarding vs Funding Delta
└── KPI Helpers/
    ├── Total Obligation ($M)
    ├── Total Obligation ($B)
    └── Avg Award Value ($K)
```

### Format `% of Total Obligation` as a percentage

After creating the measure:
1. Click `% of Total Obligation` in the Fields pane.
2. **Measure tools → Format** dropdown → select **Percentage**.
3. Set decimal places to **2**.

---

## Step 9 — Build Report Pages

### Page 1 — Executive Summary

| Visual | Fields | Notes |
|---|---|---|
| KPI Card | `Total Obligation ($B)` | Headline metric |
| KPI Card | `Award Count` | |
| KPI Card | `Avg Award Value ($K)` | |
| KPI Card | `YoY Growth %` | Format as % |
| Line chart | X: `dim_date[quarter_label]`, Y: `Total Obligation` | Trend over FY quarters |
| Bar chart | X: `vw_pbi_awarding_agency[awarding_agency]`, Y: `Total Obligation` | Top 10 agencies |
| Slicer | `dim_date[fiscal_year]` | FY filter |

### Page 2 — Supplier Analysis

| Visual | Fields | Notes |
|---|---|---|
| Bar chart | X: `dim_supplier[supplier_name]`, Y: `Total Obligation` | Sort desc, TopN filter |
| Treemap | Group: `dim_supplier[supplier_name]`, Size: `Total Obligation` | Proportional view |
| Table | `supplier_name`, `Total Obligation`, `% of Total Obligation`, `Supplier Spend Rank`, `Award Count` | |
| Slicer | `Top N Table[N]` | Drives `Is Top N Supplier` |
| Slicer | `dim_supplier[state_code]` | Filter by supplier HQ state |

### Page 3 — Agency & Classification

| Visual | Fields | Notes |
|---|---|---|
| Stacked bar | Axis: `awarding_agency`, Stack: `dim_award_type[category]`, Y: `Total Obligation` | |
| Matrix | Rows: `awarding_agency`, Cols: `dim_date[quarter_label]`, Values: `Total Obligation` | Heat-map conditional formatting |
| Bar chart | X: `dim_award_type[naics_description]`, Y: `Total Obligation` | Top NAICS sectors |
| Donut | Legend: `award_type_description`, Values: `Total Obligation` | |
| Slicer | `vw_pbi_awarding_agency[awarding_agency]` | |

### Page 4 — Geographic Spend

| Visual | Fields | Notes |
|---|---|---|
| Filled Map (Bing) | Location: `dim_location[state_code]` (Category → State/Province), Color saturation: `Total Obligation` | US state choropleth |
| Bar chart | X: `dim_location[state_name]`, Y: `Total Obligation` | Top 15 states |
| Table | `state_name`, `city_name`, `Total Obligation`, `Award Count` | |
| Slicer | `dim_date[fiscal_year]` | |

> **Map tip:** Set `dim_location[state_code]` data category to **State or Province**
> and `dim_location[country_code]` to **Country** in Column tools.

---

## Step 10 — Polish Checklist

### Add visual titles

For every chart and card, click the visual → **Format visual → General → Title → On**.
Suggested titles:

| Page | Visual | Title |
|---|---|---|
| Executive Summary | KPI Card 1 | Total Award Spend |
| Executive Summary | KPI Card 2 | Award Count |
| Executive Summary | KPI Card 3 | Avg Award Value |
| Executive Summary | KPI Card 4 | YoY Growth |
| Executive Summary | Line chart | Spend by Fiscal Quarter |
| Executive Summary | Bar chart | Top Agencies by Award Spend |
| Supplier Analysis | Bar chart | Top N Suppliers by Spend |
| Supplier Analysis | Treemap | Supplier Spend Share |
| Supplier Analysis | Table | Supplier Detail |
| Agency Analysis | Stacked bar | Agency Spend by Award Type |
| Agency Analysis | Matrix | Agency × Quarter Heat Map |
| Geographic Spend | Filled Map | Award Spend by State |
| Geographic Spend | Bar chart | Top 15 States |

### Apply a consistent colour theme

1. **View → Themes → Browse for themes** or pick a built-in theme.
2. Recommended built-in: **Executive** (dark navy palette) or **Colorblind safe**.
3. To use a single accent colour throughout: **View → Themes → Customize current theme**
   → set **First datapoint** colour to your chosen hex (e.g., `#0078D4` for Microsoft blue).

### Delete the stray "Measure" placeholder

If a blank measure named `Measure` appears in the Fields pane:
1. Right-click `Measure` → **Delete from model**.
2. Confirm deletion.

---

## Refresh Schedule (Optional)

Since the data lives in Docker PostgreSQL on localhost, scheduled cloud refresh via
Power BI Service requires the **On-premises data gateway**. For local portfolio use,
manual refresh from Power BI Desktop is sufficient:

```
Home → Refresh
```

To automate local refresh on a schedule, use the **Power BI Desktop REST API**
or re-trigger the Airflow DAG and then refresh the .pbix.

---

## Known Limitations

| Issue | Cause | Mitigation |
|---|---|---|
| `total_obligation` and `base_and_all_options` are NULL | USAspending API returns nulls for these fields on this endpoint | All DAX measures use `award_amount` instead |
| `action_date` / `date_signed` empty | USAspending API returns nulls for this endpoint | Fact rows fall back to `start_date_key`; both date measures still work |
| `dim_award_type` only 2 rows | API filter covers only definitive contracts (A/B/C/D) | Expand `award_type` filter in `usaspending_client.py` for future loads |
| 5% unknown location | `pop_state_code` blank for some federal awards | Sentinel row (-1) absorbs these; map visual excludes them automatically |
| `dim_date` range tied to batch | Date spine generated from staging date range | Run a full-range DAG backfill to extend `dim_date` as needed |
