"""Encrypts personal data at rest (the application kit) with Fernet (AES-128-CBC + HMAC-SHA256)."""

from __future__ import annotations

import base64
import hashlib
import json
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings


@lru_cache
def _fernet() -> Fernet:
    s = get_settings()
    if s.data_key:
        return Fernet(s.data_key)
    # Dev only (check_data_key refuses this outside dev): a stable key derived from the JWT secret.
    digest = hashlib.sha256(b"hirescope-dev-data-key|" + s.jwt_secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_json(data: dict) -> str:
    return _fernet().encrypt(json.dumps(data, separators=(",", ":")).encode()).decode()


def decrypt_json(token: str) -> dict:
    try:
        return json.loads(_fernet().decrypt(token.encode()))
    except InvalidToken as exc:
        raise ValueError("stored data can't be decrypted with the current DATA_KEY") from exc
