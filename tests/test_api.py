"""End-to-end integration tests for CertifyPro FastAPI routers using inline dynamic SVG templates."""

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker, Session

import app.db as db_module
from app.config import settings
from app.db import Base, get_db
from app.main import app




def test_full_certificate_generation_pipeline(client: TestClient) -> None:
    """Verifies complete end-to-end certificate generation flow with arbitrary placeholder fields."""
    # 1. Construct dynamic inline SVG template with arbitrary field names
    inline_svg = """
    <svg xmlns="http://www.w3.org/2000/svg" width="800" height="600">
        <text id="alumni">{{ ALUMNI_ID }}</text>
        <text id="major">{{ MAJOR_NAME }}</text>
        <text id="grad_year">{{ GRADUATION_YEAR }}</text>
        <text id="verify">{{ VERIFICATION_URL }}</text>
    </svg>
    """

    # 2. Upload template to POST /templates
    svg_bytes = inline_svg.encode("utf-8")
    resp = client.post(
        "/templates",
        data={"name": "Alumni Award Template"},
        files={"file": ("alumni_template.svg", io.BytesIO(svg_bytes), "image/svg+xml")}
    )
    assert resp.status_code == 201
    template_data = resp.json()
    template_id = template_data["id"]

    assert len(template_data["field_schema"]) == 4
    field_keys = [f["key"] for f in template_data["field_schema"]]
    assert "ALUMNI_ID" in field_keys
    assert "MAJOR_NAME" in field_keys
    assert "GRADUATION_YEAR" in field_keys
    assert "VERIFICATION_URL" in field_keys

    # 3. Test GET /templates/{id} and GET /templates/{id}/preview
    get_resp = client.get(f"/templates/{template_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Alumni Award Template"

    prev_resp = client.get(f"/templates/{template_id}/preview")
    assert prev_resp.status_code == 200
    assert "Alumni Id" in prev_resp.text
    assert "Major Name" in prev_resp.text

    # 4. Construct inline CSV data matching arbitrary fields
    csv_content = (
        "Student_Code,Degree_Program,Grad_Yr\n"
        "AL-1001,Computer Science,2026\n"
        "AL-1002,Data Science,2026\n"
    )
    csv_bytes = csv_content.encode("utf-8")

    # 5. Upload CSV to POST /batches
    batch_resp = client.post(
        "/batches",
        data={"template_id": template_id, "event_name": "Graduation Gala 2026"},
        files={"file": ("students.csv", io.BytesIO(csv_bytes), "text/csv")}
    )
    assert batch_resp.status_code == 201
    batch_data = batch_resp.json()
    batch_id = batch_data["id"]
    assert batch_data["total_rows"] == 2
    assert batch_data["detected_columns"] == ["Student_Code", "Degree_Program", "Grad_Yr"]

    # 6. Test invalid column mapping PATCH /batches/{id}/mapping (returns 422)
    invalid_map = {
        "column_mapping": {
            "ALUMNI_ID": "Nonexistent_Header"
        }
    }
    invalid_resp = client.patch(f"/batches/{batch_id}/mapping", json=invalid_map)
    assert invalid_resp.status_code == 422

    # 7. Submit valid column mapping PATCH /batches/{id}/mapping
    valid_map = {
        "column_mapping": {
            "ALUMNI_ID": "Student_Code",
            "MAJOR_NAME": "Degree_Program",
            "GRADUATION_YEAR": "Grad_Yr"
        }
    }
    map_resp = client.patch(f"/batches/{batch_id}/mapping", json=valid_map)
    assert map_resp.status_code == 200
    assert map_resp.json()["status"] == "validating"

    # 8. Trigger generation POST /batches/{id}/generate
    gen_resp = client.post(f"/batches/{batch_id}/generate")
    assert gen_resp.status_code == 200
    assert gen_resp.json()["message"] == "Certificate generation started"

    # 9. Poll progress GET /batches/{id}/progress
    prog_resp = client.get(f"/batches/{batch_id}/progress")
    assert prog_resp.status_code == 200
    progress_data = prog_resp.json()
    assert progress_data["total_rows"] == 2
    assert progress_data["completed_rows"] == 2
    assert progress_data["failed_rows"] == 0
    assert progress_data["status"] == "completed"

    # 10. Verify generated certificate via GET /verify/{certificate_id}
    cert_id_1 = f"GRADUATION-GALA-2026-{datetime.now(timezone.utc).year}-000001"
    verify_resp = client.get(f"/verify/{cert_id_1}")
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()
    assert verify_data["certificate_id"] == cert_id_1
    assert verify_data["status"] == "generated"
    assert verify_data["field_values"]["ALUMNI_ID"] == "AL-1001"
    assert verify_data["field_values"]["MAJOR_NAME"] == "Computer Science"
    assert verify_data["field_values"]["GRADUATION_YEAR"] == "2026"

    # 11. Download ZIP via GET /batches/{id}/download-zip
    zip_resp = client.get(f"/batches/{batch_id}/download-zip")
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"
    assert len(zip_resp.content) > 0


def test_verify_nonexistent_certificate_404(client: TestClient) -> None:
    """Verify GET /verify/{certificate_id} returns 404 for non-existent IDs."""
    resp = client.get("/verify/NONEXISTENT-CERT-9999")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"]


def test_template_error_handling(client: TestClient) -> None:
    """Verify template upload validations and 404 lookups."""
    # Invalid extension
    bad_ext_resp = client.post(
        "/templates",
        files={"file": ("template.txt", b"Hello", "text/plain")}
    )
    assert bad_ext_resp.status_code == 400

    # Nonexistent template GET & preview
    fake_uuid = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/templates/{fake_uuid}").status_code == 404
    assert client.get(f"/templates/{fake_uuid}/preview").status_code == 404


def test_batch_error_handling(client: TestClient) -> None:
    """Verify batch upload validations, mapping errors, and 404 lookups."""
    # Upload template first
    t_resp = client.post(
        "/templates",
        files={"file": ("t.svg", b"<svg>{{ NAME }}</svg>", "image/svg+xml")}
    )
    t_id = t_resp.json()["id"]

    # Invalid data extension
    bad_data = client.post(
        "/batches",
        data={"template_id": t_id, "event_name": "Test Event"},
        files={"file": ("data.txt", b"Name\nAlice", "text/plain")}
    )
    assert bad_data.status_code == 400

    # Nonexistent batch operations
    fake_uuid = "00000000-0000-0000-0000-000000000000"
    assert client.patch(f"/batches/{fake_uuid}/mapping", json={"NAME": "Name"}).status_code == 404
    assert client.post(f"/batches/{fake_uuid}/generate").status_code == 404
    assert client.get(f"/batches/{fake_uuid}/progress").status_code == 404
    assert client.get(f"/batches/{fake_uuid}/download-zip").status_code == 404

    # Trigger generation without mapping -> 400
    valid_batch = client.post(
        "/batches",
        data={"template_id": t_id, "event_name": "Test Event"},
        files={"file": ("data.csv", b"Name\nAlice", "text/csv")}
    ).json()
    b_id = valid_batch["id"]
    assert client.post(f"/batches/{b_id}/generate").status_code == 400
    assert client.get(f"/batches/{b_id}/download-zip").status_code == 400
    assert client.get(f"/batches/{fake_uuid}/certificates").status_code == 404
    assert client.get(f"/batches/{b_id}/certificates").status_code == 200
    assert isinstance(client.get(f"/batches/{b_id}/certificates").json(), list)
    assert client.get("/batches").status_code == 200
    assert isinstance(client.get("/batches").json(), list)



