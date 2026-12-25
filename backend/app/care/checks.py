"""Deterministic checks between what was dictated and what the model wrote.

The language model is good at German but sometimes states things nobody said,
such as "family informed: no". These checks do not trust it: unsupported fields
are removed, and doubtful ones are pointed out to the nurse before they confirm.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any, Literal

from app.care.catalogue import BODY_SITES, SECTION_BY_KEY, RecordFields

HintCode = Literal[
    "number_not_dictated",  # a field holds a number that is not in the note
    "number_missing",  # a number in the note does not appear in the record
    "side_mismatch",  # left/right differs between note and record
    "site_mismatch",  # the note names another part of the body
    "implausible",  # physically unlikely value, probably misheard
    "title_mismatch",  # the note says "Mr", the selected resident is a woman
    "not_mentioned",  # a complete entry of this kind usually has this field
]


@dataclass(frozen=True)
class Hint:
    code: HintCode
    field: str | None = None  # "section.key"
    value: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- Fields must be supported by the report --------------------------------

# Word stems of which at least one must occur in the German report for the field
# to stay. Only for fields whose value alone does not show whether it was said.
_EVIDENCE: dict[str, str] = {
    "wunde.roetung": r"röt|gerötet|rot\b",
    "wunde.exsudat": r"exsudat|sekret|näss|feucht|trocken|eiter",
    "wunde.geruch": r"geruch|riech|übelriechend",
    "sturz.beobachtet": r"beobacht|gesehen|zeug|beisein|anwesen|aufgefunden|vorgefunden",
    "sturz.arzt_informiert": r"arzt|ärzt|notdienst|rettungsdienst",
    "sturz.angehoerige_informiert": r"angehörig|famil|tochter|töchter|sohn|söhne|ehemann|ehefrau|ehepartner|betreuer|schwester|bruder",
    "sturz.verletzung": r"verletz|wunde|prellung|hämatom|platzwunde|schürf|blut|schmerz|fraktur|bruch|schwellung|bluterguss",
    "ernaehrung.mahlzeit": r"früh|mittag|abend|zwischen|snack|kaffee",
    "ernaehrung.anteil": r"gegessen|\biss|aß|nahrung|essen|mahlzeit|frühstück|verzehr",
    "mobilitaet.gang": r"gang|geh|lauf|lief|ging",
    "mobilitaet.schwindel": r"schwind",
    "mobilitaet.hilfebedarf": r"hilfe|unterstütz|übernahme|übernommen|selbst|begleit",
    "koerperpflege.hilfebedarf": r"hilfe|unterstütz|übernahme|übernommen|selbst|begleit",
    "medikation.status": r"verabreich|gegeben|eingenommen|genommen|erhalten|ablehn|abgelehnt|verweiger|gabe|appliziert|gespritzt",
    "befinden.orientierung": r"orient|verwirr",
    "befinden.unruhe": r"unruh|rastlos|umher|agitiert|nervös",
}


def drop_unsupported(narrative: str, fields: RecordFields) -> tuple[RecordFields, list[str]]:
    """Remove fields the report gives no basis for. Returns what is left and what went."""
    text = narrative.casefold()
    kept: RecordFields = {}
    dropped: list[str] = []
    for section, values in fields.items():
        remaining = {}
        for key, value in values.items():
            stems = _EVIDENCE.get(f"{section}.{key}")
            if stems is None or re.search(stems, text):
                remaining[key] = value
            else:
                dropped.append(f"{section}.{key}")
        if remaining:
            kept[section] = remaining
    return kept, dropped


# --- Numbers -----------------------------------------------------------------

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")

# Speech recognition writes most numbers as digits, but small ones often as words.
_NUMBER_WORDS: dict[str, float] = {}
for _value, _words in {
    0: "null zero sıfır صفر",
    0.5: "halb halbe halben halber half yarım نصف kalahati kalahating",
    1: "ein eins eine einen einem einer one bir واحد واحدة isa isang uno",
    1.5: "anderthalb eineinhalb",
    2: "zwei two iki اثنان اثنين اثنتين dalawa dalawang dos",
    2.5: "zweieinhalb",
    3: "drei three üç ثلاثة ثلاث tatlo tatlong tres",
    4: "vier four dört أربعة أربع apat kuwatro kwatro",
    5: "fünf five beş خمسة خمس lima limang singko",
    6: "sechs six altı ستة ست anim sais",
    7: "sieben seven yedi سبعة سبع pito pitong siyete",
    8: "acht eight sekiz ثمانية ثماني walo walong otso",
    9: "neun nine dokuz تسعة تسع siyam nuwebe",
    10: "zehn ten عشرة عشر sampu sampung diyes",
}.items():
    for _word in _words.split():
        _NUMBER_WORDS[_word] = _value


# Fields whose evidence words mean only this field, so that they must vanish with it.
_REMOVABLE = {"wunde.roetung", "wunde.exsudat", "wunde.geruch", "mobilitaet.schwindel", "befinden.unruhe"}


def _ascii_digits(text: str) -> str:
    """Arabic-Indic and other digits to 0-9."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text)


