"""Participant photos: cleaned up, matched to spreadsheet rows by file name, stored per batch."""

import base64
import io
import os
import re
import uuid
from collections import defaultdict
from typing import Any, Dict, List, Optional

import pandas as pd
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

LONGEST_SIDE = 900
MOST_BYTES = 25 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 60_000_000

# Shown on cards of people who have no photo
SILHOUETTE = "data:image/svg+xml;base64," + base64.b64encode(
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid slice">'
    b'<rect width="100" height="100" fill="#e6e9ee"/><circle cx="50" cy="38" r="17" fill="#9aa3b0"/>'
    b'<path d="M16 100c0-24 15-38 34-38s34 14 34 38z" fill="#9aa3b0"/></svg>'
).decode()


def photo_path(batch_id: uuid.UUID, row_index: int) -> str:
    """Where one person's photo is kept."""
    return os.path.join(settings.STORAGE_ROOT, "id_cards", "photos", str(batch_id), f"{int(row_index)}.jpg")


def photo_data(batch_id: uuid.UUID, row_index: int) -> str:
    """The person's photo, or the silhouette, ready to place in a design."""
    path = photo_path(batch_id, row_index)
    if not os.path.exists(path):
        return SILHOUETTE
    with open(path, "rb") as file:
        return "data:image/jpeg;base64," + base64.b64encode(file.read()).decode()


def clean_photo(contents: bytes) -> bytes:
    """Turns an upload into a small upright JPEG without hidden details such as location.

    Raises:
        ValueError: When the file isn't a readable image.
    """
    if len(contents) > MOST_BYTES:
        raise ValueError("is larger than 25 MB")
    try:
        with Image.open(io.BytesIO(contents)) as image:
            upright = ImageOps.exif_transpose(image)
            upright.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
            page = Image.new("RGB", upright.size, "white")
            if upright.mode in ("RGBA", "LA", "P"):
                upright = upright.convert("RGBA")
                page.paste(upright, mask=upright.getchannel("A"))
            else:
                page.paste(upright.convert("RGB"))
            buffer = io.BytesIO()
            page.save(buffer, "JPEG", quality=88)
            return buffer.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise ValueError("isn't an image we can read") from error


def save_photo(batch_id: uuid.UUID, row_index: int, contents: bytes) -> None:
    """Cleans and stores one photo, replacing an earlier one."""
    cleaned = clean_photo(contents)
    path = photo_path(batch_id, row_index)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(cleaned)


def _key(value: Any) -> str:
    text = "" if value is None or pd.isna(value) else str(value)
    return re.sub(r"[\W_]+", "", text.casefold())


def people(df: pd.DataFrame, mapping: Dict[str, str], skipped: List[int]) -> List[Dict[str, Any]]:
    """Everyone who will get a card, with the names their photo file may have."""
    def cell(row: pd.Series, column: Optional[str]) -> str:
        value = row.get(column) if column else None
        return "" if value is None or pd.isna(value) else str(value).strip()

    result = []
    for index, row in df.iterrows():
        if index in skipped:
            continue
        file_name = os.path.splitext(re.split(r"[\\/]", cell(row, mapping.get("photo_url")))[-1])[0]
        registration, personal = cell(row, mapping.get("registration_id")), cell(row, "Unique Participant ID")
        name = cell(row, mapping.get("name"))
        result.append({
            "row_index": int(index),
            "name": name,
            "id": personal or registration,
            # Best clue first
            "keys": [_key(clue) for clue in (file_name, personal, registration, name)],
        })
    return result


def match(file_name: str, everyone: List[Dict[str, Any]]) -> List[int]:
    """Rows whose clues equal the file name. More than one means it is ambiguous."""
    wanted = _key(os.path.splitext(file_name)[0])
    if not wanted:
        return []
    by_strength: Dict[int, List[int]] = defaultdict(list)
    for person in everyone:
        for strength, key in enumerate(person["keys"]):
            if key == wanted:
                by_strength[strength].append(person["row_index"])
    return by_strength[min(by_strength)] if by_strength else []
