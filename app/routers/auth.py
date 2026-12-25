"""Sign-up, sign-in, invitations and password reset."""

import uuid
from typing import Annotated, Any, Dict, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import COOKIE, Context, current_context, find_session
from app.models.account import AccessLink, Club, LoginSession, Membership, User, now
from app.models.app_setting import AppSetting
from app.routers.id_cards import STARTER_TEMPLATE_NAME
from app.services import clubs, demo, mailer
from app.services.app_settings import get_app_settings, save_app_settings
from app.services.security import check_password, hash_password, hash_token, limit, new_token

router = APIRouter()

DAY = 24 * 60 * 60
SESSION_LENGTH = 30 * DAY
RESET_LENGTH = 60 * 60


def _clean_email(value: str) -> str:
    value = value.strip().lower()
    if not mailer.is_address(value):
        raise ValueError("Enter a valid email address.")
    return value


def _long_enough(value: str) -> str:
    if len(value) < 8:
        raise ValueError("Use a password with at least 8 characters.")
    return value


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Email = Annotated[str, AfterValidator(_clean_email)]
NewPassword = Annotated[str, StringConstraints(max_length=200), AfterValidator(_long_enough)]


class SignUp(BaseModel):
    """A new person and their new club."""

    name: Name
    email: Email
    password: NewPassword
    club_name: Name


class SignIn(BaseModel):
    """Email and password."""

    email: Email
    password: Annotated[str, StringConstraints(max_length=200)]


class Joining(BaseModel):
    """Details of someone accepting an invitation. Empty when already signed in."""

    name: Optional[Name] = None
    email: Optional[Email] = None
    password: Optional[NewPassword] = None


class Forgotten(BaseModel):
    """Who wants a new password."""

    email: Email


class ResetPassword(BaseModel):
    """The new password chosen from a reset link."""

    token: str
    password: NewPassword


class ChangePassword(BaseModel):
    """Changing a known password."""

    current: Annotated[str, StringConstraints(max_length=200)]
    password: NewPassword


class ChooseClub(BaseModel):
    """The club to work in."""

    club_id: uuid.UUID


def start_session(request: Request, response: Response, db: Session, user_id: uuid.UUID, club_id: Optional[uuid.UUID]) -> None:
    """Signs this browser in."""
    token = new_token()
    length = DAY if club_id and (club := db.get(Club, club_id)) and club.is_demo else SESSION_LENGTH
    db.query(LoginSession).filter(LoginSession.expires_at < now()).delete()
    db.add(LoginSession(token_hash=hash_token(token), user_id=user_id, club_id=club_id, expires_at=now() + length))
    db.commit()
    # HttpOnly keeps it from scripts, SameSite keeps other websites from using it
    response.set_cookie(
        COOKIE, token, max_age=length, httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/"
    )


def describe(context: Context, db: Session) -> Dict[str, Any]:
    """Everything the interface needs to know about the signed-in person."""
    memberships = db.query(Membership).filter(Membership.user_id == context.user.id).all()
    return {
        "user": {"id": str(context.user.id), "name": context.user.name, "email": context.user.email, "is_admin": context.user.is_admin},
        "club": {
            "id": str(context.club.id), "name": context.club.name, "logo": context.club.logo, "is_demo": context.club.is_demo,
        },
        "role": context.role,
        "clubs": [{"id": str(m.club_id), "name": m.club.name} for m in memberships],
        "login_required": settings.LOGIN_REQUIRED,
        "email_ready": mailer.is_ready() and not context.club.is_demo,
    }


@router.get("/options")
def options() -> Dict[str, bool]:
    """What the welcome page should offer."""
    return {"signup": settings.ALLOW_SIGNUP and settings.LOGIN_REQUIRED, "demo": settings.DEMO_ENABLED, "password_email": mailer.is_ready()}


@router.get("/me")
def me(context: Context = Depends(current_context), db: Session = Depends(get_db)) -> Dict[str, Any]:
    """The signed-in person, or 401."""
    return describe(context, db)


