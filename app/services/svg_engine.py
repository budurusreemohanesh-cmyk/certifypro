"""SVG engine service for template placeholder extraction, rendering, and mapping validation."""

import re
import html
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from app.config import settings
from app.services.app_settings import verification_url

logger = logging.getLogger("certifypro.svg_engine")

PLACEHOLDER_REGEX = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")


def humanize(key: str) -> str:
    """Converts SNAKE_CASE placeholder keys into Human-Readable Titles.

    Args:
        key: Raw placeholder key string (e.g. 'STUDENT_FULL_NAME').

    Returns:
        Formatted title case string (e.g. 'Student Full Name').
    """
    words = key.split("_")
    return " ".join(word.capitalize() for word in words if word)


def check_template_svg(svg_content: str) -> ET.Element:
    """Checks that an uploaded design is a self-contained SVG and returns its root element.

    Raises:
        ValueError: With a message that can be shown to the person uploading.
    """
    if "<!ENTITY" in svg_content:
        raise ValueError("This SVG contains XML entities. Export it again as a plain SVG.")
    try:
        root = ET.fromstring(svg_content)
    except ET.ParseError as err:
        raise ValueError(f"This is not a valid SVG file ({err}).") from err
    if root.tag.split("}")[-1] != "svg":
        raise ValueError("This file is not an SVG image.")

    for element in root.iter():
        tag = str(element.tag).split("}")[-1]
        if tag in ("script", "foreignObject"):
            raise ValueError(f"Designs cannot contain <{tag}> elements. Remove it and export again.")
        for attribute, value in element.attrib.items():
            name = attribute.split("}")[-1].lower()
            if name.startswith("on"):
                raise ValueError("Designs cannot contain scripts. Remove them and export again.")
            if name == "href" and tag in ("image", "use", "feImage"):
                if not value.strip().startswith(("data:", "#", "{{")):
                    raise ValueError("Images must be embedded in the SVG, not linked. Export it again with embedded images.")
    return root


def extract_field_schema(svg_content: str) -> List[Dict[str, Any]]:
    """Scans SVG content for {{FIELD_NAME}} placeholders and constructs dynamic field schema.

    Args:
        svg_content: Raw SVG template XML string.

    Returns:
        List of field metadata dicts containing key, label, required flag, and source type.
    """
    if not svg_content or not isinstance(svg_content, str):
        logger.error("Invalid SVG content provided for schema extraction")
        raise ValueError("svg_content must be a non-empty string")

    matches = PLACEHOLDER_REGEX.findall(svg_content)
    unique_keys: List[str] = []
    seen = set()
    for match in matches:
        if match not in seen:
            seen.add(match)
            unique_keys.append(match)

    field_schema: List[Dict[str, Any]] = []
    computed_keys = set(settings.COMPUTED_FIELD_KEYS)

    for key in unique_keys:
        source_type = "computed" if key in computed_keys else "spreadsheet"
        field_schema.append({
            "key": key,
            "label": humanize(key),
            "required": True,
            "source": source_type
        })

    logger.info("Extracted %d unique field placeholders from SVG template", len(field_schema))
    return field_schema


def render_certificate(template_svg: str, field_values: Dict[str, Any]) -> str:
    """Substitutes placeholder keys in SVG template with XML-escaped field values.

    Args:
        template_svg: Raw template SVG XML string.
        field_values: Mapping of placeholder keys to resolved display values.

    Returns:
        Rendered SVG string with all placeholders replaced or cleared.
    """
    if not template_svg or not isinstance(template_svg, str):
        logger.error("Invalid template_svg provided for rendering")
        raise ValueError("template_svg must be a non-empty string")

    field_values_str = {k: str(v) if v is not None else "" for k, v in field_values.items()}

    def replace_match(match: re.Match) -> str:
        key = match.group(1)
        if key in field_values_str:
            raw_value = field_values_str[key]
            # Perform XML escaping on dynamic value
            escaped_val = html.escape(raw_value, quote=True)
            return escaped_val
        else:
            logger.warning("Unresolved placeholder in SVG template: %s", key)
            return ""

    rendered_svg = PLACEHOLDER_REGEX.sub(replace_match, template_svg)
    return rendered_svg


def validate_column_mapping(
    field_schema: List[Dict[str, Any]],
    spreadsheet_columns: List[str],
    column_mapping: Dict[str, str]
) -> List[str]:
    """Validates user-provided column mapping against required template fields and spreadsheet headers.

    Args:
        field_schema: List of field schema dicts from template.
        spreadsheet_columns: List of column names extracted from spreadsheet.
        column_mapping: Dict mapping template field_key to spreadsheet column name (or vice-versa).

    Returns:
        List of human-readable error strings. Returns empty list if mapping is valid.
    """
    errors: List[str] = []
    spreadsheet_cols_set = set(spreadsheet_columns)

    # Filter for required spreadsheet-sourced fields
    required_fields = [
        field for field in field_schema
        if field.get("source") == "spreadsheet" and field.get("required", True)
    ]

    for field in required_fields:
        field_key = field["key"]
        mapped_col = None

        # Check if column_mapping maps field_key -> column_name
        if field_key in column_mapping:
            mapped_col = column_mapping[field_key]
        # Otherwise check if column_mapping maps column_name -> field_key
        else:
            for col, key in column_mapping.items():
                if key == field_key:
                    mapped_col = col
                    break

        if not mapped_col or not str(mapped_col).strip():
            errors.append(f"Missing column mapping for required template field '{field_key}'.")
        elif mapped_col not in spreadsheet_cols_set:
            errors.append(
                f"Mapped column '{mapped_col}' for field '{field_key}' not found in uploaded spreadsheet columns."
            )

    if errors:
        logger.warning("Column mapping validation failed with %d errors", len(errors))
    else:
        logger.info("Column mapping validation passed successfully")

    return errors


def generate_certificate_id(event_name: str, index: int, year: Optional[int] = None) -> str:
    """Generates a unique, slugified, traceable certificate ID string.

    Args:
        event_name: Human-readable event name.
        index: Sequential row or issue index number.
        year: Optional event/issue year (defaults to current UTC year).

    Returns:
        Formatted certificate ID string.
    """
    if year is None:
        year = datetime.now(timezone.utc).year

    # Slugify event_name: uppercase, replace non-alphanumeric with hyphens
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", event_name.strip()).strip("-").upper()
    event_slug = cleaned if cleaned else settings.DEFAULT_EVENT_SLUG

    try:
        cert_id = settings.CERTIFICATE_ID_FORMAT.format(
            event_slug=event_slug,
            year=year,
            index=index
        )
        return cert_id
    except KeyError as err:
        logger.error("Invalid CERTIFICATE_ID_FORMAT configuration string: %s", err)
        raise ValueError(f"Invalid CERTIFICATE_ID_FORMAT settings string: {err}") from err


def resolve_computed_field(key: str, cert_id: str, public_app_url: Optional[str] = None) -> str:
    """Resolves dynamic computed field values using application configuration settings.

    Args:
        key: Computed placeholder key name.
        cert_id: Certificate unique ID.
        public_app_url: Address the verification link should use. Defaults to the configured one.

    Returns:
        Resolved value string.
    """
    if key == settings.FIELD_KEY_CERTIFICATE_ID:
        return cert_id
    elif key == settings.FIELD_KEY_ISSUED_DATE:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")
    elif key == settings.FIELD_KEY_VERIFICATION_URL:
        return verification_url(public_app_url or settings.PUBLIC_APP_URL, cert_id)
    else:
        return cert_id

