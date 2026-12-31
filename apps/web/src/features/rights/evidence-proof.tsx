"use client";

import { Button } from "@/components/ui/button";
import type { Evidence } from "@/lib/api";
import { useDownloadEvidenceFile } from "@/lib/query/hooks";

// Only real http(s) addresses become links. Anything else is shown as text, so a
// stored "javascript:" value can never run when someone clicks it.
export function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value.trim());
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = Math.round(bytes / 1024);
  if (kb < 1024) return `${kb} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function EvidenceProof({ trackId, item }: { trackId: string; item: Evidence }) {
  const download = useDownloadEvidenceFile(trackId);

  const reference = item.reference?.trim() ?? "";
  if (!reference && !item.file_name) return null;

  return (
    <div className="mt-2 space-y-1 text-xs">
      {reference &&
        (isHttpUrl(reference) ? (
          <a
            href={new URL(reference).href}
            target="_blank"
            rel="noopener noreferrer"
            className="break-all text-sky-400 underline"
          >
            {reference}
          </a>
        ) : (
          <p className="break-all text-neutral-300">{reference}</p>
        ))}
      {item.file_name && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="break-all text-neutral-300">
            {item.file_name} · {formatSize(item.size_bytes ?? 0)}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={download.isPending}
            onClick={() => {
              download.reset(); // a retry never shows the previous error
              download.mutate(item);
            }}
          >
            {download.isPending ? "Downloading…" : "Download"}
          </Button>
          {download.error && (
            <p role="alert" className="w-full text-red-400">
              {download.error.message}
            </p>
          )}
        </div>
      )}
    </div>
  );
}