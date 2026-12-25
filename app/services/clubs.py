"""Creating clubs, taking over data from before accounts existed, and deleting data for good."""

import glob
import os
import shutil
import uuid
from typing import Iterable, Optional, Union

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AccessLink, Batch, Certificate, CheckIn, Club, IdCardBatch, IdCardTemplate, LoginSession, Membership,
    ParticipantCard, Template, User,
)
from app.models.account import now


def create_club(db: Session, user: User, name: str, expires_at: Optional[int] = None) -> Club:
    """Makes a club owned by the given person."""
    club = Club(name=name, expires_at=expires_at)
    db.add(club)
    db.flush()
    db.add(Membership(user_id=user.id, club_id=club.id, role="owner"))
    return club


def adopt_unowned_data(db: Session, club: Club, built_in: Iterable[str]) -> None:
    """Gives everything made before accounts existed to the first club on this installation."""
    for model in (Template, Batch, IdCardBatch):
        db.query(model).filter(model.club_id.is_(None)).update({"club_id": club.id})
    db.query(IdCardTemplate).filter(
        IdCardTemplate.club_id.is_(None), IdCardTemplate.name.notin_(list(built_in))
    ).update({"club_id": club.id})


def _remove(paths: Iterable[Optional[str]]) -> None:
    for path in paths:
        if path and os.path.isfile(path):
            os.remove(path)


def delete_batch(db: Session, batch: Union[Batch, IdCardBatch]) -> None:
    """Deletes a batch with its people, files, photos and attendance. Cannot be undone."""
    def stored(relative: Optional[str]) -> Optional[str]:
        return os.path.join(settings.STORAGE_ROOT, relative) if relative else None

    if isinstance(batch, IdCardBatch):
        cards = db.query(ParticipantCard).filter(ParticipantCard.batch_id == batch.id).all()
        files = [stored(p) for c in cards for p in (c.pdf_path, c.front_png_path, c.back_png_path, c.front_svg_path, c.back_svg_path)]
        folder = os.path.join(settings.STORAGE_ROOT, "id_cards", "data")
        photos = os.path.join(settings.STORAGE_ROOT, "id_cards", "photos", str(batch.id))
        db.query(CheckIn).filter(CheckIn.batch_id == batch.id).delete()
        db.query(ParticipantCard).filter(ParticipantCard.batch_id == batch.id).delete()
    else:
        certificates = db.query(Certificate).filter(Certificate.batch_id == batch.id).all()
        files = [stored(p) for c in certificates for p in (c.pdf_path, c.png_path, c.svg_path)]
        folder, photos = settings.data_dir, None
        db.query(Certificate).filter(Certificate.batch_id == batch.id).delete()

    batch_id = batch.id
    db.query(type(batch)).filter(type(batch).id == batch_id).delete()
    db.commit()
    # Files go last: a leftover file is harmless, a record without its file is not
    _remove(files + glob.glob(os.path.join(glob.escape(folder), f"{batch_id}.*")))
    if photos:
        shutil.rmtree(photos, ignore_errors=True)


def delete_club(db: Session, club_id: uuid.UUID) -> None:
    """Deletes a club, everything in it, and members who belong to no other club."""
    for model in (Batch, IdCardBatch):
        for batch in db.query(model).filter(model.club_id == club_id).all():
            delete_batch(db, batch)
    people = [m.user_id for m in db.query(Membership).filter(Membership.club_id == club_id)]
    for owned in (Template, IdCardTemplate, Membership, AccessLink, LoginSession):
        db.query(owned).filter(owned.club_id == club_id).delete()
    db.query(Club).filter(Club.id == club_id).delete()
    for user_id in people:
        if not db.query(Membership).filter(Membership.user_id == user_id).first():
            for owned in (LoginSession, AccessLink):
                db.query(owned).filter(owned.user_id == user_id).delete()
            db.query(User).filter(User.id == user_id).delete()
    db.commit()


def delete_expired_demos(db: Session) -> None:
    """Removes demo clubs whose day is over."""
    for (club_id,) in db.query(Club.id).filter(Club.expires_at.isnot(None), Club.expires_at < now()).all():
        delete_club(db, club_id)
