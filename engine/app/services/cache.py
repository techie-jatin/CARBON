"""In-memory TTL cache for media analysis manifests."""

from __future__ import annotations

import time
from typing import Optional

from app.config import settings
from app.models.schemas import MediaManifest


class ManifestCache:
    """Thread-safe/async-friendly in-process TTL cache keyed by canonical URL."""

    def __init__(self, ttl_seconds: int = settings.analyze_cache_ttl_seconds) -> None:
        self._ttl = ttl_seconds
        self._store: dict[str, tuple[float, MediaManifest]] = {}

    def get(self, canonical_url: str) -> Optional[MediaManifest]:
        entry = self._store.get(canonical_url)
        if not entry:
            return None
        expires_at, manifest = entry
        if time.time() > expires_at:
            self._store.pop(canonical_url, None)
            return None
        return manifest.model_copy(update={"cached": True})

    def set(self, canonical_url: str, manifest: MediaManifest) -> None:
        self._prune_expired()
        self._store[canonical_url] = (time.time() + self._ttl, manifest)

    def clear(self) -> None:
        self._store.clear()

    def _prune_expired(self) -> None:
        now = time.time()
        expired = [k for k, (exp, _) in self._store.items() if now > exp]
        for k in expired:
            self._store.pop(k, None)


manifest_cache = ManifestCache()
