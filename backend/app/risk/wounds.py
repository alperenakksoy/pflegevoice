"""Wound deterioration: compares each wound with its own recent course."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from app.care.catalogue import EXUDATE, REDNESS
from app.risk.findings import NOTICE, URGENT, WARNING, Finding, Observation, german

COMPARE_WITHIN = timedelta(days=14)
STALLED_AFTER = timedelta(days=28)
_REDNESS = list(REDNESS)
_EXUDATE = list(EXUDATE)


def _area(o: Observation) -> float | None:
    length, width = o.get("wunde", "laenge_cm"), o.get("wunde", "breite_cm")
    return length * width if length and width else None


def _size(o: Observation) -> str:
    return f"{german(o.get('wunde', 'laenge_cm'))} x {german(o.get('wunde', 'breite_cm'))} cm"


def detect(observations: list[Observation], now: datetime) -> list[Finding]:
    wounds: dict[str, list[Observation]] = defaultdict(list)
    for o in observations:
        if site := o.get("wunde", "lokalisation"):
            side = o.get("wunde", "seite")
            wounds[f"{site} {side}" if side and side != "mittig" else site].append(o)
    findings = []
    for name, course in wounds.items():
        if course[-1].at < now - COMPARE_WITHIN:
            continue
        finding = _deterioration(name, course) or _stalled(name, course)
        if finding:
            findings.append(finding)
    return findings


def _deterioration(name: str, course: list[Observation]) -> Finding | None:
    last = course[-1]
    earlier = [o for o in course[:-1] if last.at - COMPARE_WITHIN <= o.at < last.at]
    if not earlier:
        return None
    signs: list[str] = []
    evidence = {last.record_id}

    def note(text: str, compared: Observation) -> None:
        signs.append(text)
        evidence.add(compared.record_id)

    # Every sign is compared with the best recent state, not just the previous entry,
    # so a slow deterioration over several dressing changes is seen as well.
    big_growth = False
    measured = [o for o in earlier if _area(o)]
    if (area := _area(last)) and measured:
        smallest = min(measured, key=lambda o: _area(o) or 0)
        growth = area / (_area(smallest) or area) - 1
        if growth >= 0.2:
            big_growth = growth >= 0.4
            note(f"Fläche +{growth * 100:.0f} % ({_size(smallest)} → {_size(last)})", smallest)
    for key, label, scale in (("roetung", "Rötung", _REDNESS), ("exsudat", "Exsudat", _EXUDATE)):
        known = [o for o in earlier if o.get("wunde", key)]
        if (value := last.get("wunde", key)) and known:
            best = min(known, key=lambda o: scale.index(o.get("wunde", key)))
            if scale.index(value) > scale.index(best.get("wunde", key)):
                note(f"{label} {best.get('wunde', key)} → {value}", best)
    if last.get("wunde", "geruch") == "ja" and (
        without := [o for o in earlier if o.get("wunde", "geruch") == "nein"]
    ):
        note("Geruch neu aufgetreten", without[-1])
    pain = [o for o in earlier if o.get("schmerz", "nrs") is not None]
    if (score := last.get("schmerz", "nrs")) is not None and pain:
        least = min(pain, key=lambda o: o.get("schmerz", "nrs"))
        if score - least.get("schmerz", "nrs") >= 2:
            note(f"Schmerz NRS {least.get('schmerz', 'nrs')} → {score}", least)
    if len(signs) < 2 and not big_growth:
        return None
    severity = URGENT if len(signs) >= 3 else WARNING
    ids = [o.record_id for o in course if o.record_id in evidence]
    return Finding(
        "wound", name, severity, f"Wunde {name}: Verschlechterung", signs, ids, str(last.record_id)
    )


def _stalled(name: str, course: list[Observation]) -> Finding | None:
    measured = [o for o in course if _area(o)]
    if len(measured) < 3:
        return None
    last = measured[-1]
    before = [o for o in measured if o.at <= last.at - STALLED_AFTER]
    if not before:
        return None
    start = before[-1]
    ratio = (_area(last) or 0) / (_area(start) or 1)
    if ratio <= 0.8:
        return None
    days = (last.at - start.at).days
    return Finding(
        "wound", name, NOTICE, f"Wunde {name}: keine Heilungstendenz",
        [f"In {days} Tagen kaum kleiner ({_size(start)} → {_size(last)})"],
        [start.record_id, last.record_id], f"stalled-{last.at:%Y-%m}",
    )  # fmt: skip
