"use client";

import { useApiHealth, usePlaylists } from "@/lib/query/hooks";

export default function DashboardPage() {
  const playlists = usePlaylists();
  const health = useApiHealth();

  const apiStatus = health.isPending ? "Checking…" : health.isSuccess ? "Connected" : "Unreachable";

  return (
    <div>
      <h1 className="text-2xl font-semibold">Production dashboard</h1>
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
          <p className="text-sm text-neutral-400">Playlists</p>
          <p className="mt-3 text-3xl font-semibold">{playlists.data?.length ?? "–"}</p>
        </div>
        <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
          <p className="text-sm text-neutral-400">API status</p>
          <p className="mt-3 text-lg font-semibold">{apiStatus}</p>
        </div>
      </div>
    </div>
  );
}

