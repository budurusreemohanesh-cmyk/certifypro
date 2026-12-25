"""Unit tests for database models using SQLite in-memory database."""

import uuid
from typing import Generator
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.db import Base
from app.models.template import Template
from app.models.batch import Batch, BatchStatus
from app.models.certificate import Certificate, CertificateStatus


@pytest.fixture(name="db_session")
def fixture_db_session() -> Generator[Session, None, None]:
    """Provides an isolated in-memory SQLite database session for unit tests.

    Yields:
        Session: Active SQLAlchemy session connected to in-memory DB.
    """
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    SessionTesting = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionTesting()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def test_template_creation_and_json_roundtrip(db_session: Session) -> None:
    """Test Template model creation and JSON field_schema round-trip serialization."""
    field_schema = [
        {"key": "RECIPIENT_NAME", "label": "Recipient Name", "required": True, "source": "spreadsheet"},
        {"key": "EVENT_TITLE", "label": "Event Title", "required": True, "source": "spreadsheet"},
        {"key": "CERTIFICATE_ID", "label": "Certificate ID", "required": True, "source": "computed"}
    ]

    template = Template(
        name="Annual Award Template",
        svg_content="<svg><text id='RECIPIENT_NAME'>Name</text></svg>",
        field_schema=field_schema
    )
    db_session.add(template)
    db_session.commit()
    db_session.refresh(template)

    assert isinstance(template.id, uuid.UUID)
    assert template.name == "Annual Award Template"
    assert len(template.field_schema) == 3
    assert template.field_schema[0]["key"] == "RECIPIENT_NAME"
    assert template.field_schema[2]["source"] == "computed"


def test_batch_creation_and_column_mapping_json(db_session: Session) -> None:
    """Test Batch model creation linked to Template and column_mapping JSON round-trip."""
    template = Template(
        name="Conference Template",
        svg_content="<svg></svg>",
        field_schema=[{"key": "PARTICIPANT_NAME", "label": "Participant Name", "required": True, "source": "spreadsheet"}]
    )
    db_session.add(template)
    db_session.commit()

    column_mapping = {"Full Name": "PARTICIPANT_NAME"}
    batch = Batch(
        template_id=template.id,
        event_name="Tech Summit 2026",
        column_mapping=column_mapping,
        status=BatchStatus.DRAFT,
        total_rows=100
    )
    db_session.add(batch)
    db_session.commit()
    db_session.refresh(batch)

    assert isinstance(batch.id, uuid.UUID)
    assert batch.template_id == template.id
    assert batch.status == BatchStatus.DRAFT
    assert batch.column_mapping["Full Name"] == "PARTICIPANT_NAME"
    assert batch.total_rows == 100
    assert batch.completed_rows == 0


def test_certificate_creation_and_field_values_json(db_session: Session) -> None:
    """Test Certificate model creation linked to Batch and dynamic field_values JSON round-trip."""
    template = Template(
        name="Workshop Template",
        svg_content="<svg></svg>",
        field_schema=[{"key": "STUDENT_NAME", "label": "Student Name", "required": True, "source": "spreadsheet"}]
    )
    db_session.add(template)
    db_session.commit()

    batch = Batch(
        template_id=template.id,
        event_name="AI Workshop",
        column_mapping={"Name": "STUDENT_NAME"},
        status=BatchStatus.GENERATING
    )
    db_session.add(batch)
    db_session.commit()

    cert_id = f"CERT-{uuid.uuid4().hex[:8].upper()}"
    field_values = {
        "STUDENT_NAME": "Alice Smith",
        "WORKSHOP_DATE": "2026-07-20",
        "VERIFICATION_URL": f"https://certifypro.local/verify/{cert_id}"
    }

    certificate = Certificate(
        batch_id=batch.id,
        certificate_id=cert_id,
        field_values=field_values,
        status=CertificateStatus.GENERATED,
        svg_path="storage/output/svg/cert_1.svg",
        pdf_path="storage/output/pdf/cert_1.pdf",
        png_path="storage/output/png/cert_1.png",
        qr_code_path="storage/output/qr/cert_1.png"
    )
    db_session.add(certificate)
    db_session.commit()
    db_session.refresh(certificate)

    assert isinstance(certificate.id, uuid.UUID)
    assert certificate.batch_id == batch.id
    assert certificate.certificate_id == cert_id
    assert certificate.field_values["STUDENT_NAME"] == "Alice Smith"
    assert certificate.field_values["WORKSHOP_DATE"] == "2026-07-20"
    assert certificate.status == CertificateStatus.GENERATED
    assert certificate.pdf_path == "storage/output/pdf/cert_1.pdf"


def test_cascading_deletes(db_session: Session) -> None:
    """Test that deleting a Template cascades deletion to associated Batches and Certificates."""
    template = Template(name="Cascade Test", svg_content="<svg></svg>", field_schema=[])
    db_session.add(template)
    db_session.commit()

    batch = Batch(template_id=template.id, event_name="Cascade Event", column_mapping={})
    db_session.add(batch)
    db_session.commit()

    certificate = Certificate(
        batch_id=batch.id,
        certificate_id="CERT-CASCADE-1",
        field_values={"KEY": "VAL"}
    )
    db_session.add(certificate)
    db_session.commit()

    # Delete template
    db_session.delete(template)
    db_session.commit()

    # Assert batches and certificates are deleted
    assert db_session.query(Batch).filter_by(id=batch.id).first() is None
    assert db_session.query(Certificate).filter_by(id=certificate.id).first() is None
