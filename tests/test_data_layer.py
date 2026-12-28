"""Tests for the African Economic Data Layer (DuckDB + Parquet)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.data_layer.loader import (
    build_data_layer,
    get_data_layer_summary,
    upsert_observations,
)
from src.data_layer.schema import connect_data_layer, initialize_schema
from src.data_layer.seed import seed_reference_data, upsert_data_source, upsert_product


class AfricanEconomicDataLayerTests(unittest.TestCase):
    def test_seed_is_idempotent_and_preserves_standard_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.duckdb"
            con = connect_data_layer(db_path)
            try:
                initialize_schema(con)
                first = seed_reference_data(con)
                second = seed_reference_data(con)
                self.assertEqual(first, second)

                entity_count = con.execute("SELECT COUNT(*) FROM dim_entities").fetchone()[0]
                self.assertEqual(entity_count, first["entities"])

                port = con.execute(
                    "SELECT iso3, un_locode, external_id, parent_entity_id "
                    "FROM dim_entities WHERE entity_id = 'port:KEMBA'"
                ).fetchone()
                self.assertEqual(port, ("KEN", "KE MBA", "port757", "country:KEN"))

                link_confidences = dict(
                    con.execute(
                        "SELECT to_entity_id, confidence FROM dim_entity_links "
                        "WHERE from_entity_id = 'port:KEMBA' AND relation_type = 'gateway_for'"
                    ).fetchall()
                )
                self.assertEqual(link_confidences["country:KEN"], "verified")
                self.assertEqual(link_confidences["country:UGA"], "inferred")
            finally:
                con.close()

    def test_observations_validation_idempotence_and_multifrequency(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "test.duckdb"
            con = connect_data_layer(db_path)
            try:
                initialize_schema(con)
                seed_reference_data(con)
                upsert_data_source(
                    con,
                    {
                        "source_id": "world-bank",
                        "name": "World Bank WDI",
                        "provider": "World Bank",
                        "native_frequency": "annual",
                        "license": "CC BY 4.0",
                    },
                )
                upsert_product(
                    con,
                    {
                        "product_id": "commodity:maize",
                        "name": "Maize (white)",
                        "category": "grain",
                        "hs_code": "1005",
                        "standard_unit": "kg",
                    },
                )

                # Reject missing unit or unknown entity
                with self.assertRaises(ValueError):
                    upsert_observations(
                        con,
                        [
                            {
                                "source_id": "imf-portwatch",
                                "entity_id": "port:KEMBA",
                                "metric_name": "portcalls_total",
                                "value": 5,
                                "unit": "",
                                "native_frequency": "daily",
                                "observed_at": "2026-12-18",
                                "collected_at": "2026-12-28T00:00:00Z",
                                "data_quality": "observed",
                                "provenance_ref": "data/raw/ports.json",
                            }
                        ],
                    )

                with self.assertRaises(ValueError):
                    upsert_observations(
                        con,
                        [
                            {
                                "source_id": "imf-portwatch",
                                "entity_id": "port:UNKNOWN",
                                "metric_name": "portcalls_total",
                                "value": 5,
                                "unit": "count",
                                "native_frequency": "daily",
                                "observed_at": "2026-12-18",
                                "collected_at": "2026-12-28T00:00:00Z",
                                "data_quality": "observed",
                                "provenance_ref": "data/raw/ports.json",
                            }
                        ],
                    )

                batch = [
                    {
                        "source_id": "imf-portwatch",
                        "entity_id": "port:KEMBA",
                        "metric_name": "portcalls_total",
                        "value": 5.0,
                        "unit": "count",
                        "native_frequency": "daily",
                        "observed_at": "2026-12-18",
                        "collected_at": "2026-12-28T00:00:00Z",
                        "data_quality": "observed",
                        "provenance_ref": "data/raw/ports.json",
                    },
                    {
                        "source_id": "world-bank",
                        "entity_id": "country:KEN",
                        "metric_name": "gdp_growth_pct",
                        "value": 5.1,
                        "unit": "pct",
                        "currency": None,
                        "native_frequency": "annual",
                        "observed_at": "2024",
                        "collected_at": "2026-12-28T00:00:00Z",
                        "data_quality": "observed",
                        "provenance_ref": "api.worldbank.org",
                    },
                ]
                upsert_observations(con, batch)
                upsert_observations(con, batch)  # Idempotent repeat

                count = con.execute("SELECT COUNT(*) FROM fact_observations").fetchone()[0]
                self.assertEqual(count, 2)

                # Adding another historical date preserves earlier records
                upsert_observations(
                    con,
                    [
                        {
                            **batch[0],
                            "observed_at": "2026-12-17",
                            "value": 7.0,
                        }
                    ],
                )
                count_after = con.execute("SELECT COUNT(*) FROM fact_observations").fetchone()[0]
                self.assertEqual(count_after, 3)

                enriched = con.execute(
                    "SELECT entity_id, iso3, native_frequency, source_license "
                    "FROM v_observations_enriched ORDER BY observed_at"
                ).fetchall()
                self.assertEqual(len(enriched), 3)
                self.assertEqual(enriched[0][2], "annual")
                self.assertEqual(enriched[1][2], "daily")
            finally:
                con.close()

    def test_build_data_layer_end_to_end_with_parquet_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "raw").mkdir(parents=True)
            (root / "processed").mkdir(parents=True)
            db_path = root / "storage" / "data_african.duckdb"

            (root / "raw" / "ports.json").write_text(
                json.dumps(
                    {
                        "source": "imf-portwatch",
                        "port_id": "port757",
                        "timestamp_utc": "2026-12-28T00:00:00Z",
                        "daily_activity": [
                            {
                                "date": "2026-12-18",
                                "portcalls": 5,
                                "portcalls_container": 3,
                                "portcalls_dry_bulk": 1,
                                "portcalls_general_cargo": 1,
                                "portcalls_roro": 0,
                                "portcalls_tanker": 0,
                                "import_mt": 69755.0,
                                "export_mt": 2802.0,
                                "import_container_mt": 37484.0,
                                "import_dry_bulk_mt": 30216.0,
                                "import_tanker_mt": 0.0,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "raw" / "weather.json").write_text(
                json.dumps(
                    [
                        {
                            "latitude": -4.04,
                            "longitude": 39.67,
                            "hourly": {
                                "time": ["2026-12-28T00:00"],
                                "temperature_2m": [25.0],
                                "rain": [0.1],
                                "wind_speed_10m": [12.0],
                                "relative_humidity_2m": [85.0],
                            },
                        }
                    ]
                ),
                encoding="utf-8",
            )
            (root / "raw" / "marine.json").write_text(
                json.dumps(
                    {
                        "port_id": "port757",
                        "timestamp_utc": "2026-12-28T00:00:00Z",
                        "hourly": {
                            "time": ["2026-12-28T00:00"],
                            "wave_height": [0.94],
                            "swell_wave_height": [0.75],
                            "wave_period": [7.5],
                        },
                    }
                ),
                encoding="utf-8",
            )
            pd.DataFrame(
                [
                    {"highway": "primary", "length": 1500.0},
                    {"highway": "residential", "length": 500.0},
                ]
            ).to_parquet(root / "processed" / "osm_roads.parquet", index=False)

            res1 = build_data_layer(data_root=root, db_path=db_path, export_parquet=True)
            res2 = build_data_layer(data_root=root, db_path=db_path, export_parquet=True)

            # Strict idempotence across full builds
            self.assertEqual(res1["total_observations"], res2["total_observations"])
            self.assertEqual(res1["total_observations"], 11 + 4 + 3 + 3)
            self.assertEqual(len(res1["parquet_files"]), 5)
            for pq in res1["parquet_files"]:
                self.assertTrue(Path(pq).is_file())

            summary = get_data_layer_summary(db_path=db_path)
            self.assertEqual(summary["tables"]["fact_observations"], 21)
            self.assertGreaterEqual(len(summary["coverage"]), 4)


if __name__ == "__main__":
    unittest.main()
