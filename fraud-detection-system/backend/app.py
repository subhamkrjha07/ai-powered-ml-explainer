"""Flask REST API for Real-Time Financial Fraud Detection System."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Any

from flask import Flask, jsonify, request
from flask_cors import CORS

from config import Config
from db import FraudDatabase
from ml_service import FraudModelService

SIMULATION_CITIES = [
    ("New York", "US", 40.7128, -74.0060),
    ("San Francisco", "US", 37.7749, -122.4194),
    ("Chicago", "US", 41.8781, -87.6298),
    ("Austin", "US", 30.2672, -97.7431),
    ("Miami", "US", 25.7617, -80.1918),
    ("Berlin", "DE", 52.5200, 13.4050),
    ("London", "GB", 51.5074, -0.1278),
    ("Singapore", "SG", 1.3521, 103.8198),
    ("Lagos", "NG", 6.5244, 3.3792),
    ("Bucharest", "RO", 44.4268, 26.1025),
    ("Moscow", "RU", 55.7558, 37.6173),
    ("Tokyo", "JP", 35.6762, 139.6503),
    ("Sao Paulo", "BR", -23.5505, -46.6333),
]

CITY_GEO_MAP = {city.lower(): (city, country, lat, lon) for city, country, lat, lon in SIMULATION_CITIES}

NORMAL_MERCHANTS = [
    ("Whole Foods Market", "GROCERIES", "CARD_PRESENT"),
    ("Trader Joe's", "GROCERIES", "CARD_PRESENT"),
    ("Delta Air Lines", "TRAVEL", "ONLINE"),
    ("Blue Bottle Coffee", "DINING", "MOBILE_APP"),
    ("AWS Cloud Billing", "UTILITIES", "ACH"),
    ("Apple Store", "ELECTRONICS", "CARD_PRESENT"),
    ("Uber Trip", "TRAVEL", "MOBILE_APP"),
]

HIGH_RISK_MERCHANTS = [
    ("BitVault Global OTC", "CRYPTO_EXCHANGE", "WIRE"),
    ("Apex Offshore Clearing", "WIRE_TRANSFER", "WIRE"),
    ("Royal Spin Casino", "GAMBLING", "ONLINE"),
    ("Chrono Luxury Vault", "JEWELRY", "ONLINE"),
]


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    class RuntimeConfig:
        DB_ENGINE = app.config["DB_ENGINE"]
        MYSQL_HOST = app.config["MYSQL_HOST"]
        MYSQL_PORT = app.config["MYSQL_PORT"]
        MYSQL_USER = app.config["MYSQL_USER"]
        MYSQL_PASSWORD = app.config["MYSQL_PASSWORD"]
        MYSQL_DATABASE = app.config["MYSQL_DATABASE"]
        SQLITE_PATH = app.config["SQLITE_PATH"]
        MODEL_PATH = app.config["MODEL_PATH"]
        MODEL_META_PATH = app.config["MODEL_META_PATH"]
        FLAG_THRESHOLD = app.config["FLAG_THRESHOLD"]
        BLOCK_THRESHOLD = app.config["BLOCK_THRESHOLD"]

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    db = FraudDatabase(RuntimeConfig)
    ml = FraudModelService(
        RuntimeConfig.MODEL_PATH,
        RuntimeConfig.MODEL_META_PATH,
        flag_threshold=RuntimeConfig.FLAG_THRESHOLD,
        block_threshold=RuntimeConfig.BLOCK_THRESHOLD,
    )

    app.extensions["fraud_db"] = db
    app.extensions["fraud_ml"] = ml

    @app.get("/api/health")
    def health() -> Any:
        return jsonify(
            {
                "status": "ok",
                "db_engine": db.engine,
                "model_version": ml.meta.get("model_version"),
                "model_name": ml.meta.get("model_name"),
            }
        )

    @app.get("/api/dashboard/summary")
    def dashboard_summary() -> Any:
        return jsonify(db.get_dashboard_summary())

    @app.get("/api/transactions")
    def list_transactions() -> Any:
        limit = min(max(int(request.args.get("limit", 50)), 1), 250)
        status_filter = request.args.get("status", "ALL")
        search = request.args.get("q", "")
        return jsonify(
            {
                "transactions": db.get_live_feed(
                    limit=limit, status_filter=status_filter, search=search
                )
            }
        )

    def _resolve_geo(payload: dict[str, Any], user_history: dict[str, Any]) -> tuple[str, str, float, float]:
        raw_loc = str(payload.get("location") or payload.get("location_city") or "").strip()
        if raw_loc:
            city_part = raw_loc.split(",")[0].strip().lower()
            if city_part in CITY_GEO_MAP and "location_lat" not in payload:
                return CITY_GEO_MAP[city_part]
        city = str(payload.get("location_city") or raw_loc or user_history["home_city"])
        country = str(payload.get("location_country") or user_history["home_country"]).upper()
        lat = float(payload.get("location_lat", user_history["home_lat"]))
        lon = float(payload.get("location_lon", user_history["home_lon"]))
        return city, country, lat, lon

    def _evaluate_and_persist(payload: dict[str, Any], require_merchant: bool) -> tuple[Any, int]:
        required = ("account_id", "amount", "merchant_name") if require_merchant else ("account_id", "amount")
        missing = [k for k in required if k not in payload or payload[k] in (None, "")]
        if missing:
            return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

        try:
            account_id = int(payload["account_id"])
            amount = float(payload["amount"])
        except (TypeError, ValueError):
            return jsonify({"error": "account_id must be integer and amount must be numeric"}), 400

        if amount <= 0:
            return jsonify({"error": "amount must be greater than 0"}), 400

        # Step 1: Query MySQL/relational DB via multi-table JOIN for avg amount & last location
        user_history = db.get_user_activity_features(account_id)
        if not user_history:
            return jsonify({"error": f"Account {account_id} not found"}), 404

        loc_city, loc_country, loc_lat, loc_lon = _resolve_geo(payload, user_history)
        tx_data = {
            "transaction_ref": payload.get("transaction_ref")
            or f"TXN-{uuid.uuid4().hex[:10].upper()}",
            "account_id": account_id,
            "merchant_name": str(payload.get("merchant_name") or "Direct Transfer")[:140],
            "merchant_category": str(payload.get("merchant_category") or "WIRE_TRANSFER").upper(),
            "amount": amount,
            "currency": str(payload.get("currency") or "USD").upper(),
            "channel": str(payload.get("channel") or "ONLINE").upper(),
            "location_city": loc_city,
            "location_country": loc_country,
            "location_lat": loc_lat,
            "location_lon": loc_lon,
            "device_fingerprint": str(
                payload.get("device_fingerprint") or f"dev-{user_history['user_id']}-primary"
            ),
            "ip_address": str(payload.get("ip_address") or "198.51.100.42"),
            "hour_of_day": payload.get("hour_of_day"),
        }

        # Step 2: Combine React input + MySQL history into feature array and score with loaded XGBoost model
        evaluation = ml.score_transaction(tx_data, user_history)

        # Step 3: Insert into Transactions (marking is_fraud) and Fraud_Flags if flagged/blocked
        saved = db.record_evaluated_transaction(
            tx_data, int(user_history["user_id"]), evaluation
        )

        return (
            jsonify(
                {
                    "prediction": evaluation["prediction"],
                    "verdict": evaluation["verdict"],
                    "is_fraud": evaluation["is_fraud"],
                    "fraud_probability": evaluation["fraud_probability"],
                    "status": evaluation["status"],
                    "inference_ms": evaluation["inference_ms"],
                    "trigger_reasons": evaluation["trigger_reasons"],
                    "feature_vector": evaluation["feature_vector"],
                    "transaction": saved,
                    "evaluation": evaluation,
                    "user_history_snapshot": {
                        "total_tx_30d": user_history["total_tx_30d"],
                        "avg_amount_30d": user_history["avg_amount_30d"],
                        "last_tx_location": user_history["last_tx_location"],
                        "last_tx_at": user_history["last_tx_at"],
                        "tx_count_1h": user_history["tx_count_1h"],
                        "tx_spend_24h": user_history["tx_spend_24h"],
                        "prior_flags_30d": user_history["prior_flags_30d"],
                    },
                }
            ),
            201,
        )

    @app.post("/api/evaluate-transaction")
    def evaluate_transaction() -> Any:
        payload = request.get_json(silent=True) or {}
        return _evaluate_and_persist(payload, require_merchant=False)

    @app.post("/api/transactions/ingest")
    def ingest_transaction() -> Any:
        payload = request.get_json(silent=True) or {}
        return _evaluate_and_persist(payload, require_merchant=True)

    @app.post("/api/transactions/simulate")
    def simulate_transaction() -> Any:
        body = request.get_json(silent=True) or {}
        scenario = str(body.get("scenario", "random")).lower()
        accounts = db.get_accounts_with_users()
        if not accounts:
            return jsonify({"error": "No accounts available for simulation"}), 500

        requested_acc_id = body.get("account_id")
        if requested_acc_id:
            acc = next((a for a in accounts if a["account_id"] == int(requested_acc_id)), accounts[0])
        else:
            acc = random.choice(accounts)

        if scenario == "random":
            scenario = random.choices(
                ["normal", "geo_anomaly", "wire_drain", "velocity_burst"],
                weights=[0.62, 0.14, 0.14, 0.10],
                k=1,
            )[0]

        user_history = db.get_user_activity_features(int(acc["account_id"]))
        assert user_history is not None
        avg_30d = max(float(user_history.get("avg_amount_30d") or 180.0), 120.0)

        if scenario == "normal":
            m_name, m_cat, channel = random.choice(NORMAL_MERCHANTS)
            amount = round(random.uniform(avg_30d * 0.25, avg_30d * 1.45), 2)
            city, country = acc["home_city"], acc["home_country"]
            lat, lon = acc["home_lat"], acc["home_lon"]
            device = f"dev-{acc['user_id']}-primary"
            hour = 14
        elif scenario == "geo_anomaly":
            m_name, m_cat, channel = random.choice(HIGH_RISK_MERCHANTS)
            foreign = [c for c in SIMULATION_CITIES if c[1] != acc["home_country"]]
            city, country, lat, lon = random.choice(foreign)
            amount = round(min(acc["daily_limit"] * 0.72, avg_30d * random.uniform(5.5, 11.0)), 2)
            device = f"dev-unrecognized-{random.randint(100, 999)}"
            hour = 3
        elif scenario == "wire_drain":
            m_name, m_cat, channel = ("BitVault Global OTC", "CRYPTO_EXCHANGE", "WIRE")
            foreign = [c for c in SIMULATION_CITIES if c[1] != acc["home_country"]]
            city, country, lat, lon = random.choice(foreign)
            amount = round(max(acc["daily_limit"] * 0.88, 6500.0), 2)
            device = f"dev-tor-exit-{random.randint(10, 99)}"
            hour = 2
        else:  # velocity_burst
            m_name, m_cat, channel = ("Global Electronics Hub", "ELECTRONICS", "ONLINE")
            city, country, lat, lon = acc["home_city"], acc["home_country"], acc["home_lat"], acc["home_lon"]
            amount = round(avg_30d * random.uniform(4.2, 8.0), 2)
            device = f"dev-emu-{random.randint(100, 999)}"
            hour = datetime.now(timezone.utc).hour

        tx_data = {
            "transaction_ref": f"TXN-{uuid.uuid4().hex[:10].upper()}",
            "account_id": int(acc["account_id"]),
            "merchant_name": m_name,
            "merchant_category": m_cat,
            "amount": amount,
            "currency": "USD",
            "channel": channel,
            "location_city": city,
            "location_country": country,
            "location_lat": lat,
            "location_lon": lon,
            "device_fingerprint": device,
            "ip_address": f"198.51.100.{random.randint(10, 240)}",
            "hour_of_day": hour,
        }
        evaluation = ml.score_transaction(tx_data, user_history)
        saved = db.record_evaluated_transaction(tx_data, int(acc["user_id"]), evaluation)

        return (
            jsonify(
                {
                    "scenario": scenario,
                    "transaction": saved,
                    "evaluation": evaluation,
                    "user_history_snapshot": {
                        "total_tx_30d": user_history["total_tx_30d"],
                        "avg_amount_30d": user_history["avg_amount_30d"],
                        "tx_count_1h": user_history["tx_count_1h"],
                        "tx_spend_24h": user_history["tx_spend_24h"],
                        "prior_flags_30d": user_history["prior_flags_30d"],
                    },
                }
            ),
            201,
        )

    @app.get("/api/trends")
    def fraud_trends() -> Any:
        hours = min(max(int(request.args.get("hours", 24)), 1), 168)
        return jsonify({"trends": db.get_fraud_trends(hours=hours)})

    @app.get("/api/accounts")
    def list_accounts() -> Any:
        return jsonify({"accounts": db.get_accounts_with_users()})

    @app.get("/api/users/<int:user_id>/profile")
    def user_profile(user_id: int) -> Any:
        profile = db.get_user_profile(user_id)
        if not profile:
            return jsonify({"error": f"User {user_id} not found"}), 404
        return jsonify(profile)

    @app.patch("/api/flags/<int:flag_id>/review")
    def review_flag(flag_id: int) -> Any:
        body = request.get_json(silent=True) or {}
        review_status = str(body.get("review_status", "")).upper()
        if review_status not in ("OPEN", "CONFIRMED_FRAUD", "FALSE_POSITIVE"):
            return (
                jsonify(
                    {
                        "error": "review_status must be OPEN, CONFIRMED_FRAUD, or FALSE_POSITIVE"
                    }
                ),
                400,
            )
        notes = str(body.get("reviewer_notes", ""))[:500]
        updated = db.review_fraud_flag(flag_id, review_status, notes)
        if not updated:
            return jsonify({"error": f"Flag {flag_id} not found"}), 404
        return jsonify({"flag": updated})

    @app.get("/api/model/info")
    def model_info() -> Any:
        return jsonify(ml.meta)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5000, debug=False)
