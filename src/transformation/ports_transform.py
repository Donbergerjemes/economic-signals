"""
Ports Data Transformation

Author:
Data African

Description:
Transforms raw Mombasa Port AIS JSON data into a clean tabular 
CSV dataset and calculates congestion risk metrics.
"""

import json
from pathlib import Path
import pandas as pd


def load_raw_ports_data(file_path: Path) -> dict:
    """Load raw ports JSON file from disk."""
    if not file_path.exists():
        raise FileNotFoundError(f"Raw ports data file not found at: {file_path}")

    with open(file_path, "r", encoding="utf-8") as file:
        return json.load(file)


def transform_ports_data(raw_data: dict) -> pd.DataFrame:
    """Transform raw port payload into a clean DataFrame with logistic risk indicators."""
    port_name = raw_data.get("port_name", "Unknown Port")
    metrics = raw_data.get("metrics", {})
    vessels = raw_data.get("vessels", [])

    # 1. Conversion de la liste de navires capturés en DataFrame
    df = pd.DataFrame(vessels)

    # Si aucun navire n'a été capturé, créer une structure vide propre
    if df.empty:
        df = pd.DataFrame(columns=["mmsi", "name", "status", "wait_time_hours"])

    # 2. Ajout des métriques contextuelles du Port
    df["port_name"] = port_name
    df["corridor"] = "Mombasa-Kampala"
    df["berth_occupancy_rate"] = metrics.get("berth_occupancy_rate", 0.0)
    df["avg_port_waiting_time_hours"] = metrics.get("average_waiting_time_hours", 0.0)

    # 3. Feature Engineering Logistique
    # Drapeau de risque sur le temps d'attente d'un navire (> 20h = retard critique pour la chaîne routière)
    df["is_high_wait_time"] = df["wait_time_hours"] > 20.0

    # Évaluation globale du niveau de congestion du port
    df["port_congestion_level"] = "NORMAL"
    if metrics.get("berth_occupancy_rate", 0.0) > 0.80 or metrics.get("average_waiting_time_hours", 0.0) > 20.0:
        df["port_congestion_level"] = "HIGH"

    # Réorganisation et sélection des colonnes utiles
    cols = [
        "port_name",
        "corridor",
        "mmsi",
        "name",
        "status",
        "wait_time_hours",
        "is_high_wait_time",
        "berth_occupancy_rate",
        "port_congestion_level",
    ]

    return df[cols]


def save_processed_ports(df: pd.DataFrame, output_path: Path) -> None:
    """Save processed port DataFrame to data/processed/ports_clean.csv."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)


def main():
    raw_file = Path("data/raw/ports.json")
    processed_file = Path("data/processed/ports_clean.csv")

    print("📖 Reading raw live ports data from disk...")
    raw_data = load_raw_ports_data(raw_file)

    print("⚙️ Transforming ports data & computing logistic features...")
    clean_df = transform_ports_data(raw_data)

    print(f"📊 Dataset shape: {clean_df.shape[0]} rows, {clean_df.shape[1]} columns")

    print("💾 Saving processed dataset...")
    save_processed_ports(clean_df, processed_file)

    print(f"✅ Ports dataset successfully cleaned and saved to: {processed_file}")


if __name__ == "__main__":
    main()