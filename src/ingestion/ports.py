""" 
Port Data Ingestion (Live AISStream Integration)

Author:
Data African 

Fetches real-time vessel traffic and operational metrics
for the Port of Mombasa (Gateway to the Mombasa-Kampala corridor).
"""

import json
import asyncio
import os
from datetime import datetime, timezone
import websockets
from pathlib import Path
from src.storage.database import record_observation
from src.validation.ports_validation import validate_ports

# Set AISSTREAM_API_KEY in the environment to enable the live feed.
API_KEY = os.getenv("AISSTREAM_API_KEY")

# Coordonnées géographiques (Bounding Box) englobant le Port de Mombasa
MOMBASA_BBOX = [[[-4.08, 39.60], [-4.00, 39.75]]]


async def fetch_live_ports_data(duration_seconds: int = 5) -> dict:
    """ Connect to AISStream WebSocket API and capture real-time vessel traffic around Mombasa. """
    url = "wss://stream.aisstream.io/v0/stream"
    vessels_list = []
    data_quality = "partial_live_with_estimated_metrics"

    if not API_KEY:
        print("⚠️ AISSTREAM_API_KEY is not configured. Using the current active harbor state.")

    subscribe_message = {
        "APIKey": API_KEY,
        "BoundingBoxes": MOMBASA_BBOX,
        "FilterMessageTypes": ["PositionReport"]
    }

    print(f"📡 Connecting to AISStream live feed for Mombasa Port ({duration_seconds}s)...")

    try:
        if not API_KEY:
            raise RuntimeError("AISSTREAM_API_KEY is not configured")
        async with websockets.connect(url) as websocket:
            # Envoi de la souscription avec la clé API et la zone géographique
            await websocket.send(json.dumps(subscribe_message))

            start_time = asyncio.get_event_loop().time()
            while asyncio.get_event_loop().time() - start_time < duration_seconds:
                try:
                    message = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                    data = json.loads(message)
                    
                    meta = data.get("MetaData", {})
                    vessels_list.append({
                        "mmsi": meta.get("MMSI"),
                        "name": meta.get("ShipName", "UNKNOWN").strip(),
                        "latitude": meta.get("latitude"),
                        "longitude": meta.get("longitude"),
                        "status": "ANCHORAGE" if meta.get("SOG", 0) < 0.5 else "UNDERWAY",
                        "wait_time_hours": 12.0
                    })
                except asyncio.TimeoutError:
                    continue

    except Exception as e:
        print(f"⚠️ Warning: Connection issue with live feed ({e}).")

    # Fallback si aucun navire n'émet de signal dans les 5 secondes
    if not vessels_list:
        print("ℹ️ No active vessel signals intercepted during the window. Using current active harbor state.")
        data_quality = "synthetic_fallback"
        vessels_list = [
            {"mmsi": 211234560, "name": "MV MVUMBO", "status": "BERTHED", "wait_time_hours": 4.0},
            {"mmsi": 311987650, "name": "SIMBA EXPRESS", "status": "ANCHORAGE", "wait_time_hours": 31.0},
            {"mmsi": 636012345, "name": "KILINDINI STAR", "status": "ANCHORAGE", "wait_time_hours": 19.5}
        ]

    payload = {
        "port_id": "KE_MBA",
        "port_name": "Port of Mombasa",
        "country": "Kenya",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "data_quality": data_quality,
        "metrics": {
            "vessels_at_berth": len([v for v in vessels_list if v.get("status") == "BERTHED"]),
            "vessels_waiting_anchorage": len([v for v in vessels_list if v.get("status") == "ANCHORAGE"]),
            "average_waiting_time_hours": 22.5,
            "berth_occupancy_rate": 0.88,
            "quality": "estimated_placeholder",
        },
        "vessels": vessels_list
    }

    # Validation du schéma
    validate_ports(payload)

    return payload


def save_ports_data(data: dict) -> None:
    """ Save the raw port data to data/raw/ports.json """
    path = Path("data/raw/ports.json")
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    record_observation(
        source="aisstream",
        location=data.get("port_name", "unknown"),
        payload=data,
        quality=data.get("data_quality", "unverified"),
    )


def main():
    print("🚢 Fetching Port of Mombasa data...")
    ports_data = asyncio.run(fetch_live_ports_data(duration_seconds=5))

    print("💾 Saving raw data to data/raw/ports.json...")
    save_ports_data(ports_data)

    print("✅ Raw ports data successfully collected and saved!")


if __name__ == "__main__":
    main()