"""Door check-in: scan a card, mark the person present, warn about repeats."""

import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import parse_qs, unquote, urlparse

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import Context, organiser, volunteer
from app.models import CardStatus, CheckIn, IdCardBatch, ParticipantCard
from app.services.files import slugify

router = APIRouter()


class Scan(BaseModel):
    """What the QR code says, or an ID typed by hand."""

    code: str = Field(min_length=1, max_length=1000)


def _event(batch_id: uuid.UUID, context: Context, db: Session) -> IdCardBatch:
    batch = db.query(IdCardBatch).filter_by(id=batch_id, club_id=context.club_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Event not found")
    return batch


def _card_id_from(code: str) -> str:
    """The card ID inside a verification link, or the text itself."""
    code = code.strip()
    if "://" not in code:
        return code
    address = urlparse(code)
    if "/verify/" in address.path:
        return unquote(address.path.split("/verify/", 1)[1])
    return parse_qs(address.query).get("id", [code])[0]


def _person(card: ParticipantCard) -> Dict[str, Any]:
    return {
        "card_id": str(card.id), "participant_id": card.participant_id, "name": card.name, "role": card.role, "team_name": card.team_name,
    }


def _counts(db: Session, batch_id: uuid.UUID) -> Dict[str, int]:
    cards = db.query(func.count(ParticipantCard.id)).filter(
        ParticipantCard.batch_id == batch_id, ParticipantCard.status == CardStatus.GENERATED
    ).scalar()
    return {"expected": cards, "present": db.query(func.count(CheckIn.id)).filter(CheckIn.batch_id == batch_id).scalar()}


@router.get("/events")
def list_events(context: Context = Depends(volunteer), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Events with cards that can be scanned, newest first."""
    batches = db.query(IdCardBatch).filter(
        IdCardBatch.club_id == context.club_id, IdCardBatch.completed_rows > 0
    ).order_by(IdCardBatch.created_at.desc()).all()
    return [{"id": str(b.id), "event_name": b.event_name, **_counts(db, b.id)} for b in batches]


@router.get("/{batch_id}")
def read_event(batch_id: uuid.UUID, context: Context = Depends(volunteer), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Attendance so far and the latest arrivals."""
    batch = _event(batch_id, context, db)
    latest = db.query(CheckIn, ParticipantCard).join(ParticipantCard, ParticipantCard.id == CheckIn.card_id).filter(
        CheckIn.batch_id == batch_id
    ).order_by(CheckIn.checked_in_at.desc()).limit(20).all()
    return {
        "id": str(batch.id), "event_name": batch.event_name, **_counts(db, batch_id),
        "latest": [{**_person(card), "at": entry.checked_in_at, "by": entry.checked_in_by} for entry, card in latest],
    }


@router.post("/{batch_id}")
def check_in(
    batch_id: uuid.UUID, scan: Scan, context: Context = Depends(volunteer), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Marks a person present, or explains why not."""
    _event(batch_id, context, db)
    card_id = _card_id_from(scan.code)
    card = db.query(ParticipantCard).join(IdCardBatch).filter(
        IdCardBatch.club_id == context.club_id, func.upper(ParticipantCard.participant_id) == card_id.upper()
    ).first()
    if not card:
        return {"result": "unknown", "scanned": card_id[:100], **_counts(db, batch_id)}
    person = _person(card)
    if card.batch_id != batch_id:
        return {"result": "other_event", "event_name": card.batch.event_name, **person, **_counts(db, batch_id)}
    if card.is_revoked or card.status != CardStatus.GENERATED:
        return {"result": "cancelled", **person, **_counts(db, batch_id)}

    entry = CheckIn(card_id=card.id, batch_id=batch_id, checked_in_by=context.user.name)
    try:
        db.add(entry)
        db.commit()
        result = "welcome"
    except IntegrityError:
        # The database allows one entry per card, even when two phones scan at the same moment
        db.rollback()
        entry = db.query(CheckIn).filter_by(card_id=uuid.UUID(person["card_id"])).one()
        result = "repeat"
    return {"result": result, "at": entry.checked_in_at, "by": entry.checked_in_by, **person, **_counts(db, batch_id)}


@router.delete("/{batch_id}/{card_id}", status_code=204)
def undo_check_in(
    batch_id: uuid.UUID, card_id: uuid.UUID, context: Context = Depends(volunteer), db: Session = Depends(get_db)
) -> None:
    """Takes back a check-in made by mistake."""
    _event(batch_id, context, db)
    db.query(CheckIn).filter_by(batch_id=batch_id, card_id=card_id).delete()
    db.commit()


@router.get("/{batch_id}/export")
def export_attendance(batch_id: uuid.UUID, context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Response:
    """Attendance list as a spreadsheet file."""
    batch = _event(batch_id, context, db)
    rows = db.query(ParticipantCard, CheckIn).outerjoin(CheckIn, CheckIn.card_id == ParticipantCard.id).filter(
        ParticipantCard.batch_id == batch_id
    ).order_by(ParticipantCard.row_index).all()

    def safe(value: Any) -> str:
        # Excel runs cells that start like a formula
        text = str(value or "")
        return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Name", "Role", "Team", "College", "Present", "Checked in at (UTC)", "Checked in by"])
    for card, entry in rows:
        when = datetime.fromtimestamp(entry.checked_in_at, timezone.utc).strftime("%Y-%m-%d %H:%M") if entry else ""
        writer.writerow([
            *map(safe, (card.participant_id, card.name, card.role, card.team_name, card.college)),
            "Yes" if entry else "No", when, safe(entry.checked_in_by) if entry else "",
        ])
    return Response(
        "\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slugify(batch.event_name)}-attendance.csv"'},
    )
