"use client";

import Link from "next/link";

import { StatusBadge } from "@/components/status-badge";
import { RemovedTracks } from "@/features/tracks/removed-tracks";
import { TrackForm } from "@/features/tracks/track-form";
import { TrackLength } from "@/features/tracks/track-length";
import { useMe, useTracks } from "@/lib/query/hooks";

export default function MusicLibraryPage() {
  const tracks = useTracks();
  const me = useMe();
  const canEdit = me.data?.permissions.includes("EDIT_CONTENT") ?? false;
  const canRemove = canEdit || (me.data?.permissions.includes("REVIEW_RIGHTS") ?? false);

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-semibold">Music library</h1>
      <p className="mt-2 text-sm text-neutral-400">
        Every track starts as PENDING. Record its rights before it can be rendered.
      </p>

      {canEdit ? (
        <TrackForm />
      ) : (
        me.isSuccess && <p className="mt-6 text-sm text-neutral-500">Your role cannot add tracks.</p>
      )}

      {tracks.isError && (
        <p role="alert" className="mt-4 text-sm text-red-400">
          {tracks.error.message}
        </p>
      )}

      <ul className="mt-8 space-y-2">
        {tracks.isPending && <li className="text-sm text-neutral-500">Loading…</li>}
        {tracks.data?.length === 0 && <li className="text-sm text-neutral-500">No tracks yet.</li>}
        {tracks.data?.map((track) => (
          <li
            key={track.id}
            className="flex items-center justify-between rounded-xl border border-neutral-800 bg-neutral-900 p-4"
          >
            <div>
              <p className="font-medium">{track.title}</p>
              <p className="text-xs text-neutral-400">
                {track.source_type.replace("_", " ")}
                {track.artist_or_provider ? ` · ${track.artist_or_provider}` : ""}
                {track.has_audio ? " · audio added" : " · no audio"}
              </p>
            </div>
            <div className="flex items-center gap-3">
              {/* A measured length comes from the audio file, so it cannot be typed over. */}
              <TrackLength track={track} canEdit={canEdit && !track.has_audio} />
              <StatusBadge status={track.effective_rights_status} />
              <Link
                href={`/rights-management/${track.id}`}
                className="text-xs text-violet-300 hover:underline"
              >
                Audio and rights
              </Link>
            </div>
          </li>
        ))}
      </ul>

      <RemovedTracks canRemove={canRemove} />
    </div>
  );
}