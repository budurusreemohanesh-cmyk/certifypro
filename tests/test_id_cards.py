"""Integration tests for Hackathon ID Card Generator router and services."""

import io
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.id_card import IdCardBatch, ParticipantCard, CardStatus


def test_list_and_preview_id_card_templates(client: TestClient) -> None:
    """Tests template listing (default seeding) and live preview generation."""
    resp = client.get("/id-cards/templates")
    assert resp.status_code == 200
    templates = resp.json()
    assert len(templates) >= 1
    default_tmpl = templates[0]
    assert default_tmpl["name"] == "Classic Event Badge"
    assert default_tmpl["orientation"] == "portrait"
    assert default_tmpl["width"] == 540
    assert default_tmpl["height"] == 860

    # Test preview endpoint
    preview_resp = client.post(
        "/id-cards/templates/preview",
        json={
            "template_config": {"template_type": "gdg_badge"},
            "sample_data": {
                "name": "Alex Mercer",
                "role": "Lead Hacker",
                "team_name": "ByteCrafters",
                "college": "City College",
                "participant_id": "INNO26-P-000001",
            }
        }
    )
    assert preview_resp.status_code == 200
    pdata = preview_resp.json()
    assert "<svg" in pdata["front_svg"]
    assert "<svg" in pdata["back_svg"]
    assert "ALEX" in pdata["front_svg"]
    assert "Lead Hacker" in pdata["front_svg"]
    assert "INNO26-P-000001" in pdata["back_svg"]


