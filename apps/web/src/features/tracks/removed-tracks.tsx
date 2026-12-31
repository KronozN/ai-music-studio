"use client";

import { Button } from "@/components/ui/button";
import type { RemovedTrack } from "@/lib/api";
import { useRemovedTracks, useRemoveTrack } from "@/lib/query/hooks";
import { REASON_LABELS } from "./removal-reasons";

/** The record of removed tracks, and a way to finish erasing a file if that failed. */
export function RemovedTracks({ canRemove }: { canRemove: boolean }) {
  const removed = useRemovedTracks();
  if (removed.isError) {
    return (
      <p role="alert" className="mt-8 text-sm text-red-400">
        Could not load the removed tracks ({removed.error.message}).
      </p>
    );
  }
  if (!removed.data?.length) return null;
  const unfinished = removed.data.filter((track) => !track.audio_erased_at);
  return (
    <section className="mt-8 space-y-3 text-sm">
      {unfinished.map((track) => (
        <Unfinished key={track.id} track={track} canRemove={canRemove} />
      ))}
      <details>
        <summary className="cursor-pointer text-neutral-400">
          Removed tracks ({removed.data.length})
        </summary>
        <ul className="mt-3 space-y-2">
          {removed.data.map((track) => (
            <li key={track.id} className="rounded-lg bg-neutral-900 p-3">
              <p>
                {track.title}
                {track.artist_or_provider ? ` · ${track.artist_or_provider}` : ""}
              </p>
              <p className="mt-1 text-xs text-neutral-400">
                {REASON_LABELS[track.removal_reason]} · {track.removed_by} ·{" "}
                {new Date(track.removed_at).toLocaleString()}
              </p>
              {track.removal_note && <p className="mt-1 text-xs">{track.removal_note}</p>}
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function Unfinished({ track, canRemove }: { track: RemovedTrack; canRemove: boolean }) {
  const remove = useRemoveTrack();
  const payload = { reason: track.removal_reason, note: track.removal_note };
  return (
    <div role="alert" className="rounded-lg border border-red-400/30 bg-red-400/5 p-3 text-red-300">
      <p>“{track.title}” was removed, but its audio files could not be erased from storage yet.</p>
      {remove.error && <p className="mt-1 text-xs">{remove.error.message}</p>}
      {canRemove && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-2"
          disabled={remove.isPending}
          onClick={() => remove.mutate({ id: track.id, payload })}
        >
          {remove.isPending ? "Erasing…" : "Try erasing again"}
        </Button>
      )}
    </div>
  );
}
