"""Tests for resuming drafts, regenerating, custom designs, links and downloads."""

import os
import shutil

import fitz
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import fail_interrupted_batches
from app.models import Batch, BatchStatus, IdCardBatch
from app.services import card_templates, files, svg_engine

CERT_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" width="400" height="300">'
    '<text x="10" y="50">{{FULL_NAME}}</text><text x="10" y="90">{{PHONE}}</text>'
    '<text x="10" y="130">{{VERIFICATION_URL}}</text></svg>'
)
CARD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200">'
    '<text x="10" y="50" font-size="20" data-max-width="100">{{PARTICIPANT_NAME}}</text>'
    '<text x="10" y="90">{{Blood_Group}}</text><text x="10" y="120">{{EVENT_NAME}}</text></svg>'
)


def upload(content: str, name: str = "design.svg"):
    return (name, content.encode("utf-8"), "application/octet-stream")


def make_certificates(client: TestClient, csv: str, event: str = "Demo Day") -> str:
    template = client.post("/templates", files={"file": upload(CERT_SVG)}).json()
    batch = client.post(
        "/batches", data={"template_id": template["id"], "event_name": event}, files={"file": upload(csv, "p.csv")}
    ).json()
    saved = client.patch(f"/batches/{batch['id']}/mapping", json={"column_mapping": batch["suggested_mapping"]})
    assert saved.status_code == 200, saved.text
    assert client.post(f"/batches/{batch['id']}/generate").status_code == 200
    return batch["id"]


def make_cards(client: TestClient, csv: str, template_id: str) -> dict:
    created = client.post(
        "/id-cards/batches",
        data={"template_id": template_id, "event_name": "Robo Fest 2026"},
        files={"file": upload(csv, "p.csv")},
    )
    assert created.status_code == 201, created.text
    return created.json()


def starter_id(client: TestClient) -> str:
    return next(t["id"] for t in client.get("/id-cards/templates").json() if t["name"] == "Classic Event Badge")


def test_leading_zeros_and_untidy_headers_survive(client: TestClient) -> None:
    batch_id = make_certificates(client, "Full Name ,Phone\nAsha Rao,0987654321\n")
    record = client.get(f"/batches/{batch_id}/certificates").json()[0]
    assert record["field_values"]["FULL_NAME"] == "Asha Rao"
    assert record["field_values"]["PHONE"] == "0987654321"


def test_two_batches_can_share_an_event_name_and_be_run_again(client: TestClient) -> None:
    first = make_certificates(client, "Full Name,Phone\nAsha,1\nBen,2\n")
    second = make_certificates(client, "Full Name,Phone\nChen,3\n")
    before = {}
    for batch_id, count in ((first, 2), (second, 1)):
        detail = client.get(f"/batches/{batch_id}").json()
        assert (detail["status"], detail["completed_rows"]) == ("completed", count)
        before[batch_id] = [c["certificate_id"] for c in detail["certificates"]]

    # Losing the files must be reported, not hidden in an empty ZIP
    shutil.rmtree(os.path.join(settings.STORAGE_ROOT, "output"))
    assert client.get(f"/batches/{first}").json()["missing_files"] == 2
    assert client.get(f"/batches/{first}/download-zip").status_code == 409

    for batch_id in (first, second):
        client.post(f"/batches/{batch_id}/generate")
        detail = client.get(f"/batches/{batch_id}").json()
        assert (detail["status"], detail["missing_files"], detail["failed_rows"]) == ("completed", 0, 0)
        assert [c["certificate_id"] for c in detail["certificates"]] == before[batch_id]
    assert client.get(f"/batches/{first}/download-zip").status_code == 200


