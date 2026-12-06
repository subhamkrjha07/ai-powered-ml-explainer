"""
ml-worker/worker.py
Celery worker node running stubbed XceptionNet (FaceForensics++) and RoBERTa (LIAR)
pipelines, streaming progress via Redis Pub/Sub and persisting final results to PostgreSQL.
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import redis
from celery import Celery
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from models import AnalysisRecord  # Mounted at /app/models.py from backend/app/models.py

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SYNC_DATABASE_URL = os.getenv(
    "SYNC_DATABASE_URL",
    "postgresql+psycopg2://forensics:forensics_secret@localhost:5432/deepfake_engine",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
MODEL_WEIGHTS_DIR = Path(os.getenv("MODEL_WEIGHTS_DIR", "/app/weights"))
DEVICE = os.getenv("DEVICE", "cpu")
JOB_STATE_TTL_SECONDS = 60 * 60 * 24

# Synchronous DB & Redis clients for Celery worker processes
engine = create_engine(SYNC_DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
redis_sync = redis.Redis.from_url(REDIS_URL, decode_responses=True)

# ---------------------------------------------------------------------------
# Celery Application
# ---------------------------------------------------------------------------
celery_app = Celery(
    "deepfake_ml_worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    worker_prefetch_multiplier=1,  # Prevent GPU/CPU workers from hoarding queued jobs
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)


# ---------------------------------------------------------------------------
# State Synchronization (PostgreSQL + Redis Pub/Sub)
# ---------------------------------------------------------------------------
def sync_job_progress(
    job_id: str,
    status: str,
    stage: str,
    progress: int,
    confidence_score: Optional[float] = None,
    results: Optional[dict[str, Any]] = None,
    error: Optional[str] = None,
    persist_to_db: bool = False,
) -> None:
    """
    Publish real-time updates to Redis Pub/Sub for WebSocket clients,
    and optionally commit authoritative state/scores to PostgreSQL.
    """
    file_meta: dict[str, Any] = {}

    if persist_to_db:
        with SessionLocal() as session:
            record = session.execute(
                select(AnalysisRecord).where(AnalysisRecord.id == uuid.UUID(job_id))
            ).scalar_one_or_none()

            if record is not None:
                record.status = status
                record.stage = stage
                if confidence_score is not None:
                    record.confidence_score = confidence_score
                if results is not None:
                    record.results_payload = results
                if error is not None:
                    record.error_message = error
                session.commit()
                file_meta = {
                    "filename": record.filename,
                    "file_hash": record.file_hash,
                    "media_url": record.media_url,
                }

    payload = {
        "job_id": job_id,
        **file_meta,
        "status": status,
        "stage": stage,
        "progress": progress,
        "confidence_score": confidence_score,
        "results": results,
        "error": error,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    serialized = json.dumps(payload)

    pipe = redis_sync.pipeline()
    pipe.set(f"job_state:{job_id}", serialized, ex=JOB_STATE_TTL_SECONDS)
    pipe.publish(f"job_updates:{job_id}", serialized)
    pipe.execute()


# ---------------------------------------------------------------------------
# Lazy-Loaded Model Registry (Drop-in Hook for PyTorch / TensorFlow Weights)
# ---------------------------------------------------------------------------
class ModelRegistry:
    """Loads neural network weights once per worker process."""

    _xception_model: Any = None
    _roberta_model: Any = None
    _roberta_tokenizer: Any = None

    @classmethod
    def get_xception_model(cls) -> Any:
        if cls._xception_model is None:
            weights_path = MODEL_WEIGHTS_DIR / "xception_ffpp_c23.pth"
            logger.info("Loading XceptionNet (FaceForensics++) from %s on %s", weights_path, DEVICE)

            # TODO: Drop in PyTorch/timm or TensorFlow XceptionNet loading:
            # import torch, timm
            # model = timm.create_model("xception", pretrained=False, num_classes=2)
            # model.load_state_dict(torch.load(weights_path, map_location=DEVICE))
            # cls._xception_model = model.to(DEVICE).eval()
            cls._xception_model = {"model_name": "XceptionNet-FaceForensics++", "device": DEVICE}
        return cls._xception_model

    @classmethod
    def get_roberta_model(cls) -> tuple[Any, Any]:
        if cls._roberta_model is None or cls._roberta_tokenizer is None:
            weights_dir = MODEL_WEIGHTS_DIR / "roberta_liar"
            logger.info("Loading RoBERTa (LIAR) from %s on %s", weights_dir, DEVICE)

            # TODO: Drop in HuggingFace Transformers RoBERTa loading:
            # from transformers import AutoTokenizer, AutoModelForSequenceClassification
            # cls._roberta_tokenizer = AutoTokenizer.from_pretrained(weights_dir)
            # cls._roberta_model = AutoModelForSequenceClassification.from_pretrained(weights_dir).to(DEVICE).eval()
            cls._roberta_tokenizer = {"tokenizer": "roberta-base"}
            cls._roberta_model = {"model_name": "RoBERTa-LIAR-6Class", "device": DEVICE}
        return cls._roberta_tokenizer, cls._roberta_model


# ---------------------------------------------------------------------------
# Stubbed ML Model Functions
# ---------------------------------------------------------------------------
def analyze_video_spatial(file: str) -> dict[str, Any]:
    """
    Placeholder for XceptionNet trained on FaceForensics++.
    Replace the simulated latency and output with OpenCV/PyTorch face-crop inference.
    """
    model_meta = ModelRegistry.get_xception_model()
    video_path = Path(file)
    if not video_path.exists():
        raise FileNotFoundError(f"Uploaded video missing from shared volume: {file}")

    time.sleep(2.0)  # Simulate frame extraction + batch inference

    # TODO: Replace with real softmax probability from XceptionNet
    fake_probability = 0.884
    return {
        "model": model_meta["model_name"],
        "dataset_benchmark": "FaceForensics++ (c23)",
        "verdict": "MANIPULATED" if fake_probability >= 0.5 else "AUTHENTIC",
        "fake_probability": round(fake_probability, 4),
        "frames_analyzed": 32,
        "flagged_timestamps_sec": [1.2, 2.7, 4.5],
    }


def analyze_text_truth(text: str) -> dict[str, Any]:
    """
    Placeholder for RoBERTa trained on the LIAR dataset (6 veracity classes).
    Replace the simulated latency and distribution with real transformer logits.
    """
    _tokenizer, model_meta = ModelRegistry.get_roberta_model()
    cleaned_text = text.strip()
    if not cleaned_text:
        raise ValueError("Empty text passed to analyze_text_truth.")

    time.sleep(1.5)  # Simulate tokenization + forward pass

    # TODO: Replace with softmax(model(**inputs).logits)
    liar_probs = {
        "pants-fire": 0.12,
        "false": 0.61,
        "barely-true": 0.15,
        "half-true": 0.07,
        "mostly-true": 0.03,
        "true": 0.02,
    }
    predicted_label = max(liar_probs, key=liar_probs.get)
    misinformation_risk = (
        liar_probs["pants-fire"] + liar_probs["false"] + 0.5 * liar_probs["barely-true"]
    )

    return {
        "model": model_meta["model_name"],
        "dataset_benchmark": "LIAR (6-way veracity)",
        "predicted_label": predicted_label,
        "misinformation_risk": round(misinformation_risk, 4),
        "class_probabilities": liar_probs,
    }


# ---------------------------------------------------------------------------
# Primary Celery Pipeline Task
# ---------------------------------------------------------------------------
@celery_app.task(
    name="tasks.run_detection_pipeline",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
)
def run_detection_pipeline(
    self,
    job_id: str,
    file_path: Optional[str] = None,
    media_url: Optional[str] = None,
    claim_text: Optional[str] = None,
) -> dict[str, Any]:
    """Execute multimodal inference and persist final scores to PostgreSQL."""
    try:
        sync_job_progress(
            job_id=job_id,
            status="Processing",
            stage="Initializing ML worker & loading model registry",
            progress=15,
            persist_to_db=True,
        )

        video_result: Optional[dict[str, Any]] = None
        text_result: Optional[dict[str, Any]] = None

        if file_path:
            sync_job_progress(
                job_id=job_id,
                status="Processing",
                stage="Running XceptionNet spatial face-forensics analysis",
                progress=45,
            )
            video_result = analyze_video_spatial(file_path)
        elif media_url:
            sync_job_progress(
                job_id=job_id,
                status="Processing",
                stage=f"Ingesting remote media URL: {media_url}",
                progress=35,
            )
            # TODO: Download remote media via httpx/yt-dlp before calling analyze_video_spatial
            time.sleep(1.0)
            video_result = {
                "model": "XceptionNet-FaceForensics++",
                "media_url": media_url,
                "verdict": "STUBBED_URL_INGESTION",
                "fake_probability": 0.5,
            }

        if claim_text:
            sync_job_progress(
                job_id=job_id,
                status="Processing",
                stage="Running RoBERTa claim veracity analysis (LIAR)",
                progress=75,
            )
            text_result = analyze_text_truth(claim_text)

        # Compute composite confidence score across active modalities
        scores: list[float] = []
        if video_result and isinstance(video_result.get("fake_probability"), float):
            scores.append(video_result["fake_probability"])
        if text_result and isinstance(text_result.get("misinformation_risk"), float):
            scores.append(text_result["misinformation_risk"])

        final_confidence = round(sum(scores) / len(scores), 4) if scores else 0.0
        final_results = {
            "overall_verdict": "HIGH_RISK" if final_confidence >= 0.6 else "LOW_TO_MODERATE_RISK",
            "confidence_score": final_confidence,
            "video_analysis": video_result,
            "text_analysis": text_result,
        }

        # Persist final scores & payload permanently in PostgreSQL + notify WebSockets
        sync_job_progress(
            job_id=job_id,
            status="Analysis Complete",
            stage="Forensic analysis complete and saved to PostgreSQL",
            progress=100,
            confidence_score=final_confidence,
            results=final_results,
            persist_to_db=True,
        )
        return final_results

    except Exception as exc:
        logger.exception("Forensic pipeline failed for job_id=%s", job_id)
        sync_job_progress(
            job_id=job_id,
            status="Failed",
            stage="Pipeline execution failed",
            progress=100,
            error=str(exc),
            persist_to_db=True,
        )
        raise
