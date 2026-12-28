"""
Data Cleaning & Quality Audit Engine

Author:
Data African

Cleans raw/processed datasets (deduplication, date-gap detection, null handling,
statistical outlier flagging) and produces a transparent quality audit report
for every active source in the platform.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd


def audit_and_clean_ports(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean daily port activity records and return (cleaned_df, audit_report)."""
    raw_rows = int(len(df))
    if raw_rows == 0:
        return df.copy(), {
            "source": "imf-portwatch",
            "raw_rows": 0,
            "clean_rows": 0,
            "duplicates_removed": 0,
            "missing_dates_detected": 0,
            "null_cells_fixed": 0,
            "outliers_flagged": 0,
            "completeness_pct": 0.0,
            "issues": ["Aucune donnée portuaire disponible"],
        }

    cleaned = df.copy()
    cleaned["date"] = pd.to_datetime(cleaned["date"], errors="coerce")
    invalid_dates = int(cleaned["date"].isna().sum())
    cleaned = cleaned.dropna(subset=["date"])

    # Remove duplicate (port_id, date) rows keeping the latest record
    before_dedup = len(cleaned)
    cleaned = cleaned.sort_values("date").drop_duplicates(
        subset=["port_id", "date"], keep="last"
    )
    duplicates_removed = int(before_dedup - len(cleaned))

    # Fix numeric nulls & negative values
    numeric_cols = [
        c
        for c in (
            "portcalls",
            "portcalls_container",
            "portcalls_dry_bulk",
            "portcalls_general_cargo",
            "portcalls_roro",
            "portcalls_tanker",
            "import_mt",
            "export_mt",
            "total_trade_mt",
        )
        if c in cleaned.columns
    ]
    null_cells_fixed = int(cleaned[numeric_cols].isna().sum().sum())
    negative_cells_fixed = int((cleaned[numeric_cols].fillna(0) < 0).sum().sum())
    for col in numeric_cols:
        cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").fillna(0).clip(lower=0)

    # Detect calendar gaps in daily series
    date_min = cleaned["date"].min()
    date_max = cleaned["date"].max()
    expected_days = int((date_max - date_min).days) + 1
    missing_dates = max(0, expected_days - int(cleaned["date"].nunique()))

    # Flag statistical anomalies on daily total trade & portcalls (z-score >= 2.0)
    mean_calls = float(cleaned["portcalls"].mean())
    std_calls = float(cleaned["portcalls"].std(ddof=0))
    if std_calls > 0:
        z_scores = (cleaned["portcalls"] - mean_calls) / std_calls
        cleaned["is_anomaly"] = z_scores.abs() >= 2.0
    else:
        cleaned["is_anomaly"] = False
    outliers_flagged = int(cleaned["is_anomaly"].sum())

    total_cells = max(1, len(cleaned) * len(numeric_cols))
    completeness_pct = round(
        max(0.0, 100.0 * (1.0 - (null_cells_fixed + invalid_dates) / total_cells)), 1
    )

    issues: list[str] = []
    if duplicates_removed:
        issues.append(f"{duplicates_removed} doublon(s) supprimé(s)")
    if invalid_dates:
        issues.append(f"{invalid_dates} date(s) invalide(s) écartée(s)")
    if null_cells_fixed:
        issues.append(f"{null_cells_fixed} valeur(s) manquante(s) imputée(s) à 0")
    if negative_cells_fixed:
        issues.append(f"{negative_cells_fixed} valeur(s) négative(s) ramenée(s) à 0")
    if missing_dates:
        issues.append(f"{missing_dates} jour(s) manquant(s) dans la série quotidienne")
    if outliers_flagged:
        issues.append(f"{outliers_flagged} pic(s) statistique(s) détecté(s) (|z| ≥ 2,0)")
    if not issues:
        issues.append("Série quotidienne continue, aucun doublon ni valeur manquante")

    report = {
        "source": "imf-portwatch",
        "label": "IMF PortWatch (Ports)",
        "raw_rows": raw_rows,
        "clean_rows": int(len(cleaned)),
        "duplicates_removed": duplicates_removed,
        "missing_dates_detected": missing_dates,
        "null_cells_fixed": null_cells_fixed + negative_cells_fixed,
        "outliers_flagged": outliers_flagged,
        "completeness_pct": completeness_pct,
        "status": "clean" if (invalid_dates == 0 and negative_cells_fixed == 0) else "cleaned",
        "issues": issues,
    }
    return cleaned.reset_index(drop=True), report


