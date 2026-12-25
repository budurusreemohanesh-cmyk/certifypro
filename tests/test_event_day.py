"""Photos, door check-in, emails and deleting data."""

import io
import os
import smtplib

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.services import mailer
from tests.test_batch_workflows import make_cards, make_certificates, starter_id, upload

PHOTO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 300" width="200" height="300"><rect width="200" height="300" fill="#fff"/>'
    '<image href="{{PHOTO}}" x="50" y="50" width="100" height="100" preserveAspectRatio="xMidYMid slice"/><text x="10" y="200">{{NAME}}</text></svg>'
)


def photo(colour: str, size=(1600, 1200), kind="JPEG") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, kind)
    return buffer.getvalue()


def colour_at(path: str, x: float, y: float) -> tuple:
    with Image.open(path) as image:
        return image.convert("RGB").getpixel((int(image.width * x), int(image.height * y)))


def test_photos_are_matched_cleaned_and_printed(client: TestClient) -> None:
    design = client.post("/id-cards/templates", files={"front": upload(PHOTO_SVG)}).json()["id"]
    csv = "Name,Registration ID,Photo\nAsha Rao,R-1,\nBen Mathew,TEAM,ben_face.JPG\nChen Wei,TEAM,\nDiya K,R-4,C:\\secret\\x.png\n"
    batch = make_cards(client, csv, design)
    url = f"/id-cards/batches/{batch['id']}"
    assert client.get(url).json()["uses_photos"] is True

    sent = [
        ("files", ("r 1.jpg", photo("red"), "image/jpeg")),
        ("files", ("Ben-Face.png", photo("blue", kind="PNG"), "image/png")),
        ("files", ("team.jpg", photo("green"), "image/jpeg")),
        ("files", ("stranger.jpg", photo("green"), "image/jpeg")),
        ("files", ("diya k.jpg", b"not an image", "image/jpeg")),
    ]
    answer = client.post(f"{url}/photos", files=sent).json()
    assert (answer["total"], answer["with_photo"]) == (4, 2)
    assert {p["file"] for p in answer["problems"]} == {"team.jpg", "stranger.jpg", "diya k.jpg"}
    assert [m["name"] for m in answer["missing"]] == ["Chen Wei", "Diya K"]
    one = client.post(f"{url}/photos", files={"files": ("any.jpg", photo("yellow"), "image/jpeg")}, data={"row_index": 2}).json()
    assert one["with_photo"] == 3
    stored = os.path.join(settings.STORAGE_ROOT, "id_cards", "photos", batch["id"], "0.jpg")
    with Image.open(stored) as saved:
        assert max(saved.size) == 900

    client.post(f"{url}/generate")
    cards = client.get(url).json()["cards"]
    assert [c["has_photo"] for c in cards] == [True, True, True, False]
    front = os.path.join(settings.STORAGE_ROOT, cards[0]["front_png_path"])
    red, green, blue = colour_at(front, 0.5, 1 / 3)
    assert red > 200 and green < 60 and blue < 60
    # The path in the spreadsheet must not be opened: Diya gets the plain silhouette
    diya = colour_at(os.path.join(settings.STORAGE_ROOT, cards[3]["front_png_path"]), 0.5, 0.29)
    assert max(diya) - min(diya) < 40

    changed = client.post(f"/id-cards/cards/{cards[0]['id']}/photo", files={"file": ("x.jpg", photo("blue"), "image/jpeg")})
    assert changed.status_code == 200, changed.text
    red, green, blue = colour_at(front, 0.5, 1 / 3)
    assert blue > 200 and red < 60
    assert client.post(f"{url}/photos", files=sent[:1]).status_code == 409


@pytest.fixture(name="event")
def fixture_event(client: TestClient) -> str:
    csv = "Name,Registration ID,Email\nAsha Rao,A/1,asha@example.com\nBen Mathew,B-2,ben@example.com\nChen Wei,C-3,not an address\n=cmd,D-4,\n"
    batch = make_cards(client, csv, starter_id(client))["id"]
    client.post(f"/id-cards/batches/{batch}/generate")
    return batch


def test_check_in(client: TestClient, event: str) -> None:
    url = f"/check-in/{event}"
    scan = lambda code, where=url: client.post(where, json={"code": code}).json()
    assert client.get("/check-in/events").json()[0]["expected"] == 4
    first = scan("https://cards.example.com/verify/A%2F1")
    assert (first["result"], first["name"], first["present"]) == ("welcome", "Asha Rao", 1)
    again = scan("a/1")
    assert (again["result"], again["at"], again["by"], again["present"]) == ("repeat", first["at"], "Olive Owner", 1)
    assert scan("http://localhost:5173/verify?id=B-2&mode=id-card")["result"] == "welcome"
    assert scan("Z-9")["result"] == "unknown"

    other = make_cards(client, "Name,Registration ID\nEve,E-5\n", starter_id(client))["id"]
    client.post(f"/id-cards/batches/{other}/generate")
    assert scan("E-5")["result"] == "other_event"
    assert [p["name"] for p in client.get(url).json()["latest"]].count("Asha Rao") == 1

    lines = client.get(f"{url}/export").text.splitlines()
    assert lines[1].startswith("A/1,Asha Rao") and ",Yes," in lines[1]
    assert ",No," in lines[3] and "'=cmd" in lines[4]
    assert client.delete(f"{url}/{first['card_id']}").status_code == 204
    assert client.get(url).json()["present"] == 1


