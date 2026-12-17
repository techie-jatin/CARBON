"""High-throughput download manager with aria2c acceleration, FFmpeg mux/clip/FX, mutagen tagging, and ffprobe verification."""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import subprocess
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, AsyncGenerator, Optional

import httpx
import yt_dlp
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4, MP4Cover
from mutagen.oggopus import OggOpus

from app.config import settings
from app.models.schemas import (
    BatchZipRequest,
    DownloadRequest,
    FormatCategory,
    FormatOption,
    JobStage,
    JobStatus,
    MediaManifest,
    Platform,
)
from app.services.cache import manifest_cache
from app.services.cookie_vault import materialize_temp_cookies
from app.services.spotify_resolver import find_spotify_track_candidates, resolve_spotify_manifest
from app.services.url_parser import analyze_and_canonicalize_url
from app.services.ytdlp_extractor import (
    extract_with_ytdlp,
    format_friendly_extraction_error,
    get_platform_ydl_attempts,
)
from app.utils.sanitize import sanitize_filename


class DownloadManager:
    """Orchestrates queued download jobs, SSE telemetry, deduplication, and ffprobe verification."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobStatus] = {}
        self._job_files: dict[str, Path] = {}
        self._dedup_index: dict[str, str] = {}
        self._subscribers: dict[str, list[asyncio.Queue[JobStatus]]] = {}
        self._semaphore = asyncio.Semaphore(settings.max_concurrent_jobs)
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def get_job(self, job_id: str) -> Optional[JobStatus]:
        return self._jobs.get(job_id)

    def get_job_file(self, job_id: str) -> Optional[Path]:
        path = self._job_files.get(job_id)
        if path and path.exists() and path.is_file():
            return path
        return None

    def active_worker_count(self) -> int:
        return sum(
            1
            for j in self._jobs.values()
            if j.stage not in {JobStage.READY, JobStage.FAILED}
        )

    def _emit(self, job_id: str, **updates: Any) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        updated = job.model_copy(update=updates)
        self._jobs[job_id] = updated
        for q in list(self._subscribers.get(job_id, [])):
            if self._loop and self._loop.is_running():
                self._loop.call_soon_threadsafe(q.put_nowait, updated)
            else:
                q.put_nowait(updated)

    def _log(self, job_id: str, message: str) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        logs = [*job.logs[-39:], message]
        self._emit(job_id, logs=logs)

    async def subscribe(self, job_id: str) -> AsyncGenerator[JobStatus, None]:
        queue: asyncio.Queue[JobStatus] = asyncio.Queue()
        self._subscribers.setdefault(job_id, []).append(queue)
        try:
            current = self._jobs.get(job_id)
            if current:
                yield current
                if current.stage in {JobStage.READY, JobStage.FAILED}:
                    return
            while True:
                status = await queue.get()
                yield status
                if status.stage in {JobStage.READY, JobStage.FAILED}:
                    break
        finally:
            subs = self._subscribers.get(job_id, [])
            if queue in subs:
                subs.remove(queue)

    @staticmethod
    def _build_dedup_key(req: DownloadRequest) -> str:
        payload = req.model_dump(mode="json")
        raw = json.dumps(payload, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def enqueue(self, req: DownloadRequest) -> JobStatus:
        self._loop = asyncio.get_running_loop()

        # Pre-flight disk check
        free_bytes = shutil.disk_usage(settings.temp_dir).free
        if free_bytes < settings.min_free_disk_bytes:
            raise RuntimeError(
                f"Insufficient free disk space ({free_bytes // (1024**2)} MB free; "
                f"minimum {settings.min_free_disk_bytes // (1024**2)} MB required)."
            )

        dedup_key = self._build_dedup_key(req)
        existing_id = self._dedup_index.get(dedup_key)
        if existing_id and existing_id in self._jobs:
            existing = self._jobs[existing_id]
            if existing.stage != JobStage.FAILED:
                if existing.stage != JobStage.READY or self.get_job_file(existing_id):
                    return existing

        job_id = uuid.uuid4().hex[:12]
        status = JobStatus(
            job_id=job_id,
            stage=JobStage.QUEUED,
            percent=0.0,
            logs=["Job queued"],
            created_at=time.time(),
        )
        self._jobs[job_id] = status
        self._dedup_index[dedup_key] = job_id

        asyncio.create_task(self._run_job(job_id, req))
        return status

    async def enqueue_batch_zip(self, req: BatchZipRequest) -> JobStatus:
        self._loop = asyncio.get_running_loop()
        free_bytes = shutil.disk_usage(settings.temp_dir).free
        if free_bytes < settings.min_free_disk_bytes:
            raise RuntimeError("Insufficient free disk space for batch ZIP archive.")

        job_id = uuid.uuid4().hex[:12]
        status = JobStatus(
            job_id=job_id,
            stage=JobStage.QUEUED,
            percent=0.0,
            logs=["Batch ZIP job queued"],
            created_at=time.time(),
        )
        self._jobs[job_id] = status
        asyncio.create_task(self._run_batch_zip(job_id, req))
        return status

    async def _resolve_manifest(self, raw_url: str) -> MediaManifest:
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

    async def _run_job(self, job_id: str, req: DownloadRequest) -> None:
        job_dir = settings.temp_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        try:
            async with self._semaphore:
                self._emit(job_id, stage=JobStage.ANALYZING, percent=2.0)
                self._log(job_id, "Resolving media manifest and format specs...")
                manifest = await self._resolve_manifest(req.url)

                target_url = manifest.canonical_url
                selected_formats = manifest.formats
                target_title = manifest.title
                spotify_meta = manifest.spotify_meta
                cover_url = manifest.thumbnail_url

                # Select carousel/album/playlist item if item_index given
                if req.item_index is not None and manifest.items:
                    item = next((i for i in manifest.items if i.index == req.item_index), None)
                    if not item:
                        raise RuntimeError(f"Item #{req.item_index} not found in collection.")
                    target_title = item.title
                    cover_url = item.thumbnail_url or cover_url
                    if item.spotify_meta:
                        spotify_meta = item.spotify_meta
                    if item.formats:
                        selected_formats = item.formats
                    if item.url:
                        target_url = item.url

                # Handle Spotify track -> matched YouTube URL
                if manifest.platform == Platform.SPOTIFY:
                    if req.spotify_video_id:
                        target_url = f"https://www.youtube.com/watch?v={req.spotify_video_id}"
                    elif manifest.spotify_candidates:
                        target_url = manifest.spotify_candidates[0].url
                    elif spotify_meta:
                        cands = await find_spotify_track_candidates(
                            spotify_meta.get("title", target_title),
                            spotify_meta.get("artists", []),
                            None,
                            isrc=spotify_meta.get("isrc"),
                        )
                        if not cands:
                            raise RuntimeError(f"No YouTube Music match found for '{target_title}'.")
                        target_url = cands[0].url

                fmt = next((f for f in selected_formats if f.format_id == req.format_id), None)
                if fmt is None:
                    fmt = next((f for f in manifest.formats if f.format_id == req.format_id), None)
                if fmt is None:
                    raise RuntimeError(f"Format '{req.format_id}' is not available for this link.")

                # Direct Asset or fallback-extracted direct stream (Thumbnail, IG photo/video, Pinterest pin)
                if fmt.direct_url and (fmt.category == FormatCategory.ASSET or not fmt.source_format_spec):
                    out_path = await self._download_direct_asset(job_id, job_dir, fmt.direct_url, target_title, fmt.container)
                    verified = await asyncio.to_thread(self._verify_with_ffprobe, out_path, fmt.category)
                    if not verified:
                        raise RuntimeError("Downloaded file failed ffprobe integrity check.")
                    self._finalize_ready(job_id, out_path, verified=True)
                    return

                # Execute yt-dlp + FFmpeg pipeline (with platform client & aria2 fallbacks)
                dl_platform = Platform.YOUTUBE if manifest.platform == Platform.SPOTIFY else manifest.platform
                out_path = await self._execute_ytdlp_pipeline(
                    job_id=job_id,
                    job_dir=job_dir,
                    target_url=target_url,
                    platform=dl_platform,
                    fmt=fmt,
                    req=req,
                    spotify_meta=spotify_meta,
                    cover_url=cover_url,
                )

                # Optional loudness normalization pass for audio
                if req.audio_options and req.audio_options.normalize_lufs and fmt.category == FormatCategory.AUDIO_ONLY:
                    self._emit(job_id, stage=JobStage.PROCESSING_FX, percent=90.0)
                    self._log(job_id, "Applying EBU R128 loudness normalization (-14 LUFS)...")
                    out_path = await asyncio.to_thread(self._normalize_audio_lufs, out_path, fmt.container)

                # Embed full metadata + cover art for audio files
                if fmt.category == FormatCategory.AUDIO_ONLY and (spotify_meta or (req.audio_options and req.audio_options.custom_tags) or cover_url):
                    self._emit(job_id, stage=JobStage.TAGGING, percent=94.0)
                    self._log(job_id, "Embedding metadata tags and cover artwork...")
                    await asyncio.to_thread(
                        self._tag_audio_file,
                        out_path,
                        target_title,
                        manifest.uploader,
                        spotify_meta,
                        req.audio_options.custom_tags if req.audio_options else {},
                        cover_url,
                    )

                # ffprobe Integrity Gate
                self._emit(job_id, stage=JobStage.VERIFYING, percent=98.0)
                self._log(job_id, "Verifying container & streams via ffprobe...")
                verified = await asyncio.to_thread(self._verify_with_ffprobe, out_path, fmt.category)
                if not verified:
                    raise RuntimeError("Output integrity check failed (empty or invalid media stream).")

                clean_name = f"{sanitize_filename(target_title)}.{out_path.suffix.lstrip('.')}"
                final_path = job_dir / clean_name
                if final_path != out_path:
                    if final_path.exists():
                        final_path.unlink()
                    out_path.rename(final_path)

                self._finalize_ready(job_id, final_path, verified=True)
        except Exception as exc:  # noqa: BLE001
            self._log(job_id, f"Error: {exc}")
            self._emit(job_id, stage=JobStage.FAILED, error=str(exc))

    def _finalize_ready(self, job_id: str, file_path: Path, verified: bool) -> None:
        size = file_path.stat().st_size if file_path.exists() else 0
        self._job_files[job_id] = file_path
        self._log(job_id, f"Ready: {file_path.name} ({size:,} bytes)")
        self._emit(
            job_id,
            stage=JobStage.READY,
            percent=100.0,
            eta_seconds=0,
            filename=file_path.name,
            file_size_bytes=size,
            verified=verified,
            download_url=f"/api/downloads/{job_id}/file",
        )

    async def _download_direct_asset(
        self, job_id: str, job_dir: Path, url: str, title: str, ext: str
    ) -> Path:
        self._emit(job_id, stage=JobStage.DOWNLOADING_VIDEO, percent=30.0)
        self._log(job_id, "Fetching high-resolution asset...")
        safe_name = f"{sanitize_filename(title)}.{ext}"
        out_path = job_dir / safe_name
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=25.0,
            proxy=settings.proxy_url or None,
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            out_path.write_bytes(resp.content)
        if out_path.stat().st_size == 0:
            raise RuntimeError("Downloaded image asset was empty.")
        return out_path

    async def _execute_ytdlp_pipeline(
        self,
        job_id: str,
        job_dir: Path,
        target_url: str,
        platform: Platform,
        fmt: FormatOption,
        req: DownloadRequest,
        spotify_meta: Optional[dict[str, Any]],
        cover_url: Optional[str],
    ) -> Path:
        cookie_file = materialize_temp_cookies(job_dir)
        ffmpeg_bin = settings.find_binary("ffmpeg")
        aria2_bin = settings.find_binary("aria2c")

        def build_ydl_opts(use_aria2: bool, extra_platform_opts: Optional[dict[str, Any]] = None) -> dict[str, Any]:
            postprocessors: list[dict[str, Any]] = []
            pp_args: dict[str, list[str]] = {}

            format_spec = fmt.source_format_spec or "bestvideo+bestaudio/best"
            if fmt.category == FormatCategory.AUDIO_ONLY and not fmt.source_format_spec:
                format_spec = "bestaudio/best"
            elif fmt.format_id == "batch_best_mp4":
                format_spec = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"

            opts: dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "format": format_spec,
                "outtmpl": str(job_dir / "%(id)s.%(ext)s"),
                "js_runtimes": settings.js_runtimes_config(),
                "remote_components": ["ejs:github"],
                "retries": 4,
                "fragment_retries": 5,
                "socket_timeout": 25,
            }
            if settings.proxy_url:
                opts["proxy"] = settings.proxy_url
            if cookie_file and cookie_file.exists():
                opts["cookiefile"] = str(cookie_file)
            if ffmpeg_bin:
                opts["ffmpeg_location"] = str(Path(ffmpeg_bin).parent)

            # Use aria2c when available, not section-clipping, and no proxy (native handles SOCKS/auth proxies cleanly)
            if use_aria2 and aria2_bin and not req.clip and not settings.proxy_url:
                opts["external_downloader"] = aria2_bin
                opts["external_downloader_args"] = {
                    "default": ["-x", "8", "-s", "8", "-k", "1M", "--summary-interval=1"]
                }

            # Section Clipping
            if req.clip and req.clip.end_sec > req.clip.start_sec:
                opts["download_ranges"] = yt_dlp.utils.download_range_func(
                    None, [(req.clip.start_sec, req.clip.end_sec)]
                )
                opts["force_keyframes_at_cuts"] = True

            # SponsorBlock
            if req.sponsorblock and req.sponsorblock.remove_categories:
                postprocessors.append(
                    {
                        "key": "SponsorBlock",
                        "categories": req.sponsorblock.remove_categories,
                        "when": "after_filter",
                    }
                )
                postprocessors.append(
                    {
                        "key": "ModifyChapters",
                        "remove_sponsor_segments": req.sponsorblock.remove_categories,
                    }
                )

            # Subtitles
            if req.subtitles and req.subtitles.langs:
                opts["writesubtitles"] = True
                opts["writeautomaticsub"] = True
                opts["subtitleslangs"] = req.subtitles.langs
                opts["subtitlesformat"] = "srt/vtt/best"
                if req.subtitles.embed and fmt.category == FormatCategory.VIDEO_AUDIO:
                    postprocessors.append({"key": "FFmpegEmbedSubtitle"})

            # Chapters / Metadata
            if req.embed_chapters:
                postprocessors.append({"key": "FFmpegMetadata", "add_chapters": True})

            # Container muxing or Audio transcode
            if fmt.category == FormatCategory.VIDEO_AUDIO and fmt.is_adaptive_mux:
                opts["merge_output_format"] = fmt.container
                if fmt.container == "mp4" and fmt.requires_audio_transcode:
                    pp_args["merger"] = ["-c:v", "copy", "-c:a", "aac", "-b:a", "256k"]
                else:
                    pp_args["merger"] = ["-c:v", "copy", "-c:a", "copy"]
            elif fmt.category == FormatCategory.AUDIO_ONLY and fmt.requires_audio_transcode:
                target_codec = fmt.transcode_target or "mp3"
                q = str(fmt.audio_bitrate_kbps or 320)
                postprocessors.insert(
                    0,
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": target_codec,
                        "preferredquality": q if target_codec in {"mp3", "m4a", "opus"} else "0",
                    },
                )

            if postprocessors:
                opts["postprocessors"] = postprocessors
            if pp_args:
                opts["postprocessor_args"] = pp_args

            def progress_hook(d: dict[str, Any]) -> None:
                st = d.get("status")
                if st == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    downloaded = d.get("downloaded_bytes") or 0
                    pct = (downloaded / total * 85.0) if total > 0 else 25.0
                    stage = (
                        JobStage.DOWNLOADING_AUDIO
                        if fmt.category == FormatCategory.AUDIO_ONLY
                        else JobStage.DOWNLOADING_VIDEO
                    )
                    self._emit(
                        job_id,
                        stage=stage,
                        percent=round(min(pct, 85.0), 1),
                        speed_bps=d.get("speed"),
                        eta_seconds=d.get("eta"),
                    )
                elif st == "finished":
                    self._emit(job_id, stage=JobStage.MUXING, percent=87.0)

            def pp_hook(d: dict[str, Any]) -> None:
                if d.get("status") == "started":
                    pp_name = d.get("postprocessor") or "FFmpeg"
                    self._log(job_id, f"Running {pp_name}...")
                    self._emit(job_id, stage=JobStage.MUXING, percent=89.0)

            opts["progress_hooks"] = [progress_hook]
            opts["postprocessor_hooks"] = [pp_hook]
            if extra_platform_opts:
                opts.update(extra_platform_opts)
            return opts

        def run_sync(use_aria2: bool, extra_platform_opts: Optional[dict[str, Any]] = None) -> Path:
            opts = build_ydl_opts(use_aria2=use_aria2, extra_platform_opts=extra_platform_opts)
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(target_url, download=True)
                if not info:
                    raise RuntimeError("Download returned empty info.")
                # Locate produced media file in job_dir
                candidates = [
                    p
                    for p in job_dir.iterdir()
                    if p.is_file()
                    and p.name != "session_cookies.txt"
                    and not p.name.endswith(".part")
                    and not p.name.endswith(".ytdl")
                    and not p.name.endswith(".vtt")
                    and not p.name.endswith(".srt")
                ]
                if not candidates:
                    raise RuntimeError("No output media file was produced.")
                # Prefer expected container extension if multiple files exist
                matching = [p for p in candidates if p.suffix.lstrip(".").lower() == fmt.container.lower()]
                return matching[0] if matching else max(candidates, key=lambda p: p.stat().st_size)

        attempts = get_platform_ydl_attempts(platform)
        first_err: Optional[Exception] = None
        self._log(job_id, f"Starting download ({fmt.label})...")

        for idx, extra_opts in enumerate(attempts):
            try:
                return await asyncio.to_thread(run_sync, True, extra_opts)
            except Exception as exc:  # noqa: BLE001
                if first_err is None:
                    first_err = exc
                if aria2_bin and not req.clip:
                    try:
                        self._log(job_id, f"aria2c fallback triggered: {exc}")
                        return await asyncio.to_thread(run_sync, False, extra_opts)
                    except Exception as inner_exc:  # noqa: BLE001
                        exc = inner_exc
                if idx + 1 < len(attempts):
                    self._log(job_id, f"Retrying with fallback client profile ({idx + 2}/{len(attempts)})...")
                continue

        raise RuntimeError(
            format_friendly_extraction_error(
                platform,
                str(first_err) if first_err else "Download failed.",
            )
        )

    def _normalize_audio_lufs(self, audio_path: Path, container: str) -> Path:
        ffmpeg_bin = settings.find_binary("ffmpeg") or "ffmpeg"
        norm_path = audio_path.with_name(f"{audio_path.stem}_norm.{container}")
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(audio_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            str(norm_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0 and norm_path.exists() and norm_path.stat().st_size > 0:
            audio_path.unlink(missing_ok=True)
            return norm_path
        return audio_path

    def _tag_audio_file(
        self,
        audio_path: Path,
        default_title: str,
        default_artist: Optional[str],
        spotify_meta: Optional[dict[str, Any]],
        custom_tags: dict[str, str],
        cover_url: Optional[str],
    ) -> None:
        title = custom_tags.get("title") or (spotify_meta or {}).get("title") or default_title
        artists_list = (spotify_meta or {}).get("artists") or ([default_artist] if default_artist else [])
        artist = custom_tags.get("artist") or ", ".join(a for a in artists_list if a) or "Unknown Artist"
        album = custom_tags.get("album") or (spotify_meta or {}).get("album") or ""
        date = custom_tags.get("date") or (spotify_meta or {}).get("release_date") or ""
        img_url = (spotify_meta or {}).get("cover_url") or cover_url

        cover_bytes: Optional[bytes] = None
        if img_url:
            try:
                r = httpx.get(img_url, follow_redirects=True, timeout=10.0)
                if r.status_code == 200 and r.content:
                    cover_bytes = r.content
            except httpx.HTTPError:
                cover_bytes = None

        ext = audio_path.suffix.lower()
        try:
            if ext == ".mp3":
                audio = MP3(audio_path, ID3=ID3)
                if audio.tags is None:
                    audio.add_tags()
                audio.tags["TIT2"] = TIT2(encoding=3, text=title)
                audio.tags["TPE1"] = TPE1(encoding=3, text=artist)
                if album:
                    audio.tags["TALB"] = TALB(encoding=3, text=album)
                if date:
                    audio.tags["TDRC"] = TDRC(encoding=3, text=date[:4])
                if cover_bytes:
                    audio.tags.delall("APIC")
                    audio.tags.add(
                        APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=cover_bytes)
                    )
                audio.save()
            elif ext == ".m4a":
                mp4 = MP4(audio_path)
                mp4["\xa9nam"] = [title]
                mp4["\xa9ART"] = [artist]
                if album:
                    mp4["\xa9alb"] = [album]
                if date:
                    mp4["\xa9day"] = [date[:4]]
                if cover_bytes:
                    mp4["covr"] = [MP4Cover(cover_bytes, imageformat=MP4Cover.FORMAT_JPEG)]
                mp4.save()
            elif ext == ".flac":
                flac = FLAC(audio_path)
                flac["title"] = title
                flac["artist"] = artist
                if album:
                    flac["album"] = album
                if date:
                    flac["date"] = date[:4]
                if cover_bytes:
                    pic = Picture()
                    pic.type = 3
                    pic.mime = "image/jpeg"
                    pic.data = cover_bytes
                    flac.clear_pictures()
                    flac.add_picture(pic)
                flac.save()
            elif ext == ".opus":
                opus = OggOpus(audio_path)
                opus["title"] = title
                opus["artist"] = artist
                if album:
                    opus["album"] = album
                if date:
                    opus["date"] = date[:4]
                opus.save()
        except Exception:  # noqa: BLE001
            # Tagging failure should never discard an otherwise valid audio file
            pass

    @staticmethod
    def _verify_with_ffprobe(file_path: Path, category: FormatCategory) -> bool:
        if not file_path.exists() or file_path.stat().st_size <= 0:
            return False
        if category in {FormatCategory.ASSET, FormatCategory.SUBTITLE}:
            return True
        ffprobe_bin = settings.find_binary("ffprobe")
        if not ffprobe_bin:
            return True
        cmd = [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name",
            "-of",
            "json",
            str(file_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            return False
        try:
            data = json.loads(res.stdout)
            streams = data.get("streams") or []
            types = {s.get("codec_type") for s in streams}
            if category == FormatCategory.AUDIO_ONLY:
                return "audio" in types
            if category == FormatCategory.VIDEO_ONLY:
                return "video" in types
            return "video" in types or "audio" in types
        except (json.JSONDecodeError, TypeError):
            return False

    async def _run_batch_zip(self, job_id: str, req: BatchZipRequest) -> None:
        job_dir = settings.temp_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._emit(job_id, stage=JobStage.ANALYZING, percent=5.0)
            manifest = await self._resolve_manifest(req.url)
            items = manifest.items
            if req.item_indices:
                wanted = set(req.item_indices)
                items = [i for i in items if i.index in wanted]
            if not items:
                raise RuntimeError("No items selected for batch ZIP.")

            items = items[: settings.max_playlist_items]
            produced_files: list[Path] = []
            total = len(items)

            for idx, item in enumerate(items, start=1):
                pct = round(10.0 + (idx - 1) / total * 75.0, 1)
                self._emit(job_id, stage=JobStage.DOWNLOADING_VIDEO, percent=pct)
                self._log(job_id, f"[{idx}/{total}] Processing {item.title}...")

                sub_req = DownloadRequest(
                    url=req.url,
                    format_id=req.format_id,
                    item_index=item.index,
                )
                sub_job = await self.enqueue(sub_req)
                # Wait for sub_job completion
                while sub_job.stage not in {JobStage.READY, JobStage.FAILED}:
                    await asyncio.sleep(0.4)
                    sub_job = self.get_job(sub_job.job_id) or sub_job

                if sub_job.stage == JobStage.READY:
                    f = self.get_job_file(sub_job.job_id)
                    if f:
                        produced_files.append(f)

            if not produced_files:
                raise RuntimeError("No files succeeded in batch download.")

            self._emit(job_id, stage=JobStage.PACKAGING_ZIP, percent=92.0)
            self._log(job_id, f"Packaging {len(produced_files)} files into ZIP...")
            zip_name = f"{sanitize_filename(manifest.title)}_bundle.zip"
            zip_path = job_dir / zip_name

            def write_zip() -> None:
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for i, fpath in enumerate(produced_files, start=1):
                        arcname = f"{i:02d} - {fpath.name}"
                        zf.write(fpath, arcname=arcname)

            await asyncio.to_thread(write_zip)
            self._finalize_ready(job_id, zip_path, verified=True)
        except Exception as exc:  # noqa: BLE001
            self._log(job_id, f"Batch error: {exc}")
            self._emit(job_id, stage=JobStage.FAILED, error=str(exc))


download_manager = DownloadManager()
