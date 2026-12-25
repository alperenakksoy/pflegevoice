"""The pilot report: measured time, correction rates and cost.

Expected savings and costs are assumptions until they are measured. This report
leaves a figure empty when there is nothing to base it on.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Baseline, CareRecord, FieldOutcome, Usage

DAYS_PER_MONTH = 30.4


def pilot(db: Session, ward_id: UUID, days: int) -> dict[str, Any]:
    settings = get_settings()
    zone = ZoneInfo(settings.timezone)
    since = datetime.now(UTC) - timedelta(days=days)
    # Version 1 only: later corrections are not a second documentation effort.
    rows = db.execute(
        select(
            CareRecord.id,
            CareRecord.author_id,
            CareRecord.confirmed_at,
            CareRecord.language,
            CareRecord.dictation_seconds,
            CareRecord.waiting_seconds,
            CareRecord.review_seconds,
        ).where(CareRecord.ward_id == ward_id, CareRecord.version == 1, CareRecord.confirmed_at >= since)
    ).all()

    seconds = [
        r.dictation_seconds + (r.waiting_seconds or 0) + r.review_seconds
        for r in rows
        if r.dictation_seconds is not None and r.review_seconds is not None
    ]
    waiting = [r.waiting_seconds for r in rows if r.waiting_seconds is not None]
    nurses = {r.author_id for r in rows}
    shifts = {(r.author_id, r.confirmed_at.astimezone(zone).date()) for r in rows}
    median_seconds = median(seconds) if seconds else None

    minutes, entries = db.execute(
        select(func.sum(Baseline.minutes), func.sum(Baseline.entries)).where(Baseline.ward_id == ward_id)
    ).one()
    baseline_seconds = minutes * 60 / entries if entries else None
    saved_per_shift = None
    if baseline_seconds is not None and median_seconds is not None and shifts:
        saved_per_shift = (baseline_seconds - median_seconds) * (len(rows) / len(shifts)) / 60

    audio, tokens = db.execute(
        select(
            func.coalesce(func.sum(Usage.audio_seconds), 0.0), func.coalesce(func.sum(Usage.tokens), 0)
        ).where(Usage.ward_id == ward_id, Usage.at >= since)
    ).one()
    cost = None
    if nurses and settings.cost_per_audio_minute is not None and settings.cost_per_million_tokens is not None:
        total = audio / 60 * settings.cost_per_audio_minute + tokens / 1e6 * settings.cost_per_million_tokens
        cost = total / len(nurses) / days * DAYS_PER_MONTH

    return {
        "days": days,
        "entries": len(rows),
        "nurses": len(nurses),
        "shifts": len(shifts),
        "median_seconds": median_seconds,
        "median_waiting_seconds": median(waiting) if waiting else None,
        "baseline_seconds": baseline_seconds,
        "baseline_entries": entries or 0,
        "saved_minutes_per_shift": saved_per_shift,
        "audio_minutes": audio / 60,
        "tokens": tokens,
        "cost_per_nurse_month": cost,
        "languages": [
            {"language": code, "entries": n} for code, n in Counter(r.language for r in rows).most_common()
        ],
        "corrections": _corrections(db, ward_id, since),
    }


def _corrections(db: Session, ward_id: UUID, since: datetime) -> list[dict[str, Any]]:
    """Per field: how often the model's suggestion was wrong, missing or fine."""
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for field, outcome, n in db.execute(
        select(FieldOutcome.field, FieldOutcome.outcome, func.count())
        .join(CareRecord, CareRecord.id == FieldOutcome.record_id)
        .where(CareRecord.ward_id == ward_id, CareRecord.confirmed_at >= since)
        .group_by(FieldOutcome.field, FieldOutcome.outcome)
    ):
        counts[field][outcome] = n
    result = []
    for field, c in counts.items():
        total = c.total()
        result.append(
            {
                "field": field,
                "total": total,
                "changed": c["changed"],
                "removed": c["removed"],
                "added": c["added"],
                "rate": (total - c["accepted"]) / total,
            }
        )
    return sorted(result, key=lambda r: (-r["rate"], -r["total"]))
