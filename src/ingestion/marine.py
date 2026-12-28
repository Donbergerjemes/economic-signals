"""
Sea-State Observation & Physical Marine Simulation

Author:
Data African

Provides coastal sea-state intelligence off the Port of Mombasa:
1. Optional live collector for the free Open-Meteo Marine API (`wave_height`,
   `swell_wave_height`, `wave_period`, `wave_direction`).
2. Transparent physical sea-state simulator derived from real Open-Meteo
   coastal wind speeds at Mombasa using the Pierson-Moskowitz deep-water
   approximation and Douglas sea scale — clearly marked `physical_wind_model`
   whenever live marine observations have not been fetched yet.
"""

from __future__ import annotations

import json
import math
import ssl
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.storage.database import record_observation
from src.utils.corridor import DEFAULT_PORT

OPEN_METEO_MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"


def _douglas_sea_state(wave_height_m: float) -> tuple[int, str, str]:
    """Classify significant wave height (m) into Douglas scale, label, and berthing status."""
    if wave_height_m < 0.5:
        return 2, "Mer belle", "FAVORABLE"
    if wave_height_m < 1.25:
        return 3, "Mer peu agitée", "FAVORABLE"
    if wave_height_m < 2.5:
        return 4, "Mer agitée", "VIGILANCE"
    if wave_height_m < 4.0:
        return 5, "Mer forte", "PERTURBÉ"
    return 6, "Mer très forte", "ALERTE"


def simulate_sea_state_from_wind(
    port_name: str,
    latitude: float,
    longitude: float,
    hourly_weather: list[dict[str, Any]],
) -> dict[str, Any]:
    """Simulate realistic coastal wave height and swell from real wind speeds.

    Uses a calibrated coastal fetch + background Indian Ocean swell model:
    - Wind-wave component: Pierson-Moskowitz scaled for coastal fetch (0.015 * U_ms^2)
    - Background Indian Ocean swell off Mombasa: 0.55 m + gentle tidal/diurnal harmonic
    Clearly tagged as `physical_wind_model` so simulated values are never confused
    with direct satellite/buoy marine measurements.
    """
    if not hourly_weather:
        raise ValueError("Cannot simulate sea state without hourly coastal weather data")

    hourly_series: list[dict[str, Any]] = []
    for idx, entry in enumerate(hourly_weather):
        wind_kmh = max(0.0, float(entry.get("wind", 0.0)))
        wind_ms = wind_kmh / 3.6
        # Coastal fetch wind-wave + Indian Ocean background swell
        wind_wave_m = min(3.5, 0.015 * (wind_ms ** 2))
        swell_m = 0.55 + 0.14 * math.sin(idx * math.pi / 6.0)
        significant_wave_m = round(math.sqrt(wind_wave_m ** 2 + swell_m ** 2), 2)
        wave_period_s = round(5.5 + 1.8 * math.sqrt(significant_wave_m), 1)
        douglas_code, sea_label, berthing_status = _douglas_sea_state(significant_wave_m)

        hourly_series.append(
            {
                "time": str(entry.get("time", "")),
                "wave_height_m": significant_wave_m,
                "swell_height_m": round(swell_m, 2),
                "wind_speed_kmh": round(wind_kmh, 1),
                "wave_period_s": wave_period_s,
                "douglas_scale": douglas_code,
                "sea_label": sea_label,
                "berthing_status": berthing_status,
            }
        )

    current = hourly_series[0]
    max_wave = max(row["wave_height_m"] for row in hourly_series)
    avg_wave = round(sum(row["wave_height_m"] for row in hourly_series) / len(hourly_series), 2)
    worst_code, worst_label, worst_status = _douglas_sea_state(max_wave)

    return {
        "available": True,
        "mode": "physical_wind_model",
        "mode_label": "Simulation physique (vent réel Open-Meteo + houle océan Indien)",
        "source": "data-african-marine-model",
        "port_name": port_name,
        "latitude": latitude,
        "longitude": longitude,
        "current_wave_height_m": current["wave_height_m"],
        "current_swell_height_m": current["swell_height_m"],
        "current_wave_period_s": current["wave_period_s"],
        "current_douglas_scale": current["douglas_scale"],
        "current_sea_label": current["sea_label"],
        "berthing_status": worst_status,
        "max_24h_wave_height_m": round(max_wave, 2),
        "avg_24h_wave_height_m": avg_wave,
        "worst_24h_sea_label": worst_label,
        "worst_24h_douglas_scale": worst_code,
        "hourly_24h": hourly_series,
    }


