"""The start page: totals, what needs attention, and search across everything."""

from typing import Any, Dict, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import String, cast, func
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import Context, organiser
from app.models import (
    Batch, CardStatus, Certificate, CertificateStatus, CheckIn, IdCardBatch, IdCardTemplate, ParticipantCard, Template,
)
from app.routers import batches, id_cards
from app.services import demo

router = APIRouter()


@router.get("")
def read_overview(context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Everything the start page shows."""
    club = context.club_id
    cards = db.query(ParticipantCard).join(IdCardBatch).filter(
        IdCardBatch.club_id == club, ParticipantCard.status == CardStatus.GENERATED
    )
    certificates = db.query(Certificate).join(Batch).filter(
        Batch.club_id == club, Certificate.status == CertificateStatus.GENERATED
    )
    present = dict(
        db.query(CheckIn.batch_id, func.count()).join(IdCardBatch, IdCardBatch.id == CheckIn.batch_id)
        .filter(IdCardBatch.club_id == club).group_by(CheckIn.batch_id).all()
    )

    everything = [
        {"kind": "id-card", **id_cards.batch_summary(b)} for b in db.query(IdCardBatch).filter(IdCardBatch.club_id == club)
    ] + [
        {"kind": "certificate", **batches.batch_summary(b)} for b in db.query(Batch).filter(Batch.club_id == club)
    ]
    everything.sort(key=lambda b: b["created_at"] or "", reverse=True)

    missing: Dict[str, int] = {}
    for batch_id, *files in cards.with_entities(ParticipantCard.batch_id, ParticipantCard.pdf_path):
        if not id_cards.stored_path(files[0]):
            missing[str(batch_id)] = missing.get(str(batch_id), 0) + 1
    for batch_id, *files in certificates.with_entities(Certificate.batch_id, Certificate.pdf_path):
        if not batches.stored_path(files[0]):
            missing[str(batch_id)] = missing.get(str(batch_id), 0) + 1

    attention: List[Dict[str, Any]] = []
    for batch in everything:
        reason = {"draft": "draft", "validating": "draft", "failed": "failed"}.get(batch["status"])
        reason = reason or ("missing_files" if batch["id"] in missing and batch["status"] == "completed" else None)
        if reason:
            attention.append({
                "kind": batch["kind"], "id": batch["id"], "event_name": batch["event_name"], "reason": reason,
                "count": missing.get(batch["id"], batch["total_rows"]), "created_at": batch["created_at"],
            })

    return {
        "totals": {
            "cards": cards.count(),
            "certificates": certificates.count(),
            "present": sum(present.values()),
            "emailed": cards.filter(ParticipantCard.email_status == "sent").count()
            + certificates.filter(Certificate.email_status == "sent").count(),
            "designs": db.query(IdCardTemplate).filter(IdCardTemplate.club_id == club).count()
            + db.query(Template).filter(Template.club_id == club).count(),
        },
        "attention": attention,
        "recent": everything[:5],
        "events": [
            {"id": b["id"], "event_name": b["event_name"], "expected": b["completed_rows"], "present": present[key]}
            for b in everything if b["kind"] == "id-card"
            for key in present if str(key) == b["id"]
        ][:4],
    }


@router.get("/search")
def search_people(q: str = "", context: Context = Depends(organiser), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Finds people by name or ID in every batch."""
    text = q.strip()
    if len(text) < 2:
        return []
    cards = db.query(ParticipantCard, IdCardBatch.event_name).join(IdCardBatch).filter(
        IdCardBatch.club_id == context.club_id,
        ParticipantCard.name.icontains(text, autoescape=True) | ParticipantCard.participant_id.icontains(text, autoescape=True),
    ).order_by(ParticipantCard.name).limit(8)
    certificates = db.query(Certificate, Batch.event_name).join(Batch).filter(
        Batch.club_id == context.club_id, Certificate.status == CertificateStatus.GENERATED,
        Certificate.certificate_id.icontains(text, autoescape=True)
        | cast(Certificate.field_values, String).icontains(text, autoescape=True),
    ).limit(8)
    found = [
        {"kind": "id-card", "batch_id": str(c.batch_id), "id": c.participant_id, "name": c.name, "event_name": event}
        for c, event in cards
    ] + [
        {
            "kind": "certificate", "batch_id": str(c.batch_id), "id": c.certificate_id,
            "name": batches.certificate_title(c), "event_name": event,
        }
        for c, event in certificates
    ]
    return found[:8]


@router.post("/sample", status_code=201)
def add_sample_event(
    tasks: BackgroundTasks, context: Context = Depends(organiser), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Adds an event with made-up people, so an empty workspace has something to try."""
    if db.query(IdCardBatch).filter_by(club_id=context.club_id).first() or db.query(Batch).filter_by(club_id=context.club_id).first():
        raise HTTPException(status_code=409, detail="The sample event is only for empty workspaces.")
    batch_id = demo.add_sample_event(db, context.club)
    tasks.add_task(demo.generate, batch_id)
    return {"id": str(batch_id)}
