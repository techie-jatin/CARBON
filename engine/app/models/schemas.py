"""Pydantic schemas for media analysis, format matrices, and download jobs."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Platform(str, Enum):
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    FACEBOOK = "facebook"
    SPOTIFY = "spotify"
    PINTEREST = "pinterest"
    UNKNOWN = "unknown"


class MediaKind(str, Enum):
    VIDEO = "video"
    SHORT = "short"
    REEL = "reel"
    POST = "post"
    PIN = "pin"
    CAROUSEL = "carousel"
    PLAYLIST = "playlist"
    TRACK = "track"
    ALBUM = "album"


class FormatCategory(str, Enum):
    RECOMMENDED = "recommended"
    VIDEO_AUDIO = "video_audio"
    AUDIO_ONLY = "audio_only"
    VIDEO_ONLY = "video_only"
    SUBTITLE = "subtitle"
    ASSET = "asset"


class FormatOption(BaseModel):
    """Normalized selectable output format and quality option."""

    format_id: str
    category: FormatCategory
    label: str
    sublabel: str = ""
    container: str
    resolution: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    vcodec: Optional[str] = None
    acodec: Optional[str] = None
    tbr_kbps: Optional[float] = None
    abr_kbps: Optional[float] = None
    hdr: bool = False
    is_adaptive_mux: bool = False
    requires_audio_transcode: bool = False
    transcode_target: Optional[str] = None
    audio_bitrate_kbps: Optional[int] = None
    estimated_size_bytes: Optional[int] = None
    direct_url: Optional[str] = None
    source_format_spec: Optional[str] = None
    compatibility_note: Optional[str] = None
    quality_rank: int = 0


class SubtitleOption(BaseModel):
    """Available subtitle/caption track."""

    lang: str
    name: str
    ext: str
    is_auto: bool = False
    url: Optional[str] = None


class ChapterItem(BaseModel):
    """Video chapter marker."""

    title: str
    start_time: float
    end_time: float


class CarouselItem(BaseModel):
    """Single slide or track inside a carousel, album, or playlist."""

    index: int
    id: str
    title: str
    kind: str  # "video" | "image" | "audio"
    duration_sec: Optional[float] = None
    thumbnail_url: Optional[str] = None
    url: Optional[str] = None
    formats: list[FormatOption] = Field(default_factory=list)
    spotify_meta: Optional[dict[str, Any]] = None


class SpotifyCandidate(BaseModel):
    """YouTube Music candidate matched for a Spotify track."""

    video_id: str
    title: str
    channel: str
    duration_sec: float
    url: str
    confidence: int  # 0-100
    is_official: bool = False


class MediaManifest(BaseModel):
    """Complete analysis payload returned for any supported URL."""

    canonical_url: str
    original_url: str
    platform: Platform
    kind: MediaKind
    media_id: str
    title: str
    uploader: Optional[str] = None
    duration_sec: Optional[float] = None
    thumbnail_url: Optional[str] = None
    webpage_url: Optional[str] = None
    recommended_format_id: Optional[str] = None
    formats: list[FormatOption] = Field(default_factory=list)
    subtitles: list[SubtitleOption] = Field(default_factory=list)
    chapters: list[ChapterItem] = Field(default_factory=list)
    items: list[CarouselItem] = Field(default_factory=list)
    spotify_candidates: list[SpotifyCandidate] = Field(default_factory=list)
    spotify_meta: Optional[dict[str, Any]] = None
    warnings: list[str] = Field(default_factory=list)
    cached: bool = False


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=4096)


class BulkAnalyzeRequest(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=50)


class ClipRange(BaseModel):
    start_sec: float = Field(..., ge=0)
    end_sec: float = Field(..., gt=0)


class SubtitleOptions(BaseModel):
    langs: list[str] = Field(default_factory=list)
    embed: bool = False
    export_srt: bool = False


class AudioOptions(BaseModel):
    normalize_lufs: bool = False
    custom_tags: dict[str, str] = Field(default_factory=dict)


class SponsorBlockOptions(BaseModel):
    remove_categories: list[str] = Field(default_factory=list)


class DownloadRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=4096)
    format_id: str
    item_index: Optional[int] = None
    spotify_video_id: Optional[str] = None
    clip: Optional[ClipRange] = None
    subtitles: Optional[SubtitleOptions] = None
    audio_options: Optional[AudioOptions] = None
    sponsorblock: Optional[SponsorBlockOptions] = None
    embed_chapters: bool = False


class BatchZipRequest(BaseModel):
    url: str
    format_id: str
    item_indices: list[int] = Field(default_factory=list)


class JobStage(str, Enum):
    QUEUED = "queued"
    ANALYZING = "analyzing"
    DOWNLOADING_VIDEO = "downloading_video"
    DOWNLOADING_AUDIO = "downloading_audio"
    MUXING = "muxing"
    PROCESSING_FX = "processing_fx"
    TAGGING = "tagging"
    PACKAGING_ZIP = "packaging_zip"
    VERIFYING = "verifying"
    READY = "ready"
    FAILED = "failed"


class JobStatus(BaseModel):
    job_id: str
    stage: JobStage
    percent: float = 0.0
    speed_bps: Optional[float] = None
    eta_seconds: Optional[int] = None
    filename: Optional[str] = None
    file_size_bytes: Optional[int] = None
    direct_proxy: bool = False
    error: Optional[str] = None
    logs: list[str] = Field(default_factory=list)
    verified: bool = False
    download_url: Optional[str] = None
    created_at: float
