"""Unit tests for app.config Settings class."""

from pathlib import Path
from app.config import Settings


def test_settings_default_values() -> None:
    """Verify that default settings values match expected application defaults."""
    custom_settings = Settings()
    assert custom_settings.STORAGE_ROOT == "./storage"
    assert custom_settings.OUTPUT_DPI == 300
    assert custom_settings.MAX_UPLOAD_SIZE_MB == 50
    assert ".svg" in custom_settings.ALLOWED_TEMPLATE_EXTENSIONS
    assert ".csv" in custom_settings.ALLOWED_DATA_EXTENSIONS
    assert ".xlsx" in custom_settings.ALLOWED_DATA_EXTENSIONS
    assert custom_settings.LOG_LEVEL == "INFO"


def test_settings_derived_paths(tmp_path: Path) -> None:
    """Verify that derived path properties correctly resolve relative to STORAGE_ROOT.

    Args:
        tmp_path: Pytest temporary directory fixture.
    """
    storage_dir = str(tmp_path / "custom_storage")
    custom_settings = Settings(STORAGE_ROOT=storage_dir)

    assert custom_settings.templates_dir == str(Path(storage_dir) / "templates")
    assert custom_settings.data_dir == str(Path(storage_dir) / "data")
    assert custom_settings.output_svg_dir == str(Path(storage_dir) / "output" / "svg")
    assert custom_settings.output_pdf_dir == str(Path(storage_dir) / "output" / "pdf")
    assert custom_settings.output_png_dir == str(Path(storage_dir) / "output" / "png")
    assert custom_settings.output_zip_dir == str(Path(storage_dir) / "output" / "zip")
