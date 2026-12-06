"""In-memory ML inference service for sub-millisecond/millisecond fraud scoring."""

from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np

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

CHANNEL_RISK_MAP = {
    "CARD_PRESENT": 0,
    "ACH": 1,
    "MOBILE_APP": 2,
    "ATM": 3,
    "ONLINE": 4,
    "WIRE": 5,
}

MERCHANT_RISK_MAP = {
    "GROCERIES": 0,
    "UTILITIES": 0,
    "DINING": 0,
    "HEALTHCARE": 0,
    "RETAIL": 1,
    "TRAVEL": 1,
    "SUBSCRIPTION": 1,
    "ELECTRONICS": 2,
    "JEWELRY": 2,
    "LUXURY": 2,
    "CRYPTO_EXCHANGE": 3,
    "WIRE_TRANSFER": 3,
    "GAMBLING": 3,
}

USER_RISK_MAP = {
    "LOW": 0,
    "MEDIUM": 1,
    "HIGH": 2,
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


class FraudModelService:
    """Loads the trained XGBoost / Random Forest model once and scores transactions in ms."""

    def __init__(
        self,
        model_path: str | Path,
        meta_path: str | Path,
        flag_threshold: float = 0.45,
        block_threshold: float = 0.78,
    ) -> None:
        self.model_path = Path(model_path)
        self.meta_path = Path(meta_path)
        self.flag_threshold = flag_threshold
        self.block_threshold = block_threshold

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Trained model artifact not found at {self.model_path}. Run ml/train_model.py first."
            )

        self.model = joblib.load(self.model_path)
        if self.meta_path.exists():
            self.meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        else:
            self.meta = {
                "model_name": type(self.model).__name__,
                "model_version": "fraud-v1.0",
                "feature_columns": FEATURE_COLUMNS,
            }

        # Warm up prediction pipeline so live API requests achieve minimal latency
        warmup_vec = np.zeros((1, len(FEATURE_COLUMNS)), dtype=np.float32)
        self.model.predict_proba(warmup_vec)

    def build_features(
        self, tx: dict[str, Any], user_history: dict[str, Any]
    ) -> tuple[np.ndarray, dict[str, float]]:
        amount = float(tx["amount"])
        avg_30d = float(user_history.get("avg_amount_30d") or 0.0)
        std_30d = float(user_history.get("std_amount_30d") or 0.0)
        daily_limit = float(user_history.get("daily_limit") or 10000.0)
        balance = float(user_history.get("balance") or 1000.0)
        tx_spend_24h = float(user_history.get("tx_spend_24h") or 0.0)

        baseline_avg = max(avg_30d, 25.0)
        baseline_std = max(std_30d, 15.0)

        amount_to_avg_ratio = amount / baseline_avg
        amount_zscore = (amount - avg_30d) / baseline_std if avg_30d > 0 else amount / 100.0
        amount_to_limit_ratio = amount / max(daily_limit, 100.0)
        balance_utilization_ratio = amount / max(balance, 1.0)
        tx_spend_24h_to_limit = (tx_spend_24h + amount) / max(daily_limit, 100.0)

        home_lat = float(user_history.get("home_lat") or 0.0)
        home_lon = float(user_history.get("home_lon") or 0.0)
        tx_lat = float(tx.get("location_lat", home_lat))
        tx_lon = float(tx.get("location_lon", home_lon))
        distance_km = haversine_km(home_lat, home_lon, tx_lat, tx_lon)

        home_country = str(user_history.get("home_country") or "US").upper()
        tx_country = str(tx.get("location_country") or home_country).upper()
        is_cross_border = 1 if tx_country != home_country else 0

        tx_count_1h = int(user_history.get("tx_count_1h") or 0)
        distinct_countries_24h = max(
            int(user_history.get("distinct_countries_24h") or 0),
            2 if is_cross_border else 1,
        )
        distinct_devices_7d = max(int(user_history.get("distinct_devices_7d") or 1), 1)
        prior_flags_30d = int(user_history.get("prior_flags_30d") or 0)

        hour_of_day = tx.get("hour_of_day")
        if hour_of_day is None:
            hour_of_day = datetime.now(timezone.utc).hour

        channel_code = CHANNEL_RISK_MAP.get(str(tx.get("channel", "ONLINE")).upper(), 4)
        merchant_code = MERCHANT_RISK_MAP.get(
            str(tx.get("merchant_category", "RETAIL")).upper(), 1
        )
        user_risk_code = USER_RISK_MAP.get(
            str(user_history.get("risk_segment", "LOW")).upper(), 0
        )

        feature_dict = {
            "amount": round(amount, 2),
            "amount_to_avg_ratio": round(amount_to_avg_ratio, 4),
            "amount_zscore": round(amount_zscore, 4),
            "amount_to_limit_ratio": round(amount_to_limit_ratio, 4),
            "balance_utilization_ratio": round(balance_utilization_ratio, 4),
            "distance_from_home_km": round(distance_km, 2),
            "is_cross_border": int(is_cross_border),
            "tx_count_1h": int(tx_count_1h),
            "tx_spend_24h_to_limit": round(tx_spend_24h_to_limit, 4),
            "distinct_countries_24h": int(distinct_countries_24h),
            "distinct_devices_7d": int(distinct_devices_7d),
            "prior_flags_30d": int(prior_flags_30d),
            "hour_of_day": int(hour_of_day),
            "channel_risk_code": int(channel_code),
            "merchant_risk_code": int(merchant_code),
            "user_risk_segment_code": int(user_risk_code),
        }

        vector = np.array(
            [[feature_dict[col] for col in FEATURE_COLUMNS]], dtype=np.float32
        )
        return vector, feature_dict

    def score_transaction(
        self, tx: dict[str, Any], user_history: dict[str, Any]
    ) -> dict[str, Any]:
        """Compute fraud probability score, decision, explainable reasons, and ms latency."""
        vector, features = self.build_features(tx, user_history)

        t0 = time.perf_counter()
        fraud_prob = float(self.model.predict_proba(vector)[0, 1])
        inference_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        if fraud_prob >= self.block_threshold:
            status = "BLOCKED"
        elif fraud_prob >= self.flag_threshold:
            status = "FLAGGED"
        else:
            status = "APPROVED"

        prediction = 1 if status in ("FLAGGED", "BLOCKED") else 0
        verdict = "FRAUD" if prediction == 1 else "SAFE"
        reasons = self._explain_risk(tx, user_history, features, fraud_prob)

        return {
            "prediction": prediction,
            "verdict": verdict,
            "is_fraud": bool(prediction == 1),
            "fraud_probability": round(fraud_prob, 4),
            "status": status,
            "inference_ms": inference_ms,
            "model_version": self.meta.get("model_version", "xgb-fraud-v1.0"),
            "trigger_reasons": reasons,
            "features": features,
            "feature_vector": [round(float(v), 4) for v in vector[0].tolist()],
        }

    @staticmethod
    def _explain_risk(
        tx: dict[str, Any],
        user_history: dict[str, Any],
        features: dict[str, float],
        fraud_prob: float,
    ) -> list[str]:
        reasons: list[str] = []
        avg_30d = float(user_history.get("avg_amount_30d") or 0.0)

        if avg_30d > 0 and features["amount_to_avg_ratio"] >= 3.0:
            reasons.append(
                f"Amount ${features['amount']:,.2f} is {features['amount_to_avg_ratio']:.1f}x above 30d avg (${avg_30d:,.2f})"
            )
        if features["amount_to_limit_ratio"] >= 0.65:
            reasons.append(
                f"Utilizes {features['amount_to_limit_ratio'] * 100:.0f}% of daily account limit"
            )
        if features["is_cross_border"] == 1:
            reasons.append(
                f"Cross-border activity ({user_history.get('home_country')} -> {tx.get('location_country')}, {features['distance_from_home_km']:,.0f} km)"
            )
        elif features["distance_from_home_km"] >= 300:
            reasons.append(
                f"Unusual geo-distance: {features['distance_from_home_km']:,.0f} km from home city"
            )
        if features["tx_count_1h"] >= 3:
            reasons.append(
                f"High 1-hour velocity ({int(features['tx_count_1h'])} recent transactions)"
            )
        if features["tx_spend_24h_to_limit"] >= 0.85:
            reasons.append(
                f"24h cumulative spend reaches {features['tx_spend_24h_to_limit'] * 100:.0f}% of daily limit"
            )
        if features["prior_flags_30d"] >= 1:
            reasons.append(
                f"Account has {int(features['prior_flags_30d'])} prior fraud flag(s) in 30d"
            )
        if features["merchant_risk_code"] >= 3 or features["channel_risk_code"] >= 5:
            reasons.append(
                f"High-risk rail/category ({tx.get('channel')} / {tx.get('merchant_category')})"
            )
        if features["distinct_devices_7d"] >= 3:
            reasons.append(
                f"Multiple devices detected ({int(features['distinct_devices_7d'])} in 7d)"
            )

        if not reasons and fraud_prob >= 0.45:
            reasons.append("Combined behavioral anomaly detected by ML ensemble")

        return reasons
