"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRef, type SyntheticEvent, type ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Licence, LicenceScope } from "@/lib/api";
import { useTrackBusy, useUpdateLicence } from "@/lib/query/hooks";
import {
  RIGHTS_BASES,
  licenceFormSchema,
  toFormValues,
  toLicenceUpdate,
  type LicenceFormValues,
} from "./licence-schema";

const controlClass =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";
const TITLES: Record<LicenceScope, string> = { COMPOSITION: "Composition", RECORDING: "Recording" };
const TRI_OPTIONS = [
  ["unknown", "Not confirmed"],
  ["yes", "Yes"],
  ["no", "No"],
] as const;

function Field({
  id,
  label,
  error,
  className,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={className}>
      <Label htmlFor={id} className="mb-1 block text-xs text-neutral-400">
        {label}
      </Label>
      {children}
      {error && (
        <p role="alert" className="mt-1 text-xs text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}

interface LicenceFormProps {
  trackId: string;
  scope: LicenceScope;
  licence: Licence;
  canEdit: boolean;
}

export function LicenceForm({ trackId, scope, licence, canEdit }: LicenceFormProps) {
  const save = useUpdateLicence(trackId);
  const busy = useTrackBusy(trackId);
  const inFlight = useRef(false);
  const {
    register,
    handleSubmit,
    reset,
    control,
    formState: { errors, isDirty },
  } = useForm<LicenceFormValues>({
    resolver: zodResolver(licenceFormSchema),
    // Follow the server's copy (a teammate's change, a refetch) without discarding edits.
    values: toFormValues(licence),
    resetOptions: { keepDirtyValues: true },
  });
  const attributionRequired = useWatch({ control, name: "attribution_required" });

  const title = TITLES[scope];
  const id = (name: string) => `${scope.toLowerCase()}-${name}`;

  const submit = handleSubmit(async (values) => {
    try {
      const track = await save.mutateAsync({ scope, payload: toLicenceUpdate(values) });
      const saved = track.licences.find((item) => item.scope === scope);
      if (saved) reset(toFormValues(saved)); // the form now matches what the server stored
    } catch {
      // The failure is shown from save.error below.
    }
  });

  function onSubmit(event: SyntheticEvent<HTMLFormElement>) {
    // A second click before the first request returns must not save twice.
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
    <form onSubmit={onSubmit} noValidate aria-label={`${title} licence`} className="mt-4 space-y-4">
      <fieldset disabled={!canEdit} className="grid gap-4 sm:grid-cols-2">
        <Field id={id("basis")} label="Rights basis">
          <select id={id("basis")} className={controlClass} {...register("basis")}>
            {RIGHTS_BASES.map((basis) => (
              <option key={basis} value={basis}>
                {basis.replace(/_/g, " ")}
              </option>
            ))}
          </select>
        </Field>
        <Field id={id("holder")} label="Rights holder" error={errors.rights_holder?.message}>
          <Input id={id("holder")} {...register("rights_holder")} />
        </Field>
        <Field
          id={id("source")}
          label="Source URL or provider asset ID"
          error={errors.source_ref?.message}
        >
          <Input id={id("source")} {...register("source_ref")} />
        </Field>
        <Field id={id("acquired")} label="Date acquired" error={errors.acquired_on?.message}>
          <Input id={id("acquired")} type="date" {...register("acquired_on")} />
        </Field>
        <Field
          id={id("terms-version")}
          label="Licence terms version"
          error={errors.terms_version?.message}
        >
          <Input id={id("terms-version")} {...register("terms_version")} />
        </Field>
        <Field id={id("territory")} label="Territory" error={errors.territory?.message}>
          <Input id={id("territory")} {...register("territory")} />
        </Field>
        <Field
          id={id("terms-ref")}
          label="Licence or provider-terms reference"
          error={errors.terms_ref?.message}
          className="sm:col-span-2"
        >
          <Input
            id={id("terms-ref")}
            placeholder="e.g. Provider terms v3, paid plan, captured 2026-11-20"
            {...register("terms_ref")}
          />
        </Field>
        <Field id={id("commercial")} label="Commercial use">
          <select id={id("commercial")} className={controlClass} {...register("commercial_use")}>
            {TRI_OPTIONS.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </Field>
        <Field id={id("youtube")} label="YouTube use">
          <select id={id("youtube")} className={controlClass} {...register("youtube_use")}>
            {TRI_OPTIONS.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </Field>
        <Field id={id("valid-from")} label="Valid from" error={errors.valid_from?.message}>
          <Input id={id("valid-from")} type="date" {...register("valid_from")} />
        </Field>
        <Field id={id("valid-until")} label="Valid until" error={errors.valid_until?.message}>
          <Input id={id("valid-until")} type="date" {...register("valid_until")} />
        </Field>
        <div className="flex items-end sm:col-span-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register("attribution_required")} />
            Attribution required
          </label>
        </div>
        {attributionRequired && (
          <Field
            id={id("attribution")}
            label="Attribution text"
            error={errors.attribution_text?.message}
            className="sm:col-span-2"
          >
            <Input id={id("attribution")} {...register("attribution_text")} />
          </Field>
        )}
        <Field
          id={id("restrictions")}
          label="Modification and redistribution restrictions"
          error={errors.restrictions?.message}
          className="sm:col-span-2"
        >
          <textarea
            id={id("restrictions")}
            rows={2}
            className={controlClass}
            {...register("restrictions")}
          />
        </Field>
        <Field
          id={id("content-id")}
          label="Content ID conditions"
          error={errors.content_id_conditions?.message}
          className="sm:col-span-2"
        >
          <textarea
            id={id("content-id")}
            rows={2}
            className={controlClass}
            {...register("content_id_conditions")}
          />
        </Field>
      </fieldset>

      {save.error && (
        <p role="alert" className="text-sm text-red-400">
          {save.error.message}
        </p>
      )}

      {save.isSuccess && !isDirty && (
        <p role="status" className="text-sm text-emerald-300">
          Saved.
        </p>
      )}

      {canEdit && (
        <Button
          type="submit"
          disabled={busy || !isDirty}
          className="bg-violet-500 text-white hover:bg-violet-400"
        >
          {save.isPending ? "Saving…" : `Save ${title.toLowerCase()} licence`}
        </Button>
      )}
    </form>
  );
}