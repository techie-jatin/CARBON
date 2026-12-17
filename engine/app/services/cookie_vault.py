"""Encrypted local cookie vault for authenticated Instagram/YouTube extraction."""

from __future__ import annotations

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


def save_cookies_text(raw_cookies: str) -> None:
    """Encrypt and store Netscape cookies.txt content locally."""
    fernet = Fernet(_get_or_create_key())
    encrypted = fernet.encrypt(raw_cookies.encode("utf-8"))
    settings.cookies_vault_path.write_bytes(encrypted)


def has_cookies() -> bool:
    """Return True if encrypted cookies are stored."""
    return settings.cookies_vault_path.exists() and settings.cookies_vault_path.stat().st_size > 0


def clear_cookies() -> None:
    """Remove stored cookies from vault."""
    if settings.cookies_vault_path.exists():
        settings.cookies_vault_path.unlink()


def materialize_temp_cookies(target_dir: Path) -> Optional[Path]:
    """Decrypt cookies into a job-scoped temporary file for yt-dlp consumption."""
    if not has_cookies():
        return None
    try:
        fernet = Fernet(_get_or_create_key())
        plaintext = fernet.decrypt(settings.cookies_vault_path.read_bytes())
    except (InvalidToken, OSError):
        return None

    cookie_file = target_dir / "session_cookies.txt"
    cookie_file.write_bytes(plaintext)
    return cookie_file
