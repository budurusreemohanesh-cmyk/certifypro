"""The website and API served together."""

import pytest
from fastapi.testclient import TestClient

from app import web


@pytest.fixture(name="site")
def fixture_site(client: TestClient, tmp_path, monkeypatch) -> TestClient:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<p>website</p>")
    (dist / "assets" / "a.js").write_text("1")
    (tmp_path / "secret.txt").write_text("secret")
    monkeypatch.setattr(web, "DIST", str(dist))
    return TestClient(web.app, cookies=dict(client.cookies))


def test_pages_files_and_api_do_not_clash(site: TestClient) -> None:
    # /batches is both a page and an API address
    assert site.get("/batches").text == "<p>website</p>"
    assert site.get("/api/batches").json() == []
    assert site.get("/verify/A%2F1").text == "<p>website</p>"
    assert site.get("/api/id-cards/verify/A%2F1").json()["status"] == "not_found"
    assert "immutable" in site.get("/assets/a.js").headers["cache-control"]
    assert site.get("/api/nothing-here").status_code == 404


def test_files_outside_the_website_stay_private(site: TestClient) -> None:
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/..%5csecret.txt", "/assets/..%2f..%2fsecret.txt"):
        assert "secret" not in site.get(path).text


def test_safety_headers(site: TestClient) -> None:
    page = site.get("/").headers
    assert "script-src 'self'" in page["content-security-policy"] and "frame-ancestors 'none'" in page["content-security-policy"]
    assert "camera=(self)" in page["permissions-policy"]
    assert site.get("/api/club").headers["cache-control"] == "no-store"
