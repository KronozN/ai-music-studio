"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  api,
  ApiError,
  type EvidenceCoverage,
  type EvidenceKind,
  type LicenceScope,
  type TrackDetail,
} from "@/lib/api";
import { StatusBadge } from "@/components/status-badge";
import { LicenceForm } from "@/features/rights/licence-form.test";
import {
  LICENCE_SCOPES,
  type LicencePayload,
} from "@/features/rights/licence-schema";

const KINDS: EvidenceKind[] = [
  "LICENCE_DOCUMENT",
  "PROVIDER_TERMS_SNAPSHOT",
  "PURCHASE_RECEIPT",
  "SOURCE_PAGE",
  "CORRESPONDENCE",
  "OTHER",
];
const COVERAGE: EvidenceCoverage[] = ["COMPOSITION", "RECORDING", "BOTH"];
const COVERAGE_LABELS: Record<EvidenceCoverage, string> = {
  COMPOSITION: "Composition",
  RECORDING: "Recording",
  BOTH: "Both",
};
const SCOPE_TITLES: Record<LicenceScope, string> = {
  COMPOSITION: "Composition",
  RECORDING: "Recording",
};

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
  const [problem, setProblem] = useState<{
    message: string;
    blockers: string[];
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [evKind, setEvKind] = useState<EvidenceKind>("PROVIDER_TERMS_SNAPSHOT");
  const [evAppliesTo, setEvAppliesTo] = useState<EvidenceCoverage>("BOTH");
  const [evDesc, setEvDesc] = useState("");
  const [evRef, setEvRef] = useState("");
  const [comments, setComments] = useState("");
  const [revokeReason, setRevokeReason] = useState("");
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
        if (!cancelled) setTrack(t);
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
      setTrack(await action());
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

  const saveLicence = (scope: LicenceScope) => (payload: LicencePayload) =>
    run(() => api.updateLicence(id, scope, payload));

  const addEvidence = () =>
    void run(async () => {
      const t = await api.addEvidence(id, {
        applies_to: evAppliesTo,
        kind: evKind,
        description: evDesc,
        reference: evRef,
      });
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
  const revoke = () =>
    void run(async () => {
      const t = await api.revokeRights(id, revokeReason);
      setRevokeReason("");
      return t;
    });

  if (!track) {
    return problem ? (
      <p role="alert" className="text-sm text-red-400">
        {problem.message}
      </p>
    ) : (
      <p className="text-sm text-neutral-500">Loading…</p>
    );
  }

  const status = track.rights_status;

  return (
    <div className="max-w-3xl space-y-8">
      <div>
        <Link
          href="/rights-management"
          className="text-xs text-violet-300 hover:underline"
        >
          ← All tracks
        </Link>
        <div className="mt-2 flex items-center gap-3">
          <h1 className="text-2xl font-semibold">{track.title}</h1>
          <StatusBadge status={track.effective_rights_status} />
        </div>
        <p className="mt-1 text-xs text-neutral-400">
          {track.source_type.replace("_", " ")}
        </p>
      </div>

      {problem && (
        <div
          role="alert"
          className="rounded-xl border border-red-400/30 bg-red-400/5 p-4 text-sm"
        >
          <p className="font-medium text-red-300">{problem.message}</p>
          {problem.blockers.length > 0 && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-red-200">
              {problem.blockers.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Checklist</h2>
        {track.unmet_requirements.length === 0 ? (
          <p className="mt-2 text-sm text-emerald-300">
            All requirements are met.
          </p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-200">
            {track.unmet_requirements.map((u) => (
              <li key={u}>{u}</li>
            ))}
          </ul>
        )}
      </section>

      {LICENCE_SCOPES.map((scope) => {
        const licence = track.licences.find((l) => l.scope === scope);
        return (
          <section
            key={scope}
            className="rounded-xl border border-neutral-800 bg-neutral-900 p-5"
          >
            <h2 className="font-semibold">{SCOPE_TITLES[scope]} licence</h2>
            <p className="mt-1 text-xs text-neutral-400">
              Editing an approved track sends it back to review.
              {licence &&
                ` Last updated ${new Date(licence.updated_at).toLocaleString()}.`}
            </p>
            <LicenceForm
              key={`${scope}:${licence?.updated_at ?? "new"}`}
              scope={scope}
              licence={licence}
              disabled={busy}
              onSubmit={saveLicence(scope)}
            />
          </section>
        );
      })}

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Evidence</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {track.evidence.length === 0 && (
            <li className="text-neutral-500">None attached.</li>
          )}
          {track.evidence.map((e) => (
            <li key={e.id} className="rounded-lg bg-neutral-800/60 p-3">
              <p>{e.description}</p>
              <p className="mt-1 break-all text-xs text-neutral-400">
                {e.kind.replace(/_/g, " ")} · {COVERAGE_LABELS[e.applies_to]} ·{" "}
                {e.reference} · added by {e.added_by}
              </p>
            </li>
          ))}
        </ul>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <select
            className={field}
            value={evKind}
            onChange={(e) => setEvKind(e.target.value as EvidenceKind)}
          >
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {k.replace(/_/g, " ")}
              </option>
            ))}
          </select>
          <select
            className={field}
            value={evAppliesTo}
            onChange={(e) => setEvAppliesTo(e.target.value as EvidenceCoverage)}
          >
            {COVERAGE.map((c) => (
              <option key={c} value={c}>
                {COVERAGE_LABELS[c]}
              </option>
            ))}
          </select>
          <input
            className={field}
            placeholder="Description"
            value={evDesc}
            onChange={(e) => setEvDesc(e.target.value)}
          />
          <input
            className={field}
            placeholder="URL or storage path"
            value={evRef}
            onChange={(e) => setEvRef(e.target.value)}
          />
        </div>
        <button
          className={`${secondary} mt-3`}
          disabled={busy || !evDesc.trim() || !evRef.trim()}
          onClick={addEvidence}
        >
          Add evidence
        </button>
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Review</h2>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            className={primary}
            disabled={busy || status !== "PENDING"}
            onClick={submit}
          >
            Submit for review
          </button>
        </div>
        <div className="mt-4">
          <label className={label}>
            Reviewer comments (required to reject)
          </label>
          <textarea
            className={field}
            rows={2}
            value={comments}
            onChange={(e) => setComments(e.target.value)}
          />
          <div className="mt-3 flex gap-3">
            <button
              className={primary}
              disabled={busy || status !== "PENDING_REVIEW" || !canReview}
              onClick={() => decide("APPROVED")}
            >
              Approve
            </button>
            <button
              className={secondary}
              disabled={
                busy ||
                status !== "PENDING_REVIEW" ||
                !comments.trim() ||
                !canReview
              }
              onClick={() => decide("REJECTED")}
            >
              Reject
            </button>
            {!canReview && (
              <p className="mt-2 text-xs text-neutral-500">
                Your role cannot approve or reject rights.
              </p>
            )}
          </div>
        </div>
        {status === "APPROVED" && canReview && (
          <div className="mt-4 border-t border-neutral-800 pt-4">
            <label className={label}>Revoke approval (reason required)</label>
            <div className="flex gap-3">
              <input
                className={`${field} flex-1`}
                value={revokeReason}
                onChange={(e) => setRevokeReason(e.target.value)}
                placeholder="Why is this approval being revoked?"
              />
              <button
                className={secondary}
                disabled={busy || !revokeReason.trim()}
                onClick={revoke}
              >
                Revoke
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
        <h2 className="font-semibold">Audit trail</h2>
        <ul className="mt-3 space-y-2 text-xs text-neutral-300">
          {[...track.events].reverse().map((e) => (
            <li key={e.id}>
              <span className="text-neutral-500">
                {new Date(e.created_at).toLocaleString()}
              </span>
              {" · "}
              <strong>{e.event.replace(/_/g, " ")}</strong>
              {e.from_status !== e.to_status &&
                ` (${e.from_status ?? "–"} → ${e.to_status})`}
              {" · "}
              {e.actor}
              {e.self_approved && (
                <span className="text-amber-300"> · self-approved</span>
              )}
              {e.comments && (
                <span className="text-neutral-400"> — {e.comments}</span>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
