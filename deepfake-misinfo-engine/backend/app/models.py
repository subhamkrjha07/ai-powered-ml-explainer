"""
backend/app/models.py
SQLAlchemy 2.0 relational schema for persistent forensic analysis records.
Shared between the async FastAPI gateway and synchronous Celery ML workers.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Float, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


class AnalysisRecord(Base):
    """
    Stores uploaded media metadata, cryptographic SHA-256 file hashes,
    pipeline execution status, and final deepfake/misinformation scores.
    """

    __tablename__ = "analysis_records"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    filename: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Original sanitized filename if media was uploaded",
    )
    file_hash: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        index=True,
        comment="SHA-256 hex digest for deduplication and chain-of-custody",
    )
    media_url: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Optional remote media URL supplied by the user",
    )
    claim_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Optional headline, quote, or transcript for RoBERTa verification",
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="Queued",
        index=True,
        comment="Queued | Processing | Analysis Complete | Failed",
    )
    stage: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Current human-readable pipeline step",
    )
    confidence_score: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True,
        comment="Final composite manipulation/misinformation confidence score (0.0 - 1.0)",
    )
    results_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Structured per-model inference outputs (XceptionNet & RoBERTa)",
    )
    error_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize record into a JSON-friendly dictionary for API/WebSocket responses."""
        return {
            "job_id": str(self.id),
            "filename": self.filename,
            "file_hash": self.file_hash,
            "media_url": self.media_url,
            "status": self.status,
            "stage": self.stage,
            "confidence_score": self.confidence_score,
            "results": self.results_payload,
            "error": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
