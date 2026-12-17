"""API routes for URL analysis (single and bulk)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException

from app.models.schemas import AnalyzeRequest, BulkAnalyzeRequest, MediaManifest, Platform
from app.services.cache import manifest_cache
from app.services.spotify_resolver import SpotifyResolutionError, resolve_spotify_manifest
from app.services.url_parser import UnsafeURLError, analyze_and_canonicalize_url
from app.services.ytdlp_extractor import ExtractionError, extract_with_ytdlp

router = APIRouter(prefix="/api", tags=["analyze"])


async def analyze_single_url(raw_url: str) -> MediaManifest:
    """Validate, canonicalize, cache-lookup, and extract full MediaManifest."""
    parsed = await analyze_and_canonicalize_url(raw_url)
    cached = manifest_cache.get(parsed.canonical_url)
    if cached:
        return cached

    if parsed.platform == Platform.SPOTIFY:
        manifest = await resolve_spotify_manifest(parsed)
    else:
        manifest = await extract_with_ytdlp(parsed)

    manifest_cache.set(parsed.canonical_url, manifest)
    return manifest


@router.post("/analyze", response_model=MediaManifest)
async def analyze_endpoint(req: AnalyzeRequest) -> MediaManifest:
    """Analyze a single YouTube, Instagram, Facebook, or Spotify URL."""
    try:
        return await analyze_single_url(req.url)
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (ExtractionError, SpotifyResolutionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Analysis error: {exc}") from exc


@router.post("/analyze/bulk")
async def bulk_analyze_endpoint(req: BulkAnalyzeRequest) -> dict[str, Any]:
    """Concurrently analyze multiple mixed-platform URLs (capped at 50)."""
    sem = asyncio.Semaphore(4)

    async def process_one(raw_url: str) -> dict[str, Any]:
        async with sem:
            try:
                manifest = await analyze_single_url(raw_url)
                return {"url": raw_url, "ok": True, "manifest": manifest.model_dump(mode="json")}
            except Exception as exc:  # noqa: BLE001
                return {"url": raw_url, "ok": False, "error": str(exc)}

    results = await asyncio.gather(*(process_one(u) for u in req.urls))
    return {"results": results}