def _readings(token: str) -> set[float]:
    """Every sensible reading of a number: '1.200' is 1200 or 1.2; '152.88' may be two numbers."""
    parts = re.split(r"[.,]", token)
    readings = {float(part) for part in parts}
    if len(parts) == 2:
        readings.add(float(f"{parts[0]}.{parts[1]}"))
    if len(parts) > 1 and all(len(part) == 3 for part in parts[1:]):
        readings.add(float("".join(parts)))
    return readings


def _number_tokens(text: str) -> list[tuple[str, set[float]]]:
    return [(m.group(), _readings(m.group())) for m in _NUMBER.finditer(_ascii_digits(text))]


def _all_numbers(text: str) -> set[float]:
    numbers = {value for _, readings in _number_tokens(text) for value in readings}
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text).casefold())
    return numbers | {_NUMBER_WORDS[word] for word in words if word in _NUMBER_WORDS}


def _number_hints(note: str, narrative: str, fields: RecordFields) -> list[Hint]:
    hints = []
    dictated = _all_numbers(note)
    recorded = _all_numbers(narrative)
    for section, values in fields.items():
        for key, value in values.items():
            spec = SECTION_BY_KEY[section].field(key)
            if spec.kind != "number":
                recorded |= _all_numbers(str(value))
                continue
            recorded.add(float(value))
            # "1.5 litres" is recorded as 1500 ml.
            alternatives = {float(value), value / 1000} if spec.unit == "ml" else {float(value)}
            if not alternatives & dictated:
                hints.append(Hint("number_not_dictated", f"{section}.{key}", str(value)))
    has_pain_score = "nrs" in fields.get("schmerz", {})
    for token, readings in _number_tokens(note):
        if has_pain_score and readings == {10.0}:  # "3 out of 10"
            continue
        if not (readings | {value * 1000 for value in readings}) & recorded:
            hints.append(Hint("number_missing", value=token))
    return hints


# --- Left and right ----------------------------------------------------------

_SIDES: dict[str, tuple[str, str]] = {
    "de": (r"\blinks|\blinke[rnms]?\b", r"\brechts|\brechte[rnms]?\b"),
    "en": (r"\bleft\b", r"\bright\b"),
    "tr": (r"\bsol\b|\bsol(un|da|dan|unda|undaki|daki)\b", r"\bsağ\b|\bsağ(ın|da|dan|ında|ındaki|daki)\b"),
    "ar": (r"يسار|يسرى|أيسر|ايسر", r"يمين|يمنى|أيمن|ايمن"),
    "tl": (r"\bkaliwa", r"\bkanan"),
}


def _sides(text: str, language: str) -> set[str]:
    left, right = _SIDES[language]
    lowered = text.casefold()
    return {name for name, pattern in (("links", left), ("rechts", right)) if re.search(pattern, lowered)}


def _side_hint(note: str, language: str, narrative: str, fields: RecordFields) -> list[Hint]:
    own = _sides(note, language) if language in _SIDES else set()
    # Nurses switch languages without changing the setting, sometimes mid-sentence.
    dictated = own or set().union(*(_sides(note, other) for other in _SIDES))
    if not dictated and language not in _SIDES:
        return []  # "left" and "right" are unknown in this language
    recorded = _sides(narrative, "de")
    field_side = fields.get("wunde", {}).get("seite")
    if field_side == "beidseits":
        return []
    in_fields = {field_side} & {"links", "rechts"}
    if not recorded and not in_fields and (language == "en" or not own):
        return []  # "left the room", "all right"
    if dictated == recorded and in_fields <= dictated:
        return []
    return [Hint("side_mismatch", "wunde.seite" if field_side else None)]


