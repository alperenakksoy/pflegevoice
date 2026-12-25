"""The nurse's side: dictate, review, confirm, look things up."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import records, standards
from app.care.catalogue import (
    SECTION_BY_KEY,
    InvalidFields,
    RecordFields,
    as_json,
    clean_fields,
    format_value,
)
from app.care.checks import Hint, drop_unsupported, implausible, review_hints, revision_is_sound
from app.care.complete import complete
from app.config import get_settings
from app.deps import CurrentUser, Db, Embeddings, Llm, Speech, audit, resident_of
from app.models import Alert, CareRecord, Resident, Usage, User
from app.pipeline import names
from app.pipeline.extract import LANGUAGE_NAMES, back_translate, extract, revise
from app.pipeline.llm import ModelUnavailable
from app.pipeline.speech import UnusableAudio, repair_blood_pressure
from app.security import DraftExpired, open_draft, seal_draft

router = APIRouter(prefix="/api", tags=["documentation"])
MAX_AUDIO_BYTES = 20 * 1024 * 1024
_CLOCK_TOLERANCE = timedelta(minutes=5)

LanguageCode = Annotated[str, Field(pattern=r"^([a-z]{2,3})?$")]


class DraftRequest(BaseModel):
    resident_id: UUID
    note: str = Field(min_length=2, max_length=4000)
    language: LanguageCode = ""
    spoken: bool = False


class BackTranslationRequest(BaseModel):
    narrative: str = Field(min_length=1, max_length=4000)
    language: LanguageCode


class RevisionRequest(BaseModel):
    narrative: str = Field(min_length=1, max_length=4000)
    before: dict[str, Any]
    after: dict[str, Any]
    changed: list[str] = Field(min_length=1, max_length=40)


class Content(BaseModel):
    narrative: str = Field(min_length=1, max_length=4000)
    fields: dict[str, Any]
    occurred_at: AwareDatetime


class Confirmation(Content):
    token: str
    dictation_seconds: float | None = Field(None, ge=0, le=86_400)
    waiting_seconds: float | None = Field(None, ge=0, le=86_400)
    review_seconds: float | None = Field(None, ge=0, le=86_400)


class Amendment(Content):
    reason: str = Field(min_length=3, max_length=500)


def ward_people(db: Session, user: User) -> list[names.Person]:
    residents = db.scalars(select(Resident).where(Resident.ward_id == user.ward_id))
    return [names.Person(r.id, r.first_name, r.last_name) for r in residents]


def describe_record(record: CareRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "resident_id": record.resident_id,
        "root_id": record.root_id,
        "version": record.version,
        "is_current": record.is_current,
        "occurred_at": record.occurred_at,
        "confirmed_at": record.confirmed_at,
        "author": record.author.display_name,
        "language": record.language,
        "note": record.note,
        "narrative": record.narrative,
        "fields": record.fields,
        "amendment_reason": record.amendment_reason,
    }


def describe_resident(resident: Resident) -> dict[str, Any]:
    return {
        "id": resident.id,
        "room": resident.room,
        "salutation": resident.salutation,
        "first_name": resident.first_name,
        "last_name": resident.last_name,
        "birth_date": resident.birth_date,
    }


def checked_content(content: Content) -> tuple[str, RecordFields]:
    try:
        fields = clean_fields(content.fields)
    except InvalidFields as error:
        raise HTTPException(422, str(error)) from None
    if content.occurred_at > datetime.now(UTC) + _CLOCK_TOLERANCE:
        raise HTTPException(422, "in_the_future")
    narrative = content.narrative.strip()
    if not narrative:
        raise HTTPException(422, "empty_report")
    return narrative, fields


@router.get("/catalogue")
def catalogue(_: CurrentUser) -> list[dict[str, Any]]:
    return as_json()


@router.get("/residents")
def list_residents(user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    residents = db.scalars(
        select(Resident).where(Resident.ward_id == user.ward_id).order_by(Resident.room)
    ).all()
    last_entries: dict[UUID, datetime] = {
        resident_id: at
        for resident_id, at in db.execute(
            select(CareRecord.resident_id, func.max(CareRecord.occurred_at))
            .where(CareRecord.ward_id == user.ward_id, CareRecord.is_current)
            .group_by(CareRecord.resident_id)
        )
    }
    alerts: dict[UUID, int] = {}
    if user.ward.facility.risk_module_enabled:
        alerts = {
            resident_id: severity
            for resident_id, severity in db.execute(
                select(Alert.resident_id, func.max(Alert.severity))
                .where(Alert.ward_id == user.ward_id, Alert.acknowledged_at.is_(None))
                .group_by(Alert.resident_id)
            )
        }
    return [
        {
            **describe_resident(r),
            "last_entry_at": last_entries.get(r.id),
            "alert_severity": alerts.get(r.id, 0),
        }
        for r in residents
    ]


@router.get("/residents/{resident_id}/records")
def resident_records(
    resident_id: UUID, user: CurrentUser, db: Db, before: AwareDatetime | None = None
) -> list[dict[str, Any]]:
    resident = resident_of(db, user, resident_id)
    query = (
        select(CareRecord)
        .options(joinedload(CareRecord.author))
        .where(CareRecord.resident_id == resident.id, CareRecord.is_current)
        .order_by(CareRecord.occurred_at.desc())
        .limit(50)
    )
    if before:
        query = query.where(CareRecord.occurred_at < before)
    found = db.scalars(query).all()
    audit(db, user, "records_viewed", resident.id)
    db.commit()
    return [describe_record(r) for r in found]


@router.get("/residents/{resident_id}/trends")
def resident_trends(
    resident_id: UUID, user: CurrentUser, db: Db, days: Annotated[int, Query(ge=7, le=365)] = 60
) -> dict[str, list[dict[str, Any]]]:
    """Every numeric field over time, for the charts in the resident view."""
    resident = resident_of(db, user, resident_id)
    rows = db.execute(
        select(CareRecord.id, CareRecord.occurred_at, CareRecord.fields)
        .where(
            CareRecord.resident_id == resident.id,
            CareRecord.is_current,
            CareRecord.occurred_at >= datetime.now(UTC) - timedelta(days=days),
        )
        .order_by(CareRecord.occurred_at)
    ).all()
    series: dict[str, list[dict[str, Any]]] = {}
    for record_id, at, fields in rows:
        for section, values in fields.items():
            for key, value in values.items():
                if SECTION_BY_KEY[section].field(key).kind == "number":
                    series.setdefault(f"{section}.{key}", []).append(
                        {"at": at, "value": value, "record_id": record_id}
                    )
    audit(db, user, "trends_viewed", resident.id)
    db.commit()
    return series


@router.post("/dictations")
def transcribe(
    user: CurrentUser,
    db: Db,
    speech: Speech,
    audio: Annotated[UploadFile, File()],
    language: Annotated[str, Form(pattern=r"^([a-z]{2,3})?$")] = "",
) -> dict[str, Any]:
    """Speech to text. The recording is dropped as soon as this returns."""
    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "recording_too_long")
    try:
        transcript = speech.transcribe(data, language or None)
    except UnusableAudio as error:
        raise HTTPException(422, "recording_unusable") from error
    db.add(Usage(ward_id=user.ward_id, audio_seconds=transcript.audio_seconds))
    db.commit()
    if not transcript.text:
        raise HTTPException(422, "nothing_heard")
    return {
        "note": transcript.text,
        "language": transcript.language,
        "mentioned": names.mentioned(transcript.text, ward_people(db, user)),
    }


@router.post("/drafts")
def create_draft(
    request: DraftRequest, user: CurrentUser, db: Db, llm: Llm, embeddings: Embeddings
) -> dict[str, Any]:
    """Turn a note into a suggested record. Nothing of it is stored."""
    resident = resident_of(db, user, request.resident_id)
    people = ward_people(db, user)
    note = repair_blood_pressure(names.redact(request.note, people, resident.id))
    passages = standards.relevant(db, user.ward.facility_id, note, embeddings)
    try:
        likely = user.language if user.language != "de" else ""
        result = extract(llm, note, request.language, resident.noun, [p.text for p in passages], likely)
    except ModelUnavailable:
        raise HTTPException(503, "language_model_unavailable") from None
    db.add(Usage(ward_id=user.ward_id, tokens=result.tokens_in + result.tokens_out))
    db.commit()
    supported, _ = drop_unsupported(result.narrative, result.fields)
    fields = complete(result.narrative, supported)
    hints = review_hints(note, request.language, result.narrative, fields)
    mentioned = names.mentioned(request.note, people)
    if resident.id not in mentioned and (title := names.conflicting_title(request.note, resident.salutation)):
        hints.insert(0, Hint("title_mismatch", value=title))
    draft = {
        "id": str(uuid4()),
        "user_id": str(user.id),
        "resident_id": str(resident.id),
        "note": request.note,
        "language": request.language,
        "spoken": request.spoken,
        "narrative": result.narrative,
        "fields": fields,
    }
    return {
        "token": seal_draft(draft),
        "narrative": result.narrative,
        "fields": fields,
        "hints": [h.as_dict() for h in hints],
        # Set when the note names someone else in the ward: wrong resident selected?
        "other_resident": mentioned[0] if mentioned and resident.id not in mentioned else None,
        "standards": sorted({p.title for p in passages}),
    }


@router.post("/back-translations")
def translate_back(request: BackTranslationRequest, user: CurrentUser, db: Db, llm: Llm) -> dict[str, str]:
    if request.language not in LANGUAGE_NAMES or request.language == "de":
        raise HTTPException(422, "unknown_language")
    try:
        text, tokens = back_translate(llm, request.narrative, request.language)
    except ModelUnavailable:
        raise HTTPException(503, "language_model_unavailable") from None
    db.add(Usage(ward_id=user.ward_id, tokens=tokens))
    db.commit()
    return {"text": text}


def _described_change(path: str, before: RecordFields, after: RecordFields) -> str:
    section, _, key = path.partition(".")
    old, new = before.get(section, {}).get(key), after.get(section, {}).get(key)
    if old is None or old == new:
        raise InvalidFields(f"{path} wurde nicht geändert")
    spec = SECTION_BY_KEY[section].field(key)
    name = spec.labels["de"]
    if new is None:
        return f"{name}: „{format_value(spec, old)}“ gestrichen"
    return f"{name}: bisher „{format_value(spec, old)}“, jetzt „{format_value(spec, new)}“"


@router.post("/report-revisions")
def revise_report(request: RevisionRequest, user: CurrentUser, db: Db, llm: Llm) -> dict[str, str]:
    """The nurse corrected single values; the German sentence has to follow."""
    try:
        before, after = clean_fields(request.before), clean_fields(request.after)
        changes = [_described_change(path, before, after) for path in request.changed]
    except InvalidFields as error:
        raise HTTPException(422, str(error)) from None
    try:
        text, tokens = revise(llm, request.narrative, changes)
    except ModelUnavailable:
        raise HTTPException(503, "report_not_adapted") from None
    db.add(Usage(ward_id=user.ward_id, tokens=tokens))
    db.commit()
    if not revision_is_sound(request.narrative, text, before, after, request.changed):
        raise HTTPException(503, "report_not_adapted")
    return {"narrative": text}


@router.post("/records", status_code=201)
def confirm(
    request: Confirmation, user: CurrentUser, db: Db, embeddings: Embeddings, background: BackgroundTasks
) -> dict[str, Any]:
    """The nurse's one tap: only now does an entry come into existence."""
    try:
        draft = open_draft(request.token, get_settings().draft_minutes)
    except DraftExpired:
        raise HTTPException(410, "draft_expired") from None
    if draft.get("user_id") != str(user.id):
        raise HTTPException(403, "not_your_draft")
    resident = resident_of(db, user, UUID(draft["resident_id"]))
    draft_id = UUID(draft["id"])
    narrative, fields = checked_content(request)
    record = CareRecord(
        resident_id=resident.id,
        ward_id=resident.ward_id,
        author_id=user.id,
        draft_id=draft_id,
        occurred_at=request.occurred_at,
        language=draft["language"],
        note=draft["note"],
        narrative=narrative,
        fields=fields,
        spoken=draft["spoken"],
        dictation_seconds=request.dictation_seconds,
        waiting_seconds=request.waiting_seconds,
        review_seconds=request.review_seconds,
    )
    try:
        records.save_confirmed(
            db, record, records.compare(draft["fields"], draft["narrative"], fields, narrative)
        )
        audit(db, user, "record_confirmed", record.id)
        db.commit()
    except IntegrityError:
        # Already confirmed, for example because the first answer got lost on the way.
        db.rollback()
        existing = db.scalar(select(CareRecord).where(CareRecord.draft_id == draft_id))
        if existing is None:
            raise
        return describe_record(existing)
    background.add_task(records.after_saving, record.id, embeddings)
    db.refresh(record)
    return describe_record(record)


