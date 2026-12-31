"use client";

import { useRef } from "react";

import { Button } from "@/components/ui/button";
import type { Job, JobStep } from "@/lib/api";
import { useJobAction, type JobAction } from "@/lib/query/hooks";
import { PlanPreview } from "./plan-preview";
import { VideoPreview } from "./video-preview";

const KIND_LABELS: Record<Job["kind"], string> = {
  AUDIO_CHECK: "Audio check",
  PIPELINE_CHECK: "Test job",
  PLAYLIST_PLAN: "Playlist plan",
  RENDER_PREVIEW: "Preview video",
};

const STATUS: Record<Job["status"], { label: string; className: string }> = {
  PENDING: { label: "Waiting to start", className: "bg-neutral-700 text-neutral-200" },
  PROCESSING: { label: "Running", className: "bg-sky-400/10 text-sky-300" },
  PENDING_REVIEW: { label: "Waiting for review", className: "bg-amber-400/10 text-amber-300" },
  APPROVED: { label: "Approved, continuing", className: "bg-sky-400/10 text-sky-300" },
  REJECTED: { label: "Rejected", className: "bg-red-400/10 text-red-300" },
  COMPLETED: { label: "Completed", className: "bg-emerald-400/10 text-emerald-300" },
  FAILED: { label: "Failed", className: "bg-red-400/10 text-red-300" },
  CANCELLED: { label: "Cancelled", className: "bg-neutral-700 text-neutral-300" },
};

const STEP: Record<JobStep["status"], { icon: string; label: string }> = {
  NOT_STARTED: { icon: "○", label: "Not started" },
  WAITING: { icon: "●", label: "Waiting for a decision" },
  PROCESSING: { icon: "●", label: "Running" },
  COMPLETED: { icon: "✓", label: "Done" },
  APPROVED: { icon: "✓", label: "Approved" },
  REJECTED: { icon: "✕", label: "Rejected" },
  FAILED: { icon: "✕", label: "Failed" },
  CANCELLED: { icon: "✕", label: "Cancelled" },
};

function stepLabel(step: JobStep, job: Job): string {
  // Between attempts the last one has failed, but the job itself is still going.
  const retrying = step.status === "FAILED" && job.status === "PROCESSING";
  const label = retrying ? "Failed, trying again" : STEP[step.status].label;
  return step.attempts > 1 ? `${label} (attempt ${step.attempts})` : label;
}

interface JobCardProps {
  playlistId: string;
  job: Job;
  canEdit: boolean;
}

export function JobCard({ playlistId, job, canEdit }: JobCardProps) {
  const action = useJobAction(playlistId, job.id);
  const inFlight = useRef(false);
  const status = STATUS[job.status];

  const reviewing = job.status === "PENDING_REVIEW";
  // A preview is made again from the playlist, because its links have a time limit.
  const canRetry = job.status === "FAILED" && job.kind !== "RENDER_PREVIEW";
  const cancellable = ["PENDING", "PROCESSING", "PENDING_REVIEW", "APPROVED"].includes(job.status);

  function run(name: JobAction) {
    // A second click before the first returns is ignored.
    if (inFlight.current) return;
    inFlight.current = true;
    action.mutate(name, {
      onSettled: () => {
        inFlight.current = false;
      },
    });
  }

  return (
    <li className="rounded-lg bg-neutral-800/60 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="font-medium">{KIND_LABELS[job.kind]}</h3>
        <span className={`rounded-full px-2.5 py-1 text-xs ${status.className}`}>
          {status.label}
        </span>
      </div>
      <p className="mt-1 text-xs text-neutral-400">
        Started by {job.requested_by} · {new Date(job.created_at).toLocaleString()} · Cost A$
        {Number(job.cost_aud).toFixed(2)} of A${Number(job.cost_cap_aud).toFixed(2)} cap
      </p>

      <ol className="mt-3 space-y-1">
        {job.steps.map((step) => (
          <li key={step.name} className="flex gap-2">
            <span aria-hidden="true" className="w-4 text-center text-neutral-400">
              {STEP[step.status].icon}
            </span>
            <span className="w-20 capitalize">{step.name}</span>
            <span className="text-neutral-400">{stepLabel(step, job)}</span>
          </li>
        ))}
      </ol>

      {job.plan && <PlanPreview plan={job.plan} waiting={reviewing} />}
      {job.render && (
        <VideoPreview playlistId={playlistId} video={job.render} waiting={reviewing} />
      )}

      {job.status === "PENDING" && (
        <p className="mt-2 text-xs text-neutral-400">
          Starts within a few seconds if the worker is running.
        </p>
      )}
      {job.error && <p className="mt-2 text-red-300">{job.error}</p>}
      {reviewing && !canEdit && (
        <p className="mt-2 text-neutral-400">Waiting for someone with edit access to decide.</p>
      )}

      {canEdit && (reviewing || canRetry || cancellable) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {reviewing && (
            <>
              <Button
                type="button"
                disabled={action.isPending}
                onClick={() => run("APPROVED")}
                className="bg-emerald-600 text-white hover:bg-emerald-500"
              >
                Approve
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={action.isPending}
                onClick={() => run("REJECTED")}
              >
                Reject
              </Button>
            </>
          )}
          {canRetry && (
            <Button
              type="button"
              variant="outline"
              disabled={action.isPending}
              onClick={() => run("RETRY")}
            >
              Retry
            </Button>
          )}
          {cancellable && (
            <Button
              type="button"
              variant="outline"
              disabled={action.isPending}
              onClick={() => run("CANCEL")}
            >
              Cancel job
            </Button>
          )}
        </div>
      )}
      {action.error && (
        <p role="alert" className="mt-2 text-red-400">
          {action.error.message}
        </p>
      )}
    </li>
  );
}
