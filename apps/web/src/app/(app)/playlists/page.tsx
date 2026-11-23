"use client";

import { useEffect, useState } from "react";
import { api, type Playlist } from "@/lib/api";
import Link from "next/link";

export default function PlaylistsPage() {
  const [playlists, setPlaylists] = useState<Playlist[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [genres, setGenres] = useState("Lo-fi, Ambient");
  const [duration, setDuration] = useState(45);

  useEffect(() => {
    let cancelled = false;
    api
      .listPlaylists()
      .then((data) => !cancelled && setPlaylists(data))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const created = await api.createPlaylist({
        name,
        genres: genres.split(",").map((g) => g.trim()).filter(Boolean),
        target_duration_minutes: duration,
      });
      setPlaylists((prev) => [created, ...(prev ?? [])]);
      setName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to create playlist");
    } finally {
      setSaving(false);
    }
  }

  const field =
    "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Playlists</h1>

      <form onSubmit={handleSubmit} className="mt-6 space-y-3">
        <input
          className={field}
          placeholder="Playlist name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          minLength={2}
        />
        <input
          className={field}
          placeholder="Genres, comma-separated"
          value={genres}
          onChange={(e) => setGenres(e.target.value)}
          required
        />
        <select
          className={field}
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
        >
          <option value={30}>30 minutes</option>
          <option value={45}>45 minutes</option>
          <option value={60}>60 minutes</option>
        </select>
        <button
          type="submit"
          disabled={saving}
          className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400 disabled:opacity-50"
        >
          {saving ? "Saving…" : "Create playlist"}
        </button>
      </form>

      {error && (
        <p role="alert" className="mt-4 text-sm text-red-400">
          {error}
        </p>
      )}

      <ul className="mt-8 space-y-2">
        {playlists === null && !error && (
          <li className="text-sm text-neutral-500">Loading…</li>
        )}
        {playlists?.length === 0 && (
          <li className="text-sm text-neutral-500">No playlists yet.</li>
        )}
        {playlists?.map((p) => (
          <li
            key={p.id}
            className="flex items-center justify-between rounded-xl border border-neutral-800 bg-neutral-900 p-4"
          >
            <div>
              <Link href={`/playlists/${p.id}`} className="font-medium hover:underline">
                {p.name}
              </Link>
              <p className="text-xs text-neutral-400">
                {p.genres.join(" · ")} · {p.target_duration_minutes} min
              </p>
            </div>
            <span className="rounded-full bg-neutral-800 px-2.5 py-1 text-xs text-neutral-300">
              {p.status}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}