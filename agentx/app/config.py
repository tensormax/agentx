"""Application settings, loaded from environment variables / a local .env file."""

from functools import lru_cache

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# LangSmith reads its configuration directly from os.environ, so .env must be
# loaded before any LangSmith client or wrapper is imported. Existing process
# variables still take precedence over .env values.
load_dotenv()


class Settings(BaseSettings):
    """Central configuration for every stage of the framework.

    Values are read from the process environment first and from ``.env`` second.
    Extra environment variables are ignored so unrelated host variables never
    break startup.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- OpenRouter / LLM -------------------------------------------------
    OPENROUTER_API_KEY: str = ""
    # Used automatically when the primary key fails (e.g. credits exhausted,
    # revoked key, or rate limited). Never logged or returned by the API.
    OPENROUTER_FALLBACK_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "openai/gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: float = 30.0
    LLM_MAX_RETRIES: int = 3
    LLM_MAX_TOKENS: int = 1024
    # Stop between graph nodes after this many seconds and return partial output.
    WORKFLOW_TIMEOUT_SECONDS: float = 120.0

    # --- Observability (LangSmith) ---------------------------------------
    # Tracing is opt-in: traces include legal prompts and uploaded document
    # text, so leave disabled unless you intend to send that data to LangSmith.
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""  # Never logged or returned by the API.
    # Set both agent variables to route traces to an agent environment.
    LANGSMITH_AGENT_ID: str = ""
    LANGSMITH_AGENT_ENVIRONMENT: str = ""  # local|development|staging|production
    LANGSMITH_ENDPOINT: str = ""  # e.g. https://eu.api.smith.langchain.com
    LANGSMITH_WORKSPACE_ID: str = ""

    # --- Runtime ----------------------------------------------------------
    ENV: str = "dev"
    LOG_LEVEL: str = "INFO"

    # --- Memory -----------------------------------------------------------
    MEMORY_BACKEND: str = "in_memory"
    REDIS_URL: str = "redis://localhost:6379/0"
    MEMORY_TTL_SECONDS: int = 0  # 0 keeps records forever
    DATABASE_URL: str = ""
    FAISS_DIMENSION: int = 384
    FAISS_INDEX_PATH: str = ""

    # --- Security ---------------------------------------------------------
    # Empty token disables auth (development convenience); set it in prod.
    API_AUTH_TOKEN: str = ""
    RATE_LIMIT_PER_MINUTE: int = 120

    @field_validator("MEMORY_BACKEND")
    @classmethod
    def _normalise_backend(cls, value: str) -> str:
        backend = value.strip().lower()
        supported = {"in_memory", "redis", "postgres", "faiss"}
        if backend not in supported:
            raise ValueError(
                f"Unsupported MEMORY_BACKEND={value!r}; expected one of {sorted(supported)}"
            )
        return backend

    @field_validator("LLM_MAX_RETRIES")
    @classmethod
    def _positive_retries(cls, value: int) -> int:
        return max(1, value)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings object (call ``cache_clear()`` after env changes)."""

    return Settings()


settings = get_settings()
