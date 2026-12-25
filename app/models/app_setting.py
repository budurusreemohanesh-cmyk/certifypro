"""Key/value application settings that can be changed from the Settings page."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


class AppSetting(Base):
    """A single saved setting. Missing rows fall back to app.config defaults."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
