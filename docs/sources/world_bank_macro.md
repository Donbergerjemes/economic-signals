# Source Specification — World Bank Macroeconomic Indicators (WDI)

## 1. Source
- **Source ID**: `world-bank`
- **Name**: World Bank World Development Indicators (WDI)
- **Provider**: The World Bank Group

## 2. API / Download Mechanism
- **Endpoint**: `https://api.worldbank.org/v2/country/{ISO3_LIST}/indicator/{INDICATOR_CODE}`
- **Parameters**: `format=json&per_page=500&date=2015:2026`
- **Authentication**: None required (public open API).

## 3. Available Countries and Locations
- **Granularity**: **National level only** (`entity_type="country"`).
- **Initial Pilot Scope**:
  - `country:KEN` (Kenya, ISO3 `KEN`)
  - `country:UGA` (Uganda, ISO3 `UGA`)
  - `country:TZA` (Tanzania, ISO3 `TZA`)
- **Extensibility**: Covers all 54 African countries via ISO 3166-1 alpha-3 codes.
- **Strict Rule**: Never fabricate city-level or port-level macro observations from national series.

## 4. Historical Coverage
- Multi-decade annual historical series (1960–present depending on indicator).
- Default ingestion window: last 10–12 years (`2015` to latest published year) to provide structural context alongside port and market-price series.

## 5. Update Frequency
- **Native Frequency**: `annual`.
- Updated quarterly/semi-annually by the World Bank as national statistical offices publish revised accounts.
- **Strict Rule**: Preserve `native_frequency="annual"` in `fact_observations`. Never artificially interpolate annual series into monthly or daily observations.

## 6. Licensing and Redistribution Restrictions
- **License**: **Creative Commons Attribution 4.0 International (CC BY 4.0)**.
- **Restrictions**: Free to copy, adapt, and redistribute including for commercial use, subject to clear attribution to the World Bank and indication of any transformations.

## 7. Missing Data and Known Limitations
- **Publication lag**: Recent years (e.g., current year or previous year) frequently contain `null` values until national accounts are finalized. Nulls must be excluded from `fact_observations` and logged in quality audits — never imputed as zero.
- **Official vs parallel exchange rates**: `PA.NUS.FCRF` reflects official annual average exchange rates (LCU per USD), which may diverge from spot or parallel market rates in certain African economies.

## 8. Intended Use within Data African
Provide verified macroeconomic context for East African (and later pan-African) economies:
- `NY.GDP.MKTP.CD` — GDP (current USD)
- `NY.GDP.MKTP.KD.ZG` — GDP growth (annual %)
- `FP.CPI.TOTL.ZG` — Inflation, consumer prices (annual %)
- `NE.IMP.GNFS.ZS` — Imports of goods and services (% of GDP)
- `NE.EXP.GNFS.ZS` — Exports of goods and services (% of GDP)
- `PA.NUS.FCRF` — Official exchange rate (LCU per USD, annual average)
