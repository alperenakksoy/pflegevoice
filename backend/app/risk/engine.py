"""Runs the detectors for a resident and keeps the ward's alerts up to date."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Alert, CareRecord, Resident, Ward
from app.risk import falls, nutrition, vitals, wounds
from app.risk.findings import Finding, Observation

LOOK_BACK = timedelta(days=200)
# How long a handled episode stays quiet, even if it is still present.
QUIET_AFTER_RESPONSE = timedelta(days=14)


def load_observations(db: Session, resident: Resident, since: datetime | None = None) -> list[Observation]:
    query = select(CareRecord.id, CareRecord.occurred_at, CareRecord.fields).where(
        CareRecord.resident_id == resident.id, CareRecord.is_current
    )
    if since:
        query = query.where(CareRecord.occurred_at >= since)
    zone = ZoneInfo(get_settings().timezone)
    rows = db.execute(query.order_by(CareRecord.occurred_at)).all()
    return [Observation(row.id, row.occurred_at.astimezone(zone), row.fields) for row in rows]


def detect_all(observations: list[Observation], now: datetime) -> list[Finding]:
    model = falls.load_model(get_settings().fall_model_path)
    return [
        *falls.detect(observations, now, model),
        *wounds.detect(observations, now),
        *vitals.detect(observations, now),
        *nutrition.detect(observations, now),
    ]


def evaluate(db: Session, resident: Resident, now: datetime | None = None) -> None:
    now = now or datetime.now(ZoneInfo(get_settings().timezone))
    # Two entries confirmed at the same moment must not create the same alert twice.
    db.execute(select(Resident.id).where(Resident.id == resident.id).with_for_update())
    ward = db.get_one(Ward, resident.ward_id)
    if not ward.facility.risk_module_enabled:
        db.commit()
        return
    findings = detect_all(load_observations(db, resident, now - LOOK_BACK), now)
    alerts = db.scalars(select(Alert).where(Alert.resident_id == resident.id)).all()
    open_alerts = {(a.kind, a.key): a for a in alerts if a.acknowledged_at is None}
    handled = {
        (a.kind, a.key, a.episode)
        for a in alerts
        if a.acknowledged_at and a.acknowledged_at > now - QUIET_AFTER_RESPONSE
    }
    for finding in findings:
        alert = open_alerts.pop((finding.kind, finding.key), None)
        if alert is None:
            if (finding.kind, finding.key, finding.episode) in handled:
                continue
            alert = Alert(
                resident_id=resident.id,
                ward_id=resident.ward_id,
                kind=finding.kind,
                key=finding.key,
                created_at=now,
            )
            db.add(alert)
        changed = (
            alert.episode != finding.episode or alert.severity != finding.severity or not alert.still_present
        )
        alert.episode = finding.episode
        alert.severity = finding.severity
        alert.title = finding.title
        alert.reasons = finding.reasons
        alert.record_ids = finding.record_ids
        alert.still_present = True
        if changed:
            alert.updated_at = now
    # An alert nobody has looked at must not disappear just because a value is
    # normal again. It stays in the list and says so.
    for alert in open_alerts.values():
        if alert.still_present:
            alert.still_present = False
            alert.updated_at = now
    db.commit()
