import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app
from src.storage.database import record_observation


class TradeIntelligenceApiTests(unittest.TestCase):
    def setUp(self):
        self.previous_database_path = os.environ.get("ECONOMIC_SIGNALS_DB_PATH")
        self.temporary_directory = tempfile.TemporaryDirectory()
        os.environ["ECONOMIC_SIGNALS_DB_PATH"] = (
            f"{self.temporary_directory.name}/economic_signals.sqlite3"
        )
        self.client = TestClient(app)

    def tearDown(self):
        if self.previous_database_path is None:
            os.environ.pop("ECONOMIC_SIGNALS_DB_PATH", None)
        else:
            os.environ["ECONOMIC_SIGNALS_DB_PATH"] = self.previous_database_path
        self.temporary_directory.cleanup()

    def test_health_endpoint(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_data_layer_summary_endpoint(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            prev = os.environ.get("DATA_AFRICAN_DUCKDB_PATH")
            os.environ["DATA_AFRICAN_DUCKDB_PATH"] = f"{tmpdir}/data_african.duckdb"
            try:
                response = self.client.get("/v1/data-layer/summary")
            finally:
                if prev is None:
                    os.environ.pop("DATA_AFRICAN_DUCKDB_PATH", None)
                else:
                    os.environ["DATA_AFRICAN_DUCKDB_PATH"] = prev

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("tables", body)
        self.assertIn("fact_observations", body["tables"])
        self.assertIn("coverage", body)

    def test_dashboard_is_served_at_root(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Observatoire", response.text)
        self.assertIn("/v1/observatory/overview", response.text)

    def test_observatory_overview_returns_real_sources_and_metrics(self):
        response = self.client.get("/v1/observatory/overview")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["corridor"]["id"], "mombasa-kampala")
        self.assertEqual(len(body["sources"]), 4)
        self.assertIn("ports", body)
        self.assertIn("marine", body)
        self.assertIn("weather", body)
        self.assertIn("roads", body)
        self.assertIn("quality_audit", body)
        self.assertEqual(len(body["quality_audit"]), 4)
        self.assertIn("intelligence", body)
        self.assertGreaterEqual(len(body["intelligence"]["operational_signals"]), 1)
        self.assertGreaterEqual(len(body["intelligence"]["investment_signals"]), 1)
        for sig in (
            *body["intelligence"]["operational_signals"],
            *body["intelligence"]["investment_signals"],
        ):
            self.assertIn("epistemic_type", sig)

    def test_estimate_endpoint(self):
        response = self.client.post(
            "/v1/trade-intelligence/estimate",
            json={
                "origin": "Port of Mombasa",
                "destination": "Kampala",
                "goods_value_usd": 10000,
                "freight_usd": 1200,
                "customs_rate": 0.25,
                "port_wait_hours": 24,
                "berth_occupancy_rate": 0.88,
                "weather_risk": "MODERATE",
            },
        )

        self.assertEqual(response.status_code, 200)
        estimate = response.json()["estimate"]
        self.assertEqual(estimate["landed_cost_usd"], 13700)
        self.assertEqual(estimate["risk_level"], "MODERATE")
        self.assertTrue(response.json()["estimate_id"])
        self.assertIsNone(response.json()["model_prediction_usd"])

    def test_completed_trade_becomes_a_training_row(self):
        estimate_response = self.client.post(
            "/v1/trade-intelligence/estimate",
            json={
                "origin": "Port of Mombasa",
                "destination": "Kampala",
                "goods_value_usd": 10000,
                "freight_usd": 1200,
            },
        )
        estimate_id = estimate_response.json()["estimate_id"]

        before_outcome = self.client.get("/v1/data/summary").json()
        self.assertEqual(before_outcome["estimate_count"], 1)
        self.assertEqual(before_outcome["completed_trade_count"], 0)
        self.assertFalse(before_outcome["training_ready"])

        outcome_response = self.client.post(
            f"/v1/trade-intelligence/estimates/{estimate_id}/outcome",
            json={
                "actual_landed_cost_usd": 14250,
                "actual_transit_hours": 168,
            },
        )

        self.assertEqual(outcome_response.status_code, 200)
        self.assertEqual(outcome_response.json()["training_records"], 1)
        dataset = self.client.get("/v1/data/training.csv")
        self.assertEqual(dataset.status_code, 200)
        self.assertIn("actual_landed_cost_usd", dataset.text)
        self.assertIn("14250.0", dataset.text)

        duplicate_response = self.client.post(
            f"/v1/trade-intelligence/estimates/{estimate_id}/outcome",
            json={"actual_landed_cost_usd": 14300},
        )
        self.assertEqual(duplicate_response.status_code, 409)

    def test_training_waits_for_real_outcomes(self):
        response = self.client.post("/v1/models/landed-cost/train")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "collecting_data")
        self.assertEqual(response.json()["training_records"], 0)

    def test_observation_snapshots_are_counted_by_source_and_quality(self):
        record_observation(
            source="open-meteo",
            location="Nairobi, Kenya",
            payload={"temperature": 22.5},
            quality="forecast",
        )

        summary = self.client.get("/v1/data/summary").json()
        self.assertEqual(summary["observation_count"], 1)
        self.assertEqual(
            summary["observation_sources"],
            [{"source": "open-meteo", "quality": "forecast", "count": 1}],
        )

    def test_weather_collection_archives_a_corridor_forecast(self):
        forecasts = [
            {
                "latitude": waypoint_lat,
                "longitude": waypoint_lon,
                "hourly": {
                    "time": ["2026-12-13T18:00"],
                    "temperature_2m": [28],
                    "rain": [0.2],
                    "wind_speed_10m": [12],
                    "relative_humidity_2m": [70],
                },
            }
            for waypoint_lat, waypoint_lon in [
                (-4.0435, 39.6682),
                (-1.2864, 36.8172),
                (0.3476, 32.5825),
            ]
        ]

        def persist_snapshot(payload):
            return record_observation(
                source="open-meteo",
                location="Mombasa–Nairobi–Kampala corridor",
                payload=payload,
                quality="forecast",
            )

        with patch("src.api.routes.fetch_weather", return_value=forecasts), patch(
            "src.api.routes.save_weather", side_effect=persist_snapshot
        ):
            response = self.client.post("/v1/data/collect/weather")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["location_count"], 3)
        self.assertEqual(
            [point["location"] for point in response.json()["preview"]],
            ["Mombasa", "Nairobi", "Kampala"],
        )
        self.assertEqual(
            self.client.get("/v1/data/summary").json()["observation_count"],
            1,
        )

    def test_ports_collection_archives_imf_portwatch_snapshot(self):
        sample_payload = {
            "source": "imf-portwatch",
            "license": "IMF PortWatch Open Data (UN Global Platform satellite AIS)",
            "port_id": "port757",
            "locode": "KE MBA",
            "port_name": "Port of Mombasa",
            "country": "Kenya",
            "iso3": "KEN",
            "corridor": "Mombasa-Kampala",
            "timestamp_utc": "2026-12-28T00:00:00+00:00",
            "data_quality": "observed_daily",
            "metrics": {
                "days_observed": 2,
                "date_start": "2026-12-17",
                "date_end": "2026-12-18",
                "latest_portcalls": 5,
                "avg_daily_portcalls": 6.0,
                "activity_ratio": 0.83,
                "latest_import_mt": 69755.0,
                "latest_export_mt": 2802.0,
                "avg_daily_import_mt": 88684.0,
                "avg_daily_export_mt": 4693.5,
                "total_import_mt": 177368.0,
                "total_export_mt": 9387.0,
                "quality": "observed_daily",
            },
            "daily_activity": [
                {"date": "2026-12-17", "portcalls": 7, "import_mt": 107613.0, "export_mt": 6585.0},
                {"date": "2026-12-18", "portcalls": 5, "import_mt": 69755.0, "export_mt": 2802.0},
            ],
        }

        def persist_ports(payload):
            return record_observation(
                source=payload["source"],
                location=payload["port_name"],
                payload=payload,
                quality=payload["data_quality"],
            )

        with patch("src.api.routes.fetch_ports_data", return_value=sample_payload), patch(
            "src.api.routes.save_ports_data", side_effect=persist_ports
        ):
            response = self.client.post("/v1/data/collect/ports?days=2")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["source"], "imf-portwatch")
        self.assertEqual(body["quality"], "observed_daily")
        self.assertEqual(body["port_id"], "port757")
        self.assertEqual(body["metrics"]["latest_portcalls"], 5)
        self.assertEqual(
            self.client.get("/v1/data/summary").json()["observation_count"],
            1,
        )


if __name__ == "__main__":
    unittest.main()
