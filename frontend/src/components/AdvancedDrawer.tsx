"use client";

import { ChevronDown, ChevronUp, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { formatDuration } from "@/lib/platformDetect";
import type {
  AdvancedOptionsState,
  Platform,
  SpotifyCandidate,
  SubtitleOption,
} from "@/lib/types";

interface AdvancedDrawerProps {
  platform: Platform;
  subtitles: SubtitleOption[];
  spotifyCandidates: SpotifyCandidate[];
  hasChapters: boolean;
  options: AdvancedOptionsState;
  onChange: (next: AdvancedOptionsState) => void;
}

export function AdvancedDrawer({
  platform,
  subtitles,
  spotifyCandidates,
  hasChapters,
  options,
  onChange,
}: AdvancedDrawerProps) {
  const [open, setOpen] = useState(false);

  const activeCount = [
    options.clipEnabled,
    options.embedSubtitles,
    options.embedChapters,
    options.removeSponsors,
    options.normalizeLufs,
    Boolean(options.customTitle || options.customArtist || options.customAlbum),
  ].filter(Boolean).length;

  return (
    <div className="rounded-xl border border-[#1A1A1A] bg-[#060606]">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="advanced-options-panel"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-4 min-h-[44px] sm:min-h-[40px] text-xs text-[#888888] hover:text-white transition-colors cursor-pointer"
      >
        <span className="inline-flex items-center gap-2">
          <SlidersHorizontal className="h-3.5 w-3.5" />
          <span>Advanced Options</span>
          {activeCount > 0 && (
            <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-black">
              {activeCount} active
            </span>
          )}
        </span>
        {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>

      {open && (
        <div
          id="advanced-options-panel"
          className="border-t border-[#161616] px-4 py-4 space-y-4 text-xs"
        >
          {/* Precision Section Clipping */}
          <div className="space-y-2">
            <label className="flex flex-wrap items-center gap-2 text-white cursor-pointer min-h-[36px]">
              <input
                type="checkbox"
                checked={options.clipEnabled}
                onChange={(e) => onChange({ ...options, clipEnabled: e.target.checked })}
                className="accent-white h-4 w-4"
              />
              <span className="font-medium">Clip Time Range</span>
              <span className="text-[#666666]">(Downloads only selected segment)</span>
            </label>
            {options.clipEnabled && (
              <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2 pl-0 sm:pl-5">
                <input
                  type="text"
                  value={options.clipStart}
                  onChange={(e) => onChange({ ...options, clipStart: e.target.value })}
                  aria-label="Clip start time"
                  placeholder="Start (e.g. 0:30 or 30)"
                  className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] font-mono text-base lg:text-xs text-white placeholder-[#555555] outline-none focus:border-[#444444]"
                />
                <input
                  type="text"
                  value={options.clipEnd}
                  onChange={(e) => onChange({ ...options, clipEnd: e.target.value })}
                  aria-label="Clip end time"
                  placeholder="End (e.g. 1:45 or 105)"
                  className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] font-mono text-base lg:text-xs text-white placeholder-[#555555] outline-none focus:border-[#444444]"
                />
              </div>
            )}
          </div>

          {/* Toggle Pills */}
          <div className="flex flex-wrap gap-2">
            {subtitles.length > 0 && (
              <div className="inline-flex flex-wrap items-center gap-2 rounded-lg border border-[#1E1E1E] bg-[#0B0B0B] px-3 min-h-[44px] sm:min-h-[34px] text-[#CCCCCC]">
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={options.embedSubtitles}
                    onChange={(e) =>
                      onChange({
                        ...options,
                        embedSubtitles: e.target.checked,
                        subtitleLang: options.subtitleLang || subtitles[0]?.lang || "en",
                      })
                    }
                    className="accent-white h-4 w-4"
                  />
                  <span>Embed Subtitles</span>
                </label>
                {options.embedSubtitles && (
                  <select
                    aria-label="Subtitle language"
                    value={options.subtitleLang}
                    onChange={(e) => onChange({ ...options, subtitleLang: e.target.value })}
                    className="bg-black border border-[#2A2A2A] rounded px-2 py-1 font-mono text-base lg:text-[11px] text-white outline-none"
                  >
                    {subtitles.map((s) => (
                      <option key={`${s.lang}_${s.is_auto}`} value={s.lang}>
                        {s.lang}
                      </option>
                    ))}
                  </select>
                )}
              </div>
            )}

            {hasChapters && (
              <label className="inline-flex items-center gap-2 rounded-lg border border-[#1E1E1E] bg-[#0B0B0B] px-3 min-h-[44px] sm:min-h-[34px] text-[#CCCCCC] cursor-pointer">
                <input
                  type="checkbox"
                  checked={options.embedChapters}
                  onChange={(e) => onChange({ ...options, embedChapters: e.target.checked })}
                  className="accent-white h-4 w-4"
                />
                <span>Embed Chapters</span>
              </label>
            )}

            {platform === "youtube" && (
              <label className="inline-flex items-center gap-2 rounded-lg border border-[#1E1E1E] bg-[#0B0B0B] px-3 min-h-[44px] sm:min-h-[34px] text-[#CCCCCC] cursor-pointer">
                <input
                  type="checkbox"
                  checked={options.removeSponsors}
                  onChange={(e) => onChange({ ...options, removeSponsors: e.target.checked })}
                  className="accent-white h-4 w-4"
                />
                <span>Skip Sponsors (SponsorBlock)</span>
              </label>
            )}

            <label className="inline-flex items-center gap-2 rounded-lg border border-[#1E1E1E] bg-[#0B0B0B] px-3 min-h-[44px] sm:min-h-[34px] text-[#CCCCCC] cursor-pointer">
              <input
                type="checkbox"
                checked={options.normalizeLufs}
                onChange={(e) => onChange({ ...options, normalizeLufs: e.target.checked })}
                className="accent-white h-4 w-4"
              />
              <span>Normalize Audio (-14 LUFS)</span>
            </label>
          </div>

          {/* Spotify Match Switcher */}
          {spotifyCandidates.length > 0 && (
            <div className="space-y-1.5">
              <div className="font-medium text-white">Spotify Audio Source Match</div>
              <select
                aria-label="Spotify audio source match"
                value={options.spotifyVideoId || spotifyCandidates[0].video_id}
                onChange={(e) => onChange({ ...options, spotifyVideoId: e.target.value })}
                className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] font-mono text-base lg:text-xs text-white outline-none focus:border-[#444444]"
              >
                {spotifyCandidates.map((c) => (
                  <option key={c.video_id} value={c.video_id}>
                    [{c.confidence}%] {c.title} — {c.channel} ({formatDuration(c.duration_sec)})
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Custom ID3 / Audio Metadata Tags */}
          <div className="space-y-1.5">
            <div className="font-medium text-white">Audio Tag Overrides (Optional)</div>
            <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-2">
              <input
                type="text"
                value={options.customTitle}
                onChange={(e) => onChange({ ...options, customTitle: e.target.value })}
                aria-label="Title override"
                placeholder="Title override"
                className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] text-base lg:text-xs text-white placeholder-[#555555] outline-none focus:border-[#444444]"
              />
              <input
                type="text"
                value={options.customArtist}
                onChange={(e) => onChange({ ...options, customArtist: e.target.value })}
                aria-label="Artist override"
                placeholder="Artist override"
                className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] text-base lg:text-xs text-white placeholder-[#555555] outline-none focus:border-[#444444]"
              />
              <input
                type="text"
                value={options.customAlbum}
                onChange={(e) => onChange({ ...options, customAlbum: e.target.value })}
                aria-label="Album override"
                placeholder="Album override"
                className="w-full rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[36px] text-base lg:text-xs text-white placeholder-[#555555] outline-none focus:border-[#444444]"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
