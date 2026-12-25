"""The facility's own documentation standards: splitting, indexing, retrieval."""

from __future__ import annotations

import logging
import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Standard
from app.pipeline.llm import EmbeddingModel, ModelUnavailable

log = logging.getLogger("pflegevoice")
MAX_PASSAGE = 600
PASSAGES_PER_DRAFT = 3
# Unrelated passages make drafts worse: the model starts to copy from them. Measured with
# EmbeddingGemma on 13 notes in five languages: related passages score 0.41 and more, unrelated
# ones usually below 0.35. Measure again after changing the embedding model.
MIN_SIMILARITY = 0.40


def split(text: str) -> list[str]:
    """Paragraphs, with short neighbours joined and long ones cut at sentences."""
    passages: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        pieces = re.split(r"(?<=[.!?])\s+", " ".join(paragraph.split()))
        current = ""
        for piece in pieces:
            if current and len(current) + len(piece) + 1 > MAX_PASSAGE:
                passages.append(current)
                current = piece
            else:
                current = f"{current} {piece}".strip()
        if not current:
            continue
        if passages and len(passages[-1]) + len(current) < MAX_PASSAGE // 3:
            passages[-1] += " " + current
        else:
            passages.append(current)
    return passages


def add(db: Session, facility_id: UUID, title: str, text: str, embeddings: EmbeddingModel) -> int:
    passages = split(text)
    vectors = embeddings.embed_documents([f"{title}: {p}" for p in passages])
    db.add_all(
        Standard(facility_id=facility_id, title=title, position=i, text=p, embedding=v)
        for i, (p, v) in enumerate(zip(passages, vectors, strict=True))
    )
    return len(passages)


def relevant(db: Session, facility_id: UUID, note: str, embeddings: EmbeddingModel) -> list[Standard]:
    """Passages closest to the note. Standards improve wording; without them drafting still works."""
    try:
        vector = embeddings.embed_query(note)
    except ModelUnavailable as error:
        log.warning("drafting without standards: %s", error)
        return []
    distance = Standard.embedding.cosine_distance(vector)
    query = select(Standard).where(Standard.facility_id == facility_id, distance <= 1 - MIN_SIMILARITY)
    return list(db.scalars(query.order_by(distance).limit(PASSAGES_PER_DRAFT)))
