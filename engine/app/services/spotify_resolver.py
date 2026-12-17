"""Spotify metadata extraction (API + zero-config /embed/ hydration parser) and YT Music precision matcher."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Optional

import httpx
import yt_dlp

from app.config import settings
from app.models.schemas import (
    CarouselItem,
    MediaKind,
    MediaManifest,
    Platform,
    SpotifyCandidate,
)
from app.services.cookie_vault import materialize_temp_cookies
from app.services.format_normalizer import normalize_formats
from app.services.url_parser import ParsedURL
from app.services.ytdlp_extractor import format_friendly_extraction_error, get_platform_ydl_attempts

_NEXT_DATA_RE = re.compile(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL | re.IGNORECASE
)
_BANNED_TITLE_TOKENS = ("slowed", "reverb", "8d audio", "karaoke", "nightcore", "instrumental", "cover")
_DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class SpotifyResolutionError(RuntimeError):
    """Raised when Spotify metadata or matching fails."""


async def _get_spotify_api_token() -> Optional[str]:
    if not settings.spotify_client_id or not settings.spotify_client_secret:
        return None
    creds = f"{settings.spotify_client_id}:{settings.spotify_client_secret}".encode("utf-8")
    b64 = base64.b64encode(creds).decode("ascii")
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            "https://accounts.spotify.com/api/token",
            headers={"Authorization": f"Basic {b64}"},
            data={"grant_type": "client_credentials"},
        )
        if resp.status_code == 200:
            return resp.json().get("access_token")
    return None


async def _fetch_spotify_via_api(kind: MediaKind, media_id: str, token: str) -> Optional[dict[str, Any]]:
    endpoint_map = {
        MediaKind.TRACK: f"https://api.spotify.com/v1/tracks/{media_id}",
        MediaKind.ALBUM: f"https://api.spotify.com/v1/albums/{media_id}",
        MediaKind.PLAYLIST: f"https://api.spotify.com/v1/playlists/{media_id}",
    }
    url = endpoint_map.get(kind)
    if not url:
        return None
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
        if resp.status_code == 200:
            return resp.json()
    return None


async def _fetch_spotify_embed_entity(kind: MediaKind, media_id: str) -> dict[str, Any]:
    """Parse Spotify's /embed/ hydration JSON for zero-config track, album, or playlist metadata."""
    type_slug = kind.value
    embed_url = f"https://open.spotify.com/embed/{type_slug}/{media_id}"
    headers = {"User-Agent": _DESKTOP_UA, "Accept-Language": "en-US,en;q=0.9"}

    async with httpx.AsyncClient(follow_redirects=True, timeout=12.0, headers=headers) as client:
        resp = await client.get(embed_url)
        if resp.status_code != 200:
            raise SpotifyResolutionError(f"Spotify embed returned HTTP {resp.status_code}.")

    match = _NEXT_DATA_RE.search(resp.text)
    if not match:
        raise SpotifyResolutionError("Could not locate Spotify embed metadata payload.")

    try:
        payload = json.loads(match.group(1))
        entity = payload["props"]["pageProps"]["state"]["data"]["entity"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise SpotifyResolutionError("Spotify embed structure changed or item is unavailable.") from exc

    return entity


def score_youtube_candidate(
    candidate: dict[str, Any],
    target_title: str,
    target_artists: list[str],
    target_duration_sec: Optional[float],
) -> SpotifyCandidate:
    """Score a YouTube Music search hit by duration proximity, channel authority, and title cleanliness."""
    cand_title = str(candidate.get("title") or "")
    cand_channel = str(candidate.get("channel") or candidate.get("uploader") or "")
    cand_dur = float(candidate.get("duration") or 0.0)
    video_id = str(candidate.get("id") or "")

    score = 55
    lower_cand = cand_title.lower()
    lower_target = target_title.lower()

    # 1. Duration delta scoring
    if target_duration_sec and cand_dur > 0:
        delta = abs(cand_dur - target_duration_sec)
        if delta <= 2.0:
            score += 30
        elif delta <= 5.0:
            score += 20
        elif delta <= 10.0:
            score += 5
        elif delta > 20.0:
            score -= 40

    # 2. Official / Topic channel bonus
    is_official = False
    if cand_channel.endswith(" - Topic") or "official" in cand_channel.lower():
        score += 15
        is_official = True
    elif target_artists and any(a.lower() in cand_channel.lower() for a in target_artists):
        score += 10
        is_official = True

    # 3. Title relevance & derivative penalty
    if lower_target in lower_cand:
        score += 8
    for banned in _BANNED_TITLE_TOKENS:
        if banned in lower_cand and banned not in lower_target:
            score -= 35
    if "live" in lower_cand and "live" not in lower_target:
        score -= 20

    clamped = max(0, min(100, score))
    return SpotifyCandidate(
        video_id=video_id,
        title=cand_title,
        channel=cand_channel,
        duration_sec=cand_dur,
        url=f"https://www.youtube.com/watch?v={video_id}",
        confidence=clamped,
        is_official=is_official,
    )


def _search_ytmusic_sync(query: str, limit: int = 5) -> list[dict[str, Any]]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "js_runtimes": settings.js_runtimes_config(),
        "remote_components": ["ejs:github"],
    }
    if settings.proxy_url:
        opts["proxy"] = settings.proxy_url
    with yt_dlp.YoutubeDL(opts) as ydl:
        res = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
        return list(res.get("entries") or []) if res else []


