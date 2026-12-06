# SentinelPay · Real-Time Financial Fraud Detection System

A full-stack financial fraud detection platform combining **React**, **Flask**, **MySQL**, and **XGBoost / Random Forest** to score incoming transactions in milliseconds against relational user behavioral history.

---

## System Architecture

```text
React Security Dashboard (Vite, port 5173)
        │
        │  POST /api/evaluate-transaction
        ▼
Flask REST API (port 5000)
  ├── 1. Multi-table SQL JOIN (Users + Accounts + Transactions + Fraud_Flags)
  │      -> Aggregates 30d avg/std spend, 1h velocity, 24h spend,
  │         last transaction location, and prior fraud flags
  ├── 2. In-memory XGBoost Inference (~1–2 ms)
  │      -> Evaluates combined React payload + SQL history vector
  └── 3. Relational Persistence
         -> Inserts into Transactions (is_fraud = 0 | 1)
         -> Inserts into Fraud_Flags when flagged or blocked
```

---

## Tech Stack

- **Frontend**: React 18, Vite, Recharts, Lucide React
- **Backend**: Python, Flask, Flask-CORS, PyMySQL (with zero-config SQLite relational fallback)
- **Database**: MySQL 8.0 (`Users`, `Accounts`, `Transactions`, `Fraud_Flags`)
- **AI / ML**: XGBoost, scikit-learn (Random Forest), imbalanced-learn (SMOTE), SHAP (`TreeExplainer`), joblib

---

## Project Structure

```text
fraud-detection-system/
├── backend/
│   ├── app.py                   # Flask REST API & transaction evaluation pipeline
│   ├── config.py                # Environment & threshold configuration
│   ├── db.py                    # MySQL / SQLite relational repository & SQL joins
│   ├── ml_service.py            # Pre-warmed in-memory ML inference & risk explanations
│   ├── requirements.txt         # Python dependencies
│   ├── Dockerfile
│   └── tests/
│       └── test_api.py          # Pytest integration suite
├── database/
│   ├── schema.sql               # MySQL 8.0 DDL (Users, Accounts, Transactions, Fraud_Flags)
│   ├── queries.sql              # Multi-table behavioral aggregation & trend queries
│   └── seed.sql                 # Initial users and accounts seed data
├── ml/
│   ├── train_model.py           # Trains real-time 16-feature behavioral XGBoost model
│   ├── phase2_train_smote_shap.py # Public creditcard.csv + SMOTE + XGBoost/RF + SHAP script
│   ├── phase2_fraud_modeling.ipynb # Interactive Phase 2 Jupyter Notebook
│   ├── data/
│   │   └── creditcard.csv       # Cached public Credit Card Fraud dataset (284,807 rows)
│   └── artifacts/
│       ├── fraud_model.joblib
│       ├── model_meta.json
│       ├── creditcard_smote_model.joblib
│       ├── creditcard_model_meta.json
│       ├── phase2_confusion_matrix.png
│       ├── phase2_shap_summary.png
│       └── phase2_shap_waterfall_fraud.png
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── Dockerfile
│   └── src/
│       ├── App.jsx              # Security dashboard, KPI row, live 50-row feed, charts
│       ├── api.js               # REST API client
│       ├── index.css            # Dark fintech theme & green/red is_fraud row highlights
│       └── components/
│           ├── FraudTrendsChart.jsx  # 24h fraud trend area chart & ML telemetry panel
│           ├── SimulateSidebar.jsx   # Side "Simulate Transaction" form
│           ├── SimulateModal.jsx     # Advanced custom transaction modal
│           └── TransactionDrawer.jsx # Forensic SQL history & Fraud_Flags review drawer
├── docker-compose.yml
└── README.md
```

---

## Key Features

### 1. Relational MySQL Schema & Behavioral Joins
- Four normalized tables: `Users`, `Accounts`, `Transactions` (with `is_fraud`), and `Fraud_Flags`.
- Composite indexes `(account_id, created_at DESC)` and `(status, created_at DESC)` accelerate sliding-window aggregations.
- `get_user_activity_features` joins all four tables to compute `avg_amount_30d`, `std_amount_30d`, `tx_count_1h`, `tx_spend_24h`, `distinct_countries_24h`, `distinct_devices_7d`, `prior_flags_30d`, and `last_tx_location` prior to ML scoring.