@router.post("/signup", status_code=201)
def sign_up(form: SignUp, request: Request, response: Response, db: Session = Depends(get_db)) -> Dict[str, str]:
    """Creates a person and their club, and signs them in."""
    limit(request, "signup", 10, 3600)
    if not settings.LOGIN_REQUIRED:
        raise HTTPException(status_code=403, detail="Accounts are switched off here. Set LOGIN_REQUIRED=true to use them.")
    # The workspace used while login was off belongs to whoever signs up first
    shared = db.query(User).filter(User.email == clubs.LOCAL_EMAIL).first()
    first = shared is not None or not db.query(Club).filter(Club.expires_at.is_(None)).first()
    if not settings.ALLOW_SIGNUP and not first:
        raise HTTPException(status_code=403, detail="New accounts are switched off here. Ask a club for an invitation.")
    if db.query(User).filter(User.email == form.email).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists. Sign in instead.")

    user = shared or User(is_admin=first)
    user.name, user.email, user.password_hash = form.name, form.email, hash_password(form.password)
    db.add(user)
    db.flush()
    if shared:
        club = db.query(Membership).filter(Membership.user_id == user.id).one().club
        club.name = form.club_name
    else:
        club = clubs.create_club(db, user, form.club_name)
    if first:
        clubs.adopt_unowned_data(db, club, built_in=[STARTER_TEMPLATE_NAME])
    db.commit()
    origin = request.headers.get("origin", "")
    if first and origin.startswith(("http://", "https://")) and not db.get(AppSetting, "public_app_url") \
            and settings.PUBLIC_APP_URL == type(settings).model_fields["PUBLIC_APP_URL"].default:
        # Nobody has chosen an address yet, so links point to where the site is being used
        save_app_settings(db, {"public_app_url": origin})
    start_session(request, response, db, user.id, club.id)
    return {"message": "Account created"}


@router.post("/login")
def sign_in(form: SignIn, request: Request, response: Response, db: Session = Depends(get_db)) -> Dict[str, str]:
    """Signs in with email and password."""
    limit(request, "login", 30, 900)
    limit(request, "login-account", 10, 900, who=form.email)
    user = db.query(User).filter(User.email == form.email).first()
    if not check_password(form.password, user.password_hash if user else ""):
        raise HTTPException(status_code=401, detail="That email and password don't match.")
    membership = db.query(Membership).filter(Membership.user_id == user.id).first()
    if not membership:
        raise HTTPException(status_code=403, detail="You aren't a member of any club. Ask for a new invitation.")
    start_session(request, response, db, user.id, membership.club_id)
    return {"message": "Signed in"}


@router.post("/logout")
def sign_out(request: Request, response: Response, db: Session = Depends(get_db)) -> Dict[str, str]:
    """Ends this browser's session."""
    session = find_session(request, db)
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"message": "Signed out"}


