"use client";

import { useRouter } from "next/navigation";
import { useState, type SyntheticEvent } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { RemovalReason } from "@/lib/api";
import { useRemoveTrack, useTrackBusy } from "@/lib/query/hooks";
import { REASON_LABELS } from "./removal-reasons";

const controlClass = "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

/** Takes the track out of the library for good. Asks for a reason, because that is the record. */
export function RemoveTrack({
  trackId,
  title,
  alsoUsedBy = [],
}: {
  trackId: string;
  title: string;
  alsoUsedBy?: string[]; // other tracks with the same recording
}) {
  const router = useRouter();
  const remove = useRemoveTrack();
  const busy = useTrackBusy(trackId);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<RemovalReason>("COPYRIGHT");
  const [note, setNote] = useState("");
  const [invalid, setInvalid] = useState(false);
  const needsNote = reason === "COPYRIGHT" || reason === "OTHER";

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (remove.isPending || busy) return;
    const missing = needsNote && note.trim() === "";
    setInvalid(missing);
    if (missing) return;
    remove.mutate(
      { id: trackId, payload: { reason, note: note.trim() || null } },
      { onSuccess: () => router.push("/music-library") },
    );
  }

  if (!open) {
    return (
      <Button type="button" variant="outline" className="mt-3" onClick={() => setOpen(true)}>
        Remove this track…
      </Button>
    );
  }
  return (
    <form onSubmit={onSubmit} noValidate aria-label="Remove track" className="mt-3 space-y-3 text-sm">
      <p className="text-amber-200">
        This takes “{title}” out of your library and every playlist, and permanently erases its audio
        files. It cannot be undone. The licence details, evidence and history are kept as a record.
      </p>
      {reason === "COPYRIGHT" && alsoUsedBy.length > 0 && (
        <p className="text-amber-200">
          These tracks have the same recording, so they will be rejected: {alsoUsedBy.join(", ")}.
        </p>
      )}
      <div>
        <Label htmlFor="removal-reason" className="mb-1 block text-xs text-neutral-400">
          Reason
        </Label>
        <select
          id="removal-reason"
          className={controlClass}
          value={reason}
          onChange={(event) => {
            setReason(event.target.value as RemovalReason);
            setInvalid(false);
          }}
        >
          {Object.entries(REASON_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div>
        <Label htmlFor="removal-note" className="mb-1 block text-xs text-neutral-400">
          What happened{needsNote ? "" : " (optional)"}
        </Label>
        <textarea
          id="removal-note"
          rows={2}
          maxLength={1000}
          className={controlClass}
          aria-invalid={invalid}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        {invalid && (
          <p role="alert" className="mt-1 text-xs text-red-400">
            Say what happened, for example who claimed the copyright.
          </p>
        )}
      </div>
      {remove.error && (
        <p role="alert" className="text-red-400">
          {remove.error.message}
        </p>
      )}
      <div className="flex gap-2">
        <Button
          type="submit"
          disabled={remove.isPending || busy}
          className="bg-red-600 text-white hover:bg-red-500"
        >
          {remove.isPending ? "Removing…" : "Remove permanently"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={remove.isPending}
          onClick={() => setOpen(false)}
        >
          Keep it
        </Button>
      </div>
    </form>
  );
}
