"""Trade Intelligence & Economic Observatory API routes."""

from __future__ import annotations

import csv
import io
import json
import os
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from requests import RequestException

from src.api.schemas import TradeEstimateRequestSchema, TradeOutcomeSchema
from src.data_layer.loader import build_data_layer, get_data_layer_summary
from src.data_layer.schema import connect_data_layer, initialize_schema
from src.ingestion.marine import (
    build_live_marine_summary,
    fetch_marine_data,
    save_marine_data,
    simulate_sea_state_from_wind,
)
from src.ingestion.ports import fetch_ports_data, save_ports_data
from src.ingestion.weather import fetch_weather, save_weather
from src.ingestion.wfp_prices import fetch_wfp_prices, save_wfp_prices
from src.ingestion.world_bank import fetch_world_bank_macro, save_world_bank_macro
from src.intelligence.cross_domain import build_cross_domain_intelligence
from src.intelligence.signals import build_intelligence_report
from src.storage.database import (
    EstimateNotFoundError,
    OutcomeAlreadyRecordedError,
    get_data_summary,
    get_training_records,
    record_estimate,
    record_outcome,
)
from src.trade_intelligence.cost_engine import TradeEstimateRequest, estimate_trade
from src.training.landed_cost import (
    FEATURE_COLUMNS,
    build_training_dataset,
    get_model_status,
    predict_landed_cost,
    train_landed_cost_model,
)
from src.transformation.data_quality import (
    audit_and_clean_ports,
    audit_marine_payload,
    audit_roads_dataframe,
    audit_weather_payload,
)
from src.transformation.ports_transform import save_processed_ports, transform_ports_data
from src.utils.corridor import CORRIDOR_PORTS, CORRIDOR_WAYPOINTS

router = APIRouter()

_ROADS_CACHE: dict[str, Any] = {"path": None, "mtime": None, "summary": None, "audit": None}


