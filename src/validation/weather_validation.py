"""Validation for Open-Meteo hourly forecast payloads."""


REQUIRED_HOURLY_FIELDS = (
    "time",
    "temperature_2m",
    "rain",
    "wind_speed_10m",
    "relative_humidity_2m",
)


def _validate_weather_point(data: dict) -> None:
    if not isinstance(data, dict):
        raise TypeError("Each weather location must be a dictionary")

    required_fields = ("latitude", "longitude", "hourly")
    for field in required_fields:
        if field not in data:
            raise ValueError(f"Missing required field: {field}")

    hourly = data["hourly"]
    if not isinstance(hourly, dict):
        raise TypeError("'hourly' must be a dictionary")

    for field in REQUIRED_HOURLY_FIELDS:
        if field not in hourly:
            raise ValueError(f"Missing hourly variable: {field}")
        if not isinstance(hourly[field], list):
            raise TypeError(f"Hourly variable '{field}' must be a list")

    expected_length = len(hourly["time"])
    if expected_length == 0:
        raise ValueError("Weather forecast must contain at least one time value")
    for field in REQUIRED_HOURLY_FIELDS:
        if len(hourly[field]) != expected_length:
            raise ValueError(
                f"Length mismatch in '{field}': expected {expected_length}, "
                f"got {len(hourly[field])}"
            )


def validate_weather(data: dict | list[dict]) -> bool:
    """Validate either a single forecast payload or a list of locations."""
    locations = data if isinstance(data, list) else [data]
    if not locations:
        raise ValueError("Weather response must contain at least one location")

    for location in locations:
        _validate_weather_point(location)

    print(f"Weather data validation passed for {len(locations)} location(s)")
    return True
