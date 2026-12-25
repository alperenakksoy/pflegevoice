from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from app import records
from app.config import get_settings, local_today
from app.db import new_session
from app.main import app
from app.models import AuditEvent, CareRecord, Facility, LoginSession, User

NOTE = "Mrs. Weber, wound on left leg cleaned, slight redness, pain 3 out of 10"
WOUND = {
    "bericht": "Wunde am linken Bein gereinigt, leichte Rötung. Schmerz NRS 3/10.",
    "wunde": {"lokalisation": "Bein", "seite": "links", "massnahme": "gereinigt", "roetung": "leicht"},
    "schmerz": {"nrs": 3},
}


def count(model):
    with new_session() as db:
        return db.scalar(select(func.count()).select_from(model))


# --- The core promise: nothing is stored before a nurse confirms -------------------


def test_from_dictation_to_record(world):
    nurse = world.sign_in()
    heard = nurse.post("/api/dictations", files={"audio": ("a.webm", b"x")}, data={"language": "en"}).json()
    assert heard["mentioned"] == [str(world.weber.id)]

    draft = world.draft(nurse, NOTE, language="en", **WOUND)
    assert count(CareRecord) == 0
    assert not [h for h in draft["hints"] if h["code"] != "not_mentioned"]

    saved = world.confirm(nurse, draft)
    assert saved.status_code == 201
    listed = nurse.get(f"/api/residents/{world.weber.id}/records").json()
    assert [r["id"] for r in listed] == [saved.json()["id"]]
    assert listed[0]["note"] == NOTE
    assert listed[0]["fields"]["schmerz"] == {"nrs": 3}


def test_confirming_twice_creates_one_record(world):
    nurse = world.sign_in()
    draft = world.draft(nurse, NOTE, **WOUND)
    first, second = world.confirm(nurse, draft), world.confirm(nurse, draft)
    assert first.json()["id"] == second.json()["id"]
    assert count(CareRecord) == 1


def test_a_draft_belongs_to_the_nurse_who_made_it(world):
    draft = world.draft(world.sign_in(), NOTE, **WOUND)
    assert world.confirm(world.sign_in("colleague"), draft).status_code == 403


def test_a_forged_or_expired_draft_is_refused(world, monkeypatch):
    nurse = world.sign_in()
    draft = world.draft(nurse, NOTE, **WOUND)
    assert world.confirm(nurse, {**draft, "token": draft["token"][:-6] + "AAAAAA"}).status_code == 410
    monkeypatch.setattr(get_settings(), "draft_minutes", -1)
    assert world.confirm(nurse, draft).status_code == 410
    assert count(CareRecord) == 0


def test_invalid_content_is_refused(world):
    nurse = world.sign_in()
    draft = world.draft(nurse, NOTE, **WOUND)
    assert world.confirm(nurse, draft, fields={"wunde": {"seite": "oben"}}).status_code == 422
    assert world.confirm(nurse, draft, narrative="   ").status_code == 422
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert world.confirm(nurse, draft, occurred_at=tomorrow).status_code == 422


# --- What the model may see, and what it may claim ----------------------------------


def test_names_do_not_reach_the_language_model(world):
    nurse = world.sign_in()
    world.draft(nurse, "Frau Weber wurde von Herrn Schmidt gestoßen")
    prompt = world.llm.seen[-1][-1]["content"]
    assert "Weber" not in prompt and "Schmidt" not in prompt
    assert "[BEWOHNER] wurde von [ANDERE PERSON] gestoßen" in prompt


def test_unsupported_statements_do_not_reach_the_nurse(world):
    draft = world.draft(
        world.sign_in(),
        "im Bad gestürzt",
        bericht="Bewohnerin im Bad gestürzt.",
        sturz={"ort": "Bad", "angehoerige_informiert": "nein"},
    )
    assert draft["fields"] == {"sturz": {"ort": "Bad"}}
    assert {"code": "not_mentioned", "field": "sturz.angehoerige_informiert", "value": None} in draft["hints"]


def test_note_about_another_resident_is_pointed_out(world):
    nurse = world.sign_in()
    assert world.draft(nurse, "Herr Schmidt hat gut gegessen")["other_resident"] == str(world.schmidt.id)
    assert world.draft(nurse, "Frau Weber hat gut gegessen")["other_resident"] is None


