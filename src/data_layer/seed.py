"""
Canonical Reference Data Seed for the African Economic Data Layer.

Populates verified countries (ISO 3166-1 alpha-3), ports & cities (UN/LOCODE),
initial East African pilot corridor, explicit entity links (with confidence),
cargo/product references, and source licensing records — idempotently.
"""

from __future__ import annotations

from typing import Any

import duckdb

from src.data_layer.schema import (
    VALID_ENTITY_TYPES,
    VALID_FREQUENCIES,
    VALID_LINK_CONFIDENCES,
)

CANONICAL_SOURCES: tuple[dict[str, Any], ...] = (
    {
        "source_id": "imf-portwatch",
        "name": "IMF PortWatch",
        "provider": "International Monetary Fund / UN Global Platform",
        "native_frequency": "daily",
        "license": "IMF PortWatch Open Data (attribution required)",
        "redistribution_notes": "Open satellite-AIS-derived daily port calls and estimated trade volumes.",
        "base_url": "https://portwatch.imf.org/",
    },
    {
        "source_id": "open-meteo",
        "name": "Open-Meteo Weather Forecast",
        "provider": "Open-Meteo",
        "native_frequency": "hourly",
        "license": "CC BY 4.0",
        "redistribution_notes": "Open weather forecast data; attribution required; non-commercial free tier.",
        "base_url": "https://api.open-meteo.com/v1/forecast",
    },
    {
        "source_id": "open-meteo-marine",
        "name": "Open-Meteo Marine Forecast",
        "provider": "Open-Meteo",
        "native_frequency": "hourly",
        "license": "CC BY 4.0",
        "redistribution_notes": "Open coastal wave & swell forecast data; attribution required.",
        "base_url": "https://marine-api.open-meteo.com/v1/marine",
    },
    {
        "source_id": "data-african-marine-model",
        "name": "Data African Physical Sea-State Model",
        "provider": "Data African (internal model)",
        "native_frequency": "hourly",
        "license": "MIT (derived from Open-Meteo wind forecasts)",
        "redistribution_notes": "Simulated sea-state fallback; never presented as direct buoy/satellite measurement.",
        "base_url": None,
    },
    {
        "source_id": "openstreetmap",
        "name": "OpenStreetMap Road Network",
        "provider": "OpenStreetMap Contributors",
        "native_frequency": "static",
        "license": "ODbL 1.0",
        "redistribution_notes": "Open Database License; attribution and share-alike obligations apply to derivative databases.",
        "base_url": "https://www.openstreetmap.org/",
    },
    {
        "source_id": "world-bank",
        "name": "World Bank World Development Indicators",
        "provider": "The World Bank Group",
        "native_frequency": "annual",
        "license": "CC BY 4.0",
        "redistribution_notes": "Open national macroeconomic indicators; attribution required; preserve annual frequency.",
        "base_url": "https://api.worldbank.org/v2/",
    },
    {
        "source_id": "wfp-hdx",
        "name": "WFP Global Food & Market Prices",
        "provider": "UN World Food Programme via OCHA HDX",
        "native_frequency": "monthly",
        "license": "CC BY 4.0",
        "redistribution_notes": "Open monthly market monitoring prices; preserve original currency, unit, and market location.",
        "base_url": "https://data.humdata.org/",
    },
)

