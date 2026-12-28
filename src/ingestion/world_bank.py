"""
World Bank Macroeconomic Data Ingestion (East Africa & Extensible Pan-Africa)

Author:
Data African

Collects official annual macroeconomic indicators from the World Bank Indicators
API v2 (CC BY 4.0) at national granularity without artificial frequency interpolation.
"""

from __future__ import annotations

import json
import ssl
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.storage.database import record_observation
from src.validation.macro_validation import validate_macro

WORLD_BANK_BASE_URL = "https://api.worldbank.org/v2"
WORLD_BANK_SOURCE = "world-bank"
WORLD_BANK_LICENSE = "World Bank Open Data (CC BY 4.0)"

DEFAULT_COUNTRIES: tuple[str, ...] = ("KEN", "UGA", "TZA")

MACRO_INDICATORS: tuple[dict[str, str | None], ...] = (
    {
        "code": "NY.GDP.MKTP.CD",
        "metric_name": "gdp_current_usd",
        "unit": "USD",
        "currency": "USD",
    },
    {
        "code": "NY.GDP.MKTP.KD.ZG",
        "metric_name": "gdp_growth_annual_pct",
        "unit": "pct",
        "currency": None,
    },
    {
        "code": "FP.CPI.TOTL.ZG",
        "metric_name": "inflation_cpi_annual_pct",
        "unit": "pct",
        "currency": None,
    },
    {
        "code": "NE.IMP.GNFS.ZS",
        "metric_name": "imports_pct_gdp",
        "unit": "pct_of_gdp",
        "currency": None,
    },
    {
        "code": "NE.EXP.GNFS.ZS",
        "metric_name": "exports_pct_gdp",
        "unit": "pct_of_gdp",
        "currency": None,
    },
    {
        "code": "PA.NUS.FCRF",
        "metric_name": "official_exchange_rate_lcu_per_usd",
        "unit": "LCU_per_USD",
        "currency": "LCU",
    },
)


def fetch_world_bank_macro(
    countries: tuple[str, ...] = DEFAULT_COUNTRIES,
    date_range: str = "2015:2026",
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Fetch official annual macroeconomic indicators from World Bank API v2."""
    country_param = ";".join(countries)
    ssl_context = ssl.create_default_context()

    observations: list[dict[str, Any]] = []
    null_values_skipped = 0

    for indicator in MACRO_INDICATORS:
        code = str(indicator["code"])
        url = f"{WORLD_BANK_BASE_URL}/country/{country_param}/indicator/{code}"
        response = httpx.get(
            url,
            params={"format": "json", "date": date_range, "per_page": "500"},
            timeout=timeout,
            verify=ssl_context,
        )
        response.raise_for_status()
        payload = response.json()

        if not isinstance(payload, list) or len(payload) < 2 or not isinstance(payload[1], list):
            continue

        for entry in payload[1]:
            if not isinstance(entry, dict):
                continue
            val = entry.get("value")
            if val is None:
                null_values_skipped += 1
                continue
            iso3 = str(entry.get("countryiso3code") or "").strip().upper()
            year = str(entry.get("date") or "").strip()
            if len(iso3) != 3 or not year:
                continue

            observations.append(
                {
                    "country_iso3": iso3,
                    "country_name": (entry.get("country") or {}).get("value", iso3),
                    "indicator_code": code,
                    "indicator_name": (entry.get("indicator") or {}).get("value", code),
                    "metric_name": str(indicator["metric_name"]),
                    "year": year,
                    "value": round(float(val), 4),
                    "unit": str(indicator["unit"]),
                    "currency": indicator["currency"],
                }
            )

    observations.sort(key=lambda r: (r["country_iso3"], r["metric_name"], r["year"]))

    result: dict[str, Any] = {
        "source": WORLD_BANK_SOURCE,
        "license": WORLD_BANK_LICENSE,
        "native_frequency": "annual",
        "data_quality": "observed",
        "date_range_requested": date_range,
        "countries": list(countries),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "stats": {
            "observations_count": len(observations),
            "null_values_skipped": null_values_skipped,
        },
        "observations": observations,
    }
    validate_macro(result)
    return result


def save_world_bank_macro(data: dict[str, Any], output_path: Path | None = None) -> str:
    """Save raw World Bank macro payload and append to SQLite observation history."""
    path = output_path or Path("data/raw/world_bank_macro.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    return record_observation(
        source=WORLD_BANK_SOURCE,
        location=",".join(data.get("countries", [])),
        payload={"stats": data.get("stats", {}), "countries": data.get("countries", [])},
        quality="observed",
    )


def main() -> None:
    print("🌍 Fetching World Bank annual macroeconomic indicators (KEN, UGA, TZA)...")
    data = fetch_world_bank_macro()
    obs_id = save_world_bank_macro(data)
    stats = data["stats"]
    print(
        f"✅ Collected {stats['observations_count']} annual observations "
        f"(skipped {stats['null_values_skipped']} unpublished nulls, obs_id={obs_id})"
    )


if __name__ == "__main__":
    main()
