"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRef, useState, type ReactNode, type SyntheticEvent } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateTrack, useInspectAudio } from "@/lib/query/hooks";
import { fileProblem } from "./audio-panel";
import { formatLength } from "./length";
import {
  SOURCE_TYPES,
  defaultTrackValues,
  toTrackPayload,
  trackFormSchema,
  type TrackFormValues,
} from "./track-schema";

const SOURCE_LABELS = {
  AI_GENERATED: "AI-generated",
  PUBLIC_DOMAIN: "Public domain",
  LICENSED: "Licensed",
} as const;

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <Label htmlFor={id} className="mb-1 block text-xs text-neutral-400">
        {label}
      </Label>
      {children}
      {error && (
        <p role="alert" className="mt-1 text-xs text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}

export function TrackForm() {
  const create = useCreateTrack();
  const inspect = useInspectAudio();
  const inFlight = useRef(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null); // set once the API has read it
  const [fileError, setFileError] = useState<string | null>(null);
  const [fileSays, setFileSays] = useState<string | null>(null);
  // What the last file filled in, so another file can replace it but never what a person typed.
  const filled = useRef<Partial<TrackFormValues>>({});
  const latestFile = useRef<File | undefined>(undefined);
  const {
    register,
    handleSubmit,
    reset,
    getValues,
    setValue,
    formState: { errors },
  } = useForm<TrackFormValues>({
    resolver: zodResolver(trackFormSchema),
    defaultValues: defaultTrackValues,
  });

  function fill(next: Partial<TrackFormValues>) {
    for (const name of ["title", "artist_or_provider", "duration_seconds"] as const) {
      const current = getValues(name);
      const ours = current === "" || current === filled.current[name];
      // The length always follows the file. The rest only fills what nobody has typed.
      if (ours || (name === "duration_seconds" && next[name])) {
        setValue(name, next[name] ?? "", { shouldValidate: Boolean(next[name]) });
      }
    }
    filled.current = next;
  }

  function forgetFile() {
    latestFile.current = undefined;
    setFile(null);
    setFileSays(null);
    if (fileInput.current) fileInput.current.value = "";
  }

  async function onFile(chosen: File | undefined) {
    latestFile.current = chosen;
    setFile(null);
    setFileSays(null);
    setFileError(null);
    if (!chosen) return fill({});
    const problem = fileProblem(chosen);
    try {
      if (problem) throw new Error(problem);
      const { duration_seconds, tags } = await inspect.mutateAsync(chosen);
      if (latestFile.current !== chosen) return; // another file was chosen meanwhile
      fill({
        title: tags.title || chosen.name.replace(/\.[^.]+$/, ""),
        artist_or_provider: tags.artist ?? "",
        duration_seconds: formatLength(duration_seconds),
      });
      setFileSays([tags.copyright, tags.licence ?? tags.licence_url].filter(Boolean).join(" · "));
      setFile(chosen);
    } catch (error) {
      if (latestFile.current !== chosen) return;
      forgetFile();
      fill({});
      setFileError(error instanceof Error ? error.message : "The file could not be read.");
    }
  }

  async function save(values: TrackFormValues) {
    try {
      await create.mutateAsync({ payload: toTrackPayload(values), file });
      reset(defaultTrackValues);
      filled.current = {};
      forgetFile();
    } catch {
      // The failure is shown from create.error below.
    }
  }

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not add the track twice.
    if (inFlight.current || inspect.isPending) {
      event.preventDefault();
      return;
    }
    inFlight.current = true;
    void handleSubmit(save)(event).finally(() => {
      inFlight.current = false;
    });
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-label="Add track" className="mt-6 grid gap-3 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <Field
          id="track-file"
          label="Audio file (optional: MP3, WAV, FLAC or M4A, up to 50 MB). It fills in what it can."
          error={fileError ?? undefined}
        >
          <Input
            id="track-file"
            ref={fileInput}
            type="file"
            accept=".mp3,.wav,.flac,.m4a"
            disabled={create.isPending}
            aria-invalid={Boolean(fileError)}
            onChange={(event) => void onFile(event.target.files?.[0])}
          />
        </Field>
        {inspect.isPending && (
          <p role="status" className="mt-1 text-xs text-neutral-400">
            Reading the file…
          </p>
        )}
        {file && (
          <p role="status" className="mt-1 text-xs text-neutral-400">
            {fileSays
              ? `The file mentions these rights: ${fileSays}. This is not proof; you can use it on the track's rights page.`
              : "The file says nothing about copyright or a licence. Add those on the track's rights page."}
          </p>
        )}
      </div>
      <Field id="track-title" label="Title" error={errors.title?.message}>
        <Input id="track-title" aria-invalid={Boolean(errors.title)} {...register("title")} />
      </Field>
      <Field id="track-source" label="Source">
        <select
          id="track-source"
          className="w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm"
          {...register("source_type")}
        >
          {SOURCE_TYPES.map((type) => (
            <option key={type} value={type}>
              {SOURCE_LABELS[type]}
            </option>
          ))}
        </select>
      </Field>
      <Field id="track-artist" label="Artist or provider (optional)">
        <Input id="track-artist" {...register("artist_or_provider")} />
      </Field>
      <Field id="track-url" label="Source URL (optional)" error={errors.source_url?.message}>
        <Input id="track-url" aria-invalid={Boolean(errors.source_url)} {...register("source_url")} />
      </Field>
      <Field
        id="track-duration"
        label="Length, such as 3:45 (needed for planning)"
        error={errors.duration_seconds?.message}
      >
        <Input
          id="track-duration"
          readOnly={file !== null} // measured from the file
          aria-invalid={Boolean(errors.duration_seconds)}
          {...register("duration_seconds")}
        />
      </Field>
      <div className="flex items-end">
        <Button
          type="submit"
          disabled={create.isPending || inspect.isPending}
          className="bg-violet-500 text-white hover:bg-violet-400"
        >
          {create.isPending ? "Saving…" : "Add track"}
        </Button>
      </div>

      {create.data?.audioError && (
        <p role="alert" className="text-sm text-amber-300 sm:col-span-2">
          “{create.data.track.title}” was added, but its audio was not: {create.data.audioError}{" "}
          <Link href={`/rights-management/${create.data.track.id}`} className="underline">
            Add the audio on its page
          </Link>
        </p>
      )}
      {create.error && (
        <p role="alert" className="text-sm text-red-400 sm:col-span-2">
          {create.error.message}
        </p>
      )}
    </form>
  );
}
