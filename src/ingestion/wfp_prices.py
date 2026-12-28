"""
WFP / HDX Market Price Data Ingestion (East Africa: Kenya & Uganda)

Author:
Data African

Discovers and downloads official WFP monthly food & fuel market price CSVs
from OCHA HDX (CC BY 4.0, no authentication required), preserves original
market locations, currencies, units, and monthly observation dates, and
maps core East African commodities to canonical Data African product IDs.
"""

from __future__ import annotations

import csv
import io
import json
import re
import ssl
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.storage.database import record_observation
from src.validation.prices_validation import validate_market_prices

HDX_CKAN_PACKAGE_URL = "https://data.humdata.org/api/3/action/package_show"
WFP_SOURCE = "wfp-hdx"
WFP_LICENSE = "World Food Programme via HDX (CC BY 4.0)"

DEFAULT_HDX_DATASETS: dict[str, str] = {
    "KEN": "wfp-food-prices-for-kenya",
    "UGA": "wfp-food-prices-for-uganda",
}

COMMODITY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("commodity:fuel_diesel", ("diesel",)),
    ("commodity:fuel_petrol", ("petrol", "gasoline")),
    ("commodity:maize", ("maize",)),
    ("commodity:rice", ("rice",)),
    ("commodity:wheat", ("wheat",)),
    ("commodity:beans", ("beans",)),
    ("commodity:oil", ("oil (vegetable)", "cooking oil", "vegetable oil", "oil (cooking)")),
)


def classify_commodity(commodity_name: str) -> str | None:
    """Map raw WFP commodity name to a canonical Data African product_id."""
    lowered = commodity_name.strip().lower()
    for product_id, keywords in COMMODITY_RULES:
        if any(keyword in lowered for keyword in keywords):
            return product_id
    return None


def slugify_market(name: str) -> str:
    """Create a deterministic ASCII slug for market entity IDs."""
    cleaned = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return cleaned or "unknown"


