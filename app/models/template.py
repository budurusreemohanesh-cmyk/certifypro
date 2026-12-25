"""Template model definition."""

import uuid
from datetime import datetime, timezone
from typing import Any, List, Dict, Optional, TYPE_CHECKING
from sqlalchemy import ForeignKey, String, Text, DateTime, JSON, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base

if TYPE_CHECKING:
    from app.models.batch import Batch


class Template(Base):
    """Template model storing SVG certificate templates and extracted field schemas.

    Attributes:
        id: Primary key UUID.
        name: Template human-readable name.
        svg_content: Full raw SVG XML template content.
        field_schema: JSON schema array specifying field keys, labels, requirements, and sources.
        created_at: Timestamp when template was created.
        updated_at: Timestamp when template was last updated.
        batches: Relationship to associated batch generations.
    """

    __tablename__ = "templates"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), index=True, nullable=True
    )
    # Editable source of designs made in the design editor
    design: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    svg_content: Mapped[str] = mapped_column(Text, nullable=False)
    field_schema: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
        default=list
    )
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

    batches: Mapped[List["Batch"]] = relationship(
        "Batch",
        back_populates="template",
        cascade="all, delete-orphan"
    )
