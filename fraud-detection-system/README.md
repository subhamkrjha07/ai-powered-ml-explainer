# Real-Time Financial Fraud Detection System

A full-stack financial fraud detection platform combining **React**, **Flask**, **MySQL**, and **XGBoost/Random Forest** for millisecond transaction scoring against relational user behavioral history.

## Architecture

1. **Database (`database/schema.sql`, `database/queries.sql`, `database/seed.sql`)**:
   - Relational schema with `Users`, `Accounts`, `Transactions`, and `Fraud_Flags`.
   - Composite indexes `(account_id, created_at DESC)` and `(status, created_at DESC)` for fast sliding-window SQL aggregations.
   - Multi-table `INNER JOIN` + `LEFT JOIN` query (`get_user_activity_features`) computes 30-day average/stddev spend, 1-hour velocity, 24-hour spend, cross-border country count, device diversity, and prior fraud flags before ML scoring.
2. **AI / ML (`ml/train_model.py`, `backend/ml_service.py`)**:
   - Trains an **XGBoost Classifier** (`XGBClassifier`) over 16 behavioral, geo-distance (Haversine), velocity, and account-limit features.
   - Pre-warmed in-memory inference inside Flask scores incoming transactions in milliseconds and outputs explainable risk triggers.
3. **Backend (`backend/app.py`, `backend/db.py`)**:
   - REST API endpoints for transaction ingestion (`/api/transactions/ingest`), scenario simulation (`/api/transactions/simulate`), live feed (`/api/transactions`), fraud trends (`/api/trends`), user behavioral profiles (`/api/users/<id>/profile`), and analyst flag reviews (`/api/flags/<id>/review`).
   - Supports **MySQL** (`DB_ENGINE=mysql`) and automatic local relational SQLite fallback (`DB_ENGINE=auto`) for instant zero-config local execution.
4. **Frontend (`frontend/src/App.jsx`)**:
   - Real-time Bank Admin Dashboard highlighting **FLAGGED** and **BLOCKED** transfers in red, live stream controls, interactive 24-hour fraud trend area charts, ML telemetry panel, custom transaction injector, and forensic review drawer.

## Quick Start

### Option A: Local Development
```powershell
# 1. Train ML model
cd fraud-detection-system
backend\.venv\Scripts\python.exe ml\train_model.py

# 2. Start Flask API (port 5000)
cd backend
.venv\Scripts\python.exe app.py

# 3. Start React Dashboard (port 5173)
cd ..\frontend
npm install
npm run dev
```

### Option B: Docker Compose with MySQL 8.0
```bash
cd fraud-detection-system
docker compose up --build
```
