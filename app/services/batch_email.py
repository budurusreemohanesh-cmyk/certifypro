"""Emails people in a batch their own card or certificate."""

import logging
import os
import smtplib
import uuid
from typing import Any, Dict, List, Optional, Type, Union

import pandas as pd
from fastapi import BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

import app.db as db_module
from app.config import settings
from app.deps import Context
from app.models import Certificate, CertificateStatus, ParticipantCard
from app.services import mailer
from app.services.app_settings import get_app_settings, verification_url
from app.services.files import safe_filename

logger = logging.getLogger("certifypro.batch_email")

Record = Union[ParticipantCard, Certificate]


class EmailRequest(BaseModel):
    """What to send, and which spreadsheet column has the addresses."""

    column: str
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)
    # Normally people who already got their email are left alone
    resend: bool = False


def _public_id(record: Record) -> str:
    return record.participant_id if isinstance(record, ParticipantCard) else record.certificate_id


def _row_of(record: Record) -> int:
    if record.row_index is not None:
        return record.row_index
    # Certificates made before rows were stored end in the row number
    return int(record.certificate_id.rsplit("-", 1)[-1]) - 1


def _ready_records(db: Session, model: Type[Record], batch_id: uuid.UUID) -> List[Record]:
    return db.query(model).filter(model.batch_id == batch_id, model.status == CertificateStatus.GENERATED.value).all()


def _check(context: Context, df: Optional[pd.DataFrame], request: EmailRequest) -> None:
    if context.club.is_demo:
        raise HTTPException(status_code=403, detail="The demo doesn't send email.")
    if not mailer.is_ready():
        raise HTTPException(status_code=409, detail="Email isn't set up on this site yet.")
    if df is None:
        raise HTTPException(status_code=409, detail="The spreadsheet for this batch is missing, so there are no addresses.")
    if request.column not in df.columns:
        raise HTTPException(status_code=422, detail="Choose the column that has the email addresses.")


def _address(df: pd.DataFrame, record: Record, column: str) -> str:
    row = _row_of(record)
    value = df[column].get(row) if row in df.index else None
    return "" if value is None or pd.isna(value) else str(value).strip()


def _compose(record: Record, name: str, request: Dict[str, Any], to: str) -> Any:
    link = verification_url(request["base_url"], _public_id(record))
    text = {}
    for part in ("subject", "message"):
        text[part] = request[part].replace("{name}", name).replace("{event}", request["event_name"]).replace("{link}", link)
    path = os.path.join(settings.STORAGE_ROOT, record.pdf_path or "")
    if not record.pdf_path or not os.path.exists(path):
        raise FileNotFoundError("The file is missing. Restore the batch, then send again.")
    with open(path, "rb") as file:
        attachment = (f"{safe_filename(_public_id(record))}.pdf", file.read())
    return mailer.build(to, text["subject"], text["message"], request["club_name"], request["reply_to"], attachment)


def _details(db: Session, context: Context, event_name: str, request: EmailRequest) -> Dict[str, Any]:
    return {
        "subject": request.subject, "message": request.message, "event_name": event_name,
        "club_name": context.club.name, "reply_to": context.user.email,
        "base_url": get_app_settings(db)["public_app_url"],
    }


def send_test(
    db: Session, context: Context, model: Type[Record], batch: Any, df: Optional[pd.DataFrame], request: EmailRequest,
    name_of: Any,
) -> Dict[str, str]:
    """Sends the first person's email to the organiser instead."""
    _check(context, df, request)
    records = _ready_records(db, model, batch.id)
    if not records:
        raise HTTPException(status_code=409, detail="Nothing has been created in this batch yet.")
    try:
        message = _compose(records[0], name_of(records[0]), _details(db, context, batch.event_name, request), context.user.email)
        with mailer.connection() as server:
            server.send_message(message)
    except FileNotFoundError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (OSError, smtplib.SMTPException) as error:
        logger.error("Test email failed: %s", error)
        raise HTTPException(status_code=502, detail=f"The mail server refused: {explain(error)}") from error
    return {"sent_to": context.user.email}


def start(
    db: Session, context: Context, model: Type[Record], batch: Any, df: Optional[pd.DataFrame], request: EmailRequest,
    tasks: BackgroundTasks, name_of: Any,
) -> Dict[str, int]:
    """Queues everyone who has an address, then sends in the background."""
    _check(context, df, request)
    if db.query(model).filter(model.batch_id == batch.id, model.email_status == "queued").first():
        raise HTTPException(status_code=409, detail="Emails for this batch are already being sent.")
    queued = without_address = 0
    for record in _ready_records(db, model, batch.id):
        if record.email_status == "sent" and not request.resend:
            continue
        address = _address(df, record, request.column)
        if not mailer.is_address(address):
            record.email_status, record.email_error = "failed", "No valid email address in the spreadsheet."
            without_address += 1
            continue
        record.email, record.email_status, record.email_error = address, "queued", None
        queued += 1
    db.commit()
    if queued:
        tasks.add_task(_send_queued, model, batch.id, _details(db, context, batch.event_name, request), name_of)
    return {"queued": queued, "without_address": without_address}


def explain(error: Exception) -> str:
    """The useful part of a mail server's answer."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        error = next(iter(error.recipients.values()))  # type: ignore[assignment]
        return error[1].decode(errors="replace")[:200]  # type: ignore[index]
    if isinstance(error, smtplib.SMTPResponseException):
        answer = error.smtp_error
        return (answer.decode(errors="replace") if isinstance(answer, bytes) else str(answer))[:200]
    return str(error)[:200] or type(error).__name__


def _send_queued(model: Type[Record], batch_id: uuid.UUID, details: Dict[str, Any], name_of: Any) -> None:
    """Sends one by one, saving each result so progress shows and nobody is emailed twice."""
    with db_module.SessionLocal() as db:
        waiting = db.query(model).filter(model.batch_id == batch_id, model.email_status == "queued")
        try:
            while (record := waiting.first()):
                with mailer.connection() as server:
                    while record:
                        try:
                            server.send_message(_compose(record, name_of(record), details, record.email))
                            record.email_status = "sent"
                        except (smtplib.SMTPServerDisconnected, ConnectionError) as error:
                            # Give up on this person, then carry on with a fresh connection
                            record.email_status, record.email_error = "failed", explain(error)
                            db.commit()
                            break
                        except (OSError, ValueError, smtplib.SMTPException) as error:
                            record.email_status, record.email_error = "failed", explain(error)
                        db.commit()
                        record = waiting.first()
        except (OSError, smtplib.SMTPException) as error:
            logger.error("Could not reach the mail server: %s", error)
            waiting.update({"email_status": "failed", "email_error": f"Mail server problem: {explain(error)}"})
            db.commit()


def summary(db: Session, model: Type[Record], batch_id: uuid.UUID) -> Dict[str, int]:
    """How many emails were sent, failed or are waiting."""
    counts = dict(
        db.query(model.email_status, func.count()).filter(model.batch_id == batch_id).group_by(model.email_status).all()
    )
    return {state: counts.get(state, 0) for state in ("queued", "sent", "failed")}


def suggest_column(columns: List[str]) -> Optional[str]:
    """The column that most likely has email addresses."""
    names = {re_squash(column): column for column in reversed(columns)}
    exact = next((names[n] for n in ("email", "emailid", "emailaddress", "mail", "mailid") if n in names), None)
    return exact or next((column for column in columns if "mail" in column.lower()), None)


def re_squash(text: str) -> str:
    """Lower case without spaces or punctuation."""
    return "".join(ch for ch in text.lower() if ch.isalnum())
