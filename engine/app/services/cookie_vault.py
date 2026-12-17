"""Encrypted local cookie vault + persistent cloud env-var fallback for authenticated extraction."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


def _get_or_create_key() -> bytes:
    key_path = settings.vault_key_path
    if key_path.exists():
        return key_path.read_bytes().strip()
    key = Fernet.generate_key()
    key_path.write_bytes(key)
    return key


def _env_cookies_bytes() -> Optional[bytes]:
    if settings.cookies_b64 and settings.cookies_b64.strip():
        try:
            return base64.b64decode(settings.cookies_b64.strip())
        except Exception:  # noqa: BLE001
            return None
    if settings.cookies_txt and settings.cookies_txt.strip():
        return settings.cookies_txt.strip().encode("utf-8")
    return None


def save_cookies_text(raw_cookies: str) -> None:
    """Encrypt and store Netscape cookies.txt content locally."""
    fernet = Fernet(_get_or_create_key())
    encrypted = fernet.encrypt(raw_cookies.encode("utf-8"))
    settings.cookies_vault_path.write_bytes(encrypted)


def has_cookies() -> bool:
    """Return True if local encrypted cookies or persistent env-var cookies are configured."""
    if settings.cookies_vault_path.exists() and settings.cookies_vault_path.stat().st_size > 0:
        return True
    return _env_cookies_bytes() is not None


def clear_cookies() -> None:
    """Remove stored cookies from local vault."""
    if settings.cookies_vault_path.exists():
        settings.cookies_vault_path.unlink()


def materialize_temp_cookies(target_dir: Path) -> Optional[Path]:
    """Decrypt local cookies (or decode env-var cookies) into a job-scoped temporary file."""
    plaintext: Optional[bytes] = None
    if settings.cookies_vault_path.exists() and settings.cookies_vault_path.stat().st_size > 0:
        try:
            fernet = Fernet(_get_or_create_key())
            plaintext = fernet.decrypt(settings.cookies_vault_path.read_bytes())
        except (InvalidToken, OSError):
            plaintext = None

    if plaintext is None:
        plaintext = _env_cookies_bytes()

    if not plaintext:
        return None

    cookie_file = target_dir / "session_cookies.txt"
    cookie_file.write_bytes(plaintext)
    return cookie_file
