export type Platform = "youtube" | "instagram" | "facebook" | "spotify" | "pinterest" | "unknown";

export type MediaKind =
  | "video"
  | "short"
  | "reel"
  | "post"
  | "pin"
  | "carousel"
  | "playlist"
  | "track"
  | "album";

export type FormatCategory =
  | "recommended"
  | "video_audio"
  | "audio_only"
  | "video_only"
  | "subtitle"
  | "asset";

export interface FormatOption {
  format_id: string;
  category: FormatCategory;
  label: string;
  sublabel: string;
  container: string;
  resolution?: string | null;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  vcodec?: string | null;
  acodec?: string | null;
  tbr_kbps?: number | null;
  abr_kbps?: number | null;
  hdr: boolean;
  is_adaptive_mux: boolean;
  requires_audio_transcode: boolean;
  transcode_target?: string | null;
  audio_bitrate_kbps?: number | null;
  estimated_size_bytes?: number | null;
  direct_url?: string | null;
  source_format_spec?: string | null;
  compatibility_note?: string | null;
  quality_rank: number;
}

export interface SubtitleOption {
  lang: string;
  name: string;
  ext: string;
  is_auto: boolean;
  url?: string | null;
}

export interface ChapterItem {
  title: string;
  start_time: number;
  end_time: number;
}

export interface CarouselItem {
  index: number;
  id: string;
  title: string;
  kind: "video" | "image" | "audio";
  duration_sec?: number | null;
  thumbnail_url?: string | null;
  url?: string | null;
  formats: FormatOption[];
  spotify_meta?: Record<string, unknown> | null;
}

export interface SpotifyCandidate {
  video_id: string;
  title: string;
  channel: string;
  duration_sec: number;
  url: string;
  confidence: number;
  is_official: boolean;
}

export interface MediaManifest {
  canonical_url: string;
  original_url: string;
  platform: Platform;
  kind: MediaKind;
  media_id: string;
  title: string;
  uploader?: string | null;
  duration_sec?: number | null;
  thumbnail_url?: string | null;
  webpage_url?: string | null;
  recommended_format_id?: string | null;
  formats: FormatOption[];
  subtitles: SubtitleOption[];
  chapters: ChapterItem[];
  items: CarouselItem[];
  spotify_candidates: SpotifyCandidate[];
  spotify_meta?: Record<string, unknown> | null;
  warnings: string[];
  cached: boolean;
}

export interface AdvancedOptionsState {
  clipEnabled: boolean;
  clipStart: string;
  clipEnd: string;
  embedSubtitles: boolean;
  subtitleLang: string;
  embedChapters: boolean;
  removeSponsors: boolean;
  normalizeLufs: boolean;
  customTitle: string;
  customArtist: string;
  customAlbum: string;
  spotifyVideoId?: string;
}

export type JobStage =
  | "queued"
  | "analyzing"
  | "downloading_video"
  | "downloading_audio"
  | "muxing"
  | "processing_fx"
  | "tagging"
  | "packaging_zip"
  | "verifying"
  | "ready"
  | "failed";

export interface JobStatus {
  job_id: string;
  stage: JobStage;
  percent: number;
  speed_bps?: number | null;
  eta_seconds?: number | null;
  filename?: string | null;
  file_size_bytes?: number | null;
  direct_proxy: boolean;
  error?: string | null;
  logs: string[];
  verified: boolean;
  download_url?: string | null;
  created_at: number;
}

export interface SystemHealth {
  status: string;
  yt_dlp_version: string;
  binaries: {
    ffmpeg: boolean;
    ffprobe: boolean;
    aria2c: boolean;
    node: boolean;
  };
  active_workers: number;
  max_concurrent_jobs: number;
  free_disk_gb: number;
  cookies_configured: boolean;
  proxy_configured?: boolean;
}
