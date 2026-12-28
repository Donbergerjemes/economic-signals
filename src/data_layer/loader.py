"""
Idempotent Loader & Parquet Exporter for the African Economic Data Layer.

Normalizes existing validated raw/processed datasets (IMF PortWatch ports,
Open-Meteo corridor weather, Open-Meteo Marine wave forecasts, and OSM
infrastructure summary) into the unified `fact_observations` table while
strictly preserving native temporal frequencies, units, provenance, and
historical records.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from src.data_layer.schema import (
    VALID_DATA_QUALITIES,
    VALID_FREQUENCIES,
    connect_data_layer,
    initialize_schema,
)
from src.data_layer.seed import (
    seed_reference_data,
    upsert_entity,
    upsert_entity_link,
)

WAYPOINT_TO_ENTITY = {
    0: "city:KEMBA",
    1: "city:KENBO",
    2: "city:UGKLA",
}

PORT_EXTERNAL_TO_ENTITY = {
    "port757": "port:KEMBA",
}

REQUIRED_OBSERVATION_FIELDS = (
    "source_id",
    "entity_id",
    "metric_name",
    "value",
    "unit",
    "native_frequency",
    "observed_at",
    "collected_at",
    "data_quality",
    "provenance_ref",
)


def make_observation_key(
    *,
    source_id: str,
    entity_id: str,
    metric_name: str,
    observed_at: str,
    unit: str,
    product_id: str | None = None,
    currency: str | None = None,
) -> str:
    """Build a deterministic primary key so repeated loads stay strictly idempotent."""
    raw = "|".join(
        [
            source_id.strip(),
            entity_id.strip(),
            (product_id or "").strip(),
            metric_name.strip(),
            observed_at.strip(),
            unit.strip(),
            (currency or "").strip(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _validate_observation_record(
    record: dict[str, Any],
    known_sources: set[str],
    known_entities: set[str],
    known_products: set[str],
) -> tuple[Any, ...]:
    for field in REQUIRED_OBSERVATION_FIELDS:
        val = record.get(field)
        if val is None or (isinstance(val, str) and not val.strip()):
            raise ValueError(f"Observation missing required field '{field}'")

    value = record["value"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(float(value)):
        raise ValueError(f"Observation 'value' must be a finite number, got {value!r}")

    source_id = str(record["source_id"])
    entity_id = str(record["entity_id"])
    product_id = record.get("product_id")

    if source_id not in known_sources:
        raise ValueError(f"Unknown source_id '{source_id}' (register in dim_data_sources first)")
    if entity_id not in known_entities:
        raise ValueError(f"Unknown entity_id '{entity_id}' (register in dim_entities first)")
    if product_id is not None and str(product_id) not in known_products:
        raise ValueError(f"Unknown product_id '{product_id}' (register in dim_products first)")

    freq = str(record["native_frequency"])
    if freq not in VALID_FREQUENCIES:
        raise ValueError(f"Unsupported native_frequency '{freq}'")

    quality = str(record["data_quality"])
    if quality not in VALID_DATA_QUALITIES:
        raise ValueError(f"Unsupported data_quality '{quality}'")

    key = record.get("observation_key") or make_observation_key(
        source_id=source_id,
        entity_id=entity_id,
        product_id=product_id,
        metric_name=str(record["metric_name"]),
        observed_at=str(record["observed_at"]),
        unit=str(record["unit"]),
        currency=record.get("currency"),
    )

    return (
        key,
        source_id,
        entity_id,
        product_id,
        str(record["metric_name"]),
        float(value),
        str(record["unit"]),
        record.get("currency"),
        freq,
        str(record["observed_at"]),
        str(record["collected_at"]),
        quality,
        str(record["provenance_ref"]),
    )


def upsert_observations(
    con: duckdb.DuckDBPyConnection,
    records: list[dict[str, Any]],
) -> int:
    """Validate and idempotently upsert a batch of observations into `fact_observations`."""
    if not records:
        return 0

    known_sources = {r[0] for r in con.execute("SELECT source_id FROM dim_data_sources").fetchall()}
    known_entities = {r[0] for r in con.execute("SELECT entity_id FROM dim_entities").fetchall()}
    known_products = {r[0] for r in con.execute("SELECT product_id FROM dim_products").fetchall()}

    rows = [
        _validate_observation_record(rec, known_sources, known_entities, known_products)
        for rec in records
    ]

    columns = [
        "observation_key",
        "source_id",
        "entity_id",
        "product_id",
        "metric_name",
        "value",
        "unit",
        "currency",
        "native_frequency",
        "observed_at",
        "collected_at",
        "data_quality",
        "provenance_ref",
    ]
    batch_df = pd.DataFrame(rows, columns=columns).drop_duplicates(
        subset=["observation_key"], keep="last"
    )
    con.register("_obs_batch_df", batch_df)
    try:
        con.execute("INSERT OR REPLACE INTO fact_observations SELECT * FROM _obs_batch_df")
    finally:
        con.unregister("_obs_batch_df")
    return int(len(batch_df))


def load_ports_json(
    con: duckdb.DuckDBPyConnection,
    raw_path: Path,
) -> int:
    """Load IMF PortWatch daily records from raw JSON into `fact_observations`."""
    if not raw_path.is_file():
        return 0

    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    daily = payload.get("daily_activity", [])
    if not daily:
        return 0

    port_ext = str(payload.get("port_id", "port757"))
    entity_id = PORT_EXTERNAL_TO_ENTITY.get(port_ext)
    if entity_id is None:
        raise ValueError(f"Unmapped port_id '{port_ext}' in {raw_path}")

    source_id = str(payload.get("source", "imf-portwatch"))
    collected_at = str(
        payload.get("timestamp_utc") or datetime.now(timezone.utc).isoformat()
    )
    provenance_ref = str(raw_path.as_posix())

    records: list[dict[str, Any]] = []
    for day in daily:
        obs_date = str(day["date"])
        base = {
            "source_id": source_id,
            "entity_id": entity_id,
            "native_frequency": "daily",
            "observed_at": obs_date,
            "collected_at": collected_at,
            "data_quality": "observed",
            "provenance_ref": provenance_ref,
        }
        records.extend(
            [
                {**base, "product_id": None, "metric_name": "portcalls_total", "value": float(day.get("portcalls", 0)), "unit": "count"},
                {**base, "product_id": None, "metric_name": "import_volume", "value": float(day.get("import_mt", 0)), "unit": "metric_tons"},
                {**base, "product_id": None, "metric_name": "export_volume", "value": float(day.get("export_mt", 0)), "unit": "metric_tons"},
                {**base, "product_id": "cargo:container", "metric_name": "portcalls", "value": float(day.get("portcalls_container", 0)), "unit": "count"},
                {**base, "product_id": "cargo:dry_bulk", "metric_name": "portcalls", "value": float(day.get("portcalls_dry_bulk", 0)), "unit": "count"},
                {**base, "product_id": "cargo:general_cargo", "metric_name": "portcalls", "value": float(day.get("portcalls_general_cargo", 0)), "unit": "count"},
                {**base, "product_id": "cargo:tanker", "metric_name": "portcalls", "value": float(day.get("portcalls_tanker", 0)), "unit": "count"},
                {**base, "product_id": "cargo:roro", "metric_name": "portcalls", "value": float(day.get("portcalls_roro", 0)), "unit": "count"},
                {**base, "product_id": "cargo:container", "metric_name": "import_volume", "value": float(day.get("import_container_mt", 0)), "unit": "metric_tons"},
                {**base, "product_id": "cargo:dry_bulk", "metric_name": "import_volume", "value": float(day.get("import_dry_bulk_mt", 0)), "unit": "metric_tons"},
                {**base, "product_id": "cargo:tanker", "metric_name": "import_volume", "value": float(day.get("import_tanker_mt", 0)), "unit": "metric_tons"},
            ]
        )

    return upsert_observations(con, records)


def load_weather_json(
    con: duckdb.DuckDBPyConnection,
    raw_path: Path,
) -> int:
    """Load Open-Meteo hourly forecasts into `fact_observations` preserving hourly frequency."""
    if not raw_path.is_file():
        return 0

    raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
    is_multi = isinstance(raw_data, list)
    points = raw_data if is_multi else [raw_data]
    collected_at = datetime.fromtimestamp(
        raw_path.stat().st_mtime, tz=timezone.utc
    ).isoformat()
    provenance_ref = str(raw_path.as_posix())

    metric_specs = (
        ("temperature_2m", "temperature_2m", "celsius"),
        ("rain", "rain", "mm"),
        ("wind_speed_10m", "wind_speed_10m", "km/h"),
        ("relative_humidity_2m", "relative_humidity_2m", "pct"),
    )

    records: list[dict[str, Any]] = []
    for idx, point in enumerate(points):
        hourly = point.get("hourly", {}) if isinstance(point, dict) else {}
        times = hourly.get("time", [])
        entity_id = WAYPOINT_TO_ENTITY[idx] if is_multi and idx in WAYPOINT_TO_ENTITY else "city:KENBO"
        for t_idx, timestamp in enumerate(times):
            for raw_key, metric_name, unit in metric_specs:
                series = hourly.get(raw_key, [])
                if t_idx >= len(series) or series[t_idx] is None:
                    continue
                records.append(
                    {
                        "source_id": "open-meteo",
                        "entity_id": entity_id,
                        "product_id": None,
                        "metric_name": metric_name,
                        "value": float(series[t_idx]),
                        "unit": unit,
                        "native_frequency": "hourly",
                        "observed_at": str(timestamp),
                        "collected_at": collected_at,
                        "data_quality": "forecast",
                        "provenance_ref": provenance_ref,
                    }
                )

    return upsert_observations(con, records)


def load_marine_json(
    con: duckdb.DuckDBPyConnection,
    raw_path: Path,
) -> int:
    """Load Open-Meteo Marine hourly wave/swell forecasts into `fact_observations`."""
    if not raw_path.is_file():
        return 0

    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    hourly = payload.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        return 0

    port_ext = str(payload.get("port_id", "port757"))
    entity_id = PORT_EXTERNAL_TO_ENTITY.get(port_ext, "port:KEMBA")
    collected_at = str(
        payload.get("timestamp_utc") or datetime.now(timezone.utc).isoformat()
    )
    provenance_ref = str(raw_path.as_posix())

    metric_specs = (
        ("wave_height", "wave_height", "meters"),
        ("swell_wave_height", "swell_wave_height", "meters"),
        ("wave_period", "wave_period", "seconds"),
    )
    records: list[dict[str, Any]] = []
    for t_idx, timestamp in enumerate(times):
        for raw_key, metric_name, unit in metric_specs:
            series = hourly.get(raw_key, [])
            if t_idx >= len(series) or series[t_idx] is None:
                continue
            records.append(
                {
                    "source_id": "open-meteo-marine",
                    "entity_id": entity_id,
                    "product_id": None,
                    "metric_name": metric_name,
                    "value": float(series[t_idx]),
                    "unit": unit,
                    "native_frequency": "hourly",
                    "observed_at": str(timestamp),
                    "collected_at": collected_at,
                    "data_quality": "forecast",
                    "provenance_ref": provenance_ref,
                }
            )

    return upsert_observations(con, records)


def load_roads_summary(
    con: duckdb.DuckDBPyConnection,
    parquet_path: Path,
) -> int:
    """Load static OpenStreetMap Nairobi road network aggregates into `fact_observations`."""
    if not parquet_path.is_file():
        return 0

    df = pd.read_parquet(parquet_path, columns=["highway", "length"])
    if df.empty:
        return 0

    mtime_iso = datetime.fromtimestamp(
        parquet_path.stat().st_mtime, tz=timezone.utc
    ).isoformat()
    observed_day = mtime_iso[:10]
    provenance_ref = str(parquet_path.as_posix())

    total_km = round(float(df["length"].fillna(0).sum()) / 1000.0, 2)
    primary_types = {"motorway", "trunk", "primary", "secondary"}
    arterial_mask = df["highway"].astype(str).apply(
        lambda val: any(part.strip() in primary_types for part in val.split(","))
    )
    arterial_km = round(float(df.loc[arterial_mask, "length"].fillna(0).sum()) / 1000.0, 2)

    records = [
        {
            "source_id": "openstreetmap",
            "entity_id": "city:KENBO",
            "product_id": None,
            "metric_name": "road_segments_count",
            "value": float(len(df)),
            "unit": "count",
            "native_frequency": "static",
            "observed_at": observed_day,
            "collected_at": mtime_iso,
            "data_quality": "static",
            "provenance_ref": provenance_ref,
        },
        {
            "source_id": "openstreetmap",
            "entity_id": "city:KENBO",
            "product_id": None,
            "metric_name": "road_total_length",
            "value": total_km,
            "unit": "km",
            "native_frequency": "static",
            "observed_at": observed_day,
            "collected_at": mtime_iso,
            "data_quality": "static",
            "provenance_ref": provenance_ref,
        },
        {
            "source_id": "openstreetmap",
            "entity_id": "city:KENBO",
            "product_id": None,
            "metric_name": "road_arterial_length",
            "value": arterial_km,
            "unit": "km",
            "native_frequency": "static",
            "observed_at": observed_day,
            "collected_at": mtime_iso,
            "data_quality": "static",
            "provenance_ref": provenance_ref,
        },
    ]
    return upsert_observations(con, records)


def load_world_bank_json(
    con: duckdb.DuckDBPyConnection,
    raw_path: Path,
) -> int:
    """Load annual World Bank national macro observations into `fact_observations`."""
    if not raw_path.is_file():
        return 0

    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    observations = payload.get("observations", [])
    if not observations:
        return 0

    collected_at = str(
        payload.get("timestamp_utc") or datetime.now(timezone.utc).isoformat()
    )
    provenance_ref = str(raw_path.as_posix())
    records: list[dict[str, Any]] = []

    for obs in observations:
        iso3 = str(obs["country_iso3"]).upper()
        entity_id = f"country:{iso3}"
        upsert_entity(
            con,
            {
                "entity_id": entity_id,
                "entity_type": "country",
                "name": str(obs.get("country_name") or iso3),
                "iso3": iso3,
            },
        )
        records.append(
            {
                "source_id": "world-bank",
                "entity_id": entity_id,
                "product_id": None,
                "metric_name": str(obs["metric_name"]),
                "value": float(obs["value"]),
                "unit": str(obs["unit"]),
                "currency": obs.get("currency"),
                "native_frequency": "annual",
                "observed_at": str(obs["year"]),
                "collected_at": collected_at,
                "data_quality": "observed",
                "provenance_ref": provenance_ref,
            }
        )

    return upsert_observations(con, records)


def load_wfp_prices_json(
    con: duckdb.DuckDBPyConnection,
    raw_path: Path,
) -> int:
    """Load monthly WFP/HDX market prices, registering real markets in `dim_entities`."""
    if not raw_path.is_file():
        return 0

    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    observations = payload.get("observations", [])
    if not observations:
        return 0

    collected_at = str(
        payload.get("timestamp_utc") or datetime.now(timezone.utc).isoformat()
    )
    provenance_ref = str(raw_path.as_posix())
    seen_markets: set[str] = set()
    records: list[dict[str, Any]] = []

    for obs in observations:
        iso3 = str(obs["country_iso3"]).upper()
        market_entity_id = str(obs["market_entity_id"])
        country_entity_id = f"country:{iso3}"

        if market_entity_id not in seen_markets:
            upsert_entity(
                con,
                {
                    "entity_id": market_entity_id,
                    "entity_type": "market",
                    "name": str(obs["market_name"]),
                    "iso3": iso3,
                    "external_id": obs.get("market_id"),
                    "parent_entity_id": country_entity_id,
                    "latitude": obs.get("latitude"),
                    "longitude": obs.get("longitude"),
                },
            )
            upsert_entity_link(
                con,
                {
                    "from_entity_id": market_entity_id,
                    "to_entity_id": country_entity_id,
                    "relation_type": "located_in",
                    "confidence": "verified",
                    "notes": f"WFP market monitor location ({obs.get('admin1') or iso3}).",
                },
            )
            seen_markets.add(market_entity_id)

        pricetype_slug = str(obs.get("pricetype") or "retail").strip().lower().replace(" ", "_")
        commodity_slug = (
            str(obs["commodity"]).strip().lower().replace("(", "").replace(")", "").replace(" ", "_")
        )
        metric_name = f"market_price_{pricetype_slug}_{commodity_slug}"
        flag = str(obs.get("priceflag") or "actual").lower()
        quality = "observed" if "actual" in flag else "estimated"

        records.append(
            {
                "source_id": "wfp-hdx",
                "entity_id": market_entity_id,
                "product_id": str(obs["product_id"]),
                "metric_name": metric_name,
                "value": float(obs["price"]),
                "unit": str(obs["unit"]),
                "currency": str(obs["currency"]),
                "native_frequency": "monthly",
                "observed_at": str(obs["date"]),
                "collected_at": collected_at,
                "data_quality": quality,
                "provenance_ref": provenance_ref,
            }
        )

    return upsert_observations(con, records)


def export_layer_parquet(
    con: duckdb.DuckDBPyConnection,
    output_dir: Path,
) -> list[str]:
    """Export canonical DuckDB tables as portable Parquet datasets."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tables = (
        "dim_data_sources",
        "dim_entities",
        "dim_entity_links",
        "dim_products",
        "fact_observations",
    )
    written: list[str] = []
    for table in tables:
        target = output_dir / f"{table}.parquet"
        con.execute(
            f"COPY (SELECT * FROM {table}) TO ? (FORMAT PARQUET)",
            [str(target)],
        )
        written.append(str(target))
    return written


