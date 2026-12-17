"""Normalize raw extractor streams into a clean, sorted multi-tier format matrix."""

from __future__ import annotations

from typing import Any, Optional

from app.models.schemas import (
    ChapterItem,
    FormatCategory,
    FormatOption,
    SubtitleOption,
)


def _estimate_bytes(fmt: dict[str, Any], duration_sec: Optional[float]) -> Optional[int]:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if size and isinstance(size, (int, float)) and size > 0:
        return int(size)
    tbr = fmt.get("tbr") or fmt.get("abr") or fmt.get("vbr")
    if tbr and duration_sec and duration_sec > 0:
        return int((float(tbr) * 1000.0 * float(duration_sec)) / 8.0)
    return None


def _short_vcodec(vcodec: Optional[str]) -> str:
    if not vcodec or vcodec == "none":
        return "unknown"
    v = vcodec.lower()
    if v.startswith("avc1") or "h264" in v:
        return "H.264"
    if v.startswith("av01") or "av1" in v:
        return "AV1"
    if v.startswith("vp9") or "vp09" in v:
        return "VP9"
    if v.startswith("hev1") or v.startswith("hvc1") or "hevc" in v:
        return "HEVC"
    return vcodec.split(".")[0].upper()


def _short_acodec(acodec: Optional[str]) -> str:
    if not acodec or acodec == "none":
        return "unknown"
    a = acodec.lower()
    if "mp4a" in a or "aac" in a:
        return "AAC"
    if "opus" in a:
        return "Opus"
    if "mp3" in a:
        return "MP3"
    if "vorbis" in a:
        return "Vorbis"
    return acodec.split(".")[0].upper()


def _is_hdr(fmt: dict[str, Any]) -> bool:
    dyn = str(fmt.get("dynamic_range") or "").upper()
    return dyn in {"HDR10", "HDR10+", "HLG", "DV", "HDR"}


def _resolution_badge(height: Optional[int], fps: Optional[float]) -> str:
    if not height:
        return "Video"
    tier_names = {
        4320: "8K 4320p",
        2160: "4K 2160p",
        1440: "2K 1440p",
        1080: "1080p HD",
        720: "720p HD",
        480: "480p",
        360: "360p",
        240: "240p",
        144: "144p",
    }
    base = tier_names.get(height, f"{height}p")
    if fps and fps >= 48:
        return f"{base}{int(round(fps))}"
    return base


def _vcodec_priority_universal(vcodec: Optional[str]) -> int:
    short = _short_vcodec(vcodec)
    return {"H.264": 4, "AV1": 3, "VP9": 2, "HEVC": 1}.get(short, 0)


def _vcodec_priority_fidelity(vcodec: Optional[str]) -> int:
    short = _short_vcodec(vcodec)
    return {"AV1": 4, "VP9": 3, "HEVC": 2, "H.264": 1}.get(short, 0)


