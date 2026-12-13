"""Local, append-only storage for collected signals and trade feedback."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


MINIMUM_TRAINING_RECORDS = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS data_observations (
    observation_id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    location TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    quality TEXT NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trade_estimates (
    estimate_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    request_json TEXT NOT NULL,
    estimate_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trade_outcomes (
    estimate_id TEXT PRIMARY KEY REFERENCES trade_estimates(estimate_id),
    recorded_at TEXT NOT NULL,
    actual_landed_cost_usd REAL NOT NULL CHECK (actual_landed_cost_usd > 0),
    actual_transit_hours REAL CHECK (actual_transit_hours IS NULL OR actual_transit_hours >= 0)
);

CREATE INDEX IF NOT EXISTS idx_observations_source_time
    ON data_observations(source, captured_at);
CREATE INDEX IF NOT EXISTS idx_estimates_created_at
    ON trade_estimates(created_at);
"""


class EstimateNotFoundError(ValueError):
    """Raised when feedback refers to an estimate that is not stored."""


class OutcomeAlreadyRecordedError(ValueError):
    """Raised when an estimate already has an actual outcome."""


def get_database_path() -> Path:
    configured_path = os.environ.get("ECONOMIC_SIGNALS_DB_PATH")
    if configured_path:
        return Path(configured_path).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[2]
    return repository_root / "data" / "economic_signals.sqlite3"


def _connect() -> sqlite3.Connection:
    path = get_database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    return connection


@contextmanager
def _database() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def record_observation(
    source: str,
    location: str,
    payload: dict[str, Any],
    quality: str,
) -> str:
    """Append one timestamped source snapshot without overwriting history."""
    observation_id = str(uuid.uuid4())
    with _database() as connection:
        connection.execute(
            """
            INSERT INTO data_observations
                (observation_id, source, location, captured_at, quality, payload_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                observation_id,
                source,
                location,
                _utc_now(),
                quality,
                json.dumps(payload, separators=(",", ":"), allow_nan=False),
            ),
        )
    return observation_id


def record_estimate(request: dict[str, Any], estimate: dict[str, Any]) -> str:
    """Persist the inputs and calculated estimate for later outcome matching."""
    estimate_id = str(uuid.uuid4())
    with _database() as connection:
        connection.execute(
            """
            INSERT INTO trade_estimates (estimate_id, created_at, request_json, estimate_json)
            VALUES (?, ?, ?, ?)
            """,
            (
                estimate_id,
                _utc_now(),
                json.dumps(request, separators=(",", ":"), allow_nan=False),
                json.dumps(estimate, separators=(",", ":"), allow_nan=False),
            ),
        )
    return estimate_id


def record_outcome(
    estimate_id: str,
    actual_landed_cost_usd: float,
    actual_transit_hours: float | None,
) -> str:
    """Append the real outcome for one stored estimate."""
    recorded_at = _utc_now()
    with _database() as connection:
        exists = connection.execute(
            "SELECT 1 FROM trade_estimates WHERE estimate_id = ?",
            (estimate_id,),
        ).fetchone()
        if exists is None:
            raise EstimateNotFoundError("Estimate not found")

        outcome_exists = connection.execute(
            "SELECT 1 FROM trade_outcomes WHERE estimate_id = ?",
            (estimate_id,),
        ).fetchone()
        if outcome_exists is not None:
            raise OutcomeAlreadyRecordedError("An actual outcome is already recorded")

        connection.execute(
            """
            INSERT INTO trade_outcomes
                (estimate_id, recorded_at, actual_landed_cost_usd, actual_transit_hours)
            VALUES (?, ?, ?, ?)
            """,
            (estimate_id, recorded_at, actual_landed_cost_usd, actual_transit_hours),
        )
    return recorded_at


def get_training_records() -> list[dict[str, Any]]:
    """Return estimates joined only to observed, completed trade outcomes."""
    with _database() as connection:
        rows = connection.execute(
            """
            SELECT e.estimate_id, e.created_at, e.request_json, e.estimate_json,
                   o.recorded_at, o.actual_landed_cost_usd, o.actual_transit_hours
            FROM trade_estimates AS e
            JOIN trade_outcomes AS o ON o.estimate_id = e.estimate_id
            ORDER BY o.recorded_at, e.estimate_id
            """
        ).fetchall()

    return [
        {
            "estimate_id": row["estimate_id"],
            "created_at": row["created_at"],
            "recorded_at": row["recorded_at"],
            "request": json.loads(row["request_json"]),
            "estimate": json.loads(row["estimate_json"]),
            "actual_landed_cost_usd": row["actual_landed_cost_usd"],
            "actual_transit_hours": row["actual_transit_hours"],
        }
        for row in rows
    ]


def get_data_summary() -> dict[str, Any]:
    """Summarize stored observations and labeled trade outcomes."""
    with _database() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM data_observations) AS observation_count,
                (SELECT COUNT(*) FROM trade_estimates) AS estimate_count,
                (SELECT COUNT(*) FROM trade_outcomes) AS completed_trade_count
            """
        ).fetchone()
        sources = connection.execute(
            """
            SELECT source, quality, COUNT(*) AS count
            FROM data_observations
            GROUP BY source, quality
            ORDER BY source, quality
            """
        ).fetchall()

    completed = counts["completed_trade_count"]
    raw_directory = Path(__file__).resolve().parents[2] / "data" / "raw"
    raw_files_present = sum(
        (raw_directory / filename).is_file()
        for filename in ("weather.json", "ports.json", "osm.graphml")
    )
    return {
        "observation_count": counts["observation_count"],
        "raw_files_present": raw_files_present,
        "estimate_count": counts["estimate_count"],
        "completed_trade_count": completed,
        "training_records_required": MINIMUM_TRAINING_RECORDS,
        "training_ready": completed >= MINIMUM_TRAINING_RECORDS,
        "observation_sources": [
            {"source": row["source"], "quality": row["quality"], "count": row["count"]}
            for row in sources
        ],
    }