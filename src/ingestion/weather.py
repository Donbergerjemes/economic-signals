"""
Weather Data Collection

Author:
Data African

Description:
Download weather data from Open-Meteo API
for the Mombasa -> Kampala corridor.
"""

import json
import ssl
import httpx
import requests
from pathlib import Path

from src.storage.database import record_observation
from src.utils.corridor import CORRIDOR_WAYPOINTS
from src.validation.weather_validation import validate_weather

# Base URL without inline query parameters
URL = "https://api.open-meteo.com/v1/forecast"


def fetch_weather() -> dict | list[dict]:
    """Fetch hourly forecasts for the three pilot corridor waypoints."""
    params = {
        "latitude": ",".join(str(point["latitude"]) for point in CORRIDOR_WAYPOINTS),
        "longitude": ",".join(str(point["longitude"]) for point in CORRIDOR_WAYPOINTS),
        "hourly": "temperature_2m,rain,wind_speed_10m,relative_humidity_2m",
        "timezone": "GMT",
    }

    try:
        response = requests.get(URL, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
    except requests.exceptions.SSLError:
        # Fall back to the OS certificate trust store on hosts where certifi
        # misses a system-trusted intermediate CA.
        ssl_context = ssl.create_default_context()
        httpx_response = httpx.get(
            URL,
            params=params,
            timeout=30.0,
            verify=ssl_context,
        )
        httpx_response.raise_for_status()
        data = httpx_response.json()

    # Validate data payload structure
    validate_weather(data)

    return data


def save_weather(data: dict | list[dict]) -> str:
    """Save the forecast and append it to the local observation history."""
    path = Path("data/raw/weather.json")

    # Automatically create the data/raw directories if they don't exist yet
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    return record_observation(
        source="open-meteo",
        location="Mombasa–Nairobi–Kampala corridor",
        payload=data,
        quality="forecast",
    )


def main():
    print("Fetching weather data...")
    weather_data = fetch_weather()

    print("Saving raw data to data/raw/weather.json...")
    save_weather(weather_data)

    print("✅ Raw weather data successfully collected and saved!")


if __name__ == "__main__":
    main()