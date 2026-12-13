import asyncio
import unittest
from unittest.mock import patch

from src.ingestion.ports import fetch_live_ports_data
from src.transformation.ports_transform import transform_ports_data


class IngestionQualityTests(unittest.TestCase):
    def test_port_fallback_is_marked_synthetic_through_transformation(self):
        with patch("src.ingestion.ports.API_KEY", None), patch("builtins.print"):
            payload = asyncio.run(fetch_live_ports_data(duration_seconds=0))

        self.assertEqual(payload["data_quality"], "synthetic_fallback")
        self.assertEqual(payload["metrics"]["quality"], "estimated_placeholder")

        transformed = transform_ports_data(payload)
        self.assertTrue(
            set(transformed["data_quality"]) == {"synthetic_fallback"}
        )


if __name__ == "__main__":
    unittest.main()
