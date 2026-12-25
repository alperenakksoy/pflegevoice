"""Finds residents' names in a note.

Two uses: to notice when a note is about a different resident than the selected
one, and to take names out of the text before it reaches the language model.
Matching tolerates recognition errors and Arabic script, so it is a second layer
of protection, not a guarantee; the first is that the default model is self-hosted.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from rapidfuzz import fuzz

SELECTED = "[BEWOHNER]"
OTHER = "[ANDERE PERSON]"

_TITLES = {
    **dict.fromkeys(
        ("frau", "mrs", "ms", "miss", "madam", "bayan", "ginang", "aling", "pani", "السيدة", "سيدة"), "Frau"
    ),
    **dict.fromkeys(("herr", "herrn", "mr", "bay", "ginoong", "mang", "pan", "السيد", "سيد"), "Herr"),
}
_ARABIC = {
    "ب": "b", "پ": "b", "ت": "t", "ث": "s", "ج": "g", "ح": "h", "خ": "h", "د": "d", "ذ": "d", "ر": "r",
    "ز": "s", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "s", "ف": "f", "ڤ": "f", "ق": "k",
    "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "غ": "g", "ع": "", "ء": "",
}  # fmt: skip
_WORD = re.compile(r"[^\W\d_]+")
# Turkish titles follow the name and take case endings: "Weber Hanımın".
_TITLE_AFTER = re.compile(r"(hanım|hanim|bey)(ın|in|a|e|ı|i|da|de|dan|den)?")


@dataclass(frozen=True)
class Person:
    id: UUID
    first_name: str
    last_name: str


@dataclass(frozen=True)
class _Word:
    text: str
    start: int
    end: int

    @property
    def is_title(self) -> bool:
        return self.text.casefold() in _TITLES or self.is_title_after

    @property
    def is_title_after(self) -> bool:
        return _TITLE_AFTER.fullmatch(self.text.casefold()) is not None


def _latin(text: str) -> str:
    text = text.casefold().replace("ß", "ss").replace("ı", "i")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _skeleton(text: str) -> str:
    """Consonants only, with German spellings simplified: Schmidt and شميت both give 'shmt'."""
    word = "".join(_ARABIC.get(c, c) for c in _latin(text))
    word = re.sub(r"[^a-z]", "", word)
    for old, new in (
        ("sch", "sh"),
        ("ck", "k"),
        ("dt", "t"),
        ("ph", "f"),
        ("tz", "s"),
        ("z", "s"),
        ("v", "f"),
        ("w", "f"),
        ("p", "b"),
        ("c", "k"),
        ("d", "t"),
        ("g", "k"),
    ):
        word = word.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyj]", "", word))


def _similarity(word: _Word, name: str, titled: bool) -> float:
    """How well a spoken word fits a name, 0 to 100; 0 means it is not a match."""
    if any("\u0600" <= c <= "\u06ff" for c in word.text):
        skeleton = _skeleton(word.text.removeprefix("ال"))
        # Two consonants fit far too many ordinary words unless a title comes with them.
        enough = len(skeleton) >= 3 or (titled and len(skeleton) == 2)
        return 100 if enough and skeleton == _skeleton(name) else 0
    spoken, wanted = _latin(word.text), _latin(name)
    if spoken == wanted:
        # Without a title, "klein" or "braun" is more likely an adjective than a surname.
        return 100 if titled or word.text[0].isupper() else 0
    if len(wanted) < 4 or not (titled or word.text[0].isupper()):
        return 0
    score = fuzz.ratio(spoken, wanted)
    return score if score >= (65 if titled else 88) else 0


def _find(note: str, people: Sequence[Person]) -> list[tuple[int, int, set[UUID]]]:
    """Spans that name someone, with everyone they could mean."""
    words = [_Word(m.group(), m.start(), m.end()) for m in _WORD.finditer(note)]
    found: list[tuple[int, int, set[UUID]]] = []
    for i, word in enumerate(words):
        if word.is_title:
            continue
        before = i > 0 and words[i - 1].is_title and not words[i - 1].is_title_after
        after = i + 1 < len(words) and words[i + 1].is_title_after
        if len(word.text) == 1 and before and word.text.isupper():
            who = {p.id for p in people if p.last_name[:1].upper() == word.text}
        else:
            scores = {
                p.id: max(
                    _similarity(word, part, before or after)
                    for name in (p.last_name, p.first_name)
                    for part in _WORD.findall(name)
                )
                for p in people
            }
            best = max(scores.values(), default=0)
            who = {person for person, score in scores.items() if score == best > 0}
        if who:
            start = words[i - 1].start if before else word.start
            end = words[i + 1].end if after else word.end
            found.append((start, end, who))
    return found


def mentioned(note: str, people: Sequence[Person]) -> list[UUID]:
    """Residents the note may be about, most likely first.

    If a full name narrows an ambiguous surname down to one person, only that
    person is returned.
    """
    votes: dict[UUID, int] = {}
    for _, _, who in _find(note, people):
        for person in who:
            votes[person] = votes.get(person, 0) + 1
    if not votes:
        return []
    best = max(votes.values())
    return [person for person, count in votes.items() if count == best]


def conflicting_title(note: str, salutation: str) -> str | None:
    """A "Mr" or "Mrs" in the note that does not fit the selected resident.

    Catches mix-ups even when speech recognition garbled the name beyond recognition.
    """
    spoken = []
    for match in _WORD.finditer(note):
        word = match.group().casefold()
        if after := _TITLE_AFTER.fullmatch(word):
            spoken.append((match.group(), "Herr" if after[1] == "bey" else "Frau"))
        elif word in _TITLES:
            spoken.append((match.group(), _TITLES[word]))
    if not spoken or any(meaning == salutation for _, meaning in spoken):
        return None
    return spoken[0][0]


def redact(note: str, people: Sequence[Person], selected: UUID) -> str:
    """Replace names by placeholders. Text around them stays untouched."""
    result: list[str] = []
    position = 0
    for start, end, who in _find(note, people):
        placeholder = SELECTED if selected in who else OTHER
        if start < position:
            continue
        gap = note[position:start]
        if result and result[-1] == placeholder and not gap.strip():
            position = end  # first and last name of the same person
            continue
        result += [gap, placeholder]
        position = end
    result.append(note[position:])
    return "".join(result)
