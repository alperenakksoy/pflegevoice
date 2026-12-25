"""The ward manager's side: alerts, pilot measurements, facility standards."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app import reports, standards
from app.config import local_today
from app.deps import Db, Embeddings, Manager, audit
from app.models import Alert, Baseline, CareRecord, Standard, User
from app.pipeline.llm import ModelUnavailable
from app.routers.documentation import describe_record, describe_resident

router = APIRouter(prefix="/api", tags=["management"])


class Response(BaseModel):
    response: str = Field(min_length=3, max_length=1000)


class NewStandard(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    text: str = Field(min_length=20, max_length=50_000)


class NewBaseline(BaseModel):
    observed_on: date
    entries: int = Field(ge=1, le=1000)
    minutes: float = Field(gt=0, le=1440)


@router.get("/alerts")
def list_alerts(user: Manager, db: Db, handled: bool = False) -> list[dict[str, Any]]:
    if not user.ward.facility.risk_module_enabled:
        return []
    query = select(Alert).where(Alert.ward_id == user.ward_id)
    if handled:
        recently = datetime.now(UTC) - timedelta(days=90)
        query = query.where(Alert.acknowledged_at > recently).order_by(Alert.acknowledged_at.desc())
    else:
        query = query.where(Alert.acknowledged_at.is_(None)).order_by(
            Alert.severity.desc(), Alert.updated_at.desc()
        )
    alerts = db.scalars(query).all()
    names = {u.id: u.display_name for u in db.scalars(select(User).where(User.ward_id == user.ward_id))}
    audit(db, user, "alerts_viewed")
    db.commit()
    return [
        {
            "id": a.id,
            "resident": describe_resident(a.resident),
            "kind": a.kind,
            "severity": a.severity,
            "title": a.title,
            "reasons": a.reasons,
            "still_present": a.still_present,
            "created_at": a.created_at,
            "updated_at": a.updated_at,
            "acknowledged_at": a.acknowledged_at,
            "acknowledged_by": names.get(a.acknowledged_by) if a.acknowledged_by else None,
            "response": a.response,
        }
        for a in alerts
    ]


@router.get("/alerts/{alert_id}/records")
def alert_evidence(alert_id: UUID, user: Manager, db: Db) -> list[dict[str, Any]]:
    alert = db.get(Alert, alert_id)
    if alert is None or alert.ward_id != user.ward_id:
        raise HTTPException(404, "alert_not_found")
    query = (
        select(CareRecord).where(CareRecord.id.in_(alert.record_ids)).order_by(CareRecord.occurred_at.desc())
    )
    found = db.scalars(query).all()
    audit(db, user, "records_viewed", alert.resident_id)
    db.commit()
    return [describe_record(r) for r in found]


@router.post("/alerts/{alert_id}/response")
def respond_to_alert(alert_id: UUID, body: Response, user: Manager, db: Db) -> dict[str, bool]:
    alert = db.get(Alert, alert_id, with_for_update=True)
    if alert is None or alert.ward_id != user.ward_id:
        raise HTTPException(404, "alert_not_found")
    if alert.acknowledged_at:
        raise HTTPException(409, "already_handled")
    alert.acknowledged_at = datetime.now(UTC)
    alert.acknowledged_by = user.id
    alert.response = body.response.strip()
    audit(db, user, "alert_handled", alert.id)
    db.commit()
    return {"ok": True}


@router.get("/reports/pilot")
def pilot_report(user: Manager, db: Db, days: Annotated[int, Query(ge=7, le=365)] = 30) -> dict[str, Any]:
    return reports.pilot(db, user.ward_id, days)


@router.post("/baselines", status_code=201)
def add_baseline(body: NewBaseline, user: Manager, db: Db) -> dict[str, bool]:
    if body.observed_on > local_today():
        raise HTTPException(422, "in_the_future")
    db.add(Baseline(ward_id=user.ward_id, **body.model_dump()))
    db.commit()
    return {"ok": True}


@router.get("/standards")
def list_standards(user: Manager, db: Db) -> list[dict[str, Any]]:
    passages: dict[str, list[str]] = {}
    for title, text in db.execute(
        select(Standard.title, Standard.text)
        .where(Standard.facility_id == user.ward.facility_id)
        .order_by(Standard.title, Standard.position)
    ):
        passages.setdefault(title, []).append(text)
    return [{"title": title, "text": "\n\n".join(texts)} for title, texts in passages.items()]


@router.put("/standards")
def save_standard(body: NewStandard, user: Manager, db: Db, embeddings: Embeddings) -> dict[str, int]:
    """Add a standard, or replace the one with the same title."""
    facility_id = user.ward.facility_id
    db.execute(
        delete(Standard).where(Standard.facility_id == facility_id, Standard.title == body.title.strip())
    )
    try:
        count = standards.add(db, facility_id, body.title.strip(), body.text, embeddings)
    except ModelUnavailable:
        raise HTTPException(503, "search_unavailable") from None
    audit(db, user, "standard_saved")
    db.commit()
    return {"passages": count}


@router.delete("/standards", status_code=204)
def delete_standard(title: str, user: Manager, db: Db) -> None:
    db.execute(delete(Standard).where(Standard.facility_id == user.ward.facility_id, Standard.title == title))
    audit(db, user, "standard_deleted")
    db.commit()