CANONICAL_ENTITIES: tuple[dict[str, Any], ...] = (
    # Countries (ISO 3166-1 alpha-3)
    {
        "entity_id": "country:KEN",
        "entity_type": "country",
        "name": "Kenya",
        "iso3": "KEN",
        "un_locode": None,
        "external_id": None,
        "parent_entity_id": None,
        "latitude": -0.0236,
        "longitude": 37.9062,
    },
    {
        "entity_id": "country:UGA",
        "entity_type": "country",
        "name": "Uganda",
        "iso3": "UGA",
        "un_locode": None,
        "external_id": None,
        "parent_entity_id": None,
        "latitude": 1.3733,
        "longitude": 32.2903,
    },
    {
        "entity_id": "country:TZA",
        "entity_type": "country",
        "name": "Tanzania",
        "iso3": "TZA",
        "un_locode": None,
        "external_id": None,
        "parent_entity_id": None,
        "latitude": -6.3690,
        "longitude": 34.8888,
    },
    # Ports (UN/LOCODE + PortWatch portid)
    {
        "entity_id": "port:KEMBA",
        "entity_type": "port",
        "name": "Port of Mombasa",
        "iso3": "KEN",
        "un_locode": "KE MBA",
        "external_id": "port757",
        "parent_entity_id": "country:KEN",
        "latitude": -4.048092,
        "longitude": 39.634467,
    },
    # Cities (UN/LOCODE)
    {
        "entity_id": "city:KEMBA",
        "entity_type": "city",
        "name": "Mombasa",
        "iso3": "KEN",
        "un_locode": "KE MBA",
        "external_id": None,
        "parent_entity_id": "country:KEN",
        "latitude": -4.0435,
        "longitude": 39.6682,
    },
    {
        "entity_id": "city:KENBO",
        "entity_type": "city",
        "name": "Nairobi",
        "iso3": "KEN",
        "un_locode": "KE NBO",
        "external_id": None,
        "parent_entity_id": "country:KEN",
        "latitude": -1.2864,
        "longitude": 36.8172,
    },
    {
        "entity_id": "city:UGKLA",
        "entity_type": "city",
        "name": "Kampala",
        "iso3": "UGA",
        "un_locode": "UG KLA",
        "external_id": None,
        "parent_entity_id": "country:UGA",
        "latitude": 0.3476,
        "longitude": 32.5825,
    },
    # Pilot Transport Corridor
    {
        "entity_id": "corridor:MBA_KLA",
        "entity_type": "corridor",
        "name": "Mombasa–Nairobi–Kampala Corridor",
        "iso3": None,
        "un_locode": None,
        "external_id": "northern_corridor_pilot",
        "parent_entity_id": None,
        "latitude": -1.2864,
        "longitude": 36.8172,
    },
)

CANONICAL_ENTITY_LINKS: tuple[dict[str, Any], ...] = (
    {
        "from_entity_id": "port:KEMBA",
        "to_entity_id": "country:KEN",
        "relation_type": "located_in",
        "confidence": "verified",
        "notes": "UN/LOCODE KE MBA and IMF PortWatch port757.",
    },
    {
        "from_entity_id": "port:KEMBA",
        "to_entity_id": "country:KEN",
        "relation_type": "gateway_for",
        "confidence": "verified",
        "notes": "IMF PortWatch reports ~99.8% of Kenya maritime imports via Mombasa.",
    },
    {
        "from_entity_id": "port:KEMBA",
        "to_entity_id": "country:UGA",
        "relation_type": "gateway_for",
        "confidence": "inferred",
        "notes": "Primary Northern Corridor maritime gateway for landlocked Uganda; exact share varies by commodity.",
    },
    {
        "from_entity_id": "port:KEMBA",
        "to_entity_id": "corridor:MBA_KLA",
        "relation_type": "corridor_origin",
        "confidence": "verified",
        "notes": "Maritime entry point of the Northern Corridor pilot.",
    },
    {
        "from_entity_id": "city:KENBO",
        "to_entity_id": "corridor:MBA_KLA",
        "relation_type": "corridor_waypoint",
        "confidence": "verified",
        "notes": "Inland transit and logistics hub along Mombasa–Kampala axis.",
    },
    {
        "from_entity_id": "city:UGKLA",
        "to_entity_id": "corridor:MBA_KLA",
        "relation_type": "corridor_destination",
        "confidence": "verified",
        "notes": "Inland destination hub in Uganda.",
    },
)