class FakeServer:
    """Stands in for a mail server and remembers what it was given."""

    sent: list = []

    def __init__(self, *args, **options):
        pass

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        assert (user, password) == ("me", "secret")

    def quit(self):
        pass

    def send_message(self, message):
        if message["To"] == "ben@example.com" and not FakeServer.accept_ben:
            raise smtplib.SMTPRecipientsRefused({"ben@example.com": (550, b"No such user")})
        FakeServer.sent.append(message)


@pytest.fixture(name="mail")
def fixture_mail(monkeypatch) -> list:
    for name, value in (("SMTP_HOST", "mail.test"), ("SMTP_USER", "me"), ("SMTP_PASSWORD", "secret"), ("SMTP_FROM", "cards@example.com")):
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeServer)
    FakeServer.sent, FakeServer.accept_ben = [], False
    return FakeServer


def test_emailing_cards(client: TestClient, event: str, mail) -> None:
    url = f"/id-cards/batches/{event}"
    assert client.get(url).json()["email_column"] == "Email"
    form = {"column": "Email", "subject": "{event}: card for\r\nBcc: x@y.zz {name}", "message": "Hi {name}\n{link}"}
    assert client.post(f"{url}/email/test", json=form).json() == {"sent_to": "owner@example.com"}
    mail.sent.clear()

    assert client.post(f"{url}/email", json=form).json() == {"queued": 2, "without_address": 2}
    message = mail.sent[0]
    assert (message["To"], message["Bcc"], message["Reply-To"]) == ("asha@example.com", None, "owner@example.com")
    assert "Test Club" in message["From"] and "Robo Fest 2026" in message["Subject"]
    assert "Hi Asha Rao" in message.get_body().get_content() and "/verify/A%2F1" in message.get_body().get_content()
    attachment = next(message.iter_attachments())
    assert attachment.get_filename().endswith(".pdf") and attachment.get_content().startswith(b"%PDF")

    detail = client.get(url).json()
    assert detail["email"] == {"queued": 0, "sent": 1, "failed": 3}
    assert {c["name"]: c["email_error"] for c in detail["cards"]}["Ben Mathew"] == "No such user"

    # Sending again only reaches people who didn't get it
    mail.accept_ben = True
    client.post(f"{url}/email", json=form)
    assert [m["To"] for m in mail.sent] == ["asha@example.com", "ben@example.com"]


def test_emailing_certificates_and_missing_setup(client: TestClient, mail, monkeypatch) -> None:
    batch = make_certificates(client, "Full Name,Phone,E-mail\nAsha,1,asha@example.com\n")
    form = {"column": "E-mail", "subject": "s", "message": "{name}"}
    assert client.post(f"/batches/{batch}/email", json=form).json()["queued"] == 1
    assert mail.sent[0].get_body().get_content().strip() == "Asha"
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    assert client.post(f"/batches/{batch}/email", json=form).status_code == 409


def test_password_reset_by_email(client: TestClient, mail) -> None:
    assert client.post("/auth/forgot", json={"email": "nobody@example.com"}).status_code == 202
    assert mail.sent == []
    client.post("/auth/forgot", json={"email": "owner@example.com"})
    token = mail.sent[0].get_content().split("/reset/")[1].split()[0]
    assert client.post("/auth/reset", json={"token": token, "password": "brand new one"}).status_code == 200
    assert client.post("/auth/reset", json={"token": token, "password": "brand new two"}).status_code == 404
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json={"email": "owner@example.com", "password": "brand new one"}).status_code == 200


def test_deleting_a_batch_leaves_nothing_behind(client: TestClient, event: str) -> None:
    client.post(f"/check-in/{event}", json={"code": "B-2"})
    certificates = make_certificates(client, "Full Name,Phone\nAsha,1\n")
    assert client.delete(f"/id-cards/batches/{event}").status_code == 204
    assert client.delete(f"/batches/{certificates}").status_code == 204
    left = [f for _, _, names in os.walk(settings.STORAGE_ROOT) for f in names if not f.endswith(".svg")]
    assert left == []
    assert client.get("/id-cards/verify/B-2").json()["valid"] is False


def test_certificates_can_have_qr_codes(client: TestClient) -> None:
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><text>{{NAME}} {{EVENT_NAME}}</text><image href="{{QR_CODE}}" width="90" height="90"/></svg>'
    template = client.post("/templates", files={"file": upload(svg)}, data={"design": '{"version": 1}'}).json()
    assert client.get(f"/templates/{template['id']}").json()["design"] == {"version": 1}
    batch = client.post("/batches", data={"template_id": template["id"], "event_name": "Demo Day"}, files={"file": upload("Name\nAsha\n", "p.csv")}).json()
    assert batch["suggested_mapping"] == {"NAME": "Name"}
    client.patch(f"/batches/{batch['id']}/mapping", json={"column_mapping": {"NAME": "Name"}})
    client.post(f"/batches/{batch['id']}/generate")
    record = client.get(f"/batches/{batch['id']}/certificates").json()[0]
    assert "QR_CODE" not in record["field_values"] and record["field_values"]["EVENT_NAME"] == "Demo Day"
    drawn = client.get(f"/batches/certificates/{record['id']}/preview").json()["svg"]
    assert "data:image/png" in drawn and "Asha Demo Day" in drawn
    public = client.get(f"/verify/{record['certificate_id']}").json()
    assert public["issued_by"]["name"] == "Test Club" and "data:image" not in str(public["field_values"])
    # Issued designs are locked, so restored copies always match
    changed = client.put(f"/templates/{template['id']}", files={"file": upload(svg)}, data={"name": "n", "design": '{"version": 1}'})
    assert changed.status_code == 409
    assert client.delete(f"/templates/{template['id']}").status_code == 409
