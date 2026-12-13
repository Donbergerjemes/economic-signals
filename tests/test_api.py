import unittest

from fastapi.testclient import TestClient

from src.api.main import app


class TradeIntelligenceApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_dashboard_is_served_at_root(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Anticipez le coût de votre opération.", response.text)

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


if __name__ == "__main__":
    unittest.main()
