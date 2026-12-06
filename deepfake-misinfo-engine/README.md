# Deepfake Video & Misinformation Detection Engine

Scalable microservices architecture combining a **JavaScript Next.js** dashboard, **Python FastAPI** gateway, **PostgreSQL** persistent storage (Async SQLAlchemy), **Redis** message broker/Pub-Sub, and **Celery** ML worker nodes.

## Services
- `frontend` (`http://localhost:3000`) — Next.js (JavaScript) upload UI, live WebSocket progress tracker, PostgreSQL polling fallback, and analysis history.
- `api` (`http://localhost:8000`) — FastAPI streaming upload handler, SHA-256 hashing, PostgreSQL persistence, Celery dispatcher, and `/ws/jobs/{job_id}` WebSocket server.
- `ml-worker` — Celery worker with `ModelRegistry` and stubbed `analyze_video_spatial` (XceptionNet / FaceForensics++) and `analyze_text_truth` (RoBERTa / LIAR) pipelines.
- `db` (`localhost:5432`) — PostgreSQL 16 (`analysis_records` table).
- `redis` (`localhost:6379`) — Redis 7 broker + Pub/Sub channel bus.

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```

Open `http://localhost:3000` for the dashboard or `http://localhost:8000/docs` for the FastAPI Swagger UI.
