"use client";

import { Archive, CheckSquare, Download, Search, Square } from "lucide-react";
import { useState } from "react";
import { formatDuration } from "@/lib/platformDetect";
import type { CarouselItem, FormatOption } from "@/lib/types";

interface CollectionListProps {
  items: CarouselItem[];
  formats: FormatOption[];
  recommendedId?: string | null;
  onDownloadItem: (itemIndex: number, formatId: string) => void;
  onInspectUrl: (url: string) => void;
  onBatchZip: (formatId: string, itemIndices: number[]) => void;
}

export function CollectionList({
  items,
  formats,
  recommendedId,
  onDownloadItem,
  onInspectUrl,
  onBatchZip,
}: CollectionListProps) {
  const [selected, setSelected] = useState<number[]>(items.map((i) => i.index));
  const [batchFormatId, setBatchFormatId] = useState<string>(
    recommendedId || formats[0]?.format_id || "batch_best_mp4"
  );

  const toggleAll = () => {
    if (selected.length === items.length) {
      setSelected([]);
    } else {
      setSelected(items.map((i) => i.index));
    }
  };

  const toggleOne = (idx: number) => {
    setSelected((prev) =>
      prev.includes(idx) ? prev.filter((x) => x !== idx) : [...prev, idx]
    );
  };

  const allSelected = selected.length === items.length && items.length > 0;

  return (
    <div className="rounded-xl border border-[#1A1A1A] bg-[#060606] overflow-hidden">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 border-b border-[#161616] px-3.5 sm:px-4 py-3">
        <div className="flex items-center">
          <button
            type="button"
            role="checkbox"
            aria-checked={allSelected}
            aria-label="Select all items"
            onClick={toggleAll}
            className="inline-flex items-center gap-2 min-h-[44px] sm:min-h-[32px] -my-1.5 text-xs text-[#A0A0A0] hover:text-white cursor-pointer"
          >
            {allSelected ? (
              <CheckSquare className="h-4 w-4 text-white" />
            ) : (
              <Square className="h-4 w-4" />
            )}
            <span>
              {selected.length}/{items.length} selected
            </span>
          </button>
        </div>

        <div className="flex flex-col min-[420px]:flex-row sm:flex-nowrap items-stretch min-[420px]:items-center gap-2 w-full sm:w-auto">
          <select
            aria-label="Batch download format"
            value={batchFormatId}
            onChange={(e) => setBatchFormatId(e.target.value)}
            className="min-w-0 flex-1 sm:flex-initial rounded-lg border border-[#222222] bg-black px-2.5 min-h-[44px] sm:min-h-[36px] text-base lg:text-xs text-white outline-none"
          >
            {formats.slice(0, 8).map((f) => (
              <option key={f.format_id} value={f.format_id}>
                {f.label} ({f.container.toUpperCase()})
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={selected.length === 0}
            onClick={() => onBatchZip(batchFormatId, selected)}
            className="shrink-0 inline-flex items-center justify-center gap-1.5 rounded-lg bg-white px-3.5 min-h-[44px] sm:min-h-[36px] text-xs font-medium text-black hover:bg-[#E5E5E5] disabled:bg-[#1A1A1A] disabled:text-[#555555] active:scale-[0.98] transition-all cursor-pointer"
          >
            <Archive className="h-3.5 w-3.5" />
            Download ZIP ({selected.length})
          </button>
        </div>
      </div>

      <div className="max-h-80 lg:max-h-[480px] overflow-y-auto divide-y divide-[#121212]">
        {items.map((item) => {
          const isChecked = selected.includes(item.index);
          const itemDefaultFmt =
            item.formats[0]?.format_id || batchFormatId;
          return (
            <div
              key={`${item.index}_${item.id}`}
              className="flex flex-col min-[420px]:flex-row min-[420px]:items-center justify-between gap-2.5 px-3.5 sm:px-4 py-2.5 hover:bg-[#0D0D0D] transition-colors"
            >
              <div className="flex items-center gap-2.5 min-w-0 flex-1">
                <button
                  type="button"
                  role="checkbox"
                  aria-checked={isChecked}
                  aria-label={`Select ${item.title}`}
                  onClick={() => toggleOne(item.index)}
                  className="inline-flex items-center justify-center min-h-[44px] min-w-[44px] sm:min-h-[32px] sm:min-w-[32px] -my-1.5 -ml-2 text-[#888888] hover:text-white shrink-0 cursor-pointer"
                >
                  {isChecked ? (
                    <CheckSquare className="h-4 w-4 text-white" />
                  ) : (
                    <Square className="h-4 w-4" />
                  )}
                </button>
                <span className="font-mono text-[11px] text-[#555555] w-6 shrink-0">
                  {String(item.index).padStart(2, "0")}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-xs sm:text-sm text-white">
                    {item.title}
                  </div>
                  <div className="font-mono text-[11px] text-[#666666]">
                    {item.kind.toUpperCase()}
                    {item.duration_sec ? ` · ${formatDuration(item.duration_sec)}` : ""}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1.5 shrink-0 pl-10 min-[420px]:pl-0">
                {item.url && item.kind !== "image" && (
                  <button
                    type="button"
                    onClick={() => onInspectUrl(item.url!)}
                    title="Inspect all formats & qualities for this item"
                    className="flex-1 min-[420px]:flex-initial inline-flex items-center justify-center gap-1 rounded-lg border border-[#1E1E1E] bg-[#0B0B0B] px-2.5 min-h-[40px] sm:min-h-[30px] text-[11px] text-[#9A9A9A] hover:border-[#3A3A3A] hover:text-white active:scale-[0.98] transition-all cursor-pointer"
                  >
                    <Search className="h-3 w-3" />
                    Formats
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onDownloadItem(item.index, itemDefaultFmt)}
                  className="flex-1 min-[420px]:flex-initial inline-flex items-center justify-center gap-1 rounded-lg border border-[#242424] bg-[#111111] px-3 min-h-[40px] sm:min-h-[30px] text-[11px] text-white hover:bg-white hover:text-black active:scale-[0.98] transition-all cursor-pointer"
                >
                  <Download className="h-3 w-3" />
                  Get
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
