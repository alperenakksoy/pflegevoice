"""Database tables.

Everything that says something about a person (names, notes, reports, fields,
alert details) is encrypted by the application. Kept in the clear are only what
the database has to filter, sort or search by: ids, times, the record's language
and the embedding vector.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, ClassVar
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.pipeline.llm import EMBEDDING_DIMENSIONS
from app.security import Encrypted


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class Facility(Base):
    __tablename__ = "facilities"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str]
    is_demo: Mapped[bool] = mapped_column(default=False)
    # Off until the legal review (medical-device and AI Act status) is done.
    risk_module_enabled: Mapped[bool] = mapped_column(default=False)


class Ward(Base):
    __tablename__ = "wards"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    name: Mapped[str]

    facility: Mapped[Facility] = relationship()


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    username: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    password_hash: Mapped[str]
    role: Mapped[str]  # "nurse" or "manager"
    language: Mapped[str] = mapped_column(default="de")
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]

    ward: Mapped[Ward] = relationship()


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]

    user: Mapped[User] = relationship()


class Resident(Base):
    __tablename__ = "residents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    room: Mapped[str]
    salutation: Mapped[str]  # "Frau" or "Herr"
    first_name: Mapped[str] = mapped_column(Encrypted)
    last_name: Mapped[str] = mapped_column(Encrypted)
    birth_date: Mapped[str] = mapped_column(Encrypted)  # ISO date

    @property
    def noun(self) -> str:
        return "Bewohnerin" if self.salutation == "Frau" else "Bewohner"


class CareRecord(Base):
    """A confirmed entry. Corrections are new versions; a trigger forbids changing old ones."""

    __tablename__ = "care_records"
    __table_args__ = (
        Index("one_current_version", "root_id", unique=True, postgresql_where=text("is_current")),
        Index("one_record_per_version", "root_id", "version", unique=True),
        Index("records_by_resident", "resident_id", "occurred_at"),
        Index("records_by_ward", "ward_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resident_id: Mapped[UUID] = mapped_column(ForeignKey("residents.id", ondelete="CASCADE"))
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    root_id: Mapped[UUID]  # id of version 1
    version: Mapped[int] = mapped_column(default=1)
    is_current: Mapped[bool] = mapped_column(default=True)
    # Makes confirming twice (double tap, bad Wi-Fi) harmless.
    draft_id: Mapped[UUID | None] = mapped_column(unique=True)

    occurred_at: Mapped[datetime]
    confirmed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    language: Mapped[str]
    note: Mapped[str] = mapped_column(Encrypted)
    narrative: Mapped[str] = mapped_column(Encrypted)
    fields: Mapped[dict[str, dict[str, Any]]] = mapped_column(Encrypted)
    amendment_reason: Mapped[str | None] = mapped_column(Encrypted)

    # How long documenting took: the pilot measures savings instead of assuming them.
    spoken: Mapped[bool] = mapped_column(default=False)
    dictation_seconds: Mapped[float | None]
    waiting_seconds: Mapped[float | None]
    review_seconds: Mapped[float | None]

    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))

    author: Mapped[User] = relationship()
    resident: Mapped[Resident] = relationship()


class FieldOutcome(Base):
    """What a nurse did with one suggested field. Holds no values, only what happened."""

    __tablename__ = "field_outcomes"

    record_id: Mapped[UUID] = mapped_column(
        ForeignKey("care_records.id", ondelete="CASCADE"), primary_key=True
    )
    field: Mapped[str] = mapped_column(primary_key=True)  # "bericht" or "section.key"
    outcome: Mapped[str]  # accepted, changed, removed, added


class Standard(Base):
    """One passage of the facility's own documentation standards, for retrieval."""

    __tablename__ = "standards"
    __table_args__ = (Index("standards_by_facility", "facility_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    facility_id: Mapped[UUID] = mapped_column(ForeignKey("facilities.id"))
    title: Mapped[str]
    position: Mapped[int]
    text: Mapped[str]
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index(
            "one_open_alert",
            "resident_id",
            "kind",
            "key",
            unique=True,
            postgresql_where=text("acknowledged_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resident_id: Mapped[UUID] = mapped_column(ForeignKey("residents.id", ondelete="CASCADE"))
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    kind: Mapped[str]  # fall, wound, vital, nutrition
    key: Mapped[str]  # what within the kind, e.g. which wound
    episode: Mapped[str]
    severity: Mapped[int]  # 1 notice, 2 warning, 3 urgent
    title: Mapped[str] = mapped_column(Encrypted)
    reasons: Mapped[list[str]] = mapped_column(Encrypted)
    record_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PgUUID(as_uuid=True)))
    still_present: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    acknowledged_at: Mapped[datetime | None]
    acknowledged_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    response: Mapped[str | None] = mapped_column(Encrypted)

    resident: Mapped[Resident] = relationship()


class Baseline(Base):
    """An observed time for writing one entry without PflegeVoice."""

    __tablename__ = "baselines"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    observed_on: Mapped[date]
    entries: Mapped[int]
    minutes: Mapped[float]


class Usage(Base):
    """What each model call consumed, including calls for discarded drafts."""

    __tablename__ = "usage"
    __table_args__ = (Index("usage_by_ward", "ward_id", "at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ward_id: Mapped[UUID] = mapped_column(ForeignKey("wards.id"))
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    audio_seconds: Mapped[float] = mapped_column(default=0)
    tokens: Mapped[int] = mapped_column(default=0)


class AuditEvent(Base):
    """Who did or saw what, and when. Never contains health data itself."""

    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]
    subject_id: Mapped[UUID | None]
