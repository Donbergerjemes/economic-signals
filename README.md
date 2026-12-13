# Physical Signals

> Building the data infrastructure needed to understand, model and predict the physical economy.

![Status](https://img.shields.io/badge/status-building%20in%20public-blue)
![Stage](https://img.shields.io/badge/stage-data%20engineering-green)
![License](https://img.shields.io/badge/license-MIT-black)

---

## Vision

Most decisions are still made with incomplete information.

Markets move.
Ports become congested.
Weather changes.
Infrastructure fails.
Supply chains adapt.

Yet, very few systems are able to continuously transform these physical events into actionable economic signals.

Economic Signals is an open project focused on building that missing layer.

The objective is simple:

> **Understand → Unify → Decide → Predict**

---

## Why?

Before building intelligent systems, we first need better observations.

Every dataset collected adds another piece to understanding how the physical world behaves.

Once these signals are unified, they become the foundation for:

- better operational decisions
- better investment decisions
- predictive planning
- optimization
- autonomous decision systems

Machine Learning is **not the starting point**.

Reliable data is.

---

# Current Objective

The first milestone focuses on logistics.

Building pipelines capable of collecting and unifying:

- Weather
- Road Network
- Ports
- Infrastructure
- Mobility
- External Signals

These datasets will progressively become one unified representation of the physical economy.

---

# Architecture

```
External APIs
      │
      ▼
Data Ingestion
      │
      ▼
Data Cleaning
      │
      ▼
Feature Engineering
      │
      ▼
Unified Economic Signals
      │
      ▼
Decision Intelligence
      │
      ▼
Machine Learning
      │
      ▼
Reinforcement Learning
```

---

# Repository Structure

```
economic-signals/

├── data/
├── docs/
├── docker/
├── scripts/
├── src/
│   ├── ingestion/
│   ├── transformation/
│   ├── storage/
│   ├── dashboard/
│   ├── api/
│   └── utils/
│
├── requirements.txt
├── docker-compose.yml
└── README.md
```

---

# Roadmap

## Phase 1 — Data Engineering

- [x] Repository initialization
- [x] Project architecture
- [x] Weather ingestion
- [ ] Road network ingestion
- [ ] Port activity ingestion
- [ ] Storage Layer
- [ ] Automated pipelines

---

## Phase 2 — Economic Signals

- [ ] Feature Engineering
- [ ] Signal Generation
- [ ] Data Quality Monitoring
- [ ] Unified Dataset

---

## Phase 3 — Intelligence

- [ ] Forecasting Models
- [ ] Decision Models
- [ ] Optimization
- [ ] Reinforcement Learning

---

## Long-term Vision

Economic Signals is designed to become a decision infrastructure.

Instead of producing dashboards, the objective is to generate continuously updated economic signals that help organizations understand how the physical world evolves and what actions should be taken.

Over time, these signals can support applications across:

- Logistics
- Agriculture
- Energy
- Infrastructure
- Manufacturing
- Trade
- Finance
- Investment

---

## Building in Public

This repository documents the project as it is being built.

Every dataset.
Every pipeline.
Every improvement.

From raw data to decision intelligence.

---

**Understand. Unify. Decide. Predict.**

---

# Trade Cost & Risk Intelligence MVP

The first commercial entry point is a transparent landed-cost and corridor-risk engine.

## Pilot corridor

- Origin: Port of Mombasa
- Destination: Kampala
- Initial use case: import cost, port risk and weather risk estimation

## API

Start the API locally:

```bash
pip install -r requirements.txt
uvicorn src.api.main:app --reload
```

Open `http://127.0.0.1:8000/` for the French trade-cost calculator, or
`http://127.0.0.1:8000/docs` to explore the API.

Estimate a trade:

```bash
curl -X POST http://127.0.0.1:8000/v1/trade-intelligence/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "Port of Mombasa",
    "destination": "Kampala",
    "goods_value_usd": 10000,
    "freight_usd": 1200,
    "insurance_usd": 100,
    "customs_rate": 0.25,
    "port_handling_usd": 300,
    "inland_transport_usd": 900,
    "port_wait_hours": 24,
    "berth_occupancy_rate": 0.88,
    "weather_risk": "MODERATE"
  }'
```

## Design rule

This MVP is deliberately deterministic and assumption-based. It does not represent
indicative costs as live market quotes. Real freight, tariff, port and exchange-rate
feeds will replace or calibrate these assumptions as Data African's proprietary data
history grows.

## Data memory and learning loop

The API stores estimates, collected source snapshots, and completed trade outcomes in
`data/economic_signals.sqlite3`. This database is local and ignored by Git; configure
`ECONOMIC_SIGNALS_DB_PATH` to choose another location. Raw source files remain under
`data/raw/`, and ETL outputs remain under `data/processed/`.

Each estimate receives an ID. When a trade is complete, submit its actual landed cost
and transit duration from the dashboard or API. Only completed trades with an actual
cost enter `GET /v1/data/training.csv`; estimates alone are not labels. The dashboard
shows how many real outcomes have been recorded and allows a chronological model
evaluation from its **Évaluer un modèle ML** button. Training requires 30 completed
outcomes, holds out the most recent records for validation, and promotes a model only
when its validation MAE is lower than the transparent cost estimate baseline. Until
real outcomes are collected, the system correctly reports that no model is trained.

Run the existing source collectors to append snapshots to the same local database:

```bash
python -m src.ingestion.weather
python -m src.ingestion.ports
python -m src.ingestion.osm
```

The dashboard's **Collecter la météo** button fetches Open-Meteo forecasts for
Mombasa, Nairobi and Kampala, archives the raw response, and displays the next
available hourly forecast for each waypoint. Transform the saved snapshot into
`data/processed/weather.parquet` with:

```bash
python -m src.transformation.weather_transform
```

Port snapshots carry a quality marker; the AIS collector's fallback records are
explicitly marked `synthetic_fallback` and must not be treated as live observations.
The road collector still captures Nairobi only. Although weather snapshots are now
collected at three corridor waypoints, neither those forecasts nor port snapshots are
yet joined to individual operations as model features. The first cost model learns
only from declared trade inputs paired with real completed-operation costs.
