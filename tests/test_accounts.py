"""Who can get in, and what they can reach."""

import re
import uuid

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import Batch, Club, IdCardBatch, IdCardTemplate, LoginSession, Template, User
from app.models.account import now
from app.services.clubs import delete_expired_demos
from tests.conftest import sign_up
from tests.test_batch_workflows import CARD_SVG, CERT_SVG, make_cards, make_certificates, starter_id, upload

PUBLIC = {
    "/health", "/auth/options", "/auth/signup", "/auth/login", "/auth/logout", "/auth/invite/{token}", "/auth/forgot",
    "/auth/reset", "/auth/demo", "/verify/{certificate_id:path}", "/id-cards/verify/{participant_id:path}",
}


def every_route():
    return [(method, route.path) for route in app.routes if isinstance(route, APIRoute) for method in route.methods]


def call(client: TestClient, method: str, path: str, ids: dict):
    """Calls a route with real IDs and a body that is valid everywhere it matters."""
    url = re.sub(r"\{(\w+)(?::path)?\}", lambda m: str(ids.get(m.group(1), uuid.uuid4())), path)
    body = {
        "column_mapping": {"name": "Name"}, "column": "Name", "subject": "s", "message": "m", "code": "x", "role": "owner",
        "name": "x", "club_id": str(uuid.uuid4()), "current": "x", "password": "long enough", "public_app_url": "https://x.io",
        "output_dpi": 300, "template_id": ids.get("card_template"),
    }
    if method in ("GET", "DELETE"):
        return client.request(method, url)
    if any(word in path for word in ("photo", "logo")) or (method == "PUT" and "template" in path) or (
        method == "POST" and re.fullmatch(r"(/id-cards)?/(templates|batches)", path)
    ):
        files = {k: upload(CARD_SVG) for k in ("file", "files", "front", "back")}
        form = {"template_id": ids["card_template" if "id-cards" in path else "template"], "event_name": "x", "name": "x", "design": '{"version": 1}'}
        return client.request(method, url, files=files, data=form)
    return client.request(method, url, json={} if path == "/templates/{template_id}/preview" else body)


@pytest.fixture(name="ids")
def fixture_ids(client: TestClient) -> dict:
    """One of everything, owned by the first club."""
    certificates = make_certificates(client, "Full Name,Phone\nAsha,1\n")
    design = client.post("/id-cards/templates", files={"front": upload(CARD_SVG)}).json()["id"]
    cards = make_cards(client, "Name\nAsha\n", design)["id"]
    client.post(f"/id-cards/batches/{cards}/generate")
    return {
        "certificate_batch": certificates, "card_batch": cards, "card_template": design,
        "template": client.get("/templates").json()[0]["id"],
        "certificate_id": client.get(f"/batches/{certificates}").json()["certificates"][0]["id"],
        "card_id": client.get(f"/id-cards/batches/{cards}").json()["cards"][0]["id"],
        "user_id": client.get("/auth/me").json()["user"]["id"],
    }


def ids_for(path: str, ids: dict) -> dict:
    kind = "card_batch" if path.startswith(("/id-cards", "/check-in")) else "certificate_batch"
    return {**ids, "batch_id": ids[kind], "template_id": ids["card_template" if path.startswith("/id-cards") else "template"]}


def test_every_route_refuses_strangers(client: TestClient, ids: dict) -> None:
    stranger = TestClient(app)
    checked = 0
    for method, path in every_route():
        if path not in PUBLIC:
            assert call(stranger, method, path, ids_for(path, ids)).status_code == 401, (method, path)
            checked += 1
    assert checked > 45


def test_clubs_cannot_reach_each_other(client: TestClient, ids: dict, db_session) -> None:
    before = [db_session.query(model).count() for model in (Batch, IdCardBatch, Template, IdCardTemplate)]
    other = TestClient(app)
    sign_up(other, "rival@example.com", "Rival Club")
    assert other.get("/auth/me").json()["user"]["is_admin"] is False
    assert other.get("/batches").json() == other.get("/id-cards/batches").json() == other.get("/templates").json() == []
    assert [t["name"] for t in other.get("/id-cards/templates").json()] == ["Classic Event Badge"]
    assert other.get("/check-in/events").json() == []
    assert len(other.get("/club").json()["members"]) == 1

    for method, path in every_route():
        if path not in PUBLIC and any(name in path for name in ("{batch_id}", "{template_id}", "{card_id}", "{certificate_id}", "{user_id}")):
            assert call(other, method, path, ids_for(path, ids)).status_code == 404, (method, path)
    # Nor through a form that names another club's design
    for path, design in (("/id-cards/batches", "card_template"), ("/batches", "template")):
        form = {"template_id": ids[design], "event_name": "x"}
        assert other.post(path, data=form, files={"file": upload("Name\nA\n", "p.csv")}).status_code == 404
    preview = {"template_id": ids["card_template"]}
    assert other.post("/id-cards/templates/preview", json=preview).status_code == 404
    borrowed_photo = {"template_id": starter_id(other), "batch_id": ids["card_batch"], "row_index": 0}
    assert other.post("/id-cards/templates/preview", json=borrowed_photo).status_code == 404
    db_session.expire_all()
    assert [db_session.query(model).count() for model in (Batch, IdCardBatch, Template, IdCardTemplate)] == before


def invite(client: TestClient, role: str, email: str) -> TestClient:
    link = client.post("/club/invites", json={"role": role}).json()["link"]
    token = link.rsplit("/", 1)[1]
    guest = TestClient(app)
    assert guest.get(f"/auth/invite/{token}").json()["club_name"] == "Test Club"
    joined = guest.post(f"/auth/invite/{token}", json={"name": "Vic", "email": email, "password": "long enough"})
    assert joined.status_code == 200, joined.text
    assert TestClient(app).post(f"/auth/invite/{token}", json={}).status_code == 404  # works once
    return guest


