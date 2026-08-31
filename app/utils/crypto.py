"""Encryption at rest for agent secrets.

Values are stored as "enc:<fernet token>". Rows without the prefix are legacy
plaintext and are returned as-is, so existing secrets keep working and get
encrypted on their next update. With no key configured (dev), both functions
pass values through unchanged.
"""
from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

_PREFIX = "enc:"

_fernet: Fernet | None = (
    Fernet(settings.secrets_encryption_key) if settings.secrets_encryption_key else None
)


def encrypt_secret(value: str) -> str:
    if _fernet is None:
        return value
    return _PREFIX + _fernet.encrypt(value.encode()).decode()


def decrypt_secret(stored: str) -> str:
    if not stored.startswith(_PREFIX):
        return stored  # legacy plaintext row
    if _fernet is None:
        raise RuntimeError(
            "Found an encrypted secret but SECRETS_ENCRYPTION_KEY is not set"
        )
    try:
        return _fernet.decrypt(stored[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        raise RuntimeError(
            "Failed to decrypt a secret — SECRETS_ENCRYPTION_KEY does not match the key it was encrypted with"
        ) from None


def safe_decrypt_secret(stored: str, *, name: str = "") -> str | None:
    """decrypt_secret, but log-and-skip instead of raising.

    A single secret encrypted under a different SECRETS_ENCRYPTION_KEY (key rotation,
    or a value copied between environments) must not take down an agent's whole secret
    load. Returns None for the offending secret so the caller can drop just that one.
    """
    try:
        return decrypt_secret(stored)
    except RuntimeError as exc:
        logger.error("secret_decrypt_failed", name=name, error=str(exc))
        return None
