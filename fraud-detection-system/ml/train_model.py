"""
Train and benchmark the Real-Time Financial Fraud Detection ML Model (XGBoost / Random Forest).
Produces:
  - ml/artifacts/fraud_model.joblib
  - ml/artifacts/model_meta.json
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

try:
    from xgboost import XGBClassifier

    HAS_XGBOOST = True
except ImportError:
    from sklearn.ensemble import RandomForestClassifier

    HAS_XGBOOST = False

FEATURE_COLUMNS = [
    "amount",
    "amount_to_avg_ratio",
    "amount_zscore",
    "amount_to_limit_ratio",
    "balance_utilization_ratio",
    "distance_from_home_km",
    "is_cross_border",
    "tx_count_1h",
    "tx_spend_24h_to_limit",
    "distinct_countries_24h",
    "distinct_devices_7d",
    "prior_flags_30d",
    "hour_of_day",
    "channel_risk_code",
    "merchant_risk_code",
    "user_risk_segment_code",
]


def generate_synthetic_dataset(n_samples: int = 15000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    # User baseline profiles
    user_risk_segment_code = rng.choice([0, 1, 2], size=n_samples, p=[0.62, 0.25, 0.13])
    daily_limit = rng.choice([5000, 10000, 15000, 25000, 50000], size=n_samples, p=[0.18, 0.30, 0.22, 0.18, 0.12])
    balance = daily_limit * rng.uniform(0.6, 8.5, size=n_samples)
    avg_amount_30d = rng.lognormal(mean=4.8, sigma=0.85, size=n_samples).clip(20, 4500)
    std_amount_30d = (avg_amount_30d * rng.uniform(0.25, 0.75, size=n_samples)).clip(15, 2500)

    # Transaction attributes
    channel_risk_code = rng.choice([0, 1, 2, 3, 4, 5], size=n_samples, p=[0.28, 0.12, 0.20, 0.08, 0.22, 0.10])
    merchant_risk_code = rng.choice([0, 1, 2, 3], size=n_samples, p=[0.42, 0.28, 0.18, 0.12])
    hour_of_day = rng.integers(0, 24, size=n_samples)

    # Inject realistic fraud scenarios for ~16% of traffic
    is_anomaly_candidate = rng.random(n_samples) < 0.18

    amount = np.where(
        is_anomaly_candidate,
        avg_amount_30d * rng.uniform(2.5, 18.0, size=n_samples),
        avg_amount_30d * rng.uniform(0.2, 2.2, size=n_samples),
    ).clip(5.0, 75000.0)

    is_cross_border = np.where(
        is_anomaly_candidate & (rng.random(n_samples) < 0.72),
        1,
        (rng.random(n_samples) < 0.06).astype(int),
    )

    distance_from_home_km = np.where(
        is_cross_border == 1,
        rng.uniform(800, 12500, size=n_samples),
        np.where(rng.random(n_samples) < 0.15, rng.uniform(50, 900, size=n_samples), rng.uniform(0.2, 45, size=n_samples)),
    )

    tx_count_1h = np.where(
        is_anomaly_candidate & (rng.random(n_samples) < 0.55),
        rng.integers(3, 12, size=n_samples),
        rng.choice([0, 1, 2, 3], size=n_samples, p=[0.58, 0.28, 0.10, 0.04]),
    )

    tx_spend_24h = np.where(
        is_anomaly_candidate,
        daily_limit * rng.uniform(0.35, 1.45, size=n_samples),
        avg_amount_30d * rng.uniform(0.0, 3.0, size=n_samples),
    )

    distinct_countries_24h = np.where(
        is_cross_border == 1,
        np.where(is_anomaly_candidate, rng.integers(2, 5, size=n_samples), rng.choice([1, 2], size=n_samples, p=[0.7, 0.3])),
        1,
    )

    distinct_devices_7d = np.where(
        is_anomaly_candidate & (rng.random(n_samples) < 0.52),
        rng.integers(3, 8, size=n_samples),
        rng.choice([1, 2, 3], size=n_samples, p=[0.74, 0.21, 0.05]),
    )

    prior_flags_30d = np.where(
        (user_risk_segment_code == 2) | (is_anomaly_candidate & (rng.random(n_samples) < 0.42)),
        rng.integers(1, 5, size=n_samples),
        rng.choice([0, 1], size=n_samples, p=[0.92, 0.08]),
    )

    amount_to_avg_ratio = amount / np.maximum(avg_amount_30d, 25.0)
    amount_zscore = (amount - avg_amount_30d) / np.maximum(std_amount_30d, 15.0)
    amount_to_limit_ratio = amount / np.maximum(daily_limit, 100.0)
    balance_utilization_ratio = amount / np.maximum(balance, 1.0)
    tx_spend_24h_to_limit = (tx_spend_24h + amount) / np.maximum(daily_limit, 100.0)

    # Latent fraud risk log-odds combining historical deviation, geo, velocity, channel, and user history
    late_night = ((hour_of_day >= 0) & (hour_of_day <= 5)).astype(float)
    logit = (
        -4.35
        + 0.42 * np.log1p(amount_to_avg_ratio)
        + 0.36 * np.clip(amount_zscore, -1.0, 10.0)
        + 1.65 * np.clip(amount_to_limit_ratio, 0.0, 2.5)
        + 1.25 * np.clip(balance_utilization_ratio, 0.0, 1.5)
        + 0.00024 * distance_from_home_km
        + 1.15 * is_cross_border
        + 0.48 * np.clip(tx_count_1h, 0, 10)
        + 1.10 * np.clip(tx_spend_24h_to_limit - 0.5, 0.0, 2.0)
        + 0.85 * np.maximum(distinct_countries_24h - 1, 0)
        + 0.45 * np.maximum(distinct_devices_7d - 1, 0)
        + 0.72 * prior_flags_30d
        + 0.55 * late_night
        + 0.24 * channel_risk_code
        + 0.44 * merchant_risk_code
        + 0.50 * user_risk_segment_code
        + rng.normal(0, 0.45, size=n_samples)
    )

    probs = 1.0 / (1.0 + np.exp(-logit))
    labels = (probs >= 0.5).astype(int)

    df = pd.DataFrame(
        {
            "amount": np.round(amount, 2),
            "amount_to_avg_ratio": np.round(amount_to_avg_ratio, 4),
            "amount_zscore": np.round(amount_zscore, 4),
            "amount_to_limit_ratio": np.round(amount_to_limit_ratio, 4),
            "balance_utilization_ratio": np.round(balance_utilization_ratio, 4),
            "distance_from_home_km": np.round(distance_from_home_km, 2),
            "is_cross_border": is_cross_border,
            "tx_count_1h": tx_count_1h,
            "tx_spend_24h_to_limit": np.round(tx_spend_24h_to_limit, 4),
            "distinct_countries_24h": distinct_countries_24h,
            "distinct_devices_7d": distinct_devices_7d,
            "prior_flags_30d": prior_flags_30d,
            "hour_of_day": hour_of_day,
            "channel_risk_code": channel_risk_code,
            "merchant_risk_code": merchant_risk_code,
            "user_risk_segment_code": user_risk_segment_code,
            "is_fraud": labels,
        }
    )
    return df


def train_and_save(output_dir: Path | None = None) -> dict:
    if output_dir is None:
        output_dir = Path(__file__).resolve().parent / "artifacts"
    output_dir.mkdir(parents=True, exist_ok=True)

    df = generate_synthetic_dataset()
    X = df[FEATURE_COLUMNS].to_numpy(dtype=np.float32)
    y = df["is_fraud"].to_numpy(dtype=np.int32)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    if HAS_XGBOOST:
        model = XGBClassifier(
            n_estimators=140,
            max_depth=5,
            learning_rate=0.08,
            subsample=0.9,
            colsample_bytree=0.9,
            eval_metric="logloss",
            n_jobs=1,
            random_state=42,
        )
        model_name = "XGBoost Classifier (XGBClassifier)"
        model_version = "xgb-fraud-v1.0"
    else:
        model = RandomForestClassifier(
            n_estimators=120,
            max_depth=12,
            min_samples_leaf=3,
            n_jobs=1,
            random_state=42,
        )
        model_name = "Random Forest Classifier"
        model_version = "rf-fraud-v1.0"

    model.fit(X_train, y_train)

    y_prob = model.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= 0.5).astype(int)

    # Benchmark single-transaction inference latency (target: single-digit milliseconds)
    sample_row = X_test[:1]
    # Warmup
    for _ in range(10):
        model.predict_proba(sample_row)

    latencies_ms = []
    for i in range(100):
        row = X_test[i : i + 1]
        t0 = time.perf_counter()
        model.predict_proba(row)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    importances = model.feature_importances_
    feature_importance_list = sorted(
        [
            {"feature": col, "importance": round(float(imp), 4)}
            for col, imp in zip(FEATURE_COLUMNS, importances)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )

    meta = {
        "model_name": model_name,
        "model_version": model_version,
        "feature_columns": FEATURE_COLUMNS,
        "training_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "fraud_rate_pct": round(float(y.mean() * 100), 2),
        "metrics": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "precision": round(float(precision_score(y_test, y_pred)), 4),
            "recall": round(float(recall_score(y_test, y_pred)), 4),
            "f1_score": round(float(f1_score(y_test, y_pred)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        },
        "latency_benchmark_ms": {
            "mean_ms": round(float(np.mean(latencies_ms)), 3),
            "p95_ms": round(float(np.percentile(latencies_ms, 95)), 3),
            "p99_ms": round(float(np.percentile(latencies_ms, 99)), 3),
        },
        "top_features": feature_importance_list[:10],
    }

    model_path = output_dir / "fraud_model.joblib"
    meta_path = output_dir / "model_meta.json"
    joblib.dump(model, model_path)
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"Saved model to {model_path}")
    print(f"Saved metadata to {meta_path}")
    print(json.dumps(meta["metrics"], indent=2))
    print(f"Single-tx latency: mean={meta['latency_benchmark_ms']['mean_ms']}ms, p95={meta['latency_benchmark_ms']['p95_ms']}ms")
    return meta


if __name__ == "__main__":
    train_and_save()
