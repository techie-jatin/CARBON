"use client";

import { AlertCircle, CheckCircle2, ChevronDown, ChevronUp, Download, Loader2 } from "lucide-react";
import { useState } from "react";
import { getEngineBase } from "@/lib/api";
import { formatBytes } from "@/lib/platformDetect";
import type { JobStage, JobStatus } from "@/lib/types";

interface JobProgressBarProps {
  jobs: JobStatus[];
}

const STAGE_LABELS: Record<JobStage, string> = {
  queued: "Queued",
  analyzing: "Analyzing",
  downloading_video: "Downloading Video",
  downloading_audio: "Downloading Audio",
  muxing: "Muxing Streams",
  processing_fx: "Processing Audio/FX",
  tagging: "Embedding Metadata",
  packaging_zip: "Creating ZIP",
  verifying: "Verifying (ffprobe)",
  ready: "Ready",
  failed: "Failed",
};

function SingleJobCard({ job }: { job: JobStatus }) {
  const [showLogs, setShowLogs] = useState(false);
  const isDone = job.stage === "ready";
  const isFailed = job.stage === "failed";
  const speedText = job.speed_bps ? `${formatBytes(job.speed_bps)}/s` : null;
  const pct = Math.min(100, Math.max(0, Math.round(job.percent)));

  return (
    <div className="rounded-xl border border-[#1E1E1E] bg-[#080808] p-3.5 sm:p-4 space-y-2.5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {isDone ? (
            <CheckCircle2 className="h-4 w-4 text-white shrink-0" />
          ) : isFailed ? (
            <AlertCircle className="h-4 w-4 text-[#FF5555] shrink-0" />
          ) : (
            <Loader2 className="h-4 w-4 animate-spin text-white shrink-0" />
          )}
          <span className="truncate text-xs sm:text-sm font-medium text-white">
            {job.filename || STAGE_LABELS[job.stage]}
          </span>
        </div>

        <div className="flex flex-wrap items-center justify-between sm:justify-end gap-2.5 shrink-0 font-mono text-[11px] text-[#888888]">
          {!isDone && !isFailed && (
            <>
              <span>{STAGE_LABELS[job.stage]}</span>
              {speedText && <span>{speedText}</span>}
              <span className="text-white">{pct}%</span>
            </>
          )}

          {isDone && job.download_url && (
            <>
              <span className="text-[#777777]">
                {formatBytes(job.file_size_bytes)}
                {job.verified ? " · ffprobe OK" : ""}
              </span>
              <a
                href={`${getEngineBase()}${job.download_url}`}
                download={job.filename || undefined}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 rounded-lg bg-white px-3.5 min-h-[44px] sm:min-h-[32px] text-xs font-medium text-black hover:bg-[#E5E5E5] active:scale-[0.98] transition-all"
              >
                <Download className="h-3.5 w-3.5" />
                Save File
              </a>
            </>
          )}
        </div>
      </div>

      {/* Slim Pure-Black Progress Track */}
      {!isFailed && (
        <div
          role="progressbar"
          aria-label={job.filename || STAGE_LABELS[job.stage]}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          className="h-1 w-full overflow-hidden rounded-full bg-[#181818]"
        >
          <div
            className="h-full bg-white transition-all duration-200"
            style={{ width: `${Math.max(2, pct)}%` }}
          />
        </div>
      )}

      {isFailed && job.error && (
        <div className="text-xs text-[#FF6B6B] font-mono [overflow-wrap:anywhere]">
          {job.error}
        </div>
      )}

      {job.logs.length > 0 && (
        <div>
          <button
            type="button"
            aria-expanded={showLogs}
            onClick={() => setShowLogs((v) => !v)}
            className="inline-flex items-center gap-1 min-h-[36px] sm:min-h-[24px] text-[11px] text-[#555555] hover:text-[#999999] cursor-pointer"
          >
            <span>Logs ({job.logs.length})</span>
            {showLogs ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
          </button>
          {showLogs && (
            <div className="mt-1.5 max-h-28 overflow-y-auto overflow-x-auto rounded-lg border border-[#141414] bg-black p-2.5 font-mono text-[11px] text-[#777777] space-y-0.5">
              {job.logs.map((line, i) => (
                <div key={i} className="[overflow-wrap:anywhere]">
                  {line}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function JobProgressBar({ jobs }: JobProgressBarProps) {
  if (jobs.length === 0) return null;
  return (
    <div aria-live="polite" className="space-y-2.5">
      <div className="text-xs font-medium uppercase tracking-wider text-[#666666]">
        Downloads ({jobs.length})
      </div>
      {jobs.map((job) => (
        <SingleJobCard key={job.job_id} job={job} />
      ))}
    </div>
  );
}
