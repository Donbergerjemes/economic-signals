"""
Weather Data Collection

Author:
Data African

Description:
Download weather data from Open-Meteo API
for the Mombasa -> Kampala corridor.
"""

import json
import requests
from pathlib import Path

from src.storage.database import record_observation
from src.validation.weather_validation import validate_weather

# Base URL without inline query parameters
URL = "https://api.open-meteo.com/v1/forecast"


def fetch_weather() -> dict:
    """Fetch raw weather data from Open-Meteo API and validate it."""
    params = {
        "latitude": -1.286389,
        "longitude": 36.817223,
        "hourly": "temperature_2m,rain,wind_speed_10m,relative_humidity_2m",
    }

    # requests smoothly appends params to the base URL
    response = requests.get(URL, params=params)
    response.raise_for_status()

    data = response.json()

    # Validate data payload structure
    validate_weather(data)

    return data


def save_weather(data: dict) -> None:
    """Save the validated weather data to disk as raw JSON."""
    path = Path("data/raw/weather.json")

    # Automatically create the data/raw directories if they don't exist yet
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    record_observation(
        source="open-meteo",
        location="Nairobi, Kenya",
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