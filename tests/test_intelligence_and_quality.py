"""Unit tests for data cleaning/audit, sea-state simulation, and intelligence signals."""

from __future__ import annotations

import unittest

import pandas as pd

from src.ingestion.marine import simulate_sea_state_from_wind
from src.intelligence.signals import EPISTEMIC_LABELS, build_intelligence_report
from src.transformation.data_quality import (
    audit_and_clean_ports,
    audit_marine_payload,
    audit_roads_dataframe,
    audit_weather_payload,
)


class DataQualityAndIntelligenceTests(unittest.TestCase):
    def test_audit_and_clean_ports_deduplicates_fixes_negatives_and_flags_outliers(self):
        df = pd.DataFrame(
            [
                {"port_id": "port757", "date": "2026-12-10", "portcalls": 5, "import_mt": 50000, "export_mt": 2000, "total_trade_mt": 52000},
                {"port_id": "port757", "date": "2026-12-10", "portcalls": 5, "import_mt": 50000, "export_mt": 2000, "total_trade_mt": 52000},
                {"port_id": "port757", "date": "2026-12-11", "portcalls": 5, "import_mt": -100, "export_mt": 2000, "total_trade_mt": 2000},
                {"port_id": "port757", "date": "2026-12-12", "portcalls": 5, "import_mt": 55000, "export_mt": 2100, "total_trade_mt": 57100},
                {"port_id": "port757", "date": "2026-12-13", "portcalls": 5, "import_mt": 52000, "export_mt": 2200, "total_trade_mt": 54200},
                {"port_id": "port757", "date": "2026-12-15", "portcalls": 22, "import_mt": 220000, "export_mt": 5000, "total_trade_mt": 225000},
            ]
        )

        cleaned, report = audit_and_clean_ports(df)
        self.assertEqual(report["raw_rows"], 6)
        self.assertEqual(report["clean_rows"], 5)
        self.assertEqual(report["duplicates_removed"], 1)
        self.assertEqual(report["missing_dates_detected"], 1)  # 2026-12-14 missing
        self.assertEqual(report["null_cells_fixed"], 1)  # negative import_mt clipped to 0
        self.assertEqual(report["outliers_flagged"], 1)  # portcalls=22 spike
        self.assertTrue((cleaned["import_mt"] >= 0).all())

    def test_audit_weather_and_roads_reports_expected_metrics(self):
        weather_audit = audit_weather_payload(
            {
                "hourly": {
                    "time": ["2026-12-27T00:00", "2026-12-27T01:00"],
                    "temperature_2m": [24.0, 25.0],
                    "rain": [0.0, 1.2],
                    "wind_speed_10m": [12.0, 14.0],
                    "relative_humidity_2m": [80.0, 82.0],
                }
            }
        )
        self.assertEqual(weather_audit["raw_rows"], 2)
        self.assertEqual(weather_audit["completeness_pct"], 100.0)

        roads_df = pd.DataFrame(
            [
                {"highway": "primary", "name": "Mombasa Rd", "length": 1200.0, "maxspeed": None, "lanes": "4", "oneway": False},
                {"highway": "residential", "name": None, "length": 0.0, "maxspeed": None, "lanes": None, "oneway": False},
            ]
        )
        roads_audit = audit_roads_dataframe(roads_df)
        self.assertEqual(roads_audit["raw_rows"], 2)
        self.assertEqual(roads_audit["clean_rows"], 1)
        self.assertEqual(roads_audit["outliers_flagged"], 1)

    def test_sea_state_simulation_and_intelligence_signals(self):
        marine = simulate_sea_state_from_wind(
            port_name="Port of Mombasa",
            latitude=-4.048,
            longitude=39.634,
            hourly_weather=[
                {"time": "2026-12-28T00:00", "wind": 14.0},
                {"time": "2026-12-28T01:00", "wind": 18.0},
            ],
        )
        self.assertEqual(marine["mode"], "physical_wind_model")
        self.assertGreater(marine["current_wave_height_m"], 0.4)
        self.assertIn(marine["berthing_status"], ("FAVORABLE", "VIGILANCE", "PERTURBÉ", "ALERTE"))

        intel = build_intelligence_report(
            ports={
                "available": True,
                "latest_rolling_7d_portcalls": 6.0,
                "metrics": {
                    "days_observed": 30,
                    "avg_daily_portcalls": 4.5,
                    "total_import_mt": 2500000.0,
                    "total_export_mt": 50000.0,
                },
                "vessel_mix": {"container": 46, "general_cargo": 33, "dry_bulk": 25, "tanker": 23, "roro": 9},
                "daily_activity": [
                    {"date": "2026-12-16", "portcalls": 9, "total_trade_mt": 244808.0, "is_anomaly": True}
                ],
            },
            marine=marine,
            weather={
                "available": True,
                "waypoints": [
                    {"name": "Mombasa", "transport_risk_level": "LOW", "next_24h_max_rain_mm": 1.3, "next_24h_max_wind_kmh": 13.5}
                ],
            },
            roads={"available": True, "segment_count": 93170, "total_length_km": 9671.8, "arterial_km": 902.7},
            quality_reports=[{"source": "imf-portwatch", "raw_rows": 30, "clean_rows": 30, "completeness_pct": 100.0}],
        )
        self.assertGreater(intel["operational_tension_score"], 0)
        self.assertEqual(intel["score_epistemic_type"], "model_estimate")
        self.assertEqual(len(intel["operational_signals"]), 3)
        self.assertEqual(len(intel["investment_signals"]), 3)
        for signal in [*intel["operational_signals"], *intel["investment_signals"]]:
            self.assertIn(signal["epistemic_type"], EPISTEMIC_LABELS)
            self.assertNotEqual(signal["epistemic_type"], "causal_conclusion")
            self.assertTrue(signal.get("epistemic_label"))

    def test_audit_marine_distinguishes_live_from_simulated(self):
        live_audit = audit_marine_payload(
            {
                "hourly": {
                    "time": ["2026-12-28T00:00", "2026-12-28T01:00"],
                    "wave_height": [0.94, 0.92],
                    "swell_wave_height": [0.75, 0.72],
                    "wave_period": [7.5, 7.4],
                }
            }
        )
        self.assertEqual(live_audit["source"], "open-meteo-marine")
        self.assertEqual(live_audit["raw_rows"], 2)
        self.assertEqual(live_audit["status"], "clean")

        sim_audit = audit_marine_payload(None, {"hourly_24h": [{"time": "t1"}]})
        self.assertEqual(sim_audit["source"], "data-african-marine-model")
        self.assertEqual(sim_audit["status"], "simulated_model")


if __name__ == "__main__":
    unittest.main()
