import unittest

from src.trade_intelligence.cost_engine import TradeEstimateRequest, estimate_trade


class TradeIntelligenceTests(unittest.TestCase):
    def test_landed_cost_is_calculated_from_all_cost_components(self):
        estimate = estimate_trade(
            TradeEstimateRequest(
                origin="Port of Mombasa",
                destination="Kampala",
                goods_value_usd=10000,
                freight_usd=1200,
                insurance_usd=100,
                customs_rate=0.25,
                port_handling_usd=300,
                inland_transport_usd=900,
                other_costs_usd=50,
            )
        )

        self.assertEqual(estimate.customs_duty_usd, 2500)
        self.assertEqual(estimate.logistics_cost_usd, 2550)
        self.assertEqual(estimate.landed_cost_usd, 15050)

    def test_high_wait_weather_and_occupancy_create_high_risk(self):
        estimate = estimate_trade(
            TradeEstimateRequest(
                origin="Port of Mombasa",
                destination="Kampala",
                goods_value_usd=10000,
                freight_usd=1200,
                port_wait_hours=48,
                berth_occupancy_rate=1,
                weather_risk="HIGH",
            )
        )

        self.assertEqual(estimate.risk_level, "HIGH")
        self.assertEqual(estimate.risk_score, 100)

    def test_invalid_goods_value_is_rejected(self):
        with self.assertRaises(ValueError):
            estimate_trade(
                TradeEstimateRequest(
                    origin="Mombasa",
                    destination="Kampala",
                    goods_value_usd=0,
                    freight_usd=100,
                )
            )


if __name__ == "__main__":
    unittest.main()
