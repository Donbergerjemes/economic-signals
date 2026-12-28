"""
Cross-Domain African Economic Intelligence (Milestone 4)

Author:
Data African

Connects verified multi-frequency datasets stored in the DuckDB African
Economic Data Layer:
- World Bank annual macroeconomic indicators (KEN, UGA, TZA)
- WFP / HDX monthly physical market prices (Kenya & Uganda, 250+ markets)
- IMF PortWatch daily maritime volumes (Mombasa)

Every analytical output explicitly declares its `epistemic_type`
(`direct_observation`, `statistical_relationship`, `model_estimate`,
`hypothesis_requiring_validation`) and never claims causality from simple
co-movement or short windows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.data_layer.schema import connect_data_layer, initialize_schema
from src.intelligence.signals import EPISTEMIC_LABELS


def _safe_pct_change(old_val: float | None, new_val: float | None) -> float | None:
    if old_val is None or new_val is None or old_val <= 0:
        return None
    return round(((new_val - old_val) / old_val) * 100.0, 1)


def build_cross_domain_intelligence(
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Compute cross-domain East African macro, market-price, and maritime insights from DuckDB."""
    con = connect_data_layer(db_path, read_only=False)
    try:
        initialize_schema(con)

        # 1. Latest World Bank macro table by country + 2022 -> latest FX depreciation
        macro_rows = con.execute(
            """
            SELECT iso3, entity_name, metric_name, value, unit, observed_at
            FROM v_observations_enriched
            WHERE source_id = 'world-bank'
            ORDER BY iso3, metric_name, observed_at
            """
        ).fetchall()

        macro_by_country: dict[str, dict[str, Any]] = {}
        fx_history: dict[str, list[tuple[str, float]]] = {}
        for iso3, name, metric, val, unit, year in macro_rows:
            entry = macro_by_country.setdefault(
                iso3, {"iso3": iso3, "country": name, "metrics": {}}
            )
            entry["metrics"][metric] = {
                "value": round(float(val), 2),
                "unit": unit,
                "year": str(year),
            }
            if metric == "official_exchange_rate_lcu_per_usd":
                fx_history.setdefault(iso3, []).append((str(year), float(val)))

        latest_fx: dict[str, float] = {
            iso3: hist[-1][1] for iso3, hist in fx_history.items() if hist
        }
        fx_2022_to_latest: dict[str, dict[str, Any]] = {}
        for iso3, hist in fx_history.items():
            base_2022 = next((v for y, v in hist if y == "2022"), hist[0][1])
            latest_year, latest_val = hist[-1]
            fx_2022_to_latest[iso3] = {
                "base_year": "2022" if any(y == "2022" for y, _ in hist) else hist[0][0],
                "latest_year": latest_year,
                "base_rate": round(base_2022, 2),
                "latest_rate": round(latest_val, 2),
                "pct_change": _safe_pct_change(base_2022, latest_val),
            }

        # 2. Monthly observed KG retail price medians by country & commodity (2022+)
        monthly_rows = con.execute(
            """
            SELECT
                iso3,
                product_id,
                product_name,
                currency,
                SUBSTR(observed_at, 1, 7) AS ym,
                MEDIAN(value) AS median_price,
                MIN(value) AS min_price,
                MAX(value) AS max_price,
                COUNT(DISTINCT entity_id) AS market_count
            FROM v_observations_enriched
            WHERE source_id = 'wfp-hdx'
              AND data_quality = 'observed'
              AND unit = 'KG'
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY 2, 1, 5
            """
        ).fetchall()

        monthly_series: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for iso3, prod_id, prod_name, currency, ym, med, mn, mx, mcnt in monthly_rows:
            fx = latest_fx.get(iso3)
            usd_equiv = round(float(med) / fx, 3) if fx and fx > 0 else None
            monthly_series.setdefault(prod_id, {}).setdefault(iso3, []).append(
                {
                    "month": ym,
                    "product_name": prod_name,
                    "currency": currency,
                    "median_lcu_per_kg": round(float(med), 2),
                    "min_lcu_per_kg": round(float(mn), 2),
                    "max_lcu_per_kg": round(float(mx), 2),
                    "usd_per_kg_est": usd_equiv,
                    "market_count": int(mcnt),
                }
            )

        # 3. Latest observed market snapshots (preserving exact original unit & currency)
        latest_markets_rows = con.execute(
            """
            SELECT
                iso3, entity_name, product_id, product_name,
                value, unit, currency, observed_at
            FROM v_observations_enriched
            WHERE source_id = 'wfp-hdx'
              AND data_quality = 'observed'
              AND unit IN ('KG', '50 KG', '90 KG', 'L')
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY entity_id, product_id, unit ORDER BY observed_at DESC
            ) = 1
            ORDER BY observed_at DESC, iso3, entity_name
            LIMIT 36
            """
        ).fetchall()

        latest_market_snapshots = [
            {
                "iso3": r[0],
                "market": r[1],
                "product_id": r[2],
                "product_name": r[3],
                "price": round(float(r[4]), 2),
                "unit": r[5],
                "currency": r[6],
                "observed_at": r[7],
            }
            for r in latest_markets_rows
        ]

        # 4. PortWatch Mombasa rollup from DuckDB (for macro x port juxtaposition)
        port_totals = con.execute(
            """
            SELECT
                SUM(CASE WHEN metric_name = 'import_volume' AND product_id IS NULL THEN value ELSE 0 END) AS imp,
                SUM(CASE WHEN metric_name = 'export_volume' AND product_id IS NULL THEN value ELSE 0 END) AS exp,
                COUNT(DISTINCT observed_at) AS days_count
            FROM fact_observations
            WHERE source_id = 'imf-portwatch' AND entity_id = 'port:KEMBA'
            """
        ).fetchone()
        port_import_mt = float(port_totals[0] or 0.0)
        port_export_mt = float(port_totals[1] or 0.0)
        port_days = int(port_totals[2] or 0)

        wfp_counts = con.execute(
            """
            SELECT COUNT(*), COUNT(DISTINCT entity_id), MIN(observed_at), MAX(observed_at)
            FROM fact_observations
            WHERE source_id = 'wfp-hdx'
            """
        ).fetchone()

    finally:
        con.close()

    # 5. Derive traceable cross-domain findings with strict epistemic tags
    findings: list[dict[str, Any]] = []

    # Finding A: Kenya vs Uganda cross-border retail maize spread (USD/kg)
    maize_ken = monthly_series.get("commodity:maize", {}).get("KEN", [])
    maize_uga = monthly_series.get("commodity:maize", {}).get("UGA", [])
    if maize_ken and maize_uga:
        ken_by_m = {r["month"]: r for r in maize_ken}
        uga_by_m = {r["month"]: r for r in maize_uga}
        common_months = sorted(set(ken_by_m) & set(uga_by_m))
        if common_months:
            latest_m = common_months[-1]
            k_row = ken_by_m[latest_m]
            u_row = uga_by_m[latest_m]
            k_usd = k_row["usd_per_kg_est"]
            u_usd = u_row["usd_per_kg_est"]
            if k_usd and u_usd and u_usd > 0:
                spread_pct = round(((k_usd - u_usd) / u_usd) * 100.0, 1)
                higher_country = "Kenya" if k_usd >= u_usd else "Ouganda"
                findings.append(
                    {
                        "id": "cross_border_maize_spread",
                        "category": "Marchés transfrontaliers · Maïs (KG)",
                        "epistemic_type": "model_estimate",
                        "epistemic_label": EPISTEMIC_LABELS["model_estimate"],
                        "title": f"Écart de prix du maïs ({latest_m}) : {higher_country} plus cher ({spread_pct:+.1f} % KEN vs UGA en USD/kg)",
                        "sources": ["WFP / HDX (observed KG)", "World Bank FX (annual)"],
                        "summary": (
                            f"Sur le dernier mois commun ({latest_m}), la médiane observée au détail est de "
                            f"{k_row['median_lcu_per_kg']} KES/kg (~{k_usd} $/kg sur {k_row['market_count']} marchés kényans) "
                            f"contre {u_row['median_lcu_per_kg']} UGX/kg (~{u_usd} $/kg sur {u_row['market_count']} marchés ougandais)."
                        ),
                        "methodology_note": (
                            "Conversion indicative via le taux de change annuel officiel Banque Mondiale ; "
                            "compare uniquement des observations réelles au KG (pas les sacs de 90 KG)."
                        ),
                        "metrics": {
                            "Mois commun": latest_m,
                            "Kenya (méd.)": f"{k_row['median_lcu_per_kg']} KES ({k_usd} $)",
                            "Ouganda (méd.)": f"{u_row['median_lcu_per_kg']} UGX ({u_usd} $)",
                        },
                    }
                )

    # Finding B: Intra-country spatial dispersion on latest Kenya maize month
    if maize_ken:
        last_k = maize_ken[-1]
        if last_k["min_lcu_per_kg"] > 0:
            dispersion = round(last_k["max_lcu_per_kg"] / last_k["min_lcu_per_kg"], 2)
            findings.append(
                {
                    "id": "kenya_spatial_price_dispersion",
                    "category": "Dispersion géographique · Kenya",
                    "epistemic_type": "direct_observation",
                    "epistemic_label": EPISTEMIC_LABELS["direct_observation"],
                    "title": f"Écart de prix intra-Kenya de {dispersion}× sur le maïs ({last_k['month']})",
                    "sources": ["WFP / HDX (observed KG)"],
                    "summary": (
                        f"Au cours du même mois ({last_k['month']}), sur {last_k['market_count']} marchés kényans observés, "
                        f"le prix au kilo du maïs varie de {last_k['min_lcu_per_kg']} KES à {last_k['max_lcu_per_kg']} KES "
                        f"(médiane : {last_k['median_lcu_per_kg']} KES/kg)."
                    ),
                    "methodology_note": (
                        "Observation directe de la dispersion spatiale entre marchés locaux (coûts de transport, "
                        "production locale et qualité du maïs peuvent tous contribuer à cet écart)."
                    ),
                    "metrics": {
                        "Min": f"{last_k['min_lcu_per_kg']} KES/kg",
                        "Médiane": f"{last_k['median_lcu_per_kg']} KES/kg",
                        "Max": f"{last_k['max_lcu_per_kg']} KES/kg",
                    },
                }
            )

    # Finding C: FX depreciation x staple price co-movement (Kenya 2022 -> latest)
    if maize_ken and "KEN" in fx_2022_to_latest:
        first_k = maize_ken[0]
        last_k = maize_ken[-1]
        price_chg = _safe_pct_change(first_k["median_lcu_per_kg"], last_k["median_lcu_per_kg"])
        fx_info = fx_2022_to_latest["KEN"]
        if price_chg is not None and fx_info["pct_change"] is not None:
            findings.append(
                {
                    "id": "fx_and_staple_comovement_ken",
                    "category": "Change & Prix locaux · Kenya",
                    "epistemic_type": "statistical_relationship",
                    "epistemic_label": EPISTEMIC_LABELS["statistical_relationship"],
                    "title": f"Co-évolution Change KES/USD ({fx_info['pct_change']:+.1f} %) et Maïs ({price_chg:+.1f} %)",
                    "sources": ["World Bank WDI", "WFP / HDX"],
                    "summary": (
                        f"Entre {fx_info['base_year']} et {fx_info['latest_year']}, le taux officiel KES/USD est passé de "
                        f"{fx_info['base_rate']} à {fx_info['latest_rate']} ({fx_info['pct_change']:+.1f} %). "
                        f"Sur la fenêtre WFP ({first_k['month']} → {last_k['month']}), la médiane du maïs au détail "
                        f"au Kenya est passée de {first_k['median_lcu_per_kg']} à {last_k['median_lcu_per_kg']} KES/kg ({price_chg:+.1f} %)."
                    ),
                    "methodology_note": (
                        "Relation descriptive entre deux séries de fréquences différentes (annuelle vs mensuelle) : "
                        "ne prouve pas une causalité unique (récoltes locales et subventions jouent également)."
                    ),
                    "metrics": {
                        "KES/USD": f"{fx_info['base_rate']} → {fx_info['latest_rate']}",
                        "Var. Change": f"{fx_info['pct_change']:+.1f} %",
                        "Var. Maïs": f"{price_chg:+.1f} %",
                    },
                }
            )

    # Finding D: National import share (World Bank) x Mombasa maritime import dominance (PortWatch)
    if port_import_mt > 0 and "KEN" in macro_by_country and "UGA" in macro_by_country:
        ken_imp = macro_by_country["KEN"]["metrics"].get("imports_pct_gdp", {})
        uga_imp = macro_by_country["UGA"]["metrics"].get("imports_pct_gdp", {})
        import_share_port = round(
            100.0 * port_import_mt / max(1.0, port_import_mt + port_export_mt), 1
        )
        findings.append(
            {
                "id": "macro_import_dependence_x_port",
                "category": "Macro × Maritime · Afrique de l'Est",
                "epistemic_type": "hypothesis_requiring_validation",
                "epistemic_label": EPISTEMIC_LABELS["hypothesis_requiring_validation"],
                "title": f"Ouverture aux imports (KEN {ken_imp.get('value', '—')} % · UGA {uga_imp.get('value', '—')} % PIB) face à {import_share_port} % d'imports à Mombasa",
                "sources": ["World Bank WDI (annual)", "IMF PortWatch (daily)"],
                "summary": (
                    f"Les comptes nationaux Banque Mondiale montrent des importations représentant {ken_imp.get('value', '—')} % du PIB "
                    f"au Kenya et {uga_imp.get('value', '—')} % en Ouganda ({ken_imp.get('year', '—')}). En parallèle, sur {port_days} jours observés "
                    f"à Mombasa, {import_share_port} % du tonnage maritime total correspond à des importations."
                ),
                "methodology_note": (
                    "Hypothèse à valider : rapprocher un ratio macro annuel d'un instantané portuaire de 30 jours "
                    "nécessite au moins 12–24 mois d'historique PortWatch + l'ajout de Dar es Salaam pour isoler la part réelle du corridor."
                ),
                "metrics": {
                    "Imports/PIB KEN": f"{ken_imp.get('value', '—')} %",
                    "Imports/PIB UGA": f"{uga_imp.get('value', '—')} %",
                    "Part imports MBA": f"{import_share_port} % ({port_days}j)",
                },
            }
        )

    return {
        "available": bool(macro_by_country or monthly_series),
        "coverage": {
            "macro_countries": sorted(macro_by_country.keys()),
            "wfp_total_observations": int(wfp_counts[0] or 0),
            "wfp_market_count": int(wfp_counts[1] or 0),
            "wfp_date_min": wfp_counts[2],
            "wfp_date_max": wfp_counts[3],
        },
        "macro_countries": list(macro_by_country.values()),
        "fx_changes": fx_2022_to_latest,
        "monthly_price_series": monthly_series,
        "latest_market_snapshots": latest_market_snapshots,
        "findings": findings,
    }