def get_data_layer_summary(db_path: Path | str | None = None) -> dict[str, Any]:
    """Return a structured summary of entities, sources, and observations in DuckDB."""
    path = Path(db_path) if db_path is not None else None
    con = connect_data_layer(path, read_only=False)
    try:
        initialize_schema(con)
        counts = {
            table: int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "dim_data_sources",
                "dim_entities",
                "dim_entity_links",
                "dim_products",
                "fact_observations",
            )
        }
        coverage_rows = con.execute(
            """
            SELECT
                entity_id,
                entity_type,
                entity_name,
                iso3,
                source_id,
                native_frequency,
                data_quality,
                observation_count,
                first_observed_at,
                last_observed_at
            FROM v_entity_coverage
            ORDER BY source_id, entity_id
            """
        ).fetchall()
        coverage = [
            {
                "entity_id": r[0],
                "entity_type": r[1],
                "entity_name": r[2],
                "iso3": r[3],
                "source_id": r[4],
                "native_frequency": r[5],
                "data_quality": r[6],
                "observation_count": int(r[7]),
                "first_observed_at": r[8],
                "last_observed_at": r[9],
            }
            for r in coverage_rows
        ]
        return {
            "tables": counts,
            "coverage": coverage,
        }
    finally:
        con.close()


def build_data_layer(
    *,
    data_root: Path | None = None,
    db_path: Path | str | None = None,
    export_parquet: bool = True,
) -> dict[str, Any]:
    """Initialize schema, seed canonical references, load all local sources, and export Parquet."""
    root = data_root or (Path(__file__).resolve().parents[2] / "data")
    con = connect_data_layer(db_path)
    try:
        initialize_schema(con)
        seeded = seed_reference_data(con)
        loaded = {
            "ports": load_ports_json(con, root / "raw" / "ports.json"),
            "weather": load_weather_json(con, root / "raw" / "weather.json"),
            "marine": load_marine_json(con, root / "raw" / "marine.json"),
            "roads": load_roads_summary(con, root / "processed" / "osm_roads.parquet"),
            "world_bank_macro": load_world_bank_json(con, root / "raw" / "world_bank_macro.json"),
            "wfp_market_prices": load_wfp_prices_json(con, root / "raw" / "wfp_prices.json"),
        }
        parquet_files = (
            export_layer_parquet(con, root / "processed" / "data_layer")
            if export_parquet
            else []
        )
        total_observations = int(
            con.execute("SELECT COUNT(*) FROM fact_observations").fetchone()[0]
        )
    finally:
        con.close()

    return {
        "seeded": seeded,
        "loaded_records": loaded,
        "total_observations": total_observations,
        "parquet_files": parquet_files,
    }


def main() -> None:
    print("🏗️ Building African Economic Data Layer (DuckDB + Parquet)...")
    result = build_data_layer()
    print(f"✅ Seeded reference tables: {result['seeded']}")
    print(f"📥 Loaded observations by source: {result['loaded_records']}")
    print(f"📊 Total rows in fact_observations: {result['total_observations']}")
    print(f"💾 Exported {len(result['parquet_files'])} Parquet tables to data/processed/data_layer/")


if __name__ == "__main__":
    main()
