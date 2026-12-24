"""Passwords, login tokens and roles."""

import os
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .. import config
from ..db import get_session
from ..models import User

ADMIN, INVENTORY, PURCHASING = "admin", "inventory_manager", "purchasing_manager"
ROLES = (ADMIN, INVENTORY, PURCHASING)
TOKEN_HOURS = 8
MIN_PASSWORD = 8
SECRET_FILE = Path(__file__).resolve().parents[2] / ".jwt_secret"

bearer = HTTPBearer(auto_error=False)


def _secret() -> str:
    """JWT_SECRET if set, otherwise a random one kept in a file Git ignores."""
    value = config.get("JWT_SECRET")
    if value:
        return value
    if not SECRET_FILE.exists():
        # Written elsewhere and moved into place, so no request reads a half-made file.
        with tempfile.NamedTemporaryFile("w", dir=SECRET_FILE.parent, delete=False) as new:
            new.write(secrets.token_hex(32))
        try:
            os.link(new.name, SECRET_FILE)  # keeps the first one if two race
        except FileExistsError:
            pass
        finally:
            os.unlink(new.name)
    return SECRET_FILE.read_text().strip()


def hash_password(password: str) -> str:
    if not MIN_PASSWORD <= len(password.encode()) <= 72:  # bcrypt reads 72 bytes
        raise ValueError(f"Use a password of {MIN_PASSWORD} to 72 characters.")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


# Checked when a username does not exist, so both cases take the same time.
_DUMMY = bcrypt.hashpw(b"no such user", bcrypt.gensalt())


def check_password(password: str, stored: str | None) -> bool:
    matched = bcrypt.checkpw(password.encode()[:72], stored.encode() if stored else _DUMMY)
    return matched and stored is not None


def make_token(user: User) -> str:
    expires = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": str(user.user_id), "exp": expires}, _secret(), algorithm="HS256")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    user = None
    if credentials:
        try:
            claims = jwt.decode(
                credentials.credentials, _secret(), algorithms=["HS256"], options={"require": ["exp", "sub"]}
            )
            user = session.get(User, int(claims["sub"]))
        except (jwt.InvalidTokenError, ValueError):
            pass
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user


def require(*roles: str):
    """Allow these roles, and always the admin."""

    def check(user: User = Depends(current_user)) -> User:
        if user.role not in (ADMIN, *roles):
            raise HTTPException(403, "Your role does not allow this.")
        return user

    return check
