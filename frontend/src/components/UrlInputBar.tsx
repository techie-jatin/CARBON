"use client";

import { ArrowRight, Clipboard, Loader2, X } from "lucide-react";
import { analyzeInputLinks } from "@/lib/platformDetect";

interface UrlInputBarProps {
  value: string;
  onChange: (value: string) => void;
  onAnalyze: (overrideText?: string) => void;
  loading: boolean;
}

export function UrlInputBar({
  value,
  onChange,
  onAnalyze,
  loading,
}: UrlInputBarProps) {
  const detected = analyzeInputLinks(value);
  const isMultiline = value.includes("\n") || detected.count > 1;

  const triggerIfValidSupported = (text: string) => {
    const info = analyzeInputLinks(text);
    if (info.count > 0 && info.platform !== "unknown" && !loading) {
      onAnalyze(text);
    }
  };

  const handlePasteClipboard = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        onChange(text);
        triggerIfValidSupported(text);
      }
    } catch {
      // Clipboard permission denied; user can paste manually
    }
  };

  const handleDirectPaste = (e: React.ClipboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const pasted = e.clipboardData?.getData("text");
    if (!pasted) return;
    // If replacing an empty field or pasting full URL(s), auto-check and analyze immediately
    if (!value.trim() || /^https?:\/\//i.test(pasted.trim()) || pasted.trim().toLowerCase().startsWith("spotify:")) {
      e.preventDefault();
      onChange(pasted);
      triggerIfValidSupported(pasted);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey && !isMultiline) {
      e.preventDefault();
      if (detected.count > 0 && !loading) {
        onAnalyze();
      }
    }
  };

  return (
    <div className="w-full">
      <div className="rounded-xl border border-[#1E1E1E] bg-[#080808] transition-colors focus-within:border-[#3A3A3A]">
        <div className="flex flex-col sm:flex-row sm:items-start gap-3 px-3.5 sm:px-4 py-3 sm:py-3.5">
          <div className="w-full min-w-0 sm:flex-1">
            {isMultiline ? (
              <textarea
                rows={3}
                value={value}
                onChange={(e) => onChange(e.target.value)}
                onPaste={handleDirectPaste}
                onKeyDown={handleKeyDown}
                aria-label="Media links input"
                placeholder="Paste one or multiple YouTube, Instagram, Facebook, Spotify, or Pinterest links..."
                className="w-full resize-none bg-transparent text-base lg:text-sm text-white placeholder-[#555555] outline-none font-mono leading-relaxed"
                spellCheck={false}
              />
            ) : (
              <input
                type="text"
                value={value}
                onChange={(e) => onChange(e.target.value)}
                onPaste={handleDirectPaste}
                onKeyDown={handleKeyDown}
                aria-label="Media link input"
                placeholder="Paste a YouTube, Instagram, Facebook, Spotify, or Pinterest link..."
                className="w-full bg-transparent text-base lg:text-sm text-white placeholder-[#555555] outline-none min-h-[36px]"
                spellCheck={false}
              />
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0 w-full sm:w-auto">
            {value ? (
              <button
                type="button"
                onClick={() => onChange("")}
                title="Clear"
                aria-label="Clear link"
                className="inline-flex items-center justify-center rounded-lg border border-[#1E1E1E] sm:border-transparent min-h-[44px] min-w-[44px] sm:min-h-[36px] sm:min-w-[36px] text-[#888888] hover:bg-[#141414] hover:text-white active:scale-[0.98] transition-all cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                onClick={handlePasteClipboard}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#1E1E1E] bg-[#0F0F0F] px-3.5 min-h-[44px] sm:min-h-[36px] text-xs text-[#A0A0A0] hover:border-[#333333] hover:text-white active:scale-[0.98] transition-all cursor-pointer"
              >
                <Clipboard className="h-3.5 w-3.5" />
                Paste
              </button>
            )}

            <button
              type="button"
              onClick={() => onAnalyze()}
              disabled={loading || detected.count === 0}
              className="flex-1 sm:flex-initial inline-flex items-center justify-center gap-1.5 rounded-lg bg-white px-4 min-h-[44px] sm:min-h-[36px] text-xs sm:text-sm font-medium text-black hover:bg-[#E5E5E5] disabled:bg-[#1A1A1A] disabled:text-[#555555] active:scale-[0.98] transition-all cursor-pointer disabled:cursor-not-allowed"
            >
              {loading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Analyzing
                </>
              ) : (
                <>
                  Analyze
                  <ArrowRight className="h-3.5 w-3.5" />
                </>
              )}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#141414] px-3.5 sm:px-4 py-2 text-[11px] text-[#666666]">
          <div className="flex items-center gap-2 min-w-0">
            {detected.count > 0 ? (
              <>
                <span className="inline-block h-1.5 w-1.5 rounded-full bg-white shrink-0" />
                <span className="text-white font-medium truncate">{detected.label}</span>
                {detected.hint && (
                  <span className="rounded border border-[#222222] bg-[#101010] px-1.5 py-0.5 font-mono text-[10px] text-[#9A9A9A] shrink-0">
                    {detected.hint}
                  </span>
                )}
              </>
            ) : (
              <span className="leading-snug">
                Supports YouTube · Instagram · Facebook · Spotify · Pinterest
              </span>
            )}
          </div>
          <span className="hidden sm:inline font-mono text-[#555555] shrink-0">
            Auto-checks on paste
          </span>
        </div>
      </div>
    </div>
  );
}
