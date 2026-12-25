"""Shared pytest fixtures for CertifyPro test suite."""

import os
from pathlib import Path
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker, Session

import app.db as db_module
import pdf_export
from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.services.security import reset_limits


def sign_up(client: TestClient, email: str = "owner@example.com", club: str = "Test Club") -> None:
    """Creates an account and leaves the client signed in to it."""
    form = {"name": "Olive Owner", "email": email, "password": "correct horse", "club_name": club}
    response = client.post("/auth/signup", json=form)
    assert response.status_code == 201, response.text


@pytest.fixture(name="db_session")
def fixture_db_session() -> Generator[Session, None, None]:
    """Provides a thread-safe, shared in-memory SQLite database session for API and background task tests.

    Yields:
        Session: Active SQLAlchemy session connected to shared in-memory DB.
    """
    # Set TEST_DATABASE_URL to an empty PostgreSQL database to run the same tests there
    url = os.environ.get("TEST_DATABASE_URL")
    engine = create_engine(url, json_serializer=db_module.store_json) if url else create_engine(
        "sqlite:///:memory:",
        json_serializer=db_module.store_json,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    # Save original DB engine and SessionLocal
    old_engine = db_module.engine
    old_session_local = db_module.SessionLocal

    # Override module-level engine and SessionLocal so background tasks use the test DB
    db_module.engine = engine
    db_module.SessionLocal = TestingSessionLocal

    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        db_module.engine = old_engine
        db_module.SessionLocal = old_session_local


@pytest.fixture(name="client")
def fixture_client(db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Provides a TestClient with overridden get_db dependency and temporary storage root.

    Args:
        db_session: Active in-memory test database session.
        tmp_path: Pytest temporary directory.

    Yields:
        TestClient: Configured test client instance.
    """
    def override_get_db() -> Generator[Session, None, None]:
        # One session per request, like the real app. Sharing a session would return cached rows.
        db = db_module.SessionLocal()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(settings, "LOGIN_REQUIRED", True)
    # Small drawings keep the tests quick. test_pdf_export.py checks real sizes.
    monkeypatch.setattr(pdf_export, "ARTWORK_DPI", 40)
    monkeypatch.setattr(pdf_export, "DETAIL_DPI", 40)
    monkeypatch.setattr(settings, "OUTPUT_DPI", 40)

    # Override STORAGE_ROOT for tests
    old_storage = settings.STORAGE_ROOT
    settings.STORAGE_ROOT = str(tmp_path / "test_storage")

    app.dependency_overrides[get_db] = override_get_db
    reset_limits()
    with TestClient(app) as test_client:
        sign_up(test_client)
        yield test_client

    app.dependency_overrides.clear()
    settings.STORAGE_ROOT = old_storage
