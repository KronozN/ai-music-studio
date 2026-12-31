"use client";

import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { newIdempotencyKey } from "@/lib/idempotency";
import { useCreateJob, useJobs, useMe } from "@/lib/query/hooks";
import { JobCard } from "./job-card";

const VISIBLE = 3;

export function JobsPanel({ playlistId }: { playlistId: string }) {
  const jobs = useJobs(playlistId);
  const me = useMe();
  const create = useCreateJob(playlistId);
  const [showAll, setShowAll] = useState(false);
  const inFlight = useRef(false);
  // Kept until the job is saved: trying again after a timeout finds the first job, not a new one.
  const key = useRef<string | null>(null);

  const canEdit = !me.isError && (me.data?.permissions.includes("EDIT_CONTENT") ?? false);
  const all = jobs.data ?? [];
  const shown = showAll ? all : all.slice(0, VISIBLE);

  function start() {
    if (inFlight.current) return;
    inFlight.current = true;
    key.current ??= newIdempotencyKey();
    create.mutate(
      { payload: { kind: "PIPELINE_CHECK", cost_cap_aud: 0 }, idempotencyKey: key.current },
      {
        onSuccess: () => {
          key.current = null;
        },
        onSettled: () => {
          inFlight.current = false;
        },
      },
    );
  }

  return (
    <section
      aria-labelledby="jobs-heading"
      className="rounded-xl border border-neutral-800 bg-neutral-900 p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="jobs-heading" className="font-semibold">
          Jobs
        </h2>
        {canEdit && (
          <Button type="button" variant="outline" disabled={create.isPending} onClick={start}>
            {create.isPending ? "Starting…" : "Run test job"}
          </Button>
        )}
      </div>
      <p className="mt-1 text-xs text-neutral-400">
        The test job checks that background work runs. It uses no AI, costs nothing and does not
        change the playlist.
      </p>

      {create.error && (
        <p role="alert" className="mt-3 text-sm text-red-400">
          {create.error.message}
        </p>
      )}
      {jobs.error && (
        <p role="alert" className="mt-3 text-sm text-red-400">
          Could not refresh the jobs ({jobs.error.message}).
        </p>
      )}
      {jobs.isPending && <p className="mt-3 text-sm text-neutral-500">Loading…</p>}
      {jobs.data?.length === 0 && <p className="mt-3 text-sm text-neutral-500">No jobs yet.</p>}

      {shown.length > 0 && (
        <ul className="mt-3 space-y-2">
          {shown.map((job) => (
            <JobCard key={job.id} playlistId={playlistId} job={job} canEdit={canEdit} />
          ))}
        </ul>
      )}
      {all.length > VISIBLE && (
        <Button
          type="button"
          variant="ghost"
          className="mt-2"
          onClick={() => setShowAll((value) => !value)}
        >
          {showAll ? "Show fewer" : `Show ${all.length - VISIBLE} older`}
        </Button>
      )}
    </section>
  );
}
