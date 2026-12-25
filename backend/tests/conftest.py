from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

os.environ["PV_ENCRYPTION_KEYS"] = Fernet.generate_key().decode()
os.environ["PV_DATABASE_URL"] = os.environ.get(
    "PV_TEST_DATABASE_URL", "postgresql+psycopg://pflegevoice:pflegevoice@localhost:5433/pflegevoice_test"
)
os.environ["PV_COOKIE_SECURE"] = "false"

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app import deps
from app.config import get_settings
from app.db import get_engine, new_session
from app.main import app
from app.models import Facility, Resident, User, Ward
from app.pipeline.llm import EMBEDDING_DIMENSIONS, Completion, ModelUnavailable
from app.pipeline.speech import Transcript
from app.security import hash_password

PASSWORD = "a-long-test-password"
_PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def database():
    url = make_url(get_settings().database_url)
    assert url.database and url.database.endswith("_test"), "tests erase their database"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    command.upgrade(Config("alembic.ini"), "head")


class FakeLLM:
    """Returns prepared answers and remembers what it was asked."""

    def __init__(self):
        self.answer: dict | None = {"bericht": "Bericht."}
        self.seen: list[list[dict[str, str]]] = []
        self.text = "Translation."

    def complete(self, messages, max_tokens, schema=None):
        self.seen.append(messages)
        if self.answer is None:
            raise ModelUnavailable("down")
        return Completion(json.dumps(self.answer) if schema else self.text, 100, 50)


class FakeEmbeddings:
    """Texts that share words are close to each other."""

    down = False

    def _vector(self, value):
        if self.down:
            raise ModelUnavailable("down")
        vector = [0.001] * EMBEDDING_DIMENSIONS
        for word in value.casefold().replace(".", " ").replace(",", " ").split():
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBEDDING_DIMENSIONS] += 1
        length = sum(v * v for v in vector) ** 0.5
        return [v / length for v in vector]

    def embed_query(self, value):
        return self._vector(value)

    def embed_documents(self, values):
        return [self._vector(v) for v in values]


class FakeSpeech:
    text = "Mrs. Weber, wound on left leg cleaned"

    def transcribe(self, audio, language):
        return Transcript(self.text, language or "en", 6.0)


class World:
    """Two wards, so that every test can try to reach across."""

    def __init__(self):
        with new_session() as db:
            tables = "facilities, wards, users, residents, care_records, field_outcomes, standards, alerts, baselines, usage, audit_events, login_sessions"
            db.execute(text(f"TRUNCATE {tables} CASCADE"))
            self.facility = Facility(name="Testhaus", risk_module_enabled=True)
            db.add(self.facility)
            db.flush()
            self.ward, self.other_ward = (Ward(facility_id=self.facility.id, name=n) for n in ("A", "B"))
            db.add_all([self.ward, self.other_ward])
            db.flush()
            for username, ward, role in (
                ("nurse", self.ward, "nurse"),
                ("colleague", self.ward, "nurse"),
                ("manager", self.ward, "manager"),
                ("stranger", self.other_ward, "manager"),
            ):
                db.add(
                    User(
                        ward_id=ward.id,
                        username=username,
                        display_name=username,
                        password_hash=_PASSWORD_HASH,
                        role=role,
                    )
                )
            self.weber = self._resident(self.ward, "Frau", "Hannelore", "Weber")
            self.schmidt = self._resident(self.ward, "Herr", "Karl", "Schmidt")
            db.add_all([self.weber, self.schmidt])
            db.commit()
        self.llm, self.embeddings, self.speech = FakeLLM(), FakeEmbeddings(), FakeSpeech()
        app.dependency_overrides = {
            deps.get_llm: lambda: self.llm,
            deps.get_embeddings: lambda: self.embeddings,
            deps.get_speech: lambda: self.speech,
        }

    @staticmethod
    def _resident(ward, salutation, first, last):
        return Resident(
            ward_id=ward.id,
            room="1",
            salutation=salutation,
            first_name=first,
            last_name=last,
            birth_date="1940-01-01",
        )

    def sign_in(self, username="nurse") -> TestClient:
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"username": username, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return client

    def draft(self, client, note="Notiz zum Eintrag", resident=None, language="de", **answer):
        self.llm.answer = {"bericht": "Bericht.", **answer}
        body = {"resident_id": str((resident or self.weber).id), "note": note, "language": language}
        response = client.post("/api/drafts", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    def confirm(self, client, draft, days_ago=0.01, **changes):
        at = datetime.now(UTC) - timedelta(days=days_ago)
        body = {
            "token": draft["token"],
            "narrative": draft["narrative"],
            "fields": draft["fields"],
            "occurred_at": at.isoformat(),
            **changes,
        }
        return client.post("/api/records", json=body)


@pytest.fixture
def world(database):
    yield World()
    app.dependency_overrides = {}


@pytest.fixture(scope="session", autouse=True)
def close_connections():
    yield
    get_engine().dispose()
