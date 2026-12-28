"""
DuckDB Schema for the African Economic Data Layer (Layer 4).

Provides a simple, extensible relational/analytical model connecting
standardized entities (ISO 3166 countries, UN/LOCODE ports and cities,
corridors, markets), products, data sources (with licensing metadata),
explicit entity relationships (with confidence), and multi-frequency
observations without premature graph-database complexity.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb

VALID_ENTITY_TYPES = frozenset(
    {
        "country",
        "region",
        "city",
        "port",
        "corridor",
        "market",
        "company",
        "infrastructure",
    }
)

VALID_FREQUENCIES = frozenset({"hourly", "daily", "weekly", "monthly", "quarterly", "annual", "static"})

VALID_DATA_QUALITIES = frozenset(
    {"observed", "forecast", "simulated_model", "estimated", "static"}
)

VALID_LINK_CONFIDENCES = frozenset({"verified", "inferred", "uncertain"})

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dim_data_sources (
    source_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    provider VARCHAR NOT NULL,
    native_frequency VARCHAR NOT NULL,
    license VARCHAR NOT NULL,
    redistribution_notes VARCHAR,
    base_url VARCHAR
);

CREATE TABLE IF NOT EXISTS dim_entities (
    entity_id VARCHAR PRIMARY KEY,
    entity_type VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    iso3 VARCHAR,
    un_locode VARCHAR,
    external_id VARCHAR,
    parent_entity_id VARCHAR,
    latitude DOUBLE,
    longitude DOUBLE
);

CREATE TABLE IF NOT EXISTS dim_entity_links (
    from_entity_id VARCHAR NOT NULL,
    to_entity_id VARCHAR NOT NULL,
    relation_type VARCHAR NOT NULL,
    confidence VARCHAR NOT NULL,
    notes VARCHAR,
    PRIMARY KEY (from_entity_id, to_entity_id, relation_type)
);

CREATE TABLE IF NOT EXISTS dim_products (
    product_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    category VARCHAR NOT NULL,
    hs_code VARCHAR,
    standard_unit VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_observations (
    observation_key VARCHAR PRIMARY KEY,
    source_id VARCHAR NOT NULL,
    entity_id VARCHAR NOT NULL,
    product_id VARCHAR,
    metric_name VARCHAR NOT NULL,
    value DOUBLE NOT NULL,
    unit VARCHAR NOT NULL,
    currency VARCHAR,
    native_frequency VARCHAR NOT NULL,
    observed_at VARCHAR NOT NULL,
    collected_at VARCHAR NOT NULL,
    data_quality VARCHAR NOT NULL,
    provenance_ref VARCHAR NOT NULL
);

CREATE OR REPLACE VIEW v_observations_enriched AS
SELECT
    f.observation_key,
    f.observed_at,
    f.collected_at,
    f.native_frequency,
    f.metric_name,
    f.value,
    f.unit,
    f.currency,
    f.data_quality,
    f.provenance_ref,
    f.entity_id,
    e.entity_type,
    e.name AS entity_name,
    e.iso3,
    e.un_locode,
    e.latitude,
    e.longitude,
    f.product_id,
    p.name AS product_name,
    p.category AS product_category,
    f.source_id,
    s.name AS source_name,
    s.provider AS source_provider,
    s.license AS source_license
FROM fact_observations AS f
JOIN dim_entities AS e ON e.entity_id = f.entity_id
JOIN dim_data_sources AS s ON s.source_id = f.source_id
LEFT JOIN dim_products AS p ON p.product_id = f.product_id;

CREATE OR REPLACE VIEW v_entity_coverage AS
SELECT
    e.entity_id,
    e.entity_type,
    e.name AS entity_name,
    e.iso3,
    f.source_id,
    f.native_frequency,
    f.data_quality,
    COUNT(*) AS observation_count,
    MIN(f.observed_at) AS first_observed_at,
    MAX(f.observed_at) AS last_observed_at
FROM fact_observations AS f
JOIN dim_entities AS e ON e.entity_id = f.entity_id
GROUP BY
    e.entity_id,
    e.entity_type,
    e.name,
    e.iso3,
    f.source_id,
    f.native_frequency,
    f.data_quality;
"""


def get_data_layer_path() -> Path:
    """Return the configured DuckDB path for the African Economic Data Layer."""
    configured = os.environ.get("DATA_AFRICAN_DUCKDB_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    repo_root = Path(__file__).resolve().parents[2]
    return repo_root / "data" / "storage" / "data_african.duckdb"


def connect_data_layer(
    db_path: Path | str | None = None,
    *,
    read_only: bool = False,
) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB connection to the African Economic Data Layer."""
    path = Path(db_path) if db_path is not None else get_data_layer_path()
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def initialize_schema(con: duckdb.DuckDBPyConnection) -> None:
    """Create all canonical dimension, fact, and view objects idempotently."""
    con.execute(SCHEMA_SQL)
