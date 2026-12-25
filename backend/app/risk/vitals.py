"""Vital signs: unusual for this person, or outside general limits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median

from app.care.catalogue import SECTION_BY_KEY, format_value
from app.risk.findings import NOTICE, URGENT, WARNING, Finding, Observation, german

RECENT = timedelta(hours=48)
BASELINE = timedelta(days=60)
MIN_BASELINE_VALUES = 6
UNUSUAL = 3.5  # customary cut-off for the modified z-score (Iglewicz and Hoaglin)


@dataclass(frozen=True)
class Limits:
    # Spread below which changes are measurement noise, not a signal.
    noise: float
    low: float | None = None
    high: float | None = None
    very_low: float | None = None
    very_high: float | None = None


# Orientation values for adults. A facility must review them with its physicians.
LIMITS = {
    "rr_sys": Limits(6, low=100, high=160, very_low=90, very_high=180),
    "rr_dia": Limits(5, high=100, very_high=110),
    "puls": Limits(5, low=50, high=100, very_low=40, very_high=130),
    "temperatur": Limits(0.25, low=35.5, high=37.8, very_low=35.0, very_high=39.0),
    "spo2": Limits(1.2, low=92, very_low=88),
    "atemfrequenz": Limits(2, low=10, high=22, very_low=8, very_high=28),
    "blutzucker": Limits(15, low=80, high=250, very_low=60, very_high=350),
}


def detect(observations: list[Observation], now: datetime) -> list[Finding]:
    """One finding for all vital signs: a single bad moment should not ring three times."""
    found = [f for key, limits in LIMITS.items() if (f := _check(key, limits, observations, now))]
    if not found:
        return []
    found.sort(key=lambda f: -f.severity)
    worst = found[0]
    others = [reason for f in found[1:] for reason in (f.title, *f.reasons[1:])]
    record_ids = list(dict.fromkeys(record_id for f in found for record_id in f.record_ids))
    latest = max((o for o in observations if o.record_id in record_ids), key=lambda o: o.at)
    return [
        Finding(
            "vital",
            "vital",
            worst.severity,
            worst.title,
            [*worst.reasons, *others],
            record_ids,
            str(latest.record_id),
        )
    ]


def _check(key: str, limits: Limits, observations: list[Observation], now: datetime) -> Finding | None:
    series = [o for o in observations if o.get("vital", key) is not None and o.at >= now - BASELINE]
    if not series or series[-1].at < now - RECENT:
        return None
    last = series[-1]
    value = float(last.get("vital", key))
    spec = SECTION_BY_KEY["vital"].field(key)
    shown = format_value(spec, value)
    severity = 0
    reasons = [f"{shown} am {last.at:%d.%m.} um {last.at:%H:%M} Uhr"]

    if (limits.very_low is not None and value < limits.very_low) or (
        limits.very_high is not None and value >= limits.very_high
    ):
        severity = URGENT
        reasons.append("deutlich außerhalb des Orientierungsbereichs")
    elif (limits.low is not None and value < limits.low) or (
        limits.high is not None and value >= limits.high
    ):
        severity = NOTICE
        reasons.append("außerhalb des Orientierungsbereichs")

    history = [float(o.get("vital", key)) for o in series[:-1]]
    if len(history) >= MIN_BASELINE_VALUES:
        usual = median(history)
        # Median and MAD instead of mean and standard deviation: earlier
        # outliers must not widen what counts as normal.
        spread = max(median(abs(v - usual) for v in history) / 0.6745, limits.noise)
        if abs(value - usual) / spread >= UNUSUAL:
            reasons.append(
                f"üblich für diese Person: {german(usual)} {spec.unit} (Median aus {len(history)} Werten)"
            )
            # Outside the limits *and* unusual counts more than either alone. Someone
            # whose blood pressure is always 165 should not cause a warning every day.
            severity = max(severity + 1, WARNING) if severity else NOTICE
    if not severity:
        return None
    name = spec.labels["de"]
    return Finding(
        "vital",
        key,
        min(severity, URGENT),
        f"{name} auffällig: {shown}",
        reasons,
        [last.record_id],
        str(last.record_id),
    )
