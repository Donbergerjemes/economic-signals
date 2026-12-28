# Source Specification — WFP Global Food & Market Prices (via HDX)

## 1. Source
- **Source ID**: `wfp-hdx`
- **Name**: World Food Programme (WFP) Market Price Monitoring Datasets
- **Provider**: UN World Food Programme (WFP), distributed via OCHA Humanitarian Data Exchange (HDX)

## 2. API / Download Mechanism
- **Package Metadata API (CKAN)**:
  - Kenya: `https://data.humdata.org/api/3/action/package_show?id=wfp-food-prices-for-kenya`
  - Uganda: `https://data.humdata.org/api/3/action/package_show?id=wfp-food-prices-for-uganda`
  - Tanzania (extensible): `https://data.humdata.org/api/3/action/package_show?id=wfp-food-prices-for-united-republic-of-tanzania`
- **File Discovery**: Resolve the official CSV resource URL (`wfp_food_prices_<iso3>.csv`) dynamically from the CKAN response and archive raw downloads locally before transformation.
- **Authentication**: None required (public open data).

## 3. Available Countries and Locations
- **Granularity**: **Actual physical markets** (`entity_type="market"`), each with market name, administrative region (`admin1`, `admin2`), country (`ISO3`), and WGS84 coordinates (`latitude`, `longitude`).
- **Initial Pilot Scope**: Kenya (`KEN`) and Uganda (`UGA`) — capturing major urban and corridor markets (e.g., Mombasa, Nairobi, Eldoret, Kisumu, Kampala, Jinja, Gulu, etc., strictly as present in the raw CSV).
- **Strict Rule**: Only register markets genuinely present in the source CSV; never invent city coverage.

## 4. Historical Coverage
- Multi-year monthly time series (often 2006–present depending on market and commodity).
- Default ingestion retains recent multi-year history (e.g., `>= 2022-01-01`) for manageable local storage while preserving full seasonal cycles.

## 5. Update Frequency
- **Native Frequency**: `monthly` (WFP publishes monthly national market monitor updates, typically with a 1–2 month reporting lag).
- **Strict Rule**: Preserve exact observation date (`date` column) and `native_frequency="monthly"`. Never interpolate monthly market prices into daily values.

## 6. Licensing and Redistribution Restrictions
- **License**: **Creative Commons Attribution 4.0 International (CC BY 4.0)** (attributed to World Food Programme / HDX).
- **Restrictions**: Free to share and adapt with proper attribution to WFP and HDX.

## 7. Missing Data and Known Limitations
- **Heterogeneous units**: Prices may be reported in `KG`, `90 KG`, `50 KG`, `L`, `Unit`, etc. Always retain the **original currency** (`KES`, `UGX`, `TZS`), **original unit**, and **price type** (`Retail` vs `Wholesale`) on every observation.
- **Irregular market coverage**: Not every market reports every commodity every month; missing months must remain absent rather than forward-filled silently.
- **Fuel availability**: Diesel/petrol prices are included in WFP datasets for some countries and absent in others; fuel ingestion must therefore be conditional on actual presence in the source CSV.
- **HXL tag row**: HDX/WFP CSV files often include a second header row beginning with `#` (HXL hashtags such as `#date`, `#adm1+name`, `#item+price`). The parser must explicitly detect and skip HXL tag rows.

## 8. Intended Use within Data African
Provide grounded, real-world local market prices across East African cities and trade corridors to investigate:
- Spatial price differentials between coastal entry ports (Mombasa) and inland urban markets (Nairobi, Kampala).
- Co-movement between maritime import volumes (IMF PortWatch), weather disruptions (Open-Meteo), exchange rates (World Bank), and staple food / fuel prices.
- Core tracked commodities: Maize, Rice, Wheat / Wheat flour, Beans, Cooking oil, and Fuel (diesel/petrol) when available.
