"use client";

import { Button } from "@/components/ui/button";
import type { AudioReport } from "@/lib/api";
import { isChecking, useAudioCheck, useStartAudioCheck } from "@/lib/query/hooks";
import { formatLength } from "./length";

const VERDICTS: Record<AudioReport["verdict"], { text: string; className: string }> = {
  PASSED: { text: "Passed", className: "text-emerald-300" },
  WARNINGS: { text: "Passed with warnings", className: "text-amber-300" },
  FAILED: { text: "Failed", className: "text-red-300" },
};

/** Whether the audio file is sound: the worker decodes and measures it (ADR-0027). */
export function AudioCheck({
  trackId,
  audioId,
  canEdit,
}: {
  trackId: string;
  audioId: number;
  canEdit: boolean;
}) {
  const query = useAudioCheck(trackId, audioId);
  const start = useStartAudioCheck(trackId, audioId);
  const check = query.data;
  const running = isChecking(check);

  return (
    <div className="mt-3 rounded-lg bg-neutral-800/60 p-3 text-sm" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">Audio check</h3>
        {canEdit && query.isSuccess && !running && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={start.isPending}
            onClick={() => start.mutate()}
          >
            {start.isPending ? "Starting…" : check ? "Check again" : "Check audio"}
          </Button>
        )}
      </div>
      {query.isPending && <p className="mt-1 text-xs text-neutral-400">Loading…</p>}
      {query.isSuccess && !check && (
        <p className="mt-1 text-xs text-neutral-400">This file has not been checked yet.</p>
      )}
      {check?.status === "PENDING" && (
        <p className="mt-1 text-xs text-neutral-400">Waiting for the worker to start…</p>
      )}
      {check?.status === "PROCESSING" && (
        <p className="mt-1 text-xs text-neutral-400">Listening to the whole file…</p>
      )}
      {check?.status === "FAILED" && (
        <p className="mt-1 text-amber-300">
          The check could not be finished. {check.error ?? ""}
        </p>
      )}
      {check?.status === "CANCELLED" && (
        <p className="mt-1 text-xs text-neutral-400">The check was cancelled.</p>
      )}
      {check?.report && <Report report={check.report} />}
      {(query.error ?? start.error) && (
        <p role="alert" className="mt-1 text-xs text-red-400">
          {(query.error ?? start.error)?.message}
        </p>
      )}
    </div>
  );
}

function Report({ report }: { report: AudioReport }) {
  const verdict = VERDICTS[report.verdict];
  return (
    <div className="mt-1 space-y-2">
      <p className={verdict.className}>{verdict.text}</p>
      {report.findings.length > 0 && (
        <ul className="list-disc space-y-1 pl-5">
          {report.findings.map((finding) => (
            <li
              key={finding.message}
              className={finding.level === "PROBLEM" ? "text-red-300" : "text-amber-200"}
            >
              {finding.message}
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-neutral-400">
        Playable length {formatLength(Math.round(report.decoded_ms / 1000))}
        {report.loudness_lufs !== null && ` · loudness ${report.loudness_lufs.toFixed(1)} LUFS`}
        {report.true_peak_dbtp !== null && ` · peak ${report.true_peak_dbtp.toFixed(1)} dBTP`}
      </p>
    </div>
  );
}
