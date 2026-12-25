from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from app.risk import falls, nutrition, vitals, wounds
from app.risk.findings import NOTICE, URGENT, WARNING, Observation

NOW = datetime(2026, 3, 20, 14, 0, tzinfo=ZoneInfo("Europe/Berlin"))


def seen(days_ago: float, **fields) -> Observation:
    return Observation(uuid4(), NOW - timedelta(days=days_ago), fields)


def wound(days_ago, length=3.0, width=2.0, redness="leicht", exudate="wenig", pain=2, side="links"):
    return seen(
        days_ago,
        wunde={
            "lokalisation": "Ferse",
            "seite": side,
            "laenge_cm": length,
            "breite_cm": width,
            "roetung": redness,
            "exsudat": exudate,
        },
        schmerz={"nrs": pain},
    )


class TestFalls:
    model = falls.published_model()

    def test_probability_without_factors_is_the_base_rate(self):
        assert self.model.probability(set()) == pytest.approx(falls.BASE_PROBABILITY)

    def test_odds_ratio_is_applied_to_the_odds(self):
        p = self.model.probability({"fall_history"})
        assert (p / (1 - p)) / (0.05 / 0.95) == pytest.approx(3.06)

    def test_one_factor_alone_raises_no_alert(self):
        assert falls.detect([seen(1, mobilitaet={"hilfsmittel": "Rollator"})], NOW, self.model) == []

    def test_several_factors_do_and_are_named_strongest_first(self):
        history = [
            seen(100, sturz={"ort": "Flur", "arzt_informiert": "ja"}),
            seen(2, mobilitaet={"hilfsmittel": "Rollator", "gang": "unsicher", "schwindel": "ja"}),
        ]
        (finding,) = falls.detect(history, NOW, self.model)
        assert finding.severity == WARNING
        assert finding.reasons[0].startswith("Sturz in den letzten 6 Monaten")
        assert set(finding.record_ids) == {o.record_id for o in history}

    def test_old_observations_no_longer_count(self):
        assert falls.factors_present([seen(20, mobilitaet={"gang": "unsicher"})], NOW) == {}
        assert falls.factors_present([seen(200, sturz={"ort": "Flur"})], NOW) == {}

    def test_wheelchair_is_no_walking_aid_and_refused_sedative_does_not_count(self):
        observations = [
            seen(1, mobilitaet={"hilfsmittel": "Rollstuhl"}),
            seen(1, medikation={"praeparat": "Lorazepam 1 mg", "status": "abgelehnt"}),
        ]
        assert falls.factors_present(observations, NOW) == {}

    def test_fall_without_documented_doctor_is_urgent(self):
        event = next(
            f for f in falls.detect([seen(0.2, sturz={"ort": "Bad"})], NOW, self.model) if f.key == "event"
        )
        assert event.severity == URGENT
        assert "Information des Arztes nicht dokumentiert" in event.reasons
        informed = seen(0.2, sturz={"arzt_informiert": "ja", "angehoerige_informiert": "ja"})
        event = next(f for f in falls.detect([informed], NOW, self.model) if f.key == "event")
        assert event.severity == WARNING

    def test_training_uses_only_complete_periods_and_no_look_ahead(self):
        observations = [
            seen(80, mobilitaet={"gang": "unsicher"}),
            seen(70, mobilitaet={"gang": "unsicher"}),
            seen(50, sturz={"ort": "Bad"}),
        ]
        rows, labels = falls.training_rows(observations, NOW)
        keys = [f.key for f in falls.FACTORS]
        assert len(rows) == 2  # days 66-36 and 36-6; the last six days are too short
        assert labels == [1, 0]
        assert rows[0][keys.index("fall_history")] == 0  # the fall itself must not leak in
        assert rows[1][keys.index("fall_history")] == 1

    def test_fit_stays_at_the_prior_without_data_and_learns_with_it(self):
        n = len(falls.FACTORS)
        unchanged = falls.fit(np.zeros((0, n)), np.zeros(0), "x")
        assert unchanged.weights == pytest.approx(self.model.weights)

        rng = np.random.default_rng(1)
        rows = (rng.random((20_000, n)) < 0.3).astype(float)
        truth = np.array([self.model.weights[f.key] for f in falls.FACTORS])
        dizzy = [f.key for f in falls.FACTORS].index("dizziness")
        truth[dizzy] = np.log(3.5)  # stronger here than assumed
        p = 1 / (1 + np.exp(-(self.model.intercept + rows @ truth)))
        labels = (rng.random(len(p)) < p).astype(float)
        few = falls.fit(rows[:200], labels[:200], "few").weights["dizziness"]
        many = falls.fit(rows, labels, "many").weights["dizziness"]
        assert abs(many - np.log(3.5)) < 0.12
        assert abs(few - self.model.weights["dizziness"]) < abs(many - self.model.weights["dizziness"])


