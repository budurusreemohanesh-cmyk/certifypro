"""Attendance records made by scanning cards at the door."""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.account import now


class CheckIn(Base):
    """One person's arrival. The unique card stops the same card being counted twice."""

    __tablename__ = "check_ins"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    card_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("participant_cards.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("id_card_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    checked_in_at: Mapped[int] = mapped_column(Integer, default=now, nullable=False)
    checked_in_by: Mapped[str] = mapped_column(String(120), nullable=False)
