"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  api,
  ApiError,
  type EvidenceKind,
  type Rights,
  type RightsBasis,
  type TrackDetail,
} from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";

type Tri = "" | "true" | "false";
type Form = {
  composition_basis: RightsBasis;
  recording_basis: RightsBasis;
  commercial: Tri;
  youtube: Tri;
  attribution_required: boolean;
  attribution_text: string;
  licence_terms_ref: string;
  licence_expires_on: string;
};

const BASES: RightsBasis[] = ["UNKNOWN", "PUBLIC_DOMAIN", "LICENSED", "OWNED", "PROVIDER_TERMS"];
const KINDS: EvidenceKind[] = [
  "LICENCE_DOCUMENT", "PROVIDER_TERMS_SNAPSHOT", "PURCHASE_RECEIPT",
  "SOURCE_PAGE", "CORRESPONDENCE", "OTHER",
];

const tri = (v: boolean | null): Tri => (v === null ? "" : v ? "true" : "false");
const fromTri = (v: Tri): boolean | null => (v === "" ? null : v === "true");

function toForm(r: Rights): Form {
  return {
    composition_basis: r.composition_basis,
    recording_basis: r.recording_basis,
    commercial: tri(r.commercial_use_allowed),
    youtube: tri(r.youtube_use_allowed),
    attribution_required: r.attribution_required,
    attribution_text: r.attribution_text ?? "",
    licence_terms_ref: r.licence_terms_ref ?? "",
    licence_expires_on: r.licence_expires_on ?? "",
  };
}

const field =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";
const label = "mb-1 block text-xs text-neutral-400";
const primary =
  "rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400 disabled:opacity-50";
const secondary =
  "rounded-lg border border-neutral-700 px-4 py-2 text-sm hover:bg-neutral-800 disabled:opacity-50";

