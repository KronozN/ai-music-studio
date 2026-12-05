"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, type SourceType, type TrackSummary } from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";

const field =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

export default function MusicLibraryPage() {
  const [tracks, setTracks] = useState<TrackSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [title, setTitle] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("AI_GENERATED");
  const [provider, setProvider] = useState("");
  const [url, setUrl] = useState("");
  const [seconds, setSeconds] = useState("");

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

  async function handleSubmit(event: React.SyntheticEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const created = await api.createTrack({
        title,
        source_type: sourceType,
        artist_or_provider: provider.trim() || null,
        source_url: url.trim() || null,
        duration_seconds: seconds ? Number(seconds) : null,
      });
      setTracks((prev) => [created, ...(prev ?? [])]);
      setTitle("");
      setProvider("");
      setUrl("");
      setSeconds("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to add track");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-semibold">Music library</h1>
      <p className="mt-2 text-sm text-neutral-400">
        Every track starts as PENDING. Record its rights before it can be rendered.
      </p>

      <form onSubmit={handleSubmit} className="mt-6 grid gap-3 sm:grid-cols-2">
        <input className={field} placeholder="Title" value={title}
          onChange={(e) => setTitle(e.target.value)} required />
        <select className={field} value={sourceType}
          onChange={(e) => setSourceType(e.target.value as SourceType)}>
          <option value="AI_GENERATED">AI-generated</option>
          <option value="PUBLIC_DOMAIN">Public domain</option>
          <option value="LICENSED">Licensed</option>
        </select>
        <input className={field} placeholder="Artist or provider (optional)"
          value={provider} onChange={(e) => setProvider(e.target.value)} />
        <input className={field} placeholder="Source URL (optional)" type="url"
          value={url} onChange={(e) => setUrl(e.target.value)} />
        <input className={field} placeholder="Duration in seconds (optional)" type="number"
          min={1} value={seconds} onChange={(e) => setSeconds(e.target.value)} />
        <button type="submit" disabled={saving}
          className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400 disabled:opacity-50">
          {saving ? "Saving…" : "Add track"}
        </button>
      </form>

      {error && <p role="alert" className="mt-4 text-sm text-red-400">{error}</p>}

      <ul className="mt-8 space-y-2">
        {tracks === null && !error && <li className="text-sm text-neutral-500">Loading…</li>}
        {tracks?.length === 0 && <li className="text-sm text-neutral-500">No tracks yet.</li>}
        {tracks?.map((t) => (
          <li key={t.id}
            className="flex items-center justify-between rounded-xl border border-neutral-800 bg-neutral-900 p-4">
            <div>
              <p className="font-medium">{t.title}</p>
              <p className="text-xs text-neutral-400">
                {t.source_type.replace("_", " ")}
                {t.artist_or_provider ? ` · ${t.artist_or_provider}` : ""}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <StatusBadge status={t.effective_rights_status} />
              <Link href={`/rights-management/${t.id}`}
                className="text-xs text-violet-300 hover:underline">Rights</Link>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}