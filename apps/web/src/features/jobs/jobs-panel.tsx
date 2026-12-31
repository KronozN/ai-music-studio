"use client";

import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { JobCreate } from "@/lib/api";
import { newIdempotencyKey } from "@/lib/idempotency";
import {
  useCreateJob,
  useJobs,
  useMe,
  usePlaylistTracks,
  useTracks,
} from "@/lib/query/hooks";
import { JobCard } from "./job-card";
import { MissingLengths } from "./missing-lengths";

const VISIBLE = 3;
const PLAN: JobCreate = { kind: "PLAYLIST_PLAN", cost_cap_aud: "0.50" };
const CHECK: JobCreate = { kind: "PIPELINE_CHECK", cost_cap_aud: 0 };

export function JobsPanel({ playlistId }: { playlistId: string }) {
  const jobs = useJobs(playlistId);
  const me = useMe();
  const create = useCreateJob(playlistId);
  const [showAll, setShowAll] = useState(false);
  const inFlight = useRef(false);
  // Kept until the job is saved: trying again after a timeout finds the first job, not a new one.
  const keys = useRef<Partial<Record<JobCreate["kind"], string>>>({});

  const canEdit = !me.isError && (me.data?.permissions.includes("EDIT_CONTENT") ?? false);
  const all = jobs.data ?? [];
  const shown = showAll ? all : all.slice(0, VISIBLE);

  const inPlaylist = new Set(usePlaylistTracks(playlistId).data?.map((item) => item.track.id));
  const unmeasured = (useTracks().data ?? []).filter(
    (track) => track.duration_seconds === null && track.rights_status !== "REJECTED",
  );
  const blocking = unmeasured.filter((track) => inPlaylist.has(track.id));

  function start(payload: JobCreate) {
    if (inFlight.current) return;
    inFlight.current = true;
    const idempotencyKey = (keys.current[payload.kind] ??= newIdempotencyKey());
    create.mutate(
      { payload, idempotencyKey },
      {
        onSuccess: () => {
          delete keys.current[payload.kind];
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
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={create.isPending || blocking.length > 0}
              onClick={() => start(PLAN)}
              className="bg-violet-500 text-white hover:bg-violet-400"
            >
              Plan playlist
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={create.isPending}
              onClick={() => start(CHECK)}
            >
              Run test job
            </Button>
          </div>
        )}
      </div>
      <p className="mt-1 text-xs text-neutral-400">
        Plan playlist proposes tracks from your library for you to approve, and may spend up to
        A$0.50. The test job only checks that background work runs: it costs nothing and changes
        nothing.
      </p>

      {canEdit && (
        <MissingLengths
          inPlaylist={blocking}
          elsewhere={unmeasured.filter((track) => !inPlaylist.has(track.id))}
        />
      )}
      {create.error && (
        <p role="alert" className="mt-3 text-sm text-red-400">
          {[create.error.message, ...create.error.blockers].join(" ")}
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
