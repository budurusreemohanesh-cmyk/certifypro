"""The current club: its name, logo, members and invitations."""

import base64
import io
import uuid
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import Context, organiser, owner
from app.models.account import ROLES, AccessLink, LoginSession, Membership, now
from app.routers.auth import DAY, Email, Name
from app.services import mailer
from app.services.app_settings import get_app_settings
from app.services.security import hash_token, new_token

router = APIRouter()

INVITE_LENGTH = 7 * DAY


class ClubUpdate(BaseModel):
    """New club name."""

    name: Name


class NewInvite(BaseModel):
    """Who to invite, and what they may do."""

    role: Literal["volunteer", "organiser", "owner"]
    email: Optional[Email] = None


class RoleUpdate(BaseModel):
    """A member's new role."""

    role: Literal["volunteer", "organiser", "owner"]


@router.get("")
def read_club(context: Context = Depends(organiser), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Members and open invitations."""
    members = db.query(Membership).filter(Membership.club_id == context.club_id).all()
    invites = db.query(AccessLink).filter(
        AccessLink.kind == "invite", AccessLink.club_id == context.club_id, AccessLink.expires_at > now()
    ).all()
    return {
        "name": context.club.name,
        "logo": context.club.logo,
        "members": [
            {"user_id": str(m.user_id), "name": m.user.name, "email": m.user.email, "role": m.role}
            for m in sorted(members, key=lambda m: (-ROLES[m.role], m.user.name.lower()))
        ],
        "invites": [{"id": str(i.id), "role": i.role, "email": i.email, "expires_at": i.expires_at} for i in invites],
    }


@router.patch("")
def rename_club(form: ClubUpdate, context: Context = Depends(owner), db: Session = Depends(get_db)) -> Dict[str, str]:
    """Changes the club name."""
    context.club.name = form.name
    db.commit()
    return {"name": context.club.name}


@router.put("/logo")
async def set_logo(
    file: UploadFile = File(...), context: Context = Depends(owner), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Saves a small copy of the logo."""
    contents = await file.read(10 * 1024 * 1024 + 1)
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Choose an image smaller than 10 MB.")
    try:
        with Image.open(io.BytesIO(contents)) as image:
            image.thumbnail((256, 256))
            buffer = io.BytesIO()
            image.convert("RGBA").save(buffer, "PNG", optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise HTTPException(status_code=422, detail="This file isn't an image we can read. Use a PNG or JPG.") from error
    context.club.logo = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    db.commit()
    return {"logo": context.club.logo}


@router.delete("/logo", status_code=204)
def remove_logo(context: Context = Depends(owner), db: Session = Depends(get_db)) -> None:
    """Removes the logo."""
    context.club.logo = None
    db.commit()


@router.post("/invites", status_code=201)
def create_invite(
    form: NewInvite, tasks: BackgroundTasks, context: Context = Depends(owner), db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """Makes a one-time invitation link, and emails it when an address is given and email is set up."""
    if context.club.is_demo:
        raise HTTPException(status_code=403, detail="Invitations aren't available in the demo.")
    if not settings.LOGIN_REQUIRED:
        raise HTTPException(status_code=409, detail="Login is off, so there is nobody to invite.")
    token = new_token()
    db.add(AccessLink(
        kind="invite", token_hash=hash_token(token), club_id=context.club_id, role=form.role, email=form.email,
        expires_at=now() + INVITE_LENGTH,
    ))
    db.commit()
    link = f"{get_app_settings(db)['public_app_url']}/invite/{token}"
    emailed = bool(form.email) and mailer.is_ready()
    if emailed:
        tasks.add_task(
            mailer.send_quietly, form.email, f"Join {context.club.name} on CertifyPro",
            f"{context.user.name} invited you to help run {context.club.name}.\n\n"
            f"Open this link within 7 days to join:\n\n{link}",
        )
    # The link can't be shown again later, because only a hash of it is stored
    return {"link": link, "emailed": emailed}


@router.delete("/invites/{invite_id}", status_code=204)
def cancel_invite(invite_id: uuid.UUID, context: Context = Depends(owner), db: Session = Depends(get_db)) -> None:
    """Stops an invitation link from working."""
    db.query(AccessLink).filter_by(id=invite_id, kind="invite", club_id=context.club_id).delete()
    db.commit()


def _find_member(user_id: uuid.UUID, context: Context, db: Session, new_role: Optional[str]) -> Membership:
    members = db.query(Membership).filter(Membership.club_id == context.club_id).with_for_update().all()
    member = next((m for m in members if m.user_id == user_id), None)
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")
    if member.role == "owner" and new_role != "owner" and sum(m.role == "owner" for m in members) == 1:
        raise HTTPException(status_code=409, detail="A club needs at least one owner. Make someone else an owner first.")
    return member


@router.patch("/members/{user_id}")
def change_role(
    user_id: uuid.UUID, form: RoleUpdate, context: Context = Depends(owner), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Changes what a member may do."""
    _find_member(user_id, context, db, form.role).role = form.role
    db.commit()
    return {"role": form.role}


@router.delete("/members/{user_id}", status_code=204)
def remove_member(user_id: uuid.UUID, context: Context = Depends(owner), db: Session = Depends(get_db)) -> None:
    """Takes away a member's access at once."""
    db.delete(_find_member(user_id, context, db, None))
    db.query(LoginSession).filter_by(user_id=user_id, club_id=context.club_id).delete()
    db.commit()