@router.post("/club")
def choose_club(
    form: ChooseClub, request: Request, context: Context = Depends(current_context), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Switches to another club the person belongs to."""
    if not db.query(Membership).filter_by(user_id=context.user.id, club_id=form.club_id).first():
        raise HTTPException(status_code=404, detail="Club not found")
    find_session(request, db).club_id = form.club_id
    db.commit()
    return {"message": "Club changed"}


@router.post("/password")
def change_password(
    form: ChangePassword, request: Request, context: Context = Depends(current_context), db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Changes the password and signs out every other browser."""
    limit(request, "password", 10, 900, who=str(context.user.id))
    if not check_password(form.current, context.user.password_hash):
        raise HTTPException(status_code=400, detail="Your current password isn't right.")
    context.user.password_hash = hash_password(form.password)
    here = find_session(request, db).token_hash
    db.query(LoginSession).filter(LoginSession.user_id == context.user.id, LoginSession.token_hash != here).delete()
    db.commit()
    return {"message": "Password changed"}


def _find_link(db: Session, kind: str, token: str) -> AccessLink:
    link = db.query(AccessLink).filter_by(kind=kind, token_hash=hash_token(token)).first()
    if not link or link.expires_at < now():
        raise HTTPException(status_code=404, detail="This link has expired or was already used. Ask for a new one.")
    return link


@router.get("/invite/{token}")
def read_invite(token: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Who is inviting, and to do what."""
    link = _find_link(db, "invite", token)
    club = db.get(Club, link.club_id)
    return {"club_name": club.name, "role": link.role, "email": link.email}


@router.post("/invite/{token}")
def accept_invite(
    token: str, form: Joining, request: Request, response: Response, db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Joins a club, creating an account if the person has none."""
    limit(request, "invite", 20, 3600)
    link = _find_link(db, "invite", token)
    session = find_session(request, db)
    if session:
        user = db.get(User, session.user_id)
    else:
        if not form.email or not form.password:
            raise HTTPException(status_code=422, detail="Enter your email and a password.")
        user = db.query(User).filter(User.email == form.email).first()
        if user and not check_password(form.password, user.password_hash):
            raise HTTPException(status_code=401, detail="You already have an account with this email. Enter its password.")
        if not user:
            if not form.name:
                raise HTTPException(status_code=422, detail="Enter your name.")
            user = User(name=form.name, email=form.email, password_hash=hash_password(form.password))
            db.add(user)
            db.flush()
    if not db.query(Membership).filter_by(user_id=user.id, club_id=link.club_id).first():
        db.add(Membership(user_id=user.id, club_id=link.club_id, role=link.role))
    club_id = link.club_id
    db.delete(link)
    db.commit()
    start_session(request, response, db, user.id, club_id)
    return {"message": "Joined"}


@router.post("/forgot", status_code=202)
def forgot_password(
    form: Forgotten, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Emails a reset link. Always answers the same, so it can't reveal who has an account."""
    limit(request, "forgot", 5, 900)
    if not mailer.is_ready():
        raise HTTPException(status_code=409, detail="Email isn't set up here. Ask the administrator to reset your password.")
    user = db.query(User).filter(User.email == form.email).first()
    if user:
        tasks.add_task(
            mailer.send_quietly, user.email, "Reset your CertifyPro password",
            f"Open this link within an hour to choose a new password:\n\n{create_reset_link(db, user)}\n\n"
            "If you didn't ask for this, you can ignore this email.",
        )
    return {"message": "If that email has an account, a reset link is on its way."}


def create_reset_link(db: Session, user: User) -> str:
    """Makes a one-time link that sets a new password. Replaces earlier ones."""
    token = new_token()
    db.query(AccessLink).filter_by(kind="reset", user_id=user.id).delete()
    db.add(AccessLink(kind="reset", token_hash=hash_token(token), user_id=user.id, expires_at=now() + RESET_LENGTH))
    db.commit()
    return f"{get_app_settings(db)['public_app_url']}/reset/{token}"


@router.post("/reset")
def reset_password(form: ResetPassword, request: Request, db: Session = Depends(get_db)) -> Dict[str, str]:
    """Sets a new password from a reset link and signs out every browser."""
    limit(request, "reset", 20, 900)
    link = _find_link(db, "reset", form.token)
    user = db.get(User, link.user_id)
    user.password_hash = hash_password(form.password)
    db.query(LoginSession).filter(LoginSession.user_id == user.id).delete()
    db.delete(link)
    db.commit()
    return {"message": "Password changed. Sign in with the new one."}


@router.post("/demo", status_code=201)
def try_demo(
    request: Request, response: Response, tasks: BackgroundTasks, db: Session = Depends(get_db)
) -> Dict[str, str]:
    """Opens a private demo club with made-up people. It is deleted after a day."""
    if not settings.DEMO_ENABLED:
        raise HTTPException(status_code=404, detail="The demo is switched off here.")
    limit(request, "demo", 5, 3600)
    clubs.delete_expired_demos(db)
    if db.query(Club).filter(Club.expires_at.isnot(None)).count() >= demo.MOST_AT_ONCE:
        raise HTTPException(status_code=503, detail="The demo is busy right now. Try again later, or create a free account.")
    user, club, batch_id = demo.create(db, expires_at=now() + DAY)
    start_session(request, response, db, user.id, club.id)
    tasks.add_task(demo.generate, batch_id)
    return {"message": "Demo ready"}
