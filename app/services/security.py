"""Passwords, secret links and limits on repeated attempts."""

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict

from fastapi import HTTPException, Request

_SCRYPT = {"n": 2**15, "r": 8, "p": 1, "maxmem": 64 * 1024 * 1024}


def hash_password(password: str) -> str:
    """Salted scrypt hash, safe to store."""
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()}"


# Compared against when an email is unknown, so both cases take the same time
_NOBODY = hash_password(secrets.token_hex(16))


def check_password(password: str, stored: str = "") -> bool:
    """Whether a password matches a stored hash."""
    salt, digest = (stored or _NOBODY).split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT).hex()
    return hmac.compare_digest(actual, digest) and bool(stored)


def new_token() -> str:
    """Unguessable value for cookies and private links."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """What we store in place of a token, so a leaked database cannot be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()


# ponytail: counts live in this process; move them to the database before running several
_attempts: Dict[str, Deque[float]] = defaultdict(deque)
_lock = Lock()


def limit(request: Request, action: str, most: int, seconds: int, who: str = "") -> None:
    """Refuses the request when one address (or one account) repeats an action too often."""
    key = f"{action}:{who or (request.client.host if request.client else '')}"
    moment = time.monotonic()
    with _lock:
        if len(_attempts) > 10_000:
            _attempts.clear()
        recent = _attempts[key]
        while recent and recent[0] < moment - seconds:
            recent.popleft()
        if len(recent) >= most:
            raise HTTPException(status_code=429, detail="Too many attempts. Wait a few minutes, then try again.")
        recent.append(moment)


def reset_limits() -> None:
    """Forgets all attempts. Used by tests."""
    _attempts.clear()
