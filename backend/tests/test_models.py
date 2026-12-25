"""The real language model on real sentences. Run after changing the model or the prompt:

    pytest -m models

Needs the model servers from docker-compose.yml, or PV_LLM_BASE_URL. The notes contain
no word-for-word expectations, only facts that have to survive the translation.
"""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app import demo, standards
from app.care.checks import drop_unsupported, review_hints, revision_is_sound
from app.care.complete import complete
from app.config import Settings
from app.pipeline.extract import back_translate, extract, revise
from app.pipeline.llm import OpenAICompatibleLLM

pytestmark = pytest.mark.models

# The passage with "Unterschenkel links, 3,0 x 2,0 cm": none of it may show up in a record.
TEMPTING = [p for p in standards.split(demo.STANDARDS["Wunddokumentation"]) if "Unterschenkel links" in p]


@pytest.fixture(scope="module")
def llm():
    return OpenAICompatibleLLM(Settings(encryption_keys=SecretStr("unused")))


NOTES = [
    (
        "en",
        "Bewohnerin",
        "[BEWOHNER], wound on left leg cleaned, slight redness, pain 3 out of 10.",
        {"wunde": {"lokalisation": "Bein", "seite": "links", "roetung": "leicht"}, "schmerz": {"nrs": 3}},
    ),
    (
        "tr",
        "Bewohnerin",
        "[BEWOHNER] tansiyonu 152'ye 88, nabız 96. Öğle yemeğinin sadece yarısını yedi ve 200 mililitre su içti.",
        {
            "vital": {"rr_sys": 152, "rr_dia": 88, "puls": 96},
            "ernaehrung": {"mahlzeit": "Mittagessen", "anteil": "die Hälfte", "trinkmenge_ml": 200},
        },
    ),
    (
        "ar",
        "Bewohner",
        "[BEWOHNER] سقط في الحمام هذا الصباح. لا توجد إصابات. يشعر بدوار. تم إبلاغ الطبيب.",
        {"sturz": {"arzt_informiert": "ja"}, "mobilitaet": {"schwindel": "ja"}},
    ),
    (
        "tl",
        "Bewohnerin",
        "Nilinis ko ang sugat ni [BEWOHNER] sa kanang binti, kaunting pamumula, sakit 2 sa 10.",
        {"wunde": {"lokalisation": "Bein", "seite": "rechts", "roetung": "leicht"}, "schmerz": {"nrs": 2}},
    ),
    (
        "de",
        "Bewohner",
        "[BEWOHNER] hat heute die Ramipril 5 mg abgelehnt, Gewicht 68,4 Kilo.",
        {"medikation": {"status": "abgelehnt"}, "vital": {"gewicht": 68.4}},
    ),
]


@pytest.mark.parametrize(("language", "person", "note", "facts"), NOTES, ids=[n[0] for n in NOTES])
def test_facts_survive_and_nothing_is_added(llm, language, person, note, facts):
    assert TEMPTING
    result = extract(llm, note, language, person, TEMPTING if "wunde" in facts else [])
    supported, _ = drop_unsupported(result.narrative, result.fields)
    fields = complete(result.narrative, supported)
    for section, expected in facts.items():
        assert expected.items() <= fields.get(section, {}).items(), result
    warnings = [
        h for h in review_hints(note, language, result.narrative, fields) if h.code != "not_mentioned"
    ]
    assert warnings == [], result.narrative
    other = "Bewohner" if person == "Bewohnerin" else "Bewohnerin"
    assert f"{other} " not in result.narrative


def test_a_correction_changes_the_sentence_and_nothing_else(llm):
    before = {"wunde": {"roetung": "leicht", "exsudat": "wenig"}, "schmerz": {"nrs": 3}}
    after = {"wunde": {"roetung": "stark"}, "schmerz": {"nrs": 3}}
    report = "Wunde am linken Bein gereinigt, leichte Rötung, wenig Exsudat. Schmerz NRS 3/10."
    text, _ = revise(llm, report, ["Rötung: bisher „leicht“, jetzt „stark“", "Exsudat: „wenig“ gestrichen"])
    assert revision_is_sound(report, text, before, after, ["wunde.roetung", "wunde.exsudat"]), text
    assert "stark" in text and "linken Bein" in text


def test_back_translation_keeps_the_numbers(llm):
    text, _ = back_translate(llm, "Blutdruck 152/88 mmHg, Puls 96/min. Kein Schwindel.", "tr")
    assert "152/88" in text and "96" in text
