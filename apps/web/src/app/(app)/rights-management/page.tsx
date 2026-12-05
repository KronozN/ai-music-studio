"use client";

import Link from "next/link";

import { StatusBadge } from "@/components/status-badge";
import { useTracks } from "@/lib/query/hooks";

const ORDER = ["PENDING_REVIEW", "PENDING", "EXPIRED", "REJECTED", "APPROVED"];

// A status this page doesn't know yet sorts last, not first.
const rank = (status: string) => {
  const index = ORDER.indexOf(status);
  return index === -1 ? ORDER.length : index;
};

export default function RightsManagementPage() {
  const tracks = useTracks();
  const sorted = [...(tracks.data ?? [])].sort(
    (a, b) => rank(a.effective_rights_status) - rank(b.effective_rights_status),
  );

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Rights management</h1>
      <p className="mt-2 text-sm text-neutral-400">
        Tracks needing attention are listed first. Only APPROVED tracks can be rendered.
      </p>
      {tracks.isError && (
        <p role="alert" className="mt-4 text-sm text-red-400">
          {tracks.error.message}
        </p>
      )}
      <ul className="mt-6 space-y-2">
        {tracks.isPending && <li className="text-sm text-neutral-500">Loading…</li>}
        {tracks.data?.length === 0 && <li className="text-sm text-neutral-500">No tracks yet.</li>}
        {sorted.map((track) => (
          <li key={track.id}>
            <Link
              href={`/rights-management/${track.id}`}
              className="flex items-center justify-between rounded-xl border border-neutral-800 bg-neutral-900 p-4 hover:border-neutral-600"
            >
              <span className="font-medium">{track.title}</span>
              <StatusBadge status={track.effective_rights_status} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}