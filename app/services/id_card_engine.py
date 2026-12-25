"""Hackathon ID Card Generation & Rendering Engine.

Recreates the official GDG / InnoHacks ID badge design (Front and Back) with
vector precision, dynamic participant placeholders, QR codes with Google-colored
corner brackets, photo clipping/fallbacks, landscape & portrait support, and multi-card A4 print sheet layouts.
"""

import os
import re
import html
import base64
import io
import logging
from typing import Dict, Any, List, Optional, Tuple
import qrcode
from PIL import Image

import pdf_export
from app.services import card_templates

logger = logging.getLogger("certifypro.id_card_engine")


# Default badge dimensions in pixels (54mm x 92mm aspect ratio at 10px/mm)
PORTRAIT_WIDTH = 540
PORTRAIT_HEIGHT = 920

LANDSCAPE_WIDTH = 920
LANDSCAPE_HEIGHT = 540

# InnoHacks 2.0 Official Pass dimensions (viewBox 0 0 288 432)
INNOHACKS_WIDTH = 288
INNOHACKS_HEIGHT = 432

_INNOHACKS_FRONT_CACHE: Optional[str] = None
_INNOHACKS_BACK_CACHE: Optional[str] = None


def get_innohacks_template_paths() -> Tuple[Optional[str], Optional[str]]:
    """Returns absolute paths to 8.svg (front) and 9.svg (back)."""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(current_dir, "..", "..", "id cards"),
        os.path.join(current_dir, "..", "..", "storage", "templates", "id_cards"),
        os.path.abspath("id cards"),
        os.path.join(os.getcwd(), "id cards"),
    ]
    for folder in candidates:
        f = os.path.normpath(os.path.join(folder, "8.svg"))
        b = os.path.normpath(os.path.join(folder, "9.svg"))
        if os.path.exists(f) and os.path.exists(b):
            return f, b
    return None, None


