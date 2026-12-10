import pytest
from cryptography.fernet import Fernet

from app.config import DEFAULT_JWT_SECRET, Settings


def test_dev_allows_default_secret():
    Settings(app_env="dev", jwt_secret=DEFAULT_JWT_SECRET).check_jwt_secret()


@pytest.mark.parametrize("secret", [DEFAULT_JWT_SECRET, "too-short"])
def test_prod_rejects_default_or_short_secret(secret):
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings(app_env="prod", jwt_secret=secret).check_jwt_secret()


def test_prod_accepts_long_random_secret():
    Settings(app_env="prod", jwt_secret="x" * 32).check_jwt_secret()


def test_prod_requires_data_key():
    with pytest.raises(RuntimeError, match="DATA_KEY"):
        Settings(app_env="prod", jwt_secret="x" * 32, data_key="").check_data_key()
    Settings(app_env="dev").check_data_key()
    Settings(app_env="prod", data_key=Fernet.generate_key().decode()).check_data_key()


def test_blank_secret_falls_back_to_default_and_prod_rejects_it():
    s = Settings(app_env="prod", jwt_secret="  ")
    assert s.jwt_secret == DEFAULT_JWT_SECRET
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        s.check_jwt_secret()


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@db.example.com/app?sslmode=require", "postgresql+psycopg://u:p@db.example.com/app?sslmode=require"),
        ("postgresql://u:p@db.example.com/app", "postgresql+psycopg://u:p@db.example.com/app"),
        ("postgresql+psycopg://u:p@db/app", "postgresql+psycopg://u:p@db/app"),
        ("sqlite:///./hirescope.db", "sqlite:///./hirescope.db"),
    ],
)
def test_hosted_postgres_urls_use_psycopg3(given, expected):
    assert Settings(database_url=given).database_url == expected
