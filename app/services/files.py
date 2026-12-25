"""Shared helpers for spreadsheets, stored files and downloads."""

import hashlib
import io
import os
import re
import tempfile
from typing import Any, Callable, Dict, List, Union

import pandas as pd

import pdf_export
from app.config import settings
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask


def read_table(source: Union[str, bytes], ext: str) -> pd.DataFrame:
    """Reads a CSV or Excel file as text.

    Everything stays text so phone and roll numbers keep their leading zeros, and
    headers are trimmed so "Name " still matches the column "Name".
    """
    def open_source() -> Any:
        return io.BytesIO(source) if isinstance(source, bytes) else source

    if ext.lower() == ".csv":
        try:
            df = pd.read_csv(open_source(), dtype=str, encoding="utf-8-sig")
        except UnicodeDecodeError:
            # Excel on Windows saves plain "CSV" files in this encoding
            df = pd.read_csv(open_source(), dtype=str, encoding="cp1252")
    else:
        df = pd.read_excel(open_source(), dtype=str)

    df.columns = [str(col).strip() for col in df.columns]
    return df


def sample_records(df: pd.DataFrame, limit: int = 5) -> List[Dict[str, Any]]:
    """First rows of a table as plain dictionaries, for previews."""
    return [
        {
            "row_index": int(idx),
            "data": {col: "" if pd.isna(row[col]) else str(row[col]).strip() for col in df.columns},
        }
        for idx, row in df.head(limit).iterrows()
    ]


def safe_filename(value: str) -> str:
    """Turns an ID such as '22A91/CSE/07' into a file name that stays in its folder."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip(".")
    if cleaned == value and len(value) <= 100:
        return value
    # The hash keeps two different IDs from sharing one file after cleaning
    return f"{cleaned[:80]}-{hashlib.sha1(value.encode('utf-8')).hexdigest()[:8]}"


def slugify(value: str, fallback: str = "event") -> str:
    """Readable, filesystem-safe version of an event name."""
    return re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-")[:60] or fallback


def send_thumbnail(design_id: Any, version: Any, draw: Callable[[], str]) -> FileResponse:
    """A small picture of a design, drawn once per version and then kept."""
    path = os.path.join(settings.STORAGE_ROOT, "thumbnails", f"{design_id}-{int(version.timestamp())}.jpg")
    if not os.path.exists(path):
        pdf_export.thumbnail(draw(), path)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


def send_temporary_file(build: Callable[[str], Any], filename: str, media_type: str) -> FileResponse:
    """Builds a download in a temporary file and deletes it once it has been sent.

    Exports can be gigabytes, so keeping every one would quietly fill the disk.
    """
    handle, path = tempfile.mkstemp(suffix=os.path.splitext(filename)[1])
    os.close(handle)
    try:
        build(path)
    except Exception:
        os.remove(path)
        raise
    return FileResponse(path, media_type=media_type, filename=filename, background=BackgroundTask(os.remove, path))
