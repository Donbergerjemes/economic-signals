"""Tests for World Bank macroeconomic ingestion, validation, and DuckDB loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.data_layer.loader import load_world_bank_json
from src.data_layer.schema import connect_data_layer, initialize_schema
from src.data_layer.seed import seed_reference_data
from src.ingestion.world_bank import fetch_world_bank_macro
from src.validation.macro_validation import validate_macro


class WorldBankMacroTests(unittest.TestCase):
    def test_fetch_world_bank_skips_nulls_and_preserves_annual_frequency(self) -> None:
        def fake_get(url: str, **kwargs):
            resp = MagicMock()
            resp.raise_for_status.return_value = None
            code = url.rsplit("/", 1)[-1]
            resp.json.return_value = [
                {"page": 1, "pages": 1, "total": 2},
                [
                    {
                        "country": {"id": "KE", "value": "Kenya"},
                        "countryiso3code": "KEN",
                        "indicator": {"id": code, "value": f"Indicator {code}"},
                        "date": "2024",
                        "value": 5.12,
                    },
                    {
                        "country": {"id": "KE", "value": "Kenya"},
                        "countryiso3code": "KEN",
                        "indicator": {"id": code, "value": f"Indicator {code}"},
                        "date": "2025",
                        "value": None,
                    },
                ],
            ]
            return resp

        with patch("src.ingestion.world_bank.httpx.get", side_effect=fake_get):
            payload = fetch_world_bank_macro(countries=("KEN",), date_range="2024:2025")

        self.assertEqual(payload["source"], "world-bank")
        self.assertEqual(payload["native_frequency"], "annual")
        self.assertEqual(payload["stats"]["observations_count"], 6)
        self.assertEqual(payload["stats"]["null_values_skipped"], 6)
        self.assertTrue(validate_macro(payload))

        # Verify end-to-end loading into DuckDB with annual frequency preserved
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_path = Path(tmpdir) / "world_bank_macro.json"
            raw_path.write_text(json.dumps(payload), encoding="utf-8")
            db_path = Path(tmpdir) / "test.duckdb"
            con = connect_data_layer(db_path)
            try:
                initialize_schema(con)
                seed_reference_data(con)
                loaded1 = load_world_bank_json(con, raw_path)
                loaded2 = load_world_bank_json(con, raw_path)
                self.assertEqual(loaded1, 6)
                self.assertEqual(loaded2, 6)
                total = con.execute(
                    "SELECT COUNT(*), COUNT(DISTINCT native_frequency) "
                    "FROM fact_observations WHERE source_id = 'world-bank'"
                ).fetchone()
                self.assertEqual(total, (6, 1))
                freq = con.execute(
                    "SELECT DISTINCT native_frequency FROM fact_observations WHERE source_id = 'world-bank'"
                ).fetchone()[0]
                self.assertEqual(freq, "annual")
            finally:
                con.close()

    def test_validate_macro_rejects_non_annual_frequency(self) -> None:
        bad = {
            "source": "world-bank",
            "license": "CC BY 4.0",
            "native_frequency": "daily",
            "timestamp_utc": "2026-12-28T00:00:00Z",
            "countries": ["KEN"],
            "observations": [
                {
                    "country_iso3": "KEN",
                    "indicator_code": "NY.GDP.MKTP.KD.ZG",
                    "metric_name": "gdp_growth_annual_pct",
                    "year": "2024",
                    "value": 5.0,
                    "unit": "pct",
                }
            ],
        }
        with self.assertRaises(ValueError):
            validate_macro(bad)


if __name__ == "__main__":
    unittest.main()