export default function TrackRightsPage() {
  const { id } = useParams<{ id: string }>();
  const [track, setTrack] = useState<TrackDetail | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const [problem, setProblem] = useState<{ message: string; blockers: string[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [evKind, setEvKind] = useState<EvidenceKind>("PROVIDER_TERMS_SNAPSHOT");
  const [evDesc, setEvDesc] = useState("");
  const [evRef, setEvRef] = useState("");
  const [comments, setComments] = useState("");
  const [canReview, setCanReview] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((me) => {
        if (!cancelled) setCanReview(me.permissions.includes("REVIEW_RIGHTS"));
      })
      .catch(() => undefined);
    api
      .getTrack(id)
      .then((t) => {
        if (cancelled) return;
        setTrack(t);
        setForm(toForm(t.rights));
      })
      .catch((e: Error) => {
        if (!cancelled) {
          setProblem(
            e instanceof ApiError
              ? { message: e.message, blockers: e.blockers }
              : { message: "Unexpected error", blockers: [] },
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function run(action: () => Promise<TrackDetail>) {
    setBusy(true);
    setProblem(null);
    try {
      const t = await action();
      setTrack(t);
      setForm(toForm(t.rights));
    } catch (e) {
      setProblem(
        e instanceof ApiError
          ? { message: e.message, blockers: e.blockers }
          : { message: "Unexpected error", blockers: [] },
      );
    } finally {
      setBusy(false);
    }
  }

  const set = <K extends keyof Form>(key: K, value: Form[K]) =>
    setForm((f) => (f ? { ...f, [key]: value } : f));

  const save = () => {
    if (!form) return;
    void run(() =>
      api.updateRights(id, {
        composition_basis: form.composition_basis,
        recording_basis: form.recording_basis,
        commercial_use_allowed: fromTri(form.commercial),
        youtube_use_allowed: fromTri(form.youtube),
        attribution_required: form.attribution_required,
        attribution_text: form.attribution_text || null,
        licence_terms_ref: form.licence_terms_ref || null,
        licence_expires_on: form.licence_expires_on || null,
      }),
    );
  };
  const addEvidence = () =>
    void run(async () => {
      const t = await api.addEvidence(id, { kind: evKind, description: evDesc, reference: evRef });
      setEvDesc("");
      setEvRef("");
      return t;
    });
  const submit = () => void run(() => api.submitRights(id));
  const decide = (d: "APPROVED" | "REJECTED") =>
    void run(async () => {
      const t = await api.decideRights(id, d, comments.trim() || null);
      setComments("");
      return t;
    });

  if (!track || !form) {
    return problem ? (
      <p role="alert" className="text-sm text-red-400">{problem.message}</p>
    ) : (
      <p className="text-sm text-neutral-500">Loading…</p>
    );
  }

  const status = track.rights_status;

  return (
    <div className="max-w-3xl space-y-8">
      <div>
        <Link href="/rights-management" className="text-xs text-violet-300 hover:underline">
          ← All tracks
        </Link>
        <div className="mt-2 flex items-center gap-3">
          <h1 className="text-2xl font-semibold">{track.title}</h1>
          <StatusBadge status={track.effective_rights_status} />
        </div>
        <p className="mt-1 text-xs text-neutral-400">{track.source_type.replace("_", " ")}</p>
      </div>

      {problem && (
        <div role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 p-4 text-sm">
          <p className="font-medium text-red-300">{problem.message}</p>
          {problem.blockers.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-red-200">
              {problem.blockers.map((b) => <li key={b}>{b}</li>)}
            </ul>
          )}
        </div>
      )}

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Checklist</h2>
        {track.unmet_requirements.length === 0 ? (
          <p className="mt-2 text-sm text-emerald-300">All requirements are met.</p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-200">
            {track.unmet_requirements.map((u) => <li key={u}>{u}</li>)}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Rights details</h2>
        <p className="mt-1 text-xs text-neutral-400">
          Editing an approved track sends it back to review.
        </p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>
            <label className={label}>Composition rights basis</label>
            <select className={field} value={form.composition_basis}
              onChange={(e) => set("composition_basis", e.target.value as RightsBasis)}>
              {BASES.map((b) => <option key={b} value={b}>{b.replace("_", " ")}</option>)}
            </select>
          </div>
          <div>
            <label className={label}>Recording rights basis</label>
            <select className={field} value={form.recording_basis}
              onChange={(e) => set("recording_basis", e.target.value as RightsBasis)}>
              {BASES.map((b) => <option key={b} value={b}>{b.replace("_", " ")}</option>)}
            </select>
          </div>
          <div>
            <label className={label}>Commercial use allowed</label>
            <select className={field} value={form.commercial}
              onChange={(e) => set("commercial", e.target.value as Tri)}>
              <option value="">Not confirmed</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          </div>
          <div>
            <label className={label}>YouTube use allowed</label>
            <select className={field} value={form.youtube}
              onChange={(e) => set("youtube", e.target.value as Tri)}>
              <option value="">Not confirmed</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className={label}>Licence or provider-terms reference</label>
            <input className={field} value={form.licence_terms_ref}
              onChange={(e) => set("licence_terms_ref", e.target.value)}
              placeholder="e.g. Provider terms v3, paid plan, captured 2026-11-20" />
          </div>
          <div>
            <label className={label}>Licence expires on (optional)</label>
            <input type="date" className={field} value={form.licence_expires_on}
              onChange={(e) => set("licence_expires_on", e.target.value)} />
          </div>
          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.attribution_required}
                onChange={(e) => set("attribution_required", e.target.checked)} />
              Attribution required
            </label>
          </div>
          {form.attribution_required && (
            <div className="sm:col-span-2">
              <label className={label}>Attribution text</label>
              <input className={field} value={form.attribution_text}
                onChange={(e) => set("attribution_text", e.target.value)} />
            </div>
          )}
        </div>
        <button className={`${primary} mt-4`} disabled={busy} onClick={save}>
          Save rights details
        </button>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Evidence</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {track.evidence.length === 0 && <li className="text-neutral-500">None attached.</li>}
          {track.evidence.map((e) => (
            <li key={e.id} className="rounded-lg bg-neutral-800/60 p-3">
              <p>{e.description}</p>
              <p className="mt-1 break-all text-xs text-neutral-400">
                {e.kind.replace(/_/g, " ")} · {e.reference} · added by {e.added_by}
              </p>
            </li>
          ))}
        </ul>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <select className={field} value={evKind}
            onChange={(e) => setEvKind(e.target.value as EvidenceKind)}>
            {KINDS.map((k) => <option key={k} value={k}>{k.replace(/_/g, " ")}</option>)}
          </select>
          <input className={field} placeholder="Description" value={evDesc}
            onChange={(e) => setEvDesc(e.target.value)} />
          <input className={field} placeholder="URL or storage path" value={evRef}
            onChange={(e) => setEvRef(e.target.value)} />
        </div>
        <button className={`${secondary} mt-3`} disabled={busy || !evDesc.trim() || !evRef.trim()}
          onClick={addEvidence}>
          Add evidence
        </button>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Review</h2>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button className={primary} disabled={busy || status !== "PENDING"} onClick={submit}>
            Submit for review
          </button>
        </div>
        <div className="mt-4">
          <label className={label}>Reviewer comments (required to reject)</label>
          <textarea className={field} rows={2} value={comments}
            onChange={(e) => setComments(e.target.value)} />
          <div className="mt-3 flex gap-3">
            <button className={primary} disabled={busy || status !== "PENDING_REVIEW" || !canReview}
              onClick={() => decide("APPROVED")}>
              Approve
            </button>
            <button className={secondary}
              disabled={busy || status !== "PENDING_REVIEW" || !comments.trim() || !canReview}
              onClick={() => decide("REJECTED")}>
              Reject
            </button>
            {!canReview && (
              <p className="mt-2 text-xs text-neutral-500">
                Your role cannot approve or reject rights.
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Audit trail</h2>
        <ul className="mt-3 space-y-2 text-xs text-neutral-300">
          {[...track.events].reverse().map((e) => (
            <li key={e.id}>
              <span className="text-neutral-500">{new Date(e.created_at).toLocaleString()}</span>
              {" · "}<strong>{e.event.replace(/_/g, " ")}</strong>
              {e.from_status !== e.to_status && ` (${e.from_status ?? "–"} → ${e.to_status})`}
              {" · "}
              {e.actor}{e.self_approved && <span className="text-amber-300"> · self-approved</span>}
              {e.comments && <span className="text-neutral-400"> — {e.comments}</span>}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}