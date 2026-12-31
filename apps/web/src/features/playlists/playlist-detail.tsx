"use client";

import Link from "next/link";
import { useState } from "react";

import { StatusBadge } from "@/components/status-badge";
import { JobsPanel } from "@/features/jobs/jobs-panel";
import {
  useAddPlaylistTrack,
  usePlaylist,
  usePlaylistTracks,
  useReadiness,
  useRemovePlaylistTrack,
  useRenders,
  useRequestRender,
  useTracks,
} from "@/lib/query/hooks";

const field =
  "rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

export function PlaylistDetail({ playlistId }: { playlistId: string }) {
  const playlistQuery = usePlaylist(playlistId);
  const itemsQuery = usePlaylistTracks(playlistId);
  const tracksQuery = useTracks();
  const readinessQuery = useReadiness(playlistId);
  const rendersQuery = useRenders(playlistId);
  const addTrack = useAddPlaylistTrack(playlistId);
  const removeTrack = useRemovePlaylistTrack(playlistId);
  const requestRender = useRequestRender(playlistId);
  const [selected, setSelected] = useState("");

  const actions = [addTrack, removeTrack, requestRender];
  const busy = actions.some((a) => a.isPending);
  const problem = actions.find((a) => a.error)?.error;
  const loadError = [playlistQuery, itemsQuery, tracksQuery, readinessQuery, rendersQuery].find(
    (q) => q.error,
  )?.error;

  // Only the latest action's problem is shown.
  const clearProblem = () => actions.forEach((a) => a.reset());

  const playlist = playlistQuery.data;
  const items = itemsQuery.data;
  const allTracks = tracksQuery.data;
  const readiness = readinessQuery.data;
  const renders = rendersQuery.data;

  if (!playlist || !items || !allTracks || !readiness || !renders) {
    return loadError ? (
      <p role="alert" className="text-sm text-red-400">{loadError.message}</p>
    ) : (
      <p className="text-sm text-neutral-500">Loading…</p>
    );
  }

  const available = allTracks.filter(
    (t) => t.rights_status !== "REJECTED" && !items.some((i) => i.track.id === t.id),
  );

  return (
    <div className="max-w-3xl space-y-8">
      <div>
        <Link href="/playlists" className="text-xs text-violet-300 hover:underline">
          ← All playlists
        </Link>
        <h1 className="mt-2 text-2xl font-semibold">{playlist.name}</h1>
        <p className="mt-1 text-xs text-neutral-400">
          {playlist.genres.join(" · ")} · {playlist.target_duration_minutes} min target
        </p>
      </div>

      {loadError && (
        <p role="alert" className="text-sm text-red-400">
          Could not refresh this page ({loadError.message}). Showing the last loaded version.
        </p>
      )}
      {problem && (
        <div role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 p-4 text-sm">
          <p className="font-medium text-red-300">{problem.message}</p>
          {problem.blockers.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-red-200">
              {problem.blockers.map((b) => <li key={b}>{b}</li>)}
            </ul>
          )}
        </div>
      )}

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Tracks</h2>
        <ol className="mt-3 space-y-2">
          {items.length === 0 && <li className="text-sm text-neutral-500">No tracks yet.</li>}
          {items.map(({ position, track }) => (
            <li key={track.id}
              className="flex items-center justify-between rounded-lg bg-neutral-800/60 p-3 text-sm">
              <span>{position}. {track.title}</span>
              <span className="flex items-center gap-3">
                <StatusBadge status={track.effective_rights_status} />
                <button className="text-xs text-neutral-400 hover:text-white" disabled={busy}
                  onClick={() => {
                    clearProblem();
                    removeTrack.mutate(track.id);
                  }}>
                  Remove
                </button>
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex gap-3">
          <select aria-label="Track to add" className={`${field} flex-1`} value={selected}
            onChange={(e) => setSelected(e.target.value)}>
            <option value="">Select a track to add…</option>
            {available.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} ({t.effective_rights_status.replace("_", " ")})
              </option>
            ))}
          </select>
          <button disabled={busy || !selected}
            className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400 disabled:opacity-50"
            onClick={() => {
              clearProblem();
              addTrack.mutate(selected, { onSuccess: () => setSelected("") });
            }}>
            Add
          </button>
        </div>
      </section>

      <JobsPanel playlistId={playlistId} />

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Render readiness</h2>
        {readiness.ready ? (
          <p className="mt-2 text-sm text-emerald-300">
            Every track is rights-approved. This playlist may be rendered.
          </p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-200">
            {readiness.blockers.map((b) => <li key={b.reason}>{b.reason}</li>)}
          </ul>
        )}
        <div className="mt-4 flex gap-3">
          {(["PREVIEW", "FINAL"] as const).map((type) => (
            <button key={type} disabled={busy || !readiness.ready}
              className="rounded-lg border border-neutral-700 px-4 py-2 text-sm hover:bg-neutral-800 disabled:opacity-50"
              onClick={() => {
                clearProblem();
                requestRender.mutate(type);
              }}>
              Request {type.toLowerCase()} render
            </button>
          ))}
        </div>
        <p className="mt-2 text-xs text-neutral-500">
          The buttons mirror the rule for convenience; the API enforces it independently.
        </p>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Render requests</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {renders.length === 0 && <li className="text-neutral-500">None yet.</li>}
          {renders.map((r) => (
            <li key={r.id} className="rounded-lg bg-neutral-800/60 p-3">
              {r.render_type} · {r.status} · {r.manifest.length} track(s) ·{" "}
              {new Date(r.created_at).toLocaleString()} · {r.requested_by}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-neutral-500">
          Requests are recorded as QUEUED. No worker processes them yet.
        </p>
      </section>
    </div>
  );
}
