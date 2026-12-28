"""
Operational & Structural Analytical Intelligence Engine

Author:
Data African

Crosses cleaned multi-source datasets (IMF PortWatch maritime flows,
coastal sea-state forecasts/models, Open-Meteo corridor weather, and
OpenStreetMap road infrastructure) to derive traceable analytical outputs.

Every output explicitly declares an `epistemic_type` distinguishing:
- `direct_observation`
- `statistical_relationship`
- `model_estimate`
- `hypothesis_requiring_validation`
- `causal_conclusion` (never emitted without an explicit causal design)
"""

from __future__ import annotations

from typing import Any

EPISTEMIC_LABELS = {
    "direct_observation": "Observation directe",
    "statistical_relationship": "Relation statistique",
    "model_estimate": "Estimation modèle",
    "hypothesis_requiring_validation": "Hypothèse à valider",
    "causal_conclusion": "Conclusion causale",
}


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _format_int(value: float | int) -> str:
    return f"{int(round(value)):,}".replace(",", " ")


def build_intelligence_report(
    ports: dict[str, Any],
    marine: dict[str, Any],
    weather: dict[str, Any],
    roads: dict[str, Any],
    quality_reports: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate composite operational tension and traceable epistemic signals."""
    operational_signals: list[dict[str, Any]] = []
    investment_signals: list[dict[str, Any]] = []

    port_pressure = 0.0
    sea_pressure = 0.0
    weather_pressure = 0.0

    if ports.get("available"):
        metrics = ports.get("metrics", {})
        avg_30 = float(metrics.get("avg_daily_portcalls") or 0.0)
        rolling_7 = float(ports.get("latest_rolling_7d_portcalls") or avg_30)
        load_ratio = (rolling_7 / avg_30) if avg_30 > 0 else 1.0
        port_pressure = _clamp(35.0 + (load_ratio - 1.0) * 110.0)

        daily = ports.get("daily_activity", [])
        anomalies = [row for row in daily if row.get("is_anomaly")]
        peak_day = max(daily, key=lambda r: r.get("total_trade_mt", 0.0)) if daily else None

        trend_pct = round((load_ratio - 1.0) * 100.0, 1)
        trend_dir = "en hausse" if trend_pct >= 5 else ("en baisse" if trend_pct <= -5 else "stable")
        op_severity = "ALERTE" if load_ratio >= 1.35 else ("VIGILANCE" if load_ratio >= 1.15 else "FLUIDE")

        operational_signals.append(
            {
                "id": "port_momentum",
                "category": "Opérationnel · Port",
                "epistemic_type": "direct_observation",
                "epistemic_label": EPISTEMIC_LABELS["direct_observation"],
                "title": f"Cadence portuaire à Mombasa {trend_dir} ({trend_pct:+.1f} % sur 7j)",
                "severity": op_severity,
                "confidence": "Élevée (observé IMF)",
                "sources": ["IMF PortWatch"],
                "summary": (
                    f"La moyenne mobile sur 7 jours atteint {rolling_7:.1f} escales/jour "
                    f"contre {avg_30:.1f} sur les {metrics.get('days_observed', len(daily))} derniers jours."
                    + (
                        f" Pic maximal observé le {peak_day['date']} "
                        f"({_format_int(peak_day['total_trade_mt'])} MT, {peak_day['portcalls']} escales)."
                        if peak_day
                        else ""
                    )
                ),
                "recommendation": (
                    "Surveiller l'évolution des temps de passage portuaire et des disponibilités camions au départ de Mombasa."
                    if load_ratio >= 1.15
                    else "Cadence portuaire dans la norme observée sur la période."
                ),
                "metrics": {
                    "Moy. 7j": f"{rolling_7:.1f} esc./j",
                    "Moy. période": f"{avg_30:.1f} esc./j",
                    "Anomalies (|z|≥2)": str(len(anomalies)),
                },
            }
        )

    if marine.get("available"):
        max_wave = float(marine.get("max_24h_wave_height_m") or 0.0)
        sea_pressure = _clamp((max_wave / 3.0) * 100.0)
        berthing = str(marine.get("berthing_status", "FAVORABLE"))
        sea_severity = "ALERTE" if berthing in ("ALERTE", "PERTURBÉ") else ("VIGILANCE" if berthing == "VIGILANCE" else "FLUIDE")
        is_sim = marine.get("mode") == "physical_wind_model"
        ep_type = "model_estimate"

        operational_signals.append(
            {
                "id": "coastal_sea_state",
                "category": "Opérationnel · Mer & Accostage",
                "epistemic_type": ep_type,
                "epistemic_label": EPISTEMIC_LABELS[ep_type],
                "title": f"Fenêtre maritime d'accostage : {berthing} ({marine.get('current_sea_label')})",
                "severity": sea_severity,
                "confidence": "Simulation physique (vent réel)" if is_sim else "Prévision Open-Meteo Marine",
                "sources": ["Simulation marine" if is_sim else "Open-Meteo Marine"],
                "summary": (
                    f"Hauteur significative {'simulée' if is_sim else 'prévue'} à {marine.get('current_wave_height_m')} m "
                    f"(houle {marine.get('current_swell_height_m')} m, période {marine.get('current_wave_period_s')} s, "
                    f"échelle de Douglas {marine.get('current_douglas_scale')}). "
                    f"Maximum sur 24h : {max_wave} m."
                ),
                "recommendation": (
                    "Conditions maritimes compatibles avec des opérations normales dans la passe de Kilindini."
                    if sea_severity == "FLUIDE"
                    else "Prévoir des marges sur les manœuvres de remorquage et le mouillage."
                ),
                "metrics": {
                    "Vagues actuelles": f"{marine.get('current_wave_height_m')} m",
                    "Pic 24h": f"{max_wave} m",
                    "Source mer": "Simulé" if is_sim else "Marine API",
                },
            }
        )

    if weather.get("available"):
        waypoints = weather.get("waypoints", [])
        risk_scores = {"LOW": 15.0, "MODERATE": 55.0, "HIGH": 90.0}
        if waypoints:
            weather_pressure = max(
                risk_scores.get(wp.get("transport_risk_level", "LOW"), 15.0)
                for wp in waypoints
            )
            max_rain_wp = max(waypoints, key=lambda w: float(w.get("next_24h_max_rain_mm", 0.0)))
            max_wind_wp = max(waypoints, key=lambda w: float(w.get("next_24h_max_wind_kmh", 0.0)))
            worst_risk = (
                "ALERTE"
                if weather_pressure >= 80
                else ("VIGILANCE" if weather_pressure >= 50 else "FLUIDE")
            )
            operational_signals.append(
                {
                    "id": "corridor_weather_window",
                    "category": "Opérationnel · Corridor terrestre",
                    "epistemic_type": "model_estimate",
                    "epistemic_label": EPISTEMIC_LABELS["model_estimate"],
                    "title": f"Fenêtre météo terrestre 24h : {worst_risk} sur {len(waypoints)} étape(s)",
                    "severity": worst_risk,
                    "confidence": "Prévision horaire Open-Meteo",
                    "sources": ["Open-Meteo"],
                    "summary": (
                        f"Pluie maximale prévue : {max_rain_wp['next_24h_max_rain_mm']} mm à {max_rain_wp['name']}. "
                        f"Vent maximal prévu : {max_wind_wp['next_24h_max_wind_kmh']} km/h à {max_wind_wp['name']}."
                    ),
                    "recommendation": (
                        "Aucune alerte météo majeure prévue sur Mombasa → Nairobi → Kampala dans les 24h."
                        if worst_risk == "FLUIDE"
                        else f"Surveiller les ralentissements potentiels autour de {max_rain_wp['name']}."
                    ),
                    "metrics": {
                        "Pluie max 24h": f"{max_rain_wp['next_24h_max_rain_mm']} mm",
                        "Vent max 24h": f"{max_wind_wp['next_24h_max_wind_kmh']} km/h",
                        "Étapes suivies": str(len(waypoints)),
                    },
                }
            )

    operational_tension_score = round(
        0.50 * port_pressure + 0.25 * sea_pressure + 0.25 * weather_pressure, 1
    )
    operational_status = (
        "ALERTE"
        if operational_tension_score >= 70
        else ("VIGILANCE" if operational_tension_score >= 45 else "FLUIDE")
    )

    # Structural observations & hypotheses requiring further validation (NOT investment advice)
    if ports.get("available"):
        metrics = ports.get("metrics", {})
        total_import = float(metrics.get("total_import_mt") or 0.0)
        total_export = float(metrics.get("total_export_mt") or 0.0)
        im_ex_ratio = round(total_import / total_export, 1) if total_export > 0 else 0.0
        days_obs = int(metrics.get("days_observed") or 0)

        if total_import > 0:
            investment_signals.append(
                {
                    "id": "import_export_asymmetry",
                    "category": "Hypothèse structurelle · Commerce",
                    "epistemic_type": "hypothesis_requiring_validation",
                    "epistemic_label": EPISTEMIC_LABELS["hypothesis_requiring_validation"],
                    "title": f"Asymétrie Import/Export observée de {im_ex_ratio}× à Mombasa ({days_obs}j)",
                    "horizon": "À valider sur 12+ mois",
                    "confidence": f"Partielle ({days_obs}j sur 1 port — historique long requis)",
                    "sources": ["IMF PortWatch"],
                    "thesis": (
                        f"Sur {days_obs} jours observés, Mombasa totalise {_format_int(total_import)} MT d'imports "
                        f"pour {_format_int(total_export)} MT d'exports. Cet écart suggère une forte dépendance aux "
                        f"importations et des retours à vide importants — hypothèse à confirmer sur plusieurs trimestres "
                        f"et à croiser avec les données douanières et de prix locaux."
                    ),
                    "opportunities": [
                        "Piste de recherche : mesurer la saisonnalité de ce ratio sur 24 mois d'historique PortWatch",
                        "Piste de recherche : croiser ces volumes d'imports avec les prix locaux (WFP) à Nairobi et Kampala",
                        "Piste opérationnelle à vérifier : taux réel de retours à vide sur l'axe Kampala → Mombasa",
                    ],
                    "metrics": {
                        "Imports période": f"{_format_int(total_import)} MT",
                        "Exports période": f"{_format_int(total_export)} MT",
                        "Ratio Im/Ex": f"{im_ex_ratio}×",
                    },
                }
            )

        mix = ports.get("vessel_mix", {})
        total_calls = sum(int(v) for v in mix.values())
        if total_calls > 0:
            sorted_mix = sorted(mix.items(), key=lambda kv: kv[1], reverse=True)
            top_type, top_count = sorted_mix[0]
            second_type, second_count = sorted_mix[1] if len(sorted_mix) > 1 else ("—", 0)
            tanker_count = int(mix.get("tanker", 0))
            bulk_count = int(mix.get("dry_bulk", 0))
            labels = {
                "container": "Porte-conteneurs",
                "general_cargo": "Cargo général",
                "dry_bulk": "Vrac sec",
                "tanker": "Pétroliers / Énergie",
                "roro": "Ro-Ro",
            }
            top_share = round(100.0 * top_count / total_calls, 1)
            energy_bulk_share = round(100.0 * (tanker_count + bulk_count) / total_calls, 1)

            investment_signals.append(
                {
                    "id": "cargo_mix_infrastructure",
                    "category": "Observation structurelle · Filières",
                    "epistemic_type": "direct_observation",
                    "epistemic_label": EPISTEMIC_LABELS["direct_observation"],
                    "title": f"Répartition observée : {labels.get(top_type, top_type)} ({top_share} %) & Vrac/Énergie ({energy_bulk_share} %)",
                    "horizon": "Fenêtre 30j observée",
                    "confidence": f"Élevée sur la période ({total_calls} escales IMF)",
                    "sources": ["IMF PortWatch"],
                    "thesis": (
                        f"Les escales enregistrées se répartissent principalement entre {labels.get(top_type, top_type)} "
                        f"({top_count} escales, {top_share} %) et {labels.get(second_type, second_type)} ({second_count} escales), "
                        f"avec {energy_bulk_share} % cumulés pour le vrac sec et les pétroliers."
                    ),
                    "opportunities": [
                        "À croiser avec les flux de matières premières (céréales, carburant) dans le Milestone 3",
                        "À comparer avec Dar es Salaam et Djibouti une fois la couche multi-ports en place",
                    ],
                    "metrics": {
                        "1er segment": f"{labels.get(top_type, top_type)} ({top_share}%)",
                        "Vrac + Énergie": f"{energy_bulk_share} %",
                        "Total escales": str(total_calls),
                    },
                }
            )

    if roads.get("available"):
        total_km = float(roads.get("total_length_km") or 0.0)
        arterial_km = float(roads.get("arterial_km") or 0.0)
        arterial_share = round(100.0 * arterial_km / total_km, 1) if total_km > 0 else 0.0
        osm_audit = next((q for q in quality_reports if q.get("source") == "openstreetmap"), None)

        investment_signals.append(
            {
                "id": "arterial_bottleneck_and_data_gap",
                "category": "Hypothèse infrastructure · Données",
                "epistemic_type": "hypothesis_requiring_validation",
                "epistemic_label": EPISTEMIC_LABELS["hypothesis_requiring_validation"],
                "title": f"Réseau Nairobi : {arterial_share} % d'axes majeurs ({_format_int(arterial_km)} km) et déficit d'attributs OSM",
                "horizon": "Couverture partielle",
                "confidence": "Partielle (Nairobi uniquement, graphe statique)",
                "sources": ["OpenStreetMap"],
                "thesis": (
                    f"Sur {_format_int(total_km)} km de voirie cartographiés à Nairobi ({_format_int(roads.get('segment_count', 0))} segments), "
                    f"{arterial_share} % correspondent à des axes structurants (trunk/primary/secondary). "
                    f"La majorité des tronçons OSM ne renseignent ni vitesse maximale ni nombre de voies."
                ),
                "opportunities": [
                    "Nécessite une extension du graphe au corridor complet Mombasa → Malaba → Kampala avant toute conclusion corridor",
                    "Confirme la valeur d'une couche d'enrichissement d'infrastructure au sein de Data African",
                ],
                "metrics": {
                    "Axes majeurs": f"{arterial_km:.1f} km ({arterial_share}%)",
                    "Voirie totale": f"{total_km:.1f} km",
                    "Statut audit": (osm_audit or {}).get("status", "partial"),
                },
            }
        )

    avg_completeness = (
        round(
            sum(float(q.get("completeness_pct", 0.0)) for q in quality_reports)
            / len(quality_reports),
            1,
        )
        if quality_reports
        else 0.0
    )
    total_raw_rows = sum(int(q.get("raw_rows", 0)) for q in quality_reports)
    total_clean_rows = sum(int(q.get("clean_rows", 0)) for q in quality_reports)

    return {
        "operational_tension_score": operational_tension_score,
        "operational_status": operational_status,
        "score_epistemic_type": "model_estimate",
        "score_epistemic_label": EPISTEMIC_LABELS["model_estimate"],
        "components": {
            "port_pressure": round(port_pressure, 1),
            "sea_pressure": round(sea_pressure, 1),
            "weather_pressure": round(weather_pressure, 1),
        },
        "quality_summary": {
            "sources_audited": len(quality_reports),
            "total_raw_rows": total_raw_rows,
            "total_clean_rows": total_clean_rows,
            "avg_completeness_pct": avg_completeness,
        },
        "operational_signals": operational_signals,
        "investment_signals": investment_signals,
    }
