"""
Ports Data Transformation

Author:
Data African

Description:
Transforms raw Mombasa Port AIS JSON data into a clean
Parquet dataset and computes logistics indicators.
"""

import json
from pathlib import Path

import pandas as pd


def load_raw_ports_data(file_path: Path) -> dict:
    """Load raw ports JSON file from disk."""

    if not file_path.exists():
        raise FileNotFoundError(f"Raw ports data file not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def transform_ports_data(raw_data: dict) -> pd.DataFrame:
    """Transform raw port payload into a clean DataFrame."""

    port_name = raw_data.get("port_name", "Unknown Port")
    metrics = raw_data.get("metrics", {})
    vessels = raw_data.get("vessels", [])

    df = pd.DataFrame(vessels)

    if df.empty:
        df = pd.DataFrame(
            columns=[
                "mmsi",
                "name",
                "status",
                "wait_time_hours",
            ]
        )

    # Context
    df["port_name"] = port_name
    df["corridor"] = "Mombasa-Kampala"
    df["data_quality"] = raw_data.get("data_quality", "unverified")

    df["berth_occupancy_rate"] = metrics.get(
        "berth_occupancy_rate",
        0.0,
    )

    df["avg_port_waiting_time_hours"] = metrics.get(
        "average_waiting_time_hours",
        0.0,
    )

    # Logistic Features
    df["is_high_wait_time"] = df["wait_time_hours"] > 20

    df["port_congestion_level"] = "NORMAL"

    if (
        metrics.get("berth_occupancy_rate", 0.0) > 0.80
        or metrics.get("average_waiting_time_hours", 0.0) > 20
    ):
        df["port_congestion_level"] = "HIGH"

    columns = [
        "port_name",
        "corridor",
        "data_quality",
        "mmsi",
        "name",
        "status",
        "wait_time_hours",
        "is_high_wait_time",
        "berth_occupancy_rate",
        "avg_port_waiting_time_hours",
        "port_congestion_level",
    ]

    return df[columns]


def save_processed_ports(df: pd.DataFrame, output_path: Path) -> None:
    """Save processed ports dataset."""

    output_path.mkdir(parents=True, exist_ok=True)

    df.to_parquet(
        output_path / "ports.parquet",
        index=False,
    )


def main():

    raw_file = Path("data/raw/ports.json")
    processed_path = Path("data/processed")

    print("📖 Reading raw live ports data from disk...")

    raw_data = load_raw_ports_data(raw_file)

    print("⚙️ Transforming ports data & computing logistic features...")

    clean_df = transform_ports_data(raw_data)

    print(
        f"📊 Dataset shape: {clean_df.shape[0]} rows, {clean_df.shape[1]} columns"
    )

    print("💾 Saving processed dataset...")

    save_processed_ports(
        clean_df,
        processed_path,
    )

    print("✅ Ports transformation completed successfully!")


if __name__ == "__main__":
    main()