def normalize_formats(
    raw_formats: list[dict[str, Any]],
    duration_sec: Optional[float] = None,
    thumbnail_url: Optional[str] = None,
    audio_only_source: bool = False,
) -> tuple[list[FormatOption], Optional[str]]:
    """Convert raw yt-dlp format dicts into clean, deduplicated, highest-first FormatOptions."""
    options: list[FormatOption] = []

    progressive = [
        f for f in raw_formats
        if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")
    ]
    video_only = [
        f for f in raw_formats
        if f.get("vcodec") not in (None, "none") and f.get("acodec") in (None, "none")
    ]
    audio_only = [
        f for f in raw_formats
        if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]

    # Best audio candidates: best AAC/m4a (MP4-compatible) and best Opus/overall
    aac_audios = sorted(
        [a for a in audio_only if "mp4a" in str(a.get("acodec", "")).lower() or a.get("ext") == "m4a"],
        key=lambda a: (float(a.get("abr") or a.get("tbr") or 0)),
        reverse=True,
    )
    all_audios = sorted(
        audio_only,
        key=lambda a: (float(a.get("abr") or a.get("tbr") or 0)),
        reverse=True,
    )
    best_aac = aac_audios[0] if aac_audios else None
    best_audio = all_audios[0] if all_audios else None

    # 1. Video + Audio matrix (grouped by height & fps bucket)
    if not audio_only_source:
        seen_mp4_tiers: set[tuple[int, int]] = set()
        seen_native_tiers: set[tuple[int, int]] = set()

        # Combine video-only adaptive + progressive to find all resolutions
        all_video_streams = sorted(
            video_only + progressive,
            key=lambda f: (
                int(f.get("height") or 0),
                int(round(float(f.get("fps") or 0))),
                float(f.get("tbr") or f.get("vbr") or 0),
            ),
            reverse=True,
        )

        # Pass A: Universal MP4 (H.264 preferred when available, else best codec + AAC)
        mp4_candidates = sorted(
            all_video_streams,
            key=lambda f: (
                int(f.get("height") or 0),
                1 if float(f.get("fps") or 0) >= 48 else 0,
                _vcodec_priority_universal(f.get("vcodec")),
                float(f.get("tbr") or f.get("vbr") or 0),
            ),
            reverse=True,
        )

        for vf in mp4_candidates:
            height = int(vf.get("height") or 0)
            if height <= 0:
                continue
            fps = float(vf.get("fps") or 0)
            fps_bucket = 60 if fps >= 48 else 30
            tier_key = (height, fps_bucket)
            if tier_key in seen_mp4_tiers:
                continue
            seen_mp4_tiers.add(tier_key)

            is_prog = vf.get("acodec") not in (None, "none")
            vcodec_short = _short_vcodec(vf.get("vcodec"))
            vid_id = str(vf.get("format_id"))
            vid_size = _estimate_bytes(vf, duration_sec)

            if is_prog and str(vf.get("ext", "")).lower() == "mp4":
                options.append(
                    FormatOption(
                        format_id=f"prog_{vid_id}",
                        category=FormatCategory.VIDEO_AUDIO,
                        label=_resolution_badge(height, fps),
                        sublabel=f"MP4 · {vcodec_short} + {_short_acodec(vf.get('acodec'))} · Direct",
                        container="mp4",
                        resolution=f"{vf.get('width')}x{height}" if vf.get("width") else f"{height}p",
                        width=vf.get("width"),
                        height=height,
                        fps=fps or None,
                        vcodec=vcodec_short,
                        acodec=_short_acodec(vf.get("acodec")),
                        tbr_kbps=vf.get("tbr"),
                        hdr=_is_hdr(vf),
                        is_adaptive_mux=False,
                        estimated_size_bytes=vid_size,
                        direct_url=vf.get("url"),
                        source_format_spec=vid_id,
                        compatibility_note="Universal MP4 · Instant Stream",
                        quality_rank=height * 100 + fps_bucket + 20,
                    )
                )
            elif best_audio is not None:
                chosen_audio = best_aac or best_audio
                aud_id = str(chosen_audio.get("format_id"))
                aud_size = _estimate_bytes(chosen_audio, duration_sec) or 0
                total_size = (vid_size + aud_size) if vid_size else None
                needs_aac_transcode = best_aac is None and "opus" in str(chosen_audio.get("acodec", "")).lower()
                compat = (
                    "Universal MP4 (H.264 + AAC)"
                    if vcodec_short == "H.264"
                    else f"MP4 ({vcodec_short} + AAC)"
                )
                options.append(
                    FormatOption(
                        format_id=f"mux_mp4_{height}_{fps_bucket}_{vid_id}",
                        category=FormatCategory.VIDEO_AUDIO,
                        label=_resolution_badge(height, fps),
                        sublabel=f"MP4 · {vcodec_short} + AAC",
                        container="mp4",
                        resolution=f"{vf.get('width')}x{height}" if vf.get("width") else f"{height}p",
                        width=vf.get("width"),
                        height=height,
                        fps=fps or None,
                        vcodec=vcodec_short,
                        acodec="AAC",
                        tbr_kbps=vf.get("tbr"),
                        abr_kbps=chosen_audio.get("abr"),
                        hdr=_is_hdr(vf),
                        is_adaptive_mux=True,
                        requires_audio_transcode=needs_aac_transcode,
                        source_format_spec=f"{vid_id}+{aud_id}",
                        estimated_size_bytes=total_size,
                        compatibility_note=compat,
                        quality_rank=height * 100 + fps_bucket + 15,
                    )
                )

        # Pass B: Max Fidelity MKV (AV1/VP9 + Opus zero-loss mux for >= 720p)
        fidelity_candidates = sorted(
            video_only,
            key=lambda f: (
                int(f.get("height") or 0),
                1 if float(f.get("fps") or 0) >= 48 else 0,
                _vcodec_priority_fidelity(f.get("vcodec")),
                float(f.get("tbr") or f.get("vbr") or 0),
            ),
            reverse=True,
        )
        for vf in fidelity_candidates:
            height = int(vf.get("height") or 0)
            if height < 720 or best_audio is None:
                continue
            fps = float(vf.get("fps") or 0)
            fps_bucket = 60 if fps >= 48 else 30
            tier_key = (height, fps_bucket)
            if tier_key in seen_native_tiers:
                continue
            vcodec_short = _short_vcodec(vf.get("vcodec"))
            if vcodec_short not in {"AV1", "VP9"} and not _is_hdr(vf):
                continue
            seen_native_tiers.add(tier_key)

            vid_id = str(vf.get("format_id"))
            aud_id = str(best_audio.get("format_id"))
            vid_size = _estimate_bytes(vf, duration_sec)
            aud_size = _estimate_bytes(best_audio, duration_sec) or 0
            total_size = (vid_size + aud_size) if vid_size else None

            options.append(
                FormatOption(
                    format_id=f"mux_mkv_{height}_{fps_bucket}_{vid_id}",
                    category=FormatCategory.VIDEO_AUDIO,
                    label=f"{_resolution_badge(height, fps)} (Master)",
                    sublabel=f"MKV · {vcodec_short} + {_short_acodec(best_audio.get('acodec'))} · Zero Loss",
                    container="mkv",
                    resolution=f"{vf.get('width')}x{height}" if vf.get("width") else f"{height}p",
                    width=vf.get("width"),
                    height=height,
                    fps=fps or None,
                    vcodec=vcodec_short,
                    acodec=_short_acodec(best_audio.get("acodec")),
                    tbr_kbps=vf.get("tbr"),
                    abr_kbps=best_audio.get("abr"),
                    hdr=_is_hdr(vf),
                    is_adaptive_mux=True,
                    requires_audio_transcode=False,
                    source_format_spec=f"{vid_id}+{aud_id}",
                    estimated_size_bytes=total_size,
                    compatibility_note="Max Quality Native Stream (VLC / Desktop)",
                    quality_rank=height * 100 + fps_bucket + 25 if _is_hdr(vf) else height * 100 + fps_bucket + 10,
                )
            )

        # Fallback if a platform (like some IG/FB clips) returned only progressive formats without height metadata
        if not any(o.category == FormatCategory.VIDEO_AUDIO for o in options) and progressive:
            for idx, pf in enumerate(progressive):
                pid = str(pf.get("format_id") or idx)
                ext = str(pf.get("ext") or "mp4").lower()
                options.append(
                    FormatOption(
                        format_id=f"prog_{pid}",
                        category=FormatCategory.VIDEO_AUDIO,
                        label=pf.get("format_note") or pf.get("resolution") or f"Standard ({ext.upper()})",
                        sublabel=f"{ext.upper()} · Direct Stream",
                        container=ext,
                        resolution=pf.get("resolution"),
                        width=pf.get("width"),
                        height=pf.get("height"),
                        vcodec=_short_vcodec(pf.get("vcodec")),
                        acodec=_short_acodec(pf.get("acodec")),
                        tbr_kbps=pf.get("tbr"),
                        estimated_size_bytes=_estimate_bytes(pf, duration_sec),
                        direct_url=pf.get("url"),
                        source_format_spec=pid,
                        quality_rank=500 - idx,
                    )
                )

    # 2. Audio Only Matrix (Native streams + High-Quality Converted Targets)
    source_audio = best_audio or (progressive[0] if progressive else None)
    if source_audio is not None:
        seen_native_audio: set[str] = set()
        for af in all_audios[:4]:
            acodec_s = _short_acodec(af.get("acodec"))
            ext = str(af.get("ext") or "m4a").lower()
            abr = int(round(float(af.get("abr") or af.get("tbr") or 0)))
            key = f"{ext}_{acodec_s}"
            if key in seen_native_audio:
                continue
            seen_native_audio.add(key)
            aid = str(af.get("format_id"))
            options.append(
                FormatOption(
                    format_id=f"aud_native_{aid}",
                    category=FormatCategory.AUDIO_ONLY,
                    label=f"Original {acodec_s} ({abr} kbps)" if abr else f"Original {acodec_s}",
                    sublabel=f"{ext.upper()} · Native Stream · Zero Transcode",
                    container=ext,
                    acodec=acodec_s,
                    abr_kbps=abr or None,
                    estimated_size_bytes=_estimate_bytes(af, duration_sec),
                    direct_url=af.get("url"),
                    source_format_spec=aid,
                    quality_rank=900 + abr,
                )
            )

        src_spec = str(source_audio.get("format_id") or "bestaudio/best")
        converted_profiles = [
            ("aud_mp3_320", "MP3 · 320 kbps", "mp3", 320, "Highest MP3 · Full ID3 & Cover Art", 1000),
            ("aud_mp3_192", "MP3 · 192 kbps", "mp3", 192, "Balanced MP3 · Smaller Size", 850),
            ("aud_mp3_128", "MP3 · 128 kbps", "mp3", 128, "Standard MP3 · Compact", 700),
            ("aud_m4a_256", "M4A (AAC) · 256 kbps", "m4a", 256, "Apple / Mobile Native Audio", 950),
            ("aud_flac", "FLAC · Lossless Container", "flac", None, "Source-Derived Lossless PCM Wrap", 980),
            ("aud_wav", "WAV · Uncompressed PCM", "wav", None, "Studio Editing Ready", 920),
            ("aud_opus_best", "OPUS · High Efficiency", "opus", 160, "Modern Web / Android Audio", 910),
        ]
        for fid, label, ext, bitrate, note, rank in converted_profiles:
            est = None
            if duration_sec and bitrate:
                est = int((bitrate * 1000 * duration_sec) / 8)
            options.append(
                FormatOption(
                    format_id=fid,
                    category=FormatCategory.AUDIO_ONLY,
                    label=label,
                    sublabel=f"{ext.upper()} · {note}",
                    container=ext,
                    acodec=ext.upper(),
                    audio_bitrate_kbps=bitrate,
                    abr_kbps=bitrate,
                    requires_audio_transcode=True,
                    transcode_target=ext,
                    source_format_spec=src_spec,
                    estimated_size_bytes=est,
                    quality_rank=rank,
                )
            )

    # 3. Video Only (Muted B-Roll streams)
    if not audio_only_source:
        seen_vonly: set[tuple[int, int, str]] = set()
        for vf in sorted(
            video_only,
            key=lambda f: (int(f.get("height") or 0), float(f.get("fps") or 0), float(f.get("tbr") or 0)),
            reverse=True,
        ):
            height = int(vf.get("height") or 0)
            if height <= 0:
                continue
            fps = float(vf.get("fps") or 0)
            fps_bucket = 60 if fps >= 48 else 30
            vcodec_short = _short_vcodec(vf.get("vcodec"))
            vkey = (height, fps_bucket, vcodec_short)
            if vkey in seen_vonly:
                continue
            seen_vonly.add(vkey)
            vid = str(vf.get("format_id"))
            ext = str(vf.get("ext") or "mp4").lower()
            options.append(
                FormatOption(
                    format_id=f"vonly_{vid}",
                    category=FormatCategory.VIDEO_ONLY,
                    label=f"{_resolution_badge(height, fps)} (No Audio)",
                    sublabel=f"{ext.upper()} · {vcodec_short} · Video Track Only",
                    container=ext,
                    resolution=f"{vf.get('width')}x{height}" if vf.get("width") else f"{height}p",
                    width=vf.get("width"),
                    height=height,
                    fps=fps or None,
                    vcodec=vcodec_short,
                    tbr_kbps=vf.get("tbr"),
                    hdr=_is_hdr(vf),
                    direct_url=vf.get("url"),
                    source_format_spec=vid,
                    estimated_size_bytes=_estimate_bytes(vf, duration_sec),
                    quality_rank=height * 10 + fps_bucket,
                )
            )

    # 4. Assets (High-res thumbnail)
    if thumbnail_url:
        options.append(
            FormatOption(
                format_id="asset_thumbnail",
                category=FormatCategory.ASSET,
                label="Cover / Thumbnail Image",
                sublabel="JPG · Highest Resolution Preview",
                container="jpg",
                direct_url=thumbnail_url,
                quality_rank=10,
            )
        )

    # Sort all options cleanly within categories by quality_rank DESC
    options.sort(key=lambda o: o.quality_rank, reverse=True)

    # Determine Recommended Hero Format ID
    recommended_id: Optional[str] = None
    if audio_only_source:
        mp3_320 = next((o for o in options if o.format_id == "aud_mp3_320"), None)
        recommended_id = mp3_320.format_id if mp3_320 else (options[0].format_id if options else None)
    else:
        video_opts = [o for o in options if o.category == FormatCategory.VIDEO_AUDIO]
        if video_opts:
            # Prefer highest resolution universal MP4, or top video_audio
            top_height = max((o.height or 0) for o in video_opts)
            top_mp4 = next(
                (o for o in video_opts if (o.height or 0) == top_height and o.container == "mp4"),
                None,
            )
            recommended_id = top_mp4.format_id if top_mp4 else video_opts[0].format_id
        elif options:
            recommended_id = options[0].format_id

    return options, recommended_id