def _get_data_root() -> Path:
    configured = os.environ.get("ECONOMIC_SIGNALS_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "data"


def _next_forecast_index(time_values: list[str]) -> int:
    now = datetime.now(timezone.utc)
    for index, value in enumerate(time_values):
        forecast_time = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if forecast_time.tzinfo is None:
            forecast_time = forecast_time.replace(tzinfo=timezone.utc)
        if forecast_time >= now:
            return index
    return len(time_values) - 1


def _compute_weather_risk(rain_mm: float, wind_kmh: float) -> str:
    heavy_rain = rain_mm > 2.0
    high_wind = wind_kmh > 25.0
    if heavy_rain and high_wind:
        return "HIGH"
    if heavy_rain or high_wind:
        return "MODERATE"
    return "LOW"


def _load_ports_overview(data_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_path = data_root / "raw" / "ports.json"
    if not raw_path.is_file():
        _, empty_audit = audit_and_clean_ports(pd.DataFrame())
        return {"available": False}, empty_audit

    try:
        raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        _, empty_audit = audit_and_clean_ports(pd.DataFrame())
        return {"available": False}, empty_audit

    if not isinstance(raw_data, dict) or not raw_data.get("daily_activity"):
        _, empty_audit = audit_and_clean_ports(pd.DataFrame())
        return {"available": False}, empty_audit

    raw_df = transform_ports_data(raw_data)
    df, audit = audit_and_clean_ports(raw_df)

    daily_records = []
    for _, row in df.iterrows():
        daily_records.append(
            {
                "date": row["date"].strftime("%Y-%m-%d"),
                "portcalls": int(row["portcalls"]),
                "portcalls_container": int(row["portcalls_container"]),
                "portcalls_dry_bulk": int(row["portcalls_dry_bulk"]),
                "portcalls_general_cargo": int(row["portcalls_general_cargo"]),
                "portcalls_roro": int(row["portcalls_roro"]),
                "portcalls_tanker": int(row["portcalls_tanker"]),
                "import_mt": float(row["import_mt"]),
                "export_mt": float(row["export_mt"]),
                "total_trade_mt": float(row["total_trade_mt"]),
                "rolling_7d_portcalls": float(row["rolling_7d_portcalls"]),
                "rolling_7d_trade_mt": float(row["rolling_7d_trade_mt"]),
                "activity_level": str(row["activity_level"]),
                "is_anomaly": bool(row.get("is_anomaly", False)),
            }
        )

    vessel_mix = {
        "container": int(df["portcalls_container"].sum()),
        "dry_bulk": int(df["portcalls_dry_bulk"].sum()),
        "general_cargo": int(df["portcalls_general_cargo"].sum()),
        "tanker": int(df["portcalls_tanker"].sum()),
        "roro": int(df["portcalls_roro"].sum()),
    }

    latest_row = daily_records[-1]
    overview = {
        "available": True,
        "source": raw_data.get("source", "imf-portwatch"),
        "license": raw_data.get("license", "IMF PortWatch Open Data"),
        "port_id": raw_data.get("port_id"),
        "locode": raw_data.get("locode"),
        "port_name": raw_data.get("port_name"),
        "country": raw_data.get("country"),
        "iso3": raw_data.get("iso3"),
        "captured_at": raw_data.get("timestamp_utc"),
        "data_quality": raw_data.get("data_quality", "observed_daily"),
        "latest_activity_level": latest_row["activity_level"],
        "latest_rolling_7d_portcalls": latest_row["rolling_7d_portcalls"],
        "metrics": raw_data.get("metrics", {}),
        "vessel_mix": vessel_mix,
        "daily_activity": daily_records,
    }
    return overview, audit


def _load_weather_overview(data_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_path = data_root / "raw" / "weather.json"
    if not raw_path.is_file():
        return {"available": False, "waypoints": []}, audit_weather_payload([])

    try:
        raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"available": False, "waypoints": []}, audit_weather_payload([])

    audit = audit_weather_payload(raw_data)
    is_multi = isinstance(raw_data, list)
    points = raw_data if is_multi else [raw_data]
    waypoints_out: list[dict[str, Any]] = []
    total_hours = 0

    for index, point in enumerate(points):
        if not isinstance(point, dict) or not isinstance(point.get("hourly"), dict):
            continue
        hourly = point["hourly"]
        times = hourly.get("time", [])
        if not times:
            continue

        total_hours += len(times)
        current_idx = _next_forecast_index(times)
        temps = hourly.get("temperature_2m", [])
        rains = hourly.get("rain", [])
        winds = hourly.get("wind_speed_10m", [])
        humidities = hourly.get("relative_humidity_2m", [])

        current_temp = float(temps[current_idx])
        current_rain = float(rains[current_idx])
        current_wind = float(winds[current_idx])
        current_humidity = float(humidities[current_idx])

        window_end = min(current_idx + 24, len(times))
        next_24h = []
        for idx in range(current_idx, window_end):
            next_24h.append(
                {
                    "time": times[idx],
                    "temp": float(temps[idx]),
                    "rain": float(rains[idx]),
                    "wind": float(winds[idx]),
                }
            )

        max_rain_24h = max((entry["rain"] for entry in next_24h), default=current_rain)
        max_wind_24h = max((entry["wind"] for entry in next_24h), default=current_wind)

        if is_multi and index < len(CORRIDOR_WAYPOINTS):
            meta = CORRIDOR_WAYPOINTS[index]
            name = meta["name"]
            lat = meta["latitude"]
            lon = meta["longitude"]
        else:
            name = "Nairobi"
            lat = float(point.get("latitude", -1.2864))
            lon = float(point.get("longitude", 36.8172))

        waypoints_out.append(
            {
                "name": name,
                "latitude": lat,
                "longitude": lon,
                "current_time": times[current_idx],
                "temperature_2m": round(current_temp, 1),
                "rain_mm": round(current_rain, 2),
                "wind_speed_10m": round(current_wind, 1),
                "relative_humidity_2m": round(current_humidity, 1),
                "transport_risk_level": _compute_weather_risk(max_rain_24h, max_wind_24h),
                "next_24h_max_rain_mm": round(max_rain_24h, 2),
                "next_24h_max_wind_kmh": round(max_wind_24h, 1),
                "next_24h_series": next_24h,
            }
        )

    mtime_iso = datetime.fromtimestamp(
        raw_path.stat().st_mtime, tz=timezone.utc
    ).isoformat()
    overview = {
        "available": len(waypoints_out) > 0,
        "coverage_mode": "corridor_3_points" if len(waypoints_out) >= 3 else "single_point_legacy",
        "updated_at": mtime_iso,
        "total_hourly_records": total_hours,
        "waypoints": waypoints_out,
    }
    return overview, audit


def _load_marine_overview(
    data_root: Path, weather: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_path = data_root / "raw" / "marine.json"
    if raw_path.is_file():
        try:
            raw_marine = json.loads(raw_path.read_text(encoding="utf-8"))
            summary = build_live_marine_summary(raw_marine)
            if summary.get("available"):
                return summary, audit_marine_payload(raw_marine, summary)
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    # Fallback to transparent physical sea-state model derived from real Mombasa wind speeds
    if weather.get("available"):
        waypoints = weather.get("waypoints", [])
        mombasa = next(
            (w for w in waypoints if w.get("name", "").lower() == "mombasa"),
            waypoints[0] if waypoints else None,
        )
        if mombasa and mombasa.get("next_24h_series"):
            default_port = CORRIDOR_PORTS[0]
            summary = simulate_sea_state_from_wind(
                port_name=default_port["port_name"],
                latitude=default_port["latitude"],
                longitude=default_port["longitude"],
                hourly_weather=mombasa["next_24h_series"],
            )
            return summary, audit_marine_payload(None, summary)

    return {"available": False}, audit_marine_payload(None, None)


def _load_roads_overview(data_root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    parquet_path = data_root / "processed" / "osm_roads.parquet"
    if not parquet_path.is_file():
        return {"available": False}, audit_roads_dataframe(pd.DataFrame())

    stat = parquet_path.stat()
    if (
        _ROADS_CACHE["path"] == str(parquet_path)
        and _ROADS_CACHE["mtime"] == stat.st_mtime
        and _ROADS_CACHE["summary"] is not None
        and _ROADS_CACHE["audit"] is not None
    ):
        return _ROADS_CACHE["summary"], _ROADS_CACHE["audit"]

    df = pd.read_parquet(parquet_path)
    audit = audit_roads_dataframe(df)
    segment_count = int(len(df))
    total_length_km = round(float(df["length"].fillna(0).sum()) / 1000.0, 1)

    primary_types = {"motorway", "trunk", "primary", "secondary"}
    arterial_mask = df["highway"].astype(str).apply(
        lambda val: any(part.strip() in primary_types for part in val.split(","))
    )
    arterial_km = round(float(df.loc[arterial_mask, "length"].fillna(0).sum()) / 1000.0, 1)

    grouped = (
        df.assign(highway_clean=df["highway"].fillna("other").astype(str))
        .groupby("highway_clean", as_index=False)
        .agg(count=("length", "size"), length_m=("length", "sum"))
        .sort_values("count", ascending=False)
        .head(6)
    )
    top_road_types = [
        {
            "highway": str(row["highway_clean"]),
            "count": int(row["count"]),
            "length_km": round(float(row["length_m"]) / 1000.0, 1),
        }
        for _, row in grouped.iterrows()
    ]

    summary = {
        "available": True,
        "coverage_area": "Nairobi, Kenya (couverture partielle du corridor)",
        "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "segment_count": segment_count,
        "total_length_km": total_length_km,
        "arterial_km": arterial_km,
        "top_road_types": top_road_types,
    }
    _ROADS_CACHE["path"] = str(parquet_path)
    _ROADS_CACHE["mtime"] = stat.st_mtime
    _ROADS_CACHE["summary"] = summary
    _ROADS_CACHE["audit"] = audit
    return summary, audit


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "Data African Economic Observatory"}


@router.get("/v1/corridors")
def corridors() -> dict:
    return {
        "corridors": [
            {
                "id": "mombasa-kampala",
                "origin": "Port of Mombasa",
                "destination": "Kampala",
                "status": "pilot",
            }
        ]
    }


@router.get("/v1/observatory/overview")
def observatory_overview() -> dict[str, Any]:
    """Return a strictly data-driven snapshot with quality audit, sea state, and intelligence."""
    data_root = _get_data_root()
    ports, ports_audit = _load_ports_overview(data_root)
    weather, weather_audit = _load_weather_overview(data_root)
    marine, marine_audit = _load_marine_overview(data_root, weather)
    roads, roads_audit = _load_roads_overview(data_root)
    storage = get_data_summary()

    quality_audit = [ports_audit, weather_audit, marine_audit, roads_audit]
    intelligence = build_intelligence_report(
        ports=ports,
        marine=marine,
        weather=weather,
        roads=roads,
        quality_reports=quality_audit,
    )

    default_port = CORRIDOR_PORTS[0]
    nodes = [
        {
            "id": default_port["port_id"],
            "name": default_port["port_name"],
            "role": "Port maritime (IMF PortWatch + Mer + Météo)",
            "country": default_port["country"],
            "locode": default_port["locode"],
            "latitude": default_port["latitude"],
            "longitude": default_port["longitude"],
        },
        {
            "id": "nairobi",
            "name": "Nairobi",
            "role": "Hub intérieur (OSM + Météo)",
            "country": "Kenya",
            "locode": "KE NBO",
            "latitude": -1.2864,
            "longitude": 36.8172,
        },
        {
            "id": "kampala",
            "name": "Kampala",
            "role": "Destination corridor (Météo)",
            "country": "Ouganda",
            "locode": "UG KLA",
            "latitude": 0.3476,
            "longitude": 32.5825,
        },
    ]

    weather_names = ", ".join(wp["name"] for wp in weather["waypoints"]) or "Non collecté"
    sources = [
        {
            "id": "imf-portwatch",
            "name": "IMF PortWatch",
            "category": "Activité portuaire & commerce maritime",
            "status": "active" if ports["available"] else "missing",
            "quality": ports.get("data_quality", "unavailable") if ports["available"] else "missing",
            "coverage": f"{ports.get('port_name', 'Mombasa')} ({ports.get('locode', 'KE MBA')})"
            if ports["available"]
            else "Non collecté",
            "record_count": len(ports.get("daily_activity", [])),
            "record_unit": "jours observés",
            "last_updated": ports.get("metrics", {}).get("date_end") if ports["available"] else None,
            "license": ports.get("license", "IMF PortWatch Open Data"),
        },
        {
            "id": "open-meteo",
            "name": "Open-Meteo",
            "category": "Météo & risques physiques",
            "status": "active" if weather["available"] else "missing",
            "quality": "forecast" if weather["available"] else "missing",
            "coverage": weather_names,
            "record_count": weather.get("total_hourly_records", 0),
            "record_unit": "points horaires",
            "last_updated": weather.get("updated_at") if weather["available"] else None,
            "license": "Open-Meteo Open Data (CC BY 4.0)",
        },
        {
            "id": "marine-sea-state",
            "name": "État de la Mer (Mombasa)",
            "category": "Houle, vagues & fenêtre d'accostage",
            "status": "active" if marine.get("available") else "missing",
            "quality": marine.get("mode", "missing"),
            "coverage": f"Large de {marine.get('port_name', 'Mombasa')}" if marine.get("available") else "Non disponible",
            "record_count": len(marine.get("hourly_24h", [])),
            "record_unit": "heures (24h)",
            "last_updated": weather.get("updated_at") if marine.get("available") else None,
            "license": marine.get("mode_label", "Modèle physique côtier"),
        },
        {
            "id": "openstreetmap",
            "name": "OpenStreetMap",
            "category": "Infrastructure routière",
            "status": "active" if roads["available"] else "missing",
            "quality": "static_graph" if roads["available"] else "missing",
            "coverage": roads.get("coverage_area", "Non collecté")
            if roads["available"]
            else "Non collecté",
            "record_count": roads.get("segment_count", 0),
            "record_unit": "segments routiers",
            "last_updated": roads.get("updated_at") if roads["available"] else None,
            "license": "OpenStreetMap Contributors (ODbL)",
        },
    ]

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "corridor": {
            "id": "mombasa-kampala",
            "name": "Corridor Mombasa → Nairobi → Kampala",
            "countries": ["Kenya", "Ouganda"],
            "nodes": nodes,
        },
        "sources": sources,
        "ports": ports,
        "marine": marine,
        "weather": weather,
        "roads": roads,
        "quality_audit": quality_audit,
        "intelligence": intelligence,
        "storage": {
            "observation_count": storage["observation_count"],
            "observation_sources": storage["observation_sources"],
        },
    }


@router.post("/v1/trade-intelligence/estimate")
def estimate(request: TradeEstimateRequestSchema) -> dict:
    request_data = request.model_dump()
    try:
        result = estimate_trade(
            TradeEstimateRequest(
                origin=request.origin,
                destination=request.destination,
                goods_value_usd=request.goods_value_usd,
                freight_usd=request.freight_usd,
                insurance_usd=request.insurance_usd,
                customs_rate=request.customs_rate,
                port_handling_usd=request.port_handling_usd,
                inland_transport_usd=request.inland_transport_usd,
                other_costs_usd=request.other_costs_usd,
                port_wait_hours=request.port_wait_hours,
                berth_occupancy_rate=request.berth_occupancy_rate,
                weather_risk=request.weather_risk,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    estimate_data = asdict(result)
    estimate_id = record_estimate(request_data, estimate_data)
    model_prediction = predict_landed_cost(request_data)

    return {
        "corridor": f"{request.origin} -> {request.destination}",
        "estimate_id": estimate_id,
        "estimate": estimate_data,
        "model_prediction_usd": model_prediction,
    }


@router.post("/v1/trade-intelligence/estimates/{estimate_id}/outcome")
def submit_outcome(estimate_id: str, outcome: TradeOutcomeSchema) -> dict:
    try:
        recorded_at = record_outcome(
            estimate_id=estimate_id,
            actual_landed_cost_usd=outcome.actual_landed_cost_usd,
            actual_transit_hours=outcome.actual_transit_hours,
        )
    except EstimateNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OutcomeAlreadyRecordedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return {
        "estimate_id": estimate_id,
        "recorded_at": recorded_at,
        "training_records": len(get_training_records()),
    }


@router.get("/v1/data/summary")
def data_summary() -> dict:
    return {
        **get_data_summary(),
        "model": get_model_status(),
    }


@router.get("/v1/data-layer/summary")
def data_layer_summary() -> dict:
    """Inspect entity, source, and multi-frequency observation coverage in DuckDB."""
    return get_data_layer_summary()


@router.get("/v1/intelligence/cross-domain")
def cross_domain_intelligence() -> dict:
    """Return cross-domain East African macro, WFP market prices, and epistemic findings from DuckDB."""
    return build_cross_domain_intelligence()


@router.get("/v1/data-layer/economics")
def data_layer_economics() -> dict:
    """Return latest national macroeconomic indicators and regional market prices from DuckDB."""
    con = connect_data_layer(read_only=False)
    try:
        initialize_schema(con)
        macro_rows = con.execute(
            """
            SELECT iso3, entity_name, metric_name, value, unit, observed_at, native_frequency
            FROM v_observations_enriched
            WHERE source_id = 'world-bank'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY iso3, metric_name ORDER BY observed_at DESC) = 1
            ORDER BY iso3, metric_name
            """
        ).fetchall()
        price_rows = con.execute(
            """
            SELECT iso3, entity_name, product_id, product_name, metric_name, value, unit, currency, observed_at, data_quality
            FROM v_observations_enriched
            WHERE source_id = 'wfp-hdx'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY entity_id, product_id, metric_name ORDER BY observed_at DESC) = 1
            ORDER BY observed_at DESC, iso3, entity_name
            LIMIT 40
            """
        ).fetchall()
    finally:
        con.close()

    return {
        "macro_latest": [
            {
                "iso3": r[0],
                "country": r[1],
                "metric_name": r[2],
                "value": r[3],
                "unit": r[4],
                "year": r[5],
                "native_frequency": r[6],
            }
            for r in macro_rows
        ],
        "market_prices_latest": [
            {
                "iso3": r[0],
                "market": r[1],
                "product_id": r[2],
                "product_name": r[3],
                "metric_name": r[4],
                "price": r[5],
                "unit": r[6],
                "currency": r[7],
                "observed_at": r[8],
                "data_quality": r[9],
            }
            for r in price_rows
        ],
    }


@router.post("/v1/data/collect/weather")
def collect_corridor_weather() -> dict:
    try:
        forecasts = fetch_weather()
    except (RequestException, httpx.HTTPError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Open-Meteo request failed: {exc}",
        ) from exc

    observation_id = save_weather(forecasts)
    forecast_points = forecasts if isinstance(forecasts, list) else [forecasts]
    preview = []
    for index, point in enumerate(forecast_points):
        hourly = point["hourly"]
        forecast_index = _next_forecast_index(hourly["time"])
        waypoint = CORRIDOR_WAYPOINTS[min(index, len(CORRIDOR_WAYPOINTS) - 1)]
        preview.append(
            {
                "location": waypoint["name"],
                "forecast_time": hourly["time"][forecast_index],
                "temperature_2m": hourly["temperature_2m"][forecast_index],
                "rain_mm": hourly["rain"][forecast_index],
                "wind_speed_10m": hourly["wind_speed_10m"][forecast_index],
            }
        )

    return {
        "observation_id": observation_id,
        "source": "open-meteo",
        "quality": "forecast",
        "location_count": len(preview),
        "preview": preview,
    }


@router.post("/v1/data/collect/ports")
def collect_port_activity(days: int = 30) -> dict:
    try:
        payload = fetch_ports_data(days=days)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"IMF PortWatch request failed: {exc}",
        ) from exc

    observation_id = save_ports_data(payload)
    try:
        save_processed_ports(transform_ports_data(payload), _get_data_root() / "processed")
    except Exception:
        pass

    return {
        "observation_id": observation_id,
        "source": payload["source"],
        "quality": payload["data_quality"],
        "port_id": payload["port_id"],
        "port_name": payload["port_name"],
        "metrics": payload["metrics"],
    }


@router.post("/v1/data/collect/marine")
def collect_marine_forecast(forecast_days: int = 3) -> dict:
    try:
        payload = fetch_marine_data(forecast_days=forecast_days)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Open-Meteo Marine request failed: {exc}",
        ) from exc

    observation_id = save_marine_data(payload)
    summary = build_live_marine_summary(payload)
    return {
        "observation_id": observation_id,
        "source": payload["source"],
        "quality": payload["data_quality"],
        "port_name": payload["port_name"],
        "current_wave_height_m": summary.get("current_wave_height_m"),
        "berthing_status": summary.get("berthing_status"),
    }


@router.post("/v1/data/collect/macro")
def collect_world_bank_macro() -> dict:
    try:
        payload = fetch_world_bank_macro()
    except (ValueError, httpx.HTTPError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"World Bank API request failed: {exc}",
        ) from exc

    observation_id = save_world_bank_macro(payload)
    layer_res = build_data_layer(export_parquet=True)
    return {
        "observation_id": observation_id,
        "source": payload["source"],
        "native_frequency": payload["native_frequency"],
        "countries": payload["countries"],
        "stats": payload["stats"],
        "data_layer_loaded": layer_res["loaded_records"]["world_bank_macro"],
    }


@router.post("/v1/data/collect/prices")
def collect_wfp_market_prices(min_date: str = "2022-01-01") -> dict:
    try:
        payload = fetch_wfp_prices(min_date=min_date)
    except (ValueError, RuntimeError, httpx.HTTPError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"WFP/HDX request failed: {exc}",
        ) from exc

    observation_id = save_wfp_prices(payload)
    layer_res = build_data_layer(export_parquet=True)
    return {
        "observation_id": observation_id,
        "source": payload["source"],
        "native_frequency": payload["native_frequency"],
        "countries": payload["countries"],
        "observations_count": len(payload["observations"]),
        "country_metadata": payload["country_metadata"],
        "data_layer_loaded": layer_res["loaded_records"]["wfp_market_prices"],
    }


@router.get("/v1/data/training.csv")
def training_dataset_csv() -> Response:
    rows = build_training_dataset()
    fieldnames = [
        "estimate_id",
        "created_at",
        *FEATURE_COLUMNS,
        "estimated_landed_cost_usd",
        "actual_landed_cost_usd",
        "actual_transit_hours",
    ]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="trade_training_dataset.csv"'},
    )


@router.post("/v1/models/landed-cost/train")
def train_landed_cost() -> dict:
    return train_landed_cost_model()
