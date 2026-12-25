from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.care.catalogue import UI_LANGUAGES
from app.config import get_settings
from app.deps import SESSION_COOKIE, CurrentUser, Db, audit
from app.models import LoginSession, User
from app.security import new_session_token, session_hash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
MAX_FAILURES = 5
LOCK = timedelta(minutes=5)


class Credentials(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class Preferences(BaseModel):
    language: str


def describe(user: User) -> dict[str, Any]:
    facility = user.ward.facility
    return {
        "id": user.id,
        "name": user.display_name,
        "role": user.role,
        "language": user.language,
        "ward": user.ward.name,
        "facility": facility.name,
        "is_demo": facility.is_demo,
        "risk_module_enabled": facility.risk_module_enabled,
    }


@router.post("/login")
def login(credentials: Credentials, response: Response, db: Db) -> dict[str, Any]:
    settings = get_settings()
    now = datetime.now(UTC)
    user = db.scalar(
        select(User).where(User.username == credentials.username.strip().lower()).with_for_update()
    )
    if user and user.locked_until and user.locked_until > now:
        raise HTTPException(429, "locked")
    if not verify_password(user.password_hash if user else None, credentials.password) or user is None:
        if user:
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILURES:
                user.locked_until, user.failed_logins = now + LOCK, 0
        audit(db, user, "login_failed")
        db.commit()
        raise HTTPException(401, "wrong_credentials")
    user.failed_logins, user.locked_until = 0, None
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    token, token_hash = new_session_token()
    lifetime = timedelta(hours=settings.session_hours)
    db.add(LoginSession(token_hash=token_hash, user_id=user.id, expires_at=now + lifetime, last_seen_at=now))
    audit(db, user, "login")
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    return describe(user)


@router.post("/logout", status_code=204)
def logout(response: Response, db: Db, pv_session: Annotated[str | None, Cookie()] = None) -> None:
    if pv_session:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == session_hash(pv_session)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me")
def me(user: CurrentUser) -> dict[str, Any]:
    return describe(user)


@router.patch("/me")
def update_me(preferences: Preferences, user: CurrentUser, db: Db) -> dict[str, Any]:
    if preferences.language not in UI_LANGUAGES:
        raise HTTPException(422, "unknown_language")
    user.language = preferences.language
    db.commit()
    return describe(user)
