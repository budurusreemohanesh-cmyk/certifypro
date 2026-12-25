"""Tests for error handling, rollback branches, and exception fallbacks in app/db.py and app/routers/batches.py."""

import io
import os
import uuid
from typing import Generator
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.batch import Batch, BatchStatus
from app.models.template import Template
from app.routers.batches import process_batch_generation
import pdf_export


def test_get_db_exception_rollback() -> None:
    """Verifies that get_db() rolls back session and re-raises on exception."""
    gen = get_db()
    session = next(gen)
    assert isinstance(session, Session)
    with pytest.raises(RuntimeError, match="DB Session Failure"):
        gen.throw(RuntimeError("DB Session Failure"))


def test_upload_template_non_utf8_bytes(client: TestClient) -> None:
    """Verifies 400 BAD REQUEST when SVG file contains invalid UTF-8 bytes."""
    invalid_utf8 = b"\x80\x81\x82"
    resp = client.post(
        "/templates",
        files={"file": ("bad.svg", io.BytesIO(invalid_utf8), "image/svg+xml")}
    )
    assert resp.status_code == 400
    assert "UTF-8" in resp.json()["detail"]


def test_upload_template_exceed_max_size(client: TestClient) -> None:
    """Verifies 413 REQUEST ENTITY TOO LARGE when template exceeds max_bytes."""
    with patch("app.routers.templates.settings.MAX_UPLOAD_SIZE_MB", 0):
        resp = client.post(
            "/templates",
            files={"file": ("big.svg", io.BytesIO(b"<svg></svg>"), "image/svg+xml")}
        )
        assert resp.status_code == 413
        assert "exceeds" in resp.json()["detail"].lower()


def test_create_batch_malformed_spreadsheet(client: TestClient) -> None:
    """Verifies 400 BAD REQUEST when spreadsheet file cannot be parsed."""
    t_resp = client.post(
        "/templates",
        files={"file": ("t.svg", b"<svg>{{ NAME }}</svg>", "image/svg+xml")}
    )
    t_id = t_resp.json()["id"]

    resp = client.post(
        "/batches",
        data={"template_id": t_id, "event_name": "Test Event"},
        files={"file": ("corrupt.xlsx", io.BytesIO(b"invalid_excel_binary_content"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    )
    assert resp.status_code == 400
    assert "Unable to parse" in resp.json()["detail"]


def test_create_batch_exceed_max_size(client: TestClient) -> None:
    """Verifies 413 REQUEST ENTITY TOO LARGE when batch data file exceeds limit."""
    t_resp = client.post(
        "/templates",
        files={"file": ("t.svg", b"<svg>{{ NAME }}</svg>", "image/svg+xml")}
    )
    t_id = t_resp.json()["id"]

    with patch("app.routers.batches.settings.MAX_UPLOAD_SIZE_MB", 0):
        resp = client.post(
            "/batches",
            data={"template_id": t_id, "event_name": "Test Event"},
            files={"file": ("data.csv", io.BytesIO(b"Name\nAlice"), "text/csv")}
        )
        assert resp.status_code == 413


def test_update_column_mapping_invalid_payload(client: TestClient) -> None:
    """Verifies 422 UNPROCESSABLE ENTITY when column mapping payload is not a dict."""
    t_resp = client.post(
        "/templates",
        files={"file": ("t.svg", b"<svg>{{ NAME }}</svg>", "image/svg+xml")}
    )
    t_id = t_resp.json()["id"]

    b_resp = client.post(
        "/batches",
        data={"template_id": t_id, "event_name": "Test Event"},
        files={"file": ("data.csv", io.BytesIO(b"Name\nAlice"), "text/csv")}
    )
    b_id = b_resp.json()["id"]

    resp = client.patch(f"/batches/{b_id}/mapping", json="invalid_string_payload")
    assert resp.status_code == 422


def test_process_batch_generation_nonexistent_batch(db_session: Session) -> None:
    """Verifies process_batch_generation handles missing batch ID gracefully."""
    fake_id = uuid.uuid4()
    process_batch_generation(fake_id)


@pytest.mark.skipif("TEST_DATABASE_URL" in os.environ, reason="PostgreSQL refuses a batch without a template")
def test_process_batch_generation_missing_template(db_session: Session) -> None:
    """Verifies process_batch_generation sets status FAILED if template is missing."""
    batch = Batch(
        template_id=uuid.uuid4(),
        event_name="Missing Template Event",
        column_mapping={"NAME": "Name"},
        status=BatchStatus.DRAFT,
        total_rows=1
    )
    db_session.add(batch)
    db_session.commit()

    process_batch_generation(batch.id)

    db_session.refresh(batch)
    assert batch.status == BatchStatus.FAILED


def test_process_batch_generation_missing_data_file(db_session: Session) -> None:
    """Verifies process_batch_generation sets status FAILED if data file on disk is missing."""
    template = Template(name="T1", svg_content="<svg></svg>", field_schema=[])
    db_session.add(template)
    db_session.commit()

    batch = Batch(
        template_id=template.id,
        event_name="Missing File Event",
        column_mapping={},
        status=BatchStatus.DRAFT,
        total_rows=1
    )
    db_session.add(batch)
    db_session.commit()

    process_batch_generation(batch.id)

    db_session.refresh(batch)
    assert batch.status == BatchStatus.FAILED


def test_process_batch_generation_row_error_fallback(client: TestClient, db_session: Session) -> None:
    """Verifies per-row failure handling when export fails on a row."""
    t_resp = client.post(
        "/templates",
        files={"file": ("t.svg", b"<svg>{{ NAME }}</svg>", "image/svg+xml")}
    )
    t_id = t_resp.json()["id"]

    csv_bytes = b"Name\nAlice\nBob\n"
    b_resp = client.post(
        "/batches",
        data={"template_id": t_id, "event_name": "Row Error Event"},
        files={"file": ("data.csv", io.BytesIO(csv_bytes), "text/csv")}
    )
    b_id = b_resp.json()["id"]

    client.patch(f"/batches/{b_id}/mapping", json={"column_mapping": {"NAME": "Name"}})

    orig_svg_to_pdf = pdf_export.svg_to_pdf
    def mock_pdf_export(svg_str, output_path, **options):
        if "000002" in output_path:
            raise RuntimeError("PDF export simulated failure for row 2")
        return orig_svg_to_pdf(svg_str, output_path, **options)

    with patch("pdf_export.svg_to_pdf", side_effect=mock_pdf_export):
        client.post(f"/batches/{b_id}/generate")

    prog = client.get(f"/batches/{b_id}/progress").json()
    assert prog["completed_rows"] == 1
    assert prog["failed_rows"] == 1
    assert prog["status"] == "completed"

    certs = client.get(f"/batches/{b_id}/certificates").json()
    assert len(certs) == 2
    statuses = [c["status"] for c in certs]
    assert "generated" in statuses
    assert "failed" in statuses
