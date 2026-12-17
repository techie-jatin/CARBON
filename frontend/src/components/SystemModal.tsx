"use client";

import { Check, KeyRound, RefreshCw, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import {
  clearCookies,
  fetchSystemHealth,
  getEngineBase,
  saveCookies,
  setEngineBase,
  triggerYtdlpUpdate,
} from "@/lib/api";
import type { SystemHealth } from "@/lib/types";

interface SystemModalProps {
  open: boolean;
  onClose: () => void;
}

export function SystemModal({ open, onClose }: SystemModalProps) {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [cookiesText, setCookiesText] = useState("");
  const [engineUrl, setEngineUrl] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [updating, setUpdating] = useState(false);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  const loadHealth = async () => {
    try {
      setHealth(await fetchSystemHealth());
    } catch {
      setHealth(null);
    }
  };

  useEffect(() => {
    if (!open) return;
    setEngineUrl(getEngineBase());
    loadHealth();
    setStatusMsg(null);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const prevFocused = document.activeElement as HTMLElement | null;
    setTimeout(() => closeBtnRef.current?.focus(), 0);

    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => {
      window.removeEventListener("keydown", handleKey);
      document.body.style.overflow = prevOverflow;
      prevFocused?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  const handleSaveCookies = async () => {
    if (!cookiesText.trim()) return;
    const res = await saveCookies(cookiesText);
    setCookiesText("");
    setStatusMsg(res.cookies_configured ? "Encrypted cookies saved locally." : "Cleared.");
    await loadHealth();
  };

  const handleClearCookies = async () => {
    await clearCookies();
    setStatusMsg("Session cookies removed.");
    await loadHealth();
  };

  const handleUpdateYtdlp = async () => {
    setUpdating(true);
    setStatusMsg(null);
    try {
      const res = await triggerYtdlpUpdate();
      setStatusMsg(res.ok ? "yt-dlp updated to latest build." : "Update failed.");
      await loadHealth();
    } finally {
      setUpdating(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="system-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/85 p-0 sm:p-4"
    >
      <div className="flex flex-col w-full max-w-lg max-h-[85dvh] rounded-t-2xl sm:rounded-2xl border border-[#222222] bg-[#080808] overflow-hidden">
        <div className="flex items-center justify-between border-b border-[#181818] px-4 sm:px-5 py-3.5 shrink-0 bg-[#080808]">
          <div id="system-modal-title" className="text-sm font-medium text-white">
            Engine Diagnostics & Cookies
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="inline-flex items-center justify-center rounded-lg min-h-[44px] min-w-[44px] sm:min-h-[32px] sm:min-w-[32px] -mr-2 text-[#777777] hover:bg-[#141414] hover:text-white cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto overscroll-contain px-4 sm:px-5 py-4 pb-[max(1.25rem,env(safe-area-inset-bottom))] space-y-5">
          {/* Engine Endpoint URL */}
          <div className="space-y-2">
            <label htmlFor="engine-url-input" className="block text-xs text-[#888888]">
              Engine API Endpoint
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                id="engine-url-input"
                type="url"
                value={engineUrl}
                onChange={(e) => setEngineUrl(e.target.value)}
                placeholder="http://127.0.0.1:8000"
                className="flex-1 min-w-0 rounded-lg border border-[#222222] bg-black px-3 min-h-[44px] sm:min-h-[34px] font-mono text-base lg:text-xs text-white placeholder-[#444444] outline-none focus:border-[#444444]"
              />
              <button
                type="button"
                onClick={async () => {
                  setEngineBase(engineUrl);
                  setStatusMsg(`Engine endpoint set to ${getEngineBase()}`);
                  await loadHealth();
                }}
                className="shrink-0 rounded-lg border border-[#242424] bg-[#111111] px-3.5 min-h-[44px] sm:min-h-[34px] text-xs text-white hover:border-[#444444] cursor-pointer"
              >
                Connect
              </button>
              <button
                type="button"
                onClick={async () => {
                  setEngineBase("");
                  const def = getEngineBase();
                  setEngineUrl(def);
                  setStatusMsg(`Reset to default endpoint: ${def}`);
                  await loadHealth();
                }}
                className="shrink-0 rounded-lg border border-[#1E1E1E] bg-black px-3 min-h-[44px] sm:min-h-[34px] text-xs text-[#888888] hover:text-white cursor-pointer"
              >
                Reset
              </button>
            </div>
          </div>

          {/* Binaries & Health */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs text-[#888888]">Core Binaries</span>
              <button
                type="button"
                onClick={handleUpdateYtdlp}
                disabled={updating}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#242424] bg-[#111111] px-3 min-h-[40px] sm:min-h-[30px] text-[11px] text-white hover:border-[#444444] disabled:opacity-40 cursor-pointer"
              >
                <RefreshCw className={`h-3 w-3 ${updating ? "animate-spin" : ""}`} />
                Update yt-dlp
              </button>
            </div>

            {health ? (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 font-mono text-xs">
                <div className="min-w-0 rounded-lg border border-[#191919] bg-black px-3 py-2">
                  <div className="text-[10px] text-[#666666]">yt-dlp</div>
                  <div className="text-white truncate">{health.yt_dlp_version}</div>
                </div>
                <div className="min-w-0 rounded-lg border border-[#191919] bg-black px-3 py-2">
                  <div className="text-[10px] text-[#666666]">Free Disk</div>
                  <div className="text-white">{health.free_disk_gb} GB</div>
                </div>
                <div className="min-w-0 rounded-lg border border-[#191919] bg-black px-3 py-2">
                  <div className="text-[10px] text-[#666666]">Workers</div>
                  <div className="text-white">
                    {health.active_workers}/{health.max_concurrent_jobs}
                  </div>
                </div>
                <div className="min-w-0 flex items-center justify-between rounded-lg border border-[#191919] bg-black px-3 py-2">
                  <span className="text-[#888888] truncate">proxy</span>
                  <span className={health.proxy_configured ? "text-white" : "text-[#777777]"}>
                    {health.proxy_configured ? "ACTIVE" : "DIRECT"}
                  </span>
                </div>
                {Object.entries(health.binaries).map(([bin, ok]) => (
                  <div
                    key={bin}
                    className="min-w-0 flex items-center justify-between rounded-lg border border-[#191919] bg-black px-3 py-2"
                  >
                    <span className="text-[#888888] truncate">{bin}</span>
                    <span className={ok ? "text-white" : "text-[#FF5555]"}>
                      {ok ? "OK" : "MISSING"}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg border border-[#2A1515] bg-[#120808] px-3 py-2 text-xs text-[#FF8080]">
                Engine offline on port 8000. Start the FastAPI server to inspect diagnostics.
              </div>
            )}
          </div>

          {/* Encrypted Cookies Vault */}
          <div className="space-y-2 border-t border-[#181818] pt-4">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-white">
                <KeyRound className="h-3.5 w-3.5" />
                Encrypted Cookie Vault
              </span>
              <span className="font-mono text-[11px] text-[#777777]">
                {health?.cookies_configured ? "Configured" : "Not set"}
              </span>
            </div>
            <p className="text-[11px] text-[#666666]">
              Optional: Paste Netscape `cookies.txt` (prefer a secondary account) to unlock login-gated Instagram posts or age-restricted YouTube videos. Stored encrypted locally.
            </p>
            <textarea
              rows={3}
              aria-label="Netscape cookies.txt content"
              value={cookiesText}
              onChange={(e) => setCookiesText(e.target.value)}
              placeholder="# Netscape HTTP Cookie File..."
              className="w-full rounded-lg border border-[#222222] bg-black p-2.5 font-mono text-base lg:text-[11px] text-white placeholder-[#444444] outline-none focus:border-[#444444]"
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                onClick={handleClearCookies}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#222222] px-3 min-h-[44px] sm:min-h-[34px] text-xs text-[#888888] hover:text-white cursor-pointer"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear Vault
              </button>
              <button
                type="button"
                onClick={handleSaveCookies}
                disabled={!cookiesText.trim()}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-white px-3.5 min-h-[44px] sm:min-h-[34px] text-xs font-medium text-black hover:bg-[#E5E5E5] disabled:bg-[#1A1A1A] disabled:text-[#555555] cursor-pointer"
              >
                <Check className="h-3.5 w-3.5" />
                Save Encrypted
              </button>
            </div>
          </div>

          {statusMsg && (
            <div className="rounded-lg border border-[#222222] bg-black px-3 py-2 font-mono text-xs text-white [overflow-wrap:anywhere]">
              {statusMsg}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
