"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, type SyntheticEvent } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAddEvidence, useAddEvidenceFile, useTrackBusy } from "@/lib/query/hooks";
import {
  EVIDENCE_KINDS,
  defaultEvidenceValues,
  evidenceFormSchema,
  toEvidenceCreate,
  toEvidenceFileUpload,
  type EvidenceFormValues,
} from "./evidence-schema";

const selectClass =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";
const labelClass = "mb-1 block text-xs text-neutral-400";

const COVERAGE_LABELS = {
  BOTH: "Composition and recording",
  COMPOSITION: "Composition only",
  RECORDING: "Recording only",
} as const;

export function EvidenceForm({ trackId }: { trackId: string }) {
  const addLink = useAddEvidence(trackId);
  const addFile = useAddEvidenceFile(trackId);
  const busy = useTrackBusy(trackId);
  const inFlight = useRef(false);
  const {
    control,
    register,
    setValue,
    handleSubmit,
    reset,
    formState: { errors, isSubmitted },
  } = useForm<EvidenceFormValues>({
    resolver: zodResolver(evidenceFormSchema),
    defaultValues: defaultEvidenceValues,
  });
  const mode = useWatch({ control, name: "mode" });
  const error = addLink.error ?? addFile.error;

  const submit = handleSubmit(async (values) => {
    // Clear an earlier failure from either route before trying again.
    addLink.reset();
    addFile.reset();
    try {
      if (values.mode === "file") await addFile.mutateAsync(toEvidenceFileUpload(values));
      else await addLink.mutateAsync(toEvidenceCreate(values));
      reset(defaultEvidenceValues);
    } catch {
      // The failure is shown from error below.
    }
  });

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not add the evidence twice.
    if (inFlight.current) {
      event.preventDefault();
      return;
    }
    inFlight.current = true;
    void submit(event).finally(() => {
      inFlight.current = false;
    });
  }

  return (
    <form onSubmit={onSubmit} noValidate aria-label="Add evidence" className="mt-4 space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <Label htmlFor="evidence-covers" className={labelClass}>
            Covers
          </Label>
          <select
            id="evidence-covers"
            className={selectClass}
            aria-invalid={Boolean(errors.applies_to)}
            {...register("applies_to")}
          >
            <option value="">Choose what it covers…</option>
            {Object.entries(COVERAGE_LABELS).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
          {errors.applies_to && (
            <p role="alert" className="mt-1 text-xs text-red-400">
              {errors.applies_to.message}
            </p>
          )}
        </div>
        <div>
          <Label htmlFor="evidence-kind" className={labelClass}>
            Kind
          </Label>
          <select id="evidence-kind" className={selectClass} {...register("kind")}>
            {EVIDENCE_KINDS.map((kind) => (
              <option key={kind} value={kind}>
                {kind.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </div>
        <div>
          <Label htmlFor="evidence-description" className={labelClass}>
            Description
          </Label>
          <Input
            id="evidence-description"
            aria-invalid={Boolean(errors.description)}
            {...register("description")}
          />
          {errors.description && (
            <p role="alert" className="mt-1 text-xs text-red-400">
              {errors.description.message}
            </p>
          )}
        </div>
        <div>
          <fieldset className="mb-2 flex gap-4 text-xs text-neutral-300">
            <legend className="mb-1 text-neutral-400">Proof</legend>
            {(["link", "file"] as const).map((value) => (
              <label key={value} className="flex items-center gap-1.5">
                <input
                  type="radio"
                  value={value}
                  disabled={busy}
                  {...register("mode", {
                    // The file input remounts empty, so forget the earlier choice too.
                    onChange: () => setValue("file", null),
                  })}
                />
                {value === "link" ? "Link" : "Upload a file"}
              </label>
            ))}
          </fieldset>
          {mode === "file" ? (
            <>
              <Label htmlFor="evidence-file" className={labelClass}>
                File (PDF, PNG, JPEG or text, up to 10 MB)
              </Label>
              <Input
                id="evidence-file"
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.txt"
                disabled={busy}
                aria-invalid={Boolean(errors.file)}
                onChange={(event) =>
                  setValue("file", event.target.files?.[0] ?? null, {
                    shouldValidate: isSubmitted,
                  })
                }
              />
              {errors.file && (
                <p role="alert" className="mt-1 text-xs text-red-400">
                  {errors.file.message}
                </p>
              )}
            </>
          ) : (
            <>
              <Label htmlFor="evidence-reference" className={labelClass}>
                URL or storage path
              </Label>
              <Input
                id="evidence-reference"
                aria-invalid={Boolean(errors.reference)}
                {...register("reference")}
              />
              {errors.reference && (
                <p role="alert" className="mt-1 text-xs text-red-400">
                  {errors.reference.message}
                </p>
              )}
            </>
          )}
        </div>
      </div>

      {error && (
        <p role="alert" className="text-sm text-red-400">
          {error.message}
        </p>
      )}

      <Button type="submit" variant="outline" disabled={busy}>
        {addLink.isPending || addFile.isPending ? "Adding…" : "Add evidence"}
      </Button>
      <p className="text-xs text-neutral-500">
        * This action may take a few moments to complete
      </p>
    </form>
  );
}