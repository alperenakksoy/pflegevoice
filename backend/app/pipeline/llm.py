"""Clients for the language model and the embedding model.

Both speak the OpenAI-compatible HTTP protocol, which llama.cpp, vLLM, Ollama and
the European hosted providers all offer. The rest of the application only knows
the two small protocols below, so the supplier can be replaced by configuration.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.config import Settings

EMBEDDING_DIMENSIONS = 768


class ModelUnavailable(RuntimeError):
    """The model server cannot be reached or gave an unusable answer."""


@dataclass(frozen=True)
class Completion:
    text: str
    tokens_in: int
    tokens_out: int


class LanguageModel(Protocol):
    def complete(
        self, messages: list[dict[str, str]], max_tokens: int, schema: dict[str, Any] | None = None
    ) -> Completion: ...


class EmbeddingModel(Protocol):
    def embed_query(self, text: str) -> list[float]: ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


def _client(base_url: str, api_key: str, timeout: float) -> httpx.Client:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    return httpx.Client(base_url=base_url.rstrip("/") + "/", headers=headers, timeout=timeout)


def _post(client: httpx.Client, path: str, body: dict[str, Any]) -> dict[str, Any]:
    # Error texts must not contain the request body: it holds health data.
    try:
        response = client.post(path, json=body)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as error:
        raise ModelUnavailable(f"model server answered {error.response.status_code}") from None
    except (httpx.HTTPError, json.JSONDecodeError) as error:
        raise ModelUnavailable(f"model server not usable: {type(error).__name__}") from None
    if not isinstance(data, dict):
        raise ModelUnavailable("model server sent an unexpected answer")
    return data


class OpenAICompatibleLLM:
    def __init__(self, settings: Settings) -> None:
        self._model = settings.llm_model
        self._client = _client(
            settings.llm_base_url, settings.llm_api_key.get_secret_value(), settings.llm_timeout_seconds
        )

    def complete(
        self, messages: list[dict[str, str]], max_tokens: int, schema: dict[str, Any] | None = None
    ) -> Completion:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        if schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "pflegeeintrag", "strict": True, "schema": schema},
            }
        data = _post(self._client, "chat/completions", body)
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ModelUnavailable("model server sent an unexpected answer") from None
        if choice.get("finish_reason") == "length" or not isinstance(text, str):
            raise ModelUnavailable("model answer was cut off")
        usage = data.get("usage") or {}
        return Completion(text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)))


class OpenAICompatibleEmbeddings:
    """Uses the task prefixes EmbeddingGemma was trained with."""

    def __init__(self, settings: Settings) -> None:
        self._model = settings.embedding_model
        self._client = _client(settings.embedding_base_url, settings.embedding_api_key.get_secret_value(), 30)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"task: search result | query: {text}"])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed([f"title: none | text: {text}" for text in texts]) if texts else []

    def _embed(self, inputs: list[str]) -> list[list[float]]:
        data = _post(self._client, "embeddings", {"model": self._model, "input": inputs})
        try:
            rows = sorted(data["data"], key=lambda row: row["index"])
            vectors = [[float(x) for x in row["embedding"]] for row in rows]
        except (KeyError, TypeError, ValueError):
            raise ModelUnavailable("embedding server sent an unexpected answer") from None
        if len(vectors) != len(inputs) or any(len(v) != EMBEDDING_DIMENSIONS for v in vectors):
            raise ModelUnavailable("embedding server sent vectors of the wrong shape")
        return vectors
