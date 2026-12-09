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
