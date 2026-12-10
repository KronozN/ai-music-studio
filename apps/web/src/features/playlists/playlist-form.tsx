"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, type SyntheticEvent } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCreatePlaylist } from "@/lib/query/hooks";
import { playlistFormSchema, toPlaylistCreate, type PlaylistFormValues } from "./schema";

const selectClass =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

export function PlaylistForm() {
  const create = useCreatePlaylist();
  const inFlight = useRef(false);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors },
  } = useForm<PlaylistFormValues>({
    resolver: zodResolver(playlistFormSchema),
    defaultValues: { name: "", genres: "Lo-fi, Ambient", durationMinutes: "45" },
  });

      const submit = handleSubmit(async (values) => {
    let payload: ReturnType<typeof toPlaylistCreate>;
    try {
      payload = toPlaylistCreate(values);
    } catch {
      // The values already passed validation, so this is our own mapping failing: say so.
      setError("root", { message: "Could not prepare this playlist. Try again." });
      return;
    }
    try {
      await create.mutateAsync(payload);
    } catch {
      return; // The failure is shown from create.error below.
    }
    reset({ name: "", genres: values.genres, durationMinutes: values.durationMinutes });
  });

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not create a duplicate.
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
    <form onSubmit={onSubmit} noValidate className="mt-6 space-y-3">
      <div>
        <Label htmlFor="playlist-name" className="sr-only">
          Playlist name
        </Label>
        <Input
          id="playlist-name"
          placeholder="Playlist name"
          aria-invalid={Boolean(errors.name)}
          {...register("name")}
        />
        {errors.name && (
          <p role="alert" className="mt-1 text-xs text-red-400">
            {errors.name.message}
          </p>
        )}
      </div>

      <div>
        <Label htmlFor="playlist-genres" className="sr-only">
          Genres
        </Label>
        <Input
          id="playlist-genres"
          placeholder="Genres, comma-separated"
          aria-invalid={Boolean(errors.genres)}
          {...register("genres")}
        />
        {errors.genres && (
          <p role="alert" className="mt-1 text-xs text-red-400">
            {errors.genres.message}
          </p>
        )}
      </div>

      <div>
        <Label htmlFor="playlist-duration" className="sr-only">
          Target duration
        </Label>
        <select id="playlist-duration" className={selectClass} {...register("durationMinutes")}>
          <option value="30">30 minutes</option>
          <option value="45">45 minutes</option>
          <option value="60">60 minutes</option>
        </select>
      </div>
      
      {errors.root && (
        <p role="alert" className="text-sm text-red-400">
          {errors.root.message}
        </p>
      )}
      {create.error && (
        <p role="alert" className="text-sm text-red-400">
          {create.error.message}
        </p>
      )}

      <Button
        type="submit"
        disabled={create.isPending}
        className="bg-violet-500 text-white hover:bg-violet-400"
      >
        {create.isPending ? "Saving…" : "Create playlist"}
      </Button>
    </form>
  );
}