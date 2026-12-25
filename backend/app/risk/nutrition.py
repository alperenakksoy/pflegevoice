"""Malnutrition and dehydration: weight loss, small meals, low fluid intake."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from app.risk.findings import NOTICE, WARNING, Finding, Observation, german

# Customary limits for unintended weight loss: 5 % in one month, 10 % in six.
WEIGHT_LIMITS = ((timedelta(days=35), 5.0, "einem Monat"), (timedelta(days=190), 10.0, "sechs Monaten"))
MIN_FLUID_ML = 1000
SMALL_PORTIONS = {"nichts", "ein Viertel"}


def detect(observations: list[Observation], now: datetime) -> list[Finding]:
    findings = [_weight(observations, now), _meals(observations, now), _fluids(observations, now)]
    return [f for f in findings if f]


def _weight(observations: list[Observation], now: datetime) -> Finding | None:
    weighed = [o for o in observations if o.get("vital", "gewicht")]
    if not weighed or weighed[-1].at < now - timedelta(days=35):
        return None
    last = weighed[-1]
    current = float(last.get("vital", "gewicht"))
    for window, limit, period in WEIGHT_LIMITS:
        earlier = [o for o in weighed[:-1] if o.at >= last.at - window]
        if not earlier:
            continue
        peak = max(earlier, key=lambda o: float(o.get("vital", "gewicht")))
        before = float(peak.get("vital", "gewicht"))
        loss = (before - current) / before * 100
        if loss >= limit:
            return Finding(
                "nutrition", "weight", WARNING, f"Gewichtsverlust {german(loss)} %",
                [f"{german(before)} kg am {peak.at:%d.%m.} → {german(current)} kg am {last.at:%d.%m.}",
                 f"mehr als {german(limit)} % in {period}"],
                [peak.record_id, last.record_id], f"{last.at:%Y-%m}",
            )  # fmt: skip
    return None


def _meals(observations: list[Observation], now: datetime) -> Finding | None:
    meals = [o for o in observations if o.get("ernaehrung", "anteil") and o.at >= now - timedelta(days=4)]
    small = [o for o in meals if o.get("ernaehrung", "anteil") in SMALL_PORTIONS]
    if len(small) < 3 or len(small) * 2 < len(meals):
        return None
    return Finding(
        "nutrition", "meals", NOTICE, "Isst wenig",
        [f"Bei {len(small)} von {len(meals)} dokumentierten Mahlzeiten seit {meals[0].at:%d.%m.} höchstens ein Viertel gegessen"],
        [o.record_id for o in small], f"{now:%G-W%V}",
    )  # fmt: skip


def _fluids(observations: list[Observation], now: datetime) -> Finding | None:
    days: dict[date, list[Observation]] = defaultdict(list)
    for o in observations:
        if o.get("ernaehrung", "trinkmenge_ml") is not None and o.at.date() < now.date():
            days[o.at.date()].append(o)
    # Only finished days with several entries: one documented glass says nothing about the day.
    recent = {d: v for d, v in days.items() if d >= now.date() - timedelta(days=3) and len(v) >= 3}
    totals = {d: sum(o.get("ernaehrung", "trinkmenge_ml") for o in v) for d, v in recent.items()}
    low = {d: ml for d, ml in totals.items() if ml < MIN_FLUID_ML}
    if len(low) < 2:
        return None
    return Finding(
        "nutrition", "fluids", WARNING, "Trinkt zu wenig",
        [f"{d:%d.%m.}: {german(ml)} ml dokumentiert" for d, ml in sorted(low.items())],
        [o.record_id for d in sorted(low) for o in recent[d]], f"{now:%G-W%V}",
    )  # fmt: skip
