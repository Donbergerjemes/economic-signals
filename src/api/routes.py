"""Trade Intelligence API routes."""

from fastapi import APIRouter, HTTPException

from src.api.schemas import TradeEstimateRequestSchema
from src.trade_intelligence.cost_engine import TradeEstimateRequest, estimate_trade

router = APIRouter()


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

    return {
        "corridor": f"{request.origin} -> {request.destination}",
        "estimate": result.__dict__,
    }
