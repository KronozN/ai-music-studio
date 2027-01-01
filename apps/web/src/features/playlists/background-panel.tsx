"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Background } from "@/lib/api";
import { formatSize } from "@/lib/format-size";
import {
  useAddBackground,
  useBackgrounds,
  useDecideBackground,
  useLoadBackground,
  useMe,
  useRemoveBackground,
} from "@/lib/query/hooks";
import { useFileUrl } from "@/lib/use-file-url";
import {
  BASIS_LABELS,
  backgroundSchema,
  type BackgroundOutput,
  type BackgroundValues,
  toBackgroundUpload,
} from "./background-schema";

const control = "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";

const Problem = ({ children }: { children: string | undefined }) =>
  children ? (
    <p role="alert" className="mt-1 text-xs text-red-400">
      {children}
    </p>
  ) : null;

/** The picture behind the playlist's videos. Like a track, it needs rights and a review. */
export function BackgroundPanel({ playlistId }: { playlistId: string }) {
  const { data, error } = useBackgrounds(playlistId);
  const permissions = useMe().data?.permissions ?? [];
  const canEdit = permissions.includes("EDIT_CONTENT");
  const canReview = permissions.includes("REVIEW_RIGHTS");

  return (
    <section className="rounded-xl border border-neutral-800 bg-neutral-900 p-5">
      <h2 className="font-semibold">Background picture</h2>
      <p className="mt-1 text-xs text-neutral-500">
        Shown behind the titles in this playlist&apos;s videos. Without one, they get a plain
        background.
      </p>
      <Problem>{error?.message}</Problem>
      {data?.current && (
        <Picture
          key={data.current.id}
          playlistId={playlistId}
          picture={data.current}
          canReview={canReview}
          canRemove={canEdit || canReview}
        />
      )}
      {data && canEdit && (
        // A new picture remounts the form, which empties it.
        <AddForm
          key={`add-${data.current?.id ?? 0}`}
          playlistId={playlistId}
          replaces={data.current !== null}
        />
      )}
      {data && data.earlier.length > 0 && (
        <div className="mt-5">
          <h3 className="text-sm font-medium">Earlier pictures</h3>
          <p className="text-xs text-neutral-500">
            Not used for new videos, but older previews may still show them.
          </p>
          {data.earlier.map((picture) => (
            <Picture
              key={picture.id}
              playlistId={playlistId}
              picture={picture}
              canReview={false}
              canRemove={canEdit || canReview}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function Picture({
  playlistId,
  picture,
  canReview,
  canRemove,
}: {
  playlistId: string;
  picture: Background;
  canReview: boolean;
  canRemove: boolean;
}) {
  const load = useLoadBackground(playlistId, picture);
  const { url, open } = useFileUrl(load.mutateAsync);
  const removed = picture.removed_at !== null;
  const refusal = picture.events.findLast((e) => e.event === "REJECTED" || e.event === "REVOKED");

  return (
    <div className="mt-3 space-y-2 rounded-lg bg-neutral-800/60 p-3 text-sm">
      <div className="flex items-center justify-between gap-3">
        <span className="min-w-0 break-all">{picture.file_name}</span>
        {removed ? <span className="text-xs">Removed</span> : <StatusBadge status={picture.status} />}
      </div>
      <p className="wrap-break-words text-xs text-neutral-400">
        {picture.width} x {picture.height} · {formatSize(picture.size_bytes)} · added by{" "}
        {picture.added_by}
        <br />
        {BASIS_LABELS[picture.basis as keyof typeof BASIS_LABELS]}: {picture.source_ref}
        {picture.attribution_text && (
          <>
            <br />
            Credit: {picture.attribution_text}
          </>
        )}
      </p>
      {picture.status === "REJECTED" && refusal?.comments && (
        <p className="text-xs text-red-300">Rejected: {refusal.comments}</p>
      )}
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element -- a private file held in memory
        <img src={url} alt={`Background: ${picture.file_name}`} className="w-full rounded" />
      ) : (
        !removed && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={load.isPending}
            onClick={() => void open()}
          >
            {load.isPending ? "Loading…" : "Show picture"}
          </Button>
        )
      )}
      <Problem>{load.error?.message}</Problem>
      {canReview && !removed && picture.status !== "REJECTED" && (
        <Review playlistId={playlistId} picture={picture} seen={url !== null} />
      )}
      {canRemove && <Remove playlistId={playlistId} picture={picture} />}
    </div>
  );
}

function Review({
  playlistId,
  picture,
  seen,
}: {
  playlistId: string;
  picture: Background;
  seen: boolean;
}) {
  const decide = useDecideBackground(playlistId);
  const [comment, setComment] = useState("");
  const [missing, setMissing] = useState(false);
  const approved = picture.status === "APPROVED";
  const field = `background-comment-${picture.id}`;

  function send(decision: "APPROVED" | "REJECTED") {
    if (decide.isPending) return;
    const comments = comment.trim() || null;
    setMissing(decision === "REJECTED" && !comments);
    if (decision === "REJECTED" && !comments) return;
    decide.mutate({ backgroundId: picture.id, decision, comments }, { onSuccess: () => setComment("") });
  }

  return (
    <div className="space-y-2 border-t border-neutral-700 pt-2">
      <Label htmlFor={field} className="block text-xs text-neutral-400">
        {approved ? "Why the approval is withdrawn" : "Review comment (needed to reject)"}
      </Label>
      <textarea
        id={field}
        rows={2}
        maxLength={1000}
        className={control}
        aria-invalid={missing}
        value={comment}
        onChange={(event) => {
          setComment(event.target.value);
          setMissing(false);
        }}
      />
      <Problem>{missing ? "Say why this picture is rejected" : decide.error?.message}</Problem>
      <div className="flex flex-wrap items-center gap-2">
        {!approved && (
          <Button type="button" size="sm" disabled={decide.isPending || !seen} onClick={() => send("APPROVED")}>
            Approve picture
          </Button>
        )}
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={decide.isPending}
          onClick={() => send("REJECTED")}
        >
          {approved ? "Withdraw approval" : "Reject picture"}
        </Button>
        {!approved && !seen && (
          <span className="text-xs text-neutral-400">Show the picture before you approve it.</span>
        )}
      </div>
    </div>
  );
}

function Remove({ playlistId, picture }: { playlistId: string; picture: Background }) {
  const remove = useRemoveBackground(playlistId);
  const [asking, setAsking] = useState(false);
  const send = () => remove.mutate(picture.id, { onSuccess: () => setAsking(false) });

  return (
    <div className="space-y-2">
      {picture.removed_at !== null ? (
        <>
          <p className="text-xs text-amber-200">
            This picture can no longer be used, but it or a video that shows it could not be erased
            yet.
          </p>
          <Button type="button" size="sm" variant="outline" disabled={remove.isPending} onClick={send}>
            {remove.isPending ? "Erasing…" : "Try erasing again"}
          </Button>
        </>
      ) : asking ? (
        <>
          <p className="text-xs text-amber-200">
            This permanently erases the picture and every preview video that shows it.
          </p>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              disabled={remove.isPending}
              className="bg-red-600 text-white hover:bg-red-500"
              onClick={send}
            >
              {remove.isPending ? "Removing…" : "Remove permanently"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={remove.isPending}
              onClick={() => setAsking(false)}
            >
              Keep it
            </Button>
          </div>
        </>
      ) : (
        <Button type="button" size="sm" variant="outline" onClick={() => setAsking(true)}>
          Remove picture…
        </Button>
      )}
      <Problem>{remove.error?.message}</Problem>
    </div>
  );
}

function AddForm({ playlistId, replaces }: { playlistId: string; replaces: boolean }) {
  const add = useAddBackground(playlistId);
  const form = useForm<BackgroundValues, unknown, BackgroundOutput>({
    resolver: zodResolver(backgroundSchema),
    defaultValues: {
      file: undefined,
      basis: "",
      source_ref: "",
      attribution_text: "",
      use_confirmed: false,
    },
  });
  const { errors } = form.formState;

  return (
    <form
      noValidate
      aria-label="Background picture"
      className="mt-4 space-y-3 text-sm"
      onSubmit={form.handleSubmit((values) => {
        if (!add.isPending) add.mutate(toBackgroundUpload(values));
      })}
    >
      <div>
        <Label htmlFor="background-file" className="mb-1 block text-xs text-neutral-400">
          {replaces ? "Replace the picture" : "Add a picture"} (PNG or JPEG, at least 1280 × 720, up
          to 10 MB)
        </Label>
        <Input
          id="background-file"
          type="file"
          accept=".png,.jpg,.jpeg"
          aria-invalid={Boolean(errors.file)}
          onChange={(event) =>
            form.setValue("file", event.target.files?.[0] as File, {
              shouldValidate: form.formState.isSubmitted,
            })
          }
        />
        <Problem>{errors.file?.message}</Problem>
      </div>
      <div>
        <Label htmlFor="background-basis" className="mb-1 block text-xs text-neutral-400">
          Why you may use it
        </Label>
        <select
          id="background-basis"
          className={control}
          aria-invalid={Boolean(errors.basis)}
          {...form.register("basis")}
        >
          <option value="">Choose…</option>
          {Object.entries(BASIS_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <Problem>{errors.basis?.message}</Problem>
      </div>
      <div>
        <Label htmlFor="background-source" className="mb-1 block text-xs text-neutral-400">
          Where it comes from (a link to the picture or its licence, or a note)
        </Label>
        <Input
          id="background-source"
          aria-invalid={Boolean(errors.source_ref)}
          {...form.register("source_ref")}
        />
        <Problem>{errors.source_ref?.message}</Problem>
      </div>
      <div>
        <Label htmlFor="background-credit" className="mb-1 block text-xs text-neutral-400">
          Credit line, if the licence asks for one
        </Label>
        <Input
          id="background-credit"
          aria-invalid={Boolean(errors.attribution_text)}
          {...form.register("attribution_text")}
        />
        <Problem>{errors.attribution_text?.message}</Problem>
      </div>
      <div>
        <label className="flex items-start gap-2 text-xs">
          <input type="checkbox" className="mt-0.5" {...form.register("use_confirmed")} />
          Its licence allows commercial use and use in YouTube videos.
        </label>
        <Problem>{errors.use_confirmed?.message}</Problem>
      </div>
      <Problem>{add.error?.message}</Problem>
      <Button type="submit" variant="outline" disabled={add.isPending}>
        {add.isPending ? "Uploading…" : replaces ? "Replace picture" : "Upload picture"}
      </Button>
    </form>
  );
}