def test_changing_the_web_address_updates_links(client: TestClient) -> None:
    batch_id = make_certificates(client, "Full Name,Phone\nAsha,1\n")
    assert client.put("/settings", json={"public_app_url": "cards.example.com", "output_dpi": 300}).status_code == 422
    saved = client.put("/settings", json={"public_app_url": "https://cards.example.com/", "output_dpi": 150})
    assert saved.json() == {"public_app_url": "https://cards.example.com", "output_dpi": 150}

    assert client.get(f"/batches/{batch_id}").json()["outdated_links"] == 1
    client.post(f"/batches/{batch_id}/generate")
    detail = client.get(f"/batches/{batch_id}").json()
    assert detail["outdated_links"] == 0
    record = client.get(f"/batches/{batch_id}/certificates").json()[0]
    assert record["field_values"]["VERIFICATION_URL"] == f"https://cards.example.com/verify/{record['certificate_id']}"


def test_custom_card_design_from_draft_to_download(client: TestClient) -> None:
    made = client.post("/id-cards/templates", files={"front": upload(CARD_SVG)}, data={"name": "Mine"})
    assert made.status_code == 201, made.text
    template = made.json()
    assert (template["orientation"], template["width"], template["height"]) == ("landscape", 300, 200)
    assert [f["key"] for f in template["field_schema"]] == ["name", "blood_group", "registration_id"]
    assert "front_svg" not in template["config"]

    # IDs with slashes are common roll numbers and must stay inside the storage folder
    csv = "Name,Blood Group,Reg No\nAsha Rao,O+,22A91/CSE/07\n"
    batch = make_cards(client, csv, template["id"])
    batch_url = f"/id-cards/batches/{batch['id']}"
    draft = client.get(batch_url).json()
    assert draft["detected_columns"] == ["Name", "Blood Group", "Reg No"]
    assert draft["column_mapping"] == {"name": "Name", "blood_group": "Blood Group", "registration_id": "Reg No"}
    assert draft["sample_records"][0]["data"]["Name"] == "Asha Rao"
    assert draft["id_prefix"] == "ROBO-FEST-2026"

    mapping = draft["column_mapping"]
    client.patch(f"{batch_url}/mapping", json={"column_mapping": mapping})
    client.post(f"{batch_url}/generate")
    detail = client.get(batch_url).json()
    card = detail["cards"][0]
    assert (detail["status"], detail["missing_files"], card["participant_id"]) == ("completed", 0, "22A91/CSE/07")

    front = client.get(f"/id-cards/cards/{card['id']}/preview").json()["front_svg"]
    assert "Asha Rao" in front and "O+" in front and "Robo Fest 2026" in front and "{{" not in front
    assert client.get(f"/id-cards/cards/{card['id']}/download").status_code == 200
    assert client.get("/id-cards/verify/22a91%2Fcse%2F07").json()["valid"] is True
    # Setup is locked once cards exist, otherwise printed and stored details could differ
    assert client.patch(f"{batch_url}/mapping", json={"column_mapping": mapping}).status_code == 409


def test_missing_cards_are_reported_and_restored_with_the_same_ids(client: TestClient) -> None:
    rows = "".join(f"Person {i},R-{i}\n" for i in range(6))
    batch = make_cards(client, "Name,Registration ID\n" + rows, starter_id(client))
    batch_url = f"/id-cards/batches/{batch['id']}"
    client.post(f"{batch_url}/generate")
    ids = [c["participant_id"] for c in client.get(batch_url).json()["cards"]]

    merged = client.get(f"{batch_url}/download-pdf")
    assert merged.status_code == 200
    assert len(fitz.open(stream=merged.content, filetype="pdf")) == 12

    os.remove(os.path.join(settings.STORAGE_ROOT, "id_cards", "output", "pdf", "R-3.pdf"))
    assert client.get(batch_url).json()["missing_files"] == 1
    for download in ("download-pdf", "download-sheet", "download-zip"):
        answer = client.get(f"{batch_url}/{download}")
        assert answer.status_code == 409 and "1 of 6" in answer.json()["detail"]

    client.post(f"{batch_url}/generate")
    detail = client.get(batch_url).json()
    assert detail["missing_files"] == 0 and [c["participant_id"] for c in detail["cards"]] == ids
    assert client.get(f"{batch_url}/download-zip").status_code == 200


