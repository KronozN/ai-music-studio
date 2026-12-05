"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, type ReactNode, type SyntheticEvent } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreateTrack } from "@/lib/query/hooks";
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
  const inFlight = useRef(false);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<TrackFormValues>({
    resolver: zodResolver(trackFormSchema),
    defaultValues: defaultTrackValues,
  });

  const submit = handleSubmit(async (values) => {
    try {
      await create.mutateAsync(toTrackPayload(values));
      reset(defaultTrackValues);
    } catch {
      // The failure is shown from create.error below.
    }
  });

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not add the track twice.
    if (inFlight.current) {
      event.preventDefault();
      return;
    }
    inFlight.current = true;
    void submit(event).finally(() => {
      inFlight.current = false;
    });
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-label="Add track" className="mt-6 grid gap-3 sm:grid-cols-2">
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
        label="Duration in seconds (optional)"
        error={errors.duration_seconds?.message}
      >
        <Input
          id="track-duration"
          inputMode="numeric"
          aria-invalid={Boolean(errors.duration_seconds)}
          {...register("duration_seconds")}
        />
      </Field>
      <div className="flex items-end">
        <Button
          type="submit"
          disabled={create.isPending}
          className="bg-violet-500 text-white hover:bg-violet-400"
        >
          {create.isPending ? "Saving…" : "Add track"}
        </Button>
      </div>

      {create.error && (
        <p role="alert" className="text-sm text-red-400 sm:col-span-2">
          {create.error.message}
        </p>
      )}
    </form>
  );
}
