import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.training.landed_cost import (
    get_model_status,
    model_artifact_path,
    predict_landed_cost,
    train_landed_cost_model,
)


class LandedCostTrainingTests(unittest.TestCase):
    def test_model_is_trained_and_saved_only_after_validation_beats_baseline(self):
        request = {
            "goods_value_usd": 10000,
            "freight_usd": 1200,
            "insurance_usd": 100,
            "customs_rate": 0.25,
            "port_handling_usd": 300,
            "inland_transport_usd": 900,
            "other_costs_usd": 0,
            "port_wait_hours": 24,
            "berth_occupancy_rate": 0.88,
            "weather_risk": "MODERATE",
        }
        estimate = {"landed_cost_usd": 15000}
        records = [
            {
                "estimate_id": f"estimate-{index}",
                "created_at": f"2026-01-{index + 1:02d}T00:00:00+00:00",
                "recorded_at": f"2026-02-{index + 1:02d}T00:00:00+00:00",
                "request": request,
                "estimate": estimate,
                "actual_landed_cost_usd": 16000,
                "actual_transit_hours": 168,
            }
            for index in range(40)
        ]

        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "src.training.landed_cost.get_training_records",
                return_value=records,
            ), patch(
                "src.training.landed_cost.model_directory",
                return_value=Path(temporary_directory),
            ):
                result = train_landed_cost_model()

                self.assertEqual(result["status"], "trained")
                self.assertTrue(result["promoted"])
                self.assertEqual(result["validation_records"], 8)
                self.assertTrue(model_artifact_path().exists())
                self.assertEqual(get_model_status()["status"], "trained")
                self.assertEqual(predict_landed_cost(request), 16000)


if __name__ == "__main__":
    unittest.main()