def _extract_yt_audio_formats_sync(video_url: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="sp_ck_") as tmp_ck:
        cookie_file = materialize_temp_cookies(Path(tmp_ck))
        first_err: Optional[Exception] = None
        for extra_opts in get_platform_ydl_attempts(Platform.YOUTUBE, extra_base={"noplaylist": True}):
            opts: dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "js_runtimes": settings.js_runtimes_config(),
                "remote_components": ["ejs:github"],
                **extra_opts,
            }
            if settings.proxy_url:
                opts["proxy"] = settings.proxy_url
            if cookie_file and cookie_file.exists():
                opts["cookiefile"] = str(cookie_file)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(video_url, download=False)
                    if info:
                        return ydl.sanitize_info(info)
            except Exception as exc:  # noqa: BLE001
                if first_err is None:
                    first_err = exc
                continue
        if first_err:
            raise SpotifyResolutionError(
                format_friendly_extraction_error(Platform.YOUTUBE, str(first_err))
            ) from first_err
    return {}


async def find_spotify_track_candidates(
    title: str,
    artists: list[str],
    duration_sec: Optional[float],
    isrc: Optional[str] = None,
) -> list[SpotifyCandidate]:
    """Search YouTube Music/YouTube by ISRC first, then Artist - Title, returning ranked candidates."""
    raw_hits: list[dict[str, Any]] = []
    if isrc:
        raw_hits = await asyncio.to_thread(_search_ytmusic_sync, isrc, 3)

    artist_str = ", ".join(artists)
    query = f"{artist_str} - {title} official audio".strip(" -")
    title_hits = await asyncio.to_thread(_search_ytmusic_sync, query, 5)

    seen_ids: set[str] = set()
    scored: list[SpotifyCandidate] = []
    for hit in raw_hits + title_hits:
        vid = str(hit.get("id") or "")
        if not vid or vid in seen_ids:
            continue
        seen_ids.add(vid)
        scored.append(score_youtube_candidate(hit, title, artists, duration_sec))

    scored.sort(key=lambda c: c.confidence, reverse=True)
    return scored[:5]


