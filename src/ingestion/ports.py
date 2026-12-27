"""
Port Data Ingestion (IMF PortWatch Integration)

Author:
Data African

Fetches daily satellite-AIS-derived port calls and maritime import/export volumes
from the IMF PortWatch open ArcGIS REST API for the Port of Mombasa
(gateway to the Mombasa–Kampala corridor) and any other PortWatch port_id.
"""

from __future__ import annotations

import json
import ssl
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.storage.database import record_observation
from src.utils.corridor import DEFAULT_PORT
from src.validation.ports_validation import validate_ports

PORTWATCH_DAILY_URL = (
    "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/"
    "Daily_Ports_Data/FeatureServer/0/query"
)
PORTWATCH_SOURCE = "imf-portwatch"
PORTWATCH_LICENSE = "IMF PortWatch Open Data (UN Global Platform satellite AIS)"


def _parse_numeric(value: Any) -> float:
    if value is None or isinstance(value, bool):
        return 0.0
    return float(value)


def _normalize_feature(attributes: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": str(attributes["date"]),
        "portcalls": int(_parse_numeric(attributes.get("portcalls"))),
        "portcalls_container": int(
            _parse_numeric(attributes.get("portcalls_container"))
        ),
        "portcalls_dry_bulk": int(
            _parse_numeric(attributes.get("portcalls_dry_bulk"))
        ),
        "portcalls_general_cargo": int(
            _parse_numeric(attributes.get("portcalls_general_cargo"))
        ),
        "portcalls_roro": int(_parse_numeric(attributes.get("portcalls_roro"))),
        "portcalls_tanker": int(_parse_numeric(attributes.get("portcalls_tanker"))),
        "portcalls_cargo": int(_parse_numeric(attributes.get("portcalls_cargo"))),
        "import_mt": round(_parse_numeric(attributes.get("import")), 2),
        "export_mt": round(_parse_numeric(attributes.get("export")), 2),
        "import_container_mt": round(
            _parse_numeric(attributes.get("import_container")), 2
        ),
        "import_dry_bulk_mt": round(
            _parse_numeric(attributes.get("import_dry_bulk")), 2
        ),
        "import_tanker_mt": round(
            _parse_numeric(attributes.get("import_tanker")), 2
        ),
        "export_container_mt": round(
            _parse_numeric(attributes.get("export_container")), 2
        ),
        "export_dry_bulk_mt": round(
            _parse_numeric(attributes.get("export_dry_bulk")), 2
        ),
        "export_tanker_mt": round(
            _parse_numeric(attributes.get("export_tanker")), 2
        ),
    }


def _compute_metrics(daily_activity: list[dict[str, Any]]) -> dict[str, Any]:
    latest = daily_activity[-1]
    days_observed = len(daily_activity)
    avg_daily_portcalls = round(
        sum(row["portcalls"] for row in daily_activity) / days_observed, 2
    )
    total_import_mt = round(sum(row["import_mt"] for row in daily_activity), 2)
    total_export_mt = round(sum(row["export_mt"] for row in daily_activity), 2)
    avg_daily_import_mt = round(total_import_mt / days_observed, 2)
    avg_daily_export_mt = round(total_export_mt / days_observed, 2)
    activity_ratio = (
        round(latest["portcalls"] / avg_daily_portcalls, 2)
        if avg_daily_portcalls > 0
        else 0.0
    )

    return {
        "days_observed": days_observed,
        "date_start": daily_activity[0]["date"],
        "date_end": latest["date"],
        "latest_portcalls": latest["portcalls"],
        "avg_daily_portcalls": avg_daily_portcalls,
        "activity_ratio": activity_ratio,
        "latest_import_mt": latest["import_mt"],
        "latest_export_mt": latest["export_mt"],
        "avg_daily_import_mt": avg_daily_import_mt,
        "avg_daily_export_mt": avg_daily_export_mt,
        "total_import_mt": total_import_mt,
        "total_export_mt": total_export_mt,
        "quality": "observed_daily",
    }


def fetch_ports_data(
    port: dict[str, Any] | None = None,
    days: int = 30,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Fetch recent daily port activity from IMF PortWatch using the indexed portid."""
    if days <= 0:
        raise ValueError("days must be a positive integer")

    target_port = port or DEFAULT_PORT
    port_id = target_port["port_id"]

    params = {
        "where": f"portid='{port_id}'",
        "outFields": "*",
        "orderByFields": "date DESC",
        "resultRecordCount": str(days),
        "f": "json",
    }

    # Use the OS certificate trust store so Windows/Linux verify ArcGIS TLS cleanly.
    ssl_context = ssl.create_default_context()
    response = httpx.get(
        PORTWATCH_DAILY_URL,
        params=params,
        timeout=timeout,
        verify=ssl_context,
    )
    response.raise_for_status()
    raw_response = response.json()

    if "error" in raw_response:
        error_info = raw_response["error"]
        raise RuntimeError(
            f"IMF PortWatch API error ({error_info.get('code')}): "
            f"{error_info.get('message', 'Unknown error')}"
        )

    features = raw_response.get("features", [])
    if not features:
        raise ValueError(
            f"No IMF PortWatch daily records returned for port_id '{port_id}'."
        )

    daily_activity = [
        _normalize_feature(feature["attributes"])
        for feature in features
        if isinstance(feature, dict) and isinstance(feature.get("attributes"), dict)
    ]
    daily_activity.sort(key=lambda row: row["date"])

    first_attr = features[0]["attributes"]
    payload: dict[str, Any] = {
        "source": PORTWATCH_SOURCE,
        "license": PORTWATCH_LICENSE,
        "port_id": port_id,
        "locode": target_port.get("locode"),
        "port_name": target_port.get("port_name") or first_attr.get("portname"),
        "country": target_port.get("country") or first_attr.get("country"),
        "iso3": target_port.get("iso3") or first_attr.get("ISO3"),
        "corridor": target_port.get("corridor", "Mombasa-Kampala"),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "data_quality": "observed_daily",
        "metrics": _compute_metrics(daily_activity),
        "daily_activity": daily_activity,
    }

    validate_ports(payload)
    return payload


def save_ports_data(data: dict[str, Any]) -> str:
    """Save raw IMF PortWatch payload to disk and append to observation history."""
    path = Path("data/raw/ports.json")
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    return record_observation(
        source=data.get("source", PORTWATCH_SOURCE),
        location=data.get("port_name", "unknown"),
        payload=data,
        quality=data.get("data_quality", "observed_daily"),
    )


def main() -> None:
    print("🚢 Fetching Port of Mombasa daily activity from IMF PortWatch...")
    ports_data = fetch_ports_data(days=30)

    print("💾 Saving raw data to data/raw/ports.json...")
    observation_id = save_ports_data(ports_data)

    metrics = ports_data["metrics"]
    print(
        f"✅ Collected {metrics['days_observed']} days "
        f"({metrics['date_start']} → {metrics['date_end']}) | "
        f"Latest: {metrics['latest_portcalls']} portcalls, "
        f"{metrics['latest_import_mt']:,.0f} MT imports, "
        f"{metrics['latest_export_mt']:,.0f} MT exports "
        f"(observation_id={observation_id})"
    )


if __name__ == "__main__":
    main()