def audit_weather_payload(raw_data: dict[str, Any] | list[dict[str, Any]]) -> dict[str, Any]:
    """Audit raw Open-Meteo hourly forecast payload for alignment, nulls, and physical bounds."""
    points = raw_data if isinstance(raw_data, list) else [raw_data]
    raw_rows = 0
    null_cells = 0
    out_of_bounds = 0
    duplicates_detected = 0

    for point in points:
        hourly = point.get("hourly", {}) if isinstance(point, dict) else {}
        times = hourly.get("time", [])
        raw_rows += len(times)
        duplicates_detected += max(0, len(times) - len(set(times)))
        for var, (lo, hi) in (
            ("temperature_2m", (-10.0, 55.0)),
            ("rain", (0.0, 300.0)),
            ("wind_speed_10m", (0.0, 200.0)),
            ("relative_humidity_2m", (0.0, 100.0)),
        ):
            series = hourly.get(var, [])
            for val in series:
                if val is None or (isinstance(val, float) and math.isnan(val)):
                    null_cells += 1
                elif not (lo <= float(val) <= hi):
                    out_of_bounds += 1

    total_cells = max(1, raw_rows * 4)
    completeness_pct = round(max(0.0, 100.0 * (1.0 - null_cells / total_cells)), 1)

    issues: list[str] = []
    if duplicates_detected:
        issues.append(f"{duplicates_detected} horodatage(s) en doublon")
    if null_cells:
        issues.append(f"{null_cells} mesure(s) horaire(s) manquante(s)")
    if out_of_bounds:
        issues.append(f"{out_of_bounds} valeur(s) hors bornes physiques")
    if not issues:
        issues.append(
            f"Séries horaires alignées sur {len(points)} étape(s), 0 valeur hors bornes"
        )

    return {
        "source": "open-meteo",
        "label": "Open-Meteo (Météo corridor)",
        "raw_rows": raw_rows,
        "clean_rows": raw_rows - duplicates_detected,
        "duplicates_removed": duplicates_detected,
        "missing_dates_detected": 0,
        "null_cells_fixed": null_cells,
        "outliers_flagged": out_of_bounds,
        "completeness_pct": completeness_pct,
        "status": "clean" if (null_cells == 0 and out_of_bounds == 0) else "cleaned",
        "issues": issues,
    }