def test_garbled_name_with_the_wrong_title_is_pointed_out(world):
    nurse = world.sign_in()
    codes = [h["code"] for h in world.draft(nurse, "Herr Xqzt ist gestürzt")["hints"]]
    assert codes == ["title_mismatch"]
    assert world.draft(nurse, "Herr Xqzt ist gestürzt", resident=world.schmidt)["hints"] == []


def test_facility_standards_are_given_to_the_model(world):
    manager = world.sign_in("manager")
    passage = "Bei Wunde immer Länge und Breite in cm dokumentieren."
    assert manager.put("/api/standards", json={"title": "Wunden", "text": passage}).json() == {"passages": 1}
    draft = world.draft(world.sign_in(), "Wunde: Länge und Breite in cm dokumentieren")
    assert draft["standards"] == ["Wunden"]
    assert passage in world.llm.seen[-1][-1]["content"]


def test_unrelated_standards_stay_out_of_the_prompt(world):
    text = "Bei Wunde immer Länge und Breite in cm dokumentieren."
    world.sign_in("manager").put("/api/standards", json={"title": "Wunden", "text": text})
    assert world.draft(world.sign_in(), "slept well, cheerful")["standards"] == []
    assert text not in world.llm.seen[-1][-1]["content"]


def test_the_model_learns_which_language_a_typed_note_is_probably_in(world):
    nurse = world.sign_in()
    with new_session() as db:
        db.execute(update(User).values(language="tl"))
        db.commit()
    world.draft(nurse, "Nahihilo siya.", language="")
    assert "Sprache: vermutlich Tagalog" in world.llm.seen[-1][-1]["content"]


def test_typed_blood_pressure_with_a_point_is_understood(world):
    world.draft(world.sign_in(), "presyon na 152.88 at pulso 96", language="tl")
    assert "152/88" in world.llm.seen[-1][-1]["content"]


REPORT = "Wunde am linken Bein, leichte Rötung. Schmerz NRS 3/10."


def revision(world, answer, before, after, changed):
    world.llm.text = answer
    body = {"narrative": REPORT, "before": before, "after": after, "changed": changed}
    return world.sign_in().post("/api/report-revisions", json=body)


def test_report_follows_a_corrected_value(world):
    change = {"wunde": {"roetung": "leicht"}}, {"wunde": {"roetung": "stark"}}, ["wunde.roetung"]
    expected = REPORT.replace("leichte", "starke")
    assert revision(world, expected, *change).json() == {"narrative": expected}
    assert "Rötung: bisher „leicht“, jetzt „stark“" in world.llm.seen[-1][-1]["content"]
    assert count(CareRecord) == 0


@pytest.mark.parametrize(
    ("answer", "before", "after", "path"),
    [
        (
            REPORT,
            {"wunde": {"roetung": "leicht"}},
            {"wunde": {"roetung": "stark"}},
            "wunde.roetung",
        ),  # nothing done
        (
            REPORT + " Puls 80.",
            {"wunde": {"roetung": "leicht"}},
            {"wunde": {"roetung": "stark"}},
            "wunde.roetung",
        ),
        ("Schmerz NRS 4/10.", {"schmerz": {"nrs": 3}}, {"schmerz": {"nrs": 5}}, "schmerz.nrs"),
        ("Wunde am Bein, keine Rötung.", {"wunde": {"roetung": "leicht"}}, {}, "wunde.roetung"),
        (
            "Wunde am linken Bein.",
            {"wunde": {"seite": "links"}},
            {"wunde": {"seite": "rechts"}},
            "wunde.seite",
        ),
    ],
)
def test_a_wrong_revision_never_reaches_the_nurse(world, answer, before, after, path):
    response = revision(world, answer, before, after, [path])
    assert (response.status_code, response.json()["detail"]) == (503, "report_not_adapted")


def test_revision_rejects_changes_that_are_none(world):
    same = {"wunde": {"roetung": "leicht"}}
    assert revision(world, "x", same, same, ["wunde.roetung"]).status_code == 422
    assert revision(world, "x", same, same, ["wunde.unbekannt"]).status_code == 422
    assert revision(world, "x", same, same, ["nonsense"]).status_code == 422


