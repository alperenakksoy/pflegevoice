"""Fall risk: a logistic model that starts from published evidence.

There is no pilot data yet, and training on invented data would only return the
inventor's assumptions. The first model therefore takes its weights from pooled
odds ratios. `fit` then moves them towards the facility's own data, by as much as
that data justifies (a logistic regression with the published weights as prior).

Limits, also shown in the app:
- The odds ratios come from separate analyses. Multiplying them treats the
  factors as independent and overstates the risk of people who have several.
- Only documented factors count. A missing entry looks like an absent risk.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import numpy.typing as npt

from app.risk.findings import NOTICE, URGENT, WARNING, Finding, Observation

HORIZON = timedelta(days=30)
RECENT = timedelta(days=14)
FALL_HISTORY = timedelta(days=180)


@dataclass(frozen=True)
class Factor:
    key: str
    label: str
    odds_ratio: float
    # Standard deviation of the prior on the log-odds scale: small where the
    # evidence is direct, large where the value is our own assumption.
    uncertainty: float
    source: str


FACTORS: tuple[Factor, ...] = (
    Factor("fall_history", "Sturz in den letzten 6 Monaten", 3.06, 0.2, "Deandrea 2013, Pflegeheime"),
    Factor("walking_aid", "Gehhilfe", 2.08, 0.2, "Deandrea 2013, Pflegeheime"),
    Factor("partial_help", "Teilhilfe bei der Mobilität", 2.08, 0.25, "Deandrea 2013, Pflegeheime (mäßige Einschränkung)"),
    Factor("sedatives", "sedierende Medikation", 1.90, 0.4, "Heinzmann 2024, Krankenhaus"),
    Factor("disoriented", "Desorientierung", 1.30, 0.3, "Ferrara 2025, Pflegeheime (Hazard Ratio)"),
    Factor("unsteady_gait", "unsicherer Gang", 1.50, 0.5, "Annahme; Shao 2023 berichtet schwachen bis mäßigen Zusammenhang"),
    Factor("dizziness", "Schwindel", 1.50, 0.5, "Annahme; Shao 2023 berichtet schwachen bis mäßigen Zusammenhang"),
    Factor("restlessness", "Unruhe", 1.50, 0.5, "Annahme"),
)  # fmt: skip

# Assumed 30-day fall probability without any documented factor. For comparison:
# 121 falls per 100 person-years (Kimura 2023) is about 10 % for an average resident.
BASE_PROBABILITY = 0.05
RAISED, HIGH = 0.20, 0.40

_SEDATIVES = re.compile(
    r"zopiclon|zolpidem|lorazepam|tavor|diazepam|oxazepam|temazepam|bromazepam|lormetazepam|melperon|"
    r"pipamperon|quetiapin|risperidon|haloperidol|olanzapin|mirtazapin|promethazin|prothipendyl",
    re.IGNORECASE,
)
_WALKING_AID = re.compile(
    r"rollator|gehstock|gehhilfe|gehgestell|gehbock|gehwagen|krück|stock\b|unterarmgeh", re.IGNORECASE
)

Vector = npt.NDArray[np.float64]


@dataclass(frozen=True)
class FallModel:
    version: str
    intercept: float
    weights: dict[str, float]

    def probability(self, present: set[str]) -> float:
        score = self.intercept + sum(self.weights[key] for key in present)
        return 1 / (1 + math.exp(-score))


def published_model() -> FallModel:
    return FallModel(
        "literature-1",
        math.log(BASE_PROBABILITY / (1 - BASE_PROBABILITY)),
        {f.key: math.log(f.odds_ratio) for f in FACTORS},
    )


def load_model(path: Path | None) -> FallModel:
    if path is None:
        return published_model()
    data = json.loads(path.read_text())
    if set(data["weights"]) != {f.key for f in FACTORS}:
        raise ValueError(f"{path} was trained for a different set of factors")
    return FallModel(
        str(data["version"]), float(data["intercept"]), {k: float(v) for k, v in data["weights"].items()}
    )


def factors_present(observations: list[Observation], now: datetime) -> dict[str, list[Observation]]:
    """Documented factors at a point in time, each with the entries that show it."""
    found: dict[str, list[Observation]] = {}
    for o in observations:
        if o.at > now or o.at < now - FALL_HISTORY:
            continue
        if "sturz" in o.fields:
            found.setdefault("fall_history", []).append(o)
        if o.at < now - RECENT:
            continue
        if _WALKING_AID.search(o.get("mobilitaet", "hilfsmittel") or ""):
            found.setdefault("walking_aid", []).append(o)
        if o.get("medikation", "status") == "verabreicht" and _SEDATIVES.search(
            o.get("medikation", "praeparat") or ""
        ):
            found.setdefault("sedatives", []).append(o)
        for key, section, field, values in (
            ("partial_help", "mobilitaet", "hilfebedarf", {"Teilhilfe"}),
            ("unsteady_gait", "mobilitaet", "gang", {"unsicher"}),
            ("dizziness", "mobilitaet", "schwindel", {"ja"}),
            ("disoriented", "befinden", "orientierung", {"zeitweise desorientiert", "desorientiert"}),
            ("restlessness", "befinden", "unruhe", {"ja"}),
        ):
            if o.get(section, field) in values:
                found.setdefault(key, []).append(o)
    return found


def detect(observations: list[Observation], now: datetime, model: FallModel) -> list[Finding]:
    present = factors_present(observations, now)
    probability = model.probability(set(present))
    findings = []
    if probability >= RAISED:
        high = probability >= HIGH
        ordered = sorted((f for f in FACTORS if f.key in present), key=lambda f: -model.weights[f.key])
        findings.append(
            Finding(
                "fall",
                "risk",
                WARNING if high else NOTICE,
                "Hohes Sturzrisiko" if high else "Erhöhtes Sturzrisiko",
                [_describe(f, present[f.key]) for f in ordered],
                [present[f.key][-1].record_id for f in ordered],
                "high" if high else "raised",
            )
        )
    falls = [o for o in present.get("fall_history", []) if o.at >= now - RECENT]
    if falls:
        findings.append(_recent_fall(falls))
    return findings


def _describe(factor: Factor, evidence: list[Observation]) -> str:
    return f"{factor.label} (zuletzt {evidence[-1].at:%d.%m.})"


def _recent_fall(falls: list[Observation]) -> Finding:
    last = falls[-1]
    reasons = [
        f"Sturz am {last.at:%d.%m.} um {last.at:%H:%M} Uhr"
        + (f", {place}" if (place := last.get("sturz", "ort")) else "")
    ]
    if len(falls) > 1:
        reasons.append(f"{len(falls)} Stürze in 14 Tagen")
    if injury := last.get("sturz", "verletzung"):
        reasons.append(f"Verletzung: {injury}")
    doctor = last.get("sturz", "arzt_informiert")
    if doctor != "ja":
        reasons.append(
            "Arzt laut Eintrag nicht informiert"
            if doctor == "nein"
            else "Information des Arztes nicht dokumentiert"
        )
    if last.get("sturz", "angehoerige_informiert") is None:
        reasons.append("Information der Angehörigen nicht dokumentiert")
    severity = URGENT if doctor != "ja" or len(falls) > 1 else WARNING
    return Finding(
        "fall",
        "event",
        severity,
        "Sturz dokumentiert",
        reasons,
        [o.record_id for o in falls],
        str(last.record_id),
    )


# --- Learning from pilot data ---------------------------------------------------


def training_rows(observations: list[Observation], until: datetime) -> tuple[list[list[float]], list[int]]:
    """Snapshots of one resident every 30 days: documented factors, then: did a fall follow?

    Snapshots do not overlap, and one is used only if the 30 days after it have
    fully passed; otherwise "no fall yet" would be learned as "no fall".
    """
    rows: list[list[float]] = []
    labels: list[int] = []
    if not observations:
        return rows, labels
    at = observations[0].at + RECENT
    while at + HORIZON <= until:
        present = factors_present(observations, at)
        rows.append([float(f.key in present) for f in FACTORS])
        labels.append(int(any("sturz" in o.fields and at < o.at <= at + HORIZON for o in observations)))
        at += HORIZON
    return rows, labels


def fit(rows: Vector, labels: Vector, version: str) -> FallModel:
    """Maximum a posteriori logistic regression with the published model as prior."""
    prior = published_model()
    centre = np.array([prior.intercept, *(prior.weights[f.key] for f in FACTORS)])
    precision = np.diag([1.0, *(1 / f.uncertainty**2 for f in FACTORS)])
    x = np.column_stack([np.ones(len(rows)), rows])
    beta = centre.copy()
    for _ in range(100):  # Newton's method on a strictly convex objective
        p = 1 / (1 + np.exp(-x @ beta))
        gradient = x.T @ (p - labels) + precision @ (beta - centre)
        hessian = x.T @ (x * (p * (1 - p))[:, None]) + precision
        step = np.linalg.solve(hessian, gradient)
        beta -= step
        if np.abs(step).max() < 1e-9:
            break
    return FallModel(
        version, float(beta[0]), {f.key: float(b) for f, b in zip(FACTORS, beta[1:], strict=True)}
    )
