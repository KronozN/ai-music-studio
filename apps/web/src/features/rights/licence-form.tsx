"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";

import type { Licence } from "@/lib/api";
import {
  defaultLicenceValues,
  licenceFormSchema,
  toFormValues,
  toLicenceUpdate,
  RIGHTS_BASES,
  TRI_STATE,
  type LicenceFormValues,
  type LicencePayload,
  type LicenceScope,
} from "./licence-schema";

const field =
  "w-full rounded-lg border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm";
const label = "mb-1 block text-xs text-neutral-400";

const SCOPE_TITLES: Record<LicenceScope, string> = {
  COMPOSITION: "Composition licence",
  RECORDING: "Recording licence",
};

const BASE_LABELS: Record<(typeof RIGHTS_BASES)[number], string> = {
  UNKNOWN: "Unknown",
  PUBLIC_DOMAIN: "Public domain",
  LICENSED: "Licensed",
  OWNED: "Owned",
  PROVIDER_TERMS: "Provider terms",
};

const TRI_LABELS: Record<(typeof TRI_STATE)[number], string> = {
  unknown: "Not confirmed",
  yes: "Yes",
  no: "No",
};

function FieldError({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="mt-1 text-xs text-red-400">
      {message}
    </p>
  );
}

export function LicenceForm({
  scope,
  licence,
  disabled,
  onSubmit,
}: {
  scope: LicenceScope;
  licence: Licence | undefined;
  disabled: boolean;
  onSubmit: (payload: LicencePayload) => Promise<unknown>;
}) {
  const {
    register,
    handleSubmit,
    control,
    formState: { errors, isSubmitting },
  } = useForm<LicenceFormValues>({
    resolver: zodResolver(licenceFormSchema),
    defaultValues: licence ? toFormValues(licence) : defaultLicenceValues,
  });
  const attributionRequired = useWatch({
    control,
    name: "attribution_required",
  });

  const submit = handleSubmit(async (values) => {
    await onSubmit(toLicenceUpdate(values));
  });

  return (
    <form onSubmit={(e) => void submit(e)} className="mt-4 space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className={label} htmlFor={`${scope}-basis`}>
            Rights basis
          </label>
          <select id={`${scope}-basis`} className={field} {...register("basis")}>
            {RIGHTS_BASES.map((b) => (
              <option key={b} value={b}>
                {BASE_LABELS[b]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-holder`}>
            Rights holder
          </label>
          <input
            id={`${scope}-holder`}
            className={field}
            {...register("rights_holder")}
          />
          <FieldError message={errors.rights_holder?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-source-ref`}>
            Source reference
          </label>
          <input
            id={`${scope}-source-ref`}
            className={field}
            {...register("source_ref")}
          />
          <FieldError message={errors.source_ref?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-acquired-on`}>
            Acquired on
          </label>
          <input
            id={`${scope}-acquired-on`}
            type="date"
            className={field}
            {...register("acquired_on")}
          />
          <FieldError message={errors.acquired_on?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-terms-version`}>
            Terms version
          </label>
          <input
            id={`${scope}-terms-version`}
            className={field}
            {...register("terms_version")}
          />
          <FieldError message={errors.terms_version?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-terms-ref`}>
            Terms reference
          </label>
          <input
            id={`${scope}-terms-ref`}
            className={field}
            {...register("terms_ref")}
          />
          <FieldError message={errors.terms_ref?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-commercial`}>
            Commercial use allowed
          </label>
          <select
            id={`${scope}-commercial`}
            className={field}
            {...register("commercial_use")}
          >
            {TRI_STATE.map((v) => (
              <option key={v} value={v}>
                {TRI_LABELS[v]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-youtube`}>
            YouTube use allowed
          </label>
          <select
            id={`${scope}-youtube`}
            className={field}
            {...register("youtube_use")}
          >
            {TRI_STATE.map((v) => (
              <option key={v} value={v}>
                {TRI_LABELS[v]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-territory`}>
            Territory
          </label>
          <input
            id={`${scope}-territory`}
            className={field}
            {...register("territory")}
          />
          <FieldError message={errors.territory?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-valid-from`}>
            Valid from
          </label>
          <input
            id={`${scope}-valid-from`}
            type="date"
            className={field}
            {...register("valid_from")}
          />
          <FieldError message={errors.valid_from?.message} />
        </div>
        <div>
          <label className={label} htmlFor={`${scope}-valid-until`}>
            Valid until
          </label>
          <input
            id={`${scope}-valid-until`}
            type="date"
            className={field}
            {...register("valid_until")}
          />
          <FieldError message={errors.valid_until?.message} />
        </div>
        <div className="flex items-end pb-1">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" {...register("attribution_required")} />
            Attribution required
          </label>
        </div>
        {attributionRequired && (
          <div>
            <label className={label} htmlFor={`${scope}-attribution-text`}>
              Attribution text
            </label>
            <input
              id={`${scope}-attribution-text`}
              className={field}
              {...register("attribution_text")}
            />
            <FieldError message={errors.attribution_text?.message} />
          </div>
        )}
        <div className="sm:col-span-2">
          <label className={label} htmlFor={`${scope}-restrictions`}>
            Restrictions
          </label>
          <textarea
            id={`${scope}-restrictions`}
            rows={2}
            className={field}
            {...register("restrictions")}
          />
          <FieldError message={errors.restrictions?.message} />
        </div>
        <div className="sm:col-span-2">
          <label className={label} htmlFor={`${scope}-content-id`}>
            Content ID conditions
          </label>
          <textarea
            id={`${scope}-content-id`}
            rows={2}
            className={field}
            {...register("content_id_conditions")}
          />
          <FieldError message={errors.content_id_conditions?.message} />
        </div>
      </div>
      <button
        type="submit"
        disabled={disabled || isSubmitting}
        className="rounded-lg bg-violet-500 px-4 py-2 text-sm font-medium text-white hover:bg-violet-400 disabled:opacity-50"
      >
        {isSubmitting ? "Saving…" : `Save ${SCOPE_TITLES[scope].toLowerCase()}`}
      </button>
    </form>
  );
}
