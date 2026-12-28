"""
Macroeconomic Data Validation (World Bank WDI)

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


def validate_macro(data: dict[str, Any]) -> bool:
    """Validate normalized World Bank macroeconomic payload."""
    if not isinstance(data, dict):
        raise TypeError("Macro payload must be a dictionary")

    for key in REQUIRED_TOP_LEVEL:
        if key not in data:
            raise ValueError(f"Missing required field in macro payload: '{key}'")

    if data["native_frequency"] != "annual":
        raise ValueError(
            f"World Bank macro data must preserve native_frequency='annual', got {data['native_frequency']!r}"
        )

    observations = data["observations"]
    if not isinstance(observations, list) or len(observations) == 0:
        raise ValueError("Macro payload must contain a non-empty 'observations' list")

    for idx, obs in enumerate(observations):
        if not isinstance(obs, dict):
            raise TypeError(f"Macro observation {idx} must be a dictionary")
        for field in ("country_iso3", "indicator_code", "metric_name", "year", "unit"):
            val = obs.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Macro observation {idx} missing valid '{field}'")
        if len(obs["country_iso3"]) != 3:
            raise ValueError(f"Invalid ISO3 country code in observation {idx}: {obs['country_iso3']!r}")
        value = obs.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or math.isnan(float(value)):
            raise ValueError(f"Macro observation {idx} has non-numeric value: {value!r}")

    return True
