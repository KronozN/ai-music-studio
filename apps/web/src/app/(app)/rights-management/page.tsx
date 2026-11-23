"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type TrackSummary } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";

const ORDER = ["PENDING_REVIEW", "PENDING", "EXPIRED", "REJECTED", "APPROVED"];

export default function RightsManagementPage() {
  const [tracks, setTracks] = useState<TrackSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listTracks()
      .then((d) => !cancelled && setTracks(d))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, []);

  const sorted = [...(tracks ?? [])].sort(
    (a, b) => ORDER.indexOf(a.effective_rights_status) - ORDER.indexOf(b.effective_rights_status),
  );

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Rights management</h1>
      <p className="mt-2 text-sm text-neutral-400">
        Tracks needing attention are listed first. Only APPROVED tracks can be rendered.
      </p>
      {error && <p role="alert" className="mt-4 text-sm text-red-400">{error}</p>}
      <ul className="mt-6 space-y-2">
        {tracks === null && !error && <li className="text-sm text-neutral-500">Loading…</li>}
        {tracks?.length === 0 && <li className="text-sm text-neutral-500">No tracks yet.</li>}
        {sorted.map((t) => (
          <li key={t.id}>
            <Link href={`/rights-management/${t.id}`}
              className="flex items-center justify-between rounded-xl border border-neutral-800 bg-neutral-900 p-4 hover:border-neutral-600">
              <span className="font-medium">{t.title}</span>
              <StatusBadge status={t.effective_rights_status} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}