def fetch_marine_data(
    port: dict[str, Any] | None = None,
    forecast_days: int = 3,
    timeout: float = 25.0,
) -> dict[str, Any]:
    """Fetch live marine wave & swell forecasts from Open-Meteo Marine API."""
    target = port or DEFAULT_PORT
    # Slightly offshore east of Mombasa port entrance for marine grid resolution
    lat = round(float(target["latitude"]) - 0.03, 4)
    lon = round(float(target["longitude"]) + 0.09, 4)

    params = {
        "latitude": str(lat),
        "longitude": str(lon),
        "hourly": "wave_height,wave_direction,wave_period,swell_wave_height",
        "forecast_days": str(forecast_days),
        "timezone": "GMT",
    }

    ssl_context = ssl.create_default_context()
    response = httpx.get(
        OPEN_METEO_MARINE_URL,
        params=params,
        timeout=timeout,
        verify=ssl_context,
    )
    response.raise_for_status()
    raw = response.json()
    hourly = raw.get("hourly", {})
    times = hourly.get("time", [])
    if not times:
        raise ValueError("Open-Meteo Marine API returned empty hourly series")

    payload = {
        "source": "open-meteo-marine",
        "license": "Open-Meteo Marine Open Data (CC BY 4.0)",
        "port_id": target["port_id"],
        "port_name": target["port_name"],
        "latitude": lat,
        "longitude": lon,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "data_quality": "marine_forecast",
        "hourly": hourly,
    }
    return payload


def save_marine_data(data: dict[str, Any]) -> str:
    """Persist live Open-Meteo Marine payload and archive in observation history."""
    path = Path("data/raw/marine.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=4), encoding="utf-8")

    return record_observation(
        source=data.get("source", "open-meteo-marine"),
        location=data.get("port_name", "Port of Mombasa"),
        payload=data,
        quality=data.get("data_quality", "marine_forecast"),
    )


def build_live_marine_summary(raw_data: dict[str, Any]) -> dict[str, Any]:
    """Convert a saved live `marine.json` payload into the same structure as simulated sea state."""
    hourly = raw_data.get("hourly", {})
    times = hourly.get("time", [])
    waves = hourly.get("wave_height", [])
    swells = hourly.get("swell_wave_height", [])
    periods = hourly.get("wave_period", [])

    now = datetime.now(timezone.utc)
    start_idx = 0
    for idx, value in enumerate(times):
        ts = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if ts >= now:
            start_idx = idx
            break

    series: list[dict[str, Any]] = []
    for idx in range(start_idx, min(start_idx + 24, len(times))):
        wh = round(float(waves[idx] or 0.0), 2)
        sw = round(float(swells[idx] or 0.0), 2)
        wp = round(float(periods[idx] or 0.0), 1)
        code, label, status = _douglas_sea_state(wh)
        series.append(
            {
                "time": times[idx],
                "wave_height_m": wh,
                "swell_height_m": sw,
                "wind_speed_kmh": None,
                "wave_period_s": wp,
                "douglas_scale": code,
                "sea_label": label,
                "berthing_status": status,
            }
        )

    if not series:
        return {"available": False}

    current = series[0]
    max_wave = max(r["wave_height_m"] for r in series)
    avg_wave = round(sum(r["wave_height_m"] for r in series) / len(series), 2)
    worst_code, worst_label, worst_status = _douglas_sea_state(max_wave)

    return {
        "available": True,
        "mode": "marine_forecast",
        "mode_label": "Prévision marine directe (Open-Meteo Marine API)",
        "source": raw_data.get("source", "open-meteo-marine"),
        "port_name": raw_data.get("port_name", "Port of Mombasa"),
        "latitude": raw_data.get("latitude"),
        "longitude": raw_data.get("longitude"),
        "current_wave_height_m": current["wave_height_m"],
        "current_swell_height_m": current["swell_height_m"],
        "current_wave_period_s": current["wave_period_s"],
        "current_douglas_scale": current["douglas_scale"],
        "current_sea_label": current["sea_label"],
        "berthing_status": worst_status,
        "max_24h_wave_height_m": round(max_wave, 2),
        "avg_24h_wave_height_m": avg_wave,
        "worst_24h_sea_label": worst_label,
        "worst_24h_douglas_scale": worst_code,
        "hourly_24h": series,
    }
