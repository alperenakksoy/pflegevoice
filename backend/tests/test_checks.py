import pytest

from app.care.catalogue import InvalidFields, clean_fields
from app.care.checks import drop_unsupported, review_hints


def codes(note, language, narrative, fields):
    return {(h.code, h.field, h.value) for h in review_hints(note, language, narrative, fields)}


def test_statements_nobody_made_are_removed():
    # Real output of the language model for a note that mentions neither.
    fields = {
        "sturz": {
            "ort": "Badezimmer",
            "verletzung": "keine",
            "beobachtet": "ja",
            "arzt_informiert": "ja",
            "angehoerige_informiert": "nein",
        },
        "mobilitaet": {"schwindel": "ja"},
    }
    report = (
        "Bewohner ist heute Morgen im Badezimmer gestürzt. Es wurden keine Verletzungen festgestellt. "
        "Der Bewohner berichtet von Schwindel. Der Arzt wurde informiert."
    )
    kept, dropped = drop_unsupported(report, fields)
    assert dropped == ["sturz.beobachtet", "sturz.angehoerige_informiert"]
    assert kept["sturz"] == {"ort": "Badezimmer", "verletzung": "keine", "arzt_informiert": "ja"}
    assert kept["mobilitaet"] == {"schwindel": "ja"}


def test_a_section_without_support_disappears():
    kept, dropped = drop_unsupported("Bewohnerin gut gelaunt.", {"mobilitaet": {"gang": "sicher"}})
    assert kept == {}
    assert dropped == ["mobilitaet.gang"]


@pytest.mark.parametrize(
    ("note", "language", "fields"),
    [
        ("pain three out of ten", "en", {"schmerz": {"nrs": 3}}),
        ("Schmerz 3 von 10", "de", {"schmerz": {"nrs": 3}}),
        ("tansiyonu 152'ye 88", "tr", {"vital": {"rr_sys": 152, "rr_dia": 88}}),
        ("الضغط ١٥٢ على ٨٨", "ar", {"vital": {"rr_sys": 152, "rr_dia": 88}}),
        ("uminom ng 1.5 litro", "tl", {"ernaehrung": {"trinkmenge_ml": 1500}}),
        ("Gewicht 68,4 Kilo", "de", {"vital": {"gewicht": 68.4}}),
        ("hat 1.200 ml getrunken", "de", {"ernaehrung": {"trinkmenge_ml": 1200}}),
    ],
)
def test_dictated_numbers_raise_no_hint(note, language, fields):
    assert not {c for c, _, _ in codes(note, language, "Bericht.", fields) if c.startswith("number")}


def test_changed_number_is_reported_twice_over():
    found = codes("Puls 96", "de", "Puls 69/min.", {"vital": {"puls": 69}})
    assert ("number_not_dictated", "vital.puls", "69") in found
    assert ("number_missing", None, "96") in found


def test_swapped_side_is_reported():
    fields = {"wunde": {"lokalisation": "Bein", "seite": "rechts"}}
    assert ("side_mismatch", "wunde.seite", None) in codes(
        "sol bacaktaki yara", "tr", "Wunde am rechten Bein.", fields
    )
    fields["wunde"]["seite"] = "links"
    assert not {
        c
        for c in codes("sol bacaktaki yara", "tr", "Wunde am linken Bein.", fields)
        if c[0] == "side_mismatch"
    }


def test_sides_are_recognised_when_the_note_is_in_another_language_than_selected():
    fields = {"wunde": {"lokalisation": "Bein", "seite": "links"}}
    note = "Wound on left leg cleaned"
    for selected in ("de", "tr", "pl"):
        assert not codes(note, selected, "Wunde am linken Bein.", fields) & {
            ("side_mismatch", "wunde.seite", None)
        }
    fields["wunde"]["seite"] = "rechts"
    for selected in ("de", "tr", "pl"):
        assert ("side_mismatch", "wunde.seite", None) in codes(
            note, selected, "Wunde am rechten Bein.", fields
        )
    # Polish side words are unknown: say nothing rather than warn every time.
    assert not codes("rana na lewej nodze", "pl", "Wunde am linken Bein.", {"wunde": {"seite": "links"}}) & {
        ("side_mismatch", "wunde.seite", None)
    }


