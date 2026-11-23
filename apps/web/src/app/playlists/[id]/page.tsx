"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  api,
  ApiError,
  type Playlist,
  type PlaylistTrack,
  type Readiness,
  type RenderRequest,
  type TrackSummary,
} from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";

const field =
  "rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

export default function PlaylistDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [playlist, setPlaylist] = useState<Playlist | null>(null);
  const [items, setItems] = useState<PlaylistTrack[]>([]);
  const [allTracks, setAllTracks] = useState<TrackSummary[]>([]);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [renders, setRenders] = useState<RenderRequest[]>([]);
  const [selected, setSelected] = useState("");
  const [problem, setProblem] = useState<{ message: string; blockers: string[] } | null>(null);
  const [busy, setBusy] = useState(false);

  const fetchAll = useCallback(
    () =>
      Promise.all([
        api.getPlaylist(id),
        api.listPlaylistTracks(id),
        api.listTracks(),
        api.getReadiness(id),
        api.listRenders(id),
      ]),
    [id],
  );

  const apply = useCallback(
    ([p, i, t, r, q]: Awaited<ReturnType<typeof fetchAll>>) => {
      setPlaylist(p);
      setItems(i);
      setAllTracks(t);
      setReadiness(r);
      setRenders(q);
    },
    [],
  );

  useEffect(() => {
    let cancelled = false;
    fetchAll()
      .then((data) => {
        if (!cancelled) apply(data);
      })
      .catch((e: Error) => {
        if (!cancelled) setProblem({ message: e.message, blockers: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [fetchAll, apply]);

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
      await fetchAll();
    } catch (e) {
      setProblem(
        e instanceof ApiError
          ? { message: e.message, blockers: e.blockers }
          : { message: "Unexpected error", blockers: [] },
      );
    } finally {
      setBusy(false);
    }
  }

  const available = allTracks.filter(
    (t) => t.rights_status !== "REJECTED" && !items.some((i) => i.track.id === t.id),
  );

  if (!playlist) {
    return problem ? (
      <p role="alert" className="text-sm text-red-400">{problem.message}</p>
    ) : (
      <p className="text-sm text-neutral-500">Loading…</p>
    );
  }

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
                  onClick={() => void act(() => api.removePlaylistTrack(id, track.id))}>
                  Remove
                </button>
              </span>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex gap-3">
          <select className={`${field} flex-1`} value={selected}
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
            onClick={() => void act(async () => {
              await api.addPlaylistTrack(id, selected);
              setSelected("");
            })}>
            Add
          </button>
        </div>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Render readiness</h2>
        {readiness?.ready ? (
          <p className="mt-2 text-sm text-emerald-300">
            Every track is rights-approved. This playlist may be rendered.
          </p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-200">
            {readiness?.blockers.map((b) => <li key={b.reason}>{b.reason}</li>)}
          </ul>
        )}
        <div className="mt-4 flex gap-3">
          {(["PREVIEW", "FINAL"] as const).map((type) => (
            <button key={type} disabled={busy || !readiness?.ready}
              className="rounded-lg border border-neutral-700 px-4 py-2 text-sm hover:bg-neutral-800 disabled:opacity-50"
              onClick={() => void act(() => api.requestRender(id, type))}>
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