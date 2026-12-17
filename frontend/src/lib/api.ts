import type {
  AdvancedOptionsState,
  JobStatus,
  MediaManifest,
  SystemHealth,
} from "./types";
import { parseTimestampToSeconds } from "./platformDetect";

const DEFAULT_ENGINE_BASE =
  process.env.NEXT_PUBLIC_ENGINE_URL || "http://127.0.0.1:8000";
const ENGINE_STORAGE_KEY = "carbon_engine_url";

export function getEngineBase(): string {
  if (typeof window !== "undefined") {
    const paramEngine = new URLSearchParams(window.location.search).get("engine")?.trim();
    if (paramEngine && /^https?:\/\//i.test(paramEngine)) {
      const cleanParam = paramEngine.replace(/\/+$/, "");
      window.localStorage.setItem(ENGINE_STORAGE_KEY, cleanParam);
      return cleanParam;
    }
    const saved = window.localStorage.getItem(ENGINE_STORAGE_KEY)?.trim();
    if (saved && /^https?:\/\//i.test(saved)) return saved.replace(/\/+$/, "");
  }
  return DEFAULT_ENGINE_BASE.replace(/\/+$/, "");
}

export function setEngineBase(url: string): void {
  if (typeof window === "undefined") return;
  const clean = url.trim().replace(/\/+$/, "");
  if (clean) {
    window.localStorage.setItem(ENGINE_STORAGE_KEY, clean);
  } else {
    window.localStorage.removeItem(ENGINE_STORAGE_KEY);
  }
}

async function parseError(resp: Response): Promise<string> {
  try {
    const data = await resp.json();
    return data.detail || data.error || `Request failed (${resp.status})`;
  } catch {
    return `Request failed (${resp.status})`;
  }
}

export async function analyzeUrl(url: string): Promise<MediaManifest> {
  const resp = await fetch(`${getEngineBase()}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export async function analyzeBulk(
  urls: string[]
): Promise<Array<{ url: string; ok: boolean; manifest?: MediaManifest; error?: string }>> {
  const resp = await fetch(`${getEngineBase()}/api/analyze/bulk`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ urls }),
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  const data = await resp.json();
  return data.results;
}

export async function startDownload(params: {
  url: string;
  formatId: string;
  itemIndex?: number;
  advanced?: AdvancedOptionsState;
}): Promise<JobStatus> {
  const { url, formatId, itemIndex, advanced } = params;
  const body: Record<string, unknown> = {
    url,
    format_id: formatId,
    item_index: itemIndex ?? null,
  };

  if (advanced) {
    if (advanced.spotifyVideoId) {
      body.spotify_video_id = advanced.spotifyVideoId;
    }
    if (advanced.clipEnabled) {
      const start = parseTimestampToSeconds(advanced.clipStart) ?? 0;
      const end = parseTimestampToSeconds(advanced.clipEnd);
      if (end !== null && end > start) {
        body.clip = { start_sec: start, end_sec: end };
      }
    }
    if (advanced.embedSubtitles && advanced.subtitleLang) {
      body.subtitles = { langs: [advanced.subtitleLang], embed: true };
    }
    if (advanced.embedChapters) {
      body.embed_chapters = true;
    }
    if (advanced.removeSponsors) {
      body.sponsorblock = { remove_categories: ["sponsor", "selfpromo"] };
    }
    const customTags: Record<string, string> = {};
    if (advanced.customTitle.trim()) customTags.title = advanced.customTitle.trim();
    if (advanced.customArtist.trim()) customTags.artist = advanced.customArtist.trim();
    if (advanced.customAlbum.trim()) customTags.album = advanced.customAlbum.trim();
    if (advanced.normalizeLufs || Object.keys(customTags).length > 0) {
      body.audio_options = {
        normalize_lufs: advanced.normalizeLufs,
        custom_tags: customTags,
      };
    }
  }

  const resp = await fetch(`${getEngineBase()}/api/downloads`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export async function startBatchZip(params: {
  url: string;
  formatId: string;
  itemIndices: number[];
}): Promise<JobStatus> {
  const resp = await fetch(`${getEngineBase()}/api/batch/zip`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      url: params.url,
      format_id: params.formatId,
      item_indices: params.itemIndices,
    }),
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export function subscribeJobEvents(
  jobId: string,
  onUpdate: (status: JobStatus) => void,
  onError?: () => void
): () => void {
  const es = new EventSource(`${getEngineBase()}/api/downloads/${jobId}/events`);
  es.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data) as JobStatus;
      onUpdate(parsed);
      if (parsed.stage === "ready" || parsed.stage === "failed") {
        es.close();
      }
    } catch {
      // Ignore malformed chunk
    }
  };
  es.onerror = () => {
    es.close();
    onError?.();
  };
  return () => es.close();
}

export async function fetchSystemHealth(): Promise<SystemHealth> {
  const resp = await fetch(`${getEngineBase()}/api/system/health`);
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export async function saveCookies(cookiesTxt: string): Promise<{ cookies_configured: boolean }> {
  const resp = await fetch(`${getEngineBase()}/api/system/cookies`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ cookies_txt: cookiesTxt }),
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export async function clearCookies(): Promise<{ cookies_configured: boolean }> {
  const resp = await fetch(`${getEngineBase()}/api/system/cookies`, {
    method: "DELETE",
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}

export async function triggerYtdlpUpdate(): Promise<{ ok: boolean; output: string }> {
  const resp = await fetch(`${getEngineBase()}/api/system/update-ytdlp`, {
    method: "POST",
  });
  if (!resp.ok) throw new Error(await parseError(resp));
  return resp.json();
}