def test_drafting_works_without_the_search_index_but_not_without_the_model(world):
    nurse = world.sign_in()
    world.embeddings.down = True
    assert world.draft(nurse)["standards"] == []
    world.llm.answer = None
    response = nurse.post(
        "/api/drafts", json={"resident_id": str(world.weber.id), "note": "x y", "language": "de"}
    )
    assert (response.status_code, response.json()["detail"]) == (503, "language_model_unavailable")


# --- Records are final -----------------------------------------------------------------


def test_correction_adds_a_version_and_keeps_the_old_one(world):
    nurse = world.sign_in()
    record = world.confirm(nurse, world.draft(nurse, NOTE, **WOUND)).json()
    body = {
        "narrative": "Wunde am rechten Bein gereinigt.",
        "fields": {"wunde": {"lokalisation": "Bein", "seite": "rechts"}},
        "occurred_at": record["occurred_at"],
        "reason": "Seite verwechselt",
    }
    new = world.sign_in("colleague").post(f"/api/records/{record['id']}/amendments", json=body)
    assert new.status_code == 201
    versions = nurse.get(f"/api/records/{record['id']}/versions").json()
    assert [(v["version"], v["fields"]["wunde"]["seite"]) for v in versions] == [(2, "rechts"), (1, "links")]
    assert len(nurse.get(f"/api/residents/{world.weber.id}/records").json()) == 1
    # Correcting an outdated version would silently lose the newer one.
    assert nurse.post(f"/api/records/{record['id']}/amendments", json=body).status_code == 409


def test_database_refuses_to_change_a_confirmed_record(world):
    nurse = world.sign_in()
    world.confirm(nurse, world.draft(nurse, NOTE, **WOUND))
    with new_session() as db, pytest.raises(DBAPIError, match="cannot be changed"):
        db.execute(text("UPDATE care_records SET occurred_at = now()"))


def test_health_data_is_encrypted_in_the_database(world):
    nurse = world.sign_in()
    world.confirm(nurse, world.draft(nurse, NOTE, **WOUND))
    with new_session() as db:
        row = db.execute(
            text(
                "SELECT care_records::text, (SELECT string_agg(residents::text, '') FROM residents) FROM care_records"
            )
        ).one()
        raw = bytes.fromhex(
            db.execute(
                text("SELECT encode(narrative || note || fields, 'hex') FROM care_records")
            ).scalar_one()
        )
    assert "Weber" not in row[0] + row[1]
    assert b"Wunde" not in raw


# --- Who may see what -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/residents"),
        ("get", "/api/alerts"),
        ("post", "/api/search"),
        ("get", "/api/reports/pilot"),
        ("get", "/api/catalogue"),
    ],
)
def test_signing_in_is_required(world, method, path):
    assert getattr(TestClient(app), method)(path).status_code == 401


def test_other_wards_are_invisible(world):
    nurse = world.sign_in()
    record = world.confirm(nurse, world.draft(nurse, NOTE, **WOUND)).json()
    stranger = world.sign_in("stranger")
    assert stranger.get("/api/residents").json() == []
    assert stranger.get(f"/api/residents/{world.weber.id}/records").status_code == 404
    assert stranger.get(f"/api/residents/{world.weber.id}/trends").status_code == 404
    assert stranger.get(f"/api/records/{record['id']}/versions").status_code == 404
    assert stranger.post("/api/search", json={"query": "Wunde"}).json() == []


def test_nurses_cannot_use_the_managers_functions(world):
    nurse = world.sign_in()
    assert nurse.get("/api/alerts").status_code == 403
    assert nurse.get("/api/reports/pilot").status_code == 403
    assert nurse.put("/api/standards", json={"title": "abc", "text": "x" * 30}).status_code == 403


def test_account_is_locked_after_repeated_failures(world):
    client = TestClient(app)
    codes = [
        client.post("/api/auth/login", json={"username": "nurse", "password": "wrong"}).status_code
        for _ in range(6)
    ]
    assert codes == [401] * 5 + [429]
    with new_session() as db:
        db.scalar(select(User).where(User.username == "nurse")).locked_until = datetime.now(UTC) - timedelta(
            seconds=1
        )
        db.commit()
    world.sign_in()


