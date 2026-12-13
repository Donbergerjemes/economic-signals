"""API request and response schemas."""

from pydantic import BaseModel, Field


class TradeEstimateRequestSchema(BaseModel):
    origin: str = Field(min_length=2, description="Trade origin")
    destination: str = Field(min_length=2, description="Trade destination")
    goods_value_usd: float = Field(gt=0)
    freight_usd: float = Field(ge=0)
    insurance_usd: float = Field(default=0, ge=0)
    customs_rate: float = Field(default=0.25, ge=0, le=1)
    port_handling_usd: float = Field(default=0, ge=0)
    inland_transport_usd: float = Field(default=0, ge=0)
    other_costs_usd: float = Field(default=0, ge=0)
    port_wait_hours: float = Field(default=0, ge=0)
    berth_occupancy_rate: float = Field(default=0, ge=0, le=1)
    weather_risk: str = Field(default="LOW", pattern="^(LOW|MODERATE|HIGH)$")


class TradeOutcomeSchema(BaseModel):
    actual_landed_cost_usd: float = Field(gt=0)
    actual_transit_hours: float | None = Field(default=None, ge=0)
