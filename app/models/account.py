"""People, clubs and access. Everything a club makes belongs to exactly one club."""

import time
import uuid
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# Higher numbers can do everything lower ones can
ROLES = {"volunteer": 1, "organiser": 2, "owner": 3}


def now() -> int:
    """Current time in seconds. Whole numbers compare the same way in every database."""
    return int(time.time())


class User(Base):
    """A person who can sign in."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Runs this installation: may change settings that affect every club
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[int] = mapped_column(Integer, default=now, nullable=False)


class Club(Base):
    """A workspace. Clubs never see each other's designs, batches or people."""

    __tablename__ = "clubs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    logo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # small image as a data address
    # Demo clubs are deleted once this time has passed
    expires_at: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[int] = mapped_column(Integer, default=now, nullable=False)

    @property
    def is_demo(self) -> bool:
        """Whether this is a temporary club made by "Try the demo"."""
        return self.expires_at is not None


class Membership(Base):
    """What one person may do in one club."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "club_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    club_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)

    user: Mapped[User] = relationship(User)
    club: Mapped[Club] = relationship(Club)


class LoginSession(Base):
    """A signed-in browser. Only a hash of its cookie is stored."""

    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("clubs.id", ondelete="SET NULL"), nullable=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)


class AccessLink(Base):
    """A private link that invites someone to a club or resets a password."""

    __tablename__ = "access_links"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # "invite" or "reset"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    club_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("clubs.id", ondelete="CASCADE"), nullable=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    role: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), nullable=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)
