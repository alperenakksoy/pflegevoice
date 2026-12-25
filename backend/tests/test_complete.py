import pytest

from app.care.complete import complete


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        ("Gewicht beträgt 68,4 kg.", {"vital": {"gewicht": 68.4}}),
        ("RR 152/88 mmHg, Puls 96/min.", {"vital": {"rr_sys": 152, "rr_dia": 88, "puls": 96}}),
        ("Der Blutdruck betrug 152/88 mmHg.", {"vital": {"rr_sys": 152, "rr_dia": 88}}),
        ("Temperatur 38,2 °C, SpO2 93 %.", {"vital": {"temperatur": 38.2, "spo2": 93}}),
        ("Schmerz NRS 3/10.", {"schmerz": {"nrs": 3}}),
        ("Hat 1.200 ml getrunken.", {"ernaehrung": {"trinkmenge_ml": 1200}}),
        ("Bewohner berichtet von Schwindel.", {"mobilitaet": {"schwindel": "ja"}}),
        ("Puls 80/min, kein Schwindel.", {"vital": {"puls": 80}, "mobilitaet": {"schwindel": "nein"}}),
        ("Bewohner ist im Bad gestürzt.", {"sturz": {"hergang": "Bewohner ist im Bad gestürzt"}}),
    ],
)
def test_clear_statements_become_fields(report, expected):
    assert complete(report, {}) == expected


@pytest.mark.parametrize(
    "report",
    [
        "Bewohner ist nicht gestürzt.",
        "Beinahe gestürzt, wurde gehalten.",
        "Sturzprophylaxe durchgeführt.",
        "Puls erst 120, nach Ruhe Puls 84.",  # two readings
        "Gewicht 684 kg.",  # impossible, probably misheard
        "Hustensaft 10 ml verabreicht.",
        "Schmerzen verschwinden nach Lagerung.",
    ],
)
def test_unclear_statements_do_not(report):
    assert complete(report, {}) == {}


def test_values_of_the_model_are_kept():
    fields = {"vital": {"puls": 90}, "sturz": {"ort": "Bad"}}
    assert complete("Puls 96/min. Im Bad gestürzt.", fields) == fields
