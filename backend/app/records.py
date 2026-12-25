"""Confirming, correcting and searching care records."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.care.catalogue import RecordFields
from app.db import new_session
from app.models import CareRecord, FieldOutcome, Resident
from app.pipeline.llm import EmbeddingModel, ModelUnavailable
from app.risk import engine

log = logging.getLogger("pflegevoice")


def compare(
    suggested: RecordFields, narrative: str, confirmed: RecordFields, final_narrative: str
) -> dict[str, str]:
    """What the nurse did with each suggested field: the pilot's correction rate."""
    outcomes = {"bericht": "accepted" if narrative == final_narrative else "changed"}
    before = {f"{s}.{k}": v for s, values in suggested.items() for k, v in values.items()}
    after = {f"{s}.{k}": v for s, values in confirmed.items() for k, v in values.items()}
    for field in before.keys() | after.keys():
        if field not in after:
            outcomes[field] = "removed"
        elif field not in before:
            outcomes[field] = "added"
        else:
            outcomes[field] = "accepted" if before[field] == after[field] else "changed"
    return outcomes


def save_confirmed(db: Session, record: CareRecord, outcomes: dict[str, str]) -> None:
    record.id = uuid4()
    record.root_id = record.id
    db.add(record)
    db.flush()
    db.add_all(FieldOutcome(record_id=record.id, field=f, outcome=o) for f, o in outcomes.items())


def amend(db: Session, old: CareRecord, author_id: UUID, changes: dict[str, Any], reason: str) -> CareRecord:
    """Add a corrected version. The old one stays readable, as the law requires."""
    old.is_current = False
    db.flush()
    new = CareRecord(
        id=uuid4(),
        resident_id=old.resident_id,
        ward_id=old.ward_id,
        author_id=author_id,
        root_id=old.root_id,
        version=old.version + 1,
        language=old.language,
        note=old.note,
        spoken=old.spoken,
        amendment_reason=reason,
        **changes,
    )
    db.add(new)
    return new


def after_saving(record_id: UUID, embeddings: EmbeddingModel) -> None:
    """Index the record for search and update the alerts.

    Runs after the nurse already has the confirmation. A failure is logged and
    made good by `app.cli maintain`; the entry is never lost.
    """
    with new_session() as db:
        record = db.get_one(CareRecord, record_id)
        resident_id = record.resident_id
        try:
            index_record(record, embeddings)
            db.commit()
        except ModelUnavailable as error:
            db.rollback()
            log.warning("record %s not indexed yet: %s", record_id, error)
        try:
            engine.evaluate(db, db.get_one(Resident, resident_id))
        except Exception:
            log.exception("risk evaluation failed for record %s", record_id)


def index_record(record: CareRecord, embeddings: EmbeddingModel) -> None:
    record.embedding = embeddings.embed_documents([record.narrative])[0]


def search(
    db: Session,
    ward_id: UUID,
    query: str,
    embeddings: EmbeddingModel,
    resident_id: UUID | None,
    limit: int = 20,
) -> list[tuple[CareRecord, float]]:
    # An exact scan within one ward: complete results, and fast up to
    # hundreds of thousands of entries. An approximate index would lose hits
    # as soon as it is combined with the ward filter.
    distance = CareRecord.embedding.cosine_distance(embeddings.embed_query(query))
    statement = (
        select(CareRecord, distance)
        .where(CareRecord.ward_id == ward_id, CareRecord.is_current, CareRecord.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    )
    if resident_id:
        statement = statement.where(CareRecord.resident_id == resident_id)
    return [(record, 1 - float(d)) for record, d in db.execute(statement).all()]
