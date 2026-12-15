"""Encryption of integration credentials stored in the database (Fernet).

The key comes from AUTO_INSURER_SECRET_KEY, or from a local key file that is created on first use
(the `data/` folder is git-ignored). Losing the key only means credentials must be re-entered.
"""
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..paths import data_dir


class SecretError(RuntimeError):
    pass


def _load_key() -> bytes:
    settings = get_settings()
    if settings.secret_key:
        return settings.secret_key.encode("ascii")
    path = Path(settings.secret_key_file).expanduser()
    if not path.is_absolute():
        path = data_dir() / path
    if path.exists():
        return path.read_bytes().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(key)
    return key


def _fernet() -> Fernet:
    try:
        return Fernet(_load_key())
    except (ValueError, TypeError) as error:
        raise SecretError("Ключ шифрования повреждён.") from error


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str | None:
    """Return the plain value, or None when the key changed and the token cannot be read."""
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return None
