"""Unit tests for SVG engine service module."""

import logging
import pytest
from app.config import settings
from app.services.svg_engine import (
    extract_field_schema,
    render_certificate,
    validate_column_mapping,
    generate_certificate_id,
)


def test_extract_field_schema_arbitrary_placeholders() -> None:
    """Verify placeholder extraction and computed vs spreadsheet source categorization on arbitrary field names."""
    svg_content = """
    <svg xmlns="http://www.w3.org/2000/svg">
        <text>{{ PARTICIPANT_LEVEL }}</text>
        <text>{{ SCORE_PERCENTILE }}</text>
        <text>{{ ISSUE_TRACK }}</text>
        <text>{{ VERIFICATION_URL }}</text>
        <text>{{ MENTOR_INITIALS }}</text>
    </svg>
    """
    schema = extract_field_schema(svg_content)
    assert len(schema) == 5

    keys = [item["key"] for item in schema]
    assert keys == [
        "PARTICIPANT_LEVEL",
        "SCORE_PERCENTILE",
        "ISSUE_TRACK",
        "VERIFICATION_URL",
        "MENTOR_INITIALS",
    ]

    # Verify humanized labels
    labels = {item["key"]: item["label"] for item in schema}
    assert labels["PARTICIPANT_LEVEL"] == "Participant Level"
    assert labels["SCORE_PERCENTILE"] == "Score Percentile"

    # Verify source classification (VERIFICATION_URL is in COMPUTED_FIELD_KEYS)
    sources = {item["key"]: item["source"] for item in schema}
    assert sources["VERIFICATION_URL"] == "computed"
    assert sources["PARTICIPANT_LEVEL"] == "spreadsheet"
    assert sources["SCORE_PERCENTILE"] == "spreadsheet"
    assert sources["ISSUE_TRACK"] == "spreadsheet"
    assert sources["MENTOR_INITIALS"] == "spreadsheet"


def test_render_certificate_xml_escaping_and_unresolved_warning(caplog: pytest.LogCaptureFixture) -> None:
    """Verify XML escaping of special characters and warning log for unresolved placeholders."""
    svg_template = """
    <svg>
        <text id="company">{{ COMPANY_NAME }}</text>
        <text id="comment">{{ FEEDBACK_COMMENT }}</text>
        <text id="missing">{{ MISSING_FIELD }}</text>
    </svg>
    """

    field_values = {
        "COMPANY_NAME": "AT&T <Global> & Co.",
        "FEEDBACK_COMMENT": "User said 'Excellent' & \"Outstanding\"",
    }

    with caplog.at_level(logging.WARNING):
        rendered = render_certificate(svg_template, field_values)

    # XML escaping checks
    assert "AT&amp;T &lt;Global&gt; &amp; Co." in rendered
    assert "User said &#x27;Excellent&#x27; &amp; &quot;Outstanding&quot;" in rendered

    # Unresolved placeholder check (replaced with empty string)
    assert "> </text>" in rendered or "></text>" in rendered
    assert "{{ MISSING_FIELD }}" not in rendered

    # Warning log check
    assert "Unresolved placeholder in SVG template: MISSING_FIELD" in caplog.text


def test_validate_column_mapping_success() -> None:
    """Verify validate_column_mapping returns no errors for a valid mapping."""
    schema = [
        {"key": "CANDIDATE_CODE", "required": True, "source": "spreadsheet"},
        {"key": "FINAL_SCORE", "required": True, "source": "spreadsheet"},
        {"key": "VERIFICATION_URL", "required": True, "source": "computed"},
    ]
    spreadsheet_cols = ["Emp ID", "Score", "Email"]
    mapping = {
        "CANDIDATE_CODE": "Emp ID",
        "FINAL_SCORE": "Score",
    }

    errors = validate_column_mapping(schema, spreadsheet_cols, mapping)
    assert errors == []


def test_validate_column_mapping_missing_and_mismatched_columns() -> None:
    """Verify validate_column_mapping catches missing required fields and nonexistent mapped columns."""
    schema = [
        {"key": "REQ_FIELD_1", "required": True, "source": "spreadsheet"},
        {"key": "REQ_FIELD_2", "required": True, "source": "spreadsheet"},
    ]
    spreadsheet_cols = ["Actual_Col_A"]
    mapping = {
        "REQ_FIELD_1": "NonExistent_Col",
        # REQ_FIELD_2 is omitted from mapping entirely
    }

    errors = validate_column_mapping(schema, spreadsheet_cols, mapping)
    assert len(errors) == 2

    missing_err = [e for e in errors if "Missing column mapping for required template field 'REQ_FIELD_2'" in e]
    mismatched_err = [e for e in errors if "Mapped column 'NonExistent_Col' for field 'REQ_FIELD_1' not found" in e]

    assert len(missing_err) == 1
    assert len(mismatched_err) == 1


def test_generate_certificate_id() -> None:
    """Verify generate_certificate_id slugification and formatting."""
    cert_id = generate_certificate_id(event_name="Global AI Summit 2026!", index=42, year=2026)
    assert cert_id == "GLOBAL-AI-SUMMIT-2026-2026-000042"

    cert_id_custom = generate_certificate_id(event_name="  Hackathon #1  ", index=7, year=2026)
    assert cert_id_custom == "HACKATHON-1-2026-000007"
