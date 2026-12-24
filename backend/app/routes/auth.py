import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import User
from ..services import auth

router = APIRouter(prefix="/api/auth")
MAX_FAILURES, LOCK_SECONDS = 5, 300
failures: dict[str, list[float]] = {}  # in memory: resets when the server restarts


class Login(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


def _profile(user: User) -> dict:
    return {"username": user.username, "role": user.role}


@router.post("/login")
def login(body: Login, session: Session = Depends(get_session)):
    name, now = body.username.strip().lower(), time.monotonic()
    recent = [t for t in failures.get(name, []) if now - t < LOCK_SECONDS]
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(429, "Too many wrong attempts. Wait five minutes.")
    user = session.scalar(select(User).where(User.username == name))
    if not auth.check_password(body.password, user.password_hash if user else None):
        failures[name] = [*recent, now]
        raise HTTPException(401, "Wrong username or password.")
    failures.pop(name, None)
    user.last_login = datetime.now(timezone.utc)
    session.commit()
    return {"token": auth.make_token(user), **_profile(user)}


@router.get("/me")
def me(user: User = Depends(auth.current_user)):
    return _profile(user)
