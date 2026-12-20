"""Sign-in: users with PBKDF2-hashed passwords and an HMAC-signed session cookie."""
import base64
import hashlib
import hmac
import secrets
import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AppSetting, Entity, User

COOKIE = "frms_session"
_ITER = 240_000


def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), _ITER)
    return f"pbkdf2_sha256${_ITER}${salt}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), int(it))
        return hmac.compare_digest(dk.hex(), h)
    except ValueError:
        return False


def _secret(db: Session) -> bytes:
    row = db.get(AppSetting, "session_secret")
    if not row:
        row = AppSetting(key="session_secret", value=secrets.token_hex(32))
        db.add(row)
        db.commit()
    return row.value.encode()


def make_token(db: Session, username: str) -> str:
    exp = int(time.time()) + settings.session_hours * 3600
    body = f"{username}|{exp}"
    sig = hmac.new(_secret(db), body.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{body}|{sig}".encode()).decode()


def read_token(db: Session, token: str | None) -> str | None:
    if not token:
        return None
    try:
        username, exp, sig = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)
    except (ValueError, UnicodeDecodeError):
        return None
    good = hmac.new(_secret(db), f"{username}|{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, sig) or int(exp) < time.time():
        return None
    return username


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    name = read_token(db, request.cookies.get(COOKIE))
    user = db.get(User, name) if name else None
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


ENTITIES = [("FMB", "Fabtech Modular Building LLC", False), ("FEN", "Fabtech Engineering LLC", True),
            ("FCO", "Fabtech Coating LLC", True)]


def bootstrap(db: Session) -> None:
    """First start: create the admin user and the three legal entities."""
    if not db.get(User, settings.admin_user):
        db.add(User(username=settings.admin_user, password_hash=hash_password(settings.admin_password), is_admin=True))
    for code, name, sample in ENTITIES:
        if not db.get(Entity, code):
            db.add(Entity(code=code, name=name, currency="AED", year_end_month=12, is_sample=sample))
    db.commit()
    _secret(db)