def _record_of(db: Session, user: User, record_id: UUID) -> CareRecord:
    record = db.get(CareRecord, record_id)
    if record is None or record.ward_id != user.ward_id:
        raise HTTPException(404, "record_not_found")
    return record


@router.post("/records/{record_id}/amendments", status_code=201)
def amend(
    record_id: UUID,
    request: Amendment,
    user: CurrentUser,
    db: Db,
    embeddings: Embeddings,
    background: BackgroundTasks,
) -> dict[str, Any]:
    record = _record_of(db, user, record_id)
    narrative, fields = checked_content(request)
    db.refresh(record, with_for_update=True)
    if not record.is_current:
        raise HTTPException(409, "newer_version_exists")
    changes = {"narrative": narrative, "fields": fields, "occurred_at": request.occurred_at}
    new = records.amend(db, record, user.id, changes, request.reason.strip())
    audit(db, user, "record_amended", record.root_id)
    db.commit()
    background.add_task(records.after_saving, new.id, embeddings)
    db.refresh(new)
    return describe_record(new)


@router.get("/records/{record_id}/versions")
def versions(record_id: UUID, user: CurrentUser, db: Db) -> list[dict[str, Any]]:
    record = _record_of(db, user, record_id)
    query = select(CareRecord).where(CareRecord.root_id == record.root_id).order_by(CareRecord.version.desc())
    audit(db, user, "versions_viewed", record.root_id)
    found = db.scalars(query).all()
    db.commit()
    return [describe_record(r) for r in found]


