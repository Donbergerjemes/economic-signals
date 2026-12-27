"""
Ports Data Validation

Author:
Data African

Validates IMF PortWatch daily port activity payloads before storage or transformation.
"""

from __future__ import annotations

from typing import Any


REQUIRED_TOP_LEVEL_KEYS = (
    "source",
    "port_id",
    "port_name",
    "country",
    "timestamp_utc",
    "data_quality",
    "metrics",
    "daily_activity",
)

REQUIRED_DAILY_NUMERIC_KEYS = (
    "portcalls",
    "import_mt",
    "export_mt",
)


def validate_ports(data: dict[str, Any]) -> bool:
    """Validate that an IMF PortWatch port activity payload matches the expected schema."""
    if not isinstance(data, dict):
        raise TypeError("Ports data must be a dictionary")

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in data:
            raise ValueError(f"Missing required field in ports payload: '{key}'")

    if not isinstance(data["metrics"], dict):
        raise TypeError("'metrics' must be a dictionary")

    daily_activity = data["daily_activity"]
    if not isinstance(daily_activity, list) or len(daily_activity) == 0:
        raise ValueError("'daily_activity' must be a non-empty list")

    for index, record in enumerate(daily_activity):
        if not isinstance(record, dict):
            raise TypeError(f"Daily record at index {index} must be a dictionary")

        date_value = record.get("date")
        if not isinstance(date_value, str) or not date_value.strip():
            raise ValueError(f"Missing or invalid 'date' in daily record {index}")

        for numeric_key in REQUIRED_DAILY_NUMERIC_KEYS:
            value = record.get(numeric_key)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(
                    f"Field '{numeric_key}' in daily record {index} must be numeric"
                )
            if value < 0:
                raise ValueError(
                    f"Field '{numeric_key}' in daily record {index} cannot be negative"
                )

    print(
        f"✅ Ports data schema validation passed ({len(daily_activity)} daily record(s))!"
    )
    return True