def load_innohacks_template_svg(side: str = "front") -> str:
    """Loads and caches the raw SVG markup of 8.svg (front) or 9.svg (back)."""
    global _INNOHACKS_FRONT_CACHE, _INNOHACKS_BACK_CACHE
    if side == "front" and _INNOHACKS_FRONT_CACHE:
        return _INNOHACKS_FRONT_CACHE
    if side == "back" and _INNOHACKS_BACK_CACHE:
        return _INNOHACKS_BACK_CACHE

    front_path, back_path = get_innohacks_template_paths()
    target_path = front_path if side == "front" else back_path

    if not target_path or not os.path.exists(target_path):
        raise FileNotFoundError(f"InnoHacks ID card template '{side}' SVG not found on disk.")

    with open(target_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Ensure responsive styling on root SVG tag
    if "style=" not in content[:300]:
        content = content.replace("<svg ", '<svg style="width: 100%; height: 100%; display: block;" ', 1)

    if side == "front":
        _INNOHACKS_FRONT_CACHE = content
    else:
        _INNOHACKS_BACK_CACHE = content

    return content


def generate_innohacks_front_svg(data: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> str:
    """Renders the official InnoHacks 2.0 pass front (8.svg) with participant details."""
    base_svg = load_innohacks_template_svg("front")

    name = str(data.get("name") or data.get("full_name") or "PARTICIPANT NAME").strip()
    name_display = clean_xml_text(name.upper())

    team = str(data.get("team_name") or data.get("team") or "").strip()
    team_display = clean_xml_text(team.upper())

    reg_id = str(data.get("registration_id") or data.get("participant_id") or "INNO26-0001").strip()
    reg_id_display = clean_xml_text(reg_id.upper())

    seat = str(data.get("seat_no") or data.get("seat") or "").strip()
    seat_display = clean_xml_text(seat.upper())

    role = str(data.get("role") or data.get("pass_type") or "").strip()
    role_display = clean_xml_text(role.upper())

    font_family = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

    # Optional role overlay if custom pass type is specified (e.g. MENTOR PASS, ORGANIZER PASS)
    role_overlay = ""
    if role_display and role_display not in ("PARTICIPANT PASS", "PARTICIPANT"):
        pass_text = role_display if "PASS" in role_display else f"{role_display} PASS"
        role_overlay = f"""
        <!-- Custom Role Banner Overlay -->
        <rect x="61" y="152" width="168" height="21" fill="#02215B"/>
        <text x="144" y="167.5" text-anchor="middle" font-family="{font_family}" font-size="{min(14, 210 / max(len(pass_text), 1)):.1f}" font-weight="900" fill="#FFFFFF" letter-spacing="1">
          {clean_xml_text(pass_text)}
        </text>
        """

    overlay = f"""
    <!-- Dynamic Participant Fields Overlay for InnoHacks 2.0 -->
    <!-- Participant: {clean_xml_text(name)} | Role: {clean_xml_text(role)} -->
    <g id="innohacks-dynamic-overlay" data-participant-name="{clean_xml_text(name)}" data-role="{clean_xml_text(role)}">
      {role_overlay}
      <!-- Name in Box (x=68, y=211) -->
      <text data-max-width="165" x="68" y="211" font-family="{font_family}" font-size="11.5" font-weight="800" fill="#0A1E3F" letter-spacing="0.3">
        {name_display}
      </text>

      <!-- Team Name in Box (x=68, y=247.5) -->
      <text data-max-width="165" x="68" y="247.5" font-family="{font_family}" font-size="10.5" font-weight="700" fill="#0A1E3F" letter-spacing="0.3">
        {team_display}
      </text>

      <!-- Registration ID in Box (x=68, y=283) -->
      <text data-max-width="54" x="68" y="283" font-family="{font_family}" font-size="10" font-weight="700" fill="#0A1E3F" letter-spacing="0.5">
        {reg_id_display}
      </text>

      <!-- Seat No. in Box (x=196, y=283) -->
      <text data-max-width="50" x="196" y="283" font-family="{font_family}" font-size="10" font-weight="700" fill="#0A1E3F" letter-spacing="0.5">
        {seat_display}
      </text>
    </g>
    """

    return base_svg.replace("</svg>", f"{card_templates.fit_text(overlay)}\n</svg>")


def generate_innohacks_back_svg(data: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> str:
    """Renders the official InnoHacks 2.0 pass back (9.svg) with QR code & event info."""
    base_svg = load_innohacks_template_svg("back")
    cfg = config or {}

    # The ID under the QR code must be the one the verification page knows. A registration ID
    # can belong to a whole team.
    reg_id = str(data.get("participant_id") or data.get("registration_id") or "INNO26-0001").strip()
    phone = str(data.get("phone") or "").strip()

    verification_url = cfg.get("verification_url") or f"https://certifypro.local/verify/id-card/{reg_id}"
    qr_data_uri = generate_qr_code_data_uri(verification_url)

    font_family = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

    # QR dimensions inside the blue bracket box: center (144, 134), size 108
    qx, qy, qs = 90, 80, 108

    phone_overlay = ""
    # Only override phone if custom phone is provided and differs from default in 9.svg
    clean_p = phone.replace(" ", "").replace("+91", "").replace("-", "")
    if clean_p and clean_p != "9876543219":
        phone_esc = clean_xml_text(phone)
        phone_overlay = f"""
        <!-- Override Phone Number only if customized -->
        <rect x="103" y="249" width="96" height="14" fill="#F5F9FF"/>
        <text x="105.5" y="261" font-family="{font_family}" font-size="13" font-weight="800" fill="#021C4F">
          {phone_esc}
        </text>
        """

    overlay = f"""
    <!-- Dynamic QR Pass Overlay for InnoHacks 2.0 -->
    <!-- Registration ID: {clean_xml_text(reg_id)} -->
    <g id="innohacks-qr-overlay" data-registration-id="{clean_xml_text(reg_id)}">
      <image href="{qr_data_uri}" x="{qx}" y="{qy}" width="{qs}" height="{qs}" preserveAspectRatio="xMidYMid meet"/>
      <!-- Printed ID underneath QR scanning box -->
      <text x="144" y="201" text-anchor="middle" font-family="{font_family}" font-size="7.5" font-weight="700" fill="#0A1E3F" letter-spacing="1">
        {clean_xml_text(reg_id.upper())}
      </text>
      {phone_overlay}
    </g>
    """

    return base_svg.replace("</svg>", f"{overlay}\n</svg>")



# Google brand color palette
COLOR_GOOGLE_BLUE = "#4285F4"
COLOR_GOOGLE_RED = "#EA4335"
COLOR_GOOGLE_YELLOW = "#FBBC04"
COLOR_GOOGLE_GREEN = "#34A853"
COLOR_DARK_PILL = "#202124"
COLOR_TEXT_MAIN = "#202124"
COLOR_TEXT_MUTED = "#5F6368"
COLOR_DOT = "#9AA0A6"
COLOR_BG_ACCENT = "#F1F3F4"


def clean_xml_text(text: Any) -> str:
    """Escapes XML/HTML characters for safe SVG text embedding."""
    if text is None:
        return ""
    return html.escape(str(text).strip(), quote=True)


def generate_qr_code_data_uri(payload: str) -> str:
    """Generates a high-contrast QR code PNG and returns it as a Base64 data URI."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=1,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    b64_str = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{b64_str}"


def photo_to_data_uri(photo_source: Optional[str]) -> Optional[str]:
    """Accepts only photos the app has already loaded, never file paths or web addresses."""
    return photo_source if photo_source and photo_source.startswith("data:image/") else None


def render_custom_card(data: Dict[str, Any], cfg: Dict[str, Any], side: str) -> str:
    """Fills an uploaded design with one participant's details."""
    return card_templates.render(
        cfg[f"{side}_svg"],
        data,
        event_name=cfg.get("event_name") or "",
        verification_url=cfg.get("verification_url") or "",
        qr_code=generate_qr_code_data_uri(cfg.get("verification_url") or "sample"),
        photo=photo_to_data_uri(data.get("photo_url")),
    )


def generate_id_card_front_svg(data: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> str:
    """Generates the front side SVG of the GDG / InnoHacks Hackathon ID Card."""
    cfg = config or {}
    template_type = cfg.get("template_type") or cfg.get("template_id") or "innohacks_2"
    if template_type == "custom":
        return render_custom_card(data, cfg, "front")

    # Route to InnoHacks 2.0 pass (8.svg) if available and not specifically requested as GDG badge
    front_p, _ = get_innohacks_template_paths()
    if front_p and template_type not in ("gdg_minimal", "gdg_badge", "gdg_innohacks_official"):
        return generate_innohacks_front_svg(data, cfg)

    orientation = cfg.get("orientation", "portrait").lower()
    
    if orientation == "landscape":
        return _generate_front_landscape_svg(data, cfg)

    width = cfg.get("width", PORTRAIT_WIDTH)
    height = cfg.get("height", PORTRAIT_HEIGHT)

    # Dynamic participant fields
    name = str(data.get("name") or "PARTICIPANT").strip()
    display_first_name = name.split()[0].upper() if name else "PARTICIPANT"
    role = str(data.get("role") or "Participant").strip()
    
    # Watermark text (surname or handle)
    watermark_word = str(data.get("watermark") or (name.split()[-1] if len(name.split()) > 1 else name)).upper()
    photo_uri = photo_to_data_uri(data.get("photo_url") or data.get("photo"))

    # Event branding options
    brand_title = clean_xml_text(cfg.get("brand_title") or "Google Developer Groups")
    brand_sub1 = clean_xml_text(cfg.get("brand_sub1") or "On Campus")
    # The organisation's name in three colours: first two words, middle, last word
    words = clean_xml_text(cfg.get("brand_sub2") or "Your College Name, City").split()
    brand_start, brand_middle, brand_end = " ".join(words[:2]), " ".join(words[2:-1]), " ".join(words[2:][-1:])

    # Dot matrices
    top_dots = []
    for row in range(7):
        for col in range(4):
            cx = 24 + col * 26
            cy = 28 + row * 26
            top_dots.append(f'<circle cx="{cx}" cy="{cy}" r="3" fill="{COLOR_DOT}"/>')
    top_dots_svg = "\n    ".join(top_dots)

    bottom_dots = []
    for row in range(4):
        for col in range(7):
            cx = 320 + col * 26
            cy = 800 + row * 26
            bottom_dots.append(f'<circle cx="{cx}" cy="{cy}" r="3" fill="{COLOR_DOT}"/>')
    bottom_dots_svg = "\n    ".join(bottom_dots)

    # Watermark text repeated behind photo (4 rows)
    watermark_lines = []
    watermark_esc = clean_xml_text(watermark_word)
    for y_pos in [410, 480, 550, 620]:
        watermark_lines.append(
            f'<text x="270" y="{y_pos}" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" '
            f'font-size="64" font-weight="900" fill="none" stroke="#CBD5E1" stroke-width="2" '
            f'letter-spacing="3">{watermark_esc}</text>'
        )
    watermark_svg = "\n    ".join(watermark_lines)

    # Participant Photo or Fallback Avatar
    if photo_uri:
        photo_element = (
            f'<image href="{photo_uri}" x="100" y="270" width="340" height="340" '
            f'preserveAspectRatio="xMidYMid slice" clip-path="url(#photo-clip)"/>'
        )
    else:
        # Vector fallback avatar
        photo_element = (
            f'<g clip-path="url(#photo-clip)">'
            f'  <circle cx="270" cy="420" r="140" fill="{COLOR_BG_ACCENT}"/>'
            f'  <circle cx="270" cy="380" r="54" fill="{COLOR_DOT}"/>'
            f'  <path d="M 180,510 C 180,440 360,440 360,510 Z" fill="{COLOR_DOT}"/>'
            f'</g>'
        )

    # Font size calculation for long names
    name_display = clean_xml_text(display_first_name)
    font_size = 38
    if len(name_display) > 9:
        font_size = 30
    if len(name_display) > 13:
        font_size = 24

    role_display = clean_xml_text(role)
    role_font_size = 28
    if len(role_display) > 20:
        role_font_size = 22

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="width: 100%; height: 100%; display: block;">
  <defs>
    <clipPath id="card-clip">
      <rect width="{width}" height="{height}" rx="28"/>
    </clipPath>
    <clipPath id="photo-clip">
      <rect x="90" y="270" width="360" height="340" rx="32"/>
    </clipPath>
  </defs>

  <g clip-path="url(#card-clip)">
    <!-- Card White Base -->
    <rect width="{width}" height="{height}" fill="#FFFFFF"/>

    <!-- Top Left Gray Corner Curve -->
    <path d="M 0,0 L 200,0 C 200,110 110,200 0,200 Z" fill="{COLOR_BG_ACCENT}"/>

    <!-- Top Left Dot Matrix -->
    {top_dots_svg}

    <!-- Top Right Concentric Google Yellow Arc -->
    <path d="M {width-10},0 A 130 130 0 0 1 {width} 130" fill="none" stroke="{COLOR_GOOGLE_YELLOW}" stroke-width="48" stroke-linecap="round"/>
    <path d="M {width-10},0 A 70 70 0 0 1 {width} 70" fill="none" stroke="{COLOR_GOOGLE_YELLOW}" stroke-width="24" stroke-linecap="round"/>

    <!-- Center GDG Bracket Icon -->
    <g transform="translate(210, 130)">
      <!-- Left Angle < (Red top, Blue bottom) -->
      <path d="M 44,12 L 18,36" fill="none" stroke="{COLOR_GOOGLE_RED}" stroke-width="17" stroke-linecap="round"/>
      <path d="M 18,36 L 44,60" fill="none" stroke="{COLOR_GOOGLE_BLUE}" stroke-width="17" stroke-linecap="round"/>

      <!-- Right Angle > (Green top, Yellow bottom) -->
      <path d="M 76,12 L 102,36" fill="none" stroke="{COLOR_GOOGLE_GREEN}" stroke-width="17" stroke-linecap="round"/>
      <path d="M 102,36 L 76,60" fill="none" stroke="{COLOR_GOOGLE_YELLOW}" stroke-width="17" stroke-linecap="round"/>
    </g>

    <!-- Branding Text Header -->
    <text x="270" y="235" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="28" font-weight="800" fill="{COLOR_TEXT_MAIN}" letter-spacing="-0.5">
      {brand_title}
    </text>
    <text x="270" y="260" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="14" font-weight="600">
      <tspan fill="{COLOR_GOOGLE_BLUE}">{brand_sub1} • </tspan>
      <tspan fill="{COLOR_GOOGLE_RED}">{brand_start} </tspan>
      <tspan fill="{COLOR_GOOGLE_GREEN}">{brand_middle} </tspan>
      <tspan fill="{COLOR_GOOGLE_YELLOW}">{brand_end}</tspan>
    </text>

    <!-- Outlined Watermark Text Rows -->
    {watermark_svg}

    <!-- Participant Photo / Avatar -->
    {photo_element}

    <!-- Dark Name Badge Container -->
    <rect x="50" y="615" width="440" height="88" rx="44" fill="{COLOR_DARK_PILL}"/>
    <text x="270" y="672" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="{font_size}" font-weight="800" fill="#FFFFFF" letter-spacing="2">
      {name_display}
    </text>

    <!-- Role Title Text -->
    <text x="270" y="746" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="{role_font_size}" font-weight="700" fill="{COLOR_TEXT_MAIN}">
      {role_display}
    </text>

    <!-- Bottom Left Google Green Angles (Concentric) -->
    <path d="M 0,795 L 85,795 A 20 20 0 0 1 105,815 L 105,920" fill="none" stroke="{COLOR_GOOGLE_GREEN}" stroke-width="32" stroke-linejoin="round"/>
    <path d="M 0,855 L 42,855 A 14 14 0 0 1 56,869 L 56,920" fill="none" stroke="{COLOR_GOOGLE_GREEN}" stroke-width="18" stroke-linejoin="round"/>

    <!-- Bottom Right Gray Background Shape & Dots -->
    <path d="M {width-220},{height} C {width-220},{height-120} {width-120},{height-220} {width},{height-220} L {width},{height} Z" fill="{COLOR_BG_ACCENT}"/>
    {bottom_dots_svg}

    <!-- Card Outer Border -->
    <rect width="{width}" height="{height}" rx="28" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>
  </g>
</svg>"""


def _generate_front_landscape_svg(data: Dict[str, Any], cfg: Dict[str, Any]) -> str:
    """Generates the landscape orientation front SVG."""
    width = cfg.get("width", LANDSCAPE_WIDTH)
    height = cfg.get("height", LANDSCAPE_HEIGHT)

    name = str(data.get("name") or "PARTICIPANT").strip()
    role = str(data.get("role") or "Participant").strip()
    brand_title = clean_xml_text(cfg.get("brand_title") or "Google Developer Groups")
    brand_sub = clean_xml_text(cfg.get("brand_sub1") or "On Campus")
    photo_uri = photo_to_data_uri(data.get("photo_url") or data.get("photo"))

    name_display = clean_xml_text(name.upper())
    role_display = clean_xml_text(role)

    # Photo element
    if photo_uri:
        photo_el = f'<image href="{photo_uri}" x="60" y="110" width="300" height="320" preserveAspectRatio="xMidYMid slice" clip-path="url(#land-clip)"/>'
    else:
        photo_el = f'<g clip-path="url(#land-clip)"><rect x="60" y="110" width="300" height="320" fill="{COLOR_BG_ACCENT}"/><circle cx="210" cy="230" r="70" fill="{COLOR_DOT}"/><path d="M 120,380 C 120,290 300,290 300,380 Z" fill="{COLOR_DOT}"/></g>'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="width: 100%; height: 100%; display: block;">
  <defs>
    <clipPath id="land-card-clip"><rect width="{width}" height="{height}" rx="28"/></clipPath>
    <clipPath id="land-clip"><rect x="60" y="110" width="300" height="320" rx="24"/></clipPath>
  </defs>
  <g clip-path="url(#land-card-clip)">
    <rect width="{width}" height="{height}" fill="#FFFFFF"/>
    <!-- Top Bar Brand -->
    <rect x="0" y="0" width="{width}" height="80" fill="{COLOR_BG_ACCENT}"/>
    <text x="50" y="48" font-family="system-ui, sans-serif" font-size="24" font-weight="800" fill="{COLOR_TEXT_MAIN}">{brand_title} - <tspan fill="{COLOR_GOOGLE_BLUE}">{brand_sub}</tspan></text>
    {photo_el}
    <!-- Right side participant details -->
    <rect x="400" y="150" width="460" height="76" rx="38" fill="{COLOR_DARK_PILL}"/>
    <text x="630" y="200" text-anchor="middle" font-family="system-ui, sans-serif" font-size="32" font-weight="800" fill="#FFFFFF">{name_display}</text>
    <text x="630" y="270" text-anchor="middle" font-family="system-ui, sans-serif" font-size="26" font-weight="700" fill="{COLOR_GOOGLE_BLUE}">{role_display}</text>
    <text x="630" y="340" text-anchor="middle" font-family="system-ui, sans-serif" font-size="20" font-weight="600" fill="{COLOR_TEXT_MUTED}">ID: {clean_xml_text(data.get("participant_id") or "INNO26-P-000001")}</text>
    <rect width="{width}" height="{height}" rx="28" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>
  </g>
</svg>"""


def generate_id_card_back_svg(data: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> str:
    """Generates the back side SVG of the Hackathon ID Card with QR code."""
    cfg = config or {}
    template_type = cfg.get("template_type") or cfg.get("template_id") or "innohacks_2"
    if template_type == "custom":
        return render_custom_card(data, cfg, "back")

    # Route to InnoHacks 2.0 pass back (9.svg) if available and not specifically requested as GDG badge
    _, back_p = get_innohacks_template_paths()
    if back_p and template_type not in ("gdg_minimal", "gdg_badge", "gdg_innohacks_official"):
        return generate_innohacks_back_svg(data, cfg)

    orientation = cfg.get("orientation", "portrait").lower()
    
    if orientation == "landscape":
        return _generate_back_landscape_svg(data, cfg)

    width = cfg.get("width", PORTRAIT_WIDTH)
    height = cfg.get("height", PORTRAIT_HEIGHT)

    event_year = clean_xml_text(cfg.get("event_year") or data.get("event_year") or "2025–2026")
    participant_id = clean_xml_text(data.get("participant_id") or "INNO26-P-000001")
    phone = clean_xml_text(data.get("phone") or "")
    team_name = clean_xml_text(data.get("team_name") or "")
    college = clean_xml_text(data.get("college") or "")
    social_handle = clean_xml_text(data.get("social_handle") or data.get("instagram") or cfg.get("social_handle") or "your_club")

    # Format secondary line (Phone or Team / College)
    if phone:
        secondary_line = f"Ph : {phone}"
    elif team_name:
        secondary_line = f"Team : {team_name}"
    elif college:
        secondary_line = f"College : {college}"
    else:
        secondary_line = f"Verified Attendee"

    # Verification URL for QR code
    verification_url = cfg.get("verification_url") or f"https://certifypro.local/verify/id-card/{participant_id}"
    qr_data_uri = generate_qr_code_data_uri(verification_url)

    # 4 Colored Corner Brackets surrounding the QR Code
    qx, qy, qs = 140, 390, 260
    arm = 42
    sw = 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="width: 100%; height: 100%; display: block;">
  <defs>
    <clipPath id="back-card-clip">
      <rect width="{width}" height="{height}" rx="28"/>
    </clipPath>
  </defs>

  <g clip-path="url(#back-card-clip)">
    <!-- Card White Base -->
    <rect width="{width}" height="{height}" fill="#FFFFFF"/>

    <!-- Top Left Gray Corner Curve -->
    <path d="M 0,0 L 0,260 C 90,240 180,140 200,0 Z" fill="{COLOR_BG_ACCENT}"/>

    <!-- Event Session / Year -->
    <text x="270" y="190" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="44" font-weight="800" fill="{COLOR_TEXT_MAIN}" letter-spacing="1">
      {event_year}
    </text>

    <!-- Participant Unique ID -->
    <text x="270" y="300" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="25" font-weight="800" fill="{COLOR_TEXT_MAIN}" letter-spacing="1">
      ID : {participant_id}
    </text>

    <!-- Secondary Line (Phone / Team / College) -->
    <text x="270" y="345" text-anchor="middle" font-family="system-ui, -apple-system, sans-serif" font-size="23" font-weight="700" fill="{COLOR_TEXT_MAIN}">
      {secondary_line}
    </text>

    <!-- QR Code Image -->
    <image href="{qr_data_uri}" x="{qx+14}" y="{qy+14}" width="{qs-28}" height="{qs-28}" preserveAspectRatio="xMidYMid meet"/>

    <!-- 4 Google Colored Corner Brackets -->
    <!-- Top Left (Red) -->
    <path d="M {qx},{qy+arm} L {qx},{qy} L {qx+arm},{qy}" fill="none" stroke="{COLOR_GOOGLE_RED}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>
    <!-- Top Right (Green) -->
    <path d="M {qx+qs-arm},{qy} L {qx+qs},{qy} L {qx+qs},{qy+arm}" fill="none" stroke="{COLOR_GOOGLE_GREEN}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>
    <!-- Bottom Left (Blue) -->
    <path d="M {qx},{qy+qs-arm} L {qx},{qy+qs} L {qx+arm},{qy+qs}" fill="none" stroke="{COLOR_GOOGLE_BLUE}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>
    <!-- Bottom Right (Yellow) -->
    <path d="M {qx+qs-arm},{qy+qs} L {qx+qs},{qy+qs} L {qx+qs},{qy+qs-arm}" fill="none" stroke="{COLOR_GOOGLE_YELLOW}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>

    <!-- Bottom Social Handle / Link -->
    <g transform="translate(190, 800)">
      <!-- Instagram / Camera Icon -->
      <rect x="0" y="0" width="30" height="30" rx="8" fill="none" stroke="{COLOR_TEXT_MUTED}" stroke-width="2.5"/>
      <circle cx="15" cy="15" r="7" fill="none" stroke="{COLOR_TEXT_MUTED}" stroke-width="2.5"/>
      <circle cx="22" cy="7.5" r="1.5" fill="{COLOR_TEXT_MUTED}"/>
      <!-- Handle Text -->
      <text x="40" y="22" font-family="system-ui, -apple-system, sans-serif" font-size="23" font-weight="700" fill="{COLOR_TEXT_MAIN}">
        {social_handle}
      </text>
    </g>

    <!-- Bottom Right Gray Corner Curve -->
    <path d="M {width-240},{height} C {width-180},{height-90} {width-90},{height-180} {width},{height-180} L {width},{height} Z" fill="{COLOR_BG_ACCENT}"/>

    <!-- Card Outer Border -->
    <rect width="{width}" height="{height}" rx="28" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>
  </g>
</svg>"""


def _generate_back_landscape_svg(data: Dict[str, Any], cfg: Dict[str, Any]) -> str:
    """Generates the landscape orientation back SVG."""
    width = cfg.get("width", LANDSCAPE_WIDTH)
    height = cfg.get("height", LANDSCAPE_HEIGHT)

    event_year = clean_xml_text(cfg.get("event_year") or data.get("event_year") or "2025–2026")
    participant_id = clean_xml_text(data.get("participant_id") or "INNO26-P-000001")
    phone = clean_xml_text(data.get("phone") or "")
    social_handle = clean_xml_text(data.get("social_handle") or data.get("instagram") or cfg.get("social_handle") or "your_club")

    verification_url = cfg.get("verification_url") or f"https://certifypro.local/verify/id-card/{participant_id}"
    qr_data_uri = generate_qr_code_data_uri(verification_url)

    qx, qy, qs = 600, 140, 260
    arm, sw = 40, 8

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" style="width: 100%; height: 100%; display: block;">
  <defs><clipPath id="back-land-clip"><rect width="{width}" height="{height}" rx="28"/></clipPath></defs>
  <g clip-path="url(#back-land-clip)">
    <rect width="{width}" height="{height}" fill="#FFFFFF"/>
    <!-- Left text side -->
    <text x="80" y="160" font-family="system-ui, sans-serif" font-size="44" font-weight="800" fill="{COLOR_TEXT_MAIN}">{event_year}</text>
    <text x="80" y="240" font-family="system-ui, sans-serif" font-size="28" font-weight="800" fill="{COLOR_TEXT_MAIN}">ID : {participant_id}</text>
    <text x="80" y="290" font-family="system-ui, sans-serif" font-size="24" font-weight="600" fill="{COLOR_TEXT_MUTED}">{f"Ph : {phone}" if phone else "Official Hackathon Pass"}</text>
    <text x="80" y="420" font-family="system-ui, sans-serif" font-size="22" font-weight="700" fill="{COLOR_GOOGLE_BLUE}">@{social_handle}</text>

    <!-- QR Right Side -->
    <image href="{qr_data_uri}" x="{qx+14}" y="{qy+14}" width="{qs-28}" height="{qs-28}" preserveAspectRatio="xMidYMid meet"/>
    <path d="M {qx},{qy+arm} L {qx},{qy} L {qx+arm},{qy}" fill="none" stroke="{COLOR_GOOGLE_RED}" stroke-width="{sw}" stroke-linecap="round"/>
    <path d="M {qx+qs-arm},{qy} L {qx+qs},{qy} L {qx+qs},{qy+arm}" fill="none" stroke="{COLOR_GOOGLE_GREEN}" stroke-width="{sw}" stroke-linecap="round"/>
    <path d="M {qx},{qy+qs-arm} L {qx},{qy+qs} L {qx+arm},{qy+qs}" fill="none" stroke="{COLOR_GOOGLE_BLUE}" stroke-width="{sw}" stroke-linecap="round"/>
    <path d="M {qx+qs-arm},{qy+qs} L {qx+qs},{qy+qs} L {qx+qs},{qy+qs-arm}" fill="none" stroke="{COLOR_GOOGLE_YELLOW}" stroke-width="{sw}" stroke-linecap="round"/>
    <rect width="{width}" height="{height}" rx="28" fill="none" stroke="#E2E8F0" stroke-width="1.5"/>
  </g>
</svg>"""


def generate_participant_id(prefix: str, index: int, length: int = 6) -> str:
    """Generates a stable, collision-free participant ID, e.g. INNO26-P-000001."""
    clean_prefix = re.sub(r"[^A-Za-z0-9_-]+", "", prefix.strip().upper())
    if not clean_prefix:
        clean_prefix = "ID"
    return f"{clean_prefix}-{index:0{length}d}"


def validate_participant_row(
    row_idx: int,
    raw_record: Dict[str, Any],
    column_mapping: Dict[str, str],
    existing_ids_set: set
) -> Tuple[bool, Dict[str, Any], List[str]]:
    """Validates a single participant record against required fields and checks for duplicate IDs.

    Returns:
        (is_valid, normalized_record, error_messages)
    """
    errors: List[str] = []
    normalized: Dict[str, Any] = {}
    row_number = row_idx + 2  # as shown in Excel, where row 1 is the header

    # Extract mapped values
    for field_key, col_name in column_mapping.items():
        if col_name and col_name in raw_record:
            val = raw_record[col_name]
            if val is not None and str(val).strip() != "" and str(val).lower() != "nan":
                normalized[field_key] = str(val).strip()
            else:
                normalized[field_key] = ""
        else:
            normalized[field_key] = ""

    # Required: Name
    name = normalized.get("name", "")
    if not name:
        errors.append(f"Row {row_number} has no name.")

    # Check for manual or explicit participant ID duplicate
    p_id = normalized.get("participant_id", "")
    if p_id:
        if p_id in existing_ids_set:
            errors.append(f"Row {row_number} repeats the participant ID {p_id}.")
        else:
            existing_ids_set.add(p_id)

    is_valid = len(errors) == 0
    return is_valid, normalized, errors


def blank_card(cfg: Dict[str, Any]) -> Tuple[str, str]:
    """Front and back without anyone's details, used to find the artwork all cards share."""
    empty = {key: " " for key in ("name", "team_name", "registration_id", "participant_id", "role", "phone")}
    return generate_id_card_front_svg(empty, cfg), generate_id_card_back_svg(empty, cfg)


def render_participant_card_pdf(
    front_svg: str,
    back_svg: str,
    output_pdf_path: str,
    blank: Tuple[Optional[str], Optional[str]] = (None, None),
) -> None:
    """Renders a 2-page print-ready PDF containing Front (Page 1) and Back (Page 2)."""
    pdf_export.write_pdf([(front_svg, blank[0]), (back_svg, blank[1])], output_pdf_path, pdf_export.CARD_INCHES)


def render_a4_sheet_pdf(card_pdf_paths: List[str], output_sheet_path: str) -> int:
    """Lays out multiple ID cards on standard A4 print sheets (210mm x 297mm) with crop marks.

    Standard layout: 4 cards per A4 page (2 columns x 2 rows) with 10mm margins.
    Returns total A4 pages generated.
    """
    import fitz

    # A4 dimensions in points (72 points/inch, 210mm x 297mm = 595.28 x 841.89)
    A4_WIDTH = 595.28
    A4_HEIGHT = 841.89

    CARD_W = 240.0
    CARD_H = 390.0
    MARGIN_X = (A4_WIDTH - (2 * CARD_W)) / 3.0
    MARGIN_Y = (A4_HEIGHT - (2 * CARD_H)) / 3.0

    col_positions = [MARGIN_X, MARGIN_X * 2 + CARD_W]
    row_positions = [MARGIN_Y, MARGIN_Y * 2 + CARD_H]

    out_doc = fitz.open()

    card_idx = 0
    total_cards = len(card_pdf_paths)
    page_count = 0

    while card_idx < total_cards:
        a4_page = out_doc.new_page(width=A4_WIDTH, height=A4_HEIGHT)
        page_count += 1

        for r in range(2):
            for c in range(2):
                if card_idx >= total_cards:
                    break

                card_pdf_file = card_pdf_paths[card_idx]
                if os.path.exists(card_pdf_file):
                    try:
                        src_doc = fitz.open(card_pdf_file)
                        target_rect = fitz.Rect(
                            col_positions[c],
                            row_positions[r],
                            col_positions[c] + CARD_W,
                            row_positions[r] + CARD_H
                        )
                        a4_page.show_pdf_page(target_rect, src_doc, 0)
                        src_doc.close()
                    except Exception as e:
                        logger.error("Failed to place card %s on A4 page: %s", card_pdf_file, e)

                card_idx += 1

    # garbage=4 stores artwork shared by every card once instead of once per card
    out_doc.save(output_sheet_path, garbage=4, deflate=True)
    out_doc.close()
    return page_count
