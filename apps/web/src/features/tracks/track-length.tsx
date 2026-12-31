"use client";

import { useState, type SyntheticEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { TrackSummary } from "@/lib/api";
import { useSetTrackLength } from "@/lib/query/hooks";
import { LENGTH_HINT, formatLength, parseLength } from "./length";

type LengthTrack = Pick<TrackSummary, "id" | "title" | "duration_seconds">;

/** A track's length. Asks for it when it is missing, and lets an editor correct it. */
export function TrackLength({ track, canEdit }: { track: LengthTrack; canEdit: boolean }) {
  const [editing, setEditing] = useState(false);
  const known = track.duration_seconds ?? null;

  if (known !== null && !(editing && canEdit)) {
    return (
      <span className="flex items-center gap-2 text-xs text-neutral-400">
        {formatLength(known)}
        {canEdit && (
          <button
            type="button"
            aria-label={`Edit length of ${track.title}`}
            className="text-violet-300 hover:underline"
            onClick={() => setEditing(true)}
          >
            Edit
          </button>
        )}
      </span>
    );
  }
  if (!canEdit) return <span className="text-xs text-amber-300">No length</span>;
  return <LengthForm track={track} onSaved={() => setEditing(false)} />;
}

function LengthForm({ track, onSaved }: { track: LengthTrack; onSaved: () => void }) {
  const save = useSetTrackLength(track.id);
  const [text, setText] = useState(track.duration_seconds ? formatLength(track.duration_seconds) : "");
  const [invalid, setInvalid] = useState(false);
  const problem = invalid ? LENGTH_HINT : save.error?.message;

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (save.isPending) return;
    const seconds = parseLength(text);
    setInvalid(seconds === null);
    if (seconds !== null) save.mutate(seconds, { onSuccess: onSaved });
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-center gap-2">
      <Input
        aria-label={`Length of ${track.title}`}
        aria-invalid={Boolean(problem)}
        placeholder="3:45"
        className="w-20"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setInvalid(false);
        }}
      />
      <Button type="submit" variant="outline" disabled={save.isPending}>
        {save.isPending ? "Saving…" : "Save length"}
      </Button>
      {problem && (
        <p role="alert" className="w-full text-xs text-red-400">
          {problem}
        </p>
      )}
    </form>
  );
}
