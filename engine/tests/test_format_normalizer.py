"""Unit tests for format normalization, quality sorting, and size estimation."""

from app.models.schemas import FormatCategory
from app.services.format_normalizer import normalize_formats


def test_normalize_formats_orders_highest_quality_first():
    raw_formats = [
        {"format_id": "18", "ext": "mp4", "height": 360, "width": 640, "fps": 30, "vcodec": "avc1", "acodec": "mp4a.40.2", "tbr": 500},
        {"format_id": "137", "ext": "mp4", "height": 1080, "width": 1920, "fps": 60, "vcodec": "avc1.64002a", "acodec": "none", "tbr": 4200},
        {"format_id": "313", "ext": "webm", "height": 2160, "width": 3840, "fps": 60, "vcodec": "vp9", "acodec": "none", "tbr": 18000},
        {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128},
        {"format_id": "251", "ext": "webm", "vcodec": "none", "acodec": "opus", "abr": 160},
    ]

    options, rec_id = normalize_formats(raw_formats, duration_sec=100.0)
    video_audio = [o for o in options if o.category == FormatCategory.VIDEO_AUDIO]
    audio_only = [o for o in options if o.category == FormatCategory.AUDIO_ONLY]
    video_only = [o for o in options if o.category == FormatCategory.VIDEO_ONLY]

    assert video_audio[0].height == 2160
    assert rec_id is not None
    assert any(o.format_id == "aud_mp3_320" for o in audio_only)
    assert any(o.format_id == "aud_flac" for o in audio_only)
    assert any(o.height == 2160 and o.category == FormatCategory.VIDEO_ONLY for o in video_only)
    assert video_audio[0].estimated_size_bytes is not None and video_audio[0].estimated_size_bytes > 0
