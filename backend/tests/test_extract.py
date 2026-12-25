import pytest

from app.pipeline.extract import correct_gender


@pytest.mark.parametrize(
    ("written", "person", "expected"),
    [
        (
            "Verband erneuert. Der Bewohner berichtet über Schmerzen NRS 3/10.",
            "Bewohnerin",
            "Verband erneuert. Die Bewohnerin berichtet über Schmerzen NRS 3/10.",
        ),
        (
            "Verband angelegt und der Bewohner klagt über Schmerzen.",
            "Bewohnerin",
            "Verband angelegt und die Bewohnerin klagt über Schmerzen.",
        ),
        (
            "Zimmer des Bewohners gelüftet, dem Bewohner Wasser gereicht, den Bewohner gelagert.",
            "Bewohnerin",
            "Zimmer der Bewohnerin gelüftet, der Bewohnerin Wasser gereicht, die Bewohnerin gelagert.",
        ),
        ("Bewohnerin schlief gut.", "Bewohner", "Bewohner schlief gut."),
        ("Gegessen. Die Bewohnerin ist müde.", "Bewohner", "Gegessen. Der Bewohner ist müde."),
    ],
)
def test_the_report_speaks_of_the_right_person(written, person, expected):
    assert correct_gender(written, person) == expected


@pytest.mark.parametrize(
    "written",
    [
        "Die Bewohnerin wurde vom Bewohner gegenüber angeschrien.",  # two people
        "Wurde vom Bewohner aus Zimmer 5 angeschrien.",
        "Von einem anderen Bewohner geschubst.",
        "Kontakt zu den Bewohnern gesucht.",
    ],
)
def test_other_people_are_not_rewritten(written):
    assert correct_gender(written, "Bewohnerin") == written
