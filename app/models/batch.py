"""Batch model definition."""

import enum
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from sqlalchemy import String, Integer, DateTime, JSON, ForeignKey, Enum as SQLEnum, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

if TYPE_CHECKING:
    from app.models.template import Template
    from app.models.certificate import Certificate


class BatchStatus(str, enum.Enum):
    """Execution status enum for certificate generation batches."""

    DRAFT = "draft"
    VALIDATING = "validating"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class Batch(Base):
    """Batch generation model tracking bulk certificate issue jobs.

    Attributes:
        id: Primary key UUID.
        template_id: Foreign key linking to associated template.
        event_name: Name of event for which certificates are issued.
        column_mapping: JSON mapping spreadsheet headers to template field keys.
        status: Current processing status of batch.
        total_rows: Total count of rows in uploaded data file.
        completed_rows: Count of successfully rendered certificates.
        failed_rows: Count of failed certificate generations.
        created_at: Timestamp when batch was created.
        completed_at: Optional timestamp when batch processing finished.
        template: Relationship to parent Template.
        certificates: Relationship to child Certificates.
    """

    __tablename__ = "batches"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("templates.id", ondelete="CASCADE"),
        nullable=False
    )
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), index=True, nullable=True
    )
    event_name: Mapped[str] = mapped_column(String(255), nullable=False)
    column_mapping: Mapped[Dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict
    )
    status: Mapped[BatchStatus] = mapped_column(
        SQLEnum(BatchStatus, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        default=BatchStatus.DRAFT,
        nullable=False
    )
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    template: Mapped["Template"] = relationship("Template", back_populates="batches")
    certificates: Mapped[List["Certificate"]] = relationship(
        "Certificate",
        back_populates="batch",
        cascade="all, delete-orphan"
    )
