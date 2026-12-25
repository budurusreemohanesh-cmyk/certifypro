"""Application settings API router."""

from typing import Any, Dict, Literal
from urllib.parse import urlparse
from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import Context, admin, organiser
from app.services.app_settings import get_app_settings, save_app_settings

router = APIRouter()


class SettingsUpdate(BaseModel):
    """Settings an organiser can change."""

    public_app_url: str
    output_dpi: Literal[150, 300, 600]

    @field_validator("public_app_url")
    @classmethod
    def check_url(cls, value: str) -> str:
        """Accepts only full web addresses, because the value is printed in QR codes."""
        value = value.strip().rstrip("/")
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.query or parsed.fragment:
            raise ValueError("Enter a full web address, such as https://cards.example.com")
        return value


@router.get("")
def read_settings(_: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Returns the current settings."""
    return get_app_settings(db)


@router.put("")
def update_settings(payload: SettingsUpdate, _: Context = Depends(admin), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Saves the settings."""
    return save_app_settings(db, payload.model_dump())
