"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Button } from "@/components/ui/button";

import { StatusBadge } from "@/components/status-badge";
import { EvidenceForm } from "@/features/rights/evidence-form";
import { EvidenceProof } from "@/features/rights/evidence-proof";
import { LicenceForm } from "@/features/rights/licence-form";
import { LICENCE_SCOPES } from "@/features/rights/licence-schema";
import { ReviewPanel } from "@/features/rights/review-panel";
import { AudioPanel } from "@/features/tracks/audio-panel";
import { RemoveTrack } from "@/features/tracks/remove-track";
import type { EvidenceCoverage, LicenceScope } from "@/lib/api";
import { useMe, useTrack } from "@/lib/query/hooks";

const COVERAGE_LABELS: Record<EvidenceCoverage, string> = {
  COMPOSITION: "Composition",
  RECORDING: "Recording",
  BOTH: "Both",
};
const SCOPE_TITLES: Record<LicenceScope, string> = {
  COMPOSITION: "Composition",
  RECORDING: "Recording",
};

const card = "rounded-xl border border-neutral-800 bg-neutral-900 p-5";

export default function TrackRightsPage() {
  const { id } = useParams<{ id: string }>();
  const trackQuery = useTrack(id);
  const me = useMe();

  // Until the person's permissions load (or if they fail to), the page is read-only.
  const permissions = me.data?.permissions ?? [];
  const isEditor = permissions.includes("EDIT_CONTENT");
  // A failed refresh keeps the last permissions, so check for the error too.
  const canEdit = isEditor && !me.isError;
  const canReview = permissions.includes("REVIEW_RIGHTS");

  // Data first: a failed background refetch keeps the last loaded track on screen.
  const track = trackQuery.data;
  if (!track) {
    return trackQuery.isError ? (
      <p role="alert" className="text-sm text-red-400">
        {trackQuery.error.message}
      </p>
    ) : (
      <p className="text-sm text-neutral-500">Loading…</p>
    );
  }

  const unmetRequirements = track.unmet_requirements ?? [];

  return (
    <div key={track.id} className="max-w-3xl space-y-8">
      {trackQuery.isError && (
        <p
          role="alert"
          className="rounded-lg border border-red-400/30 bg-red-400/5 p-3 text-sm text-red-300"
        >
          Could not refresh this track ({trackQuery.error.message}). Showing the
          last loaded version.
        </p>
      )}
      {me.isError && (
        <div
          role="alert"
          className="flex items-center gap-3 rounded-lg border border-red-400/30 bg-red-400/5 p-3 text-sm text-red-300"
        >
          <p>
            Could not check your permissions ({me.error.message}). Editing and
            review actions are unavailable.
          </p>
          <Button
            type="button"
            variant="outline"
            onClick={() => void me.refetch()}
          >
            Try again
          </Button>
        </div>
      )}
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

      <section className={card}>
        <h2 className="font-semibold">Audio</h2>
        <AudioPanel track={track} canEdit={canEdit} />
      </section>

      <section className={card}>
        <h2 className="font-semibold">Checklist</h2>
        {unmetRequirements.length === 0 ? (
          <p className="mt-2 text-sm text-emerald-300">
            All requirements are met.
          </p>
        ) : (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-200">
            {unmetRequirements.map((requirement) => (
              <li key={requirement}>{requirement}</li>
            ))}
          </ul>
        )}
      </section>

      {LICENCE_SCOPES.map((scope) => {
        const licence = track.licences.find((item) => item.scope === scope);
        return (
          <section key={scope} className={card}>
            <h2 className="font-semibold">{SCOPE_TITLES[scope]} licence</h2>
            <p className="mt-1 text-xs text-neutral-400">
              Editing an approved track sends it back to review.
              {licence &&
                ` Last updated ${new Date(licence.updated_at).toLocaleString()}.`}
            </p>
            {licence ? (
              <LicenceForm
                trackId={track.id}
                scope={scope}
                licence={licence}
                canEdit={canEdit}
                tags={track.audio?.tags}
              />
            ) : (
              <p className="mt-3 text-sm text-neutral-500">
                No licence record found.
              </p>
            )}
          </section>
        );
      })}

      <section className={card}>
        <h2 className="font-semibold">Evidence</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {track.evidence.length === 0 && (
            <li className="text-neutral-500">None attached.</li>
          )}
          {track.evidence.map((item) => (
            <li key={item.id} className="rounded-lg bg-neutral-800/60 p-3">
              <p>{item.description}</p>
              <p className="mt-1 text-xs text-neutral-400">
                {item.kind.replace(/_/g, " ")} ·{" "}
                {COVERAGE_LABELS[item.applies_to]} · added by {item.added_by}
              </p>
              <EvidenceProof trackId={track.id} item={item} />
            </li>
          ))}
        </ul>
        {isEditor && (
          // Locked rather than removed, so a failed refresh never discards typed text.
          <fieldset disabled={!canEdit} className="min-w-0">
            <EvidenceForm trackId={track.id} />
          </fieldset>
        )}
      </section>

      <section className={card}>
        <h2 className="font-semibold">Review</h2>
        {me.isSuccess ? (
          <ReviewPanel
            // A status change (after any successful action, or a teammate's) remounts the panel,
            // so an error or comment from the previous state never carries over.
            key={`${track.id}:${track.rights_status}`}
            trackId={track.id}
            status={track.rights_status}
            audioId={track.audio?.id ?? null}
            blockers={unmetRequirements}
            canSubmit={canEdit}
            canReview={canReview}
          />
        ) : (
          <p className="mt-3 text-sm text-neutral-500">
            {me.isError
              ? "Review actions are unavailable until your permissions load."
              : "Checking permissions…"}
          </p>
        )}
      </section>

      <section className={card}>
        <h2 className="font-semibold">Approvals</h2>
        <ul className="mt-3 space-y-2 text-sm">
          {track.approvals.length === 0 && (
            <li className="text-neutral-500">No decisions yet.</li>
          )}
          {[...track.approvals]
            .sort((a, b) => b.created_at.localeCompare(a.created_at))
            .map((approval) => (
              <li
                key={approval.id}
                className="rounded-lg bg-neutral-800/60 p-3"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={approval.decision} />
                  <span className="text-xs text-neutral-400">
                    {approval.decided_by} ·{" "}
                    {new Date(approval.created_at).toLocaleString()}
                  </span>
                  {approval.self_approved && (
                    <span className="text-xs text-amber-300">
                      self-approved
                    </span>
                  )}
                </div>
                {approval.comments && (
                  <p className="mt-2 text-neutral-300">{approval.comments}</p>
                )}
              </li>
            ))}
        </ul>
      </section>

      <section className={card}>
        <h2 className="font-semibold">Audit trail</h2>
        <ul className="mt-3 space-y-2 text-xs text-neutral-300">
          {[...track.events].reverse().map((event) => (
            <li key={event.id}>
              <span className="text-neutral-500">
                {new Date(event.created_at).toLocaleString()}
              </span>
              {" · "}
              <strong>{event.event.replace(/_/g, " ")}</strong>
              {event.from_status !== event.to_status &&
                ` (${event.from_status ?? "–"} → ${event.to_status})`}
              {" · "}
              {event.actor}
              {event.self_approved && (
                <span className="text-amber-300"> · self-approved</span>
              )}
              {event.comments && (
                <span className="text-neutral-400"> — {event.comments}</span>
              )}
            </li>
          ))}
        </ul>
      </section>

      {(canEdit || (canReview && !me.isError)) && (
        <section className={card}>
          <h2 className="font-semibold">Remove track</h2>
          <p className="mt-1 text-xs text-neutral-400">
            For a copyright problem, a duplicate or a mistake.
          </p>
          <RemoveTrack
            trackId={track.id}
            title={track.title}
            alsoUsedBy={track.also_used_by}
          />
        </section>
      )}
    </div>
  );
}
