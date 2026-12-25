"""Certificate model definition."""

import enum
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional, TYPE_CHECKING
from sqlalchemy import Integer, String, Text, DateTime, JSON, ForeignKey, Enum as SQLEnum, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

if TYPE_CHECKING:
    from app.models.batch import Batch


class CertificateStatus(str, enum.Enum):
    """Rendering status enum for individual certificates."""

    PENDING = "pending"
    GENERATED = "generated"
    FAILED = "failed"


class Certificate(Base):
    """Certificate record model storing resolved values, asset paths, and rendering status.

    Attributes:
        id: Primary key UUID.
        batch_id: Foreign key linking to parent batch.
        certificate_id: Unique public string identifier for verification.
        field_values: JSON object storing resolved key-value pairs used during generation.
        svg_path: Optional relative file path to generated SVG asset.
        pdf_path: Optional relative file path to generated PDF asset.
        png_path: Optional relative file path to generated PNG asset.
        qr_code_path: Optional relative file path to generated QR code asset.
        status: Individual rendering status of certificate.
        error_message: Optional error details if rendering failed.
        issued_at: Timestamp when certificate was issued.
        batch: Relationship to parent Batch.
    """

    __tablename__ = "certificates"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("batches.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    certificate_id: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )
    field_values: Mapped[Dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict
    )
    row_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    # None, "queued", "sent" or "failed"
    email_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    email_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    svg_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    png_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    qr_code_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[CertificateStatus] = mapped_column(
        SQLEnum(CertificateStatus, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        default=CertificateStatus.PENDING,
        nullable=False
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    batch: Mapped["Batch"] = relationship("Batch", back_populates="certificates")
