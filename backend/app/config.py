from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PV_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "postgresql+psycopg://pflegevoice:pflegevoice@localhost:5432/pflegevoice"

    # Encrypts health data at rest and seals drafts. Comma-separated Fernet keys:
    # the first one encrypts, all of them decrypt, so keys can be rotated.
    encryption_keys: SecretStr

    # Any server that speaks the OpenAI chat-completions protocol works: the
    # bundled llama.cpp, vLLM, or an EU provider. Switching is configuration only.
    llm_base_url: str = "http://localhost:8081/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = "gemma-4-e4b"
    llm_timeout_seconds: float = 180

    embedding_base_url: str = "http://localhost:8082/v1"
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = "embeddinggemma"

    models_dir: Path = Path("../models")
    asr_threads: int = 4
    max_audio_seconds: int = 180

    cookie_secure: bool = True
    session_hours: int = 12
    session_idle_minutes: int = 60
    draft_minutes: int = 60

    # Unit costs for the pilot report. Left empty, the report shows usage only.
    cost_per_audio_minute: float | None = None
    cost_per_million_tokens: float | None = None

    # A model trained with `app.cli train-fall-model`. Unset: weights from the literature.
    fall_model_path: Path | None = None

    timezone: str = "Europe/Berlin"
    static_dir: Path | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()


def local_today() -> date:
    """Today on the ward. A server running in UTC is a day behind shortly after midnight."""
    return datetime.now(ZoneInfo(get_settings().timezone)).date()
