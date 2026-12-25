"""An invented ward with eight weeks of records, for trying the app out.

All people and events are fictitious. The histories are written so that every
detector has something to find, and so that some residents have nothing.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import standards
from app.care.catalogue import RecordFields, clean_fields
from app.config import get_settings
from app.models import CareRecord, Facility, FieldOutcome, Resident, User, Ward
from app.pipeline.llm import EmbeddingModel
from app.security import hash_password

DAYS = 56
PASSWORD = "demo-pflege-2026"

STANDARDS = {
    "Wunddokumentation": """Bei jedem Verbandwechsel werden dokumentiert: Körperstelle mit Seite, Länge und Breite in cm, Rötung der Wundumgebung, Menge und Aussehen des Exsudats, Geruch sowie Schmerz auf der numerischen Rating-Skala (NRS 0 bis 10).

Formulierung: „Verbandwechsel Unterschenkel links, Wunde gereinigt, 3,0 x 2,0 cm, Wundumgebung leicht gerötet, wenig Exsudat, kein Geruch, Schmerz NRS 2/10.“ Bewertungen wie „Wunde sieht gut aus“ werden nicht verwendet.

Bei zunehmender Rötung, Größe, Exsudatmenge oder neuem Geruch wird die Wundexpertin informiert.""",
    "Sturzereignis": """Jeder Sturz wird sofort dokumentiert: Zeitpunkt, Ort, Hergang, ob der Sturz beobachtet wurde, Verletzungen, Vitalzeichen und die ersten Maßnahmen.

Der Hausarzt und die Angehörigen werden informiert. Zeitpunkt und Name der informierten Person werden festgehalten.

Formulierung: „Bewohner wurde um 7:20 Uhr im Badezimmer auf dem Boden sitzend vorgefunden. Gibt an, ausgerutscht zu sein.“ Nicht beobachtete Stürze werden als „vorgefunden“ beschrieben, nicht als „gestürzt“.""",
    "Ernährung und Flüssigkeit": """Zu jeder Mahlzeit wird der gegessene Anteil dokumentiert: nichts, ein Viertel, die Hälfte, drei Viertel oder alles. Die Trinkmenge wird in ml angegeben, Ziel sind mindestens 1.300 ml am Tag.

Das Gewicht wird monatlich gemessen, bei Mangelernährung wöchentlich. Husten, Würgen oder eine belegte Stimme beim Essen werden als Hinweis auf eine Schluckstörung dokumentiert.""",
    "Berichteblatt": """Der Pflegebericht beschreibt nur Beobachtungen, keine Deutungen. Zitate der Bewohnerin oder des Bewohners stehen in Anführungszeichen. Namen anderer Personen werden nicht genannt.