### 2. Machine Learning, SMOTE Balancing & SHAP Explainability
- **Real-Time Behavioral Model** (`ml/train_model.py`):
  - Trained on 16 engineered features combining transaction amount, personal spend ratios/z-scores, Haversine distance from home, velocity, and account risk.
  - **Metrics**: Accuracy `0.968`, Precision `0.9618`, Recall `0.9325`, F1 `0.9469`, ROC-AUC `0.9959`.
  - **Latency**: `1.246 ms` mean / `2.325 ms` p95 per single transaction.
- **Public Dataset + SMOTE + SHAP Pipeline** (`ml/phase2_train_smote_shap.py` & `ml/phase2_fraud_modeling.ipynb`):
  - Evaluates on the 284,807-row Credit Card Fraud dataset (`0.173%` fraud) with `SMOTE(sampling_strategy=0.25)` applied strictly to the training split and F1-optimal validation thresholding:
  - **XGBoost (SMOTE)**: Precision `0.8778`, Recall `0.8061`, F1 `0.8404`, ROC-AUC `0.9799`, PR-AUC `0.8681`.
  - **Random Forest (SMOTE)**: Precision `0.8617`, Recall `0.8265`, F1 `0.8438`, ROC-AUC `0.9757`, PR-AUC `0.8637`.
  - Computes global and per-transaction `shap.TreeExplainer` attributions and exports summary/waterfall plots to `ml/artifacts/`.

### 3. Flask REST API Endpoints
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service, DB engine, and loaded ML model status |
| `POST` | `/api/evaluate-transaction` | Accepts `{account_id, amount, location}`, joins history, scores with XGBoost, saves `is_fraud` |
| `POST` | `/api/transactions/ingest` | Full transaction payload evaluation & persistence |
| `POST` | `/api/transactions/simulate` | Simulates normal, geo-anomaly, wire-drain, or velocity-burst scenarios |
| `GET` | `/api/transactions?limit=50` | Latest transactions joined with user, account, and flag data |
| `GET` | `/api/dashboard/summary` | `transactions_today`, `fraud_attempts_blocked`, exposure prevented, avg latency |
| `GET` | `/api/trends?hours=24` | Time-bucketed transaction & fraud trend metrics |
| `GET` | `/api/accounts` | Accounts joined with user home profiles |
| `GET` | `/api/users/<user_id>/profile` | User behavioral summary and recent transactions |
| `PATCH` | `/api/flags/<flag_id>/review` | Analyst flag review (`CONFIRMED_FRAUD` / `FALSE_POSITIVE`) |
| `GET` | `/api/model/info` | Model metrics, feature importances, and latency benchmark |

### 4. React Security Operations Dashboard
- **Top KPI Row**: Displays *Total Transactions Today*, *Fraudulent Attempts Blocked*, *Exposure Prevented*, and *Avg ML Scoring Latency*.
- **Live Transaction Feed (Latest 50)**: Uses `useEffect` to fetch recent transfers; rows with `is_fraud = false` render with a subtle green highlight, while `is_fraud = true` rows highlight in bold red with an alert icon.
- **Simulate Transaction Sidebar**: Submit custom `(account_id, amount, location, channel)` transactions directly to `/api/evaluate-transaction` and see the live feed update immediately.
- **Forensic Drawer & Charts**: Inspect SQL behavioral snapshots, ML trigger reasons, review `Fraud_Flags`, and monitor 24-hour fraud trends.

---

## Quick Start

### Option A: Local Development

```powershell
cd fraud-detection-system

# 1. Create virtual environment and install backend dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. Train ML models
backend\.venv\Scripts\python.exe ml\train_model.py
backend\.venv\Scripts\python.exe ml\phase2_train_smote_shap.py

# 3. Start Flask Backend (http://127.0.0.1:5000)
backend\.venv\Scripts\python.exe backend\app.py
```

In a second terminal:

```powershell
cd fraud-detection-system\frontend
npm install
npm run dev
```

Open **http://localhost:5173/** in your browser.

> By default (`DB_ENGINE=auto`), Flask connects to MySQL if reachable using `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `MYSQL_DATABASE`, or automatically falls back to a local relational SQLite database (`backend/fraud_detection.db`) with the exact same 4-table schema.

### Option B: Docker Compose (with MySQL 8.0)

```bash
cd fraud-detection-system
docker compose up --build
```

---

## Running Tests

```powershell
fraud-detection-system\backend\.venv\Scripts\python.exe -m pytest fraud-detection-system\backend\tests\test_api.py -v
```
