"""Background TTL sweeper for ephemeral job temp directories."""

from __future__ import annotations

import asyncio
import shutil
import time
from pathlib import Path

from app.config import settings


def purge_expired_jobs(temp_dir: Path = settings.temp_dir, ttl_seconds: int = settings.job_ttl_seconds) -> int:
    """Delete temp job directories older than ttl_seconds. Returns count removed."""
    if not temp_dir.exists():
        return 0
    now = time.time()
    removed = 0
    for child in temp_dir.iterdir():
        if not child.is_dir():
            continue
        try:
            age = now - child.stat().st_mtime
            if age > ttl_seconds:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


async def cleanup_loop(stop_event: asyncio.Event) -> None:
    """Periodically sweep expired job artifacts without blocking the event loop."""
    while not stop_event.is_set():
        await asyncio.to_thread(purge_expired_jobs)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=60.0)
        except asyncio.TimeoutError:
            continue
