"use client";

import Link from "next/link";

import { TrackLength } from "@/features/tracks/track-length";
import type { TrackSummary } from "@/lib/api";

const VISIBLE = 5;

/** Asks for the lengths a plan needs. Tracks in this playlist come first, because they block it. */
export function MissingLengths({
  inPlaylist,
  elsewhere,
}: {
  inPlaylist: TrackSummary[];
  elsewhere: TrackSummary[];
}) {
  if (inPlaylist.length + elsewhere.length === 0) return null;
  const others = elsewhere.slice(0, Math.max(0, VISIBLE - inPlaylist.length));
  const hidden = elsewhere.length - others.length;
  return (
    <div className="mt-3 rounded-lg border border-amber-400/30 bg-amber-400/5 p-3 text-sm">
      <h3 className="font-medium text-amber-200">Some tracks have no length</h3>
      <p className="mt-1 text-xs text-neutral-300">
        {inPlaylist.length > 0
          ? "Add a length to every track in this playlist before planning it. Other tracks without one are left out of the plan."
          : "They are left out of plans until you add one."}
      </p>
      <ul aria-label="Tracks without a length" className="mt-2 space-y-2">
        {[...inPlaylist, ...others].map((track, index) => (
          <li key={track.id} className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {track.title}
              {index < inPlaylist.length && (
                <span className="text-xs text-amber-300"> · in this playlist</span>
              )}
            </span>
            <TrackLength track={track} canEdit />
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <Link href="/music-library" className="mt-2 block text-xs text-violet-300 hover:underline">
          {hidden} more in your music library
        </Link>
      )}
    </div>
  );
}
