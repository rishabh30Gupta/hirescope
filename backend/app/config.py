"""Settings from environment variables (12-factor)."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-production"
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "dev" allows the built-in JWT secret; anything else (the Docker image sets "prod") requires a real one.
    app_env: str = "dev"
    database_url: str = "sqlite:///./hirescope.db"
    # True: create missing tables on startup (local SQLite, tests). False: Alembic owns the schema
    # (`alembic upgrade head` runs before the API starts on the cluster and in docker-compose).
    auto_create_tables: bool = True
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_expiry_minutes: int = 60 * 24 * 7
    # Fernet key that encrypts the application kit (phone, pay, answers) at rest.
    # Generate: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # Empty in dev = a key derived from JWT_SECRET. Required outside dev.
    data_key: str = ""
    cors_origins: str = "http://localhost:3000"

    # Adzuna (free key: developer.adzuna.com). Empty = Adzuna source disabled.
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    adzuna_country: str = "in"

    # Company career boards to poll (Greenhouse / Lever / Ashby)
    companies_file: str = "companies.yaml"

    # How many days a job stays in the feed after it was last seen
    job_ttl_days: int = 21

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        # Hosted Postgres (Neon, Render, Heroku-style) hands out postgres:// or postgresql:// URLs;
        # SQLAlchemy would pick psycopg2 for those, which isn't installed. Use psycopg 3.
        v = v.strip()
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("jwt_secret")
    @classmethod
    def _blank_is_default(cls, v: str) -> str:
        # "JWT_SECRET=" copied from .env.example must not mean "sign tokens with an empty key".
        return v.strip() or DEFAULT_JWT_SECRET

    def check_jwt_secret(self) -> None:
        """Refuse to start the API outside dev with the default or a short JWT secret."""
        if self.app_env == "dev":
            return
        if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < MIN_JWT_SECRET_LENGTH:
            raise RuntimeError(
                f"JWT_SECRET must be set to a random value of at least {MIN_JWT_SECRET_LENGTH} characters "
                f"when APP_ENV={self.app_env!r}. Generate one with: openssl rand -hex 32"
            )

    def check_data_key(self) -> None:
        """Refuse to start the API outside dev without a valid DATA_KEY."""
        if self.app_env == "dev":
            return
        from cryptography.fernet import Fernet

        try:
            Fernet(self.data_key)
        except ValueError:
            raise RuntimeError(
                f"DATA_KEY must be set to a Fernet key when APP_ENV={self.app_env!r}. Generate one with: "
                'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
            ) from None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
