"""
Market Price Data Validation (WFP / HDX)

Author:
Data African
"""

from __future__ import annotations

import math
from typing import Any


REQUIRED_TOP_LEVEL = (
    "source",
    "license",
    "native_frequency",
    "timestamp_utc",
    "countries",
    "observations",
)


def validate_market_prices(data: dict[str, Any]) -> bool:
    """Validate normalized WFP/HDX market price payload."""
    if not isinstance(data, dict):
        raise TypeError("Market prices payload must be a dictionary")

    for key in REQUIRED_TOP_LEVEL:
        if key not in data:
            raise ValueError(f"Missing required field in market prices payload: '{key}'")

    if data["native_frequency"] != "monthly":
        raise ValueError(
            f"WFP market prices must preserve native_frequency='monthly', got {data['native_frequency']!r}"
        )

    observations = data["observations"]
    if not isinstance(observations, list) or len(observations) == 0:
        raise ValueError("Market prices payload must contain a non-empty 'observations' list")

    for idx, obs in enumerate(observations):
        if not isinstance(obs, dict):
            raise TypeError(f"Price observation {idx} must be a dictionary")

        for field in (
            "country_iso3",
            "market_name",
            "commodity",
            "product_id",
            "date",
            "currency",
            "unit",
            "pricetype",
        ):
            val = obs.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Price observation {idx} missing valid '{field}'")

        price = obs.get("price")
        if (
            isinstance(price, bool)
            or not isinstance(price, (int, float))
            or math.isnan(float(price))
            or float(price) <= 0
        ):
            raise ValueError(f"Price observation {idx} must have positive numeric price, got {price!r}")

    return True