def audit_marine_payload(
    raw_data: dict[str, Any] | None,
    marine_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit live Open-Meteo Marine hourly data or transparently report simulated fallback."""
    if raw_data and isinstance(raw_data.get("hourly"), dict):
        hourly = raw_data["hourly"]
        times = hourly.get("time", [])
        raw_rows = len(times)
        duplicates = max(0, raw_rows - len(set(times)))
        null_cells = 0
        out_of_bounds = 0

        for var, (lo, hi) in (
            ("wave_height", (0.0, 30.0)),
            ("swell_wave_height", (0.0, 30.0)),
            ("wave_period", (0.0, 40.0)),
        ):
            for val in hourly.get(var, []):
                if val is None or (isinstance(val, float) and math.isnan(val)):
                    null_cells += 1
                elif not (lo <= float(val) <= hi):
                    out_of_bounds += 1

        total_cells = max(1, raw_rows * 3)
        completeness_pct = round(max(0.0, 100.0 * (1.0 - null_cells / total_cells)), 1)
        issues: list[str] = []
        if duplicates:
            issues.append(f"{duplicates} horodatage(s) marin(s) en doublon")
        if null_cells:
            issues.append(f"{null_cells} valeur(s) marine(s) manquante(s)")
        if out_of_bounds:
            issues.append(f"{out_of_bounds} valeur(s) marine(s) hors bornes physiques")
        if not issues:
            issues.append(
                f"Prévision marine directe Open-Meteo Marine ({raw_rows} h), 0 valeur hors bornes"
            )

        return {
            "source": "open-meteo-marine",
            "label": "Open-Meteo Marine (Houle & Vagues)",
            "raw_rows": raw_rows,
            "clean_rows": raw_rows - duplicates,
            "duplicates_removed": duplicates,
            "missing_dates_detected": 0,
            "null_cells_fixed": null_cells,
            "outliers_flagged": out_of_bounds,
            "completeness_pct": completeness_pct,
            "status": "clean" if (null_cells == 0 and out_of_bounds == 0) else "cleaned",
            "issues": issues,
        }

    sim_rows = len((marine_summary or {}).get("hourly_24h", []))
    return {
        "source": "data-african-marine-model",
        "label": "État de la Mer (Simulation physique)",
        "raw_rows": sim_rows,
        "clean_rows": sim_rows,
        "duplicates_removed": 0,
        "missing_dates_detected": 0,
        "null_cells_fixed": 0,
        "outliers_flagged": 0,
        "completeness_pct": 100.0 if sim_rows > 0 else 0.0,
        "status": "simulated_model",
        "issues": [
            "Valeurs simulées à partir du vent Open-Meteo (pas encore de collecte Open-Meteo Marine live)"
        ],
    }


def audit_roads_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Audit OSM road segments for missing attributes (names, speed limits, lanes, zero-length)."""
    raw_rows = int(len(df))
    if raw_rows == 0:
        return {
            "source": "openstreetmap",
            "label": "OpenStreetMap (Routes)",
            "raw_rows": 0,
            "clean_rows": 0,
            "duplicates_removed": 0,
            "missing_dates_detected": 0,
            "null_cells_fixed": 0,
            "outliers_flagged": 0,
            "completeness_pct": 0.0,
            "status": "missing",
            "issues": ["Aucun graphe routier chargé"],
        }

    zero_length = int((pd.to_numeric(df["length"], errors="coerce").fillna(0) <= 0).sum())
    missing_name = int(df["name"].isna().sum()) if "name" in df.columns else 0
    missing_maxspeed = int(df["maxspeed"].isna().sum()) if "maxspeed" in df.columns else 0
    missing_lanes = int(df["lanes"].isna().sum()) if "lanes" in df.columns else 0

    core_cols = [c for c in ("highway", "length", "oneway") if c in df.columns]
    core_nulls = int(df[core_cols].isna().sum().sum()) if core_cols else 0
    completeness_pct = round(
        max(0.0, 100.0 * (1.0 - core_nulls / max(1, raw_rows * len(core_cols)))), 1
    )

    issues = [
        f"{missing_maxspeed:,} segments sans vitesse max renseignée ({round(100 * missing_maxspeed / raw_rows, 1)} %)".replace(",", " "),
        f"{missing_name:,} segments sans nom de rue ({round(100 * missing_name / raw_rows, 1)} %)".replace(",", " "),
        f"{missing_lanes:,} segments sans nombre de voies ({round(100 * missing_lanes / raw_rows, 1)} %)".replace(",", " "),
    ]
    if zero_length:
        issues.append(f"{zero_length} segment(s) de longueur nulle filtré(s)")

    return {
        "source": "openstreetmap",
        "label": "OpenStreetMap (Routes Nairobi)",
        "raw_rows": raw_rows,
        "clean_rows": raw_rows - zero_length,
        "duplicates_removed": 0,
        "missing_dates_detected": 0,
        "null_cells_fixed": core_nulls,
        "outliers_flagged": zero_length,
        "completeness_pct": completeness_pct,
        "status": "partial_attributes",
        "issues": issues,
    }
