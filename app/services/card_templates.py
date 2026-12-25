"""ID card designs uploaded as SVG files with {{PLACEHOLDER}} tags."""

import html
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.services import svg_engine
from app.services.photos import SILHOUETTE

STARTER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "starter_badge")

# Spellings we accept for each standard field, used for both spreadsheet columns
# and placeholders in uploaded designs. Compared without spaces, dots or underscores.
FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "fullname", "participantname", "studentname", "attendee", "attendeename", "nameofparticipant"],
    "team_name": ["team", "teamname", "teamsquad", "group", "squad", "projectname", "projectteam"],
    "registration_id": ["registrationid", "regid", "id", "participantid", "ticketid", "rollno", "hallticket", "regno"],
    "seat_no": ["seat", "seatno", "seatnumber", "desk", "tableno", "table", "chair", "labseat", "seat#", "deskno"],
    "role": ["role", "track", "participantrole", "type", "category", "designation", "pass", "passtype", "badgecategory"],
    "college": ["college", "university", "institution", "school", "collegename", "campus"],
    "phone": ["phone", "phonenumber", "mobile", "contact", "tel", "cell", "mobilenumber", "emergencynumber"],
    "photo_url": ["photo", "photourl", "image", "avatar", "imageurl", "picture"],
    "social_handle": ["social", "handle", "instagram", "github", "twitter", "linkedin", "socialhandle"],
    "watermark": ["watermark", "lastname", "surname", "alias"],
    "event_year": ["year", "session", "eventyear", "edition"],
}

STANDARD_LABELS = {
    "name": "Name",
    "team_name": "Team",
    "registration_id": "Registration ID",
    "seat_no": "Seat number",
    "role": "Role or pass type",
    "college": "College or organisation",
    "phone": "Phone",
    "photo_url": "Photo",
    "social_handle": "Social handle",
    "watermark": "Watermark text",
    "event_year": "Event year",
}

# Filled in by the app, never taken from the spreadsheet
COMPUTED_FIELDS = {"participant_id", "qr_code", "verification_url", "event_name", "issued_date"}

# Used when a design is uploaded without a back side
DEFAULT_BACK = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">
  <rect width="{w}" height="{h}" fill="#ffffff"/>
  <image href="{{{{QR_CODE}}}}" x="{qx}" y="{qy}" width="{qs}" height="{qs}"/>
  <text x="{cx}" y="{ty}" text-anchor="middle" font-family="Arial, sans-serif" font-size="{fs}" font-weight="700" fill="#111827">{{{{PARTICIPANT_ID}}}}</text>
  <text x="{cx}" y="{ey}" text-anchor="middle" font-family="Arial, sans-serif" font-size="{fs}" fill="#4b5563">{{{{EVENT_NAME}}}}</text>
