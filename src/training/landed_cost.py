"""Train and evaluate a landed-cost model from completed trade records."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from src.storage.database import MINIMUM_TRAINING_RECORDS, get_training_records

FEATURE_COLUMNS = (
    "goods_value_usd",
    "freight_usd",
    "insurance_usd",
    "customs_rate",
    "port_handling_usd",
    "inland_transport_usd",
    "other_costs_usd",
    "port_wait_hours",
    "berth_occupancy_rate",
    "weather_risk_code",
)
WEATHER_RISK_CODE = {"LOW": 0.0, "MODERATE": 1.0, "HIGH": 2.0}


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


def model_directory() -> Path:
    return _repository_root() / "data" / "models"


def model_artifact_path() -> Path:
    return model_directory() / "landed_cost_model.joblib"


def metrics_path() -> Path:
    return model_directory() / "landed_cost_model_metrics.json"


def extract_features(request: dict[str, Any]) -> dict[str, float]:
    """Build the same numeric features for training and live predictions."""
    weather_risk = request["weather_risk"]
    if weather_risk not in WEATHER_RISK_CODE:
        raise ValueError(f"Unsupported weather_risk value: {weather_risk}")

    return {
        "goods_value_usd": float(request["goods_value_usd"]),
        "freight_usd": float(request["freight_usd"]),
        "insurance_usd": float(request.get("insurance_usd", 0)),
        "customs_rate": float(request.get("customs_rate", 0.25)),
        "port_handling_usd": float(request.get("port_handling_usd", 0)),
        "inland_transport_usd": float(request.get("inland_transport_usd", 0)),
        "other_costs_usd": float(request.get("other_costs_usd", 0)),
        "port_wait_hours": float(request.get("port_wait_hours", 0)),
        "berth_occupancy_rate": float(request.get("berth_occupancy_rate", 0)),
        "weather_risk_code": WEATHER_RISK_CODE[weather_risk],
    }


def build_training_dataset() -> list[dict[str, Any]]:
    """Return one ML row per completed operation with an observed cost label."""
    dataset = []
    for record in get_training_records():
        features = extract_features(record["request"])
        dataset.append(
            {
                "estimate_id": record["estimate_id"],
                "created_at": record["created_at"],
                **features,
                "estimated_landed_cost_usd": float(
                    record["estimate"]["landed_cost_usd"]
                ),
                "actual_landed_cost_usd": float(record["actual_landed_cost_usd"]),
                "actual_transit_hours": record["actual_transit_hours"],
            }
        )
    return dataset


def get_model_status() -> dict[str, Any]:
    if not metrics_path().exists():
        return {
            "status": "collecting_data",
            "minimum_training_records": MINIMUM_TRAINING_RECORDS,
        }

    with metrics_path().open("r", encoding="utf-8") as file:
        metrics = json.load(file)
    if metrics["status"] in {"trained", "previous_model_retained"}:
        if not model_artifact_path().exists():
            raise FileNotFoundError("Active model artifact is missing")
    return metrics


def train_landed_cost_model() -> dict[str, Any]:
    """Train only after enough actual outcomes exist and promote only if validated."""
    records = get_training_records()
    sample_count = len(records)
    if sample_count < MINIMUM_TRAINING_RECORDS:
        return {
            "status": "collecting_data",
            "training_records": sample_count,
            "minimum_training_records": MINIMUM_TRAINING_RECORDS,
            "message": "No model trained; more completed trade outcomes are required.",
        }

    from joblib import dump
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import mean_absolute_error

    validation_count = max(5, math.ceil(sample_count * 0.2))
    training_records = records[:-validation_count]
    validation_records = records[-validation_count:]

    x_train = [
        [extract_features(record["request"])[column] for column in FEATURE_COLUMNS]
        for record in training_records
    ]
    y_train = [record["actual_landed_cost_usd"] for record in training_records]
    x_validation = [
        [extract_features(record["request"])[column] for column in FEATURE_COLUMNS]
        for record in validation_records
    ]
    y_validation = [record["actual_landed_cost_usd"] for record in validation_records]
    baseline_predictions = [
        record["estimate"]["landed_cost_usd"] for record in validation_records
    ]

    model = RandomForestRegressor(
        n_estimators=300,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )
    model.fit(x_train, y_train)
    model_predictions = model.predict(x_validation)
    model_mae = mean_absolute_error(y_validation, model_predictions)
    baseline_mae = mean_absolute_error(y_validation, baseline_predictions)
    promoted = model_mae < baseline_mae

    previous_model_exists = model_artifact_path().exists()
    status = (
        "trained"
        if promoted
        else "previous_model_retained"
        if previous_model_exists
        else "baseline_retained"
    )
    result: dict[str, Any] = {
        "status": status,
        "training_records": len(training_records),
        "validation_records": len(validation_records),
        "minimum_training_records": MINIMUM_TRAINING_RECORDS,
        "model_mae_usd": round(float(model_mae), 2),
        "baseline_mae_usd": round(float(baseline_mae), 2),
        "promoted": promoted,
        "evaluation": "chronological holdout; most recent outcomes kept for validation",
    }

    directory = model_directory()
    directory.mkdir(parents=True, exist_ok=True)
    if promoted:
        dump(
            {"model": model, "features": FEATURE_COLUMNS},
            model_artifact_path(),
        )
    elif previous_model_exists:
        result["previous_model_retained"] = True

    temporary_metrics = metrics_path().with_suffix(".tmp")
    with temporary_metrics.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    temporary_metrics.replace(metrics_path())
    return result


def predict_landed_cost(request: dict[str, Any]) -> float | None:
    """Return an experimental learned estimate only when a validated model exists."""
    if not model_artifact_path().exists():
        return None

    from joblib import load

    bundle = load(model_artifact_path())
    features = extract_features(request)
    vector = [[features[column] for column in bundle["features"]]]
    prediction = bundle["model"].predict(vector)[0]
    return round(max(0.0, float(prediction)), 2)
