import { z } from "zod";

import { type BackgroundUpload, MAX_EVIDENCE_FILE_BYTES } from "@/lib/api";

export const BASIS_LABELS = {
  OWNED: "I made it or own it",
  LICENSED: "Licensed to me",
  PROVIDER_TERMS: "Allowed by a provider's terms",
  PUBLIC_DOMAIN: "Public domain",
} as const;

const BASES = ["OWNED", "LICENSED", "PROVIDER_TERMS", "PUBLIC_DOMAIN"] as const;

// The API checks the real file type and the picture's size in pixels from its content.
export const backgroundSchema = z.object({
  file: z
    .instanceof(File, { message: "Choose a picture" })
    .refine((file) => file.size > 0, "The file is empty")
    .refine((file) => file.size <= MAX_EVIDENCE_FILE_BYTES, "The file is larger than 10 MB"),
  // "" is the unselected state: the basis must be a deliberate choice.
  basis: z.enum(["", ...BASES]).refine((value) => value !== "", "Choose why you may use it"),
  source_ref: z
    .string()
    .trim()
    .min(1, "Say where the picture comes from")
    .max(2000, "Keep this under 2000 characters"),
  attribution_text: z.string().trim().max(1000, "Keep this under 1000 characters"),
  use_confirmed: z.boolean().refine((value) => value, "Confirm this before you upload"),
});

export type BackgroundValues = z.input<typeof backgroundSchema>;

export type BackgroundOutput = z.output<typeof backgroundSchema>;

export function toBackgroundUpload(values: BackgroundOutput): BackgroundUpload {
  return { ...values, attribution_text: values.attribution_text || null };
}
