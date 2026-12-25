from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # hide_parameters: error messages must not carry health data into logs.
    return create_engine(get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


def new_session() -> Session:
    return sessionmaker(get_engine(), expire_on_commit=False)()


def get_db() -> Iterator[Session]:
    with new_session() as db:
        yield db