Statt „aggressiv“ wird das Verhalten beschrieben, zum Beispiel „schlug bei der Morgenpflege nach der Pflegekraft“. Statt „verwirrt“ wird beschrieben, woran sich das zeigt, zum Beispiel „fand das eigene Zimmer nicht“.""",
    "Medikamentengabe": """Dokumentiert werden Präparat, Dosis und Uhrzeit sowie ob das Medikament eingenommen wurde. Lehnt jemand ein Medikament ab, wird das mit dem genannten Grund festgehalten und der Arzt informiert.""",
}


@dataclass(frozen=True)
class Person:
    room: str
    salutation: str
    first_name: str
    last_name: str
    birth_date: str
    systolic: int
    weight: float


PEOPLE = (
    Person("101", "Frau", "Hannelore", "Weber", "1938-04-12", 134, 63.0),
    Person("102", "Herr", "Karl", "Schmidt", "1935-11-03", 142, 78.5),
    Person("103", "Frau", "Emine", "Yıldız", "1941-02-27", 128, 61.0),
    Person("104", "Herr", "Jan", "Kowalski", "1940-08-19", 131, 82.0),
    Person("105", "Frau", "Ingrid", "Peters", "1932-06-30", 138, 57.0),
    Person("106", "Herr", "Van Minh", "Nguyen", "1944-01-15", 126, 64.0),
    Person("107", "Frau", "Gisela", "Hoffmann", "1937-09-08", 148, 71.0),
    Person("108", "Herr", "Dieter", "Becker", "1939-12-21", 136, 85.0),
)
NURSES = (
    ("ayse", "Ayşe K.", "tr"),
    ("maria", "Maria S.", "tl"),
    ("omar", "Omar H.", "ar"),
    ("pflege", "Anna L.", "de"),
)

Event = tuple[float, str, RecordFields]  # days ago, report, fields


def _comma(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def _routine(person: Person, rng: random.Random) -> Iterator[Event]:
    """Ordinary days: vital signs, meals, drinks, care, a monthly weight."""
    noun = "Bewohnerin" if person.salutation == "Frau" else "Bewohner"
    frail = person.last_name == "Yıldız"
    for day in range(DAYS, 0, -1):
        if day % 3 == 0:
            vital = {
                "rr_sys": round(rng.gauss(person.systolic, 5)),
                "rr_dia": round(rng.gauss(person.systolic * 0.58, 3)),
                "puls": round(rng.gauss(72, 4)),
                "temperatur": round(rng.gauss(36.6, 0.2), 1),
            }
            yield (
                day - 0.33,
                f"RR {vital['rr_sys']}/{vital['rr_dia']} mmHg, Puls {vital['puls']}/min, Temperatur {_comma(vital['temperatur'])} °C.",
                {"vital": vital},
            )
        for hour, meal in ((8, "Frühstück"), (12.5, "Mittagessen"), (18, "Abendessen")):
            if day > 6 and rng.random() < 0.75:
                continue  # older routine entries are thinned out
            declining = frail and day <= 6
            portion = rng.choice(
                ["nichts", "ein Viertel", "ein Viertel", "die Hälfte"]
                if declining
                else ["die Hälfte", "drei Viertel", "alles", "alles"]
            )
            drink = rng.choice([150, 200, 200, 250] if declining else [400, 450, 500, 550])
            eaten = {"nichts": "nichts gegessen", "alles": "vollständig gegessen"}.get(
                portion, f"{portion.removeprefix('die ').removeprefix('ein ')} gegessen"
            )
            yield (
                day - hour / 24,
                f"{meal}: {eaten}, {drink} ml getrunken.",
                {"ernaehrung": {"mahlzeit": meal, "anteil": portion, "trinkmenge_ml": drink}},
            )
        if day % 7 == 2:
            yield (
                day - 0.36,
                f"{noun} bei der Körperpflege am Waschbecken unterstützt. Haut intakt.",
                {
                    "koerperpflege": {
                        "massnahme": "Unterstützung am Waschbecken",
                        "hilfebedarf": "Teilhilfe",
                        "haut": "intakt",
                    }
                },
            )
    losing = (
        [person.weight, person.weight * 0.985, person.weight * 0.935]
        if frail
        else [person.weight, person.weight + 0.3, person.weight - 0.2]
    )
    for day, weight in zip((50, 29, 3), losing, strict=True):
        yield day - 0.3, f"Gewicht {_comma(weight)} kg.", {"vital": {"gewicht": round(weight, 1)}}


def _story(person: Person) -> Iterator[Event]:
    if person.last_name == "Weber":
        course = [
            (20, 3.4, 2.4, "leicht", "wenig", 2),
            (16, 3.2, 2.2, "leicht", "wenig", 2),
            (12, 3.0, 2.0, "leicht", "wenig", 2),
            (8, 3.1, 2.1, "leicht", "wenig", 2),
            (4, 3.4, 2.4, "mäßig", "mäßig", 3),
            (1, 3.8, 2.6, "mäßig", "mäßig", 5),
        ]
        for day, length, width, redness, exudate, pain in course:
            yield (
                day - 0.4,
                f"Verbandwechsel Unterschenkel links, Wunde gereinigt, {_comma(length)} x {_comma(width)} cm, Wundumgebung {redness} gerötet, Exsudat {exudate}, kein Geruch. Schmerz NRS {pain}/10.",
                {
                    "wunde": {"lokalisation": "Unterschenkel", "seite": "links", "massnahme": "Wunde gereinigt, Verbandwechsel",
                              "laenge_cm": length, "breite_cm": width, "roetung": redness, "exsudat": exudate, "geruch": "nein"},
                    "schmerz": {"nrs": pain, "ort": "linker Unterschenkel"},
                },
            )  # fmt: skip
    elif person.last_name == "Schmidt":
        yield (
            41.7,
            "Bewohner im Flur gestolpert und auf das rechte Knie gefallen. Schürfwunde versorgt. Arzt und Tochter informiert.",
            {"sturz": {"ort": "Flur", "hergang": "gestolpert, auf das rechte Knie gefallen", "verletzung": "Schürfwunde am rechten Knie", "beobachtet": "ja", "arzt_informiert": "ja", "angehoerige_informiert": "ja"}},
        )  # fmt: skip
        for day in (9, 5, 2):
            yield (
                day - 0.4,
                "Bewohner geht mit Rollator zum Speisesaal, Gang unsicher. Klagt beim Aufstehen über Schwindel. Teilhilfe beim Transfer.",
                {
                    "mobilitaet": {
                        "hilfebedarf": "Teilhilfe",
                        "gang": "unsicher",
                        "hilfsmittel": "Rollator",
                        "schwindel": "ja",
                    }
                },
            )
    elif person.last_name == "Kowalski":
        yield 0.35, "RR 184/102 mmHg, Puls 94/min. Bewohner klagt über Kopfschmerzen, NRS 4/10.", {
            "vital": {"rr_sys": 184, "rr_dia": 102, "puls": 94}, "schmerz": {"nrs": 4, "ort": "Kopf"},
        }  # fmt: skip
    elif person.last_name == "Peters":
        for day in (11, 4):
            yield (
                day - 0.05,
                "Bewohnerin war nachts unruhig, lief im Flur umher und fand ihr Zimmer nicht. In das Zimmer zurückbegleitet, danach ruhig geschlafen.",
                {
                    "befinden": {
                        "orientierung": "zeitweise desorientiert",
                        "unruhe": "ja",
                        "schlaf": "nachts wach, danach ruhig geschlafen",
                    }
                },
            )
    elif person.last_name == "Hoffmann":
        yield (
            2.4,
            "Bewohnerin lehnt Ramipril 5 mg ab, Grund: Übelkeit am Vortag. Arzt informiert.",
            {"medikation": {"praeparat": "Ramipril", "dosis": "5 mg", "status": "abgelehnt"}},
        )
    elif person.last_name == "Nguyen":
        yield (
            1.6,
            "Bewohner nahm an der Singrunde teil, war gut gelaunt und unterhielt sich angeregt.",
            {"befinden": {"orientierung": "orientiert", "stimmung": "gut gelaunt"}},
        )


# How often the demo's nurses corrected a field. Invented, like everything here.
_ERROR_RATES = {"wunde": 0.12, "sturz": 0.15, "vital": 0.03, "ernaehrung": 0.05, "bericht": 0.18}


def _outcomes(fields: RecordFields, rng: random.Random) -> dict[str, str]:
    names = ["bericht", *(f"{s}.{k}" for s, values in fields.items() for k in values)]
    result = {}
    for name in names:
        wrong = rng.random() < _ERROR_RATES.get(name.split(".")[0], 0.07)
        result[name] = (
            rng.choice(["changed", "changed", "added"] if name != "bericht" else ["changed"])
            if wrong
            else "accepted"
        )
    return result


def seed(db: Session, embeddings: EmbeddingModel, today: date | None = None) -> list[Resident]:
    if db.scalar(select(Facility.id).limit(1)):
        raise SystemExit(
            "Die Datenbank enthält schon eine Einrichtung; Demodaten werden nur in eine leere geladen."
        )
    rng = random.Random(7)
    zone = ZoneInfo(get_settings().timezone)
    midnight = datetime.combine((today or datetime.now(zone).date()) + timedelta(days=1), time(), zone)
    now = datetime.now(UTC)

    facility = Facility(id=uuid4(), name="Haus Niederrhein", is_demo=True, risk_module_enabled=True)
    ward = Ward(id=uuid4(), facility_id=facility.id, name="Wohnbereich 1")
    db.add(facility)
    db.flush()
    db.add(ward)
    db.flush()
    password_hash = hash_password(PASSWORD)
    nurses = [
        User(
            id=uuid4(),
            ward_id=ward.id,
            username=u,
            display_name=n,
            password_hash=password_hash,
            role="nurse",
            language=lang,
        )
        for u, n, lang in NURSES
    ]
    db.add_all(nurses)
    db.add(
        User(
            ward_id=ward.id,
            username="leitung",
            display_name="Sabine R.",
            password_hash=password_hash,
            role="manager",
        )
    )
    db.flush()

    residents = []
    pending: list[tuple[CareRecord, dict[str, str]]] = []
    for person in PEOPLE:
        resident = Resident(
            id=uuid4(), ward_id=ward.id, room=person.room, salutation=person.salutation,
            first_name=person.first_name, last_name=person.last_name, birth_date=person.birth_date,
        )  # fmt: skip
        db.add(resident)
        residents.append(resident)
        for days_ago, report, raw in [*_routine(person, rng), *_story(person)]:
            at = midnight - timedelta(days=days_ago)
            if at > now:
                at -= timedelta(days=1)
            fields = clean_fields(raw)
            nurse = rng.choice(nurses)
            record_id = uuid4()
            record = CareRecord(
                id=record_id, resident_id=resident.id, ward_id=ward.id, author_id=nurse.id, root_id=record_id,
                occurred_at=at, confirmed_at=at + timedelta(minutes=3), language=nurse.language,
                note=f"(Demo) {report}", narrative=report, fields=fields, spoken=True,
                dictation_seconds=round(rng.uniform(6, 22), 1), waiting_seconds=round(rng.uniform(4, 9), 1),
                review_seconds=round(rng.uniform(5, 25), 1),
            )  # fmt: skip
            pending.append((record, _outcomes(fields, rng)))
    db.flush()
    texts = [record.narrative for record, _ in pending]
    vectors: list[Any] = []
    for start in range(0, len(texts), 32):
        vectors += embeddings.embed_documents(texts[start : start + 32])
    for (record, _), vector in zip(pending, vectors, strict=True):
        record.embedding = vector
    db.add_all(record for record, _ in pending)
    db.flush()
    db.add_all(
        FieldOutcome(record_id=r.id, field=f, outcome=o)
        for r, outcomes in pending
        for f, o in outcomes.items()
    )
    for title, text in STANDARDS.items():
        standards.add(db, facility.id, title, text, embeddings)
    db.commit()
    return residents
