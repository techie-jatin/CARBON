"""URL extraction, canonicalization, platform detection, and hop-by-hop SSRF guard."""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import httpx

from app.config import settings
from app.models.schemas import MediaKind, Platform

_URL_EXTRACT_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
_SPOTIFY_URI_RE = re.compile(r"^spotify:(track|album|playlist):([A-Za-z0-9]+)$", re.IGNORECASE)
_PINTEREST_HOST_RE = re.compile(
    r"^(?:[a-z0-9-]+\.)?pinterest\.(?:[a-z]{2,3}|co\.[a-z]{2}|com\.[a-z]{2})$",
    re.IGNORECASE,
)
_PINTEREST_PIN_ID_RE = re.compile(r"/pin/(?:[\w-]+--)?(\d+)", re.IGNORECASE)

_ALLOWED_ROOT_DOMAINS: dict[str, Platform] = {
    "youtube.com": Platform.YOUTUBE,
    "youtu.be": Platform.YOUTUBE,
    "youtube-nocookie.com": Platform.YOUTUBE,
    "instagram.com": Platform.INSTAGRAM,
    "instagr.am": Platform.INSTAGRAM,
    "facebook.com": Platform.FACEBOOK,
    "fb.watch": Platform.FACEBOOK,
    "fb.com": Platform.FACEBOOK,
    "spotify.com": Platform.SPOTIFY,
    "spotify.link": Platform.SPOTIFY,
    "spoti.fi": Platform.SPOTIFY,
    "pin.it": Platform.PINTEREST,
}

_SHORTENER_HOSTS = {
    "youtu.be",
    "fb.watch",
    "spotify.link",
    "spoti.fi",
    "instagr.am",
    "pin.it",
}

_TRACKING_PARAMS = {
    "si",
    "pp",
    "feature",
    "igshid",
    "igsh",
    "fbclid",
    "rdid",
    "share_url",
    "epik",
    "mt",
    "sfo",
    "invite_code",
    "sender",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "context",
}


class UnsafeURLError(ValueError):
    """Raised when a URL fails domain allowlist or SSRF IP checks."""


@dataclass(frozen=True)
class ParsedURL:
    original_url: str
    canonical_url: str
    platform: Platform
    kind: MediaKind
    media_id: str


def extract_first_url(raw_text: str) -> str:
    """Extract the first valid http(s) URL or Spotify URI from pasted share text."""
    text = (raw_text or "").strip()
    if not text:
        raise UnsafeURLError("No URL provided.")

    spotify_match = _SPOTIFY_URI_RE.match(text)
    if spotify_match:
        kind, item_id = spotify_match.groups()
        return f"https://open.spotify.com/{kind.lower()}/{item_id}"

    match = _URL_EXTRACT_RE.search(text)
    if not match:
        raise UnsafeURLError("Could not find a valid http:// or https:// link.")
    return match.group(0).rstrip(".,;!?")


def match_allowed_platform(hostname: str) -> Platform:
    """Return Platform if hostname matches an explicit allowlisted domain or subdomain."""
    host = (hostname or "").lower().strip(".")
    if not host:
        return Platform.UNKNOWN

    for root, platform in _ALLOWED_ROOT_DOMAINS.items():
        if host == root or host.endswith(f".{root}"):
            return platform
    if _PINTEREST_HOST_RE.match(host):
        return Platform.PINTEREST
    return Platform.UNKNOWN


