"""Unit tests for URL extraction, platform classification, canonicalization, and SSRF protection."""

import pytest

from app.models.schemas import MediaKind, Platform
from app.services.url_parser import (
    UnsafeURLError,
    assert_public_ip,
    canonicalize_url,
    extract_first_url,
)


def test_extract_first_url_from_share_text():
    raw = "Check out this reel! https://www.instagram.com/reel/C8abc123/?igsh=xyz123"
    assert extract_first_url(raw) == "https://www.instagram.com/reel/C8abc123/?igsh=xyz123"


def test_extract_spotify_uri():
    assert extract_first_url("spotify:track:4uLU6hMCjMI75M1A2tKUQC") == (
        "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"
    )


def test_canonicalize_youtube_variants():
    p1 = canonicalize_url("https://youtu.be/dQw4w9WgXcQ?si=tracking123")
    assert p1.platform == Platform.YOUTUBE
    assert p1.kind == MediaKind.VIDEO
    assert p1.canonical_url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    p2 = canonicalize_url("https://www.youtube.com/shorts/abc123xyz?feature=share")
    assert p2.kind == MediaKind.SHORT
    assert p2.canonical_url == "https://www.youtube.com/shorts/abc123xyz"

    p3 = canonicalize_url("https://www.youtube.com/playlist?list=PL123456&si=track")
    assert p3.kind == MediaKind.PLAYLIST
    assert p3.canonical_url == "https://www.youtube.com/playlist?list=PL123456"


def test_canonicalize_instagram_and_facebook_and_spotify():
    ig = canonicalize_url("https://www.instagram.com/p/C8xyz/?utm_source=ig_web_copy_link")
    assert ig.platform == Platform.INSTAGRAM
    assert ig.canonical_url == "https://www.instagram.com/p/C8xyz/"

    fb = canonicalize_url("https://www.facebook.com/watch/?v=123456789&fbclid=abc")
    assert fb.platform == Platform.FACEBOOK
    assert fb.media_id == "123456789"
    assert "fbclid" not in fb.canonical_url

    sp = canonicalize_url("https://open.spotify.com/intl-en/track/4uLU6hMCjMI75M1A2tKUQC?si=999")
    assert sp.platform == Platform.SPOTIFY
    assert sp.kind == MediaKind.TRACK
    assert sp.canonical_url == "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"

    pin = canonicalize_url("https://in.pinterest.com/pin/aesthetic-art--987654321012345/?epik=track123")
    assert pin.platform == Platform.PINTEREST
    assert pin.kind == MediaKind.PIN
    assert pin.media_id == "987654321012345"
    assert pin.canonical_url == "https://www.pinterest.com/pin/987654321012345/"

    pinit = canonicalize_url("https://pin.it/3AbCdEf")
    assert pinit.platform == Platform.PINTEREST


def test_ssrf_blocks_disallowed_and_localhost():
    with pytest.raises(UnsafeURLError):
        canonicalize_url("http://127.0.0.1:8000/secret")

    with pytest.raises(UnsafeURLError):
        canonicalize_url("https://evil-internal.local/watch?v=1")

    with pytest.raises(UnsafeURLError):
        assert_public_ip("localhost")
