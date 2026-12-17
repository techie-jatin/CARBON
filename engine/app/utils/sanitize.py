"""Filename sanitization and formatting utilities."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_UNSAFE_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_filename(name: str, max_length: int = 120, fallback: str = "media_download") -> str:
    """Return a cross-platform safe filename stem without path traversal or OS-reserved names."""
    if not name:
        return fallback

    normalized = unicodedata.normalize("NFKC", name)
    cleaned = _UNSAFE_CHARS_RE.sub(" ", normalized)
    # Strip path traversal fragments and trailing dots/spaces (invalid on Windows)
    cleaned = cleaned.replace("..", " ")
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip(" .")

    if not cleaned:
        return fallback

    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip(" .")

    if cleaned.upper() in _WINDOWS_RESERVED:
        cleaned = f"_{cleaned}"

    return cleaned or fallback


def format_bytes(num_bytes: Optional[int]) -> str:
    """Format byte count into human-readable units."""
    if not num_bytes or num_bytes <= 0:
        return "—"
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"
