"""Request dependencies: the signed-in user, the models, and the audit trail."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import AuditEvent, LoginSession, Resident, User
from app.pipeline.llm import (
    EmbeddingModel,
    LanguageModel,
    OpenAICompatibleEmbeddings,
    OpenAICompatibleLLM,
)
from app.pipeline.speech import SpeechToText, WhisperSpeechToText
from app.security import session_hash

log = logging.getLogger("pflegevoice")
SESSION_COOKIE = "pv_session"

Db = Annotated[Session, Depends(get_db)]


def current_user(db: Db, pv_session: Annotated[str | None, Cookie()] = None) -> User:
    if pv_session:
        session = db.get(LoginSession, session_hash(pv_session))
        now = datetime.now(UTC)
        idle = timedelta(minutes=get_settings().session_idle_minutes)
        if session and session.expires_at > now and session.last_seen_at > now - idle:
            if session.last_seen_at < now - timedelta(minutes=1):
                session.last_seen_at = now
                db.commit()
            return session.user
    raise HTTPException(401, "not_signed_in")


CurrentUser = Annotated[User, Depends(current_user)]


def current_manager(user: CurrentUser) -> User:
    if user.role != "manager":
        raise HTTPException(403, "managers_only")
    return user


Manager = Annotated[User, Depends(current_manager)]


def resident_of(db: Session, user: User, resident_id: UUID) -> Resident:
    resident = db.get(Resident, resident_id)
    # The same answer for "does not exist" and "other ward": ids reveal nothing.
    if resident is None or resident.ward_id != user.ward_id:
        raise HTTPException(404, "resident_not_found")
    return resident


def audit(db: Session, user: User | None, action: str, subject: UUID | None = None) -> None:
    db.add(AuditEvent(user_id=user.id if user else None, action=action, subject_id=subject))


@lru_cache
def get_llm() -> LanguageModel:
    return OpenAICompatibleLLM(get_settings())


@lru_cache
def get_embeddings() -> EmbeddingModel:
    return OpenAICompatibleEmbeddings(get_settings())


_speech: SpeechToText | None = None
_speech_lock = threading.Lock()


def get_speech() -> SpeechToText:
    """Loading takes a few seconds, so it happens once, in the background at start-up."""
    global _speech
    with _speech_lock:
        if _speech is None:
            try:
                _speech = WhisperSpeechToText(get_settings())
            except FileNotFoundError as error:
                log.error("%s", error)
                raise HTTPException(503, "speech_unavailable") from None
        return _speech


Llm = Annotated[LanguageModel, Depends(get_llm)]
Embeddings = Annotated[EmbeddingModel, Depends(get_embeddings)]
Speech = Annotated[SpeechToText, Depends(get_speech)]