def resolve_hdx_csv_url(
    dataset_slug: str,
    iso3: str,
    timeout: float = 30.0,
) -> tuple[str, str]:
    """Query HDX CKAN metadata and locate the primary WFP food prices CSV resource."""
    ssl_context = ssl.create_default_context()
    response = httpx.get(
        HDX_CKAN_PACKAGE_URL,
        params={"id": dataset_slug},
        timeout=timeout,
        verify=ssl_context,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError(f"HDX CKAN lookup failed for dataset '{dataset_slug}'")

    result = payload.get("result", {})
    license_title = str(result.get("license_title") or WFP_LICENSE)
    resources = result.get("resources", [])

    preferred_name = f"wfp_food_prices_{iso3.lower()}.csv"
    for res in resources:
        name = str(res.get("name", "")).lower()
        fmt = str(res.get("format", "")).lower()
        url = res.get("download_url") or res.get("url")
        if url and (preferred_name in name or ("food_prices" in name and fmt == "csv")):
            return str(url), license_title

    for res in resources:
        fmt = str(res.get("format", "")).lower()
        url = res.get("download_url") or res.get("url")
        if url and fmt == "csv" and "market" not in str(res.get("name", "")).lower():
            return str(url), license_title

    raise ValueError(f"No WFP food prices CSV resource found in HDX dataset '{dataset_slug}'")


def parse_wfp_csv(
    csv_text: str,
    country_iso3: str,
    min_date: str = "2022-01-01",
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Parse WFP CSV text (skipping HXL `#` tag rows) into validated market observations."""
    reader = csv.DictReader(io.StringIO(csv_text))
    observations: list[dict[str, Any]] = []
    stats = {
        "rows_scanned": 0,
        "hxl_rows_skipped": 0,
        "out_of_scope_commodities_skipped": 0,
        "before_min_date_skipped": 0,
        "invalid_price_rows_skipped": 0,
    }

    for row in reader:
        date_val = str(row.get("date") or "").strip()
        if date_val.startswith("#"):
            stats["hxl_rows_skipped"] += 1
            continue

        stats["rows_scanned"] += 1
        if not date_val or date_val < min_date:
            stats["before_min_date_skipped"] += 1
            continue

        commodity = str(row.get("commodity") or "").strip()
        product_id = classify_commodity(commodity)
        if product_id is None:
            stats["out_of_scope_commodities_skipped"] += 1
            continue

        raw_price = str(row.get("price") or "").strip()
        try:
            price = float(raw_price)
        except ValueError:
            stats["invalid_price_rows_skipped"] += 1
            continue

        if price <= 0:
            stats["invalid_price_rows_skipped"] += 1
            continue

        market_name = str(row.get("market") or "").strip()
        currency = str(row.get("currency") or "").strip().upper()
        unit = str(row.get("unit") or "").strip()
        pricetype = str(row.get("pricetype") or "Retail").strip()

        if not (market_name and currency and unit):
            stats["invalid_price_rows_skipped"] += 1
            continue

        def _opt_float(raw_v: Any) -> float | None:
            txt = str(raw_v or "").strip()
            if not txt:
                return None
            try:
                return float(txt)
            except ValueError:
                return None

        observations.append(
            {
                "country_iso3": country_iso3.upper(),
                "admin1": str(row.get("admin1") or "").strip() or None,
                "admin2": str(row.get("admin2") or "").strip() or None,
                "market_id": str(row.get("market_id") or "").strip() or None,
                "market_name": market_name,
                "market_entity_id": f"market:{country_iso3.upper()}_{slugify_market(market_name)}",
                "latitude": _opt_float(row.get("latitude")),
                "longitude": _opt_float(row.get("longitude")),
                "category": str(row.get("category") or "").strip() or None,
                "commodity": commodity,
                "product_id": product_id,
                "date": date_val,
                "price": round(price, 4),
                "usdprice": _opt_float(row.get("usdprice")),
                "currency": currency,
                "unit": unit,
                "pricetype": pricetype,
                "priceflag": str(row.get("priceflag") or "actual").strip(),
            }
        )

    observations.sort(key=lambda r: (r["country_iso3"], r["market_name"], r["product_id"], r["date"]))
    return observations, stats


def fetch_wfp_prices(
    datasets: dict[str, str] | None = None,
    min_date: str = "2022-01-01",
    raw_dir: Path | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Download official WFP CSV files via HDX and parse East African market prices."""
    target_datasets = datasets or DEFAULT_HDX_DATASETS
    archive_dir = raw_dir or Path("data/raw")
    archive_dir.mkdir(parents=True, exist_ok=True)
    ssl_context = ssl.create_default_context()

    all_observations: list[dict[str, Any]] = []
    country_metadata: dict[str, dict[str, Any]] = {}

    for iso3, slug in target_datasets.items():
        csv_url, license_title = resolve_hdx_csv_url(slug, iso3, timeout=timeout)
        csv_response = httpx.get(
            csv_url,
            timeout=timeout,
            verify=ssl_context,
            follow_redirects=True,
        )
        csv_response.raise_for_status()
        csv_text = csv_response.text

        raw_csv_path = archive_dir / f"wfp_{iso3.lower()}.csv"
        raw_csv_path.write_text(csv_text, encoding="utf-8")

        obs, parse_stats = parse_wfp_csv(csv_text, country_iso3=iso3, min_date=min_date)
        all_observations.extend(obs)
        country_metadata[iso3] = {
            "dataset_slug": slug,
            "csv_url": csv_url,
            "license": license_title,
            "raw_csv_path": str(raw_csv_path.as_posix()),
            "observations_kept": len(obs),
            "markets_count": len({r["market_name"] for r in obs}),
            "products_found": sorted({r["product_id"] for r in obs}),
            "date_min": min((r["date"] for r in obs), default=None),
            "date_max": max((r["date"] for r in obs), default=None),
            "parse_stats": parse_stats,
        }

    result: dict[str, Any] = {
        "source": WFP_SOURCE,
        "license": WFP_LICENSE,
        "native_frequency": "monthly",
        "data_quality": "observed",
        "min_date_filter": min_date,
        "countries": list(target_datasets.keys()),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "country_metadata": country_metadata,
        "observations": all_observations,
    }
    validate_market_prices(result)
    return result


def save_wfp_prices(data: dict[str, Any], output_path: Path | None = None) -> str:
    """Save normalized WFP market prices JSON and append summary to SQLite observation history."""
    path = output_path or Path("data/raw/wfp_prices.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    return record_observation(
        source=WFP_SOURCE,
        location=",".join(data.get("countries", [])),
        payload={
            "countries": data.get("countries", []),
            "country_metadata": data.get("country_metadata", {}),
            "observations_count": len(data.get("observations", [])),
        },
        quality="observed",
    )


def main() -> None:
    print("🌽 Fetching WFP / HDX monthly market prices (Kenya & Uganda)...")
    data = fetch_wfp_prices()
    obs_id = save_wfp_prices(data)
    print(
        f"✅ Collected {len(data['observations'])} monthly market price observations "
        f"(obs_id={obs_id})"
    )
    for iso3, meta in data["country_metadata"].items():
        print(
            f"   • {iso3}: {meta['observations_kept']} rows | "
            f"{meta['markets_count']} markets | {meta['date_min']} → {meta['date_max']} | "
            f"products={meta['products_found']}"
        )


if __name__ == "__main__":
    main()
