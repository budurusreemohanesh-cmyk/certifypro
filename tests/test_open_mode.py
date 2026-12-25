"""Using the app without login, the overview, search and thumbnails."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import Club, Template, User
from tests.conftest import sign_up
from tests.test_batch_workflows import CERT_SVG, make_cards, make_certificates, starter_id


@pytest.fixture(name="visitor")
def fixture_visitor(db_session, tmp_path, monkeypatch):
    """Someone who just opens the app, on an installation that already has data."""
    monkeypatch.setattr(settings, "STORAGE_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "OUTPUT_DPI", 40)
    monkeypatch.setattr(settings, "LOGIN_REQUIRED", False)
    db_session.add(Template(name="Old design", svg_content=CERT_SVG, field_schema=[]))
    db_session.commit()
    with TestClient(app, base_url="http://localhost:8010") as client:
        yield client


def test_everything_works_without_signing_in(visitor: TestClient) -> None:
    me = visitor.get("/auth/me").json()
    assert (me["login_required"], me["role"], me["user"]["is_admin"]) == (False, "owner", True)
    assert [t["name"] for t in visitor.get("/templates").json()] == ["Old design"]
    assert visitor.get("/auth/options").json()["signup"] is False
    assert visitor.post("/club/invites", json={"role": "owner"}).status_code == 409


def test_other_websites_are_refused(visitor: TestClient) -> None:
    change = lambda **headers: visitor.patch("/club", json={"name": "Hacked"}, headers=headers).status_code
    assert change(Origin="https://evil.example") == change(Origin="null") == 403
    assert change(Origin="http://192.168.1.1") == 403
    assert change(Origin="http://localhost:5173") == change(Origin="http://localhost:8010") == change() == 200
    # A hostile name that points at this computer
    assert visitor.get("/overview", headers={"Host": "evil.example"}).status_code == 403
    # Phones on the same network use the computer's number
    assert visitor.get("/overview", headers={"Host": "192.168.1.20:8010"}).status_code == 200


def test_links_point_to_where_the_app_is_used(visitor: TestClient) -> None:
    visitor.patch("/club", json={"name": "A"}, headers={"Origin": "http://localhost:8010"})
    visitor.patch("/club", json={"name": "B"}, headers={"Origin": "http://localhost:5173"})
    assert visitor.get("/settings").json()["public_app_url"] == "http://localhost:8010"


def test_turning_login_on_later_keeps_the_data(visitor: TestClient, db_session, monkeypatch) -> None:
    monkeypatch.setattr(settings, "LOGIN_REQUIRED", True)
    assert visitor.get("/templates").status_code == 401
    sign_up(visitor, "me@example.com", "Real Club")
    assert [t["name"] for t in visitor.get("/templates").json()] == ["Old design"]
    assert visitor.get("/auth/me").json()["user"]["is_admin"] is True
    second = TestClient(app)
    sign_up(second, "two@example.com", "Two")
    assert second.get("/templates").json() == []
    assert (db_session.query(User).count(), db_session.query(Club).count()) == (2, 2)


def test_sample_event_and_overview(visitor: TestClient) -> None:
    empty = visitor.get("/overview").json()
    assert empty["totals"]["cards"] == 0 and empty["recent"] == empty["attention"] == []
    batch = visitor.post("/overview/sample").json()["id"]
    assert visitor.post("/overview/sample").status_code == 409
    card = visitor.get(f"/id-cards/batches/{batch}").json()["cards"][0]
    visitor.post(f"/check-in/{batch}", json={"code": card["participant_id"]})
    make_cards(visitor, "Name\nZoya\n", starter_id(visitor))
    overview = visitor.get("/overview").json()
    assert overview["totals"] == {"cards": 6, "certificates": 0, "present": 1, "emailed": 0, "designs": 1}
    assert [(a["event_name"], a["reason"]) for a in overview["attention"]] == [("Robo Fest 2026", "draft")]
    assert overview["events"] == [{"id": batch, "event_name": "Robo Fest", "expected": 6, "present": 1}]


def test_search_finds_people_in_this_club_only(client: TestClient) -> None:
    cards = make_cards(client, "Name,Registration ID\nAsha Rao,A-1\n", starter_id(client))["id"]
    client.post(f"/id-cards/batches/{cards}/generate")
    make_certificates(client, "Full Name,Phone\nAsha Núñez,1\n")
    find = lambda who, text: [p["name"] for p in who.get("/overview/search", params={"q": text}).json()]
    assert find(client, "asha") == ["Asha Rao", "Asha Núñez"]
    assert find(client, "a-1") == ["Asha Rao"] and find(client, "a") == [] and find(client, "%%") == []
    other = TestClient(app)
    sign_up(other, "rival@example.com", "Rival")
    assert find(other, "asha") == []


def test_thumbnails(client: TestClient) -> None:
    make_certificates(client, "Full Name,Phone\nAsha,1\n")
    for url in (f"/id-cards/templates/{starter_id(client)}", f"/templates/{client.get('/templates').json()[0]['id']}"):
        picture = client.get(f"{url}/thumbnail")
        assert picture.headers["content-type"] == "image/jpeg" and 1000 < len(picture.content) < 100_000