def test_volunteers_can_only_check_people_in(client: TestClient, ids: dict) -> None:
    helper = invite(client, "volunteer", "vic@example.com")
    allowed = {"/auth/me", "/auth/club", "/auth/password", "/check-in/events", "/check-in/{batch_id}", "/check-in/{batch_id}/{card_id}"}
    for method, path in every_route():
        if path not in PUBLIC:
            code = call(helper, method, path, ids_for(path, ids)).status_code
            assert (code != 403) if path in allowed else (code == 403), (method, path, code)


def test_roles_and_the_last_owner(client: TestClient) -> None:
    helper = invite(client, "organiser", "olga@example.com")
    assert helper.get("/batches").status_code == 200
    assert helper.post("/club/invites", json={"role": "owner"}).status_code == 403
    assert helper.put("/settings", json={"public_app_url": "https://evil.io", "output_dpi": 300}).status_code == 403

    members = {m["email"]: m["user_id"] for m in client.get("/club").json()["members"]}
    assert client.delete(f"/club/members/{members['owner@example.com']}").status_code == 409
    assert client.patch(f"/club/members/{members['owner@example.com']}", json={"role": "volunteer"}).status_code == 409
    assert client.delete(f"/club/members/{members['olga@example.com']}").status_code == 204
    assert helper.get("/batches").status_code == 401


def test_sign_in_out_and_password_changes(client: TestClient) -> None:
    browser = TestClient(app)
    wrong = browser.post("/auth/login", json={"email": "owner@example.com", "password": "nope nope"})
    unknown = browser.post("/auth/login", json={"email": "nobody@example.com", "password": "nope nope"})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    assert browser.post("/auth/signup", json={"name": "a", "email": "OWNER@example.com", "password": "long enough", "club_name": "b"}).status_code == 409
    assert browser.post("/auth/signup", json={"name": "a", "email": "a@b.co", "password": "short", "club_name": "b"}).status_code == 422

    signed_in = browser.post("/auth/login", json={"email": " Owner@Example.com ", "password": "correct horse"})
    cookie = signed_in.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert client.post("/auth/password", json={"current": "wrong", "password": "another one"}).status_code == 400
    assert client.post("/auth/password", json={"current": "correct horse", "password": "another one"}).status_code == 200
    assert browser.get("/auth/me").status_code == 401  # other browsers are signed out
    assert client.get("/auth/me").status_code == 200
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code == 401


def test_guessing_passwords_is_stopped(client: TestClient) -> None:
    attempt = lambda: client.post("/auth/login", json={"email": "owner@example.com", "password": "guess guess"}).status_code
    assert [attempt() for _ in range(11)] == [401] * 10 + [429]


def test_nothing_secret_is_stored(client: TestClient, db_session) -> None:
    token = client.cookies["certifypro_session"]
    link = client.post("/club/invites", json={"role": "volunteer"}).json()["link"]
    user = db_session.query(User).one()
    assert "correct horse" not in user.password_hash
    assert db_session.get(LoginSession, token) is None
    assert link.rsplit("/", 1)[1] not in str(client.get("/club").json())


def test_first_account_takes_over_earlier_data_and_later_ones_do_not(db_session, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "LOGIN_REQUIRED", True)
    with TestClient(app) as first:
        db_session.add(Template(name="Old", svg_content=CERT_SVG, field_schema=[]))
        db_session.commit()
        sign_up(first)
        assert [t["name"] for t in first.get("/templates").json()] == ["Old"]
        assert first.get("/auth/me").json()["user"]["is_admin"] is True
        second = TestClient(app)
        sign_up(second, "two@example.com", "Two")
        assert second.get("/templates").json() == []


def test_links_start_at_the_address_the_first_person_used(db_session, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "LOGIN_REQUIRED", True)
    with TestClient(app, headers={"Origin": "http://localhost:8010"}) as first:
        sign_up(first)
        assert first.get("/settings").json()["public_app_url"] == "http://localhost:8010"
        other = TestClient(app, headers={"Origin": "https://elsewhere.example"})
        sign_up(other, "two@example.com", "Two")
        assert first.get("/settings").json()["public_app_url"] == "http://localhost:8010"


def test_demo_is_private_limited_and_cleaned_up(client: TestClient, db_session, monkeypatch) -> None:
    visitor = TestClient(app)
    assert visitor.post("/auth/demo").status_code == 404
    monkeypatch.setattr(settings, "DEMO_ENABLED", True)
    assert visitor.post("/auth/demo").status_code == 201
    batch = visitor.get("/id-cards/batches").json()[0]
    assert (batch["status"], batch["completed_rows"]) == ("completed", 6)
    assert client.get("/id-cards/batches").json() == []
    assert visitor.post("/club/invites", json={"role": "owner"}).status_code == 403
    rows = "Name\n" + "A\n" * 26
    too_many = visitor.post("/id-cards/batches", data={"template_id": starter_id(visitor), "event_name": "x"}, files={"file": upload(rows, "p.csv")})
    assert too_many.status_code == 403

    club = db_session.query(Club).filter(Club.expires_at.isnot(None)).one()
    club.expires_at = now() - 1
    db_session.commit()
    delete_expired_demos(db_session)
    assert visitor.get("/auth/me").status_code == 401
    assert (db_session.query(Club).count(), db_session.query(User).count(), db_session.query(IdCardBatch).count()) == (1, 1, 0)
