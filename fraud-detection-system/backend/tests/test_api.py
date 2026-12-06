"""Integration & unit tests for Flask API, SQL behavioral joins, and ML latency."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import create_app


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_fraud.db"
    app = create_app(
        {
            "TESTING": True,
            "DB_ENGINE": "sqlite",
            "SQLITE_PATH": str(db_file),
        }
    )
    return app.test_client()


def test_health_and_summary(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["model_version"]

    summary = client.get("/api/dashboard/summary")
    assert summary.status_code == 200
    s = summary.get_json()
    assert s["total_transactions"] >= 48
    assert s["flagged_count"] + s["blocked_count"] >= 6


def test_ingest_low_risk_approved(client):
    payload = {
        "account_id": 101,
        "merchant_name": "Whole Foods Market",
        "merchant_category": "GROCERIES",
        "amount": 64.50,
        "channel": "CARD_PRESENT",
        "location_city": "New York",
        "location_country": "US",
        "location_lat": 40.7128,
        "location_lon": -74.0060,
        "hour_of_day": 14,
    }
    res = client.post("/api/transactions/ingest", json=payload)
    assert res.status_code == 201
    body = res.get_json()
    assert body["evaluation"]["status"] == "APPROVED"
    assert body["evaluation"]["fraud_probability"] < 0.45
    assert body["evaluation"]["inference_ms"] < 50.0
    assert body["user_history_snapshot"]["total_tx_30d"] >= 1


def test_ingest_high_risk_creates_fraud_flag(client):
    payload = {
        "account_id": 106,
        "merchant_name": "Offshore Crypto Desk",
        "merchant_category": "CRYPTO_EXCHANGE",
        "amount": 4900.00,
        "channel": "WIRE",
        "location_city": "Lagos",
        "location_country": "NG",
        "location_lat": 6.5244,
        "location_lon": 3.3792,
        "device_fingerprint": "dev-tor-exit-99",
        "hour_of_day": 2,
    }
    res = client.post("/api/transactions/ingest", json=payload)
    assert res.status_code == 201
    body = res.get_json()
    assert body["evaluation"]["status"] in ("FLAGGED", "BLOCKED")
    assert body["evaluation"]["fraud_probability"] >= 0.45
    assert body["transaction"]["flag_id"] is not None
    assert len(body["evaluation"]["trigger_reasons"]) >= 1

    # Verify analyst review workflow on Fraud_Flags
    flag_id = body["transaction"]["flag_id"]
    rev = client.patch(
        f"/api/flags/{flag_id}/review",
        json={"review_status": "CONFIRMED_FRAUD", "reviewer_notes": "Verified unauthorized wire"},
    )
    assert rev.status_code == 200
    assert rev.get_json()["flag"]["review_status"] == "CONFIRMED_FRAUD"


def test_trends_and_user_profile(client):
    trends = client.get("/api/trends?hours=24")
    assert trends.status_code == 200
    assert len(trends.get_json()["trends"]) >= 1

    profile = client.get("/api/users/1/profile")
    assert profile.status_code == 200
    p = profile.get_json()
    assert p["user"]["full_name"] == "Elena Vance"
    assert "avg_amount_30d" in p["behavioral_summary"]


def test_evaluate_transaction_simple_payload(client):
    # Safe local transaction for Account 105 (home: Singapore)
    safe_res = client.post(
        "/api/evaluate-transaction",
        json={"account_id": 105, "amount": 85.00, "location": "Singapore"},
    )
    assert safe_res.status_code == 201
    safe_body = safe_res.get_json()
    assert safe_body["prediction"] == 0
    assert safe_body["verdict"] == "SAFE"
    assert safe_body["is_fraud"] is False
    assert safe_body["transaction"]["is_fraud"] is False
    assert len(safe_body["feature_vector"]) == 16
    assert "avg_amount_30d" in safe_body["user_history_snapshot"]
    assert "last_tx_location" in safe_body["user_history_snapshot"]

    # High-risk cross-border transaction for Account 105 in New York ($35,000 wire)
    fraud_res = client.post(
        "/api/evaluate-transaction",
        json={"account_id": 105, "amount": 35000, "location": "New York", "channel": "WIRE"},
    )
    assert fraud_res.status_code == 201
    fraud_body = fraud_res.get_json()
    assert fraud_body["prediction"] == 1
    assert fraud_body["verdict"] == "FRAUD"
    assert fraud_body["is_fraud"] is True
    assert fraud_body["transaction"]["is_fraud"] is True
    assert fraud_body["transaction"]["location_city"] == "New York"