</svg>"""


def _squash(text: str) -> str:
    return re.sub(r"[\s_.]+", "", text.lower())


def field_for(name: str) -> Optional[str]:
    """Standard field that a column header or placeholder name refers to, if any."""
    squashed = _squash(name)
    return next((field for field, aliases in FIELD_ALIASES.items() if squashed in aliases), None)


def _key_for_placeholder(placeholder: str) -> str:
    key = placeholder.lower()
    return key if key in COMPUTED_FIELDS else field_for(key) or key


def suggest_mapping(columns: List[str], field_keys: List[str]) -> Dict[str, str]:
    """Matches spreadsheet columns to template fields by name."""
    by_name = {_squash(col): col for col in columns}
    mapping: Dict[str, str] = {}
    for key in field_keys:
        for alias in FIELD_ALIASES.get(key, [_squash(key)]):
            if alias in by_name:
                mapping[key] = by_name[alias]
                break
    return mapping


def field_schema(*sides: str) -> List[Dict[str, Any]]:
    """Fields a design needs from the spreadsheet.

    A name is always required. The registration ID is always offered, even when the design
    doesn't show it, because it becomes the card's ID and is used to match photos.
    """
    keys = ["name"]
    for svg in sides:
        for placeholder in svg_engine.PLACEHOLDER_REGEX.findall(svg):
            key = _key_for_placeholder(placeholder)
            if key not in COMPUTED_FIELDS and key not in keys:
                keys.append(key)
    if "registration_id" not in keys:
        keys.append("registration_id")
    return [
        {"key": key, "label": STANDARD_LABELS.get(key) or svg_engine.humanize(key), "required": key == "name"}
        for key in keys
    ]


def card_size(svg: str) -> Tuple[int, int]:
    """Width and height of a design in its own units."""
    root = svg_engine.check_template_svg(svg)
    view_box = re.split(r"[\s,]+", (root.get("viewBox") or "").strip())
    if len(view_box) == 4:
        values = view_box[2:]
    else:
        values = [re.sub(r"[a-z%]+$", "", root.get(side) or "") for side in ("width", "height")]
    try:
        width, height = (round(float(value)) for value in values)
    except ValueError:
        width = height = 0
    if width < 1 or height < 1:
        raise ValueError("The SVG has no size. Export it again with a width and height.")
    return width, height


def build_config(front_svg: str, back_svg: Optional[str]) -> Dict[str, Any]:
    """Validates both sides and returns the columns for a new IdCardTemplate."""
    width, height = card_size(front_svg)
    if back_svg:
        card_size(back_svg)
    else:
        qr = round(min(width, height) * 0.55, 1)
        top = round(height * 0.42 - qr / 2, 1)
        font = round(min(width, height) * 0.05, 1)
        back_svg = DEFAULT_BACK.format(
            w=width, h=height, qs=qr, qx=round((width - qr) / 2, 1), qy=top, cx=width / 2,
            ty=round(top + qr + font * 2, 1), ey=round(top + qr + font * 3.8, 1), fs=font,
        )
    return {
        "orientation": "landscape" if width > height else "portrait",
        "width": width,
        "height": height,
        "field_schema": field_schema(front_svg, back_svg),
        "config": {"template_type": "custom", "front_svg": front_svg, "back_svg": back_svg},
    }


def starter_badge() -> Dict[str, Any]:
    """The neutral design that ships with the app, ready for any event."""
    sides = []
    for side in ("front", "back"):
        with open(os.path.join(STARTER_DIR, f"{side}.svg"), encoding="utf-8") as f:
            sides.append(f.read())
    return build_config(*sides)


def render(
    svg: str,
    data: Dict[str, Any],
    event_name: str,
    verification_url: str,
    qr_code: str,
    photo: Optional[str],
) -> str:
    """Replaces every placeholder in one side of a design."""
    known = {
        **data,
        "participant_id": data.get("participant_id") or "",
        "event_name": event_name,
        "verification_url": verification_url,
        "qr_code": qr_code,
        "issued_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "photo_url": photo or SILHOUETTE,
    }
    values = {
        placeholder: known.get(_key_for_placeholder(placeholder), "")
        for placeholder in svg_engine.PLACEHOLDER_REGEX.findall(svg)
    }
    return fit_text(svg_engine.render_certificate(svg, values))


def fit_text(svg: str) -> str:
    """Shrinks <text data-max-width="..."> elements whose content is too long to fit."""
    import fitz

    def shrink(match: re.Match) -> str:
        tag, limit, content = match.group(1), float(match.group(2)), html.unescape(match.group(3)).strip()
        size = re.search(r'font-size="([\d.]+)"', tag)
        if not size or not content:
            return match.group(0)
        # Bold Helvetica is slightly wider than most fonts, so this errs on the safe side
        width = fitz.get_text_length(content, fontname="hebo", fontsize=float(size.group(1)))
        if width <= limit:
            return match.group(0)
        smaller = f'font-size="{float(size.group(1)) * limit / width:.1f}"'
        return match.group(0).replace(size.group(0), smaller, 1)

    return re.sub(r'(<text\b[^>]*\bdata-max-width="([\d.]+)"[^>]*>)([^<]*)</text>', shrink, svg)
