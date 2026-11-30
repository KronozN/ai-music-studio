"use client";

import Link from "next/link";

import { PlaylistForm } from "@/features/playlists/playlist-form";
import { usePlaylists } from "@/lib/query/hooks";

export default function PlaylistsPage() {
  const { data: playlists, error, isPending } = usePlaylists();

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Playlists</h1>

      <PlaylistForm />

      {error && (
        <p role="alert" className="mt-4 text-sm text-red-400">
          {error.message}
        </p>
      )}

      <ul className="mt-8 space-y-2">
        {isPending && <li className="text-sm text-neutral-500">Loading…</li>}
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