"""System health, tool diagnostics, yt-dlp self-updater, and encrypted cookie vault routes."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys

import yt_dlp
from fastapi import APIRouter
from pydantic import BaseModel

from app.config import settings
from app.services.cache import manifest_cache
from app.services.cookie_vault import clear_cookies, has_cookies, save_cookies_text
from app.services.download_manager import download_manager

router = APIRouter(prefix="/api/system", tags=["system"])


class CookiesPayload(BaseModel):
    cookies_txt: str


@router.get("/health")
async def system_health() -> dict:
    """Report engine readiness, binaries, free disk space, and active workers."""
    free_bytes = shutil.disk_usage(settings.temp_dir).free
    return {
        "status": "ok",
        "yt_dlp_version": yt_dlp.version.__version__,
        "binaries": {
            "ffmpeg": settings.find_binary("ffmpeg") is not None,
            "ffprobe": settings.find_binary("ffprobe") is not None,
            "aria2c": settings.find_binary("aria2c") is not None,
            "deno": settings.find_binary("deno") is not None,
            "node": settings.find_binary("node") is not None,
        },
        "active_workers": download_manager.active_worker_count(),
        "max_concurrent_jobs": settings.max_concurrent_jobs,
        "free_disk_gb": round(free_bytes / (1024**3), 2),
        "cookies_configured": has_cookies(),
        "proxy_configured": bool(settings.proxy_url),
    }


@router.post("/cookies")
async def upload_cookies(payload: CookiesPayload) -> dict:
    """Encrypt and store user-provided cookies.txt for gated IG/YT media."""
    text = payload.cookies_txt.strip()
    if not text:
        clear_cookies()
        manifest_cache.clear()
        return {"cookies_configured": False}
    save_cookies_text(text)
    manifest_cache.clear()
    return {"cookies_configured": True}


@router.delete("/cookies")
async def delete_cookies() -> dict:
    """Clear stored encrypted cookies."""
    clear_cookies()
    manifest_cache.clear()
    return {"cookies_configured": False}


@router.post("/update-ytdlp")
async def update_ytdlp() -> dict:
    """Run pip upgrade for yt-dlp nightly to keep platform extractors fresh."""
    def _run() -> tuple[int, str]:
        res = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-U", "--pre", "yt-dlp"],
            capture_output=True,
            text=True,
            check=False,
        )
        return res.returncode, (res.stdout or res.stderr)[-400:]

    code, tail = await asyncio.to_thread(_run)
    return {"ok": code == 0, "output": tail}