def normalize_subtitles(raw_info: dict[str, Any]) -> list[SubtitleOption]:
    """Extract clean manual and auto-generated subtitle tracks."""
    subtitles: list[SubtitleOption] = []
    seen_langs: set[tuple[str, bool]] = set()

    for is_auto, field in ((False, "subtitles"), (True, "automatic_captions")):
        block = raw_info.get(field) or {}
        if not isinstance(block, dict):
            continue
        for lang, entries in block.items():
            if (lang, is_auto) in seen_langs or not entries:
                continue
            # Prefer vtt/srt tracks
            preferred = next(
                (e for e in entries if e.get("ext") in {"srt", "vtt", "ass"}),
                entries[0],
            )
            seen_langs.add((lang, is_auto))
            subtitles.append(
                SubtitleOption(
                    lang=lang,
                    name=preferred.get("name") or lang,
                    ext=preferred.get("ext") or "vtt",
                    is_auto=is_auto,
                    url=preferred.get("url"),
                )
            )
            if len(subtitles) >= 40:
                return subtitles
    return subtitles


def normalize_chapters(raw_info: dict[str, Any]) -> list[ChapterItem]:
    """Extract video chapters if present."""
    chapters: list[ChapterItem] = []
    for ch in raw_info.get("chapters") or []:
        title = ch.get("title")
        start = ch.get("start_time")
        end = ch.get("end_time")
        if title and start is not None and end is not None:
            chapters.append(
                ChapterItem(
                    title=str(title),
                    start_time=float(start),
                    end_time=float(end),
                )
            )
    return chapters
