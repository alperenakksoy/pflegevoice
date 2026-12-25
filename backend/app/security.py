"""Encryption at rest, sealed drafts, password hashing and session tokens."""

from __future__ import annotations

import hashlib
import json
import secrets
from functools import lru_cache
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy import LargeBinary
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.config import get_settings

_hasher = PasswordHasher()
# Verified when the user name is unknown, so that both cases take equally long.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


@lru_cache
def _cipher() -> MultiFernet:
    keys = [k.strip() for k in get_settings().encryption_keys.get_secret_value().split(",") if k.strip()]
    if not keys:
        raise RuntimeError("PV_ENCRYPTION_KEYS is empty")
    return MultiFernet([Fernet(key) for key in keys])


def encrypt(value: Any) -> bytes:
    return _cipher().encrypt(json.dumps(value, ensure_ascii=False).encode())


def decrypt(data: bytes) -> Any:
    return json.loads(_cipher().decrypt(data))


class Encrypted(TypeDecorator[Any]):
    """A column that holds any JSON value, encrypted and authenticated."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> bytes | None:
        return None if value is None else encrypt(value)

    def process_result_value(self, value: bytes | None, dialect: Dialect) -> Any:
        return None if value is None else decrypt(value)


class DraftExpired(ValueError):
    pass


def seal_draft(draft: dict[str, Any]) -> str:
    """Pack a draft into a token that only this server can read.

    An unconfirmed draft must not be stored. So the phone keeps it and hands it
    back on confirmation. Because it is authenticated, the model's original
    suggestion can be trusted when correction rates are computed.
    """
    return encrypt(draft).decode()


def open_draft(token: str, max_age_minutes: int) -> dict[str, Any]:
    try:
        draft = json.loads(_cipher().decrypt(token.encode(), ttl=max_age_minutes * 60))
    except InvalidToken:
        raise DraftExpired from None
    if not isinstance(draft, dict):
        raise DraftExpired
    return draft


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
    return password_hash is not None


def new_session_token() -> tuple[str, bytes]:
    token = secrets.token_urlsafe(32)
    return token, session_hash(token)


def session_hash(token: str) -> bytes:
    """Only the hash is stored: a leaked table does not contain usable sessions."""
    return hashlib.sha256(token.encode()).digest()
