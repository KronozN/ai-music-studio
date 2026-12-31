import { StatusBadge } from "@/components/status-badge";
import { formatLength } from "@/features/tracks/length";
import type { PlaylistPlan } from "@/lib/api";

/** `waiting` is true while the plan can still be approved. */
export function PlanPreview({ plan, waiting }: { plan: PlaylistPlan; waiting: boolean }) {
  const unknown = plan.tracks.filter((t) => t.duration_seconds === null).length;
  return (
    <div className="mt-3 rounded-lg border border-neutral-700 p-3">
      <h4 className="font-medium">Proposed tracks</h4>
      <p className="mt-1 text-xs text-amber-300">
        {plan.provider === "fake"
          ? "Made by the test planner, not by AI."
          : `Planned by AI (${plan.provider}). Check it before you approve.`}
      </p>
      <p className="mt-1 text-neutral-300">{plan.summary}</p>
      <ol aria-label="Proposed tracks" className="mt-2 list-decimal space-y-1 pl-6">
        {plan.tracks.map((track) => (
          <li key={track.id}>
            <span className="flex flex-wrap items-center gap-2">
              <span>
                {track.title}
                {track.artist && ` · ${track.artist}`}
              </span>
              <span className="text-xs text-neutral-400">
                {track.duration_seconds === null ? "Length unknown" : formatLength(track.duration_seconds)}
              </span>
              {track.is_new && <span className="text-xs text-emerald-300">New</span>}
              {track.rights_status !== "APPROVED" && <StatusBadge status={track.rights_status} />}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-neutral-400">
        Total {formatLength(plan.known_seconds)} of {formatLength(plan.target_seconds)} target
        {unknown > 0 && `, not counting ${unknown} with no length recorded`}
      </p>
      {plan.removed.length > 0 && (
        <p className="mt-2 text-amber-200">
          Not in the plan: {plan.removed.map((track) => track.title).join(", ")}
        </p>
      )}
      {waiting && (
        <p className="mt-2 text-xs text-neutral-400">
          Approving replaces this playlist&apos;s tracks with the list above. Nothing changes until
          then.
        </p>
      )}
    </div>
  );
}
