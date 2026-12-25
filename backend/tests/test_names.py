from uuid import uuid4

import pytest

from app.pipeline.names import Person, conflicting_title, mentioned, redact

WEBER = Person(uuid4(), "Hannelore", "Weber")
SCHMIDT = Person(uuid4(), "Karl", "Schmidt")
KLEIN = Person(uuid4(), "Ursula", "Klein")
YILDIZ = Person(uuid4(), "Emine", "Yıldız")
WARD = [WEBER, SCHMIDT, KLEIN, YILDIZ]


@pytest.mark.parametrize(
    ("note", "person"),
    [
        ("Frau Weber, Wunde gereinigt", WEBER),
        ("Mrs. W., wound on left leg cleaned", WEBER),
        ("Weber Hanım'ın tansiyonu 152", WEBER),
        ("Öber hanımın tansiyonu 152", WEBER),  # as Whisper really heard it
        ("السيد شميت سقط في الحمام", SCHMIDT),
        ("السيد شميد سقط في الحمام", SCHMIDT),  # as Whisper really heard it
        ("Herr Schmitt hat gut gegessen", SCHMIDT),
        ("Frau Yildiz isst wenig", YILDIZ),
        ("Frau Klein schläft", KLEIN),
    ],
)
def test_finds_the_resident(note, person):
    assert mentioned(note, WARD) == [person.id]


def test_closest_name_wins_over_a_similar_one():
    huber = Person(uuid4(), "Anna", "Huber")
    assert mentioned("Frau Weber schläft", [*WARD, huber]) == [WEBER.id]
    assert mentioned("Frau Hubert schläft", [*WARD, huber]) == [huber.id]


def test_ordinary_words_are_not_names():
    assert mentioned("Wunde klein und trocken, Bewohnerin ruhig", WARD) == []
    assert redact("Wunde klein und trocken", WARD, KLEIN.id) == "Wunde klein und trocken"


def test_ambiguous_surname_returns_both_and_first_name_decides():
    other = Person(uuid4(), "Ingrid", "Weber")
    ward = [*WARD, other]
    assert set(mentioned("Frau Weber schläft", ward)) == {WEBER.id, other.id}
    assert mentioned("Frau Ingrid Weber schläft", ward) == [other.id]


def test_redaction_keeps_the_rest_and_separates_people():
    note = "Frau Hannelore Weber wurde von Herrn Schmidt gestoßen, Puls 96."
    assert redact(note, WARD, WEBER.id) == "[BEWOHNER] wurde von [ANDERE PERSON] gestoßen, Puls 96."


def test_redaction_of_turkish_title_after_the_name():
    assert redact("Weber Hanım'ın nabzı 96", WARD, WEBER.id) == "[BEWOHNER]'ın nabzı 96"


@pytest.mark.parametrize(
    ("note", "salutation", "title"),
    [
        ("السيد شرميت سقط", "Frau", "السيد"),
        ("Herr Xyz ist gestürzt", "Frau", "Herr"),
        ("Bilinmeyen Bey'in nabzı 80", "Frau", "Bey"),
        ("Mrs. Xyz slept well", "Frau", None),
        ("Herr Xyz, Tochter Frau Meier informiert", "Herr", None),
        ("Puls 80", "Herr", None),
    ],
)
def test_title_that_does_not_fit_the_selected_resident(note, salutation, title):
    assert conflicting_title(note, salutation) == title
