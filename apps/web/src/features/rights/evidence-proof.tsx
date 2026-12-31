"use client";

import { useMutation } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { api, type Evidence } from "@/lib/api";
import { saveBlob } from "@/lib/download";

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
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function EvidenceProof({ trackId, item }: { trackId: string; item: Evidence }) {
  const download = useMutation({
    mutationFn: async () => {
      const blob = await api.downloadEvidenceFile(trackId, item.id);
      saveBlob(blob, item.file_name ?? "evidence");
    },
  });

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
              download.mutate();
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