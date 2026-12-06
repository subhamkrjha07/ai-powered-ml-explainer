"""Application configuration for the Fraud Detection Flask backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent


class Config:
    DB_ENGINE = os.getenv("DB_ENGINE", "auto").lower()  # 'auto', 'mysql', 'sqlite'
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "fraud_admin")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "fraud_secret")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "fraud_detection")

    SQLITE_PATH = os.getenv("SQLITE_PATH", str(BASE_DIR / "fraud_detection.db"))

    MODEL_PATH = os.getenv(
        "MODEL_PATH",
        str(PROJECT_ROOT / "ml" / "artifacts" / "fraud_model.joblib"),
    )
    MODEL_META_PATH = os.getenv(
        "MODEL_META_PATH",
        str(PROJECT_ROOT / "ml" / "artifacts" / "model_meta.json"),
    )

    FLAG_THRESHOLD = float(os.getenv("FLAG_THRESHOLD", "0.45"))
    BLOCK_THRESHOLD = float(os.getenv("BLOCK_THRESHOLD", "0.78"))
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*")
