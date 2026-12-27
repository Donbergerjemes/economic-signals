"""Tests for IMF PortWatch port ingestion, validation, and transformation."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from src.ingestion.ports import fetch_ports_data
from src.transformation.ports_transform import transform_ports_data
from src.validation.ports_validation import validate_ports


SAMPLE_PORTWATCH_RESPONSE = {
    "features": [
        {
            "attributes": {
                "date": "2026-12-18",
                "portid": "port757",
                "portname": "Mombasa",
                "country": "Kenya",
                "ISO3": "KEN",
                "portcalls": 5,
                "portcalls_container": 3,
                "portcalls_dry_bulk": 1,
                "portcalls_general_cargo": 1,
                "portcalls_roro": 0,
                "portcalls_tanker": 0,
                "portcalls_cargo": 5,
                "import": 69755,
                "export": 2802,
                "import_container": 37484,
                "import_dry_bulk": 30216,
                "import_tanker": 0,
                "export_container": 634,
                "export_dry_bulk": 1242,
                "export_tanker": 0,
            }
        },
        {
            "attributes": {
                "date": "2026-12-17",
                "portid": "port757",
                "portname": "Mombasa",
                "country": "Kenya",
                "ISO3": "KEN",
                "portcalls": 10,
                "portcalls_container": 4,
                "portcalls_dry_bulk": 3,
                "portcalls_general_cargo": 2,
                "portcalls_roro": 0,
                "portcalls_tanker": 1,
                "portcalls_cargo": 9,
                "import": 120000,
                "export": 6500,
                "import_container": 50000,
                "import_dry_bulk": 60000,
                "import_tanker": 10000,
                "export_container": 2000,
                "export_dry_bulk": 3500,
                "export_tanker": 1000,
            }
        },
    ]
}


class IngestionQualityTests(unittest.TestCase):
    def test_portwatch_fetch_normalizes_and_transforms_observed_daily_data(self):
        mock_response = MagicMock()
        mock_response.json.return_value = SAMPLE_PORTWATCH_RESPONSE
        mock_response.raise_for_status.return_value = None

        with patch("src.ingestion.ports.httpx.get", return_value=mock_response) as mock_get, patch(
            "builtins.print"
        ):
            payload = fetch_ports_data(days=2)

        mock_get.assert_called_once()
        self.assertEqual(payload["source"], "imf-portwatch")
        self.assertEqual(payload["port_id"], "port757")
        self.assertEqual(payload["locode"], "KE MBA")
        self.assertEqual(payload["data_quality"], "observed_daily")
        self.assertEqual(payload["metrics"]["days_observed"], 2)
        self.assertEqual(payload["metrics"]["date_start"], "2026-12-17")
        self.assertEqual(payload["metrics"]["date_end"], "2026-12-18")
        self.assertEqual(payload["metrics"]["latest_portcalls"], 5)
        self.assertEqual(payload["metrics"]["avg_daily_portcalls"], 7.5)
        self.assertEqual(payload["metrics"]["total_import_mt"], 189755.0)
        self.assertEqual(payload["metrics"]["total_export_mt"], 9302.0)

        transformed = transform_ports_data(payload)
        self.assertEqual(len(transformed), 2)
        self.assertEqual(set(transformed["source"]), {"imf-portwatch"})
        self.assertEqual(set(transformed["data_quality"]), {"observed_daily"})
        self.assertEqual(transformed.iloc[0]["total_trade_mt"], 126500.0)
        self.assertEqual(transformed.iloc[1]["total_trade_mt"], 72557.0)
        self.assertEqual(transformed.iloc[0]["activity_level"], "HIGH")
        self.assertEqual(transformed.iloc[1]["activity_level"], "LOW")

    def test_portwatch_rejects_empty_feature_list(self):
        mock_response = MagicMock()
        mock_response.json.return_value = {"features": []}
        mock_response.raise_for_status.return_value = None

        with patch("src.ingestion.ports.httpx.get", return_value=mock_response):
            with self.assertRaises(ValueError):
                fetch_ports_data(days=5)

    def test_validator_rejects_negative_trade_metrics(self):
        bad_payload = {
            "source": "imf-portwatch",
            "port_id": "port757",
            "port_name": "Port of Mombasa",
            "country": "Kenya",
            "timestamp_utc": "2026-12-28T00:00:00+00:00",
            "data_quality": "observed_daily",
            "metrics": {},
            "daily_activity": [
                {"date": "2026-12-18", "portcalls": 5, "import_mt": -10, "export_mt": 0}
            ],
        }
        with self.assertRaises(ValueError):
            validate_ports(bad_payload)


if __name__ == "__main__":
    unittest.main()