@pytest.mark.parametrize(
    ("note", "recorded", "warns"),
    [
        ("wound on left leg cleaned", "Unterschenkel", True),  # more precise than what was said
        ("wound on the left lower leg cleaned", "Unterschenkel", False),
        ("wound on the left lower leg cleaned", "Bein", True),
        ("sol bacağındaki yara temizlendi", "Bein", False),
        ("sol bacağındaki yara temizlendi", "Ferse", True),
        ("تم تنظيف الجرح في الساق اليسرى", "Bein", False),
        ("تم تنظيف الجرح في الساق اليسرى", "Steiß", True),
        ("nilinis ang sugat sa kaliwang binti", "Bein", False),
        ("Wunde am Steiß versorgt", "Steiß", False),
        ("wound cleaned, went back to bed", "Bein", False),  # no body site named: nothing to compare
    ],
)
def test_body_site_must_be_the_one_in_the_note(note, recorded, warns):
    found = codes(note, "de", "Wunde versorgt.", {"wunde": {"lokalisation": recorded}})
    assert (("site_mismatch", "wunde.lokalisation", None) in found) is warns


def test_side_words_are_not_found_inside_other_words():
    # solunum = breathing, sağlık = health
    assert "side_mismatch" not in {
        c for c, _, _ in codes("solunum rahat, sağlık durumu iyi", "tr", "Atmung ruhig.", {})
    }
    assert "side_mismatch" not in {
        c for c, _, _ in codes("she left the room", "en", "Bewohnerin verließ das Zimmer.", {})
    }


def test_implausible_values():
    found = codes("Temperatur 63", "de", "Temperatur 63 °C.", {"vital": {"temperatur": 63}})
    assert ("implausible", "vital.temperatur", "63") in found
    found = codes("88 zu 152", "de", "RR 88/152.", {"vital": {"rr_sys": 88, "rr_dia": 152}})
    assert ("implausible", "vital.rr_dia", "152") in found


def test_blood_pressure_heard_as_one_decimal_number():
    # Happened with a real recording: "152 88" was transcribed as "152,88".
    found = codes("152,88", "tr", "RR 152,88 mmHg.", {"vital": {"rr_sys": 152.88}})
    assert ("implausible", "vital.rr_sys", "152.88") in found
    assert ("not_mentioned", "vital.rr_dia", None) in found
    assert not codes("Temperatur 38,2", "de", "Temperatur 38,2 °C.", {"vital": {"temperatur": 38.2}})


def test_usual_details_are_suggested_but_not_for_absent_sections():
    found = codes("Sturz im Bad", "de", "Sturz im Bad.", {"sturz": {"ort": "Bad"}})
    assert ("not_mentioned", "sturz.arzt_informiert", None) in found
    assert not any(field and field.startswith("wunde") for _, field, _ in found)


@pytest.mark.parametrize(
    "bad",
    [
        {"diagnose": {"text": "x"}},
        {"vital": {"laune": "gut"}},
        {"wunde": {"seite": "oben"}},
        {"vital": {"puls": "96"}},
        {"vital": {"puls": float("nan")}},
        {"vital": {"puls": True}},
        [],
    ],
)
def test_fields_outside_the_catalogue_are_rejected(bad):
    with pytest.raises(InvalidFields):
        clean_fields(bad)


def test_empty_values_are_dropped_and_numbers_normalised():
    assert clean_fields(
        {"vital": {"puls": 96.0, "spo2": None}, "wunde": {"massnahme": "  "}, "sturz": None}
    ) == {"vital": {"puls": 96}}
