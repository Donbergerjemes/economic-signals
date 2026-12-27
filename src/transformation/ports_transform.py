"""
Ports Data Transformation

Author:
Data African

Description:
Transforms raw IMF PortWatch daily port activity JSON into a clean
Parquet dataset with rolling trade and congestion/activity indicators.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def load_raw_ports_data(file_path: Path) -> dict[str, Any]:
    """Load raw ports JSON file from disk."""
    if not file_path.exists():
        raise FileNotFoundError(f"Raw ports data file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def transform_ports_data(raw_data: dict[str, Any]) -> pd.DataFrame:
    """Transform an IMF PortWatch payload into an analytics-ready DataFrame."""
    daily_activity = raw_data.get("daily_activity", [])
    df = pd.DataFrame(daily_activity)

    if df.empty:
        raise ValueError("Cannot transform empty 'daily_activity' payload")

    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    # Entity & provenance context
    df["port_id"] = raw_data.get("port_id", "unknown")
    df["locode"] = raw_data.get("locode")
    df["port_name"] = raw_data.get("port_name", "Unknown Port")
    df["country"] = raw_data.get("country", "Unknown")
    df["corridor"] = raw_data.get("corridor", "Mombasa-Kampala")
    df["source"] = raw_data.get("source", "imf-portwatch")
    df["data_quality"] = raw_data.get("data_quality", "observed_daily")

    # Ensure vessel-type columns exist even if an upstream subset omits them
    optional_int_cols = (
        "portcalls_container",
        "portcalls_dry_bulk",
        "portcalls_general_cargo",
        "portcalls_roro",
        "portcalls_tanker",
        "portcalls_cargo",
    )
    for col in optional_int_cols:
        if col not in df.columns:
            df[col] = 0

    # Derived logistics & trade signals
    df["total_trade_mt"] = (df["import_mt"] + df["export_mt"]).round(2)
    df["rolling_7d_portcalls"] = (
        df["portcalls"].rolling(window=7, min_periods=1).mean().round(2)
    )
    df["rolling_7d_trade_mt"] = (
        df["total_trade_mt"].rolling(window=7, min_periods=1).mean().round(2)
    )

    baseline_portcalls = float(df["portcalls"].mean())
    df["activity_level"] = "NORMAL"
    if baseline_portcalls > 0:
        df.loc[df["portcalls"] >= baseline_portcalls * 1.25, "activity_level"] = "HIGH"
        df.loc[df["portcalls"] <= baseline_portcalls * 0.70, "activity_level"] = "LOW"

    columns = [
        "date",
        "port_id",
        "locode",
        "port_name",
        "country",
        "corridor",
        "source",
        "data_quality",
        "portcalls",
        "portcalls_container",
        "portcalls_dry_bulk",
        "portcalls_general_cargo",
        "portcalls_roro",
        "portcalls_tanker",
        "portcalls_cargo",
        "import_mt",
        "export_mt",
        "total_trade_mt",
        "rolling_7d_portcalls",
        "rolling_7d_trade_mt",
        "activity_level",
    ]
    return df[columns]


def save_processed_ports(df: pd.DataFrame, output_path: Path) -> None:
    """Save processed ports dataset as Parquet."""
    output_path.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_path / "ports.parquet", index=False)


def main() -> None:
    raw_file = Path("data/raw/ports.json")
    processed_path = Path("data/processed")

    print("📖 Reading raw IMF PortWatch data from disk...")
    raw_data = load_raw_ports_data(raw_file)

    print("⚙️ Transforming ports data & computing trade/activity features...")
    clean_df = transform_ports_data(raw_data)

    print(
        f"📊 Dataset shape: {clean_df.shape[0]} rows, {clean_df.shape[1]} columns"
    )

    print("💾 Saving processed dataset...")
    save_processed_ports(clean_df, processed_path)

    print("✅ Ports transformation completed successfully!")


if __name__ == "__main__":
    main()
