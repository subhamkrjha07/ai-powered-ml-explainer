"""Relational database repository for Users, Accounts, Transactions, and Fraud_Flags.

Supports MySQL (via PyMySQL) in production/Docker and SQLite as a zero-config
relational fallback while preserving the exact same 4-table schema and multi-table
SQL JOIN aggregation queries.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import pymysql
from pymysql.cursors import DictCursor

SQLITE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS Users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT,
    home_city TEXT NOT NULL,
    home_country TEXT NOT NULL,
    home_lat REAL NOT NULL,
    home_lon REAL NOT NULL,
    kyc_tier TEXT NOT NULL DEFAULT 'STANDARD',
    risk_segment TEXT NOT NULL DEFAULT 'LOW',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Accounts (
    account_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
    account_number TEXT NOT NULL UNIQUE,
    account_type TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    balance REAL NOT NULL DEFAULT 0.00,
    daily_limit REAL NOT NULL DEFAULT 10000.00,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    opened_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_ref TEXT NOT NULL UNIQUE,
    account_id INTEGER NOT NULL REFERENCES Accounts(account_id) ON DELETE CASCADE,
    merchant_name TEXT NOT NULL,
    merchant_category TEXT NOT NULL,
    amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    channel TEXT NOT NULL,
    location_city TEXT NOT NULL,
    location_country TEXT NOT NULL,
    location_lat REAL NOT NULL,
    location_lon REAL NOT NULL,
    device_fingerprint TEXT NOT NULL,
    ip_address TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'APPROVED',
    is_fraud INTEGER NOT NULL DEFAULT 0,
    fraud_probability REAL NOT NULL DEFAULT 0.0,
    inference_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS Fraud_Flags (
    flag_id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES Transactions(transaction_id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
    risk_score REAL NOT NULL,
    decision TEXT NOT NULL,
    trigger_reasons TEXT NOT NULL,
    model_version TEXT NOT NULL,
    review_status TEXT NOT NULL DEFAULT 'OPEN',
    reviewer_notes TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_accounts_user ON Accounts(user_id, status);
CREATE INDEX IF NOT EXISTS idx_tx_account_created ON Transactions(account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tx_status_created ON Transactions(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_flags_review ON Fraud_Flags(review_status, created_at DESC);
"""

SEED_USERS = [
    (1, "Elena Vance", "elena.vance@horizonbank.io", "+1-212-555-0141", "New York", "US", 40.712776, -74.005974, "VIP", "LOW"),
    (2, "Marcus Thorne", "marcus.thorne@horizonbank.io", "+1-415-555-0192", "San Francisco", "US", 37.774929, -122.419416, "ENHANCED", "LOW"),
    (3, "Priya Nair", "priya.nair@horizonbank.io", "+44-20-7946-0911", "London", "GB", 51.507351, -0.127758, "ENHANCED", "MEDIUM"),
    (4, "Lucas Meyer", "lucas.meyer@horizonbank.io", "+49-30-5550-2211", "Berlin", "DE", 52.520008, 13.404954, "STANDARD", "LOW"),
    (5, "Sophia Chen", "sophia.chen@horizonbank.io", "+65-6789-4321", "Singapore", "SG", 1.352083, 103.819836, "VIP", "LOW"),
    (6, "Devon Brooks", "devon.brooks@horizonbank.io", "+1-312-555-0174", "Chicago", "US", 41.878113, -87.629799, "STANDARD", "HIGH"),
    (7, "Amara Okafor", "amara.okafor@horizonbank.io", "+1-512-555-0166", "Austin", "US", 30.267153, -97.743057, "ENHANCED", "MEDIUM"),
    (8, "Kenji Takahashi", "kenji.takahashi@horizonbank.io", "+81-3-5550-0199", "Tokyo", "JP", 35.676192, 139.650311, "VIP", "LOW"),
]

SEED_ACCOUNTS = [
    (101, 1, "US-CHK-884102", "CHECKING", "USD", 84520.50, 25000.00, "ACTIVE"),
    (102, 2, "US-CRD-449201", "CREDIT", "USD", 19400.00, 15000.00, "ACTIVE"),
    (103, 3, "GB-BUS-773019", "BUSINESS", "USD", 142800.00, 50000.00, "ACTIVE"),
    (104, 4, "DE-CHK-331904", "CHECKING", "USD", 23150.75, 10000.00, "ACTIVE"),
    (105, 5, "SG-SAV-991205", "SAVINGS", "USD", 310400.00, 40000.00, "ACTIVE"),
    (106, 6, "US-CHK-662018", "CHECKING", "USD", 6240.00, 5000.00, "ACTIVE"),
    (107, 7, "US-CRD-550192", "CREDIT", "USD", 11850.00, 12000.00, "ACTIVE"),
    (108, 8, "JP-BUS-220481", "BUSINESS", "USD", 195000.00, 60000.00, "ACTIVE"),
]