@router.post("/checks")
def check_edited(content: dict[str, Any], _: CurrentUser) -> list[dict[str, Any]]:
    """Plausibility of values the nurse typed."""
    try:
        return [h.as_dict() for h in implausible(clean_fields(content))]
    except InvalidFields as error:
        raise HTTPException(422, str(error)) from None


class SearchRequest(BaseModel):
    # In the body, not the address: search terms are health data and addresses end up in logs.
    query: str = Field(min_length=2, max_length=300)
    resident_id: UUID | None = None


@router.post("/search")
def search(request: SearchRequest, user: CurrentUser, db: Db, embeddings: Embeddings) -> list[dict[str, Any]]:
    """Search by meaning, in any language, across the ward or for one resident."""
    if request.resident_id:
        resident_of(db, user, request.resident_id)
    query = request.query
    # A name narrows the search to that person; the vectors do not contain names.
    people = ward_people(db, user)
    named = names.mentioned(query, people)
    resident_id = request.resident_id or (named[0] if len(named) == 1 else None)
    if named:
        query = names.redact(query, people, named[0]).replace(names.SELECTED, "").strip() or "Pflegebericht"
    try:
        hits = records.search(db, user.ward_id, query, embeddings, resident_id)
    except ModelUnavailable:
        raise HTTPException(503, "search_unavailable") from None
    audit(db, user, "searched", resident_id)
    result = [
        {**describe_record(r), "similarity": round(s, 3), "resident": describe_resident(r.resident)}
        for r, s in hits
    ]
    db.commit()
    return result
