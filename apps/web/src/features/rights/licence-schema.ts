import { z } from "zod";

export const RIGHTS_BASES = [
  "UNKNOWN",
  "PUBLIC_DOMAIN",
  "LICENSED",
  "OWNED",
  "PROVIDER_TERMS",
] as const;

export const LICENCE_SCOPES = ["COMPOSITION", "RECORDING"] as const;
export type LicenceScope = (typeof LICENCE_SCOPES)[number];

/** A yes/no/not-confirmed choice. "Not confirmed" is null on the API, never false. */
export const TRI_STATE = ["unknown", "yes", "no"] as const;
export type TriState = (typeof TRI_STATE)[number];

const text = (max: number) => z.string().trim().max(max, `Keep this under ${max} characters`);

const dateText = z
  .string()
  .refine((value) => value === "" || /^\d{4}-\d{2}-\d{2}$/.test(value), "Use a valid date");

export const licenceFormSchema = z
  .object({
    basis: z.enum(RIGHTS_BASES),
    rights_holder: text(200),
    source_ref: text(2000),
    acquired_on: dateText,
    terms_version: text(100),
    terms_ref: text(500),
    commercial_use: z.enum(TRI_STATE),
    youtube_use: z.enum(TRI_STATE),
    attribution_required: z.boolean(),
    attribution_text: text(1000),
    restrictions: text(2000),
    territory: z.string().trim().min(1, "Territory is required").max(100),
    valid_from: dateText,
    valid_until: dateText,
    content_id_conditions: text(2000),
  })
  .superRefine((values, ctx) => {
    if (values.valid_from && values.valid_until && values.valid_until < values.valid_from) {
      ctx.addIssue({
        code: "custom",
        path: ["valid_until"],
        message: "Must not be before the start date",
      });
    }
  });

export type LicenceFormValues = z.infer<typeof licenceFormSchema>;

export const defaultLicenceValues: LicenceFormValues = {
  basis: "UNKNOWN",
  rights_holder: "",
  source_ref: "",
  acquired_on: "",
  terms_version: "",
  terms_ref: "",
  commercial_use: "unknown",
  youtube_use: "unknown",
  attribution_required: false,
  attribution_text: "",
  restrictions: "",
  territory: "WORLDWIDE",
  valid_from: "",
  valid_until: "",
  content_id_conditions: "",
};

/** The fields of a licence as the API returns and accepts them (snake_case, nullable). */
export interface LicencePayload {
  basis: LicenceFormValues["basis"];
  rights_holder: string | null;
  source_ref: string | null;
  acquired_on: string | null;
  terms_version: string | null;
  terms_ref: string | null;
  commercial_use_allowed: boolean | null;
  youtube_use_allowed: boolean | null;
  attribution_required: boolean;
  attribution_text: string | null;
  restrictions: string | null;
  territory: string;
  valid_from: string | null;
  valid_until: string | null;
  content_id_conditions: string | null;
}

const orNull = (value: string): string | null => (value === "" ? null : value);
const orBlank = (value: string | null): string => value ?? "";
const toBool = (value: TriState): boolean | null =>
  value === "yes" ? true : value === "no" ? false : null;
const toTri = (value: boolean | null): TriState =>
  value === true ? "yes" : value === false ? "no" : "unknown";

export function toLicenceUpdate(values: LicenceFormValues): LicencePayload {
  return {
    basis: values.basis,
    rights_holder: orNull(values.rights_holder),
    source_ref: orNull(values.source_ref),
    acquired_on: orNull(values.acquired_on),
    terms_version: orNull(values.terms_version),
    terms_ref: orNull(values.terms_ref),
    commercial_use_allowed: toBool(values.commercial_use),
    youtube_use_allowed: toBool(values.youtube_use),
    attribution_required: values.attribution_required,
    attribution_text: orNull(values.attribution_text),
    restrictions: orNull(values.restrictions),
    territory: values.territory,
    valid_from: orNull(values.valid_from),
    valid_until: orNull(values.valid_until),
    content_id_conditions: orNull(values.content_id_conditions),
  };
}

export function toFormValues(licence: LicencePayload): LicenceFormValues {
  return {
    basis: licence.basis,
    rights_holder: orBlank(licence.rights_holder),
    source_ref: orBlank(licence.source_ref),
    acquired_on: orBlank(licence.acquired_on),
    terms_version: orBlank(licence.terms_version),
    terms_ref: orBlank(licence.terms_ref),
    commercial_use: toTri(licence.commercial_use_allowed),
    youtube_use: toTri(licence.youtube_use_allowed),
    attribution_required: licence.attribution_required,
    attribution_text: orBlank(licence.attribution_text),
    restrictions: orBlank(licence.restrictions),
    territory: licence.territory,
    valid_from: orBlank(licence.valid_from),
    valid_until: orBlank(licence.valid_until),
    content_id_conditions: orBlank(licence.content_id_conditions),
  };
}