"""Works out who is asking and which club they are working in."""

import ipaddress
import uuid
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.config import settings

from app.db import get_db
from app.models.account import ROLES, Club, LoginSession, Membership, User, now
from app.services.app_settings import get_app_settings, learn_address
from app.services.clubs import open_membership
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


def _is_local(host: str) -> bool:
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def refuse_other_websites(request: Request, db: Session) -> None:
    """Keeps other websites out while login is off.

    A page open in the same browser can send requests to this app, and a hostile domain can
    even point its own name at this computer. Both give themselves away by the names they use.
    """
    host = request.url.hostname or ""
    try:
        ipaddress.ip_address(host)
        known = True  # typed as a number, so no domain name is involved
    except ValueError:
        known = _is_local(host) or host == urlsplit(get_app_settings(db)["public_app_url"]).hostname
    if not known:
        raise HTTPException(
            status_code=403,
            detail=f"Login is off, so this app only answers to its own address. Set PUBLIC_APP_URL to use {host}.",
        )
    origin = request.headers.get("origin")
    if origin and request.method not in ("GET", "HEAD"):
        sender = urlsplit(origin).hostname or ""
        if sender != host and not (_is_local(sender) and _is_local(host)):
            raise HTTPException(status_code=403, detail="This request came from another website.")
        learn_address(db, origin)


def current_context(request: Request, db: Session = Depends(get_db)) -> Context:
    """Requires a signed-in person who belongs to a club."""
    session = find_session(request, db)
    if not session and not settings.LOGIN_REQUIRED:
        refuse_other_websites(request, db)
        shared = open_membership(db)
        if shared:
            return Context(user=shared.user, club=shared.club, role=shared.role)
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
