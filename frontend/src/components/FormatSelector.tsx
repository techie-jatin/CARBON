"use client";

import { Download, Film, Image as ImageIcon, Music, VolumeX } from "lucide-react";
import { useState } from "react";
import { formatBytes } from "@/lib/platformDetect";
import type { FormatOption, SubtitleOption } from "@/lib/types";

interface FormatSelectorProps {
  formats: FormatOption[];
  subtitles: SubtitleOption[];
  recommendedId?: string | null;
  onDownload: (formatId: string) => void;
  disabled?: boolean;
}

type TabKey = "video_audio" | "audio_only" | "video_only" | "assets";

export function FormatSelector({
  formats,
  subtitles,
  recommendedId,
  onDownload,
  disabled,
}: FormatSelectorProps) {
  const hasVideoAudio = formats.some((f) => f.category === "video_audio");
  const hasAudioOnly = formats.some((f) => f.category === "audio_only");
  const hasVideoOnly = formats.some((f) => f.category === "video_only");
  const defaultTab: TabKey = hasVideoAudio
    ? "video_audio"
    : hasAudioOnly
      ? "audio_only"
      : hasVideoOnly
        ? "video_only"
        : "assets";
  const [activeTab, setActiveTab] = useState<TabKey>(defaultTab);

  const grouped: Record<TabKey, FormatOption[]> = {
    video_audio: formats.filter((f) => f.category === "video_audio"),
    audio_only: formats.filter((f) => f.category === "audio_only"),
    video_only: formats.filter((f) => f.category === "video_only"),
    assets: formats.filter((f) => f.category === "asset"),
  };

  const tabs: Array<{ key: TabKey; label: string; count: number; icon: React.ReactNode }> = [
    { key: "video_audio", label: "Video + Audio", count: grouped.video_audio.length, icon: <Film className="h-3.5 w-3.5" /> },
    { key: "audio_only", label: "Audio Only", count: grouped.audio_only.length, icon: <Music className="h-3.5 w-3.5" /> },
    { key: "video_only", label: "Video Only", count: grouped.video_only.length, icon: <VolumeX className="h-3.5 w-3.5" /> },
    { key: "assets", label: "Assets & Subs", count: grouped.assets.length + (subtitles.length > 0 ? 1 : 0), icon: <ImageIcon className="h-3.5 w-3.5" /> },
  ];

  const currentList = grouped[activeTab];

  return (
    <div className="space-y-3 min-w-0">
      {/* Minimal Swipeable Tab Pills */}
      <div className="relative border-b border-[#181818] pb-3">
        <div
          role="tablist"
          aria-label="Format categories"
          className="flex flex-nowrap overflow-x-auto no-scrollbar sm:flex-wrap gap-1.5 pr-6 sm:pr-0"
        >
          {tabs.map((tab) => {
            if (tab.count === 0 && tab.key !== activeTab) return null;
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.key)}
                className={`shrink-0 inline-flex items-center gap-1.5 rounded-lg px-3 min-h-[40px] sm:min-h-[34px] text-xs transition-all active:scale-[0.98] cursor-pointer ${
                  isActive
                    ? "bg-white text-black font-medium"
                    : "border border-[#1E1E1E] bg-[#0A0A0A] text-[#888888] hover:border-[#333333] hover:text-white"
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
                <span className={`font-mono text-[10px] ${isActive ? "text-black/70" : "text-[#555555]"}`}>
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>
        <div className="pointer-events-none absolute right-0 top-0 bottom-3 w-6 bg-gradient-to-l from-black to-transparent sm:hidden" />
      </div>

      {/* Format Rows */}
      <div
        role="tabpanel"
        className="divide-y divide-[#151515] rounded-xl border border-[#1A1A1A] bg-[#060606] overflow-hidden"
      >
        {currentList.length === 0 && activeTab !== "assets" && (
          <div className="px-4 py-6 text-center text-xs text-[#555555]">
            No formats in this category.
          </div>
        )}

        {currentList.map((fmt) => {
          const isBest = fmt.format_id === recommendedId;
          const sizeText = formatBytes(fmt.estimated_size_bytes);
          return (
            <div
              key={fmt.format_id}
              className="flex flex-col min-[420px]:flex-row min-[420px]:items-center justify-between gap-2.5 sm:gap-4 px-3.5 sm:px-4 py-3 hover:bg-[#0D0D0D] transition-colors"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
                  <span className="text-sm font-medium text-white">{fmt.label}</span>
                  {isBest && (
                    <span className="rounded border border-white/25 bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-white">
                      BEST
                    </span>
                  )}
                  {fmt.hdr && (
                    <span className="rounded border border-[#2C2C2C] bg-[#141414] px-1.5 py-0.5 font-mono text-[10px] text-[#D0D0D0]">
                      HDR
                    </span>
                  )}
                  <span className="rounded border border-[#1E1E1E] bg-[#0F0F0F] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#999999]">
                    {fmt.container}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#777777] font-mono line-clamp-2 sm:truncate">
                  {sizeText !== "—" && (
                    <span className="sm:hidden text-[#A5A5A5]">{sizeText} · </span>
                  )}
                  {fmt.sublabel}
                </p>
              </div>

              <div className="flex items-center justify-end gap-3 shrink-0">
                <span className="hidden sm:inline font-mono text-xs text-[#777777]">
                  {sizeText}
                </span>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => onDownload(fmt.format_id)}
                  className="w-full min-[420px]:w-auto inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#262626] bg-[#111111] px-3.5 min-h-[44px] sm:min-h-[36px] text-xs font-medium text-white hover:border-white hover:bg-white hover:text-black disabled:opacity-40 active:scale-[0.98] transition-all cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download
                </button>
              </div>
            </div>
          );
        })}

        {activeTab === "assets" && subtitles.length > 0 && (
          <div className="px-3.5 sm:px-4 py-3 space-y-2">
            <div className="text-xs font-medium text-[#A0A0A0]">
              Available Subtitles ({subtitles.length})
            </div>
            <div className="flex flex-wrap gap-1.5">
              {subtitles.slice(0, 16).map((s) =>
                s.url ? (
                  <a
                    key={`${s.lang}_${s.is_auto}`}
                    href={s.url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center rounded border border-[#222222] bg-[#0E0E0E] px-2.5 min-h-[36px] sm:min-h-[28px] font-mono text-[11px] text-[#A0A0A0] hover:border-[#444444] hover:text-white transition-colors"
                  >
                    {s.lang} · {s.ext}
                    {s.is_auto ? " (auto)" : ""}
                  </a>
                ) : (
                  <span
                    key={`${s.lang}_${s.is_auto}`}
                    className="inline-flex items-center rounded border border-[#1A1A1A] bg-[#0A0A0A] px-2.5 min-h-[36px] sm:min-h-[28px] font-mono text-[11px] text-[#666666]"
                  >
                    {s.lang} · {s.ext}
                    {s.is_auto ? " (auto)" : ""}
                  </span>
                )
              )}
            </div>
            <p className="text-[11px] text-[#555555]">
              Tip: Enable &quot;Embed Subtitles&quot; in Advanced Options to soft-embed captions into MP4/MKV.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
