"use client";

import { useEffect, useLayoutEffect, useRef, useState, type SyntheticEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MAX_AUDIO_FILE_BYTES, type AudioTags, type TrackAudio, type TrackDetail } from "@/lib/api";
import { formatSize } from "@/lib/format-size";
import { useAddAudio, useLoadAudio, useTrackBusy } from "@/lib/query/hooks";
import { AudioCheck } from "./audio-check";
import { formatLength } from "./length";

const TAG_LABELS = [
  ["title", "Title"],
  ["artist", "Artist"],
  ["album", "Album"],
  ["copyright", "Copyright"],
  ["publisher", "Publisher"],
  ["licence", "Licence"],
  ["licence_url", "Licence link"],
  ["isrc", "ISRC"],
] as const satisfies readonly (readonly [keyof AudioTags, string])[];
const CHANNELS: Record<number, string> = { 1: "mono", 2: "stereo" };

/** The track's audio file: listen to it, and (for editors) add or replace it. */
export function AudioPanel({ track, canEdit }: { track: TrackDetail; canEdit: boolean }) {
  return (
    <>
      {track.audio ? (
        // A new file remounts the player, so the old one can never keep playing under a new name.
        <>
          <Player key={track.audio.id} trackId={track.id} audio={track.audio} />
          <AudioCheck
            key={`check-${track.audio.id}`}
            trackId={track.id}
            audioId={track.audio.id}
            canEdit={canEdit}
          />
        </>
      ) : (
        <p className="mt-2 text-sm text-neutral-500">No audio file yet.</p>
      )}
      {(track.also_used_by ?? []).length > 0 && (
        <p className="mt-2 text-xs text-amber-300">
          The same recording is also on: {(track.also_used_by ?? []).join(", ")}.
        </p>
      )}
      <FileTags tags={track.audio?.tags} />
      {canEdit && <UploadForm track={track} />}
    </>
  );
}

function FileTags({ tags }: { tags: AudioTags | null | undefined }) {
  const found = TAG_LABELS.flatMap(([name, label]) => {
    const value = tags?.[name];
    return value ? [[label, value]] : [];
  });
  if (found.length === 0) return null;
  return (
    <div className="mt-3 rounded-lg bg-neutral-800/60 p-3 text-xs">
      <p className="text-neutral-400">
        What the file says about itself. Anyone can write this, so it is not proof of rights.
      </p>
      <dl className="mt-2 space-y-1">
        {found.map(([label, value]) => (
          <div key={label} className="flex gap-2">
            <dt className="shrink-0 text-neutral-400">{label}:</dt>
            <dd className="min-w-0 break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Player({ trackId, audio }: { trackId: string; audio: TrackAudio }) {
  const load = useLoadAudio(trackId, audio);
  const [url, setUrl] = useState<string | null>(null);
  const visible = useRef(false);

  // Next keeps a page's state after you leave it but runs these cleanups, so stop the music and
  // forget the file: coming back then offers Listen again instead of a dead player.
  useLayoutEffect(() => {
    visible.current = true;
    return () => {
      visible.current = false;
      setUrl(null);
    };
  }, []);
  useEffect(() => {
    if (url) return () => URL.revokeObjectURL(url);
  }, [url]);

  async function listen() {
    try {
      const blob = await load.mutateAsync();
      if (visible.current) setUrl(URL.createObjectURL(blob));
    } catch {
      // The failure is shown from load.error below.
    }
  }

  return (
    <div className="mt-3 space-y-2 text-sm">
      <p className="break-all">{audio.file_name}</p>
      <p className="text-xs text-neutral-400">
        {formatLength(Math.round(audio.duration_ms / 1000))} · {formatSize(audio.size_bytes)} ·{" "}
        {audio.sample_rate / 1000} kHz · {CHANNELS[audio.channels] ?? `${audio.channels} channels`} ·
        added by {audio.added_by}
      </p>
      {url ? (
        <audio controls src={url} aria-label={`Play ${audio.file_name}`} className="w-full" />
      ) : (
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={load.isPending}
          onClick={() => void listen()}
        >
          {load.isPending ? "Loading…" : "Listen"}
        </Button>
      )}
      {load.error && (
        <p role="alert" className="text-xs text-red-400">
          {load.error.message}
        </p>
      )}
    </div>
  );
}

export function fileProblem(file: File | undefined): string | null {
  if (!file) return "Choose a file";
  if (file.size === 0) return "The file is empty";
  if (file.size > MAX_AUDIO_FILE_BYTES) return "The file is larger than 50 MB";
  return null;
}

function UploadForm({ track }: { track: TrackDetail }) {
  const add = useAddAudio(track.id);
  const busy = useTrackBusy(track.id);
  const input = useRef<HTMLInputElement>(null);
  const [invalid, setInvalid] = useState<string | null>(null);
  const problem = invalid ?? add.error?.message;

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const file = input.current?.files?.[0];
    const found = fileProblem(file);
    setInvalid(found);
    if (found || !file) return;
    add.mutate(file, {
      onSuccess: () => {
        if (input.current) input.current.value = "";
      },
    });
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-label="Audio upload" className="mt-4 space-y-2">
      <Label htmlFor="audio-file" className="block text-xs text-neutral-400">
        {track.audio ? "Replace the audio" : "Add audio"} (MP3, WAV, FLAC or M4A, up to 50 MB)
      </Label>
      <Input
        id="audio-file"
        ref={input}
        type="file"
        accept=".mp3,.wav,.flac,.m4a"
        disabled={busy}
        aria-invalid={Boolean(problem)}
        onChange={() => setInvalid(null)}
      />
      {track.rights_status === "APPROVED" && (
        <p className="text-xs text-amber-300">
          This track is approved. A different file sends it back to review.
        </p>
      )}
      {problem && (
        <p role="alert" className="text-sm text-red-400">
          {problem}
        </p>
      )}
      <Button type="submit" variant="outline" disabled={busy}>
        {add.isPending ? "Uploading…" : track.audio ? "Replace audio" : "Upload audio"}
      </Button>
    </form>
  );
}