async def resolve_spotify_manifest(parsed: ParsedURL) -> MediaManifest:
    """Resolve Spotify Track, Album, or Playlist into a unified MediaManifest with matched audio formats."""
    token = await _get_spotify_api_token()
    api_data = await _fetch_spotify_via_api(parsed.kind, parsed.media_id, token) if token else None

    if parsed.kind == MediaKind.TRACK:
        if api_data:
            title = str(api_data["name"])
            artists = [a["name"] for a in api_data.get("artists", [])]
            album = str((api_data.get("album") or {}).get("name") or "")
            release_date = str((api_data.get("album") or {}).get("release_date") or "")
            duration_sec = float(api_data.get("duration_ms", 0)) / 1000.0
            isrc = (api_data.get("external_ids") or {}).get("isrc")
            images = (api_data.get("album") or {}).get("images") or []
            cover_url = images[0]["url"] if images else None
        else:
            entity = await _fetch_spotify_embed_entity(parsed.kind, parsed.media_id)
            title = str(entity.get("name") or entity.get("title") or "Spotify Track")
            artists = [a.get("name", "") for a in entity.get("artists") or [] if a.get("name")]
            if not artists and entity.get("subtitle"):
                artists = [s.strip() for s in str(entity["subtitle"]).split(",")]
            album = str(entity.get("albumName") or "")
            release_date = str(entity.get("releaseDate") or "")
            duration_sec = float(entity.get("duration") or 0) / 1000.0
            isrc = None
            visuals = ((entity.get("visualIdentity") or {}).get("image") or [])
            cover_url = visuals[0]["url"] if visuals else None

        candidates = await find_spotify_track_candidates(title, artists, duration_sec, isrc=isrc)
        if not candidates:
            raise SpotifyResolutionError(f"Could not find a clean audio match for '{title}'.")

        best = candidates[0]
        yt_info = await asyncio.to_thread(_extract_yt_audio_formats_sync, best.url)
        formats, recommended_id = normalize_formats(
            yt_info.get("formats") or [],
            duration_sec=duration_sec or yt_info.get("duration"),
            thumbnail_url=cover_url,
            audio_only_source=True,
        )
        spotify_meta = {
            "title": title,
            "artists": artists,
            "album": album,
            "release_date": release_date,
            "isrc": isrc,
            "cover_url": cover_url,
            "matched_video_id": best.video_id,
            "match_confidence": best.confidence,
        }
        return MediaManifest(
            canonical_url=parsed.canonical_url,
            original_url=parsed.original_url,
            platform=Platform.SPOTIFY,
            kind=MediaKind.TRACK,
            media_id=parsed.media_id,
            title=f"{', '.join(artists)} - {title}" if artists else title,
            uploader=", ".join(artists) or "Spotify",
            duration_sec=duration_sec or yt_info.get("duration"),
            thumbnail_url=cover_url,
            webpage_url=parsed.canonical_url,
            recommended_format_id=recommended_id,
            formats=formats,
            spotify_candidates=candidates,
            spotify_meta=spotify_meta,
            warnings=[
                f"Matched via YouTube Music ({best.confidence}% confidence: {best.title}). "
                "Spotify native streams are DRM-protected; full metadata & cover art are embedded automatically."
            ],
        )

    # Album or Playlist
    items: list[CarouselItem] = []
    title = "Spotify Collection"
    uploader = "Spotify"
    cover_url: Optional[str] = None

    if api_data:
        title = str(api_data.get("name") or title)
        images = api_data.get("images") or []
        cover_url = images[0]["url"] if images else None
        raw_tracks = (api_data.get("tracks") or {}).get("items") or []
        for idx, entry in enumerate(raw_tracks[: settings.max_playlist_items], start=1):
            track = entry.get("track") if "track" in entry else entry
            if not track:
                continue
            t_name = str(track.get("name") or f"Track {idx}")
            t_artists = [a["name"] for a in track.get("artists", [])]
            t_dur = float(track.get("duration_ms", 0)) / 1000.0
            t_id = str(track.get("id") or idx)
            t_album = str((track.get("album") or {}).get("name") or title)
            t_cover = ((track.get("album") or {}).get("images") or [{}])[0].get("url") or cover_url
            items.append(
                CarouselItem(
                    index=idx,
                    id=t_id,
                    title=f"{', '.join(t_artists)} - {t_name}" if t_artists else t_name,
                    kind="audio",
                    duration_sec=t_dur,
                    thumbnail_url=t_cover,
                    url=f"https://open.spotify.com/track/{t_id}",
                    spotify_meta={
                        "title": t_name,
                        "artists": t_artists,
                        "album": t_album,
                        "isrc": (track.get("external_ids") or {}).get("isrc"),
                        "cover_url": t_cover,
                    },
                )
            )
    else:
        entity = await _fetch_spotify_embed_entity(parsed.kind, parsed.media_id)
        title = str(entity.get("name") or entity.get("title") or title)
        uploader = str(entity.get("subtitle") or "Spotify")
        visuals = ((entity.get("visualIdentity") or {}).get("image") or [])
        cover_url = visuals[0]["url"] if visuals else None
        track_list = entity.get("trackList") or []
        for idx, trk in enumerate(track_list[: settings.max_playlist_items], start=1):
            t_title = str(trk.get("title") or f"Track {idx}")
            t_sub = str(trk.get("subtitle") or "")
            t_artists = [s.strip() for s in t_sub.split(",") if s.strip()]
            t_dur = float(trk.get("duration") or 0) / 1000.0
            uri = str(trk.get("uri") or "")
            t_id = uri.split(":")[-1] if ":" in uri else str(idx)
            items.append(
                CarouselItem(
                    index=idx,
                    id=t_id,
                    title=f"{t_sub} - {t_title}" if t_sub else t_title,
                    kind="audio",
                    duration_sec=t_dur,
                    thumbnail_url=cover_url,
                    url=f"https://open.spotify.com/track/{t_id}" if ":" in uri else None,
                    spotify_meta={
                        "title": t_title,
                        "artists": t_artists,
                        "album": title,
                        "cover_url": cover_url,
                    },
                )
            )

    # Standard audio formats for album/playlist download
    formats, recommended_id = normalize_formats(
        [{"format_id": "bestaudio", "ext": "opus", "acodec": "opus", "vcodec": "none", "abr": 160}],
        duration_sec=sum((i.duration_sec or 0) for i in items) or None,
        thumbnail_url=cover_url,
        audio_only_source=True,
    )
    return MediaManifest(
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        platform=Platform.SPOTIFY,
        kind=parsed.kind,
        media_id=parsed.media_id,
        title=title,
        uploader=uploader,
        thumbnail_url=cover_url,
        webpage_url=parsed.canonical_url,
        recommended_format_id=recommended_id,
        formats=formats,
        items=items,
        warnings=[
            f"Loaded {len(items)} tracks from Spotify. Each track is matched on YouTube Music with embedded cover art & ID3 tags."
        ],
    )
