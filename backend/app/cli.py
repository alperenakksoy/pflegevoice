"""Administration: python -m app.cli <command>"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo, records
from app.db import new_session
from app.deps import get_embeddings
from app.models import CareRecord, Facility, Resident, User, Ward
from app.pipeline.llm import ModelUnavailable
from app.risk import engine, falls
from app.security import hash_password

# With fewer observed falls than this, the published weights are the better model.
MIN_FALLS_FOR_TRAINING = 30


def seed_demo(_: argparse.Namespace) -> None:
    with new_session() as db:
        for resident in demo.seed(db, get_embeddings()):
            engine.evaluate(db, resident)
    users = ", ".join(username for username, _, _ in demo.NURSES)
    print(f"Demo geladen. Pflege: {users}. Leitung: leitung. Passwort für alle: {demo.PASSWORD}")


def add_facility(args: argparse.Namespace) -> None:
    with new_session() as db:
        facility = Facility(name=args.name)
        db.add(facility)
        db.flush()
        db.add_all(Ward(facility_id=facility.id, name=name) for name in args.ward)
        db.commit()
    print("Angelegt. Das Risikomodul ist aus, bis die rechtliche Prüfung vorliegt (risk-module on).")


def _ward(db: Session, facility: str, name: str) -> Ward:
    ward = db.scalar(select(Ward).join(Facility).where(Facility.name == facility, Ward.name == name))
    if ward is None:
        raise SystemExit(f"Wohnbereich „{name}“ in „{facility}“ nicht gefunden")
    return ward


def add_user(args: argparse.Namespace) -> None:
    password = getpass.getpass("Passwort (mindestens 12 Zeichen): ")
    if len(password) < 12:
        raise SystemExit("Das Passwort ist zu kurz")
    with new_session() as db:
        ward = _ward(db, args.facility, args.ward)
        db.add(
            User(
                ward_id=ward.id,
                username=args.username.strip().lower(),
                display_name=args.name,
                password_hash=hash_password(password),
                role=args.role,
                language=args.language,
            )
        )
        db.commit()


def add_resident(args: argparse.Namespace) -> None:
    with new_session() as db:
        ward = _ward(db, args.facility, args.ward)
        db.add(
            Resident(
                ward_id=ward.id,
                room=args.room,
                salutation=args.salutation,
                first_name=args.first_name,
                last_name=args.last_name,
                birth_date=args.birth_date.isoformat(),
            )
        )
        db.commit()


def risk_module(args: argparse.Namespace) -> None:
    with new_session() as db:
        facility = db.scalar(select(Facility).where(Facility.name == args.facility))
        if facility is None:
            raise SystemExit("Einrichtung nicht gefunden")
        facility.risk_module_enabled = args.state == "on"
        db.commit()


def maintain(_: argparse.Namespace) -> None:
    """Nightly: index what could not be indexed, and re-evaluate every resident."""
    with new_session() as db:
        missing = db.scalars(
            select(CareRecord).where(CareRecord.embedding.is_(None), CareRecord.is_current)
        ).all()
        try:
            for record in missing:
                records.index_record(record, get_embeddings())
            db.commit()
            print(f"{len(missing)} Einträge nachindexiert")
        except ModelUnavailable as error:
            db.rollback()
            print(f"Indexierung nicht möglich: {error}", file=sys.stderr)
        residents = db.scalars(select(Resident)).all()
        for resident in residents:
            engine.evaluate(db, resident)
        print(f"{len(residents)} Personen neu bewertet")


def train_fall_model(args: argparse.Namespace) -> None:
    """Adapt the published fall model to this installation's own records."""
    now = datetime.now(UTC)
    rows: list[list[float]] = []
    labels: list[int] = []
    with new_session() as db:
        for resident in db.scalars(
            select(Resident).join(Ward).join(Facility).where(Facility.is_demo.is_(False))
        ):
            r, y = falls.training_rows(engine.load_observations(db, resident), now)
            rows += r
            labels += y
    print(f"{len(rows)} Zeiträume von 30 Tagen, davon {sum(labels)} mit Sturz")
    if sum(labels) < MIN_FALLS_FOR_TRAINING:
        raise SystemExit(
            f"Zu wenige Stürze (mindestens {MIN_FALLS_FOR_TRAINING}). Die Gewichte aus der Literatur bleiben."
        )
    model = falls.fit(np.array(rows), np.array(labels, dtype=float), f"pilot-{now:%Y-%m-%d}")
    published = falls.published_model()
    print(f"{'Faktor':32} {'Literatur':>10} {'angepasst':>10}   (Odds Ratio)")
    for factor in falls.FACTORS:
        before, after = np.exp(published.weights[factor.key]), np.exp(model.weights[factor.key])
        print(f"{factor.label:32} {before:10.2f} {after:10.2f}")
    args.output.write_text(
        json.dumps(
            {"version": model.version, "intercept": model.intercept, "weights": model.weights}, indent=2
        )
    )
    print(
        f"Gespeichert in {args.output}. Aktiv wird das Modell erst mit PV_FALL_MODEL_PATH, nach fachlicher Prüfung."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    commands.add_parser("seed-demo", help="load an invented ward into an empty database").set_defaults(
        run=seed_demo
    )

    facility = commands.add_parser("add-facility")
    facility.add_argument("name")
    facility.add_argument("--ward", action="append", required=True)
    facility.set_defaults(run=add_facility)

    user = commands.add_parser("add-user", help="asks for the password")
    user.add_argument("username")
    user.add_argument("--name", required=True)
    user.add_argument("--facility", required=True)
    user.add_argument("--ward", required=True)
    user.add_argument("--role", choices=["nurse", "manager"], default="nurse")
    user.add_argument("--language", choices=["de", "en", "tr", "ar", "tl"], default="de")
    user.set_defaults(run=add_user)

    resident = commands.add_parser("add-resident")
    for name in ("facility", "ward", "room", "first-name", "last-name"):
        resident.add_argument(f"--{name}", required=True)
    resident.add_argument("--salutation", choices=["Frau", "Herr"], required=True)
    resident.add_argument(
        "--birth-date", type=lambda s: datetime.strptime(s, "%Y-%m-%d").date(), required=True
    )
    resident.set_defaults(run=add_resident)

    risk = commands.add_parser("risk-module", help="switch risk alerts on or off for a facility")
    risk.add_argument("facility")
    risk.add_argument("state", choices=["on", "off"])
    risk.set_defaults(run=risk_module)

    commands.add_parser("maintain", help="run once a night").set_defaults(run=maintain)

    train = commands.add_parser("train-fall-model")
    train.add_argument("--output", type=Path, default=Path("fall_model.json"))
    train.set_defaults(run=train_fall_model)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