CANONICAL_PRODUCTS: tuple[dict[str, Any], ...] = (
    {
        "product_id": "cargo:container",
        "name": "Containerized Cargo",
        "category": "cargo",
        "hs_code": None,
        "standard_unit": "metric_tons",
    },
    {
        "product_id": "cargo:dry_bulk",
        "name": "Dry Bulk Cargo",
        "category": "cargo",
        "hs_code": None,
        "standard_unit": "metric_tons",
    },
    {
        "product_id": "cargo:general_cargo",
        "name": "General Cargo",
        "category": "cargo",
        "hs_code": None,
        "standard_unit": "metric_tons",
    },
    {
        "product_id": "cargo:tanker",
        "name": "Tanker / Liquid Bulk Cargo",
        "category": "cargo",
        "hs_code": None,
        "standard_unit": "metric_tons",
    },
    {
        "product_id": "cargo:roro",
        "name": "Roll-on/Roll-off (Ro-Ro)",
        "category": "cargo",
        "hs_code": None,
        "standard_unit": "count",
    },
    {
        "product_id": "commodity:maize",
        "name": "Maize (Grain / Flour)",
        "category": "grain",
        "hs_code": "1005",
        "standard_unit": "KG",
    },
    {
        "product_id": "commodity:rice",
        "name": "Rice",
        "category": "grain",
        "hs_code": "1006",
        "standard_unit": "KG",
    },
    {
        "product_id": "commodity:wheat",
        "name": "Wheat / Wheat Flour",
        "category": "grain",
        "hs_code": "1001",
        "standard_unit": "KG",
    },
    {
        "product_id": "commodity:beans",
        "name": "Beans",
        "category": "legume",
        "hs_code": "0713",
        "standard_unit": "KG",
    },
    {
        "product_id": "commodity:oil",
        "name": "Vegetable / Cooking Oil",
        "category": "food_staple",
        "hs_code": "1511",
        "standard_unit": "L",
    },
    {
        "product_id": "commodity:fuel_diesel",
        "name": "Diesel Fuel",
        "category": "fuel",
        "hs_code": "2710",
        "standard_unit": "L",
    },
    {
        "product_id": "commodity:fuel_petrol",
        "name": "Petrol / Gasoline",
        "category": "fuel",
        "hs_code": "2710",
        "standard_unit": "L",
    },
)


def upsert_data_source(con: duckdb.DuckDBPyConnection, source: dict[str, Any]) -> None:
    if source["native_frequency"] not in VALID_FREQUENCIES:
        raise ValueError(f"Unsupported native_frequency: {source['native_frequency']}")
    con.execute(
        """
        INSERT OR REPLACE INTO dim_data_sources
            (source_id, name, provider, native_frequency, license, redistribution_notes, base_url)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            source["source_id"],
            source["name"],
            source["provider"],
            source["native_frequency"],
            source["license"],
            source.get("redistribution_notes"),
            source.get("base_url"),
        ],
    )


def upsert_entity(con: duckdb.DuckDBPyConnection, entity: dict[str, Any]) -> None:
    if entity["entity_type"] not in VALID_ENTITY_TYPES:
        raise ValueError(f"Unsupported entity_type: {entity['entity_type']}")
    con.execute(
        """
        INSERT OR REPLACE INTO dim_entities
            (entity_id, entity_type, name, iso3, un_locode, external_id, parent_entity_id, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            entity["entity_id"],
            entity["entity_type"],
            entity["name"],
            entity.get("iso3"),
            entity.get("un_locode"),
            entity.get("external_id"),
            entity.get("parent_entity_id"),
            entity.get("latitude"),
            entity.get("longitude"),
        ],
    )


def upsert_entity_link(con: duckdb.DuckDBPyConnection, link: dict[str, Any]) -> None:
    if link["confidence"] not in VALID_LINK_CONFIDENCES:
        raise ValueError(f"Unsupported link confidence: {link['confidence']}")
    con.execute(
        """
        INSERT OR REPLACE INTO dim_entity_links
            (from_entity_id, to_entity_id, relation_type, confidence, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            link["from_entity_id"],
            link["to_entity_id"],
            link["relation_type"],
            link["confidence"],
            link.get("notes"),
        ],
    )


def upsert_product(con: duckdb.DuckDBPyConnection, product: dict[str, Any]) -> None:
    con.execute(
        """
        INSERT OR REPLACE INTO dim_products
            (product_id, name, category, hs_code, standard_unit)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            product["product_id"],
            product["name"],
            product["category"],
            product.get("hs_code"),
            product["standard_unit"],
        ],
    )


def seed_reference_data(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Idempotently populate canonical sources, entities, links, and products."""
    for source in CANONICAL_SOURCES:
        upsert_data_source(con, source)
    for entity in CANONICAL_ENTITIES:
        upsert_entity(con, entity)
    for link in CANONICAL_ENTITY_LINKS:
        upsert_entity_link(con, link)
    for product in CANONICAL_PRODUCTS:
        upsert_product(con, product)

    return {
        "sources": len(CANONICAL_SOURCES),
        "entities": len(CANONICAL_ENTITIES),
        "entity_links": len(CANONICAL_ENTITY_LINKS),
        "products": len(CANONICAL_PRODUCTS),
    }
