import logging
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("support-platform.config")

_KNOWN_DEV_SECRETS = {"", "dev-only-change-me", "change-me-to-a-long-random-secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "dev"
    log_level: str = "INFO"
    auto_create_tables: bool = True

    jwt_secret: str = ""  # REQUIRED outside dev/test; see validator below (audit F-01)
    jwt_algorithm: str = "HS256"
    jwt_access_ttl_minutes: int = 15
    jwt_refresh_ttl_days: int = 14
    secrets_encryption_key: str = ""  # empty => derive from jwt_secret (dev only)

    database_url: str = "sqlite+aiosqlite:///./support_dev.db"
    redis_url: str = ""
    qdrant_url: str = ""
    s3_endpoint: str = ""
    s3_bucket: str = "support-platform"
    temporal_target: str = ""
    temporal_namespace: str = "default"
    phoenix_endpoint: str = ""

    llm_provider: str = "local"
    llm_api_key: str = ""
    llm_model: str = ""
    embedding_provider: str = "hash"  # hash | fastembed | hosted
    embedding_dim: int = 384
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""

    cors_origins: str = "http://localhost:3000"

    @model_validator(mode="after")
    def _require_strong_secrets_outside_dev(self):
        env = (self.environment or "dev").lower()
        if env not in ("dev", "development", "test", "local"):
            if self.jwt_secret in _KNOWN_DEV_SECRETS or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET must be set to a random value of at least 32 characters "
                    "when ENVIRONMENT is not dev/test (fail-fast, audit F-01).")
            if not self.secrets_encryption_key:
                raise ValueError(
                    "SECRETS_ENCRYPTION_KEY must be set outside dev/test (envelope encryption).")
        elif self.jwt_secret in _KNOWN_DEV_SECRETS:
            log.warning("JWT_SECRET is unset/known-dev value — acceptable ONLY for local dev/test. "
                        "Never deploy like this.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