def assert_public_ip(hostname: str) -> None:
    """Resolve hostname DNS and reject loopback, private, link-local, or reserved IPs."""
    if not hostname:
        raise UnsafeURLError("Missing hostname.")

    try:
        addr_info = socket.getaddrinfo(hostname, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Could not resolve host '{hostname}'.") from exc

    if not addr_info:
        raise UnsafeURLError(f"No DNS records for host '{hostname}'.")

    for _, _, _, _, sockaddr in addr_info:
        ip_str = sockaddr[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise UnsafeURLError(f"Blocked non-public IP address resolved for '{hostname}'.")


def validate_url_security(url: str) -> Platform:
    """Validate URL scheme, allowlisted domain, and public DNS resolution."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeURLError("Only HTTP and HTTPS URLs are supported.")

    host = parsed.hostname or ""
    platform = match_allowed_platform(host)
    if platform == Platform.UNKNOWN:
        raise UnsafeURLError(
            f"Unsupported domain '{host}'. Supported platforms: YouTube, Instagram, Facebook, Spotify, Pinterest."
        )

    assert_public_ip(host)
    return platform


async def resolve_redirects_safely(url: str, max_hops: int = 5) -> str:
    """Expand short/share redirects hop-by-hop with SSRF validation on every hop."""
    current = url
    parsed = urlparse(current)
    host = (parsed.hostname or "").lower()
    is_share_path = "/share/" in parsed.path or host in _SHORTENER_HOSTS
    if not is_share_path:
        return current

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    }

    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=8.0,
        headers=headers,
        proxy=settings.proxy_url or None,
    ) as client:
        for _ in range(max_hops):
            validate_url_security(current)
            try:
                resp = await client.head(current)
                if resp.status_code in {405, 403}:
                    resp = await client.get(current)
            except httpx.HTTPError:
                break

            location = resp.headers.get("location")
            if not location or resp.status_code not in {301, 302, 303, 307, 308}:
                break

            next_url = location if location.startswith("http") else str(resp.url.join(location))
            validate_url_security(next_url)
            current = next_url

    return current


def canonicalize_url(url: str) -> ParsedURL:
    """Strip tracking parameters and classify platform, media kind, and canonical media ID."""
    platform = validate_url_security(url)
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.rstrip("/")
    qs = parse_qs(parsed.query)

    clean_qs = {k: v for k, v in qs.items() if k.lower() not in _TRACKING_PARAMS}

    if platform == Platform.YOUTUBE:
        kind = MediaKind.VIDEO
        media_id = ""
        if host == "youtu.be" or host.endswith(".youtu.be"):
            media_id = path.lstrip("/").split("/")[0]
            canonical = f"https://www.youtube.com/watch?v={media_id}"
        elif path.startswith("/shorts/"):
            kind = MediaKind.SHORT
            media_id = path.split("/")[2] if len(path.split("/")) > 2 else ""
            canonical = f"https://www.youtube.com/shorts/{media_id}"
        elif path.startswith("/live/"):
            media_id = path.split("/")[2] if len(path.split("/")) > 2 else ""
            canonical = f"https://www.youtube.com/watch?v={media_id}"
        elif path == "/playlist" and "list" in clean_qs:
            kind = MediaKind.PLAYLIST
            media_id = clean_qs["list"][0]
            canonical = f"https://www.youtube.com/playlist?list={media_id}"
        elif "v" in clean_qs:
            media_id = clean_qs["v"][0]
            keep = {"v": media_id}
            if "list" in clean_qs:
                keep["list"] = clean_qs["list"][0]
            canonical = f"https://www.youtube.com/watch?{urlencode(keep)}"
        else:
            media_id = path.strip("/") or "youtube"
            canonical = urlunparse(("https", "www.youtube.com", parsed.path, "", urlencode(clean_qs, doseq=True), ""))
        return ParsedURL(url, canonical, Platform.YOUTUBE, kind, media_id)

    if platform == Platform.INSTAGRAM:
        parts = [p for p in path.split("/") if p]
        kind = MediaKind.POST
        media_id = parts[-1] if parts else "instagram"
        if "reel" in parts or "reels" in parts:
            kind = MediaKind.REEL
            idx = parts.index("reel") if "reel" in parts else parts.index("reels")
            if idx + 1 < len(parts):
                media_id = parts[idx + 1]
            canonical = f"https://www.instagram.com/reel/{media_id}/"
        elif "p" in parts:
            idx = parts.index("p")
            if idx + 1 < len(parts):
                media_id = parts[idx + 1]
            canonical = f"https://www.instagram.com/p/{media_id}/"
        elif "tv" in parts:
            idx = parts.index("tv")
            if idx + 1 < len(parts):
                media_id = parts[idx + 1]
            canonical = f"https://www.instagram.com/tv/{media_id}/"
        else:
            canonical = urlunparse(("https", "www.instagram.com", parsed.path, "", "", ""))
        return ParsedURL(url, canonical, Platform.INSTAGRAM, kind, media_id)

    if platform == Platform.FACEBOOK:
        kind = MediaKind.REEL if "/reel/" in path else MediaKind.VIDEO
        media_id = clean_qs.get("v", [""])[0] or path.split("/")[-1] or "facebook"
        canonical_query = urlencode(clean_qs, doseq=True)
        canonical = urlunparse(("https", host if "facebook.com" in host else "www.facebook.com", parsed.path, "", canonical_query, ""))
        return ParsedURL(url, canonical, Platform.FACEBOOK, kind, media_id)

    if platform == Platform.SPOTIFY:
        parts = [p for p in path.split("/") if p]
        # Handle localized URLs like /intl-en/track/<id>
        if parts and parts[0].startswith("intl-"):
            parts = parts[1:]
        spot_type = parts[0] if parts else "track"
        media_id = parts[1] if len(parts) > 1 else "spotify"
        kind_map = {
            "track": MediaKind.TRACK,
            "album": MediaKind.ALBUM,
            "playlist": MediaKind.PLAYLIST,
        }
        kind = kind_map.get(spot_type, MediaKind.TRACK)
        canonical = f"https://open.spotify.com/{spot_type}/{media_id}"
        return ParsedURL(url, canonical, Platform.SPOTIFY, kind, media_id)

    if platform == Platform.PINTEREST:
        pin_match = _PINTEREST_PIN_ID_RE.search(parsed.path)
        if pin_match:
            media_id = pin_match.group(1)
            canonical = f"https://www.pinterest.com/pin/{media_id}/"
        else:
            parts = [p for p in path.split("/") if p]
            media_id = parts[-1] if parts else "pinterest"
            canonical = urlunparse(("https", "www.pinterest.com", parsed.path, "", "", ""))
        return ParsedURL(url, canonical, Platform.PINTEREST, MediaKind.PIN, media_id)

    raise UnsafeURLError("Unsupported platform.")


async def analyze_and_canonicalize_url(raw_text: str) -> ParsedURL:
    """Full entry point: extract URL, validate security, expand short links, and canonicalize."""
    extracted = extract_first_url(raw_text)
    validate_url_security(extracted)
    resolved = await resolve_redirects_safely(extracted)
    return canonicalize_url(resolved)
