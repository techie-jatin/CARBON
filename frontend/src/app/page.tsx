"use client";

import {
  AlertTriangle,
  Download,
  ExternalLink,
  Settings2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import carbonLogo from "@/assets/carbon-dioxide.png";
import { AdvancedDrawer } from "@/components/AdvancedDrawer";
import { CollectionList } from "@/components/CollectionList";
import { FormatSelector } from "@/components/FormatSelector";
import { JobProgressBar } from "@/components/JobProgressBar";
import { SystemModal } from "@/components/SystemModal";
import { UrlInputBar } from "@/components/UrlInputBar";
import {
  analyzeBulk,
  analyzeUrl,
  getEngineBase,
  startBatchZip,
  startDownload,
  subscribeJobEvents,
} from "@/lib/api";
import {
  analyzeInputLinks,
  formatBytes,
  formatDuration,
} from "@/lib/platformDetect";
import type {
  AdvancedOptionsState,
  JobStatus,
  MediaManifest,
} from "@/lib/types";

const INITIAL_ADVANCED: AdvancedOptionsState = {
  clipEnabled: false,
  clipStart: "",
  clipEnd: "",
  embedSubtitles: false,
  subtitleLang: "",
  embedChapters: false,
  removeSponsors: false,
  normalizeLufs: false,
  customTitle: "",
  customArtist: "",
  customAlbum: "",
  spotifyVideoId: undefined,
};

export default function HomePage() {
  const [inputText, setInputText] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [manifest, setManifest] = useState<MediaManifest | null>(null);
  const [bulkItems, setBulkItems] = useState<
    Array<{ url: string; ok: boolean; manifest?: MediaManifest; error?: string }>
  >([]);
  const [advanced, setAdvanced] = useState<AdvancedOptionsState>(INITIAL_ADVANCED);
  const [jobs, setJobs] = useState<JobStatus[]>([]);
  const [modalOpen, setModalOpen] = useState(false);

  const triggeredSaveRef = useRef<Set<string>>(new Set());
  const unsubscribersRef = useRef<Array<() => void>>([]);

  useEffect(() => {
    return () => {
      unsubscribersRef.current.forEach((u) => u());
    };
  }, []);

  const trackJob = (initialJob: JobStatus) => {
    setJobs((prev) => {
      const exists = prev.some((j) => j.job_id === initialJob.job_id);
      return exists
        ? prev.map((j) => (j.job_id === initialJob.job_id ? initialJob : j))
        : [initialJob, ...prev];
    });

    const unsub = subscribeJobEvents(initialJob.job_id, (updated) => {
      setJobs((prev) =>
        prev.map((j) => (j.job_id === updated.job_id ? updated : j))
      );
      if (
        updated.stage === "ready" &&
        updated.download_url &&
        !triggeredSaveRef.current.has(updated.job_id)
      ) {
        triggeredSaveRef.current.add(updated.job_id);
        const a = document.createElement("a");
        a.href = `${getEngineBase()}${updated.download_url}`;
        a.download = updated.filename || "download";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    });
    unsubscribersRef.current.push(unsub);
  };

  const handleAnalyze = async (overrideUrl?: string) => {
    const raw = overrideUrl ?? inputText;
    const detected = analyzeInputLinks(raw);
    if (detected.count === 0) return;

    setAnalyzing(true);
    setError(null);
    setManifest(null);
    setBulkItems([]);
    setAdvanced(INITIAL_ADVANCED);

    try {
      if (detected.count === 1) {
        const res = await analyzeUrl(detected.urls[0]);
        setManifest(res);
      } else {
        const results = await analyzeBulk(detected.urls);
        setBulkItems(results);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyze link.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleDownload = async (
    targetUrl: string,
    formatId: string,
    itemIndex?: number,
    useAdvanced = true
  ) => {
    setError(null);
    try {
      const job = await startDownload({
        url: targetUrl,
        formatId,
        itemIndex,
        advanced: useAdvanced ? advanced : undefined,
      });
      trackJob(job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start download.");
    }
  };

  const handleBatchZip = async (formatId: string, itemIndices: number[]) => {
    if (!manifest) return;
    setError(null);
    try {
      const job = await startBatchZip({
        url: manifest.canonical_url,
        formatId,
        itemIndices,
      });
      trackJob(job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create ZIP batch.");
    }
  };

  const recommendedFmt = manifest
    ? manifest.formats.find((f) => f.format_id === manifest.recommended_format_id) ||
      manifest.formats[0]
    : null;

  const hasResult = Boolean(manifest) || bulkItems.length > 0 || jobs.length > 0;
  const containerWidth = manifest
    ? "max-w-6xl min-[1440px]:max-w-7xl"
    : bulkItems.length > 0
      ? "max-w-4xl"
      : "max-w-3xl";

  const isSquareMedia =
    manifest?.platform === "spotify" ||
    manifest?.kind === "track" ||
    manifest?.kind === "album";
  const isPortraitMedia =
    manifest?.kind === "short" || manifest?.kind === "reel";

  const thumbFrameClass = isSquareMedia
    ? "aspect-square w-36 mx-auto sm:mx-0 lg:w-44"
    : isPortraitMedia
      ? "aspect-[9/16] max-h-56 w-auto mx-auto sm:mx-0 sm:w-32 lg:w-40 lg:max-h-64"
      : "aspect-video w-full sm:w-48 lg:w-full";

  return (
    <div className="min-h-dvh bg-black text-white flex flex-col overflow-x-clip">
      {/* Minimal Header */}
      <header className="border-b border-[#141414]">
        <div
          className={`mx-auto flex ${containerWidth} items-center justify-between pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] sm:px-6 h-14 transition-[max-width] duration-200`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src={carbonLogo.src}
              alt="CARBON logo"
              className="h-6 w-6 object-contain invert shrink-0"
            />
            <span className="text-xs font-semibold tracking-[0.18em] uppercase text-white">
              CARBON
            </span>
            <span className="hidden sm:inline font-mono text-[11px] text-[#555555]">
              // MEDIA ENGINE
            </span>
          </div>

          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#1C1C1C] bg-[#080808] px-3 min-h-[40px] sm:min-h-[32px] text-xs text-[#999999] hover:border-[#333333] hover:text-white active:scale-[0.98] transition-all cursor-pointer shrink-0"
          >
            <Settings2 className="h-3.5 w-3.5" />
            <span>Engine & Cookies</span>
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main
        className={`mx-auto w-full ${containerWidth} flex-1 pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] sm:px-6 transition-[max-width] duration-200 ${
          hasResult ? "py-6 sm:py-8 space-y-6" : "flex flex-col items-center justify-center py-12 sm:py-16"
        }`}
      >
        {/* Hero Input */}
        <div className="w-full space-y-5">
          {!hasResult && (
            <div className="text-center space-y-2 mb-6">
              <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-white">
                Paste a link. Get every quality.
              </h1>
              <p className="text-xs sm:text-sm text-[#666666]">
                Automatic detection & high-speed extraction for YouTube, Instagram, Facebook, Spotify, and Pinterest.
              </p>
            </div>
          )}

          <UrlInputBar
            value={inputText}
            onChange={setInputText}
            onAnalyze={(override) => handleAnalyze(override)}
            loading={analyzing}
          />
        </div>

        {/* Error Banner */}
        {error && (
          <div className="flex items-start gap-2.5 rounded-xl border border-[#331818] bg-[#0F0707] px-4 py-3 text-xs text-[#FF8888] min-w-0 [overflow-wrap:anywhere]">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
            <span className="min-w-0">{error}</span>
          </div>
        )}

        {/* Active & Completed Downloads Tray (Always visible above single or batch grids) */}
        <JobProgressBar jobs={jobs} />

        {/* Single Link Result Workspace (1-col mobile/tablet -> 2-col desktop/ultrawide) */}
        {manifest && (
          <section className="grid grid-cols-1 lg:grid-cols-[360px_1fr] min-[1440px]:grid-cols-[400px_1fr] gap-6 items-start">
            {/* Left Column: Media Preview + Best Quality + Advanced Options (sticky only on >=840px tall screens to avoid nested-scroll clipping on 720p laptops) */}
            <div className="space-y-4 [@media(min-height:840px)]:lg:sticky [@media(min-height:840px)]:lg:top-6 min-w-0">
              <div className="rounded-2xl border border-[#1C1C1C] bg-[#070707] p-4 sm:p-5">
                <div className="flex flex-col sm:flex-row lg:flex-col gap-4">
                  {manifest.thumbnail_url && (
                    <div
                      className={`relative ${thumbFrameClass} shrink-0 overflow-hidden rounded-xl border border-[#1A1A1A] bg-black`}
                    >
                      <img
                        src={manifest.thumbnail_url}
                        alt={manifest.title}
                        className="h-full w-full object-cover"
                      />
                      {manifest.duration_sec && (
                        <span className="absolute bottom-1.5 right-1.5 rounded bg-black/85 px-1.5 py-0.5 font-mono text-[10px] text-white">
                          {formatDuration(manifest.duration_sec)}
                        </span>
                      )}
                    </div>
                  )}

                  <div className="flex flex-1 flex-col justify-between gap-3 min-w-0">
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="rounded border border-[#262626] bg-[#111111] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-white">
                          {manifest.platform}
                        </span>
                        <span className="rounded border border-[#1A1A1A] bg-black px-2 py-0.5 font-mono text-[10px] uppercase text-[#888888]">
                          {manifest.kind}
                        </span>
                        {manifest.cached && (
                          <span className="font-mono text-[10px] text-[#555555]">
                            cached
                          </span>
                        )}
                      </div>

                      <h2 className="text-base sm:text-lg font-medium text-white leading-snug line-clamp-2 [overflow-wrap:anywhere]">
                        {manifest.title}
                      </h2>

                      <div className="flex items-center gap-3 text-xs text-[#777777] min-w-0">
                        {manifest.uploader && (
                          <span className="truncate">{manifest.uploader}</span>
                        )}
                        {manifest.webpage_url && (
                          <a
                            href={manifest.webpage_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 min-h-[36px] sm:min-h-[24px] hover:text-white transition-colors shrink-0"
                          >
                            <ExternalLink className="h-3 w-3" />
                            Source
                          </a>
                        )}
                      </div>
                    </div>

                    {/* Hero 1-Click Best Quality Button */}
                    {recommendedFmt && manifest.items.length === 0 && (
                      <div className="pt-1">
                        <button
                          type="button"
                          onClick={() =>
                            handleDownload(manifest.canonical_url, recommendedFmt.format_id)
                          }
                          className="w-full sm:w-auto lg:w-full inline-flex flex-wrap items-center justify-center gap-2 rounded-xl bg-white px-4 py-2.5 min-h-[44px] text-xs sm:text-sm font-medium text-black hover:bg-[#E5E5E5] active:scale-[0.99] transition-all cursor-pointer"
                        >
                          <Download className="h-4 w-4 shrink-0" />
                          <span>Download Best Quality</span>
                          <span className="font-mono text-[11px] text-black/70">
                            {recommendedFmt.label} · {recommendedFmt.container.toUpperCase()}
                            {recommendedFmt.estimated_size_bytes
                              ? ` · ${formatBytes(recommendedFmt.estimated_size_bytes)}`
                              : ""}
                          </span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {manifest.warnings.length > 0 && (
                  <div className="mt-4 rounded-lg border border-[#1E1E1E] bg-black px-3 py-2 text-[11px] text-[#888888] [overflow-wrap:anywhere]">
                    {manifest.warnings.join(" ")}
                  </div>
                )}
              </div>

              {/* Hidden-by-Default Advanced Tools */}
              <AdvancedDrawer
                key={`adv_${manifest.canonical_url}`}
                platform={manifest.platform}
                subtitles={manifest.subtitles}
                spotifyCandidates={manifest.spotify_candidates}
                hasChapters={manifest.chapters.length > 0}
                options={advanced}
                onChange={setAdvanced}
              />
            </div>

            {/* Right Column: Collection Items + Full Tabbed Format Matrix */}
            <div className="space-y-4 min-w-0">
              {manifest.items.length > 0 && (
                <CollectionList
                  key={`col_${manifest.canonical_url}`}
                  items={manifest.items}
                  formats={manifest.formats}
                  recommendedId={manifest.recommended_format_id}
                  onDownloadItem={(idx, fmtId) =>
                    handleDownload(manifest.canonical_url, fmtId, idx)
                  }
                  onInspectUrl={(url) => {
                    setInputText(url);
                    handleAnalyze(url);
                  }}
                  onBatchZip={handleBatchZip}
                />
              )}

              <FormatSelector
                key={`fmt_${manifest.canonical_url}`}
                formats={manifest.formats}
                subtitles={manifest.subtitles}
                recommendedId={manifest.recommended_format_id}
                onDownload={(fmtId) => handleDownload(manifest.canonical_url, fmtId)}
              />
            </div>
          </section>
        )}

        {/* Bulk Multi-URL Results */}
        {bulkItems.length > 0 && (
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-medium uppercase tracking-wider text-[#666666]">
                Batch Queue ({bulkItems.length} links)
              </div>
              <button
                type="button"
                onClick={() => {
                  bulkItems.forEach((entry) => {
                    if (entry.ok && entry.manifest?.recommended_format_id) {
                      handleDownload(
                        entry.manifest.canonical_url,
                        entry.manifest.recommended_format_id,
                        undefined,
                        false
                      );
                    }
                  });
                }}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-white px-3.5 min-h-[40px] sm:min-h-[34px] text-xs font-medium text-black hover:bg-[#E5E5E5] active:scale-[0.98] transition-all cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                Download All Best
              </button>
            </div>

            <div className="divide-y divide-[#161616] rounded-xl border border-[#1C1C1C] bg-[#070707]">
              {bulkItems.map((entry, idx) => (
                <div
                  key={idx}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-3.5 sm:px-4 py-3"
                >
                  <div className="min-w-0 flex-1">
                    {entry.ok && entry.manifest ? (
                      <>
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="rounded border border-[#242424] bg-[#111111] px-1.5 py-0.5 font-mono text-[10px] uppercase text-white shrink-0">
                            {entry.manifest.platform}
                          </span>
                          <span className="truncate text-sm font-medium text-white">
                            {entry.manifest.title}
                          </span>
                        </div>
                        <div className="mt-0.5 font-mono text-[11px] text-[#666666] truncate">
                          {entry.manifest.canonical_url}
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="text-xs font-mono text-[#FF7777] [overflow-wrap:anywhere]">
                          {entry.error || "Failed"}
                        </div>
                        <div className="truncate text-[11px] text-[#555555] font-mono">
                          {entry.url}
                        </div>
                      </>
                    )}
                  </div>

                  {entry.ok && entry.manifest && (
                    <div className="flex items-center gap-2 shrink-0 w-full sm:w-auto">
                      <button
                        type="button"
                        onClick={() => {
                          setManifest(entry.manifest!);
                          setBulkItems([]);
                        }}
                        className="flex-1 sm:flex-initial rounded-lg border border-[#222222] bg-[#0E0E0E] px-3 min-h-[44px] sm:min-h-[34px] text-xs text-[#A0A0A0] hover:text-white cursor-pointer"
                      >
                        All Formats
                      </button>
                      {entry.manifest.recommended_format_id && (
                        <button
                          type="button"
                          onClick={() =>
                            handleDownload(
                              entry.manifest!.canonical_url,
                              entry.manifest!.recommended_format_id!,
                              undefined,
                              false
                            )
                          }
                          className="flex-1 sm:flex-initial inline-flex items-center justify-center gap-1 rounded-lg bg-white px-3.5 min-h-[44px] sm:min-h-[34px] text-xs font-medium text-black hover:bg-[#E5E5E5] cursor-pointer"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Best
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}
      </main>

      <footer className="border-t border-[#121212] pt-4 pb-[max(1rem,env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] text-center text-[11px] text-[#4A4A4A]">
        Intended for downloading personal, Creative Commons, or authorized public media.
      </footer>

      <SystemModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
}
