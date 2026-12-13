import unittest
from unittest.mock import Mock, patch

from src.ingestion.weather import fetch_weather
from src.transformation.weather_transform import transform_weather_data
from src.utils.corridor import CORRIDOR_WAYPOINTS
from src.validation.weather_validation import validate_weather


def forecast_for(waypoint, rain, wind):
    return {
        "latitude": waypoint["latitude"],
        "longitude": waypoint["longitude"],
        "hourly": {
            "time": ["2026-12-13T18:00", "2026-12-13T19:00"],
            "temperature_2m": [22, 23],
            "rain": [rain, rain],
            "wind_speed_10m": [wind, wind],
            "relative_humidity_2m": [60, 65],
        },
    }


class CorridorWeatherTests(unittest.TestCase):
    def test_collector_requests_all_three_corridor_waypoints(self):
        forecasts = [
            forecast_for(waypoint, rain=0, wind=10)
            for waypoint in CORRIDOR_WAYPOINTS
        ]
        response = Mock()
        response.json.return_value = forecasts

        with patch("src.ingestion.weather.requests.get", return_value=response) as get:
            result = fetch_weather()

        self.assertEqual(len(result), 3)
        params = get.call_args.kwargs["params"]
        self.assertEqual(
            params["latitude"],
            "-4.0435,-1.2864,0.3476",
        )
        self.assertEqual(params["timezone"], "GMT")

    def test_multi_location_forecast_validates_and_transforms_by_waypoint(self):
        forecasts = [
            forecast_for(CORRIDOR_WAYPOINTS[0], rain=0, wind=10),
            forecast_for(CORRIDOR_WAYPOINTS[1], rain=3, wind=10),
            forecast_for(CORRIDOR_WAYPOINTS[2], rain=3, wind=30),
        ]

        self.assertTrue(validate_weather(forecasts))
        transformed = transform_weather_data(forecasts)

        self.assertEqual(len(transformed), 6)
        self.assertEqual(set(transformed["location"]), {"Mombasa", "Nairobi", "Kampala"})
        self.assertEqual(
            set(transformed.loc[transformed["location"] == "Mombasa", "transport_risk_level"]),
            {"LOW"},
        )
        self.assertEqual(
            set(transformed.loc[transformed["location"] == "Nairobi", "transport_risk_level"]),
            {"MODERATE"},
        )
        self.assertEqual(
            set(transformed.loc[transformed["location"] == "Kampala", "transport_risk_level"]),
            {"HIGH"},
        )

    def test_single_location_legacy_forecast_still_transforms(self):
        legacy = forecast_for(CORRIDOR_WAYPOINTS[1], rain=0, wind=0)

        transformed = transform_weather_data(legacy)

        self.assertEqual(set(transformed["location"]), {"Nairobi"})

    def test_weather_validator_rejects_misaligned_hourly_series(self):
        forecast = forecast_for(CORRIDOR_WAYPOINTS[0], rain=0, wind=10)
        forecast["hourly"]["rain"].pop()

        with self.assertRaisesRegex(ValueError, "Length mismatch"):
            validate_weather(forecast)


if __name__ == "__main__":
    unittest.main()
