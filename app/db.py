"""Database configuration and session management for CertifyPro."""

import json
import logging
from typing import Any, Generator
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from app.config import settings

logger = logging.getLogger("certifypro.db")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    pass


# SQLite needs check_same_thread=False; ignored by other dialects
_connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}


def store_json(value: Any) -> str:
    """Keeps names such as José readable in the database, so they can be searched."""
    return json.dumps(value, ensure_ascii=False)


# Create SQLAlchemy engine using settings.DATABASE_URL
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    echo=False,
    connect_args=_connect_args,
    json_serializer=store_json,
)

# Configured SessionLocal factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


def init_db() -> None:
    """Creates missing tables, and columns added to tables by newer versions.

    Only ever adds. Renaming or removing a column needs an Alembic migration.
    """
    import app.models  # noqa: F401 – registers all ORM models with Base.metadata
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            present = {column["name"] for column in inspect(connection).get_columns(table.name)}
            for column in table.columns:
                if column.name not in present:
                    kind = column.type.compile(engine.dialect)
                    connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {kind}'))
                    logger.info("Added column %s.%s", table.name, column.name)


def fail_interrupted_batches() -> None:
    """Marks batches that were still generating when the server stopped as failed.

    Generation runs inside this process, so nothing can be in progress at startup.
    Without this they would show as "generating" forever and could not be retried.
    """
    # ponytail: assumes one server process; use a real job queue before running several
    from app.models import Batch, BatchStatus, Certificate, IdCardBatch, ParticipantCard
    with SessionLocal() as db:
        db.query(Batch).filter(Batch.status == BatchStatus.GENERATING).update({"status": BatchStatus.FAILED})
        db.query(IdCardBatch).filter(IdCardBatch.status == "generating").update({"status": "failed"})
        for model in (ParticipantCard, Certificate):
            db.query(model).filter(model.email_status == "queued").update(
                {"email_status": "failed", "email_error": "The server stopped before this was sent."}
            )
        db.commit()


def get_db() -> Generator[Session, None, None]:
    """Dependency for providing a transactional database session per request.

    Yields:
        Session: Active SQLAlchemy session instance.
    """
    db = SessionLocal()
    try:
        yield db
    except Exception as exc:
        logger.error("Database session exception encountered: %s", exc, exc_info=True)
        db.rollback()
        raise
    finally:
        db.close()
