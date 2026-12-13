"""Deterministic landed-cost and corridor-risk engine.

The engine is intentionally transparent: it exposes every assumption and
does not present indicative figures as live market quotes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class TradeEstimateRequest:
    origin: str
    destination: str
    goods_value_usd: float
    freight_usd: float
    insurance_usd: float = 0.0
    customs_rate: float = 0.25
    port_handling_usd: float = 0.0
    inland_transport_usd: float = 0.0
    other_costs_usd: float = 0.0
    port_wait_hours: float = 0.0
    berth_occupancy_rate: float = 0.0
    weather_risk: Literal["LOW", "MODERATE", "HIGH"] = "LOW"


@dataclass(frozen=True)
class TradeEstimate:
    landed_cost_usd: float
    customs_duty_usd: float
    logistics_cost_usd: float
    landed_cost_ratio: float
    risk_score: int
    risk_level: Literal["LOW", "MODERATE", "HIGH"]
    assumptions: dict[str, float | str]


def estimate_trade(request: TradeEstimateRequest) -> TradeEstimate:
    """Calculate a landed-cost estimate and a transparent corridor-risk score."""
    numeric_values = {
        "goods_value_usd": request.goods_value_usd,
        "freight_usd": request.freight_usd,
        "insurance_usd": request.insurance_usd,
        "customs_rate": request.customs_rate,
        "port_handling_usd": request.port_handling_usd,
        "inland_transport_usd": request.inland_transport_usd,
        "other_costs_usd": request.other_costs_usd,
        "port_wait_hours": request.port_wait_hours,
        "berth_occupancy_rate": request.berth_occupancy_rate,
    }
    for name, value in numeric_values.items():
        if not isinstance(value, (int, float)) or value < 0:
            raise ValueError(f"{name} must be a non-negative number")

    if request.goods_value_usd <= 0:
        raise ValueError("goods_value_usd must be greater than zero")
    if request.customs_rate > 1:
        raise ValueError("customs_rate must be between 0 and 1")
    if request.berth_occupancy_rate > 1:
        raise ValueError("berth_occupancy_rate must be between 0 and 1")

    customs_duty = request.goods_value_usd * request.customs_rate
    logistics_cost = (
        request.freight_usd
        + request.insurance_usd
        + request.port_handling_usd
        + request.inland_transport_usd
        + request.other_costs_usd
    )
    landed_cost = request.goods_value_usd + customs_duty + logistics_cost

    wait_score = min(request.port_wait_hours / 48 * 35, 35)
    berth_score = request.berth_occupancy_rate * 30
    weather_score = {"LOW": 0, "MODERATE": 15, "HIGH": 35}[request.weather_risk]
    risk_score = round(min(wait_score + berth_score + weather_score, 100))
    risk_level: Literal["LOW", "MODERATE", "HIGH"]
    if risk_score >= 70:
        risk_level = "HIGH"
    elif risk_score >= 35:
        risk_level = "MODERATE"
    else:
        risk_level = "LOW"

    return TradeEstimate(
        landed_cost_usd=round(landed_cost, 2),
        customs_duty_usd=round(customs_duty, 2),
        logistics_cost_usd=round(logistics_cost, 2),
        landed_cost_ratio=round(landed_cost / request.goods_value_usd, 4),
        risk_score=risk_score,
        risk_level=risk_level,
        assumptions={
            "origin": request.origin.strip(),
            "destination": request.destination.strip(),
            "customs_rate": request.customs_rate,
            "port_wait_hours": request.port_wait_hours,
            "berth_occupancy_rate": request.berth_occupancy_rate,
            "weather_risk": request.weather_risk,
            "price_type": "indicative assumption, not live market quote",
        },
    )

