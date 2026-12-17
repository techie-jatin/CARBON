import type { Platform } from "./types";

export interface DetectedLink {
  platform: Platform;
  label: string;
  hint: string;
  count: number;
  urls: string[];
}

const URL_RE = /https?:\/\/[^\s<>"'\])]+/gi;

export function extractUrlsFromText(input: string): string[] {
  const trimmed = input.trim();
  if (!trimmed) return [];
  if (trimmed.toLowerCase().startsWith("spotify:")) {
    return [trimmed];
  }
  const matches = trimmed.match(URL_RE) ?? [];
  return Array.from(new Set(matches.map((u) => u.replace(/[.,;!?]+$/, ""))));
}

export function detectPlatform(url: string): { platform: Platform; label: string; hint: string } {
  const lower = url.toLowerCase();
  if (lower.includes("youtube.com") || lower.includes("youtu.be")) {
    if (lower.includes("/shorts/")) return { platform: "youtube", label: "YouTube", hint: "Shorts" };
    if (lower.includes("playlist?list=")) return { platform: "youtube", label: "YouTube", hint: "Playlist" };
    if (lower.includes("music.youtube.com")) return { platform: "youtube", label: "YouTube Music", hint: "Audio" };
    return { platform: "youtube", label: "YouTube", hint: "Video" };
  }
  if (lower.includes("instagram.com") || lower.includes("instagr.am")) {
    if (lower.includes("/reel")) return { platform: "instagram", label: "Instagram", hint: "Reel" };
    if (lower.includes("/p/")) return { platform: "instagram", label: "Instagram", hint: "Post / Carousel" };
    return { platform: "instagram", label: "Instagram", hint: "Media" };
  }
  if (lower.includes("facebook.com") || lower.includes("fb.watch") || lower.includes("fb.com")) {
    if (lower.includes("/reel")) return { platform: "facebook", label: "Facebook", hint: "Reel" };
    return { platform: "facebook", label: "Facebook", hint: "Video" };
  }
  if (lower.includes("spotify.com") || lower.includes("spotify.link") || lower.startsWith("spotify:")) {
    if (lower.includes("/playlist/")) return { platform: "spotify", label: "Spotify", hint: "Playlist" };
    if (lower.includes("/album/")) return { platform: "spotify", label: "Spotify", hint: "Album" };
    return { platform: "spotify", label: "Spotify", hint: "Track" };
  }
  if (lower.includes("pinterest.") || lower.includes("pin.it")) {
    if (lower.includes("pin.it")) return { platform: "pinterest", label: "Pinterest", hint: "Short Link" };
    return { platform: "pinterest", label: "Pinterest", hint: "Pin" };
  }
  return { platform: "unknown", label: "Unsupported", hint: "" };
}

export function analyzeInputLinks(input: string): DetectedLink {
  const urls = extractUrlsFromText(input);
  if (urls.length === 0) {
    return { platform: "unknown", label: "", hint: "", count: 0, urls: [] };
  }
  const first = detectPlatform(urls[0]);
  return {
    platform: first.platform,
    label: first.label,
    hint: urls.length > 1 ? `${urls.length} links` : first.hint,
    count: urls.length,
    urls,
  };
}

export function formatBytes(bytes?: number | null): string {
  if (!bytes || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB"];
  let val = bytes;
  for (const unit of units) {
    if (val < 1024 || unit === "GB") {
      return unit === "B" ? `${Math.round(val)} B` : `${val.toFixed(1)} ${unit}`;
    }
    val /= 1024;
  }
  return `${bytes} B`;
}

export function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return "—";
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, "0")}:${String(sec).padStart(2, "0")}`;
  }
  return `${m}:${String(sec).padStart(2, "0")}`;
}

export function parseTimestampToSeconds(raw: string): number | null {
  const t = raw.trim();
  if (!t) return null;
  if (/^\d+(\.\d+)?$/.test(t)) return Number(t);
  const parts = t.split(":").map(Number);
  if (parts.some(Number.isNaN)) return null;
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return null;
}