class TestWounds:
    def test_deterioration_names_every_sign(self):
        course = [wound(8), wound(4, 3.1, 2.1), wound(0.5, 3.8, 2.6, "mäßig", "mäßig", 5)]
        (finding,) = wounds.detect(course, NOW)
        assert finding.severity == URGENT
        assert len(finding.reasons) == 4
        assert course[-1].record_id in finding.record_ids

    def test_stable_or_healing_wound_is_quiet(self):
        assert wounds.detect([wound(8), wound(4), wound(1, 2.8, 1.9)], NOW) == []

    def test_single_small_sign_is_quiet(self):
        assert wounds.detect([wound(4), wound(1, redness="mäßig")], NOW) == []

    def test_slow_growth_is_compared_with_the_best_state(self):
        sizes = [(12, 3.0), (9, 3.2), (6, 3.5), (3, 3.8), (0.5, 4.3)]
        (finding,) = wounds.detect([wound(d, size, 2.0) for d, size in sizes], NOW)
        assert "Fläche +43 %" in finding.reasons[0]

    def test_left_and_right_are_different_wounds(self):
        assert (
            wounds.detect([wound(4, side="links"), wound(1, 5, 4, "stark", "viel", 8, side="rechts")], NOW)
            == []
        )

    def test_wound_that_does_not_heal(self):
        (finding,) = wounds.detect([wound(40), wound(20), wound(1, 2.9, 2.0)], NOW)
        assert finding.severity == NOTICE
        assert "keine Heilungstendenz" in finding.title


class TestVitals:
    def usual(self, systolic, spread=3):
        return [seen(30 - i, vital={"rr_sys": systolic + (i % 3 - 1) * spread}) for i in range(10)]

    def test_unusual_for_this_person_although_within_limits(self):
        (finding,) = vitals.detect([*self.usual(112), seen(0.1, vital={"rr_sys": 152})], NOW)
        assert finding.severity == NOTICE
        assert any("üblich für diese Person: 112 mmHg" in r for r in finding.reasons)

    def test_known_high_pressure_is_only_a_notice(self):
        (finding,) = vitals.detect([*self.usual(165), seen(0.1, vital={"rr_sys": 166})], NOW)
        assert finding.severity == NOTICE

    def test_an_earlier_outlier_does_not_hide_the_next(self):
        history = [*self.usual(130), seen(5, vital={"rr_sys": 230})]
        (finding,) = vitals.detect([*history, seen(0.1, vital={"rr_sys": 170})], NOW)
        assert finding.severity == WARNING

    def test_several_signs_give_one_alert(self):
        findings = vitals.detect([seen(0.1, vital={"rr_sys": 184, "rr_dia": 112, "spo2": 86})], NOW)
        assert len(findings) == 1
        assert findings[0].severity == URGENT
        assert any("Sauerstoffsättigung" in r for r in findings[0].reasons)

    def test_normal_and_outdated_values_are_quiet(self):
        assert vitals.detect([seen(0.1, vital={"rr_sys": 130, "temperatur": 36.8})], NOW) == []
        assert vitals.detect([seen(5, vital={"temperatur": 39.5})], NOW) == []


class TestNutrition:
    def test_weight_loss(self):
        (finding,) = nutrition.detect(
            [seen(28, vital={"gewicht": 60}), seen(1, vital={"gewicht": 56.8})], NOW
        )
        assert "5,3 %" in finding.title
        assert (
            nutrition.detect([seen(28, vital={"gewicht": 60}), seen(1, vital={"gewicht": 57.5})], NOW) == []
        )

    def test_slow_loss_over_half_a_year(self):
        course = [seen(170 - i * 28, vital={"gewicht": 70 - i * 1.5}) for i in range(7)]
        (finding,) = nutrition.detect(course, NOW)
        assert "sechs Monaten" in finding.reasons[1]

    def drinks(self, days_ago, amounts):
        return [seen(days_ago - i / 10, ernaehrung={"trinkmenge_ml": ml}) for i, ml in enumerate(amounts)]

    def test_low_fluids_need_two_well_documented_days(self):
        low = [200, 200, 250]
        (finding,) = nutrition.detect([*self.drinks(2.3, low), *self.drinks(1.3, low)], NOW)
        assert finding.key == "fluids"
        assert nutrition.detect(self.drinks(1.3, low), NOW) == []
        assert nutrition.detect([*self.drinks(2.3, [200]), *self.drinks(1.3, [200])], NOW) == []
        today = [*self.drinks(1.3, low), *self.drinks(0.4, low)]
        assert nutrition.detect(today, NOW) == []  # today is not over yet

    def test_small_meals(self):
        small = [seen(d, ernaehrung={"anteil": "ein Viertel"}) for d in (3, 2, 1)]
        assert nutrition.detect(small, NOW)[0].key == "meals"
        big = [seen(d, ernaehrung={"anteil": "alles"}) for d in (3.2, 2.2, 1.2, 0.2)]
        assert nutrition.detect([*small, *big], NOW) == []
