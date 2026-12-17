"""Unit tests for shared platform fallback cascades and friendly error mapping."""

from app.models.schemas import Platform
from app.services.ytdlp_extractor import (
    format_friendly_extraction_error,
    get_platform_ydl_attempts,
)


def test_platform_attempts_cover_youtube_fb_ig_pinterest():
    yt = get_platform_ydl_attempts(Platform.YOUTUBE, extra_base={"noplaylist": True})
    assert len(yt) == 4
    assert yt[1]["extractor_args"]["youtube"]["player_client"] == ["android_sdkless"]
    assert yt[2]["extractor_args"]["youtube"]["player_client"] == ["tv_downgraded"]

    fb = get_platform_ydl_attempts(Platform.FACEBOOK)
    assert len(fb) == 2 and "User-Agent" in fb[1]["http_headers"]

    ig = get_platform_ydl_attempts(Platform.INSTAGRAM)
    assert len(ig) == 2 and ig[0]["sleep_requests"] > 0

    pin = get_platform_ydl_attempts(Platform.PINTEREST)
    assert len(pin) == 2 and "User-Agent" in pin[1]["http_headers"]


def test_friendly_error_messages_guide_cookie_vault():
    yt_msg = format_friendly_extraction_error(
        Platform.YOUTUBE, "ERROR: [youtube] Failed to extract any player response"
    )
    assert "Encrypted Cookie Vault" in yt_msg

    ig_msg = format_friendly_extraction_error(
        Platform.INSTAGRAM, "ERROR: Login required to view this content"
    )
    assert "Encrypted Cookie Vault" in ig_msg

    fb_msg = format_friendly_extraction_error(
        Platform.FACEBOOK, "ERROR: [facebook] Cannot parse data"
    )
    assert "Encrypted Cookie Vault" in fb_msg
