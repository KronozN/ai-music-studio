"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

export default function DashboardPage() {
  const [count, setCount] = useState<number | null>(null);
  const [apiUp, setApiUp] = useState<boolean | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listPlaylists()
      .then((p) => !cancelled && setCount(p.length))
      .catch(() => undefined);
    api
      .health()
      .then(() => !cancelled && setApiUp(true))
      .catch(() => !cancelled && setApiUp(false));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-semibold">Production dashboard</h1>
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
          <p className="text-sm text-neutral-400">Playlists</p>
          <p className="mt-3 text-3xl font-semibold">{count ?? "–"}</p>
        </div>
        <div className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
          <p className="text-sm text-neutral-400">API status</p>
          <p className="mt-3 text-lg font-semibold">
            {apiUp === null ? "Checking…" : apiUp ? "Connected" : "Unreachable"}
          </p>
        </div>
      </div>
    </div>
  );
}