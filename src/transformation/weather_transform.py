"""
Weather Data Transformation

Author:
Data African

Description:
Transforms raw weather JSON data into a clean
Parquet dataset and computes logistics risk indicators
for the Mombasa -> Kampala corridor.
"""

import json
from pathlib import Path

import pandas as pd

from src.utils.corridor import CORRIDOR_WAYPOINTS

def load_raw_data(file_path: Path) -> dict | list[dict]:
    """Load raw weather JSON file from disk."""

    if not file_path.exists():
        raise FileNotFoundError(
            f"Raw data file not found at: {file_path}"
        )

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def _location_name(point: dict, index: int) -> str:
    latitude = float(point["latitude"])
    longitude = float(point["longitude"])
    for waypoint in CORRIDOR_WAYPOINTS:
        if (
            abs(latitude - waypoint["latitude"]) < 0.1
            and abs(longitude - waypoint["longitude"]) < 0.1
        ):
            return str(waypoint["name"])
    return f"Corridor waypoint {index + 1}"


def transform_weather_data(raw_data: dict | list[dict]) -> pd.DataFrame:
    """Transform single- or multi-location weather JSON into hourly rows."""
    locations = raw_data if isinstance(raw_data, list) else [raw_data]
    if not locations:
        raise ValueError("Weather input must contain at least one location")

    frames = []
    for index, location_data in enumerate(locations):
        df = pd.DataFrame(location_data.get("hourly", {}))
        df["time"] = pd.to_datetime(df["time"])
        df["location"] = _location_name(location_data, index)
        df["latitude"] = location_data["latitude"]
        df["longitude"] = location_data["longitude"]

        df["heavy_rain_risk"] = df["rain"] > 2.0
        df["high_wind_risk"] = df["wind_speed_10m"] > 25.0
        df["transport_risk_level"] = "LOW"
        df.loc[
            df["heavy_rain_risk"] | df["high_wind_risk"],
            "transport_risk_level",
        ] = "MODERATE"
        df.loc[
            df["heavy_rain_risk"] & df["high_wind_risk"],
            "transport_risk_level",
        ] = "HIGH"
        frames.append(df)

    return pd.concat(frames, ignore_index=True)


def save_processed_weather(
    df: pd.DataFrame,
    output_path: Path,
) -> None:
    """Save processed weather dataset."""

    output_path.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_parquet(
        output_path / "weather.parquet",
        index=False,
    )


def main():

    raw_file = Path("data/raw/weather.json")
    processed_path = Path("data/processed")

    print("📖 Reading raw weather data...")

    raw_data = load_raw_data(raw_file)

    print("⚙️ Transforming weather dataset...")

    clean_df = transform_weather_data(raw_data)

    print(
        f"📊 Dataset shape: {clean_df.shape[0]} rows, {clean_df.shape[1]} columns"
    )

    print("💾 Saving processed dataset...")

    save_processed_weather(
        clean_df,
        processed_path,
    )

    print("✅ Weather transformation completed successfully!")


if __name__ == "__main__":
    main()