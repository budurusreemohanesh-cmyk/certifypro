"""Reads and writes the settings that organisers can change in the app."""

from typing import Any, Dict, Optional
from urllib.parse import quote
from sqlalchemy.orm import Session

from app.config import settings
from app.models.app_setting import AppSetting


def get_app_settings(db: Session) -> Dict[str, Any]:
    """Returns saved settings, falling back to the environment defaults."""
    saved = {row.key: row.value for row in db.query(AppSetting).all()}
    return {
        "public_app_url": saved.get("public_app_url", settings.PUBLIC_APP_URL).rstrip("/"),
        "output_dpi": int(saved.get("output_dpi", settings.OUTPUT_DPI)),
    }


def save_app_settings(db: Session, values: Dict[str, Any]) -> Dict[str, Any]:
    """Saves the given settings and returns the full current set."""
    for key, value in values.items():
        db.merge(AppSetting(key=key, value=str(value)))
    db.commit()
    return get_app_settings(db)


def learn_address(db: Session, origin: Optional[str]) -> None:
    """Points links to where the site is being used, unless somebody has already chosen an address."""
    chosen = settings.PUBLIC_APP_URL != type(settings).model_fields["PUBLIC_APP_URL"].default
    if origin and origin.startswith(("http://", "https://")) and not chosen and not db.get(AppSetting, "public_app_url"):
        save_app_settings(db, {"public_app_url": origin})


def verification_url(public_app_url: str, credential_id: str) -> str:
    """Address of the public page that verifies one card or certificate."""
    return f"{public_app_url.rstrip('/')}/verify/{quote(credential_id, safe='')}"
