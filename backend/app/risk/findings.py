"""Common vocabulary of the risk detectors.

Detectors are pure functions over a resident's confirmed records. They only
advise: every finding names its reasons and the records behind them, so that a
person can check it, and nothing happens automatically as a result.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from app.care.catalogue import RecordFields

NOTICE, WARNING, URGENT = 1, 2, 3


@dataclass(frozen=True)
class Observation:
    record_id: UUID
    at: datetime
    fields: RecordFields

    def get(self, section: str, key: str) -> Any:
        return self.fields.get(section, {}).get(key)


@dataclass(frozen=True)
class Finding:
    kind: Literal["fall", "wound", "vital", "nutrition"]
    key: str
    severity: int
    title: str
    reasons: list[str]
    record_ids: list[UUID]
    # Once someone has dealt with an episode, the same episode is not raised again.
    episode: str


def german(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")
