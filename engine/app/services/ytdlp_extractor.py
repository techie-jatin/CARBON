"""In-process yt-dlp extractor with multi-client cascade, IG image/carousel fallback, and FB mobile UA fallback."""

from __future__ import annotations

import asyncio
import html
import re
import tempfile
from pathlib import Path
from typing import Any, Optional

import httpx
import yt_dlp

from app.config import settings
from app.models.schemas import (
    CarouselItem,
    FormatCategory,
    FormatOption,
    MediaKind,
    MediaManifest,
    Platform,
)
from app.services.cookie_vault import materialize_temp_cookies
from app.services.format_normalizer import (
    normalize_chapters,
    normalize_formats,
    normalize_subtitles,
)
from app.services.url_parser import ParsedURL

_MOBILE_SAFARI_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)
_DESKTOP_CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class ExtractionError(RuntimeError):
    """Raised when media metadata cannot be extracted from a supported platform."""


def get_platform_ydl_attempts(platform: Platform, extra_base: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Return ordered yt-dlp fallback option dicts shared by extraction and download phases."""
    base = dict(extra_base or {})
    if platform == Platform.YOUTUBE:
        return [
            {**base},
            {**base, "extractor_args": {"youtube": {"player_client": ["android_sdkless"]}}},
            {**base, "extractor_args": {"youtube": {"player_client": ["tv_downgraded"]}}},
            {**base, "extractor_args": {"youtube": {"player_client": ["tv_simply", "android_vr"]}}},
        ]
    if platform == Platform.FACEBOOK:
        return [
            {**base},
            {**base, "http_headers": {"User-Agent": _MOBILE_SAFARI_UA}},
        ]
    if platform == Platform.INSTAGRAM:
        return [
            {**base, "sleep_requests": 1.5},
            {**base, "http_headers": {"User-Agent": _MOBILE_SAFARI_UA}, "sleep_requests": 2.0},
        ]
    if platform == Platform.PINTEREST:
        return [
            {**base},
            {**base, "http_headers": {"User-Agent": _MOBILE_SAFARI_UA}},
        ]
    return [base]


def format_friendly_extraction_error(platform: Platform, raw_msg: str) -> str:
    """Translate raw yt-dlp bot/login/parse errors into actionable user-facing messages."""
    lower_msg = raw_msg.lower()
    if platform == Platform.INSTAGRAM and (
        "login" in lower_msg
        or "404" in lower_msg
        or "empty" in lower_msg
        or "checkpoint" in lower_msg
        or "rate-limit" in lower_msg
    ):
        return (
            "Instagram blocked anonymous extraction for this link. "
            "Add a secondary account cookies.txt in Engine & Cookies -> Encrypted Cookie Vault to unlock it."
        )
    if platform == Platform.FACEBOOK and (
        "cannot parse" in lower_msg or "login" in lower_msg or "no video formats" in lower_msg
    ):
        return (
            "Facebook blocked or changed formatting for this link. "
            "Ensure the video is public, or add Facebook cookies.txt in Engine & Cookies -> Encrypted Cookie Vault."
        )
    if platform == Platform.YOUTUBE and (
        "player response" in lower_msg or "sign in" in lower_msg or "bot" in lower_msg
    ):
        return (
            "YouTube blocked extraction on this server IP (player response / bot check). "
            "Add YouTube cookies.txt in Engine & Cookies -> Encrypted Cookie Vault to unlock it."
        )
    return raw_msg


def _base_ydl_opts(cookie_file: Optional[Path] = None, extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "socket_timeout": 20,
        "retries": 3,
        "js_runtimes": settings.js_runtimes_config(),
        "remote_components": ["ejs:github"],
        "http_headers": {"User-Agent": _DESKTOP_CHROME_UA},
    }
    if settings.proxy_url:
        opts["proxy"] = settings.proxy_url
    if cookie_file and cookie_file.exists():
        opts["cookiefile"] = str(cookie_file)
    if extra:
        opts.update(extra)
    return opts


def _extract_sync(url: str, opts: dict[str, Any]) -> dict[str, Any]:
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info:
            raise ExtractionError("Extractor returned empty metadata.")
        return ydl.sanitize_info(info)


async def _instagram_embed_fallback(parsed: ParsedURL) -> Optional[MediaManifest]:
    """Fallback parser for Instagram photo posts or carousels when yt-dlp rejects photo-only media."""
    embed_url = f"{parsed.canonical_url.rstrip('/')}/embed/captioned/"
    headers = {"User-Agent": _DESKTOP_CHROME_UA, "Accept-Language": "en-US,en;q=0.9"}

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=12.0,
        headers=headers,
        proxy=settings.proxy_url or None,
    ) as client:
        try:
            resp = await client.get(embed_url)
            if resp.status_code != 200:
                resp = await client.get(parsed.canonical_url)
        except httpx.HTTPError:
            return None

    body = resp.text
    # Extract media URLs from Instagram embed markup
    video_urls = re.findall(r'"video_url":"(https:[^"]+)"', body)
    img_urls = re.findall(r'class="EmbeddedMediaImage"[^>]+src="([^"]+)"', body)
    if not img_urls:
        img_urls = re.findall(r'<meta\s+property="og:image"\s+content="([^"]+)"', body)

    title_match = re.search(r'<meta\s+property="og:title"\s+content="([^"]+)"', body)
    caption_match = re.search(r'class="Caption"[^>]*>.*?<br\s*/?>(.*?)</div>', body, re.DOTALL)
    raw_title = (
        html.unescape(title_match.group(1))
        if title_match
        else (re.sub(r"<[^>]+>", "", html.unescape(caption_match.group(1))).strip() if caption_match else "Instagram Post")
    )
    title = raw_title[:140] or "Instagram Post"

    items: list[CarouselItem] = []
    formats: list[FormatOption] = []
    seen_urls: set[str] = set()

    for vurl in video_urls:
        clean_v = vurl.encode("utf-8").decode("unicode_escape").replace("\\/", "/")
        if clean_v in seen_urls:
            continue
        seen_urls.add(clean_v)
        idx = len(items) + 1
        opt = FormatOption(
            format_id=f"ig_direct_vid_{idx}",
            category=FormatCategory.VIDEO_AUDIO,
            label=f"Slide {idx} · Video (MP4)",
            sublabel="MP4 · Direct Stream",
            container="mp4",
            direct_url=clean_v,
            quality_rank=800 - idx,
        )
        items.append(
            CarouselItem(
                index=idx,
                id=f"{parsed.media_id}_{idx}",
                title=f"Video Slide {idx}",
                kind="video",
                url=clean_v,
                formats=[opt],
            )
        )
        if idx == 1:
            formats.append(opt)

    for iurl in img_urls:
        clean_i = html.unescape(iurl).replace("\\/", "/")
        if clean_i in seen_urls:
            continue
        seen_urls.add(clean_i)
        idx = len(items) + 1
        opt = FormatOption(
            format_id=f"ig_direct_img_{idx}",
            category=FormatCategory.ASSET,
            label=f"Slide {idx} · Full-Res Image (JPG)",
            sublabel="JPG · Original Resolution",
            container="jpg",
            direct_url=clean_i,
            quality_rank=500 - idx,
        )
        items.append(
            CarouselItem(
                index=idx,
                id=f"{parsed.media_id}_{idx}",
                title=f"Photo Slide {idx}",
                kind="image",
                thumbnail_url=clean_i,
                url=clean_i,
                formats=[opt],
            )
        )
        formats.append(opt)

    if not items:
        return None

    kind = MediaKind.CAROUSEL if len(items) > 1 else parsed.kind
    return MediaManifest(
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        platform=Platform.INSTAGRAM,
        kind=kind,
        media_id=parsed.media_id,
        title=title,
        thumbnail_url=items[0].thumbnail_url,
        webpage_url=parsed.canonical_url,
        recommended_format_id=formats[0].format_id if formats else None,
        formats=formats,
        items=items,
        warnings=(
            ["Extracted via Instagram embed parser. Add session cookies in Settings for private/restricted content."]
            if not video_urls
            else []
        ),
    )


async def _pinterest_html_fallback(parsed: ParsedURL) -> Optional[MediaManifest]:
    """Extract Pinterest high-res original images, GIFs, or video URLs when yt-dlp rejects photo-only pins."""
    headers = {"User-Agent": _DESKTOP_CHROME_UA, "Accept-Language": "en-US,en;q=0.9"}
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=12.0,
        headers=headers,
        proxy=settings.proxy_url or None,
    ) as client:
        try:
            resp = await client.get(parsed.canonical_url)
            if resp.status_code != 200:
                return None
        except httpx.HTTPError:
            return None

    body = resp.text.replace("\\/", "/").replace("\\u002F", "/")
    title_match = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', body)
    if not title_match:
        title_match = re.search(r"<title>(.*?)</title>", body, re.DOTALL)
    title = html.unescape(title_match.group(1)).strip()[:140] if title_match else f"Pinterest Pin {parsed.media_id}"

    # Look for MP4 streams and original-resolution pinimg assets
    mp4_matches = re.findall(r'https://v\d*\.pinimg\.com/videos/[^\s"\'\\<>]+\.mp4', body)
    og_video_match = re.search(r'<meta[^>]+property="og:video(?::url)?"[^>]+content="([^"]+)"', body)
    if og_video_match:
        mp4_matches.append(html.unescape(og_video_match.group(1)))
    orig_imgs = re.findall(
        r'https://i\.pinimg\.com/originals/[^\s"\'\\<>]+\.(?:jpg|jpeg|png|webp|gif)',
        body,
        re.IGNORECASE,
    )
    og_img_match = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', body)

    formats: list[FormatOption] = []
    seen_urls: set[str] = set()
    thumb_url: Optional[str] = None

    for idx, vurl in enumerate(mp4_matches, start=1):
        if vurl in seen_urls:
            continue
        seen_urls.add(vurl)
        formats.append(
            FormatOption(
                format_id=f"pin_mp4_{idx}",
                category=FormatCategory.VIDEO_AUDIO,
                label=f"Pinterest Video ({idx})" if len(mp4_matches) > 1 else "Pinterest Video (HD)",
                sublabel="MP4 · Direct Stream",
                container="mp4",
                direct_url=vurl,
                quality_rank=900 - idx,
            )
        )

    for idx, iurl in enumerate(orig_imgs, start=1):
        if iurl in seen_urls:
            continue
        seen_urls.add(iurl)
        if thumb_url is None:
            thumb_url = iurl
        ext = iurl.rsplit(".", 1)[-1].lower()
        formats.append(
            FormatOption(
                format_id=f"pin_orig_{idx}",
                category=FormatCategory.ASSET,
                label=f"Original Pin ({ext.upper()})" if idx == 1 else f"Pin Asset {idx} ({ext.upper()})",
                sublabel=f"{ext.upper()} · Full Original Resolution",
                container=ext,
                direct_url=iurl,
                quality_rank=700 - idx,
            )
        )

    if not formats and og_img_match:
        og_img = html.unescape(og_img_match.group(1))
        thumb_url = og_img
        ext = og_img.rsplit(".", 1)[-1].split("?")[0].lower()
        if ext not in {"jpg", "jpeg", "png", "webp", "gif"}:
            ext = "jpg"
        formats.append(
            FormatOption(
                format_id="pin_og_img",
                category=FormatCategory.ASSET,
                label=f"Pin Image ({ext.upper()})",
                sublabel=f"{ext.upper()} · Direct Image",
                container=ext,
                direct_url=og_img,
                quality_rank=600,
            )
        )

    if not formats:
        return None

    return MediaManifest(
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        platform=Platform.PINTEREST,
        kind=MediaKind.PIN,
        media_id=parsed.media_id,
        title=title or f"Pinterest Pin {parsed.media_id}",
        thumbnail_url=thumb_url or (og_img_match.group(1) if og_img_match else None),
        webpage_url=parsed.canonical_url,
        recommended_format_id=formats[0].format_id,
        formats=formats,
    )


async def _facebook_html_fallback(parsed: ParsedURL) -> Optional[MediaManifest]:
    """Fallback HTML/JSON parser for public Facebook Watch/Reels when yt-dlp fails with parse errors."""
    headers = {"User-Agent": _DESKTOP_CHROME_UA, "Accept-Language": "en-US,en;q=0.9"}
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=12.0,
        headers=headers,
        proxy=settings.proxy_url or None,
    ) as client:
        try:
            resp = await client.get(parsed.canonical_url)
            if resp.status_code != 200:
                return None
        except httpx.HTTPError:
            return None

    body = resp.text.replace("\\/", "/").replace("\\u002F", "/")
    hd_urls = re.findall(r'"(?:browser_native_hd_url|playable_url_quality_hd)":"(https:[^"]+)"', body)
    sd_urls = re.findall(r'"(?:browser_native_sd_url|playable_url)":"(https:[^"]+)"', body)
    og_video = re.search(r'<meta[^>]+property="og:video(?::url)?"[^>]+content="([^"]+)"', body)
    if og_video:
        sd_urls.append(html.unescape(og_video.group(1)))

    title_match = re.search(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', body)
    title = html.unescape(title_match.group(1)).strip()[:140] if title_match else f"Facebook Video {parsed.media_id}"
    thumb_match = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', body)
    thumb_url = html.unescape(thumb_match.group(1)) if thumb_match else None

    formats: list[FormatOption] = []
    seen: set[str] = set()
    for is_hd, urls in ((True, hd_urls), (False, sd_urls)):
        for raw_u in urls:
            clean_u = raw_u.encode("utf-8").decode("unicode_escape").replace("\\/", "/")
            if clean_u in seen:
                continue
            seen.add(clean_u)
            formats.append(
                FormatOption(
                    format_id=f"fb_direct_{'hd' if is_hd else 'sd'}_{len(formats)+1}",
                    category=FormatCategory.VIDEO_AUDIO,
                    label="Facebook HD (MP4)" if is_hd else "Facebook SD (MP4)",
                    sublabel="MP4 · Direct Stream",
                    container="mp4",
                    height=720 if is_hd else 480,
                    direct_url=clean_u,
                    quality_rank=800 if is_hd else 500,
                )
            )

    if not formats:
        return None

    return MediaManifest(
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        platform=Platform.FACEBOOK,
        kind=parsed.kind,
        media_id=parsed.media_id,
        title=title or "Facebook Video",
        thumbnail_url=thumb_url,
        webpage_url=parsed.canonical_url,
        recommended_format_id=formats[0].format_id,
        formats=formats,
    )


async def extract_with_ytdlp(parsed: ParsedURL) -> MediaManifest:
    """Extract media metadata and normalized formats for YouTube, Instagram, Facebook, and Pinterest."""
    warnings: list[str] = []

    with tempfile.TemporaryDirectory(prefix="ext_ck_") as tmp_ck:
        cookie_file = materialize_temp_cookies(Path(tmp_ck))
        info: Optional[dict[str, Any]] = None
        first_error: Optional[Exception] = None
        last_error: Optional[Exception] = None

        extra_base: dict[str, Any] = {}
        if parsed.platform == Platform.YOUTUBE:
            extra_base = (
                {"extract_flat": "in_playlist", "playlistend": settings.max_playlist_items}
                if parsed.kind == MediaKind.PLAYLIST
                else {"noplaylist": True}
            )
        attempts = get_platform_ydl_attempts(parsed.platform, extra_base=extra_base)

        for extra_opts in attempts:
            try:
                opts = _base_ydl_opts(cookie_file=cookie_file, extra=extra_opts)
                info = await asyncio.to_thread(_extract_sync, parsed.canonical_url, opts)
                break
            except Exception as exc:  # noqa: BLE001
                if first_error is None:
                    first_error = exc
                last_error = exc
                continue

    # Instagram photo-post / mixed-carousel fallback
    if info is None and parsed.platform == Platform.INSTAGRAM:
        fallback_manifest = await _instagram_embed_fallback(parsed)
        if fallback_manifest is not None:
            return fallback_manifest

    # Pinterest photo/GIF/video HTML fallback
    if info is None and parsed.platform == Platform.PINTEREST:
        pin_manifest = await _pinterest_html_fallback(parsed)
        if pin_manifest is not None:
            return pin_manifest

    # Facebook Watch/Reels HTML fallback
    if info is None and parsed.platform == Platform.FACEBOOK:
        fb_manifest = await _facebook_html_fallback(parsed)
        if fb_manifest is not None:
            return fb_manifest

    if info is None:
        raw_err = first_error or last_error
        msg = format_friendly_extraction_error(
            parsed.platform,
            str(raw_err) if raw_err else "Extraction failed.",
        )
        raise ExtractionError(msg)

    # Handle Playlists & Carousels (entries present)
    entries = info.get("entries")
    if isinstance(entries, list) and entries:
        items: list[CarouselItem] = []
        is_yt_playlist = parsed.platform == Platform.YOUTUBE and parsed.kind == MediaKind.PLAYLIST
        for idx, entry in enumerate(entries[: settings.max_playlist_items], start=1):
            if not entry:
                continue
            entry_url = entry.get("webpage_url") or entry.get("url")
            entry_formats: list[FormatOption] = []
            if entry.get("formats"):
                entry_formats, _ = normalize_formats(
                    entry.get("formats") or [],
                    duration_sec=entry.get("duration"),
                    thumbnail_url=entry.get("thumbnail"),
                )
            elif entry.get("url") and str(entry.get("ext", "")).lower() in {"jpg", "jpeg", "png", "webp"}:
                entry_formats = [
                    FormatOption(
                        format_id=f"slide_img_{idx}",
                        category=FormatCategory.ASSET,
                        label=f"Slide {idx} · Image",
                        sublabel="JPG · Original",
                        container=str(entry.get("ext") or "jpg").lower(),
                        direct_url=entry.get("url"),
                        quality_rank=500 - idx,
                    )
                ]
            kind_str = "image" if (entry.get("vcodec") == "none" and not entry.get("acodec")) else "video"
            items.append(
                CarouselItem(
                    index=idx,
                    id=str(entry.get("id") or idx),
                    title=str(entry.get("title") or f"Item {idx}"),
                    kind=kind_str,
                    duration_sec=entry.get("duration"),
                    thumbnail_url=entry.get("thumbnail") or (entry.get("thumbnails") or [{}])[-1].get("url"),
                    url=entry_url,
                    formats=entry_formats,
                )
            )

        # Provide batch preset formats for playlists / carousels
        batch_formats = [
            FormatOption(
                format_id="batch_best_mp4",
                category=FormatCategory.VIDEO_AUDIO,
                label="Best Quality (MP4)",
                sublabel="Highest available MP4 per item",
                container="mp4",
                is_adaptive_mux=True,
                quality_rank=1000,
            ),
            FormatOption(
                format_id="aud_mp3_320",
                category=FormatCategory.AUDIO_ONLY,
                label="MP3 · 320 kbps",
                sublabel="All items extracted to 320k MP3",
                container="mp3",
                audio_bitrate_kbps=320,
                requires_audio_transcode=True,
                transcode_target="mp3",
                quality_rank=950,
            ),
        ]
        first_formats = items[0].formats if (items and items[0].formats) else batch_formats
        return MediaManifest(
            canonical_url=parsed.canonical_url,
            original_url=parsed.original_url,
            platform=parsed.platform,
            kind=MediaKind.PLAYLIST if is_yt_playlist else MediaKind.CAROUSEL,
            media_id=str(info.get("id") or parsed.media_id),
            title=str(info.get("title") or f"{parsed.platform.value.title()} Collection"),
            uploader=info.get("uploader") or info.get("channel"),
            thumbnail_url=info.get("thumbnail") or (items[0].thumbnail_url if items else None),
            webpage_url=info.get("webpage_url") or parsed.canonical_url,
            recommended_format_id=first_formats[0].format_id if first_formats else "batch_best_mp4",
            formats=first_formats if not is_yt_playlist else batch_formats,
            items=items,
            warnings=warnings,
        )

    # Single Video / Reel / Short / Post
    duration = info.get("duration")
    thumbnail = info.get("thumbnail")
    raw_formats = info.get("formats") or []
    # Some extractors place a single direct URL on top-level `url` without `formats`
    if not raw_formats and info.get("url"):
        raw_formats = [
            {
                "format_id": "direct_0",
                "url": info["url"],
                "ext": info.get("ext") or "mp4",
                "vcodec": info.get("vcodec") or "h264",
                "acodec": info.get("acodec") or "aac",
                "width": info.get("width"),
                "height": info.get("height"),
                "fps": info.get("fps"),
                "tbr": info.get("tbr"),
            }
        ]

    formats, recommended_id = normalize_formats(
        raw_formats,
        duration_sec=duration,
        thumbnail_url=thumbnail,
    )
    subtitles = normalize_subtitles(info)
    chapters = normalize_chapters(info)

    return MediaManifest(
        canonical_url=parsed.canonical_url,
        original_url=parsed.original_url,
        platform=parsed.platform,
        kind=parsed.kind,
        media_id=str(info.get("id") or parsed.media_id),
        title=str(info.get("title") or "Untitled Media"),
        uploader=info.get("uploader") or info.get("channel"),
        duration_sec=duration,
        thumbnail_url=thumbnail,
        webpage_url=info.get("webpage_url") or parsed.canonical_url,
        recommended_format_id=recommended_id,
        formats=formats,
        subtitles=subtitles,
        chapters=chapters,
        warnings=warnings,
    )
