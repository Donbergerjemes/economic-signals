# African Economic Data Layer (Layer 4)

## Purpose

The **African Economic Data Layer** is the shared, queryable analytical backbone connecting heterogeneous physical, maritime, climatic, infrastructure, market-price, and macroeconomic datasets across Africa.

Instead of storing isolated tables per provider with incompatible naming conventions (`"Port of Mombasa"` vs `"Mombasa-Kampala Corridor"` vs `"Kenya"`), every source registers its provenance and writes normalized observations linked to canonical entities.

---

## Why DuckDB + Parquet (No Graph Database Yet)

- **Relational & analytical fit**: A star schema (`dim_*` + `fact_observations`) paired with an explicit `dim_entity_links` table cleanly models `Country → Port → Corridor → City → Market → Product → Price Observation` without introducing server operations or graph-DB complexity.
- **Portability & speed**: DuckDB runs embedded in Python and JupyterLab, queries millions of rows directly, and exports portable Parquet tables (`data/processed/data_layer/*.parquet`).
- **Clear upgrade path**: The exact same SQL schema can migrate cleanly to PostgreSQL/PostGIS if multi-user transactional workloads later justify it.

---

## Tables

| Table | Role | Key Fields |
|---|---|---|
| `dim_data_sources` | Provenance & licensing registry | `source_id`, `provider`, `native_frequency`, `license`, `redistribution_notes`, `base_url` |
| `dim_entities` | Canonical geographic & economic entities (no duplicates) | `entity_id`, `entity_type`, `name`, `iso3`, `un_locode`, `external_id`, `parent_entity_id`, `latitude`, `longitude` |
| `dim_entity_links` | Explicit relationships with uncertainty | `from_entity_id`, `to_entity_id`, `relation_type`, `confidence` (`verified`/`inferred`/`uncertain`), `notes` |
| `dim_products` | Standardized commodities & cargo categories | `product_id`, `name`, `category`, `hs_code`, `standard_unit` |
| `fact_observations` | Multi-frequency unified observation store | `observation_key` (SHA-256 deterministic), `source_id`, `entity_id`, `product_id`, `metric_name`, `value`, `unit`, `currency`, `native_frequency`, `observed_at`, `collected_at`, `data_quality`, `provenance_ref` |

### Built-in Views
- `v_observations_enriched`: joins `fact_observations` with `dim_entities`, `dim_data_sources`, and `dim_products`.
- `v_entity_coverage`: summarizes observation count and `[first_observed_at, last_observed_at]` per entity, source, frequency, and quality.

---

## Identifier & Quality Conventions

1. **Canonical Entity IDs**
   - Countries (ISO 3166-1 alpha-3): `country:KEN`, `country:UGA`, `country:TZA`
   - Ports (UN/LOCODE): `port:KEMBA` (`un_locode='KE MBA'`, `external_id='port757'`)
   - Cities (UN/LOCODE): `city:KEMBA`, `city:KENBO`, `city:UGKLA`
   - Corridors: `corridor:MBA_KLA`
   - Markets (Milestone 3+): `market:<ISO3>_<slug>`
2. **Strict Idempotency**
   - `observation_key` is derived deterministically from `(source_id, entity_id, product_id, metric_name, observed_at, unit, currency)`.
   - Re-running loaders updates matching keys without duplicating rows or overwriting unrelated historical dates.
3. **Native Frequency Preservation**
   - `hourly`, `daily`, `weekly`, `monthly`, `quarterly`, `annual`, and `static` observations coexist in `fact_observations`.
   - Annual macroeconomic series (World Bank) and monthly market prices (WFP) are **never** artificially interpolated into daily observations.
4. **Explicit Uncertainty & Data Quality**
   - Every observation declares `data_quality` ∈ `{observed, forecast, simulated_model, estimated, static}`.
   - Every cross-entity link declares `confidence` ∈ `{verified, inferred, uncertain}`.

---

## Running & Querying Locally

Build or refresh the DuckDB layer and Parquet exports from existing local raw/processed datasets:

```powershell
.\.venv\Scripts\python.exe -m src.data_layer.loader
```

Example analytical query in Python / JupyterLab:

```python
import duckdb

con = duckdb.connect("data/storage/data_african.duckdb", read_only=True)
print(con.execute("SELECT * FROM v_entity_coverage").fetchdf())
```

API inspection endpoint: `GET /v1/data-layer/summary`.
