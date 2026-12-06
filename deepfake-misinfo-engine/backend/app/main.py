"""
backend/app/main.py
Core FastAPI gateway: handles streaming media uploads, SHA-256 hashing,
Async SQLAlchemy persistence in PostgreSQL, Celery dispatch, and WebSockets.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, Optional

import redis.asyncio as aioredis
from celery import Celery
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import AnalysisRecord, Base

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://forensics:forensics_secret@localhost:5432/deepfake_engine",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/app/uploads"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "250")) * 1024 * 1024
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks
JOB_STATE_TTL_SECONDS = 60 * 60 * 24  # 24 hours
TERMINAL_STATUSES = {"Analysis Complete", "Failed"}

# Async SQLAlchemy engine & session factory
engine = create_async_engine(DATABASE_URL, pool_pre_ping=True, pool_size=10, max_overflow=20)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# Lightweight Celery producer client (no heavy ML dependencies in API service)
celery_client = Celery(
    "detection_producer",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
)


def job_state_key(job_id: str) -> str:
    return f"job_state:{job_id}"


def job_channel(job_id: str) -> str:
    return f"job_updates:{job_id}"


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "upload.bin"


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async PostgreSQL session."""
    async with AsyncSessionLocal() as session:
        yield session


# ---------------------------------------------------------------------------
# Application Lifespan (DB Schema Bootstrap + Redis Pool)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    # Create tables automatically on startup (use Alembic migrations in production)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app.state.redis = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        yield
    finally:
        await app.state.redis.aclose()
        await engine.dispose()


app = FastAPI(
    title="Deepfake Video & Misinformation Detection API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JobSubmissionResponse(BaseModel):
    job_id: str
    status: str
    file_hash: Optional[str] = None
    ws_path: str


# ---------------------------------------------------------------------------
# HTTP Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Verify PostgreSQL and Redis connectivity."""
    try:
        await db.execute(text("SELECT 1"))
        await app.state.redis.ping()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Dependency healthcheck failed: {exc}",
        ) from exc
    return {"status": "healthy"}


@app.post(
    "/api/v1/analyze",
    response_model=JobSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_analysis_job(
    file: Optional[UploadFile] = File(default=None),
    media_url: Optional[str] = Form(default=None),
    claim_text: Optional[str] = Form(default=None),
    db: AsyncSession = Depends(get_db),
) -> JobSubmissionResponse:
    """
    1. Stream uploaded media to shared storage while computing SHA-256 hash.
    2. Persist initial AnalysisRecord row in PostgreSQL.
    3. Seed Redis state and enqueue async Celery ML task.
    """
    cleaned_url = media_url.strip() if media_url else None
    cleaned_text = claim_text.strip() if claim_text else None

    if not file and not cleaned_url and not cleaned_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one input: a video file, media_url, or claim_text.",
        )

    job_uuid = uuid.uuid4()
    job_id = str(job_uuid)
    saved_file_path: Optional[str] = None
    original_filename: Optional[str] = None
    file_hash: Optional[str] = None

    if file is not None and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported extension '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}",
            )

        original_filename = sanitize_filename(file.filename)
        dest_path = UPLOAD_DIR / f"{job_id}_{original_filename}"
        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            with dest_path.open("wb") as buffer:
                while chunk := await file.read(CHUNK_SIZE):
                    total_bytes += len(chunk)
                    if total_bytes > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
                        )
                    hasher.update(chunk)
                    buffer.write(chunk)
        except HTTPException:
            dest_path.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

        saved_file_path = str(dest_path)
        file_hash = hasher.hexdigest()

    # Persist initial metadata to PostgreSQL BEFORE dispatching Celery task
    record = AnalysisRecord(
        id=job_uuid,
        filename=original_filename,
        file_hash=file_hash,
        media_url=cleaned_url,
        claim_text=cleaned_text,
        status="Queued",
        stage="Waiting for available ML worker",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    # Seed fast Redis snapshot for immediate WebSocket handoff
    initial_event: dict[str, Any] = {
        **record.to_dict(),
        "progress": 5,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    await app.state.redis.set(
        job_state_key(job_id),
        json.dumps(initial_event),
        ex=JOB_STATE_TTL_SECONDS,
    )

    # Enqueue heavy ML processing in Celery
    celery_client.send_task(
        "tasks.run_detection_pipeline",
        kwargs={
            "job_id": job_id,
            "file_path": saved_file_path,
            "media_url": cleaned_url,
            "claim_text": cleaned_text,
        },
        queue="ml_inference",
        task_id=job_id,
    )

    return JobSubmissionResponse(
        job_id=job_id,
        status="Queued",
        file_hash=file_hash,
        ws_path=f"/ws/jobs/{job_id}",
    )


@app.get("/api/v1/jobs/{job_id}")
async def get_job_status(job_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Fetch authoritative job record & confidence scores from PostgreSQL."""
    try:
        parsed_id = uuid.UUID(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid job_id UUID format.") from exc

    result = await db.execute(select(AnalysisRecord).where(AnalysisRecord.id == parsed_id))
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return record.to_dict()


@app.get("/api/v1/history")
async def list_recent_analyses(
    limit: int = 10,
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return recent analysis records from PostgreSQL for dashboard history."""
    stmt = select(AnalysisRecord).order_by(AnalysisRecord.created_at.desc()).limit(min(limit, 50))
    result = await db.execute(stmt)
    return [row.to_dict() for row in result.scalars().all()]


# ---------------------------------------------------------------------------
# WebSocket Real-Time Updates
# ---------------------------------------------------------------------------
@app.websocket("/ws/jobs/{job_id}")
async def stream_job_updates(websocket: WebSocket, job_id: str) -> None:
    """
    Streams live Celery progress events via Redis Pub/Sub.
    Falls back to PostgreSQL if the Redis cache entry has expired.
    """
    await websocket.accept()
    redis_conn: aioredis.Redis = app.state.redis
    pubsub = redis_conn.pubsub()
    channel = job_channel(job_id)

    try:
        # Subscribe before reading snapshot to avoid race conditions
        await pubsub.subscribe(channel)

        snapshot = await redis_conn.get(job_state_key(job_id))
        if snapshot:
            snapshot_data = json.loads(snapshot)
        else:
            # Fallback to PostgreSQL for completed/older jobs
            async with AsyncSessionLocal() as db:
                try:
                    parsed_id = uuid.UUID(job_id)
                except ValueError:
                    await websocket.send_json({"job_id": job_id, "status": "Failed", "error": "Invalid UUID"})
                    await websocket.close(code=1008)
                    return

                res = await db.execute(select(AnalysisRecord).where(AnalysisRecord.id == parsed_id))
                record = res.scalar_one_or_none()
                if not record:
                    await websocket.send_json({"job_id": job_id, "status": "Failed", "error": "Job not found"})
                    await websocket.close(code=1008)
                    return

                snapshot_data = {
                    **record.to_dict(),
                    "progress": 100 if record.status in TERMINAL_STATUSES else 10,
                }

        await websocket.send_json(snapshot_data)
        if snapshot_data.get("status") in TERMINAL_STATUSES:
            await websocket.close(code=1000)
            return

        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue

            payload = json.loads(message["data"])
            await websocket.send_json(payload)

            if payload.get("status") in TERMINAL_STATUSES:
                await websocket.close(code=1000)
                break

    except WebSocketDisconnect:
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