def test_session_ends_on_logout_and_when_idle(world):
    nurse = world.sign_in()
    cookie = nurse.cookies["pv_session"]
    nurse.post("/api/auth/logout")
    nurse.cookies.set("pv_session", cookie)
    assert nurse.get("/api/auth/me").status_code == 401

    nurse = world.sign_in()
    with new_session() as db:
        db.scalar(select(LoginSession)).last_seen_at = datetime.now(UTC) - timedelta(hours=2)
        db.commit()
    assert nurse.get("/api/auth/me").status_code == 401


def test_access_is_logged_without_health_data(world):
    nurse = world.sign_in()
    nurse.get(f"/api/residents/{world.weber.id}/records")
    with new_session() as db:
        events = db.scalars(select(AuditEvent)).all()
    assert [(e.action, e.subject_id) for e in events] == [("login", None), ("records_viewed", world.weber.id)]


def test_validation_errors_do_not_repeat_the_input(world):
    response = world.sign_in().post("/api/drafts", json={"resident_id": "x", "note": "geheime Notiz"})
    assert response.status_code == 422
    assert "geheim" not in response.text


# --- Search ------------------------------------------------------------------------------


def test_search_ranks_by_meaning_and_a_name_narrows_it(world):
    nurse = world.sign_in()
    world.confirm(nurse, world.draft(nurse, "a b", bericht="Wunde gereinigt."))
    world.confirm(nurse, world.draft(nurse, "a b", bericht="Mittagessen gegessen."))
    world.confirm(nurse, world.draft(nurse, "a b", resident=world.schmidt, bericht="Wunde verbunden."))
    hits = nurse.post("/api/search", json={"query": "Wunde gereinigt"}).json()
    assert hits[0]["narrative"] == "Wunde gereinigt."
    hits = nurse.post("/api/search", json={"query": "Wunde Herr Schmidt"}).json()
    assert {h["resident"]["last_name"] for h in hits} == {"Schmidt"}


def test_a_record_is_saved_even_if_indexing_fails_and_indexed_later(world):
    nurse = world.sign_in()
    draft = world.draft(nurse, NOTE, **WOUND)
    world.embeddings.down = True
    assert world.confirm(nurse, draft).status_code == 201
    world.embeddings.down = False
    assert nurse.post("/api/search", json={"query": "Wunde"}).json() == []
    with new_session() as db:
        records.index_record(db.scalar(select(CareRecord)), world.embeddings)
        db.commit()
    assert len(nurse.post("/api/search", json={"query": "Wunde"}).json()) == 1


# --- Alerts --------------------------------------------------------------------------------


def fever(world, nurse, degrees, days_ago):
    draft = world.draft(
        nurse, f"Temperatur {degrees}", bericht=f"Temperatur {degrees} °C.", vital={"temperatur": degrees}
    )
    assert world.confirm(nurse, draft, days_ago=days_ago).status_code == 201


def test_alert_life_cycle(world):
    nurse, manager = world.sign_in(), world.sign_in("manager")
    fever(world, nurse, 39.4, 0.5)
    (alert,) = manager.get("/api/alerts").json()
    assert alert["severity"] == 3
    assert len(manager.get(f"/api/alerts/{alert['id']}/records").json()) == 1

    # A normal value later does not make an unseen alert vanish.
    fever(world, nurse, 36.8, 0.3)
    (still,) = manager.get("/api/alerts").json()
    assert (still["id"], still["still_present"]) == (alert["id"], False)

    assert (
        manager.post(f"/api/alerts/{alert['id']}/response", json={"response": "Arzt informiert"}).status_code
        == 200
    )
    assert (
        manager.post(f"/api/alerts/{alert['id']}/response", json={"response": "Nochmal"}).status_code == 409
    )
    assert manager.get("/api/alerts").json() == []
    assert manager.get("/api/alerts?handled=true").json()[0]["acknowledged_by"] == "manager"

    fever(world, nurse, 39.1, 0.1)
    assert len(manager.get("/api/alerts").json()) == 1  # a new episode


