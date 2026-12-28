"""Tests for WFP / HDX monthly market price parsing, validation, and DuckDB loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.data_layer.loader import load_wfp_prices_json
from src.data_layer.schema import connect_data_layer, initialize_schema
from src.data_layer.seed import seed_reference_data
from src.ingestion.wfp_prices import classify_commodity, parse_wfp_csv
from src.validation.prices_validation import validate_market_prices

SAMPLE_WFP_CSV = """date,admin1,admin2,market,market_id,latitude,longitude,category,commodity,commodity_id,unit,priceflag,pricetype,currency,price,usdprice
#date,#adm1+name,#adm2+name,#loc+market+name,#loc+market+code,#geo+lat,#geo+lon,#item+type,#item+name,#item+code,#item+unit,#item+price+flag,#item+price+type,#currency,#value,#value+usd
2021-11-15,Nairobi,Nairobi,Nairobi,184,-1.2833,36.8167,cereals and tubers,Maize (white),51,KG,actual,Retail,KES,45.0,0.40
2024-09-15,Mombasa,Mombasa,Mombasa,183,-4.05,39.6667,cereals and tubers,Maize (white),51,KG,actual,Retail,KES,68.5,0.53
2024-09-15,Nairobi,Nairobi,Nairobi,184,-1.2833,36.8167,cereals and tubers,Maize (white),51,KG,actual,Retail,KES,72.0,0.56
2024-09-15,Nairobi,Nairobi,Nairobi,184,-1.2833,36.8167,non-food,Fuel (diesel),284,L,actual,Retail,KES,171.6,1.33
2024-09-15,Nairobi,Nairobi,Nairobi,184,-1.2833,36.8167,vegetables and fruits,Onions,100,KG,actual,Retail,KES,120.0,0.93
2024-09-15,Nairobi,Nairobi,Nairobi,184,-1.2833,36.8167,cereals and tubers,Rice,52,KG,actual,Retail,KES,-5.0,0.0
"""


class WfpMarketPricesTests(unittest.TestCase):
    def test_parse_wfp_csv_skips_hxl_filters_commodities_and_loads_markets(self) -> None:
        self.assertEqual(classify_commodity("Maize (white)"), "commodity:maize")
        self.assertEqual(classify_commodity("Fuel (diesel)"), "commodity:fuel_diesel")
        self.assertIsNone(classify_commodity("Onions"))

        observations, stats = parse_wfp_csv(SAMPLE_WFP_CSV, country_iso3="KEN", min_date="2022-01-01")
        self.assertEqual(stats["hxl_rows_skipped"], 1)
        self.assertEqual(stats["before_min_date_skipped"], 1)
        self.assertEqual(stats["out_of_scope_commodities_skipped"], 1)
        self.assertEqual(stats["invalid_price_rows_skipped"], 1)
        self.assertEqual(len(observations), 3)

        payload = {
            "source": "wfp-hdx",
            "license": "World Food Programme via HDX (CC BY 4.0)",
            "native_frequency": "monthly",
            "data_quality": "observed",
            "countries": ["KEN"],
            "timestamp_utc": "2026-12-28T00:00:00Z",
            "observations": observations,
        }
        self.assertTrue(validate_market_prices(payload))

        with tempfile.TemporaryDirectory() as tmpdir:
            raw_path = Path(tmpdir) / "wfp_prices.json"
            raw_path.write_text(json.dumps(payload), encoding="utf-8")
            db_path = Path(tmpdir) / "test.duckdb"
            con = connect_data_layer(db_path)
            try:
                initialize_schema(con)
                seed_reference_data(con)
                n1 = load_wfp_prices_json(con, raw_path)
                n2 = load_wfp_prices_json(con, raw_path)
                self.assertEqual(n1, 3)
                self.assertEqual(n2, 3)

                markets = con.execute(
                    "SELECT entity_id, name, iso3 FROM dim_entities "
                    "WHERE entity_type = 'market' ORDER BY entity_id"
                ).fetchall()
                self.assertEqual(
                    markets,
                    [
                        ("market:KEN_mombasa", "Mombasa", "KEN"),
                        ("market:KEN_nairobi", "Nairobi", "KEN"),
                    ],
                )

                rows = con.execute(
                    "SELECT entity_name, product_id, value, unit, currency, native_frequency "
                    "FROM v_observations_enriched WHERE source_id = 'wfp-hdx' ORDER BY entity_name, product_id"
                ).fetchall()
                self.assertEqual(len(rows), 3)
                self.assertEqual(rows[0], ("Mombasa", "commodity:maize", 68.5, "KG", "KES", "monthly"))
                self.assertEqual(rows[1], ("Nairobi", "commodity:fuel_diesel", 171.6, "L", "KES", "monthly"))
            finally:
                con.close()

    def test_validate_market_prices_rejects_missing_currency_or_non_monthly(self) -> None:
        bad = {
            "source": "wfp-hdx",
            "license": "CC BY 4.0",
            "native_frequency": "daily",
            "timestamp_utc": "2026-12-28T00:00:00Z",
            "countries": ["KEN"],
            "observations": [
                {
                    "country_iso3": "KEN",
                    "market_name": "Nairobi",
                    "commodity": "Maize",
                    "product_id": "commodity:maize",
                    "date": "2024-09-15",
                    "price": 70.0,
                    "currency": "",
                    "unit": "KG",
                    "pricetype": "Retail",
                }
            ],
        }
        with self.assertRaises(ValueError):
            validate_market_prices(bad)


if __name__ == "__main__":
    unittest.main()