def test_search_treats_wildcards_as_text(client: TestClient) -> None:
    batch = make_cards(client, "Name\nAsha\nBen\n", starter_id(client))
    client.post(f"/id-cards/batches/{batch['id']}/generate")
    found = lambda text: client.get(f"/id-cards/batches/{batch['id']}", params={"search": text}).json()["cards_total"]
    assert (found("ash"), found("%"), found("")) == (1, 0, 2)


@pytest.mark.parametrize("bad", [
    "not xml",
    "<html></html>",
    '<svg viewBox="0 0 9 9"><script>alert(1)</script></svg>',
    '<svg viewBox="0 0 9 9" onload="alert(1)"></svg>',
    '<svg viewBox="0 0 9 9"><image href="file:///etc/passwd"/></svg>',
    '<svg viewBox="0 0 9 9"><image href="https://example.com/a.png"/></svg>',
])
def test_unsafe_or_broken_designs_are_refused(client: TestClient, bad: str) -> None:
    assert client.post("/templates", files={"file": upload(bad)}).status_code == 422
    assert client.post("/id-cards/templates", files={"front": upload(bad)}).status_code == 422


def test_certificates_can_be_found_by_accented_names(client: TestClient) -> None:
    batch_id = make_certificates(client, "Full Name,Phone\nJosé Núñez,1\nశ్రీ లక్ష్మి,2\n")
    for name in ("Núñez", "లక్ష్మి"):
        assert client.get(f"/batches/{batch_id}", params={"search": name}).json()["certificates_total"] == 1


def test_interrupted_batches_can_be_retried(client: TestClient, db_session) -> None:
    batch_id = make_certificates(client, "Full Name,Phone\nAsha,1\n")
    card_batch = make_cards(client, "Name\nAsha\n", starter_id(client))["id"]
    db_session.query(Batch).update({"status": BatchStatus.GENERATING})
    db_session.query(IdCardBatch).update({"status": "generating"})
    db_session.commit()
    assert client.post(f"/batches/{batch_id}/generate").status_code == 409

    fail_interrupted_batches()
    for url in (f"/batches/{batch_id}", f"/id-cards/batches/{card_batch}"):
        assert client.get(url).json()["status"] == "failed"
        assert client.post(f"{url}/generate").status_code == 200
        assert client.get(url).json()["status"] == "completed"


def test_helpers() -> None:
    assert files.safe_filename("TS-99990-01") == "TS-99990-01"
    assert files.safe_filename("a/b") != files.safe_filename("a_b")
    assert "/" not in files.safe_filename("../../etc/passwd") and not files.safe_filename("../x").startswith(".")
    assert files.read_table("Name\nJosé\n".encode("cp1252"), ".csv")["Name"][0] == "José"
    long_name = card_templates.render(CARD_SVG, {"name": "A" * 60}, "E", "", "", None)
    assert 'font-size="20"' not in long_name
    assert svg_engine.resolve_computed_field("VERIFICATION_URL", "A/1", "https://x.io") == "https://x.io/verify/A%2F1"


def test_innohacks_card_prints_the_personal_id_and_fits_long_values(monkeypatch) -> None:
    from app.services import id_card_engine as engine
    # The real artwork belongs to the event, so it isn't part of the repository
    monkeypatch.setattr(engine, "load_innohacks_template_svg", lambda side: '<svg viewBox="0 0 288 432"></svg>')
    data = {"name": "A" * 45, "registration_id": "TS-99991", "participant_id": "TS-99991-01", "seat_no": "LAB 1, R1-S01"}
    assert "TS-99991-01" in engine.generate_innohacks_back_svg(data)
    front = engine.generate_innohacks_front_svg(data)
    size = lambda y: float(front.split(f'y="{y}"')[1].split('font-size="')[1].split('"')[0])
    assert size("211") < 11.5
    assert float(front.split('x="196" y="283"')[1].split('font-size="')[1].split('"')[0]) < 10
