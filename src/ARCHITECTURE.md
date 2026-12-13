# Economic Signals Architecture

## Overview

Economic Signals is a modular data engineering platform designed to transform
raw physical-world data into decision-ready economic signals.

The platform follows a layered architecture where every data source goes
through the same pipeline before becoming part of a unified decision system.

---

# Architecture

External Data Sources
        │
        ▼
+----------------------+
|      Ingestion       |
+----------------------+
        │
        ▼
+----------------------+
|      Validation      |
+----------------------+
        │
        ▼
+----------------------+
|    Transformation    |
+----------------------+
        │
        ▼
+----------------------+
|       Storage        |
+----------------------+
        │
        ▼
+----------------------+
|  Economic Signals    |
+----------------------+
        │
        ▼
+----------------------+
|  Decision Models     |
+----------------------+
        │
        ▼
+----------------------+
| Reinforcement Agent  |
+----------------------+

---

# Layers

## Ingestion

Responsible for collecting raw data from external APIs and data providers.

Current sources

- Open-Meteo hourly forecasts at Mombasa, Nairobi and Kampala
- AISStream vessel positions at the Port of Mombasa (credentials required)
- OpenStreetMap road snapshot (currently Nairobi only)

Future sources

- Satellite imagery
- Population
- Energy
- Agriculture
- Trade
- Mobility

---

## Validation

Ensures every dataset entering the platform satisfies the expected schema.

Responsibilities

- Required fields
- Data types
- Missing values
- Time consistency
- Dataset integrity

---

## Transformation

Transforms validated raw data into standardized datasets. Weather forecasts are
normalized into hourly records by corridor waypoint; port rows retain a data-quality
marker so synthetic fallback values are not mistaken for live observations.

Responsibilities

- Cleaning
- Normalization
- Datetime conversion
- Feature preparation

Output

Processed datasets ready for storage.

---

## Storage

Raw and processed files are stored under `data/raw/` and `data/processed/`. An
append-only local SQLite database at `data/economic_signals.sqlite3` records source
snapshots, trade estimates and actual operation outcomes. Set
`ECONOMIC_SIGNALS_DB_PATH` to choose another database location.

Current storage

- SQLite for the local operational history
- Parquet

The database is ignored by Git. Collected source payloads include capture time,
source, location and quality metadata.

## Trade Feedback and Model Training

Each estimate is stored with its inputs. Once a trade is complete, its actual landed
cost and transit time can be recorded against that estimate. Only completed trades
with actual cost labels are exported as model training rows.

The initial landed-cost Random Forest workflow requires 30 labeled operations. It
holds out the most recent records for validation and is promoted only when its mean
absolute error is lower than the deterministic cost baseline. This is a technical
starting gate, not evidence that the model is production-ready.

Collected weather and port observations are not yet joined to individual operations
as model features. Corridor-wide road coverage and more reliable port measurements
remain necessary before training route-level disruption models.

---

## Economic Signals

Combine multiple processed datasets into unified economic indicators.

Examples

- Weather Risk
- Port Congestion
- Corridor Accessibility
- Infrastructure Reliability
- Supply Chain Stability

---

## Decision Models

Machine learning models trained on historical economic signals.

Goals

- Forecast disruptions
- Estimate operational risk
- Detect emerging patterns
- Support investment decisions

---

## Reinforcement Learning

Long-term objective.

The RL agent learns optimal sequences of actions under real-world constraints.

Inputs

- Current state of the world
- Economic signals
- Operational constraints

Outputs

- Recommended actions
- Resource allocation
- Routing strategies
- Investment prioritization

---

# Current Progress

| Layer | Status |
|--------|--------|
| Ingestion | 🟡 |
| Validation | ✅ |
| Transformation | ✅ |
| Storage | 🟡 |
| Economic Signals | ⏳ |
| Decision Models | 🟡 |
| Reinforcement Learning | ⏳ |

---

# Design Principles

- Understand before predicting.
- Build historical datasets before training models.
- Every new data source follows the same pipeline.
- Physical-world understanding comes before optimization.
- Economic decisions require reliable signals.

---

# Long-Term Vision

Understand

↓

Unify

↓

Decide

↓

Predict

↓

Optimize