# --- Part of the body --------------------------------------------------------

# Words that often mean something else: "went back to bed", Turkish "yüz" is also a hundred.
_AMBIGUOUS_SITES = {"back", "yüz", "baş", "kol"}


def _site_patterns() -> list[tuple[str, str]]:
    """Every name of every body site as (term, site), longest first: "lower leg" before "leg"."""
    terms = {
        term: site
        for site, labels in BODY_SITES.items()
        for label in labels.values()
        if site != "Sonstige" and (term := label.casefold().split(" (")[0].removeprefix("ال"))
        if len(term) > 2 and term not in _AMBIGUOUS_SITES
    }
    return sorted(terms.items(), key=lambda item: -len(item[0]))


_SITES = [
    # Turkish softens the final k before a vowel: bacak, bacağı.
    (
        re.compile(
            rf"\bو?(?:ال|بال|لل)?{re.escape(term[:-1]) + '[kğ]' if term.endswith('k') else re.escape(term)}"
        ),
        site,
    )
    for term, site in _site_patterns()
]


def _site_hint(note: str, fields: RecordFields) -> list[Hint]:
    """The model may copy a body site from the facility standard, or be more precise than the nurse."""
    recorded = fields.get("wunde", {}).get("lokalisation")
    if recorded in (None, "Sonstige"):
        return []
    rest = note.casefold()
    dictated = set()
    for pattern, site in _SITES:
        rest, found = pattern.subn(" ", rest)
        if found:
            dictated.add(site)
    return [Hint("site_mismatch", "wunde.lokalisation")] if dictated and recorded not in dictated else []


# --- Everything together -------------------------------------------------------


def implausible(fields: RecordFields) -> list[Hint]:
    hints = []
    for section, values in fields.items():
        for key, value in values.items():
            spec = SECTION_BY_KEY[section].field(key)
            if spec.kind != "number" or spec.minimum is None or spec.maximum is None:
                continue
            # "152.88" in a whole-number field is two numbers heard as one.
            if not spec.minimum <= value <= spec.maximum or (spec.decimals == 0 and value % 1):
                hints.append(Hint("implausible", f"{section}.{key}", str(value)))
    vital = fields.get("vital", {})
    if "rr_sys" in vital and "rr_dia" in vital and vital["rr_sys"] <= vital["rr_dia"]:
        hints.append(Hint("implausible", "vital.rr_dia", str(vital["rr_dia"])))
    return hints


def revision_is_sound(
    old: str, new: str, before: RecordFields, after: RecordFields, changed: list[str]
) -> bool:
    """Does the rewritten report say the corrected values, and nothing nobody said?"""
    if not new or new == old:
        return False
    known = _all_numbers(old)
    for path in changed:
        section, key = path.split(".")
        value = after.get(section, {}).get(key)
        spec = SECTION_BY_KEY[section].field(key)
        if spec.kind == "number" and value is not None:
            known.add(float(value))
            if float(value) not in _all_numbers(new):
                return False
        # Words like "röt" for redness: gone when removed, still there when changed.
        evidence = _EVIDENCE.get(path)
        if evidence and value is None and re.search(evidence, new.casefold()) and path in _REMOVABLE:
            return False
        if path == "wunde.seite" and value in ("links", "rechts") and value not in _sides(new, "de"):
            return False
    return all(readings & known for _, readings in _number_tokens(new))


def review_hints(note: str, language: str, narrative: str, fields: RecordFields) -> list[Hint]:
    hints = implausible(fields)
    hints += _number_hints(note, narrative, fields)
    hints += _side_hint(note, language, narrative, fields)
    hints += _site_hint(note, fields)
    for section, values in fields.items():
        expected = SECTION_BY_KEY[section].expected
        hints += [Hint("not_mentioned", f"{section}.{key}") for key in expected if key not in values]
    pressure = {"rr_sys", "rr_dia"} - fields.get("vital", {}).keys()
    if len(pressure) == 1:
        hints.append(Hint("not_mentioned", f"vital.{pressure.pop()}"))
    return hints
