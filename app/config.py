"""Application configuration settings using Pydantic Settings."""

import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration class reading environment variables from .env."""

    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/certifypro"
    STORAGE_ROOT: str = "./storage"
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_TEMPLATE_EXTENSIONS: List[str] = [".svg"]
    ALLOWED_DATA_EXTENSIONS: List[str] = [".csv", ".xlsx"]
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    OUTPUT_DPI: int = 300
    LOG_LEVEL: str = "INFO"
    COMPUTED_FIELD_KEYS: List[str] = [
        "CERTIFICATE_ID", "ISSUED_DATE", "VERIFICATION_URL", "QR_CODE", "EVENT_NAME"
    ]
    CERTIFICATE_ID_FORMAT: str = "{event_slug}-{year}-{index:06d}"
    FIELD_KEY_CERTIFICATE_ID: str = "CERTIFICATE_ID"
    FIELD_KEY_ISSUED_DATE: str = "ISSUED_DATE"
    FIELD_KEY_VERIFICATION_URL: str = "VERIFICATION_URL"
    # Web address people open to check a card or certificate. Used in QR codes and
    # links until a different one is saved on the Settings page.
    PUBLIC_APP_URL: str = "http://localhost:5173"

    # Accounts. When login is off, everyone who can reach the app shares one workspace and
    # sees everything in it. Turn it on before the app can be reached from the internet.
    LOGIN_REQUIRED: bool = False
    ALLOW_SIGNUP: bool = True
    # Shows "Try the demo": a private club with made-up people, deleted after a day
    DEMO_ENABLED: bool = False

    # Outgoing email. Sending is switched off while SMTP_HOST is empty.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_SECURITY: str = "starttls"  # "starttls", "ssl" or "none"
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    FAILED_CERTIFICATE_PREFIX: str = "FAIL"
    DEFAULT_EVENT_SLUG: str = "EVENT"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def templates_dir(self) -> str:
        """Returns derived path for template uploads."""
        return os.path.join(self.STORAGE_ROOT, "templates")

    @property
    def data_dir(self) -> str:
        """Returns derived path for data file uploads."""
        return os.path.join(self.STORAGE_ROOT, "data")

    @property
    def output_svg_dir(self) -> str:
        """Returns derived path for rendered SVG output."""
        return os.path.join(self.STORAGE_ROOT, "output", "svg")

    @property
    def output_pdf_dir(self) -> str:
        """Returns derived path for exported PDF output."""
        return os.path.join(self.STORAGE_ROOT, "output", "pdf")

    @property
    def output_png_dir(self) -> str:
        """Returns derived path for exported PNG output."""
        return os.path.join(self.STORAGE_ROOT, "output", "png")

    @property
    def output_zip_dir(self) -> str:
        """Returns derived path for generated zip bundles."""
        return os.path.join(self.STORAGE_ROOT, "output", "zip")


settings = Settings()
