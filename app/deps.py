"""Works out who is asking and which club they are working in."""

from dataclasses import dataclass
from typing import Callable, Optional
import uuid

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.account import ROLES, Club, LoginSession, Membership, User, now
from app.services.security import hash_token

COOKIE = "certifypro_session"


@dataclass
class Context:
    """The signed-in person, their current club and their role in it."""

    user: User
    club: Club
    role: str

    @property
    def club_id(self) -> uuid.UUID:
        """Shortcut used in every query."""
        return self.club.id


def find_session(request: Request, db: Session) -> Optional[LoginSession]:
    """The valid session for this browser, if any."""
    token = request.cookies.get(COOKIE)
    session = db.get(LoginSession, hash_token(token)) if token else None
    return session if session and session.expires_at > now() else None


def current_context(request: Request, db: Session = Depends(get_db)) -> Context:
    """Requires a signed-in person who belongs to a club."""
    session = find_session(request, db)
    if not session:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    memberships = db.query(Membership).filter(Membership.user_id == session.user_id).all()
    membership = next((m for m in memberships if m.club_id == session.club_id), memberships[0] if memberships else None)
    if not membership or (membership.club.expires_at and membership.club.expires_at < now()):
        raise HTTPException(status_code=401, detail="You no longer have access to this club. Sign in again.")
    return Context(user=membership.user, club=membership.club, role=membership.role)


def at_least(role: str) -> Callable[..., Context]:
    """Dependency that only lets a role, or a higher one, through."""
    def check(context: Context = Depends(current_context)) -> Context:
        if ROLES[context.role] < ROLES[role]:
            raise HTTPException(status_code=403, detail=f"Only {'owners' if role == 'owner' else 'organisers'} can do this.")
        return context
    return check


volunteer = at_least("volunteer")
organiser = at_least("organiser")
owner = at_least("owner")


def admin(context: Context = Depends(current_context)) -> Context:
    """Only the person who runs this installation."""
    if not context.user.is_admin:
        raise HTTPException(status_code=403, detail="Only the administrator of this site can do this.")
    return context