def test_a_handled_episode_is_not_raised_again(world):
    nurse, manager = world.sign_in(), world.sign_in("manager")
    fever(world, nurse, 39.4, 0.5)
    (alert,) = manager.get("/api/alerts").json()
    manager.post(f"/api/alerts/{alert['id']}/response", json={"response": "Arzt informiert"})
    world.confirm(nurse, world.draft(nurse, "a b", bericht="Schläft ruhig."))
    assert manager.get("/api/alerts").json() == []


def test_alerts_stay_within_the_ward(world):
    fever(world, world.sign_in(), 39.4, 0.5)
    (alert,) = world.sign_in("manager").get("/api/alerts").json()
    stranger = world.sign_in("stranger")
    assert stranger.get("/api/alerts").json() == []
    assert stranger.get(f"/api/alerts/{alert['id']}/records").status_code == 404
    assert stranger.post(f"/api/alerts/{alert['id']}/response", json={"response": "abc"}).status_code == 404


def test_risk_module_can_be_switched_off(world):
    with new_session() as db:
        db.get(Facility, world.facility.id).risk_module_enabled = False
        db.commit()
    fever(world, world.sign_in(), 39.4, 0.5)
    assert world.sign_in("manager").get("/api/alerts").json() == []
    with new_session() as db:
        assert db.execute(text("SELECT count(*) FROM alerts")).scalar_one() == 0


# --- Pilot report ------------------------------------------------------------------------------


def test_pilot_report_measures_and_does_not_guess(world):
    nurse, manager = world.sign_in(), world.sign_in("manager")
    empty = manager.get("/api/reports/pilot").json()
    assert (
        empty["entries"] == 0 and empty["median_seconds"] is None and empty["saved_minutes_per_shift"] is None
    )

    timing = {"dictation_seconds": 10, "waiting_seconds": 5, "review_seconds": 15}
    world.confirm(nurse, world.draft(nurse, NOTE, **WOUND), **timing)
    draft = world.draft(nurse, NOTE, **WOUND)
    fields = {"wunde": {**draft["fields"]["wunde"], "seite": "rechts", "geruch": "nein"}}
    world.confirm(nurse, draft, fields=fields, **timing)

    report = manager.get("/api/reports/pilot").json()
    assert report["median_seconds"] == 30
    assert report["saved_minutes_per_shift"] is None  # no baseline observed yet
    assert report["cost_per_nurse_month"] is None  # no prices configured
    rates = {c["field"]: c for c in report["corrections"]}
    assert (rates["wunde.seite"]["changed"], rates["wunde.seite"]["rate"]) == (1, 0.5)
    assert rates["schmerz.nrs"]["removed"] == 1
    assert rates["wunde.geruch"]["added"] == 1
    assert rates["bericht"]["rate"] == 0

    body = {"observed_on": local_today().isoformat(), "entries": 10, "minutes": 40}
    assert manager.post("/api/baselines", json=body).status_code == 201
    # 240 s by hand, 30 s measured, two entries in one shift
    assert manager.get("/api/reports/pilot").json()["saved_minutes_per_shift"] == pytest.approx(7)


def test_the_ward_is_already_in_tomorrow(monkeypatch):
    """00:30 in Berlin is still yesterday for a server that runs in UTC."""

    class HalfPastMidnight(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 24, 23, 30, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr("app.config.datetime", HalfPastMidnight)
    assert local_today() == date(2026, 12, 25)


def test_draft_is_put_right_before_the_nurse_sees_it(world):
    """The model called Mrs. Weber "der Bewohner" and left out two values its own report states."""
    report = "Der Bewohner berichtet von Schwindel. Gewicht 68,4 kg."
    draft = world.draft(world.sign_in(), "Frau Weber hat Schwindel, Gewicht 68,4 Kilo", bericht=report)
    assert draft["narrative"] == "Die Bewohnerin berichtet von Schwindel. Gewicht 68,4 kg."
    assert draft["fields"] == {"vital": {"gewicht": 68.4}, "mobilitaet": {"schwindel": "ja"}}
