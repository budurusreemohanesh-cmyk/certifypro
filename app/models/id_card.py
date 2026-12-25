"""ID Card models for Hackathon Participant Badges."""

import enum
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from sqlalchemy import String, Text, Integer, Boolean, DateTime, JSON, ForeignKey, Enum as SQLEnum, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

if TYPE_CHECKING:
    pass


class CardStatus(str, enum.Enum):
    """Rendering status enum for individual participant cards."""

    PENDING = "pending"
    GENERATED = "generated"
    FAILED = "failed"


class IdCardTemplate(Base):
    """Model storing ID Card template metadata, orientation, and layout settings."""

    __tablename__ = "id_card_templates"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Empty for designs that ship with the app and are available to every club
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # Editable source of designs made in the design editor
    design: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    orientation: Mapped[str] = mapped_column(String(20), default="portrait", nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=540, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=920, nullable=False)
    config: Mapped[Dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict
    )
    field_schema: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=list
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    batches: Mapped[List["IdCardBatch"]] = relationship(
        "IdCardBatch",
        back_populates="template",
        cascade="all, delete-orphan"
    )


class IdCardBatch(Base):
    """Batch generation job tracking bulk participant ID cards."""

    __tablename__ = "id_card_batches"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("id_card_templates.id", ondelete="CASCADE"),
        nullable=False
    )
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), index=True, nullable=True
    )
    event_name: Mapped[str] = mapped_column(String(255), nullable=False)
    event_code: Mapped[str] = mapped_column(String(50), default="INNO26", nullable=False)
    id_prefix: Mapped[str] = mapped_column(String(50), default="INNO26-P", nullable=False)
    column_mapping: Mapped[Dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict
    )
    excluded_row_indices: Mapped[List[int]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=list
    )
    status: Mapped[str] = mapped_column(
        String(50),
        default="draft",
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

    template: Mapped["IdCardTemplate"] = relationship("IdCardTemplate", back_populates="batches")
    cards: Mapped[List["ParticipantCard"]] = relationship(
        "ParticipantCard",
        back_populates="batch",
        cascade="all, delete-orphan"
    )


class ParticipantCard(Base):
    """Participant ID Card record with generated IDs, asset paths, and verification status."""

    __tablename__ = "participant_cards"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("id_card_batches.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    participant_id: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )
    row_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    team_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    college: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    # None, "queued", "sent" or "failed"
    email_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    email_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    photo_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    social_handle: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    field_values: Mapped[Dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=dict
    )
    front_svg_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    back_svg_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    front_png_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    back_png_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pdf_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    qr_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[CardStatus] = mapped_column(
        SQLEnum(CardStatus, native_enum=False, values_callable=lambda x: [e.value for e in x]),
        default=CardStatus.PENDING,
        nullable=False
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    batch: Mapped["IdCardBatch"] = relationship("IdCardBatch", back_populates="cards")