def test_id_card_batch_upload_and_mapping(client: TestClient) -> None:
    """Tests uploading participant CSV, inspecting headers, and updating column mapping."""
    # 1. Get default template
    t_resp = client.get("/id-cards/templates")
    template_id = t_resp.json()[0]["id"]

    # 2. Upload CSV
    csv_content = (
        "Full Name,Participant Role,Team Name,College Name,Phone Number,Social\n"
        "Sarah Connor,Organizer,Core Team,MIT,9876543210,sarah_c\n"
        "John Doe,Hacker,CyberDyne,Stanford,9876543211,johndoe\n"
    )
    resp = client.post(
        "/id-cards/batches",
        data={
            "template_id": template_id,
            "event_name": "InnoHacks 2026",
            "event_code": "INNO26",
            "id_prefix": "INNO26-P",
        },
        files={"file": ("participants.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    )
    assert resp.status_code == 201
    batch_data = resp.json()
    batch_id = batch_data["id"]
    assert batch_data["total_rows"] == 2
    assert "Full Name" in batch_data["detected_columns"]
    assert batch_data["suggested_mapping"]["name"] == "Full Name"
    assert batch_data["suggested_mapping"]["role"] == "Participant Role"

    # 3. Save mapping
    patch_resp = client.patch(
        f"/id-cards/batches/{batch_id}/mapping",
        json={
            "column_mapping": {
                "name": "Full Name",
                "role": "Participant Role",
                "team_name": "Team Name",
                "college": "College Name",
                "phone": "Phone Number",
                "social_handle": "Social",
            },
            "excluded_row_indices": [],
            "id_prefix": "INNO26-P",
        }
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["id_prefix"] == "INNO26-P"


def test_row_level_validation_and_exclusion(client: TestClient) -> None:
    """Tests row-level validation detecting missing names and duplicate IDs, and excluding rows."""
    t_resp = client.get("/id-cards/templates")
    template_id = t_resp.json()[0]["id"]

    # CSV with 1 valid row, 1 missing name row, and 1 invalid photo reference row
    csv_content = (
        "Name,Role,Photo\n"
        "Alice Smith,Hacker,https://example.com/alice.jpg\n"
        ",Hacker,https://example.com/bob.jpg\n"
        "Charlie Brown,Mentor,invalid://not-a-valid-path\n"
    )
    b_resp = client.post(
        "/id-cards/batches",
        data={
            "template_id": template_id,
            "event_name": "Validation Test Hack",
            "event_code": "VAL26",
            "id_prefix": "VAL26-P",
        },
        files={"file": ("val_participants.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    )
    batch_id = b_resp.json()["id"]

    # Validate rows
    v_resp = client.post(f"/id-cards/batches/{batch_id}/validate")
    assert v_resp.status_code == 200
    val_data = v_resp.json()
    assert val_data["total_rows"] == 3
    assert val_data["invalid_rows_count"] >= 1
    # Row 1 (index 1) has missing name
    assert 1 in val_data["invalid_row_indices"]

    # Exclude invalid row index 1
    patch_resp = client.patch(
        f"/id-cards/batches/{batch_id}/mapping",
        json={
            "column_mapping": {"name": "Name", "role": "Role", "photo_url": "Photo"},
            "excluded_row_indices": [1],
        }
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["excluded_row_indices"] == [1]


def test_full_id_card_generation_pipeline(client: TestClient, db_session: Session) -> None:
    """Verifies complete ID card generation, PDF creation, downloads, and verification."""
    # 1. Setup template and batch
    t_resp = client.get("/id-cards/templates")
    template_id = t_resp.json()[0]["id"]

    csv_content = (
        "Name,Role,Team,College,Phone,Social\n"
        "David Clark,Hacker,Alpha,Tech University,1234567890,davidc\n"
        "Elena Rostova,Designer,Alpha,Art Institute,0987654321,elenar\n"
    )
    b_resp = client.post(
        "/id-cards/batches",
        data={
            "template_id": template_id,
            "event_name": "InnoHacks Final",
            "event_code": "INNO26",
            "id_prefix": "INNO26-P",
        },
        files={"file": ("test_participants.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")}
    )
    batch_id = b_resp.json()["id"]

    # 2. Set mapping
    client.patch(
        f"/id-cards/batches/{batch_id}/mapping",
        json={
            "column_mapping": {
                "name": "Name",
                "role": "Role",
                "team_name": "Team",
                "college": "College",
                "phone": "Phone",
                "social_handle": "Social",
            },
            "excluded_row_indices": [],
        }
    )

    # 3. Trigger generation
    gen_resp = client.post(f"/id-cards/batches/{batch_id}/generate")
    assert gen_resp.status_code == 200

    # 4. Check progress
    prog_resp = client.get(f"/id-cards/batches/{batch_id}/progress")
    assert prog_resp.status_code == 200
    prog = prog_resp.json()
    assert prog["completed_rows"] == 2
    assert prog["failed_rows"] == 0
    assert prog["is_finished"] is True

    # 5. Inspect batch detail and cards
    detail_resp = client.get(f"/id-cards/batches/{batch_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["status"] == "completed"
    assert len(detail["cards"]) == 2

    card1 = detail["cards"][0]
    assert card1["participant_id"] == "INNO26-P-000001"
    assert card1["name"] == "David Clark"
    assert card1["status"] == "generated"
    assert card1["pdf_path"] is not None

    card2 = detail["cards"][1]
    assert card2["participant_id"] == "INNO26-P-000002"
    assert card2["name"] == "Elena Rostova"

    # 6. Test Downloads
    # Individual card download
    card_dl = client.get(f"/id-cards/cards/{card1['id']}/download")
    assert card_dl.status_code == 200
    assert card_dl.headers["content-type"] == "application/pdf"
    assert len(card_dl.content) > 1000

    # Bulk merged PDF download
    bulk_dl = client.get(f"/id-cards/batches/{batch_id}/download-pdf")
    assert bulk_dl.status_code == 200
    assert bulk_dl.headers["content-type"] == "application/pdf"
    assert len(bulk_dl.content) > 1000

    # A4 Print Sheets download
    sheet_dl = client.get(f"/id-cards/batches/{batch_id}/download-sheet")
    assert sheet_dl.status_code == 200
    assert sheet_dl.headers["content-type"] == "application/pdf"
    assert len(sheet_dl.content) > 1000

    # ZIP archive download
    zip_dl = client.get(f"/id-cards/batches/{batch_id}/download-zip")
    assert zip_dl.status_code == 200
    assert zip_dl.headers["content-type"] == "application/zip"
    assert len(zip_dl.content) > 1000

    # 7. Server-side verification tests
    # Test valid card
    verify_resp = client.get(f"/id-cards/verify/{card1['participant_id']}")
    assert verify_resp.status_code == 200
    v_info = verify_resp.json()
    assert v_info["valid"] is True
    assert v_info["status"] == "valid"
    assert v_info["name"] == "David Clark"
    assert v_info["role"] == "Hacker"
    assert v_info["event_name"] == "InnoHacks Final"
    # Ensure private phone number is NOT exposed
    assert "phone" not in v_info
    assert "1234567890" not in str(v_info)

    # Test unknown card
    unknown_resp = client.get("/id-cards/verify/INNO26-P-999999")
    assert unknown_resp.status_code == 200
    assert unknown_resp.json()["valid"] is False
    assert unknown_resp.json()["status"] == "not_found"

    # Test revoked card
    card_obj = db_session.query(ParticipantCard).filter(ParticipantCard.participant_id == card1["participant_id"]).first()
    card_obj.is_revoked = True
    db_session.commit()

    revoked_resp = client.get(f"/id-cards/verify/{card1['participant_id']}")
    assert revoked_resp.status_code == 200
    assert revoked_resp.json()["valid"] is False
    assert revoked_resp.json()["status"] == "revoked"
