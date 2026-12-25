"""Fills single values that the report states but the model did not repeat as fields.

The risk module reads fields, not prose. "Gewicht 68,4 kg" in the text with an
empty weight field would silently disable the warning about weight loss. The
report is German and uses fixed expressions, so clear cases can be read by rule.
The nurse sees and confirms these values like all others.
"""

from __future__ import annotations

import re
from typing import Any

from app.care.catalogue import SECTION_BY_KEY, RecordFields

_N = r"(\d{1,3}(?:,\d{1,2})?)(?![\d,]*\d)"

_NUMBERS: dict[str, str] = {
    "vital.rr_sys": r"\b(?:RR|Blutdruck)\b[^\d.]{0,25}(\d{2,3})\s*/\s*\d{2,3}",
    "vital.rr_dia": r"\b(?:RR|Blutdruck)\b[^\d.]{0,25}\d{2,3}\s*/\s*(\d{2,3})",
    "vital.puls": rf"\b(?:Puls|Herzfrequenz)\b[^\d.]{{0,20}}{_N}",
    "vital.temperatur": rf"\b(?:Temperatur|Körpertemperatur|Fieber)\b[^\d.]{{0,20}}{_N}",
    "vital.spo2": rf"(?:\bSpO2|\bSauerstoffsättigung|\bSättigung)\b[^\d.]{{0,20}}{_N}",
    "vital.atemfrequenz": rf"\bAtemfrequenz\b[^\d.]{{0,20}}{_N}",
    "vital.blutzucker": rf"\b(?:Blutzucker|BZ)\b[^\d.]{{0,20}}{_N}",
    "vital.gewicht": rf"\b(?:Gewicht|Körpergewicht|wiegt)\b[^\d.]{{0,25}}{_N}\s*kg",
    "schmerz.nrs": r"\bNRS[^\d.]{0,5}(\d{1,2})\b",
    "ernaehrung.trinkmenge_ml": r"(\d{1,2}\.\d{3}|\d{2,4})\s*ml\b(?=[^.\d]{0,30}\b(?:getrunken|zu sich genommen)\b)",
}
_NEGATED = re.compile(r"\b(?:kein\w*|nicht|ohne|verneint\w*|nie)\b", re.IGNORECASE)
_DIZZY = re.compile(r"\b(?:schwindel|schwindlig|schwindelig)\w*", re.IGNORECASE)
_FELL = re.compile(r"\b(?:gestürzt|stürzte|hingefallen)\b", re.IGNORECASE)
_ALMOST = re.compile(r"\b(?:fast|beinahe)\b", re.IGNORECASE)


def _clauses(report: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<=[.!?;])\s+|, ", report) if c.strip()]


def _number(path: str, pattern: str, report: str) -> float | None:
    section, key = path.split(".")
    spec = SECTION_BY_KEY[section].field(key)
    found = {float(m.replace(".", "").replace(",", ".")) for m in re.findall(pattern, report)}
    if len(found) != 1:
        return None  # two readings: which one counts is not ours to decide
    value = found.pop()
    if spec.minimum is None or spec.maximum is None or not spec.minimum <= value <= spec.maximum:
        return None
    return int(value) if value.is_integer() else value


def complete(report: str, fields: RecordFields) -> RecordFields:
    """Values stated clearly in the report and missing in the fields are added; none is changed."""
    result = {section: dict(values) for section, values in fields.items()}

    def add(path: str, value: Any) -> None:
        section, key = path.split(".")
        if value is not None:
            result.setdefault(section, {}).setdefault(key, value)

    for path, pattern in _NUMBERS.items():
        add(path, _number(path, pattern, report))
    clauses = _clauses(report)
    dizzy = {"nein" if _NEGATED.search(c) else "ja" for c in clauses if _DIZZY.search(c)}
    if len(dizzy) == 1:
        add("mobilitaet.schwindel", dizzy.pop())
    if "sturz" not in result:
        falls = [c for c in clauses if _FELL.search(c) and not _NEGATED.search(c) and not _ALMOST.search(c)]
        if falls:
            add("sturz.hergang", falls[0].rstrip(".")[:500])
    return result
