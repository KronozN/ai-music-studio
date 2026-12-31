"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { type SyntheticEvent, useRef } from "react";
import { useForm } from "react-hook-form";
import { ApiError } from "@/lib/api";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { useDecideRights, useRevokeRights, useSubmitRights, useTrackBusy } from "@/lib/query/hooks";

const textareaClass =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

const revokeSchema = z.object({
  reason: z
    .string()
    .trim()
    .min(1, "Give a reason for revoking")
    .max(1000, "Keep this under 1000 characters"),
});
type RevokeValues = z.infer<typeof revokeSchema>;

interface ReviewPanelProps {
  trackId: string;
  status: string;
  /** The audio on the reviewer's screen. The API refuses a decision about any other. */
  audioId: number | null;
  /** Unmet requirements from the server; submitting is blocked while any remain. */
  blockers: string[];
  canSubmit: boolean;
  canReview: boolean;
}

export function ReviewPanel({
  trackId,
  status,
  audioId,
  blockers,
  canSubmit,
  canReview,
}: ReviewPanelProps) {
  const submit = useSubmitRights(trackId);
  const decide = useDecideRights(trackId);
  const revoke = useRevokeRights(trackId);
  const inFlight = useRef(false);

  const decisionForm = useForm<{ comment: string }>({ defaultValues: { comment: "" } });
  const revokeForm = useForm<RevokeValues>({
    resolver: zodResolver(revokeSchema),
    defaultValues: { reason: "" },
  });

  const pending = status === "PENDING_REVIEW";
  const approved = status === "APPROVED";
  const submittable = status === "PENDING"; // the draft state; a rejected track reopens when its licence is edited
  const rejected = status === "REJECTED";

  const error = submit.error ?? decide.error ?? revoke.error;

  // One action at a time: a second click before the first returns is ignored.
  async function guarded(action: () => Promise<unknown>) {
    if (inFlight.current) return;
    inFlight.current = true;
    try {
      await action();
    } catch {
      // The failure is shown from the mutation's error below.
    } finally {
      inFlight.current = false;
    }
  }

  function onDecide(decision: "APPROVED" | "REJECTED") {
    const comment = decisionForm.getValues("comment").trim();
    if (decision === "REJECTED" && !comment) {
      decisionForm.setError("comment", { message: "Say why this is being rejected" });
      return;
    }
    decisionForm.clearErrors();
    void guarded(async () => {
      await decide.mutateAsync({ decision, comments: comment || null, audioId });
      decisionForm.reset();
    });
  }

  const runRevoke = revokeForm.handleSubmit(async (values) => {
    try {
      await revoke.mutateAsync(values.reason);
      revokeForm.reset();
    } catch {
      // The failure is shown from revoke.error below.
    }
  });

  function onRevoke(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not revoke twice.
    if (inFlight.current) {
      event.preventDefault();
      return;
    }
    inFlight.current = true;
    void runRevoke(event).finally(() => {
      inFlight.current = false;
    });
  }

  const busy = useTrackBusy(trackId);

  return (
    <div className="mt-4 space-y-4">
      {submittable && (
        <div className="space-y-3">
          {canSubmit ? (
            <>
              {blockers.length > 0 && (
                <p className="text-sm text-amber-300">
                  Resolve the checklist above before submitting.
                </p>
              )}
              <Button
                type="button"
                disabled={busy || blockers.length > 0}
                onClick={() => void guarded(() => submit.mutateAsync())}
                className="bg-violet-500 text-white hover:bg-violet-400"
              >
                {submit.isPending ? "Submitting…" : "Submit for review"}
              </Button>
            </>
          ) : (
            <p className="text-sm text-neutral-400">
              You do not have permission to submit this track.
            </p>
          )}
        </div>
      )}

      {rejected && canSubmit && (
        <p className="text-sm text-neutral-400">
          This track was rejected. Change its licence details to reopen it for review.
        </p>
      )}

      {pending &&
        (canReview ? (
          <div className="space-y-3">
            <div>
              <Label htmlFor="decision-comment" className="mb-1 block text-xs text-neutral-400">
                Comment
              </Label>
              <textarea
                id="decision-comment"
                rows={2}
                className={textareaClass}
                aria-invalid={Boolean(decisionForm.formState.errors.comment)}
                {...decisionForm.register("comment", {
                  onChange: () => decisionForm.clearErrors("comment"),
                })}
              />
              {decisionForm.formState.errors.comment && (
                <p role="alert" className="mt-1 text-xs text-red-400">
                  {decisionForm.formState.errors.comment.message}
                </p>
              )}
            </div>
            <div className="flex gap-2">
              <Button
                type="button"
                disabled={busy}
                onClick={() => onDecide("APPROVED")}
                className="bg-emerald-600 text-white hover:bg-emerald-500"
              >
                Approve
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => onDecide("REJECTED")}
              >
                Reject
              </Button>
            </div>
          </div>
        ) : (
          <p className="text-sm text-neutral-400">Waiting for a reviewer to decide.</p>
        ))}

      {approved && canReview && (
        <form onSubmit={onRevoke} noValidate aria-label="Revoke approval" className="space-y-3">
          <div>
            <Label htmlFor="revoke-reason" className="mb-1 block text-xs text-neutral-400">
              Reason for revoking
            </Label>
            <textarea
              id="revoke-reason"
              rows={2}
              className={textareaClass}
              {...revokeForm.register("reason")}
            />
            {revokeForm.formState.errors.reason && (
              <p role="alert" className="mt-1 text-xs text-red-400">
                {revokeForm.formState.errors.reason.message}
              </p>
            )}
          </div>
          <Button type="submit" variant="outline" disabled={busy}>
            {revoke.isPending ? "Revoking…" : "Revoke approval"}
          </Button>
        </form>
      )}

      {error && (
        <div role="alert" className="text-sm text-red-400">
          <p>{error.message}</p>
          {error instanceof ApiError && error.blockers.length > 0 && (
            <ul className="mt-1 list-disc space-y-1 pl-5 text-red-300">
              {error.blockers.map((blocker) => (
                <li key={blocker}>{blocker}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}