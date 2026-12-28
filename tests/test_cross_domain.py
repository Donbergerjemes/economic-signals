"""Unit tests for cross-domain East African economic intelligence (Milestone 4)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.data_layer.loader import upsert_observations
from src.data_layer.schema import connect_data_layer, initialize_schema
from src.data_layer.seed import seed_reference_data, upsert_entity
from src.intelligence.cross_domain import build_cross_domain_intelligence
from src.intelligence.signals import EPISTEMIC_LABELS


class CrossDomainIntelligenceTests(unittest.TestCase):
    def test_cross_domain_computes_spread_dispersion_fx_and_epistemic_tags(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.duckdb"
            con = connect_data_layer(db_path)
            try:
                initialize_schema(con)
                seed_reference_data(con)
                for m_id, name, iso3 in (
                    ("market:KEN_mombasa", "Kongowea (Mombasa)", "KEN"),
                    ("market:KEN_nairobi", "Kangemi (Nairobi)", "KEN"),
                    ("market:UGA_kampala", "Kampala", "UGA"),
                ):
                    upsert_entity(
                        con,
                        {
                            "entity_id": m_id,
                            "entity_type": "market",
                            "name": name,
                            "iso3": iso3,
                            "parent_entity_id": f"country:{iso3}",
                        },
                    )

                upsert_observations(
                    con,
                    [
                        # World Bank FX & imports/GDP
                        {"source_id": "world-bank", "entity_id": "country:KEN", "metric_name": "official_exchange_rate_lcu_per_usd", "value": 117.8, "unit": "LCU_per_USD", "currency": "LCU", "native_frequency": "annual", "observed_at": "2022", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wb"},
                        {"source_id": "world-bank", "entity_id": "country:KEN", "metric_name": "official_exchange_rate_lcu_per_usd", "value": 129.3, "unit": "LCU_per_USD", "currency": "LCU", "native_frequency": "annual", "observed_at": "2025", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wb"},
                        {"source_id": "world-bank", "entity_id": "country:KEN", "metric_name": "imports_pct_gdp", "value": 21.8, "unit": "pct_of_gdp", "native_frequency": "annual", "observed_at": "2025", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wb"},
                        {"source_id": "world-bank", "entity_id": "country:UGA", "metric_name": "official_exchange_rate_lcu_per_usd", "value": 3600.0, "unit": "LCU_per_USD", "currency": "LCU", "native_frequency": "annual", "observed_at": "2025", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wb"},
                        {"source_id": "world-bank", "entity_id": "country:UGA", "metric_name": "imports_pct_gdp", "value": 28.8, "unit": "pct_of_gdp", "native_frequency": "annual", "observed_at": "2025", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wb"},
                        # WFP observed KG maize prices
                        {"source_id": "wfp-hdx", "entity_id": "market:KEN_mombasa", "product_id": "commodity:maize", "metric_name": "market_price_retail_maize", "value": 50.0, "unit": "KG", "currency": "KES", "native_frequency": "monthly", "observed_at": "2022-01-15", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wfp"},
                        {"source_id": "wfp-hdx", "entity_id": "market:KEN_mombasa", "product_id": "commodity:maize", "metric_name": "market_price_retail_maize", "value": 60.0, "unit": "KG", "currency": "KES", "native_frequency": "monthly", "observed_at": "2026-09-15", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wfp"},
                        {"source_id": "wfp-hdx", "entity_id": "market:KEN_nairobi", "product_id": "commodity:maize", "metric_name": "market_price_retail_maize", "value": 90.0, "unit": "KG", "currency": "KES", "native_frequency": "monthly", "observed_at": "2026-09-15", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wfp"},
                        {"source_id": "wfp-hdx", "entity_id": "market:UGA_kampala", "product_id": "commodity:maize", "metric_name": "market_price_retail_maize", "value": 1800.0, "unit": "KG", "currency": "UGX", "native_frequency": "monthly", "observed_at": "2026-09-15", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "wfp"},
                        # PortWatch Mombasa volumes
                        {"source_id": "imf-portwatch", "entity_id": "port:KEMBA", "metric_name": "import_volume", "value": 100000.0, "unit": "metric_tons", "native_frequency": "daily", "observed_at": "2026-12-18", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "pw"},
                        {"source_id": "imf-portwatch", "entity_id": "port:KEMBA", "metric_name": "export_volume", "value": 2000.0, "unit": "metric_tons", "native_frequency": "daily", "observed_at": "2026-12-18", "collected_at": "2026-12-28T00:00:00Z", "data_quality": "observed", "provenance_ref": "pw"},
                    ],
                )
            finally:
                con.close()

            report = build_cross_domain_intelligence(db_path=db_path)
            self.assertTrue(report["available"])
            self.assertEqual(len(report["findings"]), 4)
            for finding in report["findings"]:
                self.assertIn(finding["epistemic_type"], EPISTEMIC_LABELS)
                self.assertNotEqual(finding["epistemic_type"], "causal_conclusion")
                self.assertTrue(finding.get("methodology_note"))
            self.assertEqual(report["fx_changes"]["KEN"]["pct_change"], 9.8)


if __name__ == "__main__":
    unittest.main()