def _utc_str(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


class FraudDatabase:
    """Unified relational repository supporting MySQL and SQLite."""

    def __init__(self, config: Any) -> None:
        self.config = config
        self.engine = self._resolve_engine()
        self.init_schema_and_seed()

    def _resolve_engine(self) -> str:
        requested = getattr(self.config, "DB_ENGINE", "auto")
        if requested == "sqlite":
            return "sqlite"

        try:
            conn = pymysql.connect(
                host=self.config.MYSQL_HOST,
                port=self.config.MYSQL_PORT,
                user=self.config.MYSQL_USER,
                password=self.config.MYSQL_PASSWORD,
                database=self.config.MYSQL_DATABASE,
                connect_timeout=2,
            )
            conn.close()
            return "mysql"
        except Exception:
            if requested == "mysql":
                raise
            return "sqlite"

    @contextmanager
    def connection(self) -> Iterator[Any]:
        if self.engine == "mysql":
            conn = pymysql.connect(
                host=self.config.MYSQL_HOST,
                port=self.config.MYSQL_PORT,
                user=self.config.MYSQL_USER,
                password=self.config.MYSQL_PASSWORD,
                database=self.config.MYSQL_DATABASE,
                cursorclass=DictCursor,
                autocommit=False,
            )
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            Path(self.config.SQLITE_PATH).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.config.SQLITE_PATH)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    @property
    def ph(self) -> str:
        return "%s" if self.engine == "mysql" else "?"

    def _fetchall(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        if self.engine == "mysql":
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return list(cur.fetchall())
        cur = conn.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]

    def _fetchone(self, conn: Any, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        if self.engine == "mysql":
            with conn.cursor() as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                return dict(row) if row else None
        cur = conn.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def init_schema_and_seed(self) -> None:
        if self.engine == "sqlite":
            with self.connection() as conn:
                conn.executescript(SQLITE_SCHEMA_SQL)
                cols = {r["name"] for r in self._fetchall(conn, "PRAGMA table_info(Transactions)")}
                if "is_fraud" not in cols:
                    conn.execute("ALTER TABLE Transactions ADD COLUMN is_fraud INTEGER NOT NULL DEFAULT 0;")
                    conn.execute("UPDATE Transactions SET is_fraud = CASE WHEN status IN ('FLAGGED','BLOCKED') THEN 1 ELSE 0 END;")
        else:
            schema_file = Path(__file__).resolve().parent.parent / "database" / "schema.sql"
            if schema_file.exists():
                raw = schema_file.read_text(encoding="utf-8")
                statements = [
                    s.strip()
                    for s in raw.split(";")
                    if s.strip()
                    and not s.strip().upper().startswith("CREATE DATABASE")
                    and not s.strip().upper().startswith("USE ")
                ]
                with self.connection() as conn:
                    with conn.cursor() as cur:
                        for stmt in statements:
                            cur.execute(stmt)

        with self.connection() as conn:
            count_row = self._fetchone(conn, "SELECT COUNT(*) AS cnt FROM Users")
            if count_row and int(count_row["cnt"]) > 0:
                return
            self._seed_initial_data(conn)

    def _seed_initial_data(self, conn: Any) -> None:
        p = self.ph
        user_sql = (
            f"INSERT INTO Users (user_id, full_name, email, phone, home_city, home_country, "
            f"home_lat, home_lon, kyc_tier, risk_segment) VALUES ({','.join([p]*10)})"
        )
        acc_sql = (
            f"INSERT INTO Accounts (account_id, user_id, account_number, account_type, currency, "
            f"balance, daily_limit, status) VALUES ({','.join([p]*8)})"
        )

        if self.engine == "mysql":
            with conn.cursor() as cur:
                cur.executemany(user_sql, SEED_USERS)
                cur.executemany(acc_sql, SEED_ACCOUNTS)
        else:
            conn.executemany(user_sql, SEED_USERS)
            conn.executemany(acc_sql, SEED_ACCOUNTS)

        # Seed 48 realistic transactions over the past 24 hours for rich initial trends & baselines
        rng = random.Random(2026)
        now = datetime.now(timezone.utc)
        normal_merchants = [
            ("Whole Foods Market", "GROCERIES", "CARD_PRESENT", 45, 220),
            ("AWS Cloud Services", "UTILITIES", "ACH", 120, 950),
            ("Delta Air Lines", "TRAVEL", "ONLINE", 280, 1450),
            ("Blue Bottle Coffee", "DINING", "MOBILE_APP", 8, 42),
            ("Apple Store", "ELECTRONICS", "CARD_PRESENT", 199, 1899),
            ("Uber Technologies", "TRAVEL", "MOBILE_APP", 18, 85),
            ("Equinox Fitness", "SUBSCRIPTION", "ACH", 180, 320),
            ("Nobu Dining", "DINING", "CARD_PRESENT", 95, 420),
        ]
        suspicious_scenarios = [
            (
                106,
                "BitVault Global OTC",
                "CRYPTO_EXCHANGE",
                "WIRE",
                4650.00,
                "Lagos",
                "NG",
                6.5244,
                3.3792,
                "BLOCKED",
                0.934,
                ["Amount $4,650.00 is 14.2x above 30d avg", "Cross-border activity (US -> NG, 9,850 km)", "High-risk rail/category (WIRE / CRYPTO_EXCHANGE)"],
            ),
            (
                102,
                "Apex Luxury Watches",
                "JEWELRY",
                "ONLINE",
                9400.00,
                "Moscow",
                "RU",
                55.7558,
                37.6173,
                "BLOCKED",
                0.892,
                ["Amount $9,400.00 is 11.8x above 30d avg", "Cross-border activity (US -> RU, 9,470 km)", "Utilizes 63% of daily account limit"],
            ),
            (
                103,
                "Nordic Freight Clearing",
                "WIRE_TRANSFER",
                "WIRE",
                18500.00,
                "Bucharest",
                "RO",
                44.4268,
                26.1025,
                "FLAGGED",
                0.674,
                ["Cross-border activity (GB -> RO, 2,090 km)", "High-risk rail/category (WIRE / WIRE_TRANSFER)"],
            ),
            (
                104,
                "Royal Spin Casino",
                "GAMBLING",
                "ONLINE",
                3100.00,
                "Tallinn",
                "EE",
                59.4370,
                24.7536,
                "FLAGGED",
                0.618,
                ["Cross-border activity (DE -> EE, 1,040 km)", "High-risk rail/category (ONLINE / GAMBLING)"],
            ),
            (
                107,
                "Global Electronics Hub",
                "ELECTRONICS",
                "ONLINE",
                5800.00,
                "Miami",
                "US",
                25.7617,
                -80.1918,
                "FLAGGED",
                0.542,
                ["Amount $5,800.00 is 7.5x above 30d avg", "Unusual geo-distance: 1,785 km from home city"],
            ),
            (
                101,
                "Sovereign Crypto Desk",
                "CRYPTO_EXCHANGE",
                "WIRE",
                21500.00,
                "Singapore",
                "SG",
                1.3521,
                103.8198,
                "BLOCKED",
                0.915,
                ["Utilizes 86% of daily account limit", "Cross-border activity (US -> SG, 15,340 km)", "High-risk rail/category (WIRE / CRYPTO_EXCHANGE)"],
            ),
        ]

        user_by_acc = {acc[0]: acc[1] for acc in SEED_ACCOUNTS}
        user_geo = {u[0]: (u[4], u[5], u[6], u[7]) for u in SEED_USERS}

        tx_insert_sql = (
            f"INSERT INTO Transactions (transaction_ref, account_id, merchant_name, merchant_category, "
            f"amount, currency, channel, location_city, location_country, location_lat, location_lon, "
            f"device_fingerprint, ip_address, status, is_fraud, fraud_probability, inference_ms, created_at) "
            f"VALUES ({','.join([p]*18)})"
        )
        flag_insert_sql = (
            f"INSERT INTO Fraud_Flags (transaction_id, user_id, risk_score, decision, trigger_reasons, "
            f"model_version, review_status, created_at) VALUES ({','.join([p]*8)})"
        )

        # Insert 42 normal historical transactions spread across last 24h
        for i in range(42):
            acc = rng.choice(SEED_ACCOUNTS)
            acc_id, user_id = acc[0], acc[1]
            city, country, lat, lon = user_geo[user_id]
            m_name, m_cat, channel, low, high = rng.choice(normal_merchants)
            amount = round(rng.uniform(low, high), 2)
            created_dt = now - timedelta(minutes=rng.randint(25, 1400))
            prob = round(rng.uniform(0.015, 0.19), 4)
            inf_ms = round(rng.uniform(0.85, 2.45), 3)
            tx_ref = f"TXN-{created_dt.strftime('%H%M')}-{uuid.uuid4().hex[:8].upper()}"
            vals = (
                tx_ref,
                acc_id,
                m_name,
                m_cat,
                amount,
                "USD",
                channel,
                city,
                country,
                round(lat + rng.uniform(-0.04, 0.04), 6),
                round(lon + rng.uniform(-0.04, 0.04), 6),
                f"dev-{user_id}-primary",
                f"198.51.100.{10 + user_id}",
                "APPROVED",
                0,
                prob,
                inf_ms,
                _utc_str(created_dt),
            )
            self._execute_insert(conn, tx_insert_sql, vals)

        # Insert 6 flagged/blocked historical incidents across last 18h
        for idx, (acc_id, m_name, m_cat, channel, amount, city, country, lat, lon, status, prob, reasons) in enumerate(suspicious_scenarios):
            created_dt = now - timedelta(minutes=40 + idx * 145)
            tx_ref = f"TXN-ALRT-{uuid.uuid4().hex[:8].upper()}"
            inf_ms = round(rng.uniform(0.95, 2.75), 3)
            tx_id = self._execute_insert(
                conn,
                tx_insert_sql,
                (
                    tx_ref,
                    acc_id,
                    m_name,
                    m_cat,
                    amount,
                    "USD",
                    channel,
                    city,
                    country,
                    lat,
                    lon,
                    f"dev-unknown-{idx+90}",
                    f"185.220.101.{20 + idx}",
                    status,
                    1 if status in ("FLAGGED", "BLOCKED") else 0,
                    prob,
                    inf_ms,
                    _utc_str(created_dt),
                ),
            )
            self._execute_insert(
                conn,
                flag_insert_sql,
                (
                    tx_id,
                    user_by_acc[acc_id],
                    prob,
                    status,
                    json.dumps(reasons),
                    "xgb-fraud-v1.0",
                    "OPEN" if idx < 4 else "CONFIRMED_FRAUD",
                    _utc_str(created_dt),
                ),
            )

    def _execute_insert(self, conn: Any, sql: str, params: tuple[Any, ...]) -> int:
        if self.engine == "mysql":
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return int(cur.lastrowid)
        cur = conn.execute(sql, params)
        return int(cur.lastrowid)

    def get_user_activity_features(self, account_id: int) -> dict[str, Any] | None:
        """Execute a multi-table SQL JOIN across Users, Accounts, Transactions, and Fraud_Flags
        to aggregate a user's historical spending behavior before ML inference.
        """
        now = datetime.now(timezone.utc)
        cutoff_30d = _utc_str(now - timedelta(days=30))
        cutoff_7d = _utc_str(now - timedelta(days=7))
        cutoff_24h = _utc_str(now - timedelta(hours=24))
        cutoff_1h = _utc_str(now - timedelta(hours=1))
        p = self.ph

        sql = f"""
        SELECT
            u.user_id,
            u.full_name,
            u.email,
            u.home_city,
            u.home_country,
            u.home_lat,
            u.home_lon,
            u.kyc_tier,
            u.risk_segment,
            a.account_id,
            a.account_number,
            a.account_type,
            a.balance,
            a.daily_limit,
            a.status AS account_status,
            COALESCE(COUNT(t.transaction_id), 0) AS total_tx_30d,
            COALESCE(AVG(t.amount), 0) AS avg_amount_30d,
            COALESCE(AVG(t.amount * t.amount), 0) AS avg_amount_sq_30d,
            COALESCE(MAX(t.amount), 0) AS max_amount_30d,
            COALESCE(SUM(CASE WHEN t.created_at >= {p} THEN 1 ELSE 0 END), 0) AS tx_count_1h,
            COALESCE(SUM(CASE WHEN t.created_at >= {p} THEN t.amount ELSE 0 END), 0) AS tx_spend_1h,
            COALESCE(SUM(CASE WHEN t.created_at >= {p} THEN 1 ELSE 0 END), 0) AS tx_count_24h,
            COALESCE(SUM(CASE WHEN t.created_at >= {p} THEN t.amount ELSE 0 END), 0) AS tx_spend_24h,
            COALESCE(COUNT(DISTINCT CASE WHEN t.created_at >= {p} THEN t.location_country END), 0) AS distinct_countries_24h,
            COALESCE(COUNT(DISTINCT CASE WHEN t.created_at >= {p} THEN t.device_fingerprint END), 0) AS distinct_devices_7d,
            COALESCE(COUNT(ff.flag_id), 0) AS prior_flags_30d,
            COALESCE(SUM(CASE WHEN ff.review_status = 'CONFIRMED_FRAUD' THEN 1 ELSE 0 END), 0) AS confirmed_fraud_count,
            MAX(t.created_at) AS last_tx_at
        FROM Accounts a
        INNER JOIN Users u
            ON u.user_id = a.user_id
        LEFT JOIN Transactions t
            ON t.account_id = a.account_id
            AND t.created_at >= {p}
        LEFT JOIN Fraud_Flags ff
            ON ff.transaction_id = t.transaction_id
        WHERE a.account_id = {p}
        GROUP BY
            u.user_id, u.full_name, u.email, u.home_city, u.home_country,
            u.home_lat, u.home_lon, u.kyc_tier, u.risk_segment,
            a.account_id, a.account_number, a.account_type,
            a.balance, a.daily_limit, a.status
        """
        params = (
            cutoff_1h,
            cutoff_1h,
            cutoff_24h,
            cutoff_24h,
            cutoff_24h,
            cutoff_7d,
            cutoff_30d,
            account_id,
        )
        last_tx_sql = f"""
        SELECT location_city, location_country, location_lat, location_lon, created_at
        FROM Transactions
        WHERE account_id = {p}
        ORDER BY created_at DESC, transaction_id DESC
        LIMIT 1
        """
        with self.connection() as conn:
            row = self._fetchone(conn, sql, params)
            last_tx = self._fetchone(conn, last_tx_sql, (account_id,))

        if not row:
            return None

        avg_amt = float(row.get("avg_amount_30d") or 0.0)
        avg_sq = float(row.get("avg_amount_sq_30d") or 0.0)
        variance = max(0.0, avg_sq - (avg_amt * avg_amt))
        row["std_amount_30d"] = round(math.sqrt(variance), 4)
        row["avg_amount_30d"] = round(avg_amt, 2)
        row["max_amount_30d"] = round(float(row.get("max_amount_30d") or 0.0), 2)
        row["tx_spend_1h"] = round(float(row.get("tx_spend_1h") or 0.0), 2)
        row["tx_spend_24h"] = round(float(row.get("tx_spend_24h") or 0.0), 2)
        row["balance"] = round(float(row.get("balance") or 0.0), 2)
        row["daily_limit"] = round(float(row.get("daily_limit") or 0.0), 2)
        if last_tx:
            row["last_tx_city"] = last_tx["location_city"]
            row["last_tx_country"] = last_tx["location_country"]
            row["last_tx_lat"] = float(last_tx["location_lat"])
            row["last_tx_lon"] = float(last_tx["location_lon"])
            row["last_tx_location"] = f"{last_tx['location_city']}, {last_tx['location_country']}"
        else:
            row["last_tx_city"] = row["home_city"]
            row["last_tx_country"] = row["home_country"]
            row["last_tx_lat"] = float(row["home_lat"])
            row["last_tx_lon"] = float(row["home_lon"])
            row["last_tx_location"] = f"{row['home_city']}, {row['home_country']}"
        return row

    def record_evaluated_transaction(
        self,
        tx_payload: dict[str, Any],
        user_id: int,
        evaluation: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist evaluated transaction and create Fraud_Flags entry when flagged or blocked."""
        p = self.ph
        created_at = _utc_str(datetime.now(timezone.utc))
        tx_ref = tx_payload.get("transaction_ref") or f"TXN-{uuid.uuid4().hex[:10].upper()}"
        status = evaluation["status"]
        is_fraud = int(evaluation.get("prediction", 1 if status in ("FLAGGED", "BLOCKED") else 0))
        prob = float(evaluation["fraud_probability"])
        inf_ms = float(evaluation["inference_ms"])
        amount = float(tx_payload["amount"])

        tx_sql = (
            f"INSERT INTO Transactions (transaction_ref, account_id, merchant_name, merchant_category, "
            f"amount, currency, channel, location_city, location_country, location_lat, location_lon, "
            f"device_fingerprint, ip_address, status, is_fraud, fraud_probability, inference_ms, created_at) "
            f"VALUES ({','.join([p]*18)})"
        )
        tx_params = (
            tx_ref,
            int(tx_payload["account_id"]),
            tx_payload["merchant_name"],
            tx_payload["merchant_category"],
            amount,
            tx_payload.get("currency", "USD"),
            tx_payload["channel"],
            tx_payload["location_city"],
            tx_payload["location_country"],
            float(tx_payload["location_lat"]),
            float(tx_payload["location_lon"]),
            tx_payload.get("device_fingerprint", "dev-web-sim"),
            tx_payload.get("ip_address", "192.0.2.44"),
            status,
            is_fraud,
            prob,
            inf_ms,
            created_at,
        )

        flag_id = None
        with self.connection() as conn:
            tx_id = self._execute_insert(conn, tx_sql, tx_params)

            if status == "APPROVED":
                bal_sql = f"UPDATE Accounts SET balance = MAX(0, balance - {p}) WHERE account_id = {p}"
                if self.engine == "mysql":
                    bal_sql = f"UPDATE Accounts SET balance = GREATEST(0, balance - {p}) WHERE account_id = {p}"
                    with conn.cursor() as cur:
                        cur.execute(bal_sql, (amount, int(tx_payload["account_id"])))
                else:
                    conn.execute(bal_sql, (amount, int(tx_payload["account_id"])))

            if status in ("FLAGGED", "BLOCKED"):
                flag_sql = (
                    f"INSERT INTO Fraud_Flags (transaction_id, user_id, risk_score, decision, "
                    f"trigger_reasons, model_version, review_status, created_at) "
                    f"VALUES ({','.join([p]*8)})"
                )
                flag_id = self._execute_insert(
                    conn,
                    flag_sql,
                    (
                        tx_id,
                        user_id,
                        prob,
                        status,
                        json.dumps(evaluation.get("trigger_reasons", [])),
                        evaluation.get("model_version", "xgb-fraud-v1.0"),
                        "OPEN",
                        created_at,
                    ),
                )

            joined = self._fetch_single_transaction(conn, tx_id)

        return joined or {"transaction_id": tx_id, "transaction_ref": tx_ref, "flag_id": flag_id}

    def _fetch_single_transaction(self, conn: Any, transaction_id: int) -> dict[str, Any] | None:
        p = self.ph
        sql = f"""
        SELECT
            t.transaction_id, t.transaction_ref, t.amount, t.currency,
            t.merchant_name, t.merchant_category, t.channel,
            t.location_city, t.location_country, t.location_lat, t.location_lon,
            t.device_fingerprint, t.ip_address, t.status, t.is_fraud, t.fraud_probability,
            t.inference_ms, t.created_at,
            a.account_id, a.account_number, a.account_type, a.balance,
            u.user_id, u.full_name, u.home_city, u.home_country, u.risk_segment,
            ff.flag_id, ff.decision AS flag_decision, ff.trigger_reasons, ff.review_status, ff.reviewer_notes
        FROM Transactions t
        INNER JOIN Accounts a ON a.account_id = t.account_id
        INNER JOIN Users u ON u.user_id = a.user_id
        LEFT JOIN Fraud_Flags ff ON ff.transaction_id = t.transaction_id
        WHERE t.transaction_id = {p}
        """
        row = self._fetchone(conn, sql, (transaction_id,))
        return self._normalize_tx_row(row) if row else None

    @staticmethod
    def _normalize_tx_row(row: dict[str, Any]) -> dict[str, Any]:
        reasons_raw = row.get("trigger_reasons")
        if isinstance(reasons_raw, str):
            try:
                row["trigger_reasons"] = json.loads(reasons_raw)
            except json.JSONDecodeError:
                row["trigger_reasons"] = [reasons_raw]
        elif reasons_raw is None:
            row["trigger_reasons"] = []

        if row.get("is_fraud") is not None:
            row["is_fraud"] = bool(int(row["is_fraud"]))
        for key in ("amount", "fraud_probability", "inference_ms", "balance"):
            if row.get(key) is not None:
                row[key] = float(row[key])
        return row

    def get_live_feed(
        self, limit: int = 50, status_filter: str = "ALL", search: str = ""
    ) -> list[dict[str, Any]]:
        p = self.ph
        where_clauses: list[str] = []
        params: list[Any] = []

        if status_filter and status_filter.upper() != "ALL":
            if status_filter.upper() == "ALERTS":
                where_clauses.append("t.status IN ('FLAGGED', 'BLOCKED')")
            else:
                where_clauses.append(f"t.status = {p}")
                params.append(status_filter.upper())

        if search.strip():
            like = f"%{search.strip()}%"
            where_clauses.append(
                f"(u.full_name LIKE {p} OR t.merchant_name LIKE {p} OR t.transaction_ref LIKE {p} OR t.location_city LIKE {p})"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        sql = f"""
        SELECT
            t.transaction_id, t.transaction_ref, t.amount, t.currency,
            t.merchant_name, t.merchant_category, t.channel,
            t.location_city, t.location_country, t.location_lat, t.location_lon,
            t.device_fingerprint, t.ip_address, t.status, t.is_fraud, t.fraud_probability,
            t.inference_ms, t.created_at,
            a.account_id, a.account_number, a.account_type,
            u.user_id, u.full_name, u.home_city, u.home_country, u.risk_segment,
            ff.flag_id, ff.decision AS flag_decision, ff.trigger_reasons, ff.review_status, ff.reviewer_notes
        FROM Transactions t
        INNER JOIN Accounts a ON a.account_id = t.account_id
        INNER JOIN Users u ON u.user_id = a.user_id
        LEFT JOIN Fraud_Flags ff ON ff.transaction_id = t.transaction_id
        {where_sql}
        ORDER BY t.created_at DESC, t.transaction_id DESC
        LIMIT {p}
        """
        params.append(limit)
        with self.connection() as conn:
            rows = self._fetchall(conn, sql, tuple(params))
        return [self._normalize_tx_row(r) for r in rows]

    def get_dashboard_summary(self) -> dict[str, Any]:
        p = self.ph
        today_cutoff = datetime.now(timezone.utc).strftime("%Y-%m-%d 00:00:00")
        sql = f"""
        SELECT
            COUNT(*) AS total_transactions,
            COALESCE(SUM(CASE WHEN t.created_at >= {p} THEN 1 ELSE 0 END), 0) AS transactions_today,
            COALESCE(SUM(t.amount), 0) AS total_volume,
            COALESCE(SUM(CASE WHEN t.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved_count,
            COALESCE(SUM(CASE WHEN t.status = 'FLAGGED' THEN 1 ELSE 0 END), 0) AS flagged_count,
            COALESCE(SUM(CASE WHEN t.status = 'BLOCKED' THEN 1 ELSE 0 END), 0) AS blocked_count,
            COALESCE(SUM(CASE WHEN t.is_fraud = 1 THEN 1 ELSE 0 END), 0) AS fraud_attempts_blocked,
            COALESCE(SUM(CASE WHEN t.status IN ('FLAGGED', 'BLOCKED') THEN t.amount ELSE 0 END), 0) AS prevented_exposure,
            COALESCE(AVG(t.fraud_probability), 0) AS avg_fraud_probability,
            COALESCE(AVG(t.inference_ms), 0) AS avg_inference_ms
        FROM Transactions t
        """
        open_flags_sql = """
        SELECT
            COUNT(*) AS total_flags,
            COALESCE(SUM(CASE WHEN review_status = 'OPEN' THEN 1 ELSE 0 END), 0) AS open_flags,
            COALESCE(SUM(CASE WHEN review_status = 'CONFIRMED_FRAUD' THEN 1 ELSE 0 END), 0) AS confirmed_fraud
        FROM Fraud_Flags
        """
        with self.connection() as conn:
            tx_stats = self._fetchone(conn, sql, (today_cutoff,)) or {}
            flag_stats = self._fetchone(conn, open_flags_sql) or {}

        total = int(tx_stats.get("total_transactions") or 0)
        flagged = int(tx_stats.get("flagged_count") or 0)
        blocked = int(tx_stats.get("blocked_count") or 0)
        alert_rate = round(((flagged + blocked) / total) * 100.0, 2) if total > 0 else 0.0

        return {
            "total_transactions": total,
            "transactions_today": int(tx_stats.get("transactions_today") or 0),
            "total_volume": round(float(tx_stats.get("total_volume") or 0.0), 2),
            "approved_count": int(tx_stats.get("approved_count") or 0),
            "flagged_count": flagged,
            "blocked_count": blocked,
            "fraud_attempts_blocked": int(tx_stats.get("fraud_attempts_blocked") or 0),
            "alert_rate_pct": alert_rate,
            "prevented_exposure": round(float(tx_stats.get("prevented_exposure") or 0.0), 2),
            "avg_fraud_probability": round(float(tx_stats.get("avg_fraud_probability") or 0.0), 4),
            "avg_inference_ms": round(float(tx_stats.get("avg_inference_ms") or 0.0), 3),
            "open_flags": int(flag_stats.get("open_flags") or 0),
            "confirmed_fraud": int(flag_stats.get("confirmed_fraud") or 0),
            "db_engine": self.engine.upper(),
        }

    def get_fraud_trends(self, hours: int = 24) -> list[dict[str, Any]]:
        p = self.ph
        cutoff = _utc_str(datetime.now(timezone.utc) - timedelta(hours=hours))
        bucket_expr = (
            "DATE_FORMAT(t.created_at, '%Y-%m-%d %H:00')"
            if self.engine == "mysql"
            else "strftime('%Y-%m-%d %H:00', t.created_at)"
        )
        sql = f"""
        SELECT
            {bucket_expr} AS time_bucket,
            COUNT(*) AS total_count,
            COALESCE(SUM(CASE WHEN t.status = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved_count,
            COALESCE(SUM(CASE WHEN t.status = 'FLAGGED' THEN 1 ELSE 0 END), 0) AS flagged_count,
            COALESCE(SUM(CASE WHEN t.status = 'BLOCKED' THEN 1 ELSE 0 END), 0) AS blocked_count,
            ROUND(AVG(t.fraud_probability) * 100, 2) AS avg_risk_pct,
            ROUND(SUM(CASE WHEN t.status IN ('FLAGGED', 'BLOCKED') THEN t.amount ELSE 0 END), 2) AS exposure_amount
        FROM Transactions t
        WHERE t.created_at >= {p}
        GROUP BY {bucket_expr}
        ORDER BY time_bucket ASC
        """
        with self.connection() as conn:
            rows = self._fetchall(conn, sql, (cutoff,))
        for r in rows:
            r["label"] = str(r["time_bucket"])[-5:]
            r["total_count"] = int(r["total_count"])
            r["approved_count"] = int(r["approved_count"])
            r["flagged_count"] = int(r["flagged_count"])
            r["blocked_count"] = int(r["blocked_count"])
            r["avg_risk_pct"] = float(r["avg_risk_pct"] or 0.0)
            r["exposure_amount"] = float(r["exposure_amount"] or 0.0)
        return rows

    def get_accounts_with_users(self) -> list[dict[str, Any]]:
        sql = """
        SELECT
            a.account_id, a.account_number, a.account_type, a.currency,
            a.balance, a.daily_limit, a.status,
            u.user_id, u.full_name, u.email, u.home_city, u.home_country,
            u.home_lat, u.home_lon, u.kyc_tier, u.risk_segment
        FROM Accounts a
        INNER JOIN Users u ON u.user_id = a.user_id
        ORDER BY a.account_id ASC
        """
        with self.connection() as conn:
            rows = self._fetchall(conn, sql)
        for r in rows:
            r["balance"] = float(r["balance"])
            r["daily_limit"] = float(r["daily_limit"])
            r["home_lat"] = float(r["home_lat"])
            r["home_lon"] = float(r["home_lon"])
        return rows

    def get_user_profile(self, user_id: int) -> dict[str, Any] | None:
        p = self.ph
        with self.connection() as conn:
            user = self._fetchone(conn, f"SELECT * FROM Users WHERE user_id = {p}", (user_id,))
            if not user:
                return None
            accounts = self._fetchall(
                conn, f"SELECT * FROM Accounts WHERE user_id = {p}", (user_id,)
            )
            recent_txs = self._fetchall(
                conn,
                f"""
                SELECT t.*, ff.flag_id, ff.trigger_reasons, ff.review_status
                FROM Transactions t
                INNER JOIN Accounts a ON a.account_id = t.account_id
                LEFT JOIN Fraud_Flags ff ON ff.transaction_id = t.transaction_id
                WHERE a.user_id = {p}
                ORDER BY t.created_at DESC
                LIMIT 15
                """,
                (user_id,),
            )

        agg = self.get_user_activity_features(accounts[0]["account_id"]) if accounts else {}
        return {
            "user": user,
            "accounts": accounts,
            "behavioral_summary": agg,
            "recent_transactions": [self._normalize_tx_row(r) for r in recent_txs],
        }

    def review_fraud_flag(
        self, flag_id: int, review_status: str, notes: str = ""
    ) -> dict[str, Any] | None:
        p = self.ph
        reviewed_at = _utc_str(datetime.now(timezone.utc))
        sql = f"""
        UPDATE Fraud_Flags
        SET review_status = {p}, reviewer_notes = {p}, reviewed_at = {p}
        WHERE flag_id = {p}
        """
        with self.connection() as conn:
            if self.engine == "mysql":
                with conn.cursor() as cur:
                    cur.execute(sql, (review_status, notes, reviewed_at, flag_id))
            else:
                conn.execute(sql, (review_status, notes, reviewed_at, flag_id))

            row = self._fetchone(
                conn, f"SELECT * FROM Fraud_Flags WHERE flag_id = {p}", (flag_id,)
            )
        return self._normalize_tx_row(row) if row else None
