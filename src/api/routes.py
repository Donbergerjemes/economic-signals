"""Trade Intelligence API routes."""

import csv
import io
from dataclasses import asdict
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from requests import RequestException

from src.api.schemas import TradeEstimateRequestSchema, TradeOutcomeSchema
from src.ingestion.ports import fetch_ports_data, save_ports_data
from src.ingestion.weather import fetch_weather, save_weather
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
from src.utils.corridor import CORRIDOR_WAYPOINTS

router = APIRouter()


def _next_forecast_index(time_values: list[str]) -> int:
    now = datetime.now(timezone.utc)
    for index, value in enumerate(time_values):
        forecast_time = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if forecast_time.tzinfo is None:
            forecast_time = forecast_time.replace(tzinfo=timezone.utc)
        if forecast_time >= now:
            return index
    return len(time_values) - 1


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "Data African Trade Intelligence"}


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


@router.post("/v1/data/collect/weather")
def collect_corridor_weather() -> dict:
    try:
        forecasts = fetch_weather()
    except RequestException as exc:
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
    return {
        "observation_id": observation_id,
        "source": payload["source"],
        "quality": payload["data_quality"],
        "port_id": payload["port_id"],
        "port_name": payload["port_name"],
        "metrics": payload["metrics"],